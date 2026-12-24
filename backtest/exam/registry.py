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
import os
import re
import time
from collections import Counter
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence

import yaml

from backtest.exam import lock, purity
from backtest.exam.rules import DAT, RULES, Rules
from utils.atomic_io import write_json_atomic, write_text_atomic

IDEAS, MANIFEST, LOG = "research/exam/ideas", "research/exam/bars_manifest.json", "research/log.md"
ARCHIVE, FORWARD = "claude/ssi-bar-archive", "forward"         # nhánh lưu nến SSI; thư mục sổ chạy thử trên nhánh đó (`ledger.py`)
_COPY = "yard_log.jsonl"                              # bản của sổ sân tập ở thư mục state, git không đụng tới
YARD_LOG = "research/exam/yard_log.jsonl"          # sổ riêng của sân tập: mỗi lần `register` hay `try` đo là một dòng, kể cả bị từ chối
# mọi thư mục mà đường chấm import, cộng cấu hình và lịch nghỉ
CODE_DIRS = ("backtest", "brokers", "config", "core", "monitoring", "risk", "strategy", "utils")
_PACKAGES = {*CODE_DIRS, "feeds", "live", "recorder"}          # mọi gói Python nằm ở gốc repo
# strategy/base.py: máy chấm cũng import nó mà bộ soát không soát, nên phải đúng bản đã đọc (sha256, xuống dòng kiểu \\n)
BASE = "1933240ad6a311d7379572c02e156c7b6239a0f207f8f49f167078f46435e482"
MAX_FALSE_ALARM = 1.5
ALIKE = 0.8                                        # trùng từng này lệnh ở sân tập với một ý đã khoá thì phải nói cho người duyệt
YEARS = 2
_TEXTS = ("title", "kind", "reason", "source")
# research/log.md 23/12/2026, luật 2: "có" ở một câu ⇒ ý không vào phòng thi mà đi thẳng bước chạy thử trên phiên mới (`skips_exam`)
QUESTIONS = {"vn_data": "nguồn của ý đã dùng dữ liệu Việt Nam 2018–2025", "since_2023": "lý do của ý chỉ đúng từ 2023"}
_RULER = ("backtest", "contract", "risk", "session")            # khối cấu hình làm đổi cách chấm (phí và paper thì `room.exam_settings` ghim)
_ROW = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}")               # một dòng lần thử, đếm như `robustness.count_logged_trials`
_IDEA_ROW = re.compile(r"\| Phòng thi ý (\d{3}): ")
# những mục mà máy đọc trong một hồ sơ: thiếu mục nào cũng coi là hồ sơ hỏng
_PARTS = {"id", "title", "strategy", "min_per_day", "yard", "frozen", "seen", "registered", "approval"}
OVER = "đã quá hai năm kể từ ý thi đầu tiên mà chưa ý nào ĐẠT: dừng (CLAUDE.md mục 6b)"


class NotAllowed(RuntimeError):
    """Ý chưa đủ điều kiện. Lời báo nêu đúng điều thiếu."""


def _bytes(root: Path, *args: str) -> bytes:
    rc, out, err = lock.git(root, *args)
    if rc != 0:
        raise lock.Unsure(f"git {args[0]} lỗi: {err}")
    return out


def _git(root: Path, *args: str) -> str:
    return _bytes(root, *args).decode("utf-8", "replace")


def at(root: Path, commit: str, name: str) -> bytes:
    return _bytes(root, "show", f"{commit}:{name}")


def names(root: Path, commit: str, folder: str) -> list[str]:
    """Mọi file trong `folder` (hoặc chính file đó) ở `commit`."""
    return [n for n in _git(root, "ls-tree", "-r", "-z", "--name-only", commit, "--", folder).split("\0") if n]


def must_be_settled(root: Path) -> None:
    """Git đang rebase hay gộp dở thì `git push`, `git pull` đều không chạy và mọi lời báo khác chỉ sai đường: nói cách làm nốt hoặc bỏ."""
    marks = {"rebase-merge": "rebase", "rebase-apply": "rebase", "MERGE_HEAD": "merge", "CHERRY_PICK_HEAD": "cherry-pick"}
    paths = _git(root, "rev-parse", *(word for m in marks for word in ("--git-path", m))).splitlines()
    for path, what in zip(paths, marks.values()):
        if (Path(root) / path).exists():
            raise NotAllowed(f"git đang {what} dở: git status nêu file còn xung đột. Sửa xong thì git add file đó rồi git {what} --continue; "
                             f"muốn bỏ thì git {what} --abort")


def _read(root: Path, name: str) -> str:
    try:
        return (Path(root) / name).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise NotAllowed(f"{name} có đoạn không phải UTF-8 (ghi thêm bằng >> của PowerShell cũ thì thành vậy): nhờ AI ghi lại file đó") from None


# -------------------------------------------------------------------- code ----

