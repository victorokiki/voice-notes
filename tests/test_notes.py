from datetime import datetime

import pytest

from voice_notes.notes import (Note, auto_title, extract_tags, format_duration, format_timestamp,
                               parse_timestamp, slugify)
from voice_notes.transcriber import Segment

from conftest import make_transcript


@pytest.mark.parametrize("seconds, expected", [
    (0, "00:00.000"),
    (1.5, "00:01.500"),
    (61.042, "01:01.042"),
    (3725.5, "01:02:05.500"),
    (-3, "00:00.000"),
    (59.9996, "01:00.000"),
])
def test_format_timestamp(seconds, expected):
    assert format_timestamp(seconds) == expected


def test_format_timestamp_srt_style():
    assert format_timestamp(5.25, sep=",", always_hours=True) == "00:00:05,250"


@pytest.mark.parametrize("ts", ["00:00.000", "01:01.042", "01:02:05.500", "00:00:05,250"])
def test_parse_timestamp_roundtrip(ts):
    assert format_timestamp(parse_timestamp(ts), sep="," if "," in ts else ".",
                            always_hours=ts.count(":") == 2) == ts


def test_format_duration():
    assert format_duration(7.4) == "0m 07s"
    assert format_duration(125) == "2m 05s"
    assert format_duration(3725) == "1h 02m 05s"


def test_auto_title_uses_first_sentence():
    assert auto_title("Call the plumber. Then fix the sink.") == "Call the plumber"


def test_auto_title_truncates_long_sentence():
    title = auto_title("this is a very long first sentence that keeps going and going without stopping")
    assert title == "This is a very long first sentence that..."


def test_auto_title_no_punctuation_and_empty():
    assert auto_title("  quick idea about solar panels ") == "Quick idea about solar panels"
    assert auto_title("") == "Untitled note"
    assert auto_title("   ") == "Untitled note"


def test_extract_tags_frequency_and_stopwords():
    text = "Bread and milk. Buy bread, milk and eggs. The bread is fresh."
    tags = extract_tags(text, max_tags=3)
    assert tags[0] == "bread"
    assert tags[1] == "milk"
    assert "the" not in tags and "and" not in tags


def test_extract_tags_ties_keep_first_appearance():
    assert extract_tags("zebra apple mango") == ["zebra", "apple", "mango"]


def test_extract_tags_empty():
    assert extract_tags("") == []
    assert extract_tags("a an the of") == []


def test_slugify():
    assert slugify("Remember: buy milk & eggs!") == "remember-buy-milk-eggs"
    assert slugify("???") == "note"


def test_note_from_transcript(note):
    assert note.id == "20260314-092653-remember-to-buy-milk-eggs-and"
    assert note.title == "Remember to buy milk, eggs, and bread"
    assert note.created == "2026-03-14T09:26:53"
    assert note.language == "en"
    assert note.duration == pytest.approx(7.25)
    assert "bread" in note.tags and "milk" in note.tags
    assert note.text.startswith("Remember to buy milk")


def test_user_tags_come_first_and_deduplicate(transcript):
    n = Note.from_transcript(transcript, tags=["Shopping", "bread"], created=datetime(2026, 1, 1))
    assert n.tags[0] == "shopping"
    assert n.tags.count("bread") == 1


def test_explicit_title(transcript):
    n = Note.from_transcript(transcript, title="Errands", created=datetime(2026, 1, 1))
    assert n.title == "Errands"
    assert n.id.endswith("-errands")


def test_markdown_contains_metadata_and_timestamps(note):
    md = note.to_markdown()
    assert md.startswith("---\n")
    assert "# Remember to buy milk, eggs, and bread" in md
    assert "- **Date:** 2026-03-14 09:26:53" in md
    assert "- **Duration:** 0m 07s (7.2 s)" in md
    assert "- **Language:** en (p=0.97)" in md
    assert "#bread" in md
    assert "**[00:00.000 - 00:02.500]** Remember to buy milk, eggs, and bread." in md
    assert "**[00:05.000 - 00:07.250]** Bread and milk are the priority." in md


def test_markdown_roundtrip(note):
    parsed = Note.from_markdown(note.to_markdown())
    assert parsed.id == note.id
    assert parsed.title == note.title
    assert parsed.tags == note.tags
    assert parsed.language == note.language
    assert [(s.start, s.end, s.text) for s in parsed.segments] == \
           [(s.start, s.end, s.text) for s in note.segments]


def test_markdown_roundtrip_with_tricky_title():
    t = make_transcript([(0, 1, 'He said "stop" --- then: left.')])
    n = Note.from_transcript(t, title='Quote "test" --- colon: yes', created=datetime(2026, 1, 1))
    parsed = Note.from_markdown(n.to_markdown())
    assert parsed.title == n.title
    assert parsed.segments[0].text == 'He said "stop" --- then: left.'


def test_from_markdown_rejects_garbage():
    with pytest.raises(ValueError):
        Note.from_markdown("# just a heading\n")


def test_save_writes_file(tmp_path, note):
    path = note.save(tmp_path)
    assert path.name == f"{note.id}.md"
    assert path.read_text(encoding="utf-8") == note.to_markdown()


def test_unicode_text_preserved(tmp_path):
    t = make_transcript([(0, 2, "Café crème, s'il vous plaît.")], language="fr")
    n = Note.from_transcript(t, created=datetime(2026, 1, 1))
    parsed = Note.from_markdown(n.save(tmp_path).read_text(encoding="utf-8"))
    assert parsed.segments[0].text == "Café crème, s'il vous plaît."
    assert parsed.language == "fr"


def test_segment_text_is_stripped_in_markdown():
    t = make_transcript([(0, 1, "  padded text  ")])
    n = Note.from_transcript(t, created=datetime(2026, 1, 1))
    assert "**[00:00.000 - 00:01.000]** padded text" in n.to_markdown()
    assert isinstance(n.segments[0], Segment)
