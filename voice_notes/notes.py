"""Note model, auto-title, keyword tags and Markdown rendering/parsing."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from voice_notes.transcriber import Segment, Transcript

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have having
he her here hers herself him himself his how i if in into is it its itself just let me more most my myself
no nor not now of off on once only or other our ours ourselves out over own same she should so some such
than that the their theirs them themselves then there these they this those through to too under until up
very was we were what when where which while who whom why will with would you your yours yourself
yourselves okay ok yeah um uh like really get got going gonna want need one two three four five six seven
eight nine ten thing things way well know think say said make made go went see time
""".split())

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]+")
_SENTENCE_RE = re.compile(r"(.+?[.!?])(\s|$)")


def format_timestamp(seconds: float, sep: str = ".", always_hours: bool = False) -> str:
    """0 -> '00:00.000'; 3725.5 -> '01:02:05.500'. sep=',' gives SRT style."""
    if seconds < 0:
        seconds = 0.0
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    if hours or always_hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{ms:03d}"
    return f"{minutes:02d}:{secs:02d}{sep}{ms:03d}"


def format_duration(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h {m:02d}m {s:02d}s" if h else f"{m}m {s:02d}s"


def auto_title(text: str, max_words: int = 8) -> str:
    """Title = first sentence, trimmed to ``max_words`` words, trailing punctuation removed."""
    text = " ".join(text.split())
    if not text:
        return "Untitled note"
    m = _SENTENCE_RE.match(text)
    first = m.group(1) if m else text
    words = first.split()
    title = " ".join(words[:max_words])
    title = title.rstrip(".!?,;:")
    if len(words) > max_words:
        title += "..."
    return title[0].upper() + title[1:] if title else "Untitled note"


def extract_tags(text: str, max_tags: int = 5, min_len: int = 4) -> list[str]:
    """Simple keyword tags: most frequent non-stopword words (ties broken by first appearance)."""
    words = [w.lower().strip("'-") for w in _WORD_RE.findall(text)]
    words = [w for w in words if len(w) >= min_len and w not in STOPWORDS]
    if not words:
        return []
    counts = Counter(words)
    first_seen = {w: i for i, w in reversed(list(enumerate(words)))}
    ranked = sorted(counts, key=lambda w: (-counts[w], first_seen[w]))
    return ranked[:max_tags]


def slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].rstrip("-")) or "note"


@dataclass
class Note:
    id: str
    title: str
    created: str  # ISO-8601, local time
    duration: float
    language: str
    language_probability: float
    segments: list[Segment]
    tags: list[str] = field(default_factory=list)
    source: str = ""
    model: str = ""

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in self.segments if s.text.strip())

    @classmethod
    def from_transcript(cls, transcript: Transcript, source: str = "", title: str | None = None,
                        tags: list[str] | None = None, created: datetime | None = None) -> "Note":
        created = created or datetime.now()
        text = transcript.text
        title = title or auto_title(text)
        note_id = f"{created:%Y%m%d-%H%M%S}-{slugify(title, 30)}"
        auto = extract_tags(text)
        all_tags = list(dict.fromkeys([t.lower() for t in (tags or [])] + auto))
        return cls(
            id=note_id,
            title=title,
            created=created.isoformat(timespec="seconds"),
            duration=transcript.duration,
            language=transcript.language,
            language_probability=transcript.language_probability,
            segments=list(transcript.segments),
            tags=all_tags,
            source=source,
            model=transcript.model,
        )

    # ---------- Markdown ----------
    def to_markdown(self) -> str:
        meta = {
            "id": self.id,
            "title": self.title,
            "date": self.created,
            "duration": round(self.duration, 2),
            "language": self.language,
            "language_probability": round(self.language_probability, 3),
            "tags": self.tags,
            "source": self.source,
            "model": self.model,
        }
        front = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in meta.items())
        date_str = self.created.replace("T", " ")
        lines = [
            "---",
            front,
            "---",
            "",
            f"# {self.title}",
            "",
            f"- **Date:** {date_str}",
            f"- **Duration:** {format_duration(self.duration)} ({self.duration:.1f} s)",
            f"- **Language:** {self.language} (p={self.language_probability:.2f})",
            f"- **Tags:** {', '.join('#' + t for t in self.tags) if self.tags else '-'}",
            "",
            "## Transcript",
            "",
        ]
        for seg in self.segments:
            lines.append(f"**[{format_timestamp(seg.start)} - {format_timestamp(seg.end)}]** {seg.text.strip()}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    @classmethod
    def from_markdown(cls, md: str) -> "Note":
        """Parse a note written by ``to_markdown`` (front matter + timestamped segments)."""
        lines = md.splitlines()
        if not lines or lines[0].strip() != "---" or "---" not in [l.strip() for l in lines[1:]]:
            raise ValueError("Missing front matter")
        end = 1 + [l.strip() for l in lines[1:]].index("---")
        front, body = lines[1:end], "\n".join(lines[end + 1:])
        meta = {}
        for line in front:
            key, _, value = line.partition(":")
            meta[key.strip()] = json.loads(value.strip())
        seg_re = re.compile(r"^\*\*\[(\d[\d:.]*) - (\d[\d:.]*)\]\*\* ?(.*)$")
        segments = []
        for line in body.splitlines():
            m = seg_re.match(line.strip())
            if m:
                segments.append(Segment(parse_timestamp(m.group(1)), parse_timestamp(m.group(2)), m.group(3)))
        return cls(
            id=meta["id"], title=meta["title"], created=meta["date"], duration=float(meta["duration"]),
            language=meta["language"], language_probability=float(meta["language_probability"]),
            segments=segments, tags=list(meta.get("tags", [])), source=meta.get("source", ""),
            model=meta.get("model", ""),
        )

    def save(self, notes_dir: str | Path) -> Path:
        path = Path(notes_dir) / f"{self.id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_markdown(), encoding="utf-8")
        return path

    def to_dict(self) -> dict:
        d = asdict(self)
        d["text"] = self.text
        return d


def parse_timestamp(ts: str) -> float:
    parts = ts.replace(",", ".").split(":")
    seconds = 0.0
    for p in parts:
        seconds = seconds * 60 + float(p)
    return seconds