def sources(root: Path, spec: str, commit: str = "HEAD", extra: Mapping[str, bytes] = {}) -> dict[str, bytes]:
    """{đường dẫn: mã nguồn trong `commit`} của file chứa ý, mọi `strategy.*` nó dùng và `strategy/__init__.py` (chạy khi import);
    trừ interface `strategy/base.py`. `extra`: file coi như đã nằm ở đó (ý đang thử ở sân tập)."""
    module, _, cls = spec.partition(":")
    out: dict[str, bytes] = {}
    todo = [module, "strategy.__init__"]
    while todo:
        m = todo.pop(0)
        name = m.replace(".", "/") + ".py"
        if m == "strategy.base" != module or name in out:
            continue
        if not re.fullmatch(r"strategy\.\w+", m, re.ASCII):
            raise NotAllowed(f"{m}: ý phải có dạng strategy.<file>:<Lớp> và chỉ dùng các file strategy/<tên>.py")
        if name not in extra and not names(root, commit, name):
            raise NotAllowed(f"chưa có {name} trong commit hiện tại. File AI viết ở phiên khác thì git pull --rebase, hoặc git switch sang "
                             "nhánh AI đã đẩy; file vừa viết ở đây thì commit")
        out[name] = code = extra.get(name) or at(root, commit, name)
        try:
            tree = purity.parse(code)
        except purity.Unreadable:                                  # `purity.problems` sẽ nêu
            continue
        if m == module and cls not in {n.name for n in tree.body if isinstance(n, ast.ClassDef)}:
            raise NotAllowed(f"strategy: không có lớp {cls!r} trong {name}")
        todo += [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("strategy.")]
    return out


def _folder_problems(root: Path, commit: str) -> list[str]:
    """Python chạy gói con hoặc file máy dịch sẵn THAY cho file .py cùng tên ⇒ trong strategy/ chỉ được có file <tên>.py."""
    files = names(root, commit, "strategy")
    lower = [n.lower() for n in files]
    out = [f"{n}: trong strategy/ chỉ được có file <tên>.py, không gói con" for n in files
           if not re.fullmatch(r"strategy/\w+\.py", n, re.ASCII)]
    out += [f"{n}: trùng tên với một file khác khi bỏ qua hoa thường" for n in files if lower.count(n.lower()) > 1]
    if hashlib.sha256(at(root, commit, "strategy/base.py").replace(b"\r\n", b"\n")).hexdigest() != BASE:
        out.append("strategy/base.py khác bản mà máy chấm biết")
    return out


def code_problems(root: Path, spec: str, commit: str = "HEAD", extra: Mapping[str, bytes] = {}) -> list[str]:
    files = sources(root, spec, commit, extra)
    own = frozenset().union(*map(purity.own_names, files.values()))
    out = _folder_problems(root, commit) + [f"{name} {why}" for name, code in files.items() for why in purity.problems(code, own)]
    if not out and (n := sum(map(purity.constants, files.values()))) > purity.MAX_CONSTANTS:
        out.append(f"{', '.join(files)}: {n} hằng số (số, chữ, ô của bảng; tối đa {purity.MAX_CONSTANTS}), giống bảng thuộc lòng hơn là một luật")
    return out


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


def bars_manifest(root: Path) -> dict:
    """Bản kê nến trong repo; chưa có hoặc hỏng thì `NotAllowed` nói cách lấy."""
    f = Path(root) / MANIFEST
    if not f.is_file():
        raise NotAllowed(f"chưa có bản kê nến {MANIFEST}: người dùng lập nó một lần trên máy sẽ thi (python -m backtest.exam bars manifest; "
                         "docs/phong_thi.md, bước 4). AI không tự làm")
    try:
        x = json.loads(f.read_bytes())
        if {"last_day", "months", "sha256"} <= {*x}:
            return x
    except (ValueError, TypeError):
        pass
    raise NotAllowed(f"{MANIFEST} bị hỏng, có thể vì gộp nhánh còn dở: nhờ AI lấy lại bản lành gần nhất (git log -- {MANIFEST}) rồi commit")


def _bars_hash(root: Path) -> str:
    x = bars_manifest(root)
    if x["last_day"] != RULES.last_day.isoformat():
        raise NotAllowed(f"bản kê nến phải tới hết {RULES.last_day}, đang dừng ở {x['last_day']}")
    return x["sha256"]


def clean(root: Path, but: tuple[str, ...] = ()) -> str:
    """Commit hiện tại, khi mọi thứ trên đĩa đúng là nó (trừ các file `but`)."""
    if bad := _dirty(root, but):
        raise NotAllowed("; ".join(bad))
    return _git(root, "rev-parse", "HEAD").strip()


def ready(root: Path, idea: str, spec: str) -> str:
    """Commit sẽ được đo ở sân tập. `NotAllowed` nêu mọi điều phải sửa trước: cây git bẩn, thiếu bản kê nến, code có đường tắt."""
    _file(root, idea), _bars_hash(root)
    commit = _git(root, "rev-parse", "HEAD").strip()
    if bad := _dirty(root, but=(f"{IDEAS}/{idea}.json", YARD_LOG)) + code_problems(root, spec, commit):
        raise NotAllowed("; ".join(bad))
    return commit


def trees(root: Path, commit: str) -> dict[str, str]:
    """Dấu của từng thư mục code và cấu hình ở `commit`."""
    return {d: _git(root, "rev-parse", f"{commit}:{d}").strip() for d in CODE_DIRS}


def _frozen(root: Path, commit: str) -> dict:
    return {"commit": commit, "trees": trees(root, commit), "bars": _bars_hash(root), "rules": _rules_hash()}


# --------------------------------------------------------------------- sổ ----

