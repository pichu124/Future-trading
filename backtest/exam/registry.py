"""Sổ ý: `research/exam/ideas/<mã>.json`, mỗi ý một file nằm trong git. Không chứa con số nào của phòng thi.

Ba bước trước khi thi: `register` (máy kiểm điều kiện, đóng băng code + cấu hình + bản kê nến + luật) → `approve` (ghi lời
duyệt của người dùng, thêm một dòng vào bảng lần thử của research/log.md) → `obstacles` phải rỗng ngay trước khi khoá.
Đăng ký lại trước khi khoá thì miễn phí, nhưng phải duyệt lại.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import re
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Mapping, Optional

from backtest.exam import lock, purity
from backtest.exam.rules import DAT, RULES, Rules
from backtest.robustness import count_logged_trials
from core.settings import REPO_ROOT
from utils.atomic_io import write_json_atomic, write_text_atomic

IDEAS, MANIFEST, LOG = "research/exam/ideas", "research/exam/bars_manifest.json", "research/log.md"
# mọi thư mục mà đường chấm import, cộng cấu hình và lịch nghỉ
CODE_DIRS = ("backtest", "brokers", "config", "core", "monitoring", "risk", "strategy", "utils")
MAX_FALSE_ALARM = 1.5
YEARS = 2
_TEXTS = ("title", "kind", "reason", "source")
_ROW = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}")


class NotAllowed(RuntimeError):
    """Ý chưa đủ điều kiện. Lời báo nêu đúng điều thiếu."""


def _git(root: Path, *args: str) -> str:
    rc, out, err = lock.git(root, *args)
    if rc != 0:
        raise NotAllowed(f"git {args[0]} lỗi: {err}")
    return out.decode("utf-8", "replace")


# -------------------------------------------------------------------- code ----

def _module_file(root: Path, module: str) -> Path:
    return Path(root) / (module.replace(".", "/") + ".py")


def sources(root: Path, spec: str) -> dict[str, str]:
    """{đường dẫn: mã nguồn} của file chứa ý và mọi `strategy.*` nó dùng, trừ interface `strategy/base.py`."""
    module, _, cls = spec.partition(":")
    if not re.fullmatch(r"strategy(\.\w+)+", module) or not cls or not _module_file(root, module).is_file():
        raise NotAllowed(f"chiến lược phải có dạng strategy.<file>:<Lớp> và file phải có thật, nhận {spec!r}")
    out: dict[str, str] = {}
    todo = [module]
    while todo:
        m = todo.pop(0)
        f = _module_file(root, m)
        name = f.relative_to(root).as_posix()
        if m == "strategy.base" or name in out or not f.is_file():
            continue
        out[name] = f.read_text(encoding="utf-8")
        try:
            tree = ast.parse(out[name])
        except SyntaxError:
            continue                                               # `purity.problems` sẽ nêu
        todo += [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("strategy.")]
    main = ast.parse(next(iter(out.values()))) if not purity.problems(next(iter(out.values()))) else None
    if main is not None and not any(isinstance(n, ast.ClassDef) and n.name == cls for n in main.body):
        raise NotAllowed(f"strategy: không có lớp {cls} trong {next(iter(out))}")
    return out


def code_problems(root: Path, spec: str) -> list[str]:
    return [f"{name} {why}" for name, text in sources(root, spec).items() for why in purity.problems(text)]


def _dirty(root: Path) -> list[str]:
    """File đang theo dõi bị sửa, file lạ trong thư mục code, và file bị giấu khỏi `git status`."""
    out = [f"chưa commit: {ln[3:]}" for ln in _git(root, "status", "--porcelain", "--untracked-files=all").splitlines()
           if not ln.startswith("??") or ln[3:].strip('"').split("/")[0] in CODE_DIRS]
    # `ls-files -v`: chữ thường = assume-unchanged, S = skip-worktree
    return out + [f"bị giấu khỏi git status: {ln[2:]}" for ln in _git(root, "ls-files", "-v").splitlines()
                  if ln[0].islower() or ln[0] == "S"]


def _rules_hash() -> str:
    return hashlib.sha256(json.dumps(asdict(RULES), default=str, sort_keys=True).encode()).hexdigest()


def _bars_hash(root: Path) -> str:
    f = Path(root) / MANIFEST
    if not f.is_file():
        raise NotAllowed(f"chưa có bản kê nến {MANIFEST} (python -m backtest.exam bars manifest)")
    return json.loads(f.read_text(encoding="utf-8"))["sha256"]


def _frozen(root: Path, spec: str) -> dict:
    trees = {d: _git(root, "rev-parse", f"HEAD:{d}").strip() for d in CODE_DIRS}
    return {"commit": _git(root, "rev-parse", "HEAD").strip(), "trees": trees, "bars": _bars_hash(root),
            "rules": _rules_hash(), "skeleton": purity.skeleton(next(iter(sources(root, spec).values())))}


# --------------------------------------------------------------------- sổ ----

def _file(root: Path, idea: str) -> Path:
    if not lock.valid_id(idea):
        raise NotAllowed(f"mã ý phải từ 001 tới 024, nhận {idea!r}")
    return Path(root) / IDEAS / f"{idea}.json"


def load(root: Path, idea: str) -> Optional[dict]:
    f = _file(root, idea)
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


def content_hash(x: Mapping) -> str:
    """Hash mọi thứ trừ lời duyệt."""
    return hashlib.sha256(json.dumps({k: v for k, v in x.items() if k != "approval"}, sort_keys=True,
                                     ensure_ascii=False).encode()).hexdigest()


def _yard_problems(yard: Mapping, min_per_day: float) -> list[str]:
    def ok(v, test) -> bool:
        return isinstance(v, (int, float)) and math.isfinite(v) and test(v)
    out = []
    if not ok(yard.get("net_adr"), lambda v: v > 0):
        out.append("lãi ròng ở sân tập phải dương")
    if not ok(yard.get("per_day"), lambda v: v >= min_per_day):
        out.append(f"phải có ít nhất {min_per_day:g} lệnh/phiên ở sân tập")
    if not ok(yard.get("false_alarm"), lambda v: v <= MAX_FALSE_ALARM):
        out.append(f"kiểu lãi lỗ làm báo động giả quá {MAX_FALSE_ALARM:g} lần mức định")
    return out


def register(root: Path, idea: str, spec: str, text: Mapping[str, str], yard: Mapping, min_per_day: float, today: date) -> dict:
    """Ghi ý vào sổ khi đủ điều kiện, không thì `NotAllowed`. `yard` do máy tính ở sân tập, không phải người gõ."""
    f = _file(root, idea)
    clean = {k: " ".join(str(text.get(k) or "").split()) for k in _TEXTS}
    bad = [f"thiếu {k}" for k, v in clean.items() if not v]
    bad += _dirty(root) + code_problems(root, spec) + _yard_problems(yard, min_per_day)
    if bad:
        raise NotAllowed("; ".join(bad))
    x = {"id": idea, **clean, "strategy": spec, "min_per_day": min_per_day, "yard": dict(yard), "frozen": _frozen(root, spec),
         "registered": today.isoformat(), "approval": None}
    write_json_atomic(x, f)
    return x


def trials_used(root: Path, rules: Rules = RULES) -> int:
    """Số lượt đã trừ vào quỹ = mọi dòng lần thử trong research/log.md trừ các lần cũ."""
    return count_logged_trials(Path(root) / LOG) - rules.old_trials


def _marker(idea: str) -> str:
    return f"| Phòng thi ý {idea}: "


def approve(root: Path, idea: str, words: str, today: date, rules: Rules = RULES) -> None:
    """Ghi lời duyệt của người dùng và một dòng lần thử (mỗi ý đúng một dòng, duyệt lại thì thay dòng cũ)."""
    x = load(root, idea)
    if x is None:
        raise NotAllowed(f"ý {idea} chưa đăng ký")
    if not words.strip():
        raise NotAllowed("phải chép nguyên lời duyệt của người dùng")
    f = Path(root) / LOG
    lines = [ln for ln in f.read_text(encoding="utf-8").splitlines() if _marker(idea) not in ln]
    rows = [i for i, ln in enumerate(lines) if _ROW.match(ln)]
    if len(rows) + 1 - rules.old_trials > rules.quota:
        raise NotAllowed(f"đã hết quỹ {rules.quota} ý (research/log.md 23/12/2026)")
    title = x["title"].replace("|", "/")
    lines.insert(rows[-1] + 1, f"| {today.isoformat()} {_marker(idea)}{title} (`{x['strategy']}`) — cấu hình #{len(rows) + 1} | "
                               f"đóng băng trong `{IDEAS}/{idea}.json` | nến 1 phút Entrade 2020 → 21/07/2025, một lần thi | "
                               f"— | p < {rules.window_alpha:.5f} mỗi cửa sổ | người dùng đã duyệt; kết quả ở tag "
                               f"`exam-result/{idea}` |")
    write_text_atomic("\n".join(lines) + "\n", f)
    write_json_atomic({**x, "approval": {"date": today.isoformat(), "words": words.strip(), "of": content_hash(x)}}, _file(root, idea))


# ------------------------------------------------------------- trước khi thi ----

def obstacles(root: Path, idea: str, rules: Rules = RULES) -> list[str]:
    """Mọi lý do chưa được khoá ý này; [] = sẵn sàng. Không mở file nến nào."""
    x = load(root, idea)
    if x is None:
        return [f"ý {idea} chưa đăng ký"]
    out = _dirty(root)
    if x.get("id") != idea:
        out.append(f"file {idea}.json ghi mã {x.get('id')!r}")
    if not x.get("approval"):
        out.append(f"ý {idea} chưa được duyệt")
    elif x["approval"].get("of") != content_hash(x):
        out.append(f"ý {idea} bị sửa sau khi duyệt")
    was, now = x["frozen"], _frozen(root, x["strategy"])
    out += [f"thư mục {d} khác bản đăng ký" for d in CODE_DIRS if was["trees"].get(d) != now["trees"][d]]
    out += [f"{name} khác bản đăng ký" for name, k in (("bản kê nến", "bars"), ("luật chấm", "rules"), ("bộ xương luật", "skeleton"))
            if was[k] != now[k]]
    out += _yard_problems(x["yard"], x["min_per_day"]) + code_problems(root, x["strategy"])
    log = (Path(root) / LOG).read_text(encoding="utf-8")
    if not any(_ROW.match(ln) and _marker(idea) in ln for ln in log.splitlines()):
        out.append(f"{LOG} chưa có dòng lần thử của ý {idea}")
    if trials_used(root, rules) > rules.quota:
        out.append(f"đã hết quỹ {rules.quota} ý: {LOG} có {trials_used(root, rules)} lần thử mới")
    return out


def time_is_up(locks: Mapping[str, Mapping], results: Mapping[str, str], today: date) -> bool:
    """Luật dừng: quá hai năm kể từ ý thi đầu tiên mà chưa ý nào ĐẠT."""
    if not locks or DAT in results.values():
        return False
    first = min(datetime.fromisoformat(x["time"]).date() for x in locks.values())
    return (today.year, today.month, today.day) > (first.year + YEARS, first.month, first.day)
