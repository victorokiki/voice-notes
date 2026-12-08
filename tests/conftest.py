from __future__ import annotations

from pathlib import Path

import pytest

from voice_notes.notes import Note
from voice_notes.transcriber import Segment, Transcript

FIXTURES = Path(__file__).parent / "fixtures"


def make_transcript(text_segments=None, language="en", duration=None) -> Transcript:
    text_segments = text_segments or [
        (0.0, 2.5, "Remember to buy milk, eggs, and bread."),
        (2.5, 5.0, "The meeting moved to Thursday afternoon."),
        (5.0, 7.25, "Bread and milk are the priority."),
    ]
    segs = [Segment(s, e, t) for s, e, t in text_segments]
    return Transcript(segments=segs, language=language, language_probability=0.97,
                      duration=duration if duration is not None else segs[-1].end, model="fake")


class FakeTranscriber:
    """Stands in for the real model in tests that only exercise the plumbing."""

    model_name = "fake"

    def __init__(self, transcript: Transcript | None = None):
        self.transcript = transcript or make_transcript()
        self.calls = []

    def transcribe(self, audio, language=None, beam_size=5, vad_filter=False):
        self.calls.append((audio, language))
        return self.transcript


@pytest.fixture
def transcript():
    return make_transcript()


@pytest.fixture
def note(transcript):
    from datetime import datetime

    return Note.from_transcript(transcript, source="memo.wav", created=datetime(2026, 3, 14, 9, 26, 53))


@pytest.fixture
def fake_transcriber():
    return FakeTranscriber()
