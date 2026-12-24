"""Khoá "mở đúng một lần": tag có chú thích `exam/<mã>` trên GitHub, đẩy lên TRƯỚC khi đọc nến.

Phép thử duy nhất quyết định ai được chấm: tag trên máy chủ trỏ đúng object do máy này tạo (có số ngẫu nhiên). Lời báo của
`git push` không đủ tin: mất mạng thì báo lỗi dù máy chủ đã nhận, và có thể báo xong dù khoá là của máy khác.
Thứ tự: ghi file nhận chỗ → đẩy → đọc lại tag → mới cho chấm. Chết ở bước nào cũng chạy lại được trên chính máy đó.
Phiên AI trên cloud không đẩy được tag (proxy GitHub chỉ nhận nhánh) ⇒ chỉ thi được trên máy người dùng.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import signal
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence

from backtest.exam.rules import DAT, KHONG
from utils.atomic_io import replace_with_retry, write_json_atomic

_ID = re.compile(r"0(0[1-9]|1[0-9]|2[0-4])", re.ASCII)              # quỹ 24 ý ⇒ ý thứ 25 không có số để khoá
# biến lái git sang kho khác; giữ các biến đăng nhập và proxy
_STEERING = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
             "GIT_COMMON_DIR", "GIT_NAMESPACE", "GIT_PREFIX"}
HOPELESS = re.compile(r"\b40[13]\b|could not read|Authentication failed")   # bị từ chối quyền ⇒ đẩy lại vô ích


class Refused(RuntimeError):
    """Chắc chắn không được thi. Không đọc nến."""


class Unsure(RuntimeError):
    """Chưa biết đã khoá được chưa (mạng, đăng nhập). Không đọc nến; chạy lại sau trên CHÍNH máy này."""


class Tampered(RuntimeError):
    """Khoá đã có nay mất hoặc bị thay. Dừng, báo người dùng."""


@dataclass(frozen=True)
class Place:
    root: Path                                    # kho git cục bộ
    state: Path                                   # nơi giữ file nhận chỗ của máy này (state/exam, ngoài Dropbox)
    host: str = field(default_factory=socket.gethostname)
    remote: str = "origin"
    tries: int = 4
    wait: Callable[[float], None] = time.sleep


# --------------------------------------------------------------------- git ----

def valid_id(idea: str) -> bool:
    return bool(_ID.fullmatch(idea))


def _kill_tree(p: subprocess.Popen) -> None:
    """Giết cả tiến trình cháu: không thì nó đẩy nốt khi ta đã bỏ cuộc."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    p.kill()
    p.wait()


def call(cmd: Sequence[str], env: Mapping[str, str], cwd: Optional[Path] = None, data: bytes = b"",
         timeout: Optional[float] = None, stop: Callable[[], bool] = lambda: False) -> tuple[Optional[int], bytes, bytes]:
    """(mã thoát | None khi hết giờ hay `stop()`, stdout, stderr). Ra file tạm thay vì ống: trên Windows ống bị tiến trình cháu
    giữ làm treo."""
    own_group = {"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}   # Windows: không bật cửa sổ đen
    end = None if timeout is None else time.monotonic() + timeout
    with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        inp.write(data), inp.seek(0)
        p = subprocess.Popen(cmd, stdin=inp, stdout=out, stderr=err, env=dict(env), cwd=cwd, **own_group)
        rc: Optional[int] = None
        try:
            while rc is None and not stop() and (end is None or time.monotonic() < end):
                try:
                    rc = p.wait(0.5 if end is None else min(0.5, max(0.0, end - time.monotonic())))
                except subprocess.TimeoutExpired:                   # chờ từng nhịp: trên Windows Ctrl+C không ngắt được một lần chờ dài
                    pass
        finally:                                                    # Ctrl+C không tới được nhóm tiến trình riêng
            if rc is None:
                _kill_tree(p)
        out.seek(0), err.seek(0)
        return rc, out.read(), err.read()


def git(root: Path, *args: str, data: bytes = b"", timeout: float = 60.0) -> tuple[Optional[int], bytes, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in _STEERING}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", GCM_INTERACTIVE="never", GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C")
    rc, out, err = call(["git", "-C", str(root), *args], env, data=data, timeout=timeout)
    return rc, out, err.decode("utf-8", "replace").strip()[:300] or ("hết giờ chờ" if rc is None else "")