def _file(root: Path, idea: str) -> Path:
    if not lock.valid_id(idea):
        raise NotAllowed(f"mã ý phải từ 001 tới 024, nhận {idea!r}")
    return Path(root) / IDEAS / f"{idea}.json"


def parse(data: bytes, name: str) -> dict:
    """Hồ sơ một ý từ JSON, kể cả UTF-16 mà PowerShell cũ ghi ra. Hỏng (gộp nhánh còn dấu xung đột) hoặc thiếu mục thì nói rõ là file `name`."""
    try:
        x = json.loads(data)
        datetime.fromisoformat(saved_at(x)), datetime.fromisoformat(x["registered"])
        boxes = (x, _PARTS), (x["yard"], {"entries"}), (x["frozen"], {"trees", "bars", "rules"}), (x["approval"] or {"words"}, {"words"})
        if all(parts <= {*box} for box, parts in boxes):
            return x
    except (ValueError, KeyError, TypeError):
        pass
    raise NotAllowed(f"{name} bị hỏng, có thể vì gộp nhánh còn dở: nhờ AI sửa hoặc xoá file đó")


def load(root: Path, idea: str) -> Optional[dict]:
    f = _file(root, idea)
    return parse(f.read_bytes(), f"{IDEAS}/{idea}.json") if f.is_file() else None


def saved_at(x: Mapping) -> str:
    """Lúc đăng ký hoặc duyệt lần cuối, giờ VN. Chỉ để hiện và xếp thứ tự; bản nào thay bản nào thì xem `seen`, vì đồng hồ các máy lệch nhau."""
    return (x["approval"] or {"at": x["registered"]})["at"]


def card(x: Mapping) -> str:
    """Một bản của hồ sơ, đủ để người đọc phân biệt với bản khác cùng tên."""
    return f"“{x['title']}” ({x['strategy']}, đăng ký {datetime.fromisoformat(x['registered']):%H:%M %d/%m})"


def content_hash(x: Mapping) -> str:
    """Hash mọi thứ trừ lời duyệt."""
    return hashlib.sha256(json.dumps({k: v for k, v in x.items() if k != "approval"}, sort_keys=True,
                                     ensure_ascii=False).encode()).hexdigest()


def marks(x: Mapping) -> list[str]:
    """Dấu của một bản và, khi đã duyệt, dấu của bản đó kèm chính lời duyệt ấy. `seen` chép dấu của mọi bản có trên GitHub lúc đăng ký, nên một
    lời duyệt đến sau vẫn là điều chưa thấy."""
    h = content_hash(x)
    return [h, f"{h} duyệt {x['approval']['at']}"] if x["approval"] else [h]


def yard_problems(yard: Mapping, min_per_day: float, skips: object = "") -> list[str]:
    """Vì sao số đo sân tập này chưa đủ để đăng ký; [] = đủ. `skips` (`skips_exam`): ý sẽ gặp ba lần nhìn của bước chạy thử thay vì phòng thi, nên kiểu
    lãi lỗ đo theo phép thử đó: ít phiên hơn nên dễ bị "thắng nhỏ, hiếm khi thua to" đánh lừa hơn nhiều."""
    def ok(v, test) -> bool:
        return isinstance(v, (int, float)) and math.isfinite(v) and test(v)
    out = []
    if not ok(yard.get("net_adr"), lambda v: v > 0):
        out.append("lãi ròng ở sân tập phải dương")
    if not ok(yard.get("per_day"), lambda v: v >= min_per_day):
        out.append(f"phải có ít nhất {min_per_day:g} lệnh/phiên ở sân tập")
    if not ok(yard.get("busy"), lambda v: v >= RULES.busy_percent / 100):
        out.append(f"phải có lệnh ở ít nhất {RULES.busy_percent} % số phiên ở sân tập; kỳ thi cũng đòi chừng đó")
    if not ok(yard.get("false_alarm_new" if skips else "false_alarm"), lambda v: v <= MAX_FALSE_ALARM):
        out.append(f"kiểu lãi lỗ làm báo động giả{' ở bước chạy thử' if skips else ''} quá {MAX_FALSE_ALARM:g} lần mức định")
    return out


def _append(f: Path, lines: Iterable[str]) -> None:
    """Ghi thêm các dòng vào sổ. Dòng trước bị cụt (mất điện, trình soạn thảo bỏ dấu xuống dòng cuối) thì không để dòng mới dính vào nó."""
    for wait in (0.02, 0.1, 0.5, None):                            # Windows: chương trình khác có thể giữ file một lát
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a+b") as h:
                if h.seek(0, os.SEEK_END):
                    h.seek(-1, os.SEEK_END)
                    lines = [""] * (h.read(1) != b"\n") + [*lines]
                h.write("".join(f"{ln}\n" for ln in lines).encode("utf-8"))
            return
        except OSError as e:
            if wait is None:
                raise NotAllowed(f"{f}: không ghi được ({e.strerror}). Đóng chương trình đang mở nó rồi gõ lại") from None
            time.sleep(wait)


