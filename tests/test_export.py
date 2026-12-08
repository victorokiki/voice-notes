import pytest

from voice_notes.export import export_note, to_md, to_srt, to_txt

from conftest import make_transcript


def test_srt_format(note):
    srt = to_srt(note)
    expected = (
        "1\n00:00:00,000 --> 00:00:02,500\nRemember to buy milk, eggs, and bread.\n"
        "\n"
        "2\n00:00:02,500 --> 00:00:05,000\nThe meeting moved to Thursday afternoon.\n"
        "\n"
        "3\n00:00:05,000 --> 00:00:07,250\nBread and milk are the priority.\n"
    )
    assert srt == expected


def test_srt_handles_hours_and_bad_end(note):
    from voice_notes.transcriber import Segment

    note.segments = [Segment(3725.5, 3720.0, "end before start")]
    assert to_srt(note) == "1\n01:02:05,500 --> 01:02:05,500\nend before start\n"


def test_txt_plain_and_timestamped(note):
    plain = to_txt(note)
    assert plain.splitlines()[0] == note.title
    assert plain.splitlines()[1] == "2026-03-14 09:26:53"
    assert note.text in plain
    stamped = to_txt(note, timestamps=True)
    assert "[00:02.500] The meeting moved to Thursday afternoon." in stamped


def test_md_export_is_note_markdown(note):
    assert to_md(note) == note.to_markdown()


@pytest.mark.parametrize("fmt", ["txt", "md", "srt", ".SRT"])
def test_export_note_writes_file(tmp_path, note, fmt):
    out = export_note(note, fmt, tmp_path / "sub" / f"out.{fmt.strip('.').lower()}")
    assert out.exists()
    assert out.read_text(encoding="utf-8").strip()


def test_export_default_name(tmp_path, note, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = export_note(note, "srt")
    assert out.name == f"{note.id}.srt"
    assert (tmp_path / out).exists()


def test_export_rejects_unknown_format(tmp_path, note):
    with pytest.raises(ValueError):
        export_note(note, "docx", tmp_path / "x.docx")


def test_empty_note_exports(note):
    note.segments = []
    assert to_srt(note) == ""
    assert to_txt(note).startswith(note.title)
