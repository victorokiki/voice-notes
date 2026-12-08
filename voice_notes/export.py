"""Export a note to plain text, Markdown or SubRip (.srt) subtitles."""

from __future__ import annotations

from pathlib import Path

from voice_notes.notes import Note, format_timestamp

FORMATS = ("txt", "md", "srt")


def to_txt(note: Note, timestamps: bool = False) -> str:
    header = f"{note.title}\n{note.created.replace('T', ' ')}\n\n"
    if timestamps:
        body = "\n".join(f"[{format_timestamp(s.start)}] {s.text.strip()}" for s in note.segments)
    else:
        body = note.text
    return header + body + "\n"


def to_md(note: Note) -> str:
    return note.to_markdown()


def to_srt(note: Note) -> str:
    blocks = []
    for i, seg in enumerate(note.segments, start=1):
        start = format_timestamp(seg.start, sep=",", always_hours=True)
        end = format_timestamp(max(seg.end, seg.start), sep=",", always_hours=True)
        blocks.append(f"{i}\n{start} --> {end}\n{seg.text.strip()}\n")
    return "\n".join(blocks)


def export_note(note: Note, fmt: str, out_path: str | Path | None = None) -> Path:
    fmt = fmt.lower().lstrip(".")
    if fmt not in FORMATS:
        raise ValueError(f"Unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
    content = {"txt": to_txt, "md": to_md, "srt": to_srt}[fmt](note)
    out = Path(out_path) if out_path else Path(f"{note.id}.{fmt}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    return out
