import pytest

from voice_notes.metrics import normalize, wer, word_errors


def test_normalize():
    assert normalize("The meeting's at 3 O'Clock!") == ["the", "meeting's", "at", "three", "o'clock"]


def test_wer_perfect_and_cases():
    assert wer("the quick brown fox", "The quick, brown fox.") == 0
    assert word_errors("the quick brown fox", "the quick fox") == (1, 4)       # deletion
    assert word_errors("the quick brown fox", "the quick red fox") == (1, 4)   # substitution
    assert word_errors("a b", "a b c") == (1, 2)                               # insertion
    assert wer("", "") == 0
    assert wer("", "noise") == 1.0
    assert wer("one two", "") == pytest.approx(1.0)
