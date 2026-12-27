import pytest

from app.main import score_prediction


@pytest.mark.parametrize(
    ("predicted", "actual", "expected"),
    [
        ("6-10", "6-10", 10),
        ("0-5", "6-10", 3),
        ("6-10", "11+", 3),
        ("0-5", "11+", 0),
    ],
)
def test_prediction_scoring(predicted: str, actual: str, expected: int):
    assert score_prediction(predicted, actual) == expected
