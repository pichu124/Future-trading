"""Sổ ý: `research/exam/ideas/<mã>.json`, mỗi ý một file nằm trong git. Không chứa con số nào của phòng thi.

Trước khi thi: `ready` (cây git sạch, code không có đường tắt; trả về commit sẽ đo ở sân tập) → `register` (đóng băng đúng commit
đó cùng cấu hình, bản kê nến, luật chấm) → `approve` (ghi lời duyệt của người dùng, thêm một dòng vào bảng lần thử của
research/log.md) → `obstacles` và `conflicts` phải rỗng ngay trước khi khoá. Đăng ký lại trước khi khoá thì miễn phí, nhưng phải
duyệt lại.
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
from typing import Iterable, Mapping, Optional

import yaml

from backtest.exam import lock, purity
from backtest.exam.rules import DAT, RULES, Rules
from backtest.robustness import count_logged_trials
from core.settings import REPO_ROOT
from utils.atomic_io import write_json_atomic, write_text_atomic

IDEAS, MANIFEST, LOG = "research/exam/ideas", "research/exam/bars_manifest.json", "research/log.md"
YARD_LOG = "research/exam/yard_log.jsonl"          # sổ riêng của sân tập: mỗi lần `register` đo là một dòng, kể cả bị từ chối
# mọi thư mục mà đường chấm import, cộng cấu hình và lịch nghỉ
CODE_DIRS = ("backtest", "brokers", "config", "core", "monitoring", "risk", "strategy", "utils")
_PACKAGES = {*CODE_DIRS, "feeds", "live", "recorder"}          # mọi gói Python nằm ở gốc repo
# strategy/base.py: máy chấm cũng import nó mà bộ soát không soát, nên phải đúng bản đã đọc (sha256, xuống dòng kiểu \\n)
BASE = "1933240ad6a311d7379572c02e156c7b6239a0f207f8f49f167078f46435e482"
MAX_FALSE_ALARM = 1.5
ALIKE = 0.8                                        # trùng từng này lệnh ở sân tập với một ý đã khoá thì phải nói cho người duyệt
YEARS = 2
_TEXTS = ("title", "kind", "reason", "source")
_ROW = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}")


class NotAllowed(RuntimeError):
    """Ý chưa đủ điều kiện. Lời báo nêu đúng điều thiếu."""


def _bytes(root: Path, *args: str) -> bytes:
    rc, out, err = lock.git(root, *args)
    if rc != 0:
        raise NotAllowed(f"git {args[0]} lỗi: {err}")
    return out


def _git(root: Path, *args: str) -> str:
    return _bytes(root, *args).decode("utf-8", "replace")


# -------------------------------------------------------------------- code ----

def sources(root: Path, spec: str, commit: str = "HEAD") -> dict[str, bytes]:
    """{đường dẫn: mã nguồn trong `commit`} của file chứa ý, mọi `strategy.*` nó dùng và `strategy/__init__.py` (chạy khi import);
    trừ interface `strategy/base.py`."""
    module, _, cls = spec.partition(":")
    out: dict[str, bytes] = {}
    todo = [module, "strategy.__init__"]
    while todo:
        m = todo.pop(0)
        name = m.replace(".", "/") + ".py"
        if m == "strategy.base" != module or name in out:
            continue
        rc, code, _ = lock.git(root, "show", f"{commit}:{name}") if re.fullmatch(r"strategy\.\w+", m, re.ASCII) else (1, b"", "")
        if rc != 0:
            raise NotAllowed(f"{m}: ý phải có dạng strategy.<file>:<Lớp> và chỉ dùng các file strategy/<tên>.py đã commit")
        out[name] = code
        try:
            tree = ast.parse(code)
        except (SyntaxError, ValueError):                          # `purity.problems` sẽ nêu
            continue
        if m == module and cls not in {n.name for n in tree.body if isinstance(n, ast.ClassDef)}:
            raise NotAllowed(f"strategy: không có lớp {cls!r} trong {name}")
        todo += [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("strategy.")]
    return out


def _folder_problems(root: Path, commit: str) -> list[str]:
    """Python chạy gói con hoặc file máy dịch sẵn THAY cho file .py cùng tên ⇒ trong strategy/ chỉ được có file <tên>.py."""
    names = [n for n in _git(root, "ls-tree", "-r", "-z", "--name-only", commit, "--", "strategy").split("\0") if n]
    lower = [n.lower() for n in names]
    out = [f"{n}: trong strategy/ chỉ được có file <tên>.py, không gói con" for n in names
           if not re.fullmatch(r"strategy/\w+\.py", n, re.ASCII)]
    out += [f"{n}: trùng tên với một file khác khi bỏ qua hoa thường" for n in names if lower.count(n.lower()) > 1]
    if hashlib.sha256(_bytes(root, "show", f"{commit}:strategy/base.py").replace(b"\r\n", b"\n")).hexdigest() != BASE:
        out.append("strategy/base.py khác bản mà máy chấm biết")
    return out


def code_problems(root: Path, spec: str, commit: str = "HEAD") -> list[str]:
    return _folder_problems(root, commit) + [f"{name} {why}" for name, code in sources(root, spec, commit).items()
                                             for why in purity.problems(code)]


def _shadows(root: Path) -> list[str]:
    """Module mà Python chạy THAY bản thật: `python -m backtest.exam` tìm ở gốc repo trước thư viện, và trong một thư mục thì file
    máy dịch sẵn đứng trước file .py. `git status` không nêu những thứ .gitignore bỏ qua."""
    out = [p for p in sorted(Path(root).iterdir()) if p.suffix.lower() in (".py", ".pyw", ".pyc", ".pyd", ".so")
           or (p.name not in _PACKAGES and p.is_dir() and any(p.glob("__init__.*")))]
    out += [p for d in CODE_DIRS for p in sorted((Path(root) / d).rglob("*")) if p.suffix.lower() in (".pyd", ".so")]
    return [f"{p.relative_to(root).as_posix()} sẽ chạy thay module cùng tên: dời nó khỏi repo" for p in out]


def _dirty(root: Path, but: tuple[str, ...] = ()) -> list[str]:
    """File đang theo dõi bị sửa, file lạ trong thư mục code hoặc sổ ý, file bị giấu khỏi `git status`, module nằm sai chỗ; bỏ qua
    các file `but`."""
    ours = tuple(f"{d}/" for d in CODE_DIRS) + ("research/exam/",)
    out = [f"chưa commit: {ln[3:]}" for ln in _git(root, "status", "--porcelain", "--untracked-files=all").splitlines()
           if (not ln.startswith("??") or ln[3:].strip('"').startswith(ours)) and ln[3:] not in but]
    # `ls-files -v`: chữ thường = assume-unchanged, S = skip-worktree
    return out + _shadows(root) + [f"bị giấu khỏi git status: {ln[2:]}" for ln in _git(root, "ls-files", "-v").splitlines()
                                   if ln[0].islower() or ln[0] == "S"]


def _rules_hash() -> str:
    return hashlib.sha256(json.dumps(asdict(RULES), default=str, sort_keys=True).encode()).hexdigest()


def _bars_hash(root: Path) -> str:
    f = Path(root) / MANIFEST
    if not f.is_file():
        raise NotAllowed(f"chưa có bản kê nến {MANIFEST} (python -m backtest.exam bars manifest)")
    x = json.loads(f.read_text(encoding="utf-8"))
    if x["last_day"] != RULES.last_day.isoformat():
        raise NotAllowed(f"bản kê nến phải tới hết {RULES.last_day}, đang dừng ở {x['last_day']}")
    return x["sha256"]


def ready(root: Path, idea: str, spec: str) -> str:
    """Commit sẽ được đo ở sân tập. `NotAllowed` nêu mọi điều phải sửa trước: cây git bẩn, thiếu bản kê nến, code có đường tắt."""
    _file(root, idea), _bars_hash(root)
    commit = _git(root, "rev-parse", "HEAD").strip()
    if bad := _dirty(root, but=(f"{IDEAS}/{idea}.json", YARD_LOG)) + code_problems(root, spec, commit):
        raise NotAllowed("; ".join(bad))
    return commit


def _frozen(root: Path, commit: str) -> dict:
    return {"commit": commit, "trees": {d: _git(root, "rev-parse", f"{commit}:{d}").strip() for d in CODE_DIRS},
            "bars": _bars_hash(root), "rules": _rules_hash()}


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


def log_yard(root: Path, idea: str, spec: str, commit: str, result: Mapping, today: date) -> None:
    """Thêm một dòng vào sổ sân tập. Không tăng `n_trials`, nhưng người duyệt thấy ý đã được đo bao nhiêu lần."""
    f = Path(root) / YARD_LOG
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a", encoding="utf-8", newline="\n") as h:
        h.write(json.dumps({"date": today.isoformat(), "idea": idea, "strategy": spec, "commit": commit, **result}, ensure_ascii=False) + "\n")


def register(root: Path, idea: str, spec: str, text: Mapping[str, str], yard: Mapping, min_per_day: float, today: date,
             commit: str, alike: Mapping[str, float] = {}) -> dict:
    """Ghi ý vào sổ khi đủ điều kiện, không thì `NotAllowed`. `yard` do máy đo ở sân tập trên bản chép của `commit` (lấy từ `ready`)."""
    f = _file(root, idea)
    clean = {k: " ".join(str(text.get(k) or "").split()) for k in _TEXTS}
    bad = [f"thiếu {k}" for k, v in clean.items() if not v]
    bad += code_problems(root, spec, commit) + _yard_problems(yard, min_per_day)
    if bad:
        raise NotAllowed("; ".join(bad))
    x = {"id": idea, **clean, "strategy": spec, "min_per_day": min_per_day, "alike": dict(alike), "yard": dict(yard),
         "frozen": _frozen(root, commit), "registered": today.isoformat(), "approval": None}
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
    was, now = x["frozen"], _frozen(root, "HEAD")
    out += [f"thư mục {d} khác bản đăng ký" for d in CODE_DIRS if was["trees"].get(d) != now["trees"][d]]
    out += [f"{name} khác bản đăng ký" for name, k in (("bản kê nến", "bars"), ("luật chấm", "rules")) if was[k] != now[k]]
    out += _yard_problems(x["yard"], x["min_per_day"]) + code_problems(root, x["strategy"])
    log = (Path(root) / LOG).read_text(encoding="utf-8")
    if not any(_ROW.match(ln) and _marker(idea) in ln for ln in log.splitlines()):
        out.append(f"{LOG} chưa có dòng lần thử của ý {idea}")
    if trials_used(root, rules) > rules.quota:
        out.append(f"đã hết quỹ {rules.quota} ý: {LOG} có {trials_used(root, rules)} lần thử mới")
    return out


def _bones(root: Path, spec: str, commit: str) -> set[str]:
    return {purity.skeleton(code) for code in sources(root, spec, commit).values()}


def _rows(root: Path, commit: str) -> int:
    return sum(bool(_ROW.match(ln)) for ln in _git(root, "show", f"{commit}:{LOG}").splitlines())


def _costs(root: Path, commit: str):
    return yaml.safe_load(_bytes(root, "show", f"{commit}:config/settings.yaml")).get("exam")


def conflicts(root: Path, spec: str, locks: Mapping[str, Mapping], words: Mapping[str, str]) -> list[str]:
    """So ý mới (ở HEAD) với mọi ý đã khoá, đọc từ chính commit đã khoá: sổ lần thử không được ngắn đi, thước chấm không được đổi giữa
    chừng, và không phải một luật ĐÃ THI được đổi tên, đổi số hay bọc thêm vỏ. Ý đã khoá mà chưa có chữ thì được đăng ký lại."""
    mine, out = _bones(root, spec, "HEAD"), []
    for idea, x in sorted(locks.items()):
        there = x["commit"]
        old = json.loads(_git(root, "show", f"{there}:{IDEAS}/{idea}.json"))
        if _rows(root, "HEAD") < _rows(root, there):
            out.append(f"{LOG} có ít lần thử hơn lúc khoá ý {idea}")
        if old["frozen"]["rules"] != _rules_hash() or _costs(root, "HEAD") != _costs(root, there):
            out.append(f"luật chấm, exam.fill_cost hoặc exam.stop_fill khác lúc khoá ý {idea}: thước đo không được đổi giữa chừng")
        if idea in words:
            theirs = _bones(root, old["strategy"], there)
            if mine <= theirs or theirs <= mine:
                out.append(f"{spec} là cùng một luật với ý {idea} đã thi (đổi tên, đổi số hoặc bọc thêm vỏ); mỗi luật thi một lần")
    return out


def lookalikes(root: Path, entries: Iterable[str], locks: Mapping[str, Mapping]) -> dict[str, float]:
    """{ý đã khoá: tỉ lệ lệnh sân tập trùng ngày và chiều}, từ `ALIKE` trở lên. Chỉ để báo: hai ý theo đà khác nhau thật cũng có thể trùng."""
    mine, out = set(entries), {}
    for idea, x in sorted(locks.items()):
        old = set(json.loads(_git(root, "show", f"{x['commit']}:{IDEAS}/{idea}.json"))["yard"]["entries"])
        share = len(mine & old) / max(1, min(len(mine), len(old)))
        if share >= ALIKE:
            out[idea] = round(share, 2)
    return out


def time_is_up(locks: Mapping[str, Mapping], results: Mapping[str, str], today: date) -> bool:
    """Luật dừng: quá hai năm kể từ ý thi đầu tiên mà chưa ý nào ĐẠT."""
    if not locks or DAT in results.values():
        return False
    first = min(datetime.fromisoformat(x["time"]).date() for x in locks.values())
    return (today.year, today.month, today.day) > (first.year + YEARS, first.month, first.day)
