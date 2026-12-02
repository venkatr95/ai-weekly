import asyncio

from doubler import double


def test_double():
    result = asyncio.run(double(2))
    assert result == 4