def log_yard(root: Path, idea: str, spec: str, commit: str, result: Mapping, today: date, state: Optional[Path] = None) -> None:
    """Thêm một dòng vào sổ sân tập, và một bản ở `state` để `gather` tìm lại. Không tăng `n_trials`, nhưng người duyệt thấy ý đã được đo bao
    nhiêu lần (`times_measured`)."""
    line = json.dumps({"date": today.isoformat(), "idea": idea, "strategy": spec, "commit": commit, **result}, ensure_ascii=False)
    for f in ([Path(state) / _COPY] if state else []) + [Path(root) / YARD_LOG]:
        _append(f, [line])


def _lines(text: str) -> list[str]:
    """Mỗi lần đo một dòng, bỏ dòng trống và dấu xung đột của git. Một dòng nằm ở cả hai bên của lần gộp nhánh vẫn là một lần đo."""
    return list(dict.fromkeys(ln.rstrip("\r") for ln in text.split("\n") if ln.startswith("{")))


def _yard_lines(root: Path) -> list[str]:
    return _lines(_read(root, YARD_LOG)) if (Path(root) / YARD_LOG).is_file() else []


def strays(place: lock.Place) -> list[str]:
    """Các lần đo mà máy này biết nhưng sổ ở đây chưa có: dòng ở nhánh chưa gộp, dòng đã commit rồi bị xoá, dòng vừa ghi thì `git checkout` hay
    `git stash` cuốn mất. Gọi sau khi tải mọi nhánh về (`run.branches`)."""
    root, copy = place.root, Path(place.state) / _COPY
    commits = dict.fromkeys(_git(root, "for-each-ref", "--format=%(objectname)", "refs/heads", "refs/remotes").split())
    there = [at(root, c, YARD_LOG).decode("utf-8", "replace") for c in commits if names(root, c, YARD_LOG)]
    there += [copy.read_text(encoding="utf-8", errors="replace")] if copy.is_file() else []
    here = {*_yard_lines(root)}
    return [ln for ln in dict.fromkeys(ln for text in there for ln in _lines(text)) if ln not in here]


def gather(place: lock.Place) -> None:
    """Sổ sân tập là một cuốn, lần đo nằm ở nhánh nào cũng vậy: chép `strays` vào sổ ở đây."""
    new, f = strays(place), Path(place.root) / YARD_LOG
    if new or f.exists():                                          # không có gì mới cũng mở thử: sổ hỏng thì biết ngay, chứ không sau vài phút đo
        _append(f, new)


def _measured(root: Path, more: Sequence[str] = ()) -> list[dict]:
    """Mọi lần đo trong sổ, thêm các dòng `more`. Dòng cụt cũng là một lần đo, chỉ không biết của ý nào."""
    out = []
    for line in (*_yard_lines(root), *more):
        try:
            x = json.loads(line)
        except ValueError:
            x = {}
        out.append({"idea": "", "strategy": line, **x})
    return out


def _tries(rows: Iterable[Mapping]) -> int:
    """Số lần thử: đo lại đúng code cũ trên đúng nến cũ thì ra đúng số cũ, không có thêm cơ may nào."""
    return len({(x["code"], x.get("bars")) if x.get("code") else i for i, x in enumerate(rows)})


def times_measured(root: Path, idea: str, spec: str, rule: str = "") -> int:
    """Số lần đã đo dưới số này, dưới số khác mà cũng là lớp `spec`, hoặc dưới tên và tham số khác mà cũng là luật `rule`."""
    return _tries(x for x in _measured(root) if x["idea"] == idea or spec in (x["strategy"], x.get("spec")) or (rule != "" and x.get("rule") == rule))


def yard_totals(root: Path, month: str = "", more: Sequence[str] = ()) -> dict[str, int]:
    """Đã đo bao nhiêu lần, bao nhiêu luật (bỏ tên và số), bao nhiêu kiểu: càng thử nhiều thì số đẹp ở sân tập càng dễ là may. `month`: chỉ một tháng,
    dạng 2027-01; `more`: các dòng chưa có trong sổ ở đây (`strays`)."""
    rows = [x for x in _measured(root, more) if str(x.get("date", "")).startswith(month)]
    return {"times": _tries(rows), "rules": len({x.get("rule") or x["strategy"] for x in rows}),
            "kinds": len({str(x["kind"]).strip(" .").casefold() for x in rows if x.get("kind")})}


def unanswered(text: Mapping[str, str]) -> list[str]:
    """Câu nào trong hai câu hỏi chưa có câu trả lời."""
    return [f"{what}? Trả lời --{k.replace('_', '-')} yes hoặc no" for k, what in QUESTIONS.items() if text.get(k) not in ("yes", "no")]


def skips_exam(x: Mapping) -> str:
    """Vì sao ý `x` không vào phòng thi mà đi thẳng bước chạy thử trên phiên mới (luật 2, 23/12/2026); "" = ý phải thi."""
    answers = x.get("answers") or {}
    return "; ".join(what for k, what in QUESTIONS.items() if answers.get(k) == "yes")