def must(place: Place, *args: str, data: bytes = b"", timeout: float = 60.0) -> bytes:
    rc, out, err = git(place.root, *args, data=data, timeout=timeout)
    if rc != 0:
        raise Unsure(f"git {args[0]} lỗi: {err}")
    return out


def blobs(place: Place, shas: Sequence[str]) -> list[bytes]:
    """Nội dung các file trong kho git, đúng từng byte, theo thứ tự hỏi."""
    data, at, out = must(place, "cat-file", "--batch", data="".join(f"{sha}\n" for sha in shas).encode()), 0, []
    for _ in shas:
        start = data.index(b"\n", at) + 1
        at = start + int(data[at:start].split()[2])
        out.append(data[start:at])
        at += 1
    return out


def history(place: Place, refs: Sequence[str], path: str) -> list[tuple[str, str, str, str, str]]:
    """[(commit, giờ ghi, lời commit, file, dấu nội dung)] của mọi lần một file dưới `path` được thêm, sửa hay xoá (dấu toàn số 0), cũ trước mới sau.
    `--full-history`: không có thì git bỏ qua cả một nhánh đã gộp khi nó thấy nhánh đó không đổi gì ở kết quả cuối. `--root`: kể cả commit đầu tiên, dù cấu
    hình git của máy bảo đừng. Giờ ghi là giờ sớm hơn trong hai giờ của commit: rebase đóng giờ mới cho một commit cũ, còn giờ tác giả thì giữ nguyên."""
    log = must(place, "log", "--full-history", "--date-order", "--reverse", "--root", "--raw", "--no-abbrev", "--no-renames", "--encoding=UTF-8",
               "--format=%H %aI %cI %s", *refs, "--", path)
    out, at = [], ("", "", "")
    for line in filter(None, log.decode("utf-8", "replace").split("\n")):
        if line.startswith(":"):
            meta, file = line.split("\t", 1)
            out.append((*at, file, meta.split()[3]))
        else:
            commit, wrote, committed, said = line.split(" ", 3)
            at = commit, min(wrote, committed, key=datetime.fromisoformat), said
    return out


def _remote(place: Place) -> dict[str, str]:
    """{'exam/001': sha, 'exam-result/001': sha} trên máy chủ. Lỗi mạng ⇒ `Unsure`, không bao giờ coi là "chưa có"."""
    err = ""
    for i in range(place.tries):
        rc, out, err = git(place.root, "ls-remote", "--refs", place.remote, "refs/tags/exam/*", "refs/tags/exam-result/*")
        if rc == 0:
            pairs = (line.split("\t", 1) for line in out.decode().splitlines())
            return {ref.removeprefix("refs/tags/"): sha for sha, ref in pairs if re.match("refs/tags/exam(-result)?/", ref)}
        if i < place.tries - 1:
            place.wait(2.0 ** (i + 1))
    raise Unsure(f"không đọc được tag trên GitHub: {err}")


def _contents(place: Place, refs: Mapping[str, str]) -> dict[str, dict]:
    """Nội dung JSON của từng tag; {} nếu tag không do phòng thi tạo."""
    missing = [sha for sha in refs.values() if git(place.root, "cat-file", "-e", sha)[0] != 0]
    if missing:
        must(place, "fetch", "-q", "--no-tags", place.remote, *missing)
    out: dict[str, dict] = {}
    for name, sha in refs.items():
        rc, text, err = git(place.root, "cat-file", "tag", sha)
        if rc != 0 and must(place, "cat-file", "-t", sha).strip() == b"tag":      # đúng là tag mà git đọc hỏng: chưa biết gì, không phải tag giả
            raise Unsure(f"không đọc được {name}: {err}")
        try:
            note = json.loads(text.decode("utf-8").rstrip("\n").rsplit("\n", 1)[1])
        except (ValueError, IndexError):
            note = {}
        out[name] = note if isinstance(note, dict) else {}
    return out


def _object(place: Place, name: str, target: str, kind: str, note: Mapping) -> str:
    """Tạo object tag, chưa đẩy. Không dùng `git tag -a`: nó vướng chữ ký, tên người dùng, trình soạn thảo và để lại tag cục bộ."""
    must(place, "cat-file", "-e", f"{target}^{{{kind}}}")
    text = (f"object {target}\ntype {kind}\ntag {name}\ntagger phong-thi <phong-thi@localhost> {int(time.time())} +0000\n\n"
            f"Phòng thi VN30F (research/log.md 23/12/2026). Đừng xoá, đừng ghi đè.\n\n{json.dumps(note, ensure_ascii=False, sort_keys=True)}\n")
    return must(place, "hash-object", "-t", "tag", "-w", "--stdin", data=text.encode("utf-8")).decode().strip()


