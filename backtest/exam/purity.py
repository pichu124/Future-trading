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

MAX_CONSTANTS = 60               # số và chữ trong mọi file của ý, dòng của một lớp, tham số của một hàm; nhiều hơn = bảng thuộc lòng, không phải luật
MAX_WIDTH = 100                  # tên và số trong MỘT câu lệnh; luật thật rộng nhất có 57
MAX_ARGS = 9                     # đối số của một lời gọi, vừa đủ một `Signal` đầy đủ; dài hơn thì tính như một hàng của bảng
MAX_DEPTH = 100                  # tầng của cây cú pháp: sâu hơn thì các hàm đệ quy ở đây tràn ngăn xếp
MAX_TEXT = 40                    # chữ dài hơn (ngoài chú thích, `reason=` và lời báo lỗi) cũng vậy
_PRICE_LIKE = 300                # hằng số từ mức này trở lên giống mức giá VN30F, năm hoặc ngày viết liền

_ANY = None                       # chỉ cho thư viện không mang theo sys, builtins hay random
_IMPORTS: dict[str, Optional[frozenset[str]]] = {
    "math": _ANY, "bisect": _ANY, "itertools": _ANY,
    "__future__": frozenset({"annotations"}),
    "typing": frozenset({"Any", "Callable", "ClassVar", "DefaultDict", "Deque", "Dict", "Final", "FrozenSet", "Iterable", "Iterator", "List",
                         "Literal", "Mapping", "NamedTuple", "Optional", "Sequence", "Set", "Tuple", "TypeAlias", "Union"}),
    "statistics": frozenset({"StatisticsError", "correlation", "covariance", "fmean", "linear_regression", "mean", "median", "pstdev",
                             "pvariance", "quantiles", "stdev", "variance"}),
    "enum": frozenset({"Enum", "IntEnum", "auto"}), "collections": frozenset({"Counter", "OrderedDict", "defaultdict", "deque"}),
    "collections.abc": frozenset({"Callable", "Iterable", "Iterator", "Mapping", "Sequence"}),
    "dataclasses": frozenset({"dataclass", "field", "replace"}), "datetime": frozenset({"date", "datetime", "time", "timedelta"}),
    "core.models": frozenset({"Bar", "Signal", "SignalAction"}),
}
_NAMES = frozenset({"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "dir", "getattr", "setattr",
                    "delattr", "format", "input", "breakpoint", "print", "exit", "quit", "help", "hash", "id", "memoryview", "object"})
_BY_TEXT = frozenset({"format", "format_map"})                   # đọc thuộc tính bằng chữ
_CLOCK = frozenset({"now", "today", "utcnow", "fromtimestamp"})
_DATES = frozenset({"start", "date", "datetime"})                # bar.start, x.date(), và chính hai lớp đó
_FILLING = frozenset({"add", "append", "appendleft", "extend", "insert", "setdefault"})
_PART_OF_A_DATE = frozenset({"year", "month", "day", "toordinal", "timestamp", "isoformat", "isocalendar", "strftime", "ctime", "timetuple",
                             "utctimetuple"})
_FRAMES = frozenset(n for t in (FrameType, GeneratorType, CoroutineType, AsyncGeneratorType, TracebackType, CodeType) for n in dir(t)
                    if n.startswith(("f_", "gi_", "cr_", "ag_", "tb_", "co_")))      # đúng các tên này: `self.co_lenh` thì không sao
_IMMUTABLE_CALLS = frozenset({"time", "timedelta", "frozenset", "tuple", "float", "int", "round", "abs", "min", "max", "sum", "len", "range", "auto"})
_IMMUTABLE_OWNERS = frozenset({"math", "time", "timedelta"})                     # math.inf, time.max
_DECORATORS = frozenset({"dataclass", "property", "classmethod", "staticmethod"})
_TABLES = (ast.Tuple, ast.List, ast.Set, ast.Dict)
_PASSED_ON = {                                                    # phần của biểu thức mà giá trị của nó có thể chính là, hay chứa
    ast.Attribute: ("value",), ast.Subscript: ("value",), ast.Starred: ("value",), ast.NamedExpr: ("value",), ast.IfExp: ("body", "orelse"),
    ast.BoolOp: ("values",), ast.BinOp: ("left", "right"), ast.Tuple: ("elts",), ast.List: ("elts",), ast.Set: ("elts",), ast.Dict: ("keys", "values"),
    ast.ListComp: ("elt",), ast.SetComp: ("elt",), ast.GeneratorExp: ("elt",), ast.DictComp: ("key", "value")}
