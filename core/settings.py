"""Nạp và kiểm tra cấu hình (config/settings.yaml, config/holidays.yaml).

Quy ước: giá trị `null` trong YAML nghĩa là CHƯA ĐIỀN. Code cần giá trị đó gọi
`require("fees.broker_fee_vnd_per_contract")` — thiếu thì ném `MissingSetting`
thay vì tự đoán (CLAUDE.md mục 2).

Chạy `python -m core.settings` để in danh sách khoá còn thiếu.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Iterator, Mapping

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS_PATH = REPO_ROOT / "config" / "settings.yaml"
DEFAULT_HOLIDAYS_PATH = REPO_ROOT / "config" / "holidays.yaml"


class MissingSetting(KeyError):
    """Khoá cấu hình chưa điền (null) hoặc không tồn tại."""


class BadSettings(ValueError):
    """File cấu hình viết sai; lời báo nêu file và chỗ sai."""


class Settings:
    """Bọc dict cấu hình, truy cập bằng đường dẫn chấm: `s.get("risk.max_contracts")`."""

    def __init__(self, data: Mapping[str, Any]):
        self._data = dict(data or {})

    @property
    def raw(self) -> dict:
        return self._data

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, Mapping) or part not in node:
                return default
            node = node[part]
        return default if node is None else node

    def require(self, dotted: str) -> Any:
        value = self.get(dotted)
        if value is None:
            raise MissingSetting(
                f"Chưa điền '{dotted}' trong config/settings.yaml — "
                "điền giá trị thật trước khi chạy module này."
            )
        return value

    def missing(self) -> list[str]:
        """Mọi khoá lá đang là null (chưa điền)."""
        return [k for k, v in _walk(self._data) if v is None]

    def path(self, dotted: str) -> Path:
        """Đường dẫn trong settings; tương đối thì tính từ gốc repo."""
        p = Path(self.require(dotted))
        return p if p.is_absolute() else REPO_ROOT / p


def _walk(node: Mapping[str, Any], prefix: str = "") -> Iterator[tuple[str, Any]]:
    for key, value in node.items():
        dotted = f"{prefix}{key}"
        if isinstance(value, Mapping):
            yield from _walk(value, dotted + ".")
        else:
            yield dotted, value


def _read(p: Path, loader: type) -> dict:
    try:
        with open(p, encoding="utf-8") as fh:
            return yaml.load(fh, Loader=loader) or {}
    except UnicodeDecodeError:                                          # PowerShell 5.1 ghi file bằng `>`
        raise BadSettings(f"{p} không phải UTF-8: lưu lại bằng UTF-8 rồi gõ lại") from None
    except yaml.YAMLError as e:
        marks = (getattr(e, "context_mark", None), getattr(e, "problem_mark", None))                  # chỗ sai, rồi chỗ yaml chịu thua
        lines = "–".join(map(str, sorted({m.line + 1 for m in marks if m})))
        raise BadSettings(f"{p}: gõ sai ở dòng {lines}, hoặc còn dấu gộp nhánh (<<<<<<<). Sửa rồi gõ lại") from None


def load_settings(path: Path | str | None = None) -> Settings:
    return Settings(_read(Path(path) if path else DEFAULT_SETTINGS_PATH, yaml.SafeLoader))


def load_holidays(path: Path | str | None = None) -> dict[date, str]:
    """{ngày: mô tả}, mỗi dòng kiểu `2027-02-08: Tết`, có dấu nháy hay không cũng được."""
    p = Path(path) if path else DEFAULT_HOLIDAYS_PATH
    if not p.exists():
        return {}
    out: dict[date, str] = {}
    for key, desc in _read(p, yaml.BaseLoader).items():                 # mọi thứ giữ nguyên chữ đã gõ
        try:
            out[date.fromisoformat(key)] = desc
        except ValueError:
            raise BadSettings(f"{p}: '{key}' không phải một ngày viết kiểu 2027-02-08. Sửa rồi gõ lại") from None
    return out


def main() -> int:
    s = load_settings()
    missing = s.missing()
    if not missing:
        print("✅ settings.yaml đã điền đủ.")
        return 0
    print(f"⚠️  Còn {len(missing)} khoá chưa điền trong config/settings.yaml:")
    for key in missing:
        print(f"   - {key}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
