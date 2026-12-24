"""Test cho utils/text.py: số viết kiểu Việt trong các tin gửi người dùng."""
import pytest

from utils.text import vn


@pytest.mark.parametrize("x, out", [(200.5, "200,5"), (20.05, "20,05"), (200, "200"), (100.0, "100"), (-35.25, "−35,25"), (0.0, "0"),
                                    (-0.001, "0"), (1234.567, "1234,57")])
def test_a_plain_number(x, out):
    assert vn(x) == out


@pytest.mark.parametrize("x, out", [(12.0, "+12"), (-12.0, "−12"), (0.0, "0"), (0.004, "0")])
def test_a_result_carries_its_sign(x, out):
    assert vn(x, sign=True) == out
