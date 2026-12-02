"""Bounded edits are kept only when the interpreter matches the test."""

from ai_error_explainer.analysis.mutations import propose_edits


def _edits(source: str, name: str, args: list, **kwargs):
    return propose_edits(
        source,
        name,
        args,
        expected=kwargs.get("expected"),
        expect_raise=kwargs.get("expect_raise"),
        coroutine_expected=kwargs.get("coroutine_expected", False),
        missing_name=kwargs.get("missing_name"),
    )


def test_discount_uses_the_remainder_not_a_fitted_divisor() -> None:
    source = "def calculate_discount(price, discount):\n    return price * discount / 100\n"
    edits = _edits(source, "calculate_discount", [100, 20], expected=80)
    assert edits
    assert edits[0].family == "percent_remainder"
    assert "price -" in edits[0].new_source
    assert all(edit.family != "constant_fit" for edit in edits)
    assert "discount amount" in edits[0].rationale


def test_operator_condition_return_slice_and_method() -> None:
    average = _edits("def average(total, count):\n    return total - count\n", "average", [10, 2], expected=5)
    assert average[0].family == "operator_swap"
    assert "total / count" in average[0].new_source

    grade = _edits(
        'def grade(score):\n    if score >= 60:\n        return "fail"\n    return "pass"\n',
        "grade",
        [80],
        expected="pass",
    )
    assert grade[0].family == "inverted_condition"
    assert "score < 60" in grade[0].new_source

    total = _edits(
        "def total(xs):\n    result = 0\n    for x in xs:\n        result = result + x\n",
        "total",
        [[1, 2, 3]],
        expected=6,
    )
    assert total[0].family == "missing_return"
    assert "return result" in total[0].new_source

    sliced = _edits(
        "def first_n(items, n):\n    return items[: n - 1]\n",
        "first_n",
        [[1, 2, 3, 4], 3],
        expected=[1, 2, 3],
    )
    assert sliced[0].family == "off_by_one"
    assert "items[:n]" in sliced[0].new_source
    assert all("* 1" not in edit.new_source and "- 0" not in edit.new_source for edit in sliced)

    text = _edits(
        "def normalize(text):\n    return text.upper()\n",
        "normalize",
        ["AbC"],
        expected="abc",
    )
    assert text[0].family == "method_swap"
    assert ".lower()" in text[0].new_source


def test_str_cast_default_exception_import_and_async() -> None:
    label = _edits(
        'def label(count):\n    return count + " items"\n',
        "label",
        [3],
        expected="3 items",
    )
    assert label[0].family == "str_cast"
    assert "str(count)" in label[0].new_source
    assert 'str(" items")' not in label[0].new_source

    shipping = _edits(
        "def shipping(weight, base=10):\n    return base + weight\n",
        "shipping",
        [2],
        expected=7,
    )
    assert shipping[0].family == "default_fit"
    assert "base=5" in shipping[0].new_source

    age = _edits(
        "def parse_age(raw):\n    try:\n        return int(raw)\n    except ValueError:\n        return None\n",
        "parse_age",
        ["nope"],
        expect_raise="ValueError",
    )
    assert age[0].family == "propagate_exception"
    assert "except" not in age[0].new_source

    area = _edits(
        "def area(radius):\n    return math.pi * radius * radius\n",
        "area",
        [2],
        expected=__import__("math").pi * 4,
        missing_name="math",
    )
    assert area[0].family == "missing_import"
    assert area[0].new_source.startswith("import math\n")

    double = _edits(
        "def double(n):\n    return n * 2\n",
        "double",
        [2],
        expected=4,
        coroutine_expected=True,
    )
    assert double[0].family == "async_wrapper"
    assert double[0].new_source.startswith("async def double")


def test_constant_fit_is_offered_when_no_structural_edit_matches() -> None:
    edits = _edits("def scale(x):\n    return x + 1\n", "scale", [4], expected=8)
    assert len(edits) == 1
    assert edits[0].family == "constant_fit"
    assert "x + 4" in edits[0].new_source
    assert "numeric constant" in edits[0].summary