def register(root: Path, idea: str, spec: str, text: Mapping[str, str], yard: Mapping, min_per_day: float, now: datetime,
             commit: str, alike: Mapping[str, float] = {}, ruler: Iterable[str] = (), seen: Iterable[str] = (),
             off_template: Iterable[str] = ()) -> dict:
    """Ghi ý vào sổ khi đủ điều kiện, không thì `NotAllowed`. `yard` do máy đo ở sân tập trên bản chép của `commit` (lấy từ `ready`);
    `alike`, `ruler` và `off_template` là những điều phải nói với người duyệt (`lookalikes`, `ruler_changes`, `practice.off_template`); `seen`:
    `marks` của mọi bản khác của ý đang có trên GitHub, tức là các bản mà bản này thay."""
    f = _file(root, idea)
    clean = {k: " ".join(str(text.get(k) or "").split()) for k in _TEXTS}
    bad = [f"thiếu {k}" for k, v in clean.items() if not v]
    bad += unanswered(text) + code_problems(root, spec, commit) + yard_problems(yard, min_per_day, skips_exam({"answers": text}))
    if bad:
        raise NotAllowed("; ".join(bad))
    x = {"id": idea, **clean, "answers": {k: text[k] for k in QUESTIONS}, "strategy": spec, "min_per_day": min_per_day,
         "alike": dict(alike), "ruler": list(ruler), "off_template": list(off_template),
         "measured": times_measured(root, idea, spec, rule(root, spec, commit)), "tried": yard_totals(root), "yard": dict(yard),
         "frozen": _frozen(root, commit), "seen": sorted(seen), "registered": now.isoformat(timespec="seconds"), "approval": None}
    write_json_atomic(x, f)
    return x


def _logged(root: Path) -> list[str]:
    """Mọi dòng lần thử của research/log.md trên đĩa."""
    return [ln for ln in _read(root, LOG).splitlines() if _ROW.match(ln)]


def trials_used(root: Path, rules: Rules = RULES) -> int:
    """Số lượt đã trừ vào quỹ = mọi dòng lần thử trừ các lần cũ."""
    return len(_logged(root)) - rules.old_trials


def _trials(rows: Iterable[str]) -> Counter:
    """{lần thử: số lượt}. Dòng ở hai nhánh là một lần thử khi cùng số ý; ngoài bộ này thì cùng ngày và tên, trừ số cấu hình, vì gộp nhánh thường phải đánh
    số lại. Trong một nhánh, hai dòng cùng ngày cùng tên là hai lần thử; riêng dòng thừa của một ý thì `doubled` nói."""
    out: Counter = Counter()
    for row in rows:
        idea = _IDEA_ROW.search(row)
        out[idea[1] if idea else re.sub(r"cấu hình #\d+", "", "|".join(c.strip() for c in re.split(r"(?<!\\)\|", row)[1:3]))] += 1
    return Counter({t: 1 if lock.valid_id(t) else n for t, n in out.items()})


def _open(root: Path) -> dict[str, str]:
    """{ref: cách gọi} của các nhánh mà lần thử ở đó trừ vào quỹ: mọi nhánh trên GitHub chưa gộp về đây, rồi tới nhánh ở máy này còn commit chưa đẩy. Nhánh
    đã đẩy thì theo bản trên GitHub: người dùng gỡ dòng hay xoá nhánh ở đó rồi thì bản cũ ở máy này không được giữ lượt nữa."""
    github, mine = {}, {}
    for ln in _git(root, "for-each-ref", "--format=%(refname)%09%(symref)%09%(upstream:lstrip=3)%09%(upstream:track)", "--no-merged", "HEAD",
                   "refs/heads", "refs/remotes").splitlines():
        ref, alias, pushed_as, track = ln.split("\t")
        name = ref.split("/", 2)[2]
        if ref.startswith("refs/remotes/") and not alias:
            github[ref] = f"nhánh {name.split('/', 1)[1]}"
        elif not alias and (pushed_as, track) != (name, "[gone]") and _git(root, "rev-list", "-1", ref, "--not", "--remotes"):
            mine[ref] = f"nhánh {name} ở máy này (chưa đẩy lên; bỏ hẳn thì git branch -D {name})"
    return github | mine


def astray(root: Path) -> list[tuple[str, str]]:
    """[(lần thử, cách gọi nhánh)] của các lần thử chỉ có ở nhánh chưa gộp về đây: chúng cũng trừ vào quỹ. Gọi sau khi tải mọi nhánh về (`run.branches`).
    Nhánh có nhiều nhất được kể trước: nhánh tháng sau thường đi tiếp từ nhánh tháng trước."""
    here, told, out = _trials(_logged(root)), Counter(), []
    more = {said: _trials(_rows(root, ref)) - here for ref, said in _open(root).items() if names(root, ref, LOG)}
    for said in sorted(more, key=lambda s: -more[s].total()):
        out += [(trial, said) for trial in (more[said] - told).elements()]
        told |= more[said]
    return out


def where(lost: Iterable[tuple[str, str]]) -> str:
    """`astray` nói thành lời: "ý 004 và 2 lần thử khác ở nhánh x, 1 lần thử ở nhánh y"."""
    by: dict[str, list[str]] = {}
    for trial, branch in lost:
        by.setdefault(branch, []).append(trial)
    out = []
    for branch, trials in by.items():
        ideas = sorted(filter(lock.valid_id, trials))
        rest = len(trials) - len(ideas)
        out.append(" và ".join([f"ý {', '.join(ideas)}"] * bool(ideas) + [f"{rest} lần thử{' khác' * bool(ideas)}"] * bool(rest)) + f" ở {branch}")
    return ", ".join(out)


