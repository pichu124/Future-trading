"""Sân tập: thử nhiều ý một lượt, mỗi ý một file trong research/exam/yard/<YYYY-MM>/. Hướng dẫn: docs/san_tap.md.

    python -m backtest.exam try research/exam/yard/2027-01

Đo bằng máy chấm của commit hiện tại, chỉ trên nến sân tập. Mỗi lần đo là một dòng trong sổ riêng (`registry.YARD_LOG`): không tăng
`n_trials`, và không bao giờ là bằng chứng. Bỏ hai phép soi chậm (nhìn trước, nhớ mức giá); `register` đo lại từ đầu, có đủ hai phép đó.
"""
from __future__ import annotations

import ast
import hashlib
import os
import re
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Mapping, Sequence

from backtest.exam import lock, purity, registry
from backtest.exam import run as runner
from backtest.exam.registry import NotAllowed

FOLDER = "research/exam/yard"
WORKERS = max(1, min(4, (os.cpu_count() or 2) - 1))            # chừa một nhân cho máy
_HEADER = {"kind": "Kiểu", "reason": "Lý do", "source": "Nguồn"}
_NUMBERS = ("side", "threshold", "hold", "stop_adr")
_WHOLE = ("side", "hold", "history_days")
# strategy/template.py mà người dùng duyệt một lần (sha256, xuống dòng kiểu \n). Đổi khuôn thì hỏi người dùng trước, rồi mới sửa số này
TEMPLATE = "55e375a3de56c595c9d08015772695ca874f57610c87d02f42c67a001995f17d"


@dataclass(frozen=True)
class Try:
    path: str                                                  # file trong FOLDER
    name: str                                                  # chỗ máy đo thấy nó: strategy/<tên>.py
    spec: str
    code: bytes
    note: Mapping                                              # phần của dòng sổ không phải số đo


def header(doc: str) -> dict[str, str]:
    """Tên ý ở dòng đầu, rồi ba mục `Kiểu:`, `Lý do:`, `Nguồn:`; mục dài thì viết tiếp ở các dòng dưới. Thiếu thì để trống."""
    out, at = dict.fromkeys(("title", *_HEADER), ""), "title"
    for line in doc.splitlines():
        for key, word in _HEADER.items():
            if line.strip().startswith(word + ":"):
                at, line = key, line.split(":", 1)[1]
                break
        out[at] = f"{out[at]} {line.strip()}".strip()
    return out


def off_template(root: Path, commit: str, code: bytes) -> list[str]:
    """Những chỗ ý không chỉ là một hàm tín hiệu và bốn số chạy qua khuôn chung; [] = đúng khuôn. `try` không đo ý như vậy, `register` thì phải
    nói cho người duyệt. `code` là file chính của ý, đọc được (`purity.parse`)."""
    frame, tree, out = registry.at(root, commit, "strategy/template.py").replace(b"\r\n", b"\n"), purity.parse(code), []
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    if len(classes) != 1:
        return [f"phải có đúng một lớp, đang có {len(classes)}"]
    idea, = classes
    origin = [n.module for n in tree.body if isinstance(n, ast.ImportFrom) for a in n.names if (a.asname or a.name) == "Template"]
    if [ast.unparse(b) for b in idea.bases] != ["Template"] or origin != ["strategy.template"]:
        return [f"lớp {idea.name} không kế thừa Template (strategy/template.py)"]
    if hashlib.sha256(frame).hexdigest() != TEMPLATE:
        return ["strategy/template.py khác bản người dùng đã duyệt"]
    parts, = (n.body for n in purity.parse(frame).body if isinstance(n, ast.ClassDef))
    ours = {x.target.id if isinstance(x, ast.AnnAssign) else x.name for x in parts if isinstance(x, (ast.AnnAssign, ast.FunctionDef))}
    ours = (ours | {"__init__"}) - {"signal", "morning"}                                                       # hai hàm này là phần của ý
    given = {x.target.id: x.value for x in idea.body if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name) and x.value}
    loose = {t.id: x.value for x in idea.body if isinstance(x, ast.Assign) for y in x.targets for t in ast.walk(y) if isinstance(t, ast.Name)}
    names = {x.name for x in idea.body if isinstance(x, ast.FunctionDef)} | {*loose}
    knobs = (*_NUMBERS, "history_days")
    out += [] if any(ast.unparse(d).startswith("dataclass") for d in idea.decorator_list) else ["thiếu @dataclass ngay trên dòng class"]
    out += [] if "signal" in names else ["thiếu hàm signal"]
    out += [f"viết kèm kiểu: `{n}: {'int' if n in _WHOLE else 'float'} = {ast.unparse(loose[n])}`" for n in knobs if n in loose]
    out += [f"thiếu số {n}, viết trong lớp: `{n}: {'int' if n in _WHOLE else 'float'} = …`" for n in _NUMBERS if n not in {*given, *loose}]
    out += [f"số {n} phải viết thẳng ra, không qua một tên khác" for n in knobs
            if any(isinstance(x, ast.Name) for x in ast.walk(given.get(n, ast.Constant(0))))]
    out += [f"đặt lại {n}, phần của khuôn" for n in sorted((names | {*given}) & ours - {*knobs})]
    return out + [f"dòng {n.lineno}: sửa .{n.attr}, phần của khuôn; trường của mình thì đặt tên khác" for n in ast.walk(tree)
                  if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load) and n.attr in ours]