_FALSE_DATES = "ngày mà ý thấy là ngày giả, chỉ giờ, thứ và khoảng cách giữa các ngày là thật"
_DATE_TEXT = re.compile(r"\d{4}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|\d{4,}|VN30F\d|41I1")
_DATE_FORMAT = re.compile(r"%[-#]?[YyGmdjxcDFUWVsB]")


class Unreadable(ValueError):
    """File không soát được. Lời báo nêu dòng và lý do."""


def parse(source: Union[str, bytes]) -> ast.Module:
    try:
        tree = ast.parse(source)
        level, depth = [tree], 0
        while level:
            level, depth = [c for n in level for c in ast.iter_child_nodes(n)], depth + 1
    except (SyntaxError, ValueError) as exc:                            # ValueError: có byte 0
        raise Unreadable(f"dòng {getattr(exc, 'lineno', 0) or 0}: không phải Python hợp lệ") from None
    except (RecursionError, MemoryError):
        depth = MAX_DEPTH + 1
    if depth > MAX_DEPTH:
        raise Unreadable(f"dòng 0: biểu thức hay chuỗi elif lồng quá {MAX_DEPTH} tầng, giống bảng thuộc lòng hơn là một luật")
    return tree


def _allowed_imports(module: str) -> str:
    if module.startswith("strategy."):
        return f"viết: from {module} import <tên hàm>"
    names = _IMPORTS.get(module)
    if names:
        return f"{module} chỉ cho lấy {', '.join(sorted(names))}"
    free = [m for m, only in _IMPORTS.items() if only is _ANY]
    return f"chỉ được dùng {', '.join(free)}, strategy.<file>, và vài tên của {', '.join(sorted(set(_IMPORTS) - set(free) - {'__future__'}))}"


def _constant(n: Optional[ast.AST]) -> bool:
    """Giá trị không đổi được và không chạy code nào của ý lúc import."""
    if n is None or isinstance(n, (ast.Constant, ast.Name)):
        return True
    if isinstance(n, ast.Attribute):
        return isinstance(n.value, ast.Name) and (n.attr.isupper() or n.value.id in _IMMUTABLE_OWNERS)         # SignalAction.ENTER_LONG
    if isinstance(n, ast.Tuple):
        return all(map(_constant, n.elts))
    if isinstance(n, ast.Subscript):                                    # _GIO[0], Literal[-1, 1], Callable[[Bar], float]
        return _constant(n.value) and not any(isinstance(x, ast.Call) for x in ast.walk(n.slice))
    if isinstance(n, ast.UnaryOp):
        return _constant(n.operand)
    if isinstance(n, ast.BinOp):
        return _constant(n.left) and _constant(n.right)
    if isinstance(n, ast.Call) and (getattr(n.func, "id", None) in _IMMUTABLE_CALLS or isinstance(n.func, ast.Attribute) and
                                    getattr(n.func.value, "id", None) == "math"):
        given = [x for a in n.args for x in (a.elts if isinstance(a, (ast.List, ast.Set)) else [a])]           # frozenset({0, 1})
        return all(map(_constant, given)) and all(_constant(k.value) for k in n.keywords)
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
        refused = [(a.name, a.name) for a in n.names if _IMPORTS.get(a.name, frozenset()) is not _ANY]
    else:
        module = ".".join(["strategy"] * bool(n.level) + [n.module] * bool(n.module))                         # from .x import y
        known, names = module in _IMPORTS or module.startswith("strategy."), _IMPORTS.get(module, _ANY)
        refused = [(f"{module}.{a.name}", f"{module}.{a.name}" if module == "strategy" else module) for a in n.names
                   if n.level or not known or a.name == "*" or a.name.startswith("__") or not (names is _ANY or a.name in names)]
    for name, module in refused:
        bad(n, f"import {name}: {_allowed_imports(module)}")
    if not refused and id(n) not in top:
        bad(n, "import phải nằm ở đầu file: lúc ý chạy thì không còn được đọc file nào")