def no_room(root: Path, idea: str, rules: Rules = RULES) -> list[str]:
    """[] khi quỹ còn chỗ cho ý này. Dòng của chính nó không tính: duyệt lại thì không tốn thêm lượt."""
    here, lost = sum(_marker(idea) not in ln for ln in _logged(root)) - rules.old_trials, [x for x in astray(root) if x[0] != idea]
    more = f", chưa kể {where(lost)}" if lost else ""
    return [f"đã hết quỹ {rules.quota} ý: {LOG} có {here} lần thử mới{more}"] if here + len(lost) >= rules.quota else []


def away(root: Path, locks: Iterable[str]) -> list[str]:
    """Các ý đã trừ một lượt mà research/log.md ở đây không có dòng: duyệt hay thi ở nhánh khác, chưa gộp về."""
    rows = _logged(root)
    return [i for i in sorted(locks) if not any(_marker(i) in ln for ln in rows)]


def doubled(root: Path, commit: str = "") -> list[str]:
    """Các ý có hơn một dòng lần thử, trên đĩa hay ở `commit`: gộp hai nhánh cùng duyệt một ý thì hay giữ cả hai. Khoá rồi thì `conflicts` cấm bớt dòng,
    nên dòng thừa phải bỏ trước."""
    n = Counter(m[1] for ln in (_rows(root, commit) if commit else _logged(root)) if (m := _IDEA_ROW.search(ln)))
    return [f"{LOG} có {k} dòng lần thử của ý {i}, mỗi dòng trừ một lượt: xoá bớt, chỉ giữ một dòng" for i, k in sorted(n.items()) if k > 1]


def _marker(idea: str) -> str:
    return f"| Phòng thi ý {idea}: "


def _outdated(root: Path, x: Mapping) -> list[str]:
    """Thứ gì đã đổi từ lúc đăng ký: số đo ở sân tập không còn là của code này."""
    was, now = x["frozen"], _frozen(root, "HEAD")
    out = [f"thư mục {d}" for d in CODE_DIRS if was["trees"].get(d) != now["trees"][d]]
    out += [name for name, k in (("bản kê nến", "bars"), ("luật chấm", "rules")) if was[k] != now[k]]
    return [f"{', '.join(out)} khác bản đăng ký: đăng ký và duyệt lại, không tốn lượt"] if out else []


def approve(root: Path, idea: str, words: str, now: datetime, rules: Rules = RULES) -> None:
    """Ghi lời duyệt của người dùng và một dòng lần thử (mỗi ý đúng một dòng, duyệt lại thì thay dòng cũ)."""
    x = load(root, idea)
    if x is None:
        raise NotAllowed(f"ý {idea} chưa đăng ký")
    if not words.strip():
        raise NotAllowed("phải chép nguyên lời duyệt của người dùng")
    if bad := no_room(root, idea, rules) + _outdated(root, x):
        raise NotAllowed(bad[0])
    lines = [ln for ln in _read(root, LOG).splitlines() if _marker(idea) not in ln]
    rows = [i for i, ln in enumerate(lines) if _ROW.match(ln)]
    title = x["title"].replace("|", "/")
    how = f"nến 1 phút Entrade 2020 → 21/07/2025, một lần thi | — | p < {rules.window_alpha:.5f} mỗi cửa sổ | người dùng đã duyệt; kết quả ở " \
          f"tag `exam-result/{idea}`"
    if skips_exam(x):
        how = f"không thi, chạy thử thẳng trên phiên mới | — | p < {rules.idea_alpha / len(rules.looks):.5f} ở một trong {len(rules.looks)} lần " \
              f"nhìn, sau {' / '.join(map(str, rules.looks))} phiên | người dùng đã duyệt; sổ ở `{FORWARD}/{idea}.jsonl` trên nhánh `{ARCHIVE}`"
    lines.insert(rows[-1] + 1, f"| {now.date()} {_marker(idea)}{title} (`{x['strategy']}`) — cấu hình #{len(rows) + 1} | "
                               f"đóng băng trong `{IDEAS}/{idea}.json` | {how} |")
    write_text_atomic("\n".join(lines) + "\n", Path(root) / LOG)
    write_json_atomic({**x, "approval": {"at": now.isoformat(timespec="seconds"), "words": words.strip(), "of": content_hash(x)}}, _file(root, idea))


# ------------------------------------------------------------- trước khi thi ----

def obstacles(root: Path, idea: str, rules: Rules = RULES) -> list[str]:
    """Mọi lý do chưa được khoá ý này; [] = sẵn sàng. Không mở file nến nào."""
    x = load(root, idea)
    if x is None:
        return [f"ý {idea} chưa đăng ký"]
    out = _dirty(root)
    if why := skips_exam(x):
        out.append(f"ý {idea} không vào phòng thi ({why}): nó đi thẳng bước chạy thử, python -m backtest.exam forward (docs/chay_thu.md)")
    if x.get("id") != idea:
        out.append(f"file {idea}.json ghi mã {x.get('id')!r}")
    if not x.get("approval"):
        out.append(f"ý {idea} chưa được duyệt")
    elif x["approval"].get("of") != content_hash(x):
        out.append(f"ý {idea} bị sửa sau khi duyệt")
    out += _outdated(root, x) + yard_problems(x["yard"], x["min_per_day"]) + code_problems(root, x["strategy"])
    out += [f"{LOG} chưa có dòng lần thử của ý {i}" for i in away(root, [idea])]
    return out + doubled(root) + no_room(root, idea, rules)


