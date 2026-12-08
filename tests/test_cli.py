"""CLI end-to-end with a fake transcriber (no model)."""

from pathlib import Path

import pytest

from voice_notes import cli
from voice_notes.app import VoiceNotes

from conftest import FIXTURES, FakeTranscriber, make_transcript


def run(argv, **kw):
    args = cli.build_parser().parse_args(argv)
    return args.func(args, **kw) if kw else args.func(args)


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


def _transcribe(home, fake, *extra):
    return run(["transcribe", str(FIXTURES / "grocery.wav"), "--home", str(home), *extra], transcriber=fake)


def test_transcribe_creates_markdown_and_index(home, fake_transcriber, capsys):
    assert _transcribe(home, fake_transcriber, "--tag", "errands", "--language", "en") == 0
    md = list((home / "notes").glob("*.md"))
    assert len(md) == 1
    text = md[0].read_text(encoding="utf-8")
    assert "# Remember to buy milk, eggs, and bread" in text
    assert "#errands" in text
    assert fake_transcriber.calls[0][1] == "en"
    assert "Saved note" in capsys.readouterr().out


def test_transcribe_missing_file_returns_error(home, fake_transcriber, capsys):
    assert run(["transcribe", "nope.wav", "--home", str(home)], transcriber=fake_transcriber) == 1
    assert "not found" in capsys.readouterr().err


def test_same_second_ids_do_not_collide(home):
    fake = FakeTranscriber()
    app = VoiceNotes(home=home, transcriber=fake)
    from unittest.mock import patch
    from datetime import datetime

    fixed = datetime(2026, 5, 5, 12, 0, 0)
    with patch("voice_notes.notes.datetime") as dt:
        dt.now.return_value = fixed
        a, _ = app.transcribe_file(FIXTURES / "fox.wav")
        b, _ = app.transcribe_file(FIXTURES / "fox.wav")
    assert a.id != b.id and b.id.endswith("-2")
    assert len(app.index.list()) == 2
    app.close()


def test_search_list_show_export(home, fake_transcriber, capsys, tmp_path):
    _transcribe(home, fake_transcriber)
    capsys.readouterr()

    assert run(["search", "thursday", "--home", str(home)]) == 0
    out = capsys.readouterr().out
    assert "Remember to buy milk" in out and "[Thursday]" in out

    assert run(["search", "kayak", "--home", str(home)]) == 1
    assert "No matches" in capsys.readouterr().out

    assert run(["list", "--home", str(home)]) == 0
    note_id = capsys.readouterr().out.split()[0]

    assert run(["show", note_id[:15], "--home", str(home)]) == 0
    assert "## Transcript" in capsys.readouterr().out

    srt = tmp_path / "out.srt"
    assert run(["export", note_id, "-f", "srt", "-o", str(srt), "--home", str(home)]) == 0
    assert srt.read_text(encoding="utf-8").startswith("1\n00:00:00,000 --> 00:00:02,500\n")

    assert run(["export", "missing", "--home", str(home)]) == 1


def test_reindex(home, fake_transcriber, capsys):
    _transcribe(home, fake_transcriber)
    (home / "index.db").unlink()
    capsys.readouterr()
    assert run(["reindex", "--home", str(home)]) == 0
    assert "Indexed 1 note" in capsys.readouterr().out
    assert run(["search", "milk", "--home", str(home)]) == 0


def test_models_command(capsys):
    assert run(["models"]) == 0
    out = capsys.readouterr().out
    assert "tiny" in out and "base" in out and "Model cache" in out


def test_home_from_env(tmp_path, monkeypatch, fake_transcriber):
    monkeypatch.setenv("VOICE_NOTES_HOME", str(tmp_path / "envhome"))
    assert run(["transcribe", str(FIXTURES / "fox.wav")], transcriber=fake_transcriber) == 0
    assert list((tmp_path / "envhome" / "notes").glob("*.md"))
