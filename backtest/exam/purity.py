"""Soát tĩnh file code của ý (AST, không import) + "bộ xương" để nhận ra ý cũ đổi tên hoặc đổi tham số.

Danh sách TRẮNG: chỉ vài thư viện tính toán, `core.models`, `strategy.*`. Mục đích là chặn nhầm lẫn và đường tắt của AI
viết code (đọc file, nhớ giá qua biến chung, thuộc lòng ngày hoặc mức giá lịch sử), không phải chống kẻ phá hoại.
Mọi con số của luật nằm trong file của ý, không lấy từ config/settings.yaml: người duyệt thấy đủ, và phòng thi với bot live chạy
cùng một bộ số.
Nhận BYTE của file thì dòng khai bảng mã được hiểu y như lúc Python chạy file đó.
"""
from __future__ import annotations

import ast
import hashlib
import math
import re
from types import AsyncGeneratorType, CodeType, CoroutineType, FrameType, GeneratorType, TracebackType
from typing import Optional, Union

MAX_CONSTANTS = 60               # số và chữ trong mọi file của ý; nhiều hơn = bảng thuộc lòng, không phải một luật
MAX_TEXT = 40                    # chữ dài hơn (ngoài chú thích, `reason=` và lời báo lỗi) cũng vậy
_PRICE_LIKE = 300                # hằng số từ mức này trở lên giống mức giá VN30F, năm hoặc ngày viết liền

_ANY = None                       # chỉ cho thư viện không mang theo sys, builtins hay random
_IMPORTS: dict[str, Optional[frozenset[str]]] = {
    "math": _ANY, "bisect": _ANY, "itertools": _ANY,
    "__future__": frozenset({"annotations"}),
    "typing": frozenset({"Any", "Callable", "ClassVar", "Final", "Iterable", "Iterator", "Literal", "Mapping", "NamedTuple",
                         "Optional", "Sequence", "Union"}),
    "statistics": frozenset({"fmean", "mean", "median", "pstdev", "pvariance", "quantiles", "stdev", "variance"}),
    "enum": frozenset({"Enum", "IntEnum"}), "collections": frozenset({"Counter", "OrderedDict", "defaultdict", "deque"}),
    "dataclasses": frozenset({"dataclass", "field"}), "datetime": frozenset({"date", "datetime", "time", "timedelta"}),
    "core.models": frozenset({"Bar", "Signal", "SignalAction"}),
}
_NAMES = frozenset({"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "dir", "getattr", "setattr",
                    "delattr", "format", "input", "breakpoint", "print", "exit", "quit", "help", "hash", "id", "memoryview", "object"})
_BY_TEXT = frozenset({"format", "format_map"})                   # đọc thuộc tính bằng chữ
_CLOCK = frozenset({"now", "today", "utcnow", "fromtimestamp"})
_PART_OF_A_DATE = frozenset({"year", "month", "day", "toordinal", "timestamp", "isoformat", "isocalendar", "strftime", "ctime", "timetuple",
                             "utctimetuple"})
_NAMING_A_DATE = _PART_OF_A_DATE | {"min", "max"}
_FRAMES = frozenset(n for t in (FrameType, GeneratorType, CoroutineType, AsyncGeneratorType, TracebackType, CodeType) for n in dir(t)
                    if n.startswith(("f_", "gi_", "cr_", "ag_", "tb_", "co_")))      # đúng các tên này: `self.co_lenh` thì không sao
_IMMUTABLE_CALLS = frozenset({"time", "timedelta", "frozenset", "tuple", "float", "range"})
_IMMUTABLE_OWNERS = frozenset({"math", "time", "timedelta"})                     # math.inf, time.max
_DECORATORS = frozenset({"dataclass", "property", "classmethod", "staticmethod"})
_TABLES = (ast.Tuple, ast.List, ast.Set, ast.Dict)
_DATE_TEXT = re.compile(r"\d{4}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|\d{4,}|VN30F\d|41I1")
_DATE_FORMAT = re.compile(r"%[-#]?[YyGmdjxcDFUWVsB]")


def _allowed_imports(module: str) -> str:
    names = _IMPORTS.get(module)
    if names:
        return f"{module} chỉ cho lấy {', '.join(sorted(names))}"
    free = [m for m, only in _IMPORTS.items() if only is _ANY]
    return f"chỉ được dùng {', '.join(free)}, strategy.<file>, và vài tên của {', '.join(sorted(set(_IMPORTS) - set(free) - {'__future__'}))}" + (
        f"; kiểu Sequence, Iterable, Callable lấy ở typing ({', '.join(sorted(_IMPORTS['typing']))})" if module == "collections.abc" else "")


