from discount import calculate_discount


def test_calculate_discount():
    assert calculate_discount(100, 20) == 80


def test_zero_discount_keeps_the_price():
    assert calculate_discount(50, 0) == 50