def _check_module_level(tree: ast.Module, bad) -> None:
    for i, n in enumerate(tree.body):
        if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef)):
            continue
        if i == 0 and isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            continue                                                    # docstring
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            if not _constant(n.value):
                bad(n, "ở mức module chỉ đặt được hằng số: list, dict, set thì viết thành tuple, thứ phải tính thì dựng trong __init__")
            continue
        bad(n, "có lệnh chạy ngay lúc import")


def _check_class(n: ast.ClassDef, bad) -> None:
    for x in n.body:
        v = x.value if isinstance(x, (ast.Assign, ast.AnnAssign)) else None
        is_field = isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "field"
        if v is not None and not is_field and not _constant(v):
            bad(x, "ở cấp lớp chỉ đặt được hằng số: viết thành tuple, hoặc field(default_factory=…)")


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
        tree = parse(source)
    except Unreadable:                                                  # `problems` sẽ nêu
        return frozenset()
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef):
            typed |= {x.target.id for x in n.body if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name)}
            loose |= {x.name for x in n.body if isinstance(x, ast.FunctionDef)}
            loose |= {t.id for x in n.body if isinstance(x, ast.Assign) for to in x.targets for t in ast.walk(to) if isinstance(t, ast.Name)}
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and getattr(n.value, "id", None) == "self":
            loose.add(n.attr)
    return frozenset(typed | (loose - _PART_OF_A_DATE))


def _roots(v: Optional[ast.AST], dated: frozenset[str], makes: set[str]) -> set[str]:
    """Tên đứng đầu của mọi thứ mà `v` có thể chính là nó hay lấy ra từ nó: `self.a[i].b` và `max(self.ds)` → self. Thứ mới dựng từ lớp hay hàm của
    file (`makes`) thì không có tên nào. Đi qua một tên cho ra ngày giờ (`dated`) thì trả về tên đó."""
    if isinstance(v, ast.Call):
        if isinstance(v.func, ast.Attribute):
            return _roots(v.func, dated, makes) - (makes - dated)       # Phu.tao(m)
        name, first = getattr(v.func, "id", "?"), getattr(v.args[0], "id", None) if v.args else None
        if name in ("map", "defaultdict") and first in makes:           # bên trong toàn thứ mà `first` dựng ra
            name = first
        if name in dated or name in ("type", "?"):                      # type(x) là một lớp
            return {name}
        inside = [] if name in makes else v.args
    elif isinstance(v, ast.Name) or isinstance(v, ast.Attribute) and v.attr in dated:
        return {_name(v)}
    else:
        inside = [x for part in _PASSED_ON.get(type(v), ()) for y in [getattr(v, part)] for x in (y if isinstance(y, list) else [y])]
    return set().union(*(_roots(x, dated, makes) for x in inside))


def _name(n: ast.AST) -> Optional[str]:
    """`luc` của `luc`, `self.luc`, `self.luc[0]`."""
    return _name(n.value) if isinstance(n, ast.Subscript) else getattr(n, "id", None) or getattr(n, "attr", None)


def _pairs(to: ast.AST, v: Optional[ast.AST]) -> list[tuple[ast.AST, Optional[ast.AST]]]:
    """(đích, giá trị) của phép gán `to = v`; `lenh, gia = self.lenh, bar.close` thì ghép từng cặp."""
    if isinstance(to, (ast.Tuple, ast.List)):
        pairs = isinstance(v, ast.Tuple) and len(v.elts) == len(to.elts)
        return [b for i, t in enumerate(to.elts) for b in _pairs(t, v.elts[i] if pairs else v)]
    return _pairs(to.value, v) if isinstance(to, ast.Starred) else [(to, v)]


def _item(v: ast.AST) -> ast.AST:
    """Thứ mà `for … in v` lấy ra mỗi lần: `zip(a, b)` cho một cặp (của a, của b), `enumerate(a)` cho (số, của a)."""
    name = getattr(v.func, "id", None) if isinstance(v, ast.Call) and v.args else None
    return (ast.Tuple([_item(a) for a in v.args]) if name == "zip" else
            ast.Tuple([ast.Constant(0), _item(v.args[0])]) if name == "enumerate" else v)