def _bones(root: Path, spec: str, commit: str) -> tuple[str, set[str]]:
    """(bộ xương của file chứa ý, bộ xương của mọi file nó dùng)."""
    bones = []
    for name, code in sources(root, spec, commit).items():
        try:
            bones.append(purity.skeleton(code))
        except purity.Unreadable as e:
            raise NotAllowed(f"{name} {e}") from None
    return bones[0], set(bones)


def as_locked(root: Path, idea: str, x: Mapping) -> dict:
    """Hồ sơ của ý đã khoá, đọc từ chính commit đã khoá."""
    return parse(_bytes(root, "show", f"{x['commit']}:{IDEAS}/{idea}.json"), f"{IDEAS}/{idea}.json")


def rule(root: Path, spec: str, commit: str = "HEAD") -> str:
    """Dấu của file chính của ý sau khi bỏ tên và số."""
    return _bones(root, spec, commit)[0]


def _one_rule(a: tuple[str, set[str]], b: tuple[str, set[str]]) -> bool:
    """File chính của ý này là một file của ý kia, hoặc ngược lại, sau khi bỏ tên, số và chữ. File dùng chung đổi thế nào cũng không che được."""
    return a[0] in b[1] or b[0] in a[1]


def known_rules(root: Path) -> dict[str, str]:
    """{dấu của mỗi file mà một ý trong sổ dùng: số của ý đó}. Hồ sơ hay commit không đọc được ở đây thì bỏ qua: `register` mới là chỗ chặn."""
    out: dict[str, str] = {}
    for f in sorted((Path(root) / IDEAS).glob("0??.json")):
        try:
            x = load(root, f.stem)
            out |= dict.fromkeys(_bones(root, x["strategy"], x["frozen"]["commit"])[1], f.stem)
        except (NotAllowed, lock.Unsure):
            continue
    return out


def twins(root: Path, spec: str, commit: str, locks: Mapping[str, Mapping], words: Mapping[str, str]) -> list[str]:
    """Các ý ĐÃ CÓ CHỮ mang cùng luật với `spec` ở `commit`."""
    mine = _bones(root, spec, commit)
    return [i for i in sorted(words) if _one_rule(mine, _bones(root, as_locked(root, i, locks[i])["strategy"], locks[i]["commit"]))]


def twins_of_locked(root: Path, idea: str, was: Mapping, locks: Mapping[str, Mapping], words: Mapping[str, str]) -> list[str]:
    """Như `twins`, cho một ý đã khoá mà chưa có chữ."""
    return twins(root, as_locked(root, idea, was)["strategy"], was["commit"], locks, words)


def entangled(root: Path, idea: str, spec: str, locks: Mapping[str, Mapping], words: Mapping[str, str]) -> list[str]:
    """Ý khác trong sổ, CHƯA có chữ, mà `twins` sẽ coi là cùng một luật với `spec`: ý nào có chữ trước thì ý kia mất lượt. Hai luật khác hẳn
    cũng dính, khi ý này mượn một hàm ở file chính của ý kia. Riêng một luật đã khoá mà máy chấm hỏng thì được đi lại bằng số mới."""
    mine, out = _bones(root, spec, "HEAD"), []
    for f in sorted((Path(root) / IDEAS).glob("0??.json")):
        i, commit = f.stem, locks[f.stem]["commit"] if f.stem in locks else "HEAD"
        if i == idea or i in words:
            continue
        x = as_locked(root, i, locks[i]) if i in locks else load(root, i)                  # hồ sơ vừa đăng ký có thể chưa commit
        try:
            theirs = _bones(root, x["strategy"], commit)
        except NotAllowed:                                         # file của ý đó không còn ở đây, hoặc đang hỏng: nó tự bị chặn, sửa xong mới
            continue                                               # đăng ký lại được, và lúc đó phép so này được làm từ phía nó
        if _one_rule(mine, theirs) and not (i in locks and mine[0] == theirs[0]):
            theirs_wins = f"xoá {IDEAS}/{idea}.json" if _file(root, idea).is_file() else f"đăng ký lại bằng số {i}"
            one = "" if i in locks else (f". Cùng một luật thì chỉ giữ một số: giữ số {i} thì {theirs_wins}, giữ số {idea} thì xoá "
                                         f"{IDEAS}/{i}.json, rồi commit")
            out.append(f"{spec} và ý {i} (chưa có chữ) chung một file luật, so sau khi bỏ tên và số: ý nào có chữ trước thì ý kia không thi được "
                       f"nữa. Hai luật khác nhau thì chép hàm dùng chung vào file riêng của từng ý{one}")
    return out


def _rows(root: Path, commit: str) -> list[str]:
    return [ln for ln in _git(root, "show", f"{commit}:{LOG}").splitlines() if _ROW.match(ln)]


def has_row(root: Path, commit: str, idea: str) -> bool:
    """research/log.md ở `commit` có dòng lần thử của ý, tức là ý đã trừ một lượt trong quỹ."""
    return any(_marker(idea) in ln for ln in _rows(root, commit))


