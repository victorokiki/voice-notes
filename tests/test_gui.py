"""Smoke test for the Tkinter GUI with a fake transcriber (skipped if Tk can't open a window)."""

import time

import pytest

from voice_notes.app import VoiceNotes

from conftest import FIXTURES, FakeTranscriber


@pytest.fixture
def gui(tmp_path):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as e:  # no display
        pytest.skip(f"Tk unavailable: {e}")
    root.withdraw()
    from voice_notes.gui import VoiceNotesGUI

    app = VoiceNotes(home=tmp_path, transcriber=FakeTranscriber())
    ui = VoiceNotesGUI(root, app)
    yield ui
    root.destroy()
    app.close()


def _pump_until(ui, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        ui.root.update()
        time.sleep(0.02)
    return cond()


def test_transcribe_in_background_updates_list(gui):
    assert gui.tree.get_children() == ()
    gui._run(lambda: gui.app.transcribe_file(FIXTURES / "fox.wav")[0])
    assert _pump_until(gui, lambda: len(gui.tree.get_children()) == 1 and not gui.busy)
    note_id = gui.tree.get_children()[0]
    assert gui.tree.selection() == (note_id,)
    gui.on_select()
    assert "## Transcript" in gui.text.get("1.0", "end")


def test_search_box_filters(gui):
    gui.app.transcribe_file(FIXTURES / "fox.wav")
    gui.query.set("thursday")
    gui.refresh()
    assert len(gui.tree.get_children()) == 1
    gui.query.set("kayak")
    gui.refresh()
    assert gui.tree.get_children() == ()
    gui.clear_search()
    assert len(gui.tree.get_children()) == 1


def test_worker_error_is_reported(gui, monkeypatch):
    shown = []
    monkeypatch.setattr("voice_notes.gui.messagebox.showerror", lambda title, msg: shown.append(msg))

    def boom():
        raise RuntimeError("decoder failed")

    gui._run(boom)
    assert _pump_until(gui, lambda: bool(shown))
    assert "decoder failed" in shown[0]
    assert not gui.busy