def _constant(n: Optional[ast.AST]) -> bool:
    """Giá trị không đổi được và không chạy code nào của ý lúc import."""
    if n is None or isinstance(n, (ast.Constant, ast.Name)):
        return True
    if isinstance(n, ast.Attribute):
        return isinstance(n.value, ast.Name) and (n.attr.isupper() or n.value.id in _IMMUTABLE_OWNERS)         # SignalAction.ENTER_LONG
    if isinstance(n, ast.Tuple):
        return all(map(_constant, n.elts))
    if isinstance(n, ast.UnaryOp):
        return _constant(n.operand)
    if isinstance(n, ast.BinOp):
        return _constant(n.left) and _constant(n.right)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _IMMUTABLE_CALLS:
        return all(map(_constant, n.args)) and all(_constant(k.value) for k in n.keywords)
    return False


def _docstrings(tree: ast.AST) -> set[int]:
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                out.add(id(first.value))
    return out


def _check_imports(n: Union[ast.Import, ast.ImportFrom], top: set[int], bad) -> None:
    if isinstance(n, ast.Import):
        refused = [f"import {a.name}: {_allowed_imports(a.name)}" for a in n.names if _IMPORTS.get(a.name, frozenset()) is not _ANY]
    else:
        module = n.module or ""
        known = module in _IMPORTS or module.startswith("strategy.")
        names = _IMPORTS.get(module, _ANY)
        refused = [f"import {'.' * n.level}{module}.{a.name}: {_allowed_imports(module)}" for a in n.names
                   if n.level or not known or a.name == "*" or a.name.startswith("__") or not (names is _ANY or a.name in names)]
    if not refused and id(n) not in top:
        refused = ["import phải nằm ở đầu file: lúc ý chạy thì không còn được đọc file nào"]
    for why in refused:
        bad(n, why)


def _check_module_level(tree: ast.Module, bad) -> None:
    for i, n in enumerate(tree.body):
        if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef)):
            continue
        if i == 0 and isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            continue                                                    # docstring
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            if not _constant(n.value):
                bad(n, "biến chung đổi được ở mức module; viết thành tuple, hoặc dựng trong __init__")
            continue
        bad(n, "có lệnh chạy ngay lúc import")


def _check_class(n: ast.ClassDef, bad) -> None:
    for x in n.body:
        v = x.value if isinstance(x, (ast.Assign, ast.AnnAssign)) else None
        is_field = isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "field"
        if v is not None and not is_field and not _constant(v):
            bad(x, "thuộc tính đổi được ở cấp lớp; viết thành tuple, hoặc field(default_factory=…)")


def _check_self(tree: ast.Module, bad) -> None:
    """Chỉ được sửa thuộc tính của `self`, nên `self` phải luôn là chính đối tượng: tham số đầu của hàm trong lớp, không gán lại, không
    phải lớp (`@classmethod` thì đặt tên `cls`)."""
    mine = {}
    for c in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        for f in (x for x in c.body if isinstance(x, ast.FunctionDef)):
            how = {getattr(d, "id", None) for d in f.decorator_list}
            args = [*f.args.posonlyargs, *f.args.args]
            if args and "staticmethod" not in how:
                mine[id(args[0])] = "cls" if "classmethod" in how else "self"
    for n in ast.walk(tree):
        names = ([n.arg] if isinstance(n, ast.arg) else [n.id] if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load) else
                 [n.name] if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.ExceptHandler)) else
                 [a.asname for a in n.names] if isinstance(n, (ast.Import, ast.ImportFrom)) else [])
        if any(name in ("self", "cls") and mine.get(id(n)) != name for name in names):
            bad(n, "tên self chỉ dành cho tham số đầu của hàm trong lớp, tên cls cho @classmethod")


def own_names(source: Union[str, bytes]) -> frozenset[str]:
    """Tên mà các lớp trong file tự đặt cho trường và hàm của mình. Riêng `self.day = …` thì không kể: đó thường là một ngày, mà `.day` của một
    ngày thì phải chặn. Trường khai kèm kiểu (`day: int`) thì được."""
    typed, loose = set(), set()
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):                                   # `problems` sẽ nêu
        return frozenset()
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef):
            typed |= {x.target.id for x in n.body if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name)}
            loose |= {x.name for x in n.body if isinstance(x, ast.FunctionDef)}
            loose |= {t.id for x in n.body if isinstance(x, ast.Assign) for to in x.targets for t in ast.walk(to) if isinstance(t, ast.Name)}
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and getattr(n.value, "id", None) == "self":
            loose.add(n.attr)
    return frozenset(typed | (loose - _PART_OF_A_DATE))


