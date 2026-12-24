"""Sổ chạy thử trên phiên mới, mỗi ý một file `forward/<mã>.jsonl` trên nhánh lưu nến của GitHub. Hướng dẫn: docs/chay_thu.md.
Lượt chạy thử thứ hai của một ý (`forward.second`) ghi vào sổ riêng, tên có thêm `AGAIN`: `forward/<mã>-2.jsonl`.

Nhánh đó chỉ có dữ liệu, không gộp vào đâu và không ai xoá, nên sổ không mất theo nhánh code, và đứng ở nhánh nào cũng đọc được đúng một cuốn. Máy tự ghi:
mỗi lần một commit thường ở đầu nhánh, không ép, không đụng tới cây làm việc. Sổ chỉ dài thêm: bản nào lên GitHub trước là bản đúng, bản sau phải nối dài nó.
Chỉ bản nằm trong commit của máy (`_said`) mới là sổ; dòng ai đó thêm bằng tay, hay sổ chép sang số khác, thì không.

Đổi dạng các dòng, hay câu đầu của lời commit, thì những sổ đang chạy đọc không được nữa: thêm mục mới thì được, đừng đổi tên hay bỏ mục cũ.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import zip_longest
from typing import Mapping, Optional, Sequence

from backtest.exam import lock
from backtest.exam.registry import ARCHIVE, FORWARD, NotAllowed
from core.calendar import TradingCalendar

BEFORE, PLAYED, SHORT, GONE = "nạp trước", "đã chơi", "chưa đủ lịch sử", "thiếu dữ liệu"
YES, NOT_YET, NO, BROKE = "XÁC NHẬN", "CHƯA", "KHÔNG XÁC NHẬN", "CODE HỎNG"
_HEAD = {"start", "from", "commit", "content", "alpha", "looks"}
AGAIN = "-2"
_KINDS = {"day", "state", "contract", "bars"}, {"look", "day", "p", "net_adr", "trades", "word"}, {"closed", "word", "contract", "bars"}
Rows = list[dict]


@dataclass(frozen=True)
class Book:
    """Sổ của một ý: bản đúng, lúc dòng đầu lên GitHub, và vì sao bản đang nằm trên nhánh không dùng được ("" = nó chính là bản đúng)."""
    rows: Rows
    began: str = ""
    trouble: str = ""


def idea_of(book: str) -> str:
    """Số của ý mà cuốn sổ mang tên này ghi."""
    return book.removesuffix(AGAIN)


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

def _said(idea: str) -> str:
    """Lời commit của máy bắt đầu thế này. Không nhận bằng tên người ghi: biến môi trường của git đè lên được."""
    return f"Sổ chạy thử ý {idea}: "


def books(place: lock.Place, there: Mapping[str, str]) -> dict[str, Book]:
    """{tên sổ: sổ} theo mọi bản máy từng ghi lên nhánh lưu nến, kể cả sổ đã bị xoá khỏi nhánh. `there`: `run.branches`."""
    tip = lock.must(place, "rev-parse", there[ARCHIVE]).decode().strip()
    now = {file: sha for file, (_, _, sha) in _entries(place, tip, FORWARD).items()}
    past = [x for x in lock.history(place, [tip], FORWARD) if x[4].strip("0")]
    shas, out = [*{*now.values(), *(x[4] for x in past)}], {}
    data = dict(zip(shas, lock.blobs(place, shas)))
    for idea in sorted({file.removeprefix(f"{FORWARD}/").removesuffix(".jsonl") for file in (*now, *(x[3] for x in past))}):
        if lock.valid_id(idea_of(idea)):
            mine = [(commit, at, parse(data[sha])) for commit, at, said, file, sha in past if file == name(idea) and said.startswith(_said(idea))]
            if book := _book(idea, mine, data[now[name(idea)]] if name(idea) in now else None, place.remote):
                out[idea] = book
    return out


def _book(idea: str, past: Sequence[tuple[str, str, Optional[Rows]]], now: Optional[bytes], remote: str = "origin") -> Optional[Book]:
    """`past`: các lần máy ghi, cũ trước mới sau. `now`: file đang nằm trên nhánh."""
    best: Rows = []
    began = commit = ""
    for c, at, rows in past:
        if rows and rows[:len(best)] == best:
            began, commit, best = began or at, c, rows
    mine = parse(now) if now is not None else None
    if not best:                                                   # máy chưa ghi gì cho ý này; nhánh bị gom lại thì lời commit của máy cũng mất
        return None if now is None else Book([], trouble=f"{name(idea)} trên nhánh {ARCHIVE} không phải do máy ghi, hoặc nhánh đó đã bị viết lại lịch sử. "
                                             "Báo người dùng. Chỉ khi chắc đó là file ai đặt nhầm vào thì mới xoá nó khỏi nhánh, commit rồi push")
    if mine == best:
        return Book(best, began)
    what = "đã bị xoá" if now is None else "không đọc được" if mine is None else \
        f"khác bản máy đã ghi, từ {where(next(a or b for a, b in zip_longest(best, mine) if a != b))}"
    return Book(best, began, f"{name(idea)} trên nhánh {ARCHIVE} {what}. Bản máy đã ghi là bản đúng. Trả nó lại: trong thư mục của nhánh đó gõ "
                             f"git pull --rebase {remote} {ARCHIVE}, git checkout {commit[:12]} -- {name(idea)}, git commit -m tra-lai-so, "
                             f"rồi git push {remote} HEAD:{ARCHIVE}")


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
    out += f"; còn {left} phiên tới lần nhìn sau {look} phiên" + "".join(f", {n} tới lần sau {k}" for k, n in more)
    return out + (f"; sổ ghi tới phiên {vn(x['last'])}" if x["last"] else "")


def stuck(rows: Sequence[Mapping], today: date, cal: TradingCalendar) -> str:
    """Phiên đầu tiên đáng lẽ đã ghi mà chưa ghi, bằng lời; "" = không chậm. Sổ ghi mỗi thứ Bảy, nên chỉ đòi các phiên trước thứ Bảy gần nhất đã qua."""
    x, saturday = progress(rows), today - timedelta(days=(today.weekday() - 5) % 7 or 7)
    seen = date.fromisoformat(x["last"]) if x["last"] else date.fromisoformat(x["start"]) - timedelta(days=1)
    due = cal.next_trading_day(seen)
    return f"chạy thử đang kẹt, chưa ghi phiên {vn(due)}" if due < saturday and not x["word"] else ""


def taken(all_books: Mapping[str, Book]) -> tuple[dict[str, dict], dict[str, str]]:
    """(khoá, chữ) của mọi ý có sổ, cùng dạng với `lock.locked` và `lock.results`: mỗi ý chiếm một số và một lượt như ý đã khoá, và chiếm cả luật của nó.
    Riêng code hỏng thì chưa ai biết luật đó ra sao, nên sửa xong được đi lại bằng số mới. Lượt thứ hai vẫn là ý đó nên không chiếm thêm gì, và ra chữ gì
    cũng không thay chữ của lượt đầu."""
    mine = {i: (b, progress(b.rows)["word"]) for i, b in all_books.items() if b.rows and i == idea_of(i)}
    return ({i: {"commit": b.rows[0]["commit"], "time": b.began} for i, (b, _) in mine.items()},
            {i: word or "đang chạy thử" for i, (_, word) in mine.items() if word != BROKE})


def used(all_books: Mapping[str, Book], idea: str) -> str:
    """Vì sao không đăng ký, duyệt hay thi được bằng số này; "" = chưa có sổ nào mang số đó."""
    if not (book := all_books.get(idea)):
        return ""
    return f"số {idea} đã có sổ chạy thử trên phiên mới, không đăng ký, duyệt hay thi lại được: dùng số chưa dùng" if book.rows else book.trouble


# ------------------------------------------------------------------- ghi ----

def snapshot(place: lock.Place, idea: str, commit: str) -> str:
    """Bản chép của `commit` không có commit cha: vẫn đúng code đó, nhưng nhánh lưu nến giữ nó thì không thành chung gốc với nhánh code. Chung gốc là gộp
    được, mà nhánh lưu nến không có file code nào, nên gộp là mất hết code."""
    return _commit(place, f"{commit}^{{tree}}", f"Code đã đóng băng của ý {idea}, chép từ commit {commit}")


def append(place: lock.Place, idea: str, was: Rows, new: Rows, keep: str = "") -> None:
    """Nối `new` vào sổ trên GitHub. Phép thử duy nhất là nhánh trên GitHub đang có gì, không phải lời báo của `git push`. `was`: cuốn sổ mà `new` được tính ra
    từ đó; nơi khác vừa ghi điều khác thì bỏ, không ghi đè.

    `keep`: `snapshot` của code đã đóng băng, được nối vào nhánh này cùng với dòng đầu. Ý không phải thi thì không có tag nào giữ code đó: nhánh code bị gộp
    kiểu squash rồi xoá là commit ấy mất khỏi GitHub."""
    new, said, known = json.loads(json.dumps(new)), "", True       # `known`: đã nhìn GitHub sau lần đẩy gần nhất
    for i in range(place.tries + 1):
        if i > 1:
            place.wait(2.0 ** (i - 1))
        ref = f"refs/remotes/{place.remote}/{ARCHIVE}"
        rc, _, err = lock.git(place.root, "fetch", "-q", "--no-tags", place.remote, f"+refs/heads/{ARCHIVE}:{ref}", timeout=600)
        if rc != 0:
            said = err
            if lock.HOPELESS.search(said):
                break
            continue
        known, tip = True, lock.must(place, "rev-parse", ref).decode().strip()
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
        if keep:                                                   # commit riêng, không đổi file nào: `git log` không kể thay đổi nằm trong commit gộp
            tip = _commit(place, f"{tip}^{{tree}}", f"Giữ lại code đã đóng băng của ý {idea}", tip, keep)
        tree = _with(place, tip, idea, data + b"\n" * (data[-1:] not in (b"", b"\n")) + lines)
        commit = _commit(place, tree, _said(idea) + what, tip)
        rc, _, err = lock.git(place.root, "push", "--porcelain", "--no-verify", "--no-signed", "--no-follow-tags", place.remote,
                              f"{commit}:refs/heads/{ARCHIVE}")
        said, known = "" if rc == 0 else err, False
    raise lock.Unsure(f"{'chưa ghi được' if known else 'chưa biết đã ghi được chưa'}: {name(idea)} trên nhánh {ARCHIVE}: {said}. Chưa mất gì; gõ lại đúng lệnh này")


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
    return lock.must(place, "-c", "user.name=phong-thi", "-c", "user.email=phong-thi@localhost", "-c", "i18n.commitEncoding=UTF-8", "commit-tree", tree,
                     *(a for p in parents for a in ("-p", p)), data=message.encode("utf-8")).decode().strip()
