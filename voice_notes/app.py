"""Shared application logic used by both the CLI and the GUI."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from voice_notes.export import export_note
from voice_notes.index import NoteIndex
from voice_notes.notes import Note
from voice_notes.transcriber import DEFAULT_MODEL, Transcriber


def default_home() -> Path:
    return Path(os.environ.get("VOICE_NOTES_HOME") or Path.home() / "VoiceNotes")


class VoiceNotes:
    """Notes live as Markdown in ``<home>/notes``; the SQLite index is ``<home>/index.db``;
    microphone recordings are kept in ``<home>/recordings``."""

    def __init__(self, home: str | Path | None = None, model: str = DEFAULT_MODEL, transcriber=None):
        self.home = Path(home) if home else default_home()
        self.notes_dir = self.home / "notes"
        self.recordings_dir = self.home / "recordings"
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        self.index = NoteIndex(self.home / "index.db")
        self.transcriber = transcriber or Transcriber(model=model)

    def close(self) -> None:
        self.index.close()

    def transcribe_file(self, path: str | Path, language: str | None = None, title: str | None = None,
                        tags: list[str] | None = None, vad_filter: bool = False) -> tuple[Note, Path]:
        path = Path(path)
        transcript = self.transcriber.transcribe(path, language=language, vad_filter=vad_filter)
        note = Note.from_transcript(transcript, source=str(path.resolve()), title=title, tags=tags)
        # Avoid id collisions when several files are transcribed within the same second.
        base_id, n = note.id, 2
        while self.index.exists(note.id):
            note.id = f"{base_id}-{n}"
            n += 1
        md_path = note.save(self.notes_dir)
        self.index.add(note, md_path)
        return note, md_path

    def new_recording_path(self) -> Path:
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        return self.recordings_dir / f"recording-{datetime.now():%Y%m%d-%H%M%S}.wav"

    def search(self, query: str, tag: str | None = None, limit: int = 20):
        return self.index.search(query, tag=tag, limit=limit)

    def export(self, note_id: str, fmt: str, out_path: str | Path | None = None) -> Path:
        note = self.index.get(note_id)
        if note is None:
            raise KeyError(f"No note with id {note_id!r}")
        return export_note(note, fmt, out_path)