def _read(root: Path, path: str, commit: str) -> tuple[Try, list[str]]:
    """Một ý và mọi thứ phải sửa trước khi đo."""
    stem = path.rsplit("/", 1)[-1][:-len(".py")]
    name, code = f"strategy/{stem}.py", registry.at(root, commit, path)
    try:
        tree = purity.parse(code)
    except purity.Unreadable as e:
        return Try(path, name, "", code, {}), [str(e)]
    text, bad = header(ast.get_docstring(tree) or ""), []
    bad += [] if text["title"] else ["thiếu tên ý ở dòng đầu của file"]
    bad += [f"thiếu dòng '{word}: …' ở đầu file" for key, word in _HEADER.items() if not text[key]]
    bad += off_template(root, commit, code)
    idea = next((n for n in tree.body if isinstance(n, ast.ClassDef)), None)
    if idea is None:
        return Try(path, name, "", code, {}), bad
    spec = f"strategy.{stem}:{idea.name}"
    numbers = {n.target.id: ast.unparse(n.value) for n in idea.body
               if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id in _NUMBERS and n.value}
    note = {"spec": spec, "title": text["title"], "kind": text["kind"], "rule": purity.skeleton(code), "code": hashlib.sha256(code).hexdigest(),
            "numbers": numbers}
    try:
        bad += registry.code_problems(root, spec, commit, {name: code})
    except NotAllowed as e:                                    # tên file lạ, hoặc import một file chưa có
        bad.append(str(e))
    return Try(path, name, spec, code, note), bad


def ideas(root: Path, what: Sequence[Path], commit: str) -> list[Try]:
    """Mọi ý trong các file, thư mục `what` ở `commit`. Một ý có lỗi thì cả lượt dừng, trước khi đo."""
    base, paths = Path(root).resolve(), []
    for w in what:
        full = Path(w).resolve()
        inside = full.relative_to(base).as_posix() if full.is_relative_to(base) else ""
        found = [p for p in registry.names(root, commit, inside) if p.endswith(".py")] if f"{inside}/".startswith(FOLDER + "/") else []
        if not found:
            raise NotAllowed(f"{w}: không có file .py nào đã commit. Ý ở sân tập nằm trong {FOLDER}/<YYYY-MM>/<tên>.py")
        paths += [p for p in found if p not in paths]
    taken = {n.lower(): n for n in registry.names(root, commit, "strategy")}
    read, bad = [_read(root, p, commit) for p in paths], []
    for x, why in read:
        if x.name.lower() in taken:
            why = [f"đã có {taken[x.name.lower()]}. Ý đã chuyển sang đó thì đo bằng register; ý khác thì đặt tên khác", *why]
        if twins := [y.path for y, _ in read if y is not x and y.name.lower() == x.name.lower()]:
            why = [f"trùng tên file với {', '.join(twins)}", *why]
        bad += [f"{x.path}: {'; '.join(why)}"] if why else []
    if bad:
        raise NotAllowed("Chưa đo ý nào, sửa các file này trước rồi commit:\n" + "\n".join(bad))
    return [x for x, _ in read]