def _unmerged(root: Path) -> list[str]:
    """Các nhánh, ở máy này và đã tải từ GitHub, có commit mà HEAD chưa có."""
    return _git(root, "for-each-ref", "--format=%(if)%(symref)%(then)%(else)%(refname:short)%(end)", "--no-merged", "HEAD", "refs/heads",
                "refs/remotes").split()


def _row_back(root: Path, idea: str, commit: str) -> str:
    """Lấy lại dòng lần thử của một ý đã khoá: gộp nhánh đang có nó, hoặc chép từ commit đã khoá (dòng ở đây bị sửa, hay nhánh kia không còn)."""
    for ref in _unmerged(root):
        if names(root, ref, LOG) and has_row(root, ref, idea):
            return f"nó đang ở nhánh khác, git merge {ref}"
    return f"trả lại nguyên dòng đó, lấy từ git show {commit[:12]}:{LOG}"


def _config(root: Path, commit: str) -> dict:
    return yaml.safe_load(_bytes(root, "show", f"{commit}:config/settings.yaml"))


def conflicts(root: Path, spec: str, locks: Mapping[str, Mapping], words: Mapping[str, str]) -> list[str]:
    """So ý mới (ở HEAD) với mọi ý đã khoá: sổ lần thử phải còn đủ, luật chấm không được đổi giữa chừng, và không phải một luật ĐÃ THI
    mặc áo mới. Ý đã khoá mà chưa có chữ thì được đăng ký lại. Sổ lần thử đọc từ đĩa: `register` và `run` đòi cây git sạch, còn `approve` thì ghi thêm
    vào chính file đó, nên một dòng vừa chép lại mà chưa commit cũng tính."""
    now, exam, out = _logged(root), _config(root, "HEAD").get("exam") or {}, []
    for idea, x in sorted(locks.items()):
        was = _config(root, x["commit"]).get("exam") or {}
        if not any(_marker(idea) in ln for ln in now):
            out.append(f"{LOG} không có dòng nào chứa '{_marker(idea)}' của ý đã khoá, nên quỹ đang đếm thiếu: {_row_back(root, idea, x['commit'])}")
        elif len(now) < len(_rows(root, x["commit"])):
            out.append(f"{LOG} có ít lần thử hơn lúc khoá ý {idea}")
        if as_locked(root, idea, x)["frozen"]["rules"] != _rules_hash() or any(exam.get(k) != was.get(k) for k in ("fill_cost", "stop_fill")):
            out.append(f"luật chấm, exam.fill_cost hoặc exam.stop_fill khác lúc khoá ý {idea}: thước đo không được đổi giữa chừng")
    return out + [f"{spec} là cùng một luật với ý {i} đã thi hoặc đã chạy thử (đổi tên, đổi số, bọc thêm vỏ hoặc import file của ý đó); mỗi luật "
                  "một lần. Khác thật thì viết phần khác đó vào file chính của ý" for i in twins(root, spec, "HEAD", locks, words)]


def ruler_changes(root: Path, locks: Mapping[str, Mapping]) -> list[str]:
    """Code và cấu hình của máy chấm đã đổi gì từ lúc khoá ý gần nhất. Được phép, nhưng người duyệt phải biết."""
    if not locks:
        return []
    idea, last = max(locks.items(), key=lambda kv: datetime.fromisoformat(kv[1]["time"]))
    there = last["commit"]
    dirs = [d for d in CODE_DIRS if d != "strategy"]
    out = [n for n in _git(root, "diff", "--name-only", "-z", there, "HEAD", "--", *dirs).split("\0") if n and n != "config/settings.yaml"]
    if as_locked(root, idea, last)["frozen"]["bars"] != _bars_hash(root):
        out.append(f"{MANIFEST}: ý này chấm trên kho nến khác ý {idea}")
    was, now = ({f"{part}.{k}": v for part in _RULER for k, v in (_config(root, c).get(part) or {}).items()} for c in (there, "HEAD"))
    return out + [f"config/settings.yaml: {k} {was.get(k)} → {now.get(k)}" for k in sorted({*was, *now}) if was.get(k) != now.get(k)]


def lookalikes(root: Path, idea: str, entries: Iterable[str], locks: Mapping[str, Mapping]) -> dict[str, float]:
    """{ý khác, đã khoá hay còn chờ: tỉ lệ lệnh sân tập trùng ngày và chiều}, từ `ALIKE` trở lên. Chỉ để báo: hai ý theo đà khác nhau
    thật cũng có thể trùng."""
    others = {f.stem: load(root, f.stem) for f in (Path(root) / IDEAS).glob("0??.json") if f.stem != idea}
    others |= {i: as_locked(root, i, x) for i, x in locks.items() if i != idea}
    mine, out = set(entries), {}
    for i, x in sorted(others.items()):
        theirs = set(x["yard"]["entries"])
        share = len(mine & theirs) / max(1, min(len(mine), len(theirs)))
        if share >= ALIKE:
            out[i] = round(share, 2)
    return out


def time_is_up(locks: Mapping[str, Mapping], results: Mapping[str, str], today: date) -> bool:
    """Luật dừng: quá hai năm kể từ ý thi đầu tiên mà chưa ý nào ĐẠT."""
    if not locks or DAT in results.values():
        return False
    first = min(datetime.fromisoformat(x["time"]).date() for x in locks.values())
    return (today.year, today.month, today.day) > (first.year + YEARS, first.month, first.day)
