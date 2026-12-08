"""SQLite index of notes with FTS5 full-text search over title, transcript and tags."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from voice_notes.notes import Note
from voice_notes.transcriber import Segment

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created TEXT NOT NULL,
    duration REAL NOT NULL,
    language TEXT,
    language_probability REAL,
    tags TEXT NOT NULL DEFAULT '[]',
    source TEXT,
    model TEXT,
    path TEXT,
    segments TEXT NOT NULL DEFAULT '[]',
    text TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    id UNINDEXED, title, text, tags, tokenize = 'porter unicode61'
);
"""


def _fts_query(query: str) -> str:
    """Turn free text into a safe FTS5 query: each word quoted, prefix-matched, AND-ed."""
    words = re.findall(r"[\w']+", query, flags=re.UNICODE)
    return " ".join(f'"{w}"*' for w in words)


class NoteIndex:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: the GUI transcribes on a worker thread and reads on the UI thread.
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def add(self, note: Note, path: str | Path | None = None) -> None:
        segs = json.dumps([[s.start, s.end, s.text] for s in note.segments], ensure_ascii=False)
        tags = json.dumps(note.tags, ensure_ascii=False)
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO notes (id, title, created, duration, language, language_probability,"
                " tags, source, model, path, segments, text) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (note.id, note.title, note.created, note.duration, note.language, note.language_probability,
                 tags, note.source, note.model, str(path) if path else None, segs, note.text),
            )
            self.conn.execute("DELETE FROM notes_fts WHERE id = ?", (note.id,))
            self.conn.execute("INSERT INTO notes_fts (id, title, text, tags) VALUES (?,?,?,?)",
                              (note.id, note.title, note.text, " ".join(note.tags)))

    def remove(self, note_id: str) -> bool:
        with self.conn:
            cur = self.conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            self.conn.execute("DELETE FROM notes_fts WHERE id = ?", (note_id,))
        return cur.rowcount > 0

    @staticmethod
    def _row_to_note(row: sqlite3.Row) -> Note:
        return Note(
            id=row["id"], title=row["title"], created=row["created"], duration=row["duration"],
            language=row["language"] or "", language_probability=row["language_probability"] or 0.0,
            segments=[Segment(*s) for s in json.loads(row["segments"])], tags=json.loads(row["tags"]),
            source=row["source"] or "", model=row["model"] or "",
        )

    def exists(self, note_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM notes WHERE id = ?", (note_id,)).fetchone() is not None

    def get(self, note_id: str) -> Note | None:
        row = self.conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        if row is None:  # allow unique prefixes, e.g. just the timestamp part
            rows = self.conn.execute("SELECT * FROM notes WHERE id LIKE ? ORDER BY created DESC",
                                     (note_id + "%",)).fetchall()
            row = rows[0] if len(rows) == 1 else None
        return self._row_to_note(row) if row else None

    def path_of(self, note_id: str) -> str | None:
        row = self.conn.execute("SELECT path FROM notes WHERE id = ?", (note_id,)).fetchone()
        return row["path"] if row else None

    def list(self, limit: int = 50) -> list[Note]:
        rows = self.conn.execute("SELECT * FROM notes ORDER BY created DESC, id DESC LIMIT ?", (limit,)).fetchall()
        return [self._row_to_note(r) for r in rows]

    def search(self, query: str, tag: str | None = None, limit: int = 20) -> list[tuple[Note, str]]:
        """Full-text search. Returns (note, snippet) pairs, best match first.

        An empty query with ``tag`` lists notes carrying that tag.
        """
        fts = _fts_query(query)
        params: list = []
        if fts:
            sql = ("SELECT n.*, snippet(notes_fts, 2, '[', ']', ' ... ', 12) AS snip FROM notes_fts "
                   "JOIN notes n ON n.id = notes_fts.id WHERE notes_fts MATCH ?")
            params.append(fts)
        else:
            sql = "SELECT n.*, substr(n.text, 1, 80) AS snip FROM notes n WHERE 1=1"
        if tag:
            sql += " AND EXISTS (SELECT 1 FROM json_each(n.tags) WHERE lower(value) = lower(?))"
            params.append(tag.lstrip("#"))
        sql += " ORDER BY bm25(notes_fts)" if fts else " ORDER BY n.created DESC"
        sql += " LIMIT ?"
        params.append(limit)
        rows = self.conn.execute(sql, params).fetchall()
        return [(self._row_to_note(r), r["snip"] or "") for r in rows]

    def rebuild_from_dir(self, notes_dir: str | Path) -> int:
        """Re-create the index from the Markdown files (the .md files are the source of truth)."""
        count = 0
        with self.conn:
            self.conn.execute("DELETE FROM notes")
            self.conn.execute("DELETE FROM notes_fts")
        for md in sorted(Path(notes_dir).glob("*.md")):
            try:
                note = Note.from_markdown(md.read_text(encoding="utf-8"))
            except (ValueError, KeyError):
                continue
            self.add(note, md)
            count += 1
        return count
