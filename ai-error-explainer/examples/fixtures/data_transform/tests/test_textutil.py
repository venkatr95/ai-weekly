from textutil import normalize


def test_normalize():
    assert normalize("AbC") == "abc"