def _of_a_date(n: ast.AST) -> bool:
    """`bar.start`, `bar.start.date()`, `day`, `datetime`, `date`: thuộc tính .day, .min… của nó là của ngày giờ, không phải trường tự đặt."""
    if isinstance(n, ast.Call):
        n = n.func
    return (isinstance(n, ast.Attribute) and n.attr in ("start", "date", "day")) or (
        isinstance(n, ast.Name) and n.id in ("date", "datetime", "day"))


def _held_by_self(n: ast.AST) -> bool:
    """`self.a`, `self.a.b`, `self.a[0]`: một đối tượng mà ý giữ trong mình."""
    while isinstance(n, (ast.Attribute, ast.Subscript)):
        n = n.value
    return isinstance(n, ast.Name) and n.id == "self"


def _declared(tree: ast.Module) -> set[int]:
    """`<hàm của file này>.<thuộc tính> = hằng số` ở mức module: khai báo, không phải trí nhớ."""
    functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    return {id(t) for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id in functions}


def _check_attribute(n: ast.Attribute, declared: set[int], own: frozenset[str], bad) -> None:
    owner = n.value.id if isinstance(n.value, ast.Name) else None
    if n.attr in ("__init__", "__post_init__") and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", None) == "super":
        return
    private = n.attr.startswith("_") and owner not in ("self", "cls") and n.attr != "_replace" and (n.attr not in own or n.attr.endswith("_"))
    if n.attr in _FRAMES or n.attr.startswith("__") or private:         # `_x_` là tên riêng của Enum, `_replace` là của NamedTuple
        bad(n, f"thuộc tính .{n.attr} chọc vào ruột Python")
    elif n.attr in _BY_TEXT:
        bad(n, f".{n.attr} với tới được thứ không nằm trong nến")
    elif n.attr in _CLOCK:
        bad(n, f".{n.attr} đọc đồng hồ máy")
    elif n.attr in _NAMING_A_DATE and owner not in ("self", "cls") and (n.attr not in own or _of_a_date(n.value)) and not (
            owner == "time" and n.attr in ("min", "max")):
        bad(n, f".{n.attr}: ngày mà ý thấy là ngày giả, chỉ giờ, thứ và khoảng cách giữa các ngày là thật (nếu là trường của một lớp trong "
               f"file thì khai kiểu cho nó ngay dưới tên lớp: `{n.attr}: …`)")
    if isinstance(n.value, ast.Attribute) and n.value.attr == "symbol":
        bad(n, "mổ xẻ mã hợp đồng để biết tháng năm")
    if isinstance(n.ctx, (ast.Store, ast.Del)) and owner != "self" and id(n) not in declared and not (n.attr in own and _held_by_self(n.value)):
        bad(n, f"sửa thuộc tính .{n.attr} của đối tượng không phải của mình")


def _check_constant(n: ast.Constant, bad) -> None:
    v = n.value
    if isinstance(v, str) and _DATE_TEXT.search(v):
        bad(n, f"chuỗi {v[:30]!r} giống ngày hoặc mã hợp đồng")
    elif isinstance(v, (int, float, complex)) and not isinstance(v, bool) and abs(v) >= _PRICE_LIKE:
        bad(n, f"số {v} giống mức giá, năm hoặc ngày viết liền; viết theo ADR, time(9, 45) hay timedelta(minutes=15)")


def _explanations(tree: ast.AST) -> tuple[set[int], set[int]]:
    """(nút nằm trong `reason=`, nút nằm trong lời báo lỗi): chữ cho người đọc, không phải dữ liệu."""
    reasons = {id(x) for n in ast.walk(tree) if isinstance(n, ast.keyword) and n.arg == "reason" for x in ast.walk(n)}
    return reasons, {id(x) for n in ast.walk(tree) if isinstance(n, ast.Raise) for x in ast.walk(n)}


