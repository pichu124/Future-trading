"""Chữ và số trong các tin gửi người dùng."""
from __future__ import annotations


def vn(x: float, sign: bool = False) -> str:
    """Số kiểu Việt, nhiều nhất hai chữ số lẻ, bỏ số 0 thừa: 200,5; −35,25. `sign`: số dương có dấu +."""
    x = round(x, 2)
    text = f"{abs(x):.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return ("−" if x < 0 else "+" if sign and x > 0 else "") + text