def _bound(nodes: list[ast.AST]) -> list[tuple[ast.AST, Optional[ast.AST]]]:
    return [b for n in nodes for to, v in (
        [(to, n.value) for to in n.targets] if isinstance(n, ast.Assign) else
        [(n.target, n.value)] if isinstance(n, (ast.AnnAssign, ast.NamedExpr)) else
        [(n.target, _item(n.iter))] if isinstance(n, (ast.For, ast.comprehension)) else []) for b in _pairs(to, v)]


def _is_own_file(module: Optional[str]) -> bool:
    return (module or "").startswith("strategy.") and module != "strategy.base"


def _words(kind: Optional[ast.AST]) -> set[str]:
    return set(re.findall(r"\w+", ast.unparse(kind))) if kind else set()  # cả khi kiểu viết trong dấu nháy


def _dated(nodes: list[ast.AST], makes: set[str]) -> frozenset[str]:
    """Mọi tên (biến, trường, hàm) mà ở đâu đó trong file là một ngày giờ: khai kiểu như vậy, hoặc được gán, được nhét vào, trả về một ngày."""
    values = [(_name(to), v) for to, v in _bound(nodes)]
    values += [(f.name, r.value) for f in nodes if isinstance(f, ast.FunctionDef) for r in ast.walk(f) if isinstance(r, (ast.Return, ast.Yield))]
    values += [(_name(n.func.value), a) for n in nodes if isinstance(n, ast.Call) and getattr(n.func, "attr", None) in _FILLING for a in n.args]
    kinds = [(n.arg, _words(n.annotation)) for n in nodes if isinstance(n, ast.arg)]
    kinds += [(_name(n.target), _words(n.annotation)) for n in nodes if isinstance(n, ast.AnnAssign)]
    kinds += [(n.name, _words(n.returns)) for n in nodes if isinstance(n, ast.FunctionDef)]
    dated, more = frozenset(), _DATES
    while not more <= dated:
        dated |= more
        more = {n for n, v in values if _roots(v, dated, makes) & dated} | {n for n, words in kinds if words & dated}
    return dated