def _weight(v) -> int:
    """Một số thường, một chữ ngắn là 1; dài hơn thì nặng hơn, vì một số 15 chữ số hay một chữ 40 ký tự chứa được cả một bảng."""
    if isinstance(v, str):
        return max(1, math.ceil(len(v) / 12))
    if isinstance(v, bool) or not isinstance(v, (int, float, complex)):
        return 0
    return max(1, math.ceil(len(re.sub(r"e.*|\D", "", repr(v)).lstrip("0")) / 4))


def constants(source: Union[str, bytes]) -> int:
    """Số hằng số (số và chữ) của file, không kể chú thích, `reason=` và lời báo lỗi. Bảng viết bằng tên (`L, S, S, L`) hay True, False cũng là
    bảng: ô nào không có hằng số thì tính là 1."""
    tree = ast.parse(source)
    skip = _docstrings(tree).union(*_explanations(tree))

    def weight(n: ast.AST) -> int:
        return sum(_weight(x.value) for x in ast.walk(n) if isinstance(x, ast.Constant) and id(x) not in skip)
    kinds = {id(n.slice) for n in ast.walk(tree) if isinstance(n, ast.Subscript)}                                # tuple[Bar, float]
    cells = [c for n in ast.walk(tree) if isinstance(n, _TABLES) and id(n) not in kinds and not isinstance(getattr(n, "ctx", None), ast.Store)
             for c in (n.values if isinstance(n, ast.Dict) else n.elts) if not isinstance(c, _TABLES)]
    return weight(tree) + sum(not weight(c) for c in cells)