def _short(said: str, name: str) -> str:
    """Lời báo dài là một traceback: dòng cuối nói lỗi gì, và lỗi nằm ở dòng nào trong file của ý."""
    lines = re.findall(rf'[/\\]{re.escape(name.rsplit("/", 1)[-1])}", line (\d+)', said)
    return (f"dòng {lines[-1]}: " if lines else "") + said.splitlines()[-1]


def measure(place: lock.Place, todo: Sequence[Try], store: Path, commit: str, note) -> dict[str, dict]:
    """Đo song song; xong ý nào thì gọi `note(ý, số đo)` ngay, để dừng giữa chừng không mất các ý đã đo."""
    halt, out = threading.Event(), {}

    def one(x: Try) -> dict:
        if halt.is_set():
            return {}
        try:
            got = runner.measure(tree, x.spec, store, "quick", stop=halt.is_set)
            return {k: v for k, v in got.items() if k != "entries"}
        except NotAllowed as e:
            return {"refused": _short(str(e).removeprefix("sân tập: "), x.name)}
    with tempfile.TemporaryDirectory(prefix="phong-thi-", ignore_cleanup_errors=True) as tmp:
        tree = Path(tmp)
        runner.export(place, commit, tree)
        for x in todo:
            (tree / x.name).write_bytes(x.code)
        with ThreadPoolExecutor(WORKERS) as pool:
            try:
                jobs = {x.path: pool.submit(one, x) for x in todo}
                while len(out) < len(todo):
                    for x in todo:
                        if x.path not in out and jobs[x.path].done():
                            out[x.path] = jobs[x.path].result()
                            note(x, out[x.path])
                    time.sleep(0.05)                           # chờ từng nhịp: Windows không ngắt được một lần chờ khoá dài
            finally:
                halt.set()                                     # Ctrl+C hay một việc hỏng ⇒ dừng luôn các việc kia
    return out


def table(todo: Sequence[Try], got: Mapping[str, Mapping], min_per_day: float, known: Mapping[str, str] = {}) -> list[str]:
    """Một dòng mỗi ý, theo thứ tự đưa vào, không xếp theo lãi. `known`: `registry.known_rules`."""
    wide = max(len(x.name) for x in todo) - len("strategy/.py") + 1
    out = [f"{'ý':<{wide}} lệnh/phiên  phiên có lệnh  lãi ròng (ADR)  báo động giả"]
    for x in todo:
        r, stem = got[x.path], x.name[len("strategy/"):-len(".py")]
        if "refused" in r:
            out.append(f"{stem:<{wide}} {r['refused']}")
            continue
        bad, like, good = registry.yard_problems(r, min_per_day), known.get(x.note["rule"]), "đủ điều kiện đăng ký"
        if registry.yard_problems(r, min_per_day, "không thi"):    # báo động giả ở ba lần nhìn của bước chạy thử, ý không thi mới bị đo theo số này
            good += f" để thi (ý không vào phòng thi thì chưa: báo động giả ở bước chạy thử {r['false_alarm_new']:.2f}, quá {registry.MAX_FALSE_ALARM:g})"
        out.append(f"{stem:<{wide}} {r['per_day']:>10.2f}  {r['busy']:>13.0%}  {r['net_adr']:>+14.1f}  {r['false_alarm']:>12.2f}  "
                   + ("; ".join(bad) or good + (f", nhưng cùng một luật với ý {like} trong sổ" if like else "")))
    return out


def run(place: lock.Place, what: Sequence[Path], store: Path, min_per_day: float, now: datetime, say=print) -> int:
    root = place.root
    commit = registry.clean(root, but=(registry.YARD_LOG,))
    todo = ideas(root, what, commit)
    registry.gather(place)
    say(f"Đang đo {len(todo)} ý ở sân tập…")
    got = measure(place, todo, store, commit,
                  lambda x, result: registry.log_yard(root, "", x.path, commit, {**x.note, **result}, now.date(), place.state))
    n, why = registry.yard_totals(root), Counter("refused" in r or bool(registry.yard_problems(r, min_per_day)) for r in got.values())
    for line in table(todo, got, min_per_day, registry.known_rules(root)):
        say(line)
    say(f"{why[False]}/{len(todo)} ý đủ điều kiện đăng ký. Sân tập tới nay: {n['times']} lần đo, {n['rules']} luật, {n['kinds']} kiểu.")
    say(f"Số ở sân tập không phải bằng chứng. Đã ghi vào {registry.YARD_LOG}; nhớ commit.")
    return 0
