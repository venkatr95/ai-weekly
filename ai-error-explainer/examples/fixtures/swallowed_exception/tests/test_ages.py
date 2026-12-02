import pytest

from ages import parse_age


def test_parse_age_rejects_words():
    with pytest.raises(ValueError):
        parse_age("nope")