def _push(place: Place, name: str, sha: str) -> str:
    """Đẩy kiểu chỉ-tạo-mới. Trả lời báo của git, chỉ để kể lại; được hay không do `_remote` quyết."""
    ref = f"refs/tags/{name}"
    rc, _, err = git(place.root, "push", "--porcelain", "--no-verify", "--no-signed", "--no-follow-tags",
                      f"--force-with-lease={ref}:", place.remote, f"{sha}:{ref}")
    return "" if rc == 0 else err


def _create(place: Place, name: str, sha: str) -> None:
    """Trả về bình thường ⇔ tag `name` trên máy chủ là `sha`."""
    said = ""
    for i in range(place.tries):
        said = _push(place, name, sha)
        there = _remote(place).get(name)
        if there == sha:
            return
        if there is not None:
            raise Refused(f"{name} đã được mở ở nơi khác (tag {there[:10]})")
        if HOPELESS.search(said):
            break
        if i < place.tries - 1:
            place.wait(2.0 ** (i + 1))
    raise Unsure(f"chưa đẩy được tag {name}: {said}")


# ------------------------------------------------------------ file nhận chỗ ----

def _claim(place: Place, idea: str) -> Optional[dict]:
    f = place.state / f"{idea}.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        raise Unsure(f"file nhận chỗ {f} bị hỏng; đừng xoá, báo lại trong phiên AI") from None


def _save(place: Place, idea: str, claim: Mapping, new: bool = False) -> None:
    f = place.state / f"{idea}.json"
    if not new:
        return write_json_atomic(claim, f)
    draft = f.with_name(f"{secrets.token_hex(8)}.nhap")
    try:                                                            # viết xong hẳn rồi mới đặt tên thật: mất điện thì có đủ hoặc không có
        write_json_atomic(claim, draft)
        replace_with_retry(draft, f, move=os.rename if os.name == "nt" else os.link)   # chỉ-tạo-mới: hai tiến trình thì đúng một được chỗ
    except FileExistsError:
        raise Refused(f"tiến trình khác trên máy này vừa nhận ý {idea}") from None
    finally:
        draft.unlink(missing_ok=True)


# --------------------------------------------------------------------- API ----

def _problems(place: Place, refs: Mapping[str, str], notes: Mapping[str, dict]) -> list[str]:
    """Mỗi khoá chép lại mọi khoá có trước, kết quả chép lại khoá của nó, máy này nhớ khoá của mình ⇒ xoá/thay thì lộ."""
    remembered = [(name, sha, f"tag {by}") for by, note in notes.items() for name, sha in
                  {**note.get("seen", {}), **({f"exam/{note['id']}": note["lock"]} if "lock" in note else {})}.items()]
    for f in sorted(place.state.glob("0??.json")):
        claim = _claim(place, f.stem)
        if claim["held"]:
            remembered.append((f"exam/{f.stem}", claim["sha"], "máy này"))
        if claim.get("result"):
            remembered.append((f"exam-result/{f.stem}", claim["result"], "máy này"))
    out = [f"{name} không phải do phòng thi tạo" for name, note in notes.items() if note.get("id") != name.split("/")[1]]
    out += [f"{name} đã bị {'ghi đè' if name in refs else 'xoá'} ({who} còn nhớ)" for name, sha, who in remembered
            if refs.get(name) != sha]
    return sorted(set(out))


def audit(place: Place) -> list[str]:
    """Dấu hiệu khoá hay kết quả bị xoá, ghi đè; [] = sạch. Không thấy được: cái MỚI NHẤT bị xoá hay ghi đè, nhìn từ máy khác."""
    refs = _remote(place)
    return _problems(place, refs, _contents(place, refs))


def locked(place: Place) -> dict[str, dict]:
    """{mã ý: nội dung khoá} của mọi ý đã mở."""
    refs = {n: s for n, s in _remote(place).items() if n.startswith("exam/")}
    return {n.split("/")[1]: note for n, note in _contents(place, refs).items()}


def opened(place: Place, idea: str) -> Optional[dict]:
    """{'commit', 'note'} mà ý này đã khoá (máy này nhớ, hoặc đọc từ GitHub); None = chưa ai mở."""
    claim, there = _claim(place, idea), locked(place).get(idea)
    found = there or (claim if claim and claim["held"] else None)       # đẩy chưa tới GitHub ⇒ coi như chưa mở
    return found and {k: found[k] for k in ("commit", "note")}