def problems(source: Union[str, bytes], own: frozenset[str] = frozenset()) -> list[str]:
    """Các lý do KHÔNG cho file này vào phòng thi; [] = sạch. `own` là `own_names` của các file khác mà ý dùng."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as exc:                            # ValueError: có byte 0
        return [f"dòng {getattr(exc, 'lineno', 0) or 0}: không phải Python hợp lệ"]
    found: set[tuple[int, str]] = set()
    bad = lambda n, why: found.add((getattr(n, "lineno", 0), why))   # noqa: E731
    declared, own, docs, top = _declared(tree), own | own_names(source), _docstrings(tree), set(map(id, tree.body))
    in_reason, in_raise = _explanations(tree)
    _check_module_level(tree, bad)
    _check_self(tree, bad)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            _check_imports(n, top, bad)
        elif isinstance(n, ast.Name) and (n.id in _NAMES or n.id.startswith("__")):
            bad(n, f"dùng {n.id}")
        elif isinstance(n, ast.Match):
            bad(n, "match/case đọc được thuộc tính theo tên")
        elif isinstance(n, ast.Attribute):
            _check_attribute(n, declared, own, bad)
        elif isinstance(n, ast.Subscript) and isinstance(n.value, ast.Attribute) and n.value.attr == "symbol":
            bad(n, "mổ xẻ mã hợp đồng để biết tháng năm")
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            bad(n, "global/nonlocal")
        elif isinstance(n, ast.ClassDef):
            _check_class(n, bad)
        elif isinstance(n, ast.ExceptHandler):
            kinds = n.type.elts if isinstance(n.type, ast.Tuple) else [n.type]
            if any(k is None or getattr(k, "id", "") in ("Exception", "BaseException") for k in kinds):
                bad(n, "nuốt mọi lỗi (except Exception)")
        elif isinstance(n, ast.FormattedValue) and n.format_spec is not None and id(n) not in in_reason:
            spec = "".join(str(getattr(v, "value", "")) for v in n.format_spec.values)
            if _DATE_FORMAT.search(spec):
                bad(n, "in ngày tháng ra chữ")
        elif isinstance(n, ast.Constant) and id(n) not in docs:
            _check_constant(n, bad)
            if isinstance(n.value, bytes) or (isinstance(n.value, str) and len(n.value) > MAX_TEXT and id(n) not in in_reason | in_raise):
                bad(n, f"dữ liệu viết thành chữ (byte, hoặc dài hơn {MAX_TEXT} ký tự)")
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("date", "datetime") and n.args:
            bad(n, "dựng một ngày cụ thể")
        if isinstance(n, ast.FunctionDef) and n.name == "from_settings":
            bad(n, "from_settings: phòng thi không đưa cấu hình cho ý; viết số thẳng vào file của ý")
        if isinstance(n, (ast.FunctionDef, ast.Lambda)):
            if not all(map(_constant, [*n.args.defaults, *n.args.kw_defaults])):
                bad(n, "tham số mặc định đổi được, dùng chung giữa các lần gọi")
            for d in getattr(n, "decorator_list", []):
                name = d.func if isinstance(d, ast.Call) else d
                if not (isinstance(name, ast.Name) and name.id in _DECORATORS):
                    bad(n, "decorator ngoài danh sách được phép")
        elif isinstance(n, (ast.AsyncFunctionDef, ast.Await)):
            bad(n, "async")
    return [f"dòng {line}: {why}" for line, why in sorted(found)]


# ------------------------------------------------------------------ bộ xương ----

class _Bare(ast.NodeTransformer):
    """Bỏ mọi thứ không phải luật: tên tự đặt, hằng số, chữ, chú thích kiểu, `reason=`."""

    def __init__(self, tree: ast.Module):
        self.alias, names, fields = {}, [], []
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                own = (n.module or "").startswith("strategy.") and n.module != "strategy.base"       # tên tự đặt, chỉ nằm ở file khác
                names += [a.asname or a.name for a in n.names if own]
                self.alias |= {a.asname or a.name: f"{n.module}.{a.name}" for a in n.names if not own}
            elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                names.append(n.name)
                fields.append(n.name)
            elif isinstance(n, ast.arg):
                names.append(n.arg)
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                names.append(n.id)
            elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store):
                fields.append(n.attr)
            if isinstance(n, ast.ClassDef):
                fields += [x.target.id for x in n.body if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name)]
        self.names, self.fields = set(names) - _INTERFACE, set(fields) - _INTERFACE
        self.seen: dict[str, str] = {}

    def _rename(self, name: str) -> str:
        return self.seen.setdefault(name, f"v{len(self.seen)}")

    def visit_Name(self, n):
        n.id = self.alias.get(n.id) or (self._rename(n.id) if n.id in self.names else n.id)
        return n

    def visit_arg(self, n):
        n.arg, n.annotation = (self._rename(n.arg) if n.arg in self.names else n.arg), None
        return n

    def visit_Attribute(self, n):
        self.generic_visit(n)
        if n.attr in self.fields:
            n.attr = self._rename(n.attr)
        return n

    def visit_keyword(self, n):
        if n.arg in self.fields:
            n.arg = self._rename(n.arg)
        return self.generic_visit(n)

    def visit_FunctionDef(self, n):
        n.returns = None
        if n.name in self.names:
            n.name = self._rename(n.name)
        return self.generic_visit(n)

    def visit_ClassDef(self, n):
        n.name = self._rename(n.name)
        return self.generic_visit(n)

    def visit_AnnAssign(self, n):
        n.annotation = ast.Constant(0)
        return self.generic_visit(n)

    def visit_Constant(self, n):
        return ast.Constant(n.value if n.value is None else 0)

    def visit_JoinedStr(self, n):
        return ast.Constant(0)

    def visit_Call(self, n):
        n.keywords = [k for k in n.keywords if k.arg != "reason"]
        return self.generic_visit(n)

    def visit_Compare(self, n):
        flip = {ast.Gt: ast.Lt, ast.GtE: ast.LtE}
        if len(n.ops) == 1 and type(n.ops[0]) in flip:
            n.left, n.comparators, n.ops = n.comparators[0], [n.left], [flip[type(n.ops[0])]()]
        return self.generic_visit(n)


_INTERFACE = frozenset({"self", "cls", "on_bar", "history_days", "__init__", "__post_init__"})


def _dump(n) -> str:
    """Như `ast.dump` nhưng giống nhau ở mọi phiên bản Python (bỏ trường rỗng, `ctx`, `type_params`…)."""
    if isinstance(n, ast.AST):
        parts = [f"{f}={_dump(v)}" for f, v in sorted(ast.iter_fields(n))
                 if v not in (None, []) and f not in ("ctx", "kind", "type_comment", "type_params")]
        return f"({type(n).__name__} {' '.join(parts)})"
    return "[" + ",".join(map(_dump, n)) + "]" if isinstance(n, list) else repr(n)


def skeleton(source: Union[str, bytes]) -> str:
    """SHA-256 của luật sau khi bỏ tên, số, chữ và chú thích."""
    tree = ast.parse(source)
    docs = _docstrings(tree)
    for n in ast.walk(tree):
        body = getattr(n, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and id(body[0].value) in docs:
            n.body = body[1:]
    bare = _Bare(tree)
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    return hashlib.sha256(_dump(bare.visit(tree)).encode()).hexdigest()
