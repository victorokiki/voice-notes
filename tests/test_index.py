from datetime import datetime

import pytest

from voice_notes.index import NoteIndex, _fts_query
from voice_notes.notes import Note

from conftest import make_transcript


def _note(text, when, tags=None, title=None):
    return Note.from_transcript(make_transcript([(0, 3, text)]), created=when, tags=tags, title=title)


@pytest.fixture
def idx(tmp_path):
    index = NoteIndex(tmp_path / "index.db")
    index.add(_note("Remember to buy milk, eggs and bread on the way home.", datetime(2026, 1, 1, 8)))
    index.add(_note("The design review meeting moved to Thursday at three.", datetime(2026, 1, 2, 9),
                    tags=["work"]))
    index.add(_note("Ideas for the solar battery sizing spreadsheet.", datetime(2026, 1, 3, 10),
                    tags=["work", "energy"]))
    yield index
    index.close()


def test_list_newest_first(idx):
    titles = [n.title for n in idx.list()]
    assert titles[0].startswith("Ideas for the solar")
    assert len(titles) == 3


def test_search_finds_word_in_transcript(idx):
    results = idx.search("milk")
    assert len(results) == 1
    note, snippet = results[0]
    assert "milk" in note.text
    assert "[milk]" in snippet


def test_search_is_case_insensitive_and_stems(idx):
    assert len(idx.search("MEETINGS")) == 1  # porter stemmer: meetings -> meeting


def test_search_prefix(idx):
    assert len(idx.search("spread")) == 1


def test_search_multiple_words_are_anded(idx):
    assert len(idx.search("milk bread")) == 1
    assert idx.search("milk thursday") == []


def test_search_by_tag(idx):
    assert {n.title[:5] for n, _ in idx.search("", tag="work")} == {"The d", "Ideas"}
    assert len(idx.search("solar", tag="#energy")) == 1
    assert idx.search("milk", tag="work") == []


def test_search_survives_fts_syntax(idx):
    # quotes, operators and punctuation must not raise sqlite errors
    for q in ['"unbalanced', "milk AND OR NOT", "a*b(c)", "-", "NEAR(x y)"]:
        idx.search(q)


def test_fts_query_quotes_words():
    assert _fts_query('milk "eggs"') == '"milk"* "eggs"*'
    assert _fts_query("  ") == ""


def test_get_exact_and_prefix(idx):
    first = idx.list()[-1]
    assert idx.get(first.id).title == first.title
    assert idx.get("20260101").id == first.id
    assert idx.get("2026") is None  # ambiguous prefix
    assert idx.get("nope") is None


def test_replace_updates_fts(idx):
    n = idx.list()[-1]
    n.segments[0].text = "Completely different words about kayaks."
    assert len(idx.search("way")) == 1
    idx.add(n)
    assert idx.search("way") == []  # word only existed in the old transcript (title/tags unchanged)
    assert len(idx.search("kayaks")) == 1
    assert len(idx.list()) == 3


def test_remove(idx):
    n = idx.list()[0]
    assert idx.remove(n.id)
    assert idx.get(n.id) is None
    assert idx.search("solar") == []
    assert not idx.remove(n.id)


def test_persistence_across_connections(tmp_path):
    db = tmp_path / "i.db"
    with NoteIndex(db) as a:
        a.add(_note("Persistent note about turbines.", datetime(2026, 2, 2)))
    with NoteIndex(db) as b:
        assert len(b.search("turbines")) == 1


def test_rebuild_from_markdown_dir(tmp_path):
    notes_dir = tmp_path / "notes"
    for i, text in enumerate(["Alpha note about pumps.", "Beta note about valves."]):
        _note(text, datetime(2026, 1, 1, 10, i)).save(notes_dir)
    (notes_dir / "README.md").write_text("not a note", encoding="utf-8")
    with NoteIndex(tmp_path / "x.db") as idx:
        assert idx.rebuild_from_dir(notes_dir) == 2
        assert len(idx.search("valves")) == 1
        assert idx.path_of(idx.search("pumps")[0][0].id).endswith(".md")