def _owners(tree: ast.Module) -> tuple[set[int], set[int]]:
    """Hai tập nút `x.thuộc_tính`:
    - được ghi, vì `x` là đối tượng của riêng ý: `self.lenh`; `lenh` sau `lenh = self.lenh`; `m` trong `for m in self.cac_muc`; tham số của hàm
      phụ. Module, lớp, biến chung của file, nến và ctx thì không, kể cả qua một tên khác: ghi vào đó là nhớ ở chỗ người duyệt không ngờ tới;
    - được đọc `.day`, `.month`…, vì `x` chắc chắn là đối tượng của riêng ý và không phải một ngày."""
    nodes = list(ast.walk(tree))
    makes = {n.name for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
    makes |= {a.asname or a.name for n in nodes if isinstance(n, ast.ImportFrom) and _is_own_file(n.module) for a in n.names}
    dated, may_write, may_read = _dated(nodes, makes), set(), set()
    for f in (n for n in nodes if isinstance(n, ast.FunctionDef)):
        inside = list(ast.walk(f))
        args, bound = [n for n in inside if isinstance(n, ast.arg)], [(to.id, v) for to, v in _bound(inside) if isinstance(to, ast.Name)]
        given = {a.arg for a in f.args.args[1:]} if f.name == "on_bar" else set()                       # bar, ctx
        sure = {a.arg for a in args if _words(a.annotation) & makes and not _words(a.annotation) & dated}
        for names, dates, out in (({a.arg for a in args} - {"cls"} - given, frozenset(), may_write), (sure | {"self"}, dated, may_read)):
            names |= {name for name, _ in bound}
            while others := {name for name, v in bound if not _roots(v, dates, makes) <= names} & names:
                names -= others
            out |= {id(n) for n in inside if isinstance(n, ast.Attribute) and _roots(n.value, dates, makes) <= names}
    return may_write, may_read


def _declared(tree: ast.Module) -> set[int]:
    """`<hàm của file này>.<thuộc tính> = hằng số` ở mức module: khai báo, không phải trí nhớ."""
    functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    return {id(t) for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id in functions}


def _check_attribute(n: ast.Attribute, declared: set[int], own: frozenset[str], may_write: set[int], may_read: set[int], bad) -> None:
    owner = n.value.id if isinstance(n.value, ast.Name) else None
    if n.attr in ("__init__", "__post_init__") and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", None) == "super":
        return
    private = n.attr.startswith("_") and owner not in ("self", "cls") and n.attr != "_replace" and (n.attr not in own or n.attr.endswith("_"))
    its_own = owner in ("self", "cls") or (n.attr in own and id(n) in may_read)
    if n.attr in _FRAMES or n.attr.startswith("__") or private:         # `_x_` là tên riêng của Enum, `_replace` là của NamedTuple
        bad(n, f"thuộc tính .{n.attr} chọc vào ruột Python")
    elif n.attr in _BY_TEXT:
        bad(n, f".{n.attr} với tới được thứ không nằm trong nến; viết bằng f-string, còn hàm của mình thì đặt tên khác")
    elif n.attr in _CLOCK and not its_own:
        bad(n, f".{n.attr} đọc đồng hồ máy")
    elif n.attr in _PART_OF_A_DATE and not its_own:
        bad(n, f".{n.attr}: {_FALSE_DATES}; nếu đây là trường của mình thì đặt tên khác")
    elif n.attr in ("min", "max") and owner not in ("self", "cls", "time") and (n.attr not in own or _roots(n.value, _DATES, set()) & _DATES):
        bad(n, f".{n.attr}: {_FALSE_DATES}" + ("" if n.attr in own else
               f"; nếu đây là trường của một lớp trong file thì khai kiểu cho nó ngay dưới tên lớp: `{n.attr}: …`"))
    if isinstance(n.value, ast.Attribute) and n.value.attr == "symbol":
        bad(n, "mổ xẻ mã hợp đồng để biết tháng năm")
    if isinstance(n.ctx, (ast.Store, ast.Del)) and owner != "self" and id(n) not in declared and not (n.attr in own and id(n) in may_write):
        bad(n, f"sửa thuộc tính .{n.attr} của đối tượng không phải của mình; trạng thái của ý thì khai trong lớp của mình rồi viết "
               f"self.<tên>.{n.attr} = …")


def _check_width(n: ast.stmt, bad) -> None:
    """Bảng viết không cần dấu ngoặc: `(L + S + …)[i]`, `gom(L, S, …)`, `dict(o0=L, …)`, tên trường của một lớp."""
    size, most, todo = 0, MAX_WIDTH, [n]
    if isinstance(n, ast.ClassDef):
        size, most = len(n.body), MAX_CONSTANTS
    elif isinstance(n, ast.FunctionDef):
        size, most = sum(isinstance(x, ast.arg) for x in ast.walk(n.args)), MAX_CONSTANTS
    else:
        while todo:
            inner = [x for x in ast.iter_child_nodes(todo.pop()) if not isinstance(x, ast.stmt)]
            size += sum(isinstance(x, (ast.Name, ast.Constant, ast.keyword, ast.arg)) for x in inner)
            todo += inner
    if size > most:
        bad(n, f"{size} tên và số trong một câu lệnh, một lớp hay một danh sách tham số (tối đa {most}): giống bảng thuộc lòng hơn là một luật")


def _check_constant(n: ast.Constant, bad) -> None:
    v = n.value
    if isinstance(v, str) and _DATE_TEXT.search(v):
        bad(n, f"chuỗi {v[:30]!r} giống ngày hoặc mã hợp đồng")
    elif isinstance(v, (int, float, complex)) and not isinstance(v, bool) and abs(v) >= _PRICE_LIKE:
        bad(n, f"số {v} giống mức giá, năm hoặc ngày viết liền; viết theo ADR, time(9, 45), timedelta(minutes=15), hay math.inf cho số lớn vô cùng")


def _explanations(tree: ast.AST) -> tuple[set[int], set[int]]:
    """(nút nằm trong `reason=`, nút nằm trong lời báo lỗi): chữ cho người đọc, không phải dữ liệu."""
    reasons = {id(x) for n in ast.walk(tree) if isinstance(n, ast.keyword) and n.arg == "reason" for x in ast.walk(n)}
    return reasons, {id(x) for n in ast.walk(tree) if isinstance(n, ast.Raise) for x in ast.walk(n)}


def _weight(v) -> int:
    """Một số thường, một chữ ngắn là 1; dài hơn thì nặng hơn, vì một số 15 chữ số hay một chữ 40 ký tự chứa được cả một bảng."""
    if isinstance(v, str):
        return max(1, math.ceil(len(v) / 4))
    if isinstance(v, bool) or not isinstance(v, (int, float, complex)):
        return 0
    return max(1, math.ceil(len(re.sub(r"e.*|\D", "", repr(v)).lstrip("0")) / 4))


def _cells(n: ast.AST) -> list[ast.AST]:
    """Các ô của một hàng: phần tử trong ngoặc, giá trị của dict, đối số của một lời gọi dài (`hang(L, S, S, …)`)."""
    if isinstance(n, ast.Call):
        args = [*n.args, *(k.value for k in n.keywords)]
        return args if len(args) > MAX_ARGS else []
    return n.values if isinstance(n, ast.Dict) else n.elts if isinstance(n, _TABLES) else []


def constants(source: Union[str, bytes]) -> int:
    """Số hằng số (số và chữ) của file, không kể chú thích, `reason=` và lời báo lỗi. Bảng viết bằng tên (`L, S, S, L`) hay True, False cũng là
    bảng: ô nào không có hằng số thì tính là 1."""
    tree = parse(source)
    skip = _docstrings(tree).union(*_explanations(tree))

    def weight(n: ast.AST) -> int:
        return sum(_weight(x.value) for x in ast.walk(n) if isinstance(x, ast.Constant) and id(x) not in skip)
    kinds = {id(n.slice) for n in ast.walk(tree) if isinstance(n, ast.Subscript)}                                # tuple[Bar, float]
    cells = [c for n in ast.walk(tree) if id(n) not in kinds and not isinstance(getattr(n, "ctx", None), ast.Store)
             for c in _cells(n) if not isinstance(c, _TABLES)]
    return weight(tree) + sum(not weight(c) for c in cells)


def problems(source: Union[str, bytes], own: frozenset[str] = frozenset()) -> list[str]:
    """Các lý do KHÔNG cho file này vào phòng thi; [] = sạch. `own` là `own_names` của các file khác mà ý dùng."""
    try:
        tree = parse(source)
    except Unreadable as exc:
        return [str(exc)]
    found: set[tuple[int, str]] = set()
    bad = lambda n, why: found.add((getattr(n, "lineno", 0), why))   # noqa: E731
    declared, own, docs, top = _declared(tree), own | own_names(source), _docstrings(tree), set(map(id, tree.body))
    may_write, may_read = _owners(tree)
    in_reason, in_raise = _explanations(tree)
    _check_module_level(tree, bad)
    _check_self(tree, bad)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            _check_imports(n, top, bad)
        elif isinstance(n, ast.Name) and (n.id.startswith("__") or n.id in _NAMES and not isinstance(n.ctx, ast.Store)):
            bad(n, f"{n.id} của Python không dùng được trong ý; nếu là tên mình đặt thì đặt tên khác")
        elif isinstance(n, ast.Match):
            bad(n, "match/case đọc được thuộc tính theo tên; viết bằng if/elif")
        elif isinstance(n, ast.Attribute):
            _check_attribute(n, declared, own, may_write, may_read, bad)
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
        if isinstance(n, ast.stmt):
            _check_width(n, bad)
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
                own = _is_own_file(n.module)                                            # tên tự đặt, chỉ nằm ở file khác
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
        if isinstance(n.value, ast.UnaryOp) and isinstance(n.value.operand, ast.Constant):
            n.value = n.value.operand                                # tham số đổi dấu cũng là đổi tham số: `side` 1 thành -1 vẫn là luật đó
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
    tree = parse(source)
    docs = _docstrings(tree)
    for n in ast.walk(tree):
        body = getattr(n, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and id(body[0].value) in docs:
            n.body = body[1:]
    bare = _Bare(tree)
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    return hashlib.sha256(_dump(bare.visit(tree)).encode()).hexdigest()
