from grading import grade


def test_grade_pass():
    assert grade(80) == "pass"
