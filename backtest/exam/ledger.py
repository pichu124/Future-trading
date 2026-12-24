"""Sổ chạy thử trên phiên mới, mỗi ý một file `forward/<mã>.jsonl` trên nhánh lưu nến của GitHub. Hướng dẫn: docs/chay_thu.md.

Nhánh đó chỉ có dữ liệu, không gộp vào đâu và không ai xoá, nên sổ không mất theo nhánh code, và đứng ở nhánh nào cũng đọc được đúng một cuốn. Máy tự ghi:
mỗi lần một commit thường ở đầu nhánh, không ép, không đụng tới cây làm việc. Sổ chỉ dài thêm. Bản nào lên GitHub trước là bản đúng, bản sau phải nối dài nó.

Đổi dạng các dòng thì những sổ đang chạy đọc không được nữa: thêm mục mới thì được, đừng đổi tên hay bỏ mục cũ.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from itertools import zip_longest
from typing import Mapping, Optional, Sequence

from backtest.exam import lock
from backtest.exam.registry import ARCHIVE, FORWARD, NotAllowed

BEFORE, PLAYED, SHORT, GONE = "nạp trước", "đã chơi", "chưa đủ lịch sử", "thiếu dữ liệu"
YES, NOT_YET, NO, BROKE = "XÁC NHẬN", "CHƯA", "KHÔNG XÁC NHẬN", "CODE HỎNG"
_HEAD = {"start", "from", "commit", "content", "alpha", "looks"}
_KINDS = {"day", "state", "contract", "bars"}, {"look", "day", "p", "net_adr", "trades", "word"}, {"closed", "word", "contract", "bars"}
Rows = list[dict]


@dataclass(frozen=True)
class Book:
    """Sổ của một ý: bản đúng, lúc dòng đầu lên GitHub, và vì sao bản đang nằm trên nhánh không dùng được ("" = nó chính là bản đúng)."""
    rows: Rows
    began: str = ""
    trouble: str = ""


def name(idea: str) -> str:
    return f"{FORWARD}/{idea}.jsonl"


def vn(day) -> str:
    return f"{date.fromisoformat(str(day)):%d/%m/%Y}"


def where(row: Mapping) -> str:
    return "dòng đầu" if "start" in row else f"phiên {vn(row.get('day') or row.get('closed'))}"


def parse(data: bytes) -> Optional[Rows]:
    """Các dòng của sổ; None khi cụt, hỏng hoặc không phải sổ."""
    try:
        rows = [json.loads(ln) for ln in data.decode("utf-8").splitlines()]
        head, *rest = rows
        for day in (head["start"], head["from"], *(r["closed"] if "closed" in r else r["day"] for r in rest)):
            date.fromisoformat(day)
        sound = _HEAD <= {*head} and all(any(kind <= {*r} for kind in _KINDS) and ("trades" in r or r.get("state") != PLAYED) for r in rest)
        return rows if sound else None
    except (ValueError, TypeError, KeyError):
        return None


# ------------------------------------------------------------------- đọc ----

def books(place: lock.Place, there: Mapping[str, str]) -> dict[str, Book]:
    """{mã ý: sổ} theo mọi bản từng có trên nhánh lưu nến, kể cả sổ đã bị xoá khỏi nhánh. `there`: `run.branches`."""
    if ARCHIVE not in there:
        return {}
    tip, at = lock.must(place, "log", "-1", "--format=%H %cI", there[ARCHIVE]).decode().split()
    now = {file: sha for file, (_, _, sha) in _entries(place, tip, FORWARD).items()}
    past = lock.history(place, [tip], FORWARD) + [(tip, at, file, sha) for file, sha in now.items()]      # bản chỉ có trong một lần gộp nhánh
    past = [x for x in past if x[3].strip("0")]
    data, out = dict(zip((x[3] for x in past), lock.blobs(place, [x[3] for x in past]))), {}
    for idea in sorted({x[2].removeprefix(f"{FORWARD}/").removesuffix(".jsonl") for x in past}):
        if lock.valid_id(idea):
            mine = [(commit, at, parse(data[sha])) for commit, at, file, sha in past if file == name(idea)]
            if book := _book(idea, mine, data[now[name(idea)]] if name(idea) in now else None):
                out[idea] = book
    return out


def _book(idea: str, past: Sequence[tuple[str, str, Optional[Rows]]], now: Optional[bytes]) -> Optional[Book]:
    best: Rows = []
    began = commit = ""
    for c, at, rows in past:
        if rows and rows[:len(best)] == best:
            began, commit, best = began or at, c, rows
    mine = parse(now) if now is not None else None
    if not best:                                                   # chưa bao giờ có dòng đầu: chỉ là một file lạ
        return None if now is None else Book([], trouble=f"{name(idea)} trên nhánh {ARCHIVE} không đọc được, và chưa từng có bản nào đọc được: xoá file "
                                             "đó khỏi nhánh, commit rồi push")
    if mine == best:
        return Book(best, began)
    what = "đã bị xoá" if now is None else "không đọc được" if mine is None else \
        f"khác bản đã lên đó trước, từ {where(next(a or b for a, b in zip_longest(best, mine) if a != b))}"
    return Book(best, began, f"{name(idea)} trên nhánh {ARCHIVE} {what}. Bản lên GitHub trước là bản đúng. Trả nó lại: trong thư mục của nhánh đó gõ git pull, "
                             f"git checkout {commit[:12]} -- {name(idea)}, rồi commit và push")


def progress(rows: Sequence[Mapping]) -> dict:
    """Sổ đang ở đâu, chỉ các số được phép nói hằng tuần: không có lãi lỗ."""
    head, n = rows[0], Counter(r.get("state") for r in rows)
    word = rows[-1].get("word", NOT_YET)
    return {"start": head["start"], "last": max((r["day"] for r in rows if "state" in r), default=None), "played": n[PLAYED],
            "trades": sum(r["trades"] for r in rows if r.get("state") == PLAYED), "missing": n[GONE], "short": n[SHORT],
            "left": {k: k - n[PLAYED] for k in head["looks"] if k > n[PLAYED] and word == NOT_YET}, "word": None if word == NOT_YET else word}


def status(rows: Sequence[Mapping]) -> str:
    """`progress` bằng lời."""
    x = progress(rows)
    out = f"chạy thử từ {vn(x['start'])}, đã chơi {x['played']} phiên, {x['trades']} lệnh"
    out += "".join(f"; {what} {n} phiên" for what, n in ((GONE, x["missing"]), (SHORT, x["short"])) if n)
    if x["word"]:
        return f"{out}; {x['word']}, đã đóng sổ"
    (look, left), *more = x["left"].items()
    return f"{out}; còn {left} phiên tới lần nhìn sau {look} phiên" + "".join(f", {n} tới lần sau {k}" for k, n in more)


def taken(all_books: Mapping[str, Book]) -> tuple[dict[str, dict], dict[str, str]]:
    """(khoá, chữ) của mọi ý có sổ, cùng dạng với `lock.locked` và `lock.results`: mỗi ý chiếm một số và một lượt như ý đã khoá, và chiếm cả luật của nó.
    Riêng code hỏng thì chưa ai biết luật đó ra sao, nên sửa xong được đi lại bằng số mới."""
    mine = {i: (b, progress(b.rows)["word"]) for i, b in all_books.items() if b.rows}
    return ({i: {"commit": b.rows[0]["commit"], "time": b.began} for i, (b, _) in mine.items()},
            {i: word or "đang chạy thử" for i, (_, word) in mine.items() if word != BROKE})


# ------------------------------------------------------------------- ghi ----

def append(place: lock.Place, idea: str, was: Rows, new: Rows, keep: str) -> None:
    """Nối `new` vào sổ trên GitHub. Phép thử duy nhất là nhánh trên GitHub đang có gì, không phải lời báo của `git push`. `was`: cuốn sổ mà `new` được tính ra
    từ đó; nơi khác vừa ghi điều khác thì bỏ, không ghi đè.

    `keep`: commit chứa code đã đóng băng, được nối vào nhánh này cùng với dòng đầu. Nhờ vậy nhánh code có bị gộp kiểu squash rồi xoá thì commit đó vẫn còn
    trên GitHub."""
    new, said = json.loads(json.dumps(new)), ""
    for i in range(place.tries + 1):
        if i > 1:
            place.wait(2.0 ** (i - 1))
        ref = f"refs/remotes/{place.remote}/{ARCHIVE}"
        lock.must(place, "fetch", "-q", "--no-tags", place.remote, f"+refs/heads/{ARCHIVE}:{ref}", timeout=600)
        tip = lock.must(place, "rev-parse", ref).decode().strip()
        there = _entries(place, tip, FORWARD).get(name(idea))
        data = lock.blobs(place, [there[2]])[0] if there else b""
        now = parse(data) if there else []
        if now == [*was, *new]:
            return
        if now != was:
            raise NotAllowed(f"nơi khác vừa ghi {name(idea)} trong lúc máy này đang chơi: chưa ghi gì, gõ lại đúng lệnh này")
        if i == place.tries or lock.HOPELESS.search(said):
            break
        lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new).encode("utf-8")
        what = f"thêm tới phiên {new[-1].get('day') or new[-1]['closed']}" if was else f"đếm từ phiên {new[0]['start']}"
        if not was:                                                # commit riêng, không đổi file nào: `git log` không kể thay đổi nằm trong commit gộp
            tip = _commit(place, f"{tip}^{{tree}}", f"Giữ lại code đã đóng băng của ý {idea}", tip, keep)
        tree = _with(place, tip, idea, data + b"\n" * (data[-1:] not in (b"", b"\n")) + lines)
        commit = _commit(place, tree, f"Sổ chạy thử ý {idea}: {what}", tip)
        rc, _, err = lock.git(place.root, "push", "--porcelain", "--no-verify", "--no-signed", "--no-follow-tags", place.remote,
                              f"{commit}:refs/heads/{ARCHIVE}")
        said = "" if rc == 0 else err
    raise lock.Unsure(f"chưa ghi được {name(idea)} lên nhánh {ARCHIVE}: {said}. Chưa mất gì; gõ lại đúng lệnh này")


def _entries(place: lock.Place, tree: str, *under: str) -> dict[str, tuple[str, str, str]]:
    """{tên: (quyền, loại, dấu)} của các mục ngay trong `tree`, hoặc trong thư mục `under` của nó."""
    out = lock.must(place, "ls-tree", "-z", tree, *(["--", *(f"{u}/" for u in under)] if under else [])).decode("utf-8")
    return {file: tuple(meta.split()) for meta, file in (row.split("\t", 1) for row in out.split("\0") if row)}


def _with(place: lock.Place, tip: str, idea: str, data: bytes) -> str:
    """Cây file của `tip`, chỉ khác sổ của ý này. Dựng thẳng trong kho git: không qua index, không checkout."""
    def write(entries: Mapping[str, tuple[str, str, str]]) -> str:
        rows = "".join(f"{' '.join(meta)}\t{file}\0" for file, meta in entries.items())
        return lock.must(place, "mktree", "-z", "--missing", data=rows.encode("utf-8")).decode().strip()
    root = _entries(place, tip)
    folder = _entries(place, root[FORWARD][2]) if FORWARD in root else {}
    blob = lock.must(place, "hash-object", "-w", "--stdin", data=data).decode().strip()
    return write(root | {FORWARD: ("040000", "tree", write(folder | {f"{idea}.jsonl": ("100644", "blob", blob)}))})


def _commit(place: lock.Place, tree: str, message: str, *parents: str) -> str:
    """Không cần tên người dùng git trên máy."""
    return lock.must(place, "-c", "user.name=phong-thi", "-c", "user.email=phong-thi@localhost", "commit-tree", tree,
                     *(a for p in parents for a in ("-p", p)), data=message.encode("utf-8")).decode().strip()