def acquire(place: Place, idea: str, commit: str, note: Mapping, take_over: bool = False) -> str:
    """Khoá ý cho máy này rồi trả sha của khoá. `note` = {'content': hash hồ sơ đóng băng, 'python': bản Python, 'frame': khung giờ}.

    `take_over`: máy này nhận tiếp một khoá đã có, chỉ khi nội dung y hệt (máy cũ hỏng, mất thư mục state, hoặc đổi tên)."""
    if not valid_id(idea):
        raise Refused(f"mã ý phải từ 001 tới 024 (quỹ 24 ý), nhận {idea!r}")
    refs, name, note = _remote(place), f"exam/{idea}", dict(note)
    notes = _contents(place, refs)
    if bad := _problems(place, refs, notes):
        raise Tampered("; ".join(bad))
    claim, mine = _claim(place, idea), (place.host, commit, note)
    if claim and not claim["held"] and (refs[name] != claim["sha"] if name in refs else
                                        (claim["host"], claim["commit"], claim["note"]) != mine
                                        or git(place.root, "cat-file", "-e", claim["sha"])[0] != 0):
        (place.state / f"{idea}.json").unlink()                     # lần đẩy trước chưa tới GitHub; ý đã sửa, máy khác đã khoá, hoặc git đã dọn tag đó
        claim = None
    if claim is None:
        if name in refs:
            if not take_over:
                raise Refused(f"ý {idea} đã được mở ở nơi khác ({notes[name].get('host')}, {notes[name].get('time')}). Máy đó hỏng hẳn "
                              "hoặc mất thư mục state thì gõ lại lệnh, thêm --take-over")
            claim = {"host": place.host, "sha": refs[name], "commit": notes[name]["commit"], "note": notes[name]["note"], "held": True}
        else:
            sha = _object(place, name, commit, "commit", {
                "id": idea, "nonce": secrets.token_hex(16), "host": place.host, "commit": commit, "note": note,
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "seen": refs})
            claim = {"host": place.host, "sha": sha, "commit": commit, "note": note, "held": False}
    if claim["note"] != note or claim["commit"] != commit:
        raise Refused(f"nội dung ý {idea} khác bản đã khoá; ý đã khoá thì không sửa được nữa")
    if claim["host"] != place.host:                                 # thư mục state chép từ máy khác, hoặc máy này đã đổi tên
        if not take_over:
            raise Refused(f"ý {idea} do máy {claim['host']} nhận, không phải máy này ({place.host}). Máy đó hỏng hẳn hoặc đã đổi tên "
                          "thì gõ lại lệnh, thêm --take-over")
        claim = {**claim, "host": place.host}
        _save(place, idea, claim)
    if not (place.state / f"{idea}.json").exists():
        _save(place, idea, claim, new=True)
    if not claim["held"]:
        _create(place, name, claim["sha"])
        _save(place, idea, {**claim, "held": True})
    return claim["sha"]


def results(place: Place) -> dict[str, str]:
    """{mã ý: chữ đã công bố}."""
    refs = {n: s for n, s in _remote(place).items() if n.startswith("exam-result/")}
    return {n.split("/")[1]: note.get("result") for n, note in _contents(place, refs).items()}


def publish(place: Place, idea: str, sha: str, word: str) -> None:
    """Ghi một chữ lên GitHub, sau khi thấy khoá vẫn nguyên. Ghi lại đúng chữ cũ thì bỏ qua; chữ khác ⇒ `Tampered`."""
    if word not in (DAT, KHONG):
        raise ValueError(f"chỉ được công bố {DAT} hoặc {KHONG}")
    if _remote(place).get(f"exam/{idea}") != sha:
        raise Tampered(f"khoá của ý {idea} đã mất hoặc bị thay trong lúc chấm")
    if idea not in results(place):
        try:
            _create(place, f"exam-result/{idea}", _object(place, f"exam-result/{idea}", sha, "tag",
                                                          {"id": idea, "lock": sha, "result": word}))
        except Refused:
            pass                                   # máy khác vừa ghi xong: so chữ ở dưới
    if results(place).get(idea) != word:
        raise Tampered(f"kết quả ý {idea} khác lần trước")
    if claim := _claim(place, idea):
        _save(place, idea, {**claim, "result": _remote(place)[f"exam-result/{idea}"]})
