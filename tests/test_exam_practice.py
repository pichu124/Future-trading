"""Sân tập: thử nhiều ý một lượt bằng máy chấm của phòng thi, mỗi lần đo một dòng trong sổ riêng. Chỉ nến giả."""
import hashlib
import io
import json
import shutil
import time
from contextlib import redirect_stdout
from datetime import date, datetime

import pandas as pd
import pytest

from backtest import fence
from backtest.exam import __main__ as cli
from backtest.exam import bars, fake, lock, practice, registry, room
from backtest.exam import run as R
from backtest.robustness import count_logged_trials
from scripts import import_entrade_1m
from tests.exam_tools import CAL, REPO, edit, exam_store, sessions, small_tree
from tests.test_exam_run import LOG, commit, git, unsettle
from tests.test_template import IDEA

NOW = datetime(2027, 1, 9, 9)
FOLDER = "research/exam/yard/2027-01"
OFTEN = IDEA.replace("0.1", "0.01")                                                                        # gần như ngày nào cũng có lệnh
IDEAS = {
    "gio_dau": OFTEN,                                                                                      # kho giả có đà ⇒ lãi
    "gio_dau_nguoc": OFTEN.replace("side: int = 1", "side: int = -1").replace("Kiểu: đà trong ngày", "Kiểu: Đảo chiều."),
    "im_lang": OFTEN.replace("today[0].open", "today[-1].close"),                                           # tín hiệu luôn bằng 0
}


def write(root, name, text):
    f = root / FOLDER / f"{name}.py"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8", newline="\n")
    commit(root)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("san_tap")
    root = small_tree(tmp / "repo")
    exam_store(tmp / "kho")
    (root / "research/log.md").parent.mkdir()
    (root / "research/log.md").write_text(LOG, encoding="utf-8", newline="\n")
    git(tmp, "init", "-q", "--template=", "-b", "main", root)
    for name, text in IDEAS.items():
        write(root, name, text)
    return tmp


@pytest.fixture
def root(built, tmp_path):
    shutil.copytree(built / "repo", tmp_path / "repo")
    return tmp_path / "repo"


@pytest.fixture
def go(built, root):
    def go(*what, store=built / "kho"):
        return cli.main(["--store", str(store), "try", *map(str, what)], place=lock.Place(root, root.parent / "state"), now=NOW)
    return go


def rows(root):
    return [json.loads(ln) for ln in (root / registry.YARD_LOG).read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def tried(built, tmp_path_factory):
    """Cả ba ý một lượt, bằng máy chấm thật: (kho code, mã thoát, màn hình)."""
    root = tmp_path_factory.mktemp("mot_luot") / "repo"
    shutil.copytree(built / "repo", root)
    with redirect_stdout(io.StringIO()) as said:
        code = cli.main(["--store", str(built / "kho"), "try", f"{root}/{FOLDER}"], place=lock.Place(root, root.parent / "state"), now=NOW)
    return root, code, said.getvalue()


class TestABatch:
    def test_every_measurement_is_a_line_in_its_own_book(self, tried):
        root, code, _ = tried
        assert code == 0
        got = {r["strategy"]: r for r in rows(root)}
        assert set(got) == {f"{FOLDER}/{n}.py" for n in IDEAS}
        good, bad, silent = (got[f"{FOLDER}/{n}.py"] for n in IDEAS)
        assert good["net_adr"] > 0 > bad["net_adr"] and good["trades"] == bad["trades"] > 0
        assert good["date"] == "2027-01-09" and good["idea"] == "" and good["commit"] == git(root, "rev-parse", "HEAD")
        assert good["title"] == "Đà của giờ đầu." and good["kind"] == "đà trong ngày"
        assert good["numbers"] == {"side": "1", "threshold": "0.01", "hold": "60", "stop_adr": "0.4"} and bad["numbers"]["side"] == "-1"
        assert "không ra tín hiệu nào" in silent["refused"] and "entries" not in good
        for r in got.values():                                                                              # biết chắc đã thử file nào
            assert r["code"] == hashlib.sha256((root / r["strategy"]).read_bytes()).hexdigest()

    def test_the_book_of_trials_is_untouched(self, tried):
        root, _, _ = tried
        assert (root / "research/log.md").read_text(encoding="utf-8") == LOG
        assert count_logged_trials(root / "research/log.md") == registry.RULES.old_trials

    def test_the_screen_says_which_ones_may_be_registered_and_why_not(self, tried):
        _, _, said = tried
        line = {n: next(ln for ln in said.splitlines() if ln.startswith(n + " ")) for n in IDEAS}
        assert "đủ điều kiện đăng ký" in line["gio_dau"]
        assert "lãi ròng ở sân tập phải dương" in line["gio_dau_nguoc"] and "đủ điều kiện" not in line["gio_dau_nguoc"]
        assert "không ra tín hiệu nào" in line["im_lang"]
        assert "3 lần đo, 2 luật, 2 kiểu" in said and "không phải bằng chứng" in said and registry.YARD_LOG in said

    def test_registering_the_same_file_measures_the_same_numbers(self, tried, built, tmp_path):
        """Thử nhanh bỏ hai phép soi (nhìn trước, nhớ giá) chứ không đo khác."""
        root, tree = tried[0], tmp_path / "cay"
        R.export(lock.Place(root, tmp_path / "state"), "HEAD", tree)
        shutil.copyfile(root / FOLDER / "gio_dau.py", tree / "strategy/gio_dau.py")
        full, quick = R.measure(tree, "strategy.gio_dau:FirstHour", built / "kho"), rows(root)
        quick = next(r for r in quick if r["strategy"].endswith("gio_dau.py"))
        assert {k: quick[k] for k in full if k != "entries"} == {k: v for k, v in full.items() if k != "entries"}


def test_the_sample_in_the_guide_is_accepted(root):
    guide = (REPO / "docs/san_tap.md").read_text(encoding="utf-8")
    write(root, "mau", guide.split("```python\n")[1].split("```")[0])
    x, = practice.ideas(root, [root / FOLDER / "mau.py"], "HEAD")
    assert x.spec == "strategy.mau:FirstHour" and x.note["kind"] == "đà trong ngày" and practice.FOLDER in guide


class TestRefusedBeforeMeasuring:
    @pytest.fixture(autouse=True)
    def never_measured(self, monkeypatch):
        monkeypatch.setattr(R, "measure", lambda *a, **k: pytest.fail("đo khi chưa đủ điều kiện"))

    @pytest.mark.parametrize("change,why", [
        (("Kiểu: đà trong ngày\n", ""), "thiếu dòng 'Kiểu: …'"),
        (("Lý do: người mua đuổi cả buổi vì không muốn lỡ.\n", "Lý do:\n"), "thiếu dòng 'Lý do: …'"),
        (("Nguồn: test\n", ""), "thiếu dòng 'Nguồn: …'"),
        (("Đà của giờ đầu.\n", "\n"), "thiếu tên ý ở dòng đầu"),
        (("    def signal", "    nho = []\n\n    def signal"), "ở cấp lớp chỉ đặt được hằng số"),
        (("0.1\n", "1650.5\n"), "giống mức giá"),
        (("@dataclass\n", "class Hai:\n    pass\n\n\n@dataclass\n"), "đúng một lớp"),
        (("(Template)", ""), "kế thừa Template"),
        (("(Template)", "(Template, dict)"), "kế thừa Template"),
        (("def signal", "def on_bar"), "không viết lại on_bar"),
        (("    def signal", "    def __post_init__(self):\n        self.k = 1\n\n    def signal"), "không viết lại on_bar hay __post_init__"),
        (("def signal", "def signal("), "không phải Python hợp lệ"),
        (("from strategy.template import Template\n", "from strategy.template import Template\nfrom strategy.chua_co import x\n"),
         "chưa có strategy/chua_co.py"),
    ])
    def test_what_the_file_lacks_is_named(self, root, go, capsys, change, why):
        assert IDEA.count(change[0]) >= 1
        write(root, "gio_dau", IDEA.replace(*change, 1))
        assert go(root / FOLDER) == 1
        err = capsys.readouterr().err
        assert why in err and f"{FOLDER}/gio_dau.py" in err and "Chưa đo ý nào" in err
        assert "gio_dau_nguoc" not in err and not (root / registry.YARD_LOG).exists()

    def test_a_name_that_a_strategy_already_has(self, root, go, capsys):
        write(root, "trend_day", IDEA)
        assert go(f"{root}/{FOLDER}/trend_day.py") == 1 and "strategy/trend_day.py" in capsys.readouterr().err

    def test_a_name_python_cannot_import(self, root, go, capsys):
        write(root, "gio-dau", IDEA)
        assert go(f"{root}/{FOLDER}/gio-dau.py") == 1 and "Chưa đo ý nào" in (err := capsys.readouterr().err) and "gio-dau" in err

    def test_two_files_of_one_name(self, root, go, capsys):
        """Máy đo đặt cả lượt vào một thư mục: hai tháng cùng một tên thì ý này đè ý kia."""
        write(root, "../2027-02/gio_dau", IDEA)
        assert go(root / FOLDER, root / "research/exam/yard/2027-02") == 1
        assert "2027-02/gio_dau.py" in (err := capsys.readouterr().err) and "2027-01/gio_dau.py" in err

    def test_an_idea_that_is_not_committed(self, root, go, capsys):
        """Sổ chỉ ghi commit: sửa mà chưa commit thì sau này không ai biết đã thử cái gì."""
        (root / FOLDER / "gio_dau.py").write_text(IDEA.replace("0.1", "0.2"), encoding="utf-8")
        assert go(root / FOLDER) == 1 and "chưa commit" in capsys.readouterr().err

    @pytest.mark.parametrize("where", ["strategy/trend_day.py", "research/exam/yard/chua_co", "research/log.md"])
    def test_files_outside_the_yard_folder(self, root, go, capsys, where):
        assert go(root / where) == 1 and "research/exam/yard/" in capsys.readouterr().err

    @pytest.mark.parametrize("line", ["fill_cost: measured", "stop_fill: 0.25"])
    def test_before_the_cost_audit(self, root, go, capsys, line):
        unsettle(root, line)
        assert go(root / FOLDER) == 1 and "exam." + line.split(":")[0] in capsys.readouterr().err


class TestTheBook:
    FAKE = {"days": 235, "trades": 188, "per_day": 0.8, "busy": 0.7, "net_adr": 3.0, "false_alarm": 1.0, "bars": "ab", "entries": ["2026-04-01 L"]}

    def test_an_interrupted_batch_keeps_what_was_measured(self, root, go, monkeypatch, capsys):
        def measure(tree, spec, store, *how, **k):
            if "nguoc" in spec:
                raise KeyboardInterrupt
            return dict(self.FAKE)
        monkeypatch.setattr(R, "measure", measure)
        monkeypatch.setattr(practice, "WORKERS", 1)
        assert go(root / FOLDER) == 130
        assert [r["strategy"] for r in rows(root)] == [f"{FOLDER}/gio_dau.py"]

    def test_ctrl_c_also_stops_the_measurements_that_are_running(self, root, go, monkeypatch):
        """Không dừng thì cửa sổ lệnh treo thêm tới nửa tiếng, chờ các ý đang đo dở."""
        told = []

        def measure(tree, spec, store, *how, stop):
            if "nguoc" in spec:
                raise KeyboardInterrupt
            until = time.monotonic() + 20
            while not stop() and time.monotonic() < until:
                time.sleep(0.01)
            told.append(stop())
            return dict(self.FAKE)
        monkeypatch.setattr(R, "measure", measure)
        monkeypatch.setattr(practice, "WORKERS", 3)
        assert go(root / FOLDER) == 130 and set(told) == {True}

    def test_the_two_slow_checks_are_left_to_register(self, root, go, monkeypatch):
        """Soi nhìn trước và nhớ mức giá chiếm gần hết thời gian đo: mười ý mà soi cả thì mất cả buổi."""
        asked = []
        monkeypatch.setattr(R, "measure", lambda tree, spec, store, *how, **k: asked.append(how) or dict(self.FAKE))
        assert go(root / FOLDER) == 0 and asked == [("quick",)] * 3

    def test_a_second_batch_runs_while_the_book_is_not_committed(self, root, go, monkeypatch, capsys):
        monkeypatch.setattr(R, "measure", lambda *a, **k: dict(self.FAKE))
        assert go(root / FOLDER) == go(root / FOLDER / "gio_dau.py") == 0
        assert "4 lần đo, 2 luật, 2 kiểu" in capsys.readouterr().out.splitlines()[-2]

    def test_a_broken_store_is_not_a_measurement(self, root, go, built, tmp_path, capsys):
        """Kho nến thiếu thì chưa ý nào được đo: không có dòng nào trong sổ, và lời báo nói về kho chứ không về ý."""
        shutil.copytree(built / "kho", tmp_path / "kho")
        (tmp_path / "kho/VN30F1M/2026-10.parquet").unlink()
        assert go(root / FOLDER, store=tmp_path / "kho") == 1
        assert "2026-10" in capsys.readouterr().err and not (root / registry.YARD_LOG).exists()

    def test_a_fault_is_kept_short(self, root, go, monkeypatch, capsys):
        def measure(*a, **k):
            raise registry.NotAllowed("sân tập: Traceback\n" + "x\n" * 900 + "ZeroDivisionError: division by zero")
        monkeypatch.setattr(R, "measure", measure)
        assert go(root / FOLDER / "gio_dau.py") == 0
        assert rows(root)[0]["refused"] == "ZeroDivisionError: division by zero" and "ZeroDivisionError" in capsys.readouterr().out

    def test_the_approver_hears_about_every_earlier_try_of_the_rule(self, root):
        """Thử ở sân tập dưới tên khác, số khác, rồi mới đăng ký: vẫn là một luật đã đo nhiều lần."""
        rule = registry.purity.skeleton(IDEA)
        for i in range(3):
            registry.log_yard(root, "", f"{FOLDER}/gio_dau.py", "ab", {"rule": rule, "kind": "đà"}, NOW.date())
        registry.log_yard(root, "", f"{FOLDER}/khac.py", "ab", {"rule": "khác", "kind": "Đà"}, NOW.date())
        shutil.copyfile(root / FOLDER / "gio_dau.py", root / "strategy/gio_dau.py")
        edit(root / "strategy/gio_dau.py", "0.01", "0.3")
        commit(root)
        assert registry.rule(root, "strategy.gio_dau:FirstHour") == rule
        assert registry.times_measured(root, "001", "strategy.gio_dau:FirstHour", rule) == 3
        assert registry.yard_totals(root) == {"times": 4, "rules": 2, "kinds": 1}


def test_a_header_may_run_over_several_lines():
    doc = "Tên ý.\n\nKiểu: đà\nLý do: người mua đuổi\n  cả buổi: không muốn lỡ.\n\nNguồn: sách A,\ntrang 5"
    assert practice.header(doc) == {"title": "Tên ý.", "kind": "đà", "reason": "người mua đuổi cả buổi: không muốn lỡ.", "source": "sách A, trang 5"}


def test_the_quick_measurement_skips_only_the_two_slow_checks(monkeypatch):
    from backtest.exam import child
    asked = []
    monkeypatch.setattr(room, "yard", lambda *a, **k: asked.append(k) or {})
    assert child.yard("strategy.x:Y", "kho", lambda s: None) == child.yard("strategy.x:Y", "kho", lambda s: None, "quick") == 0
    assert asked == [{}, {"cuts": 0, "levels": 0}]


@pytest.mark.parametrize("cmd", ["try", "register"])
def test_the_yard_store_is_used_when_it_is_there(tmp_path, cmd):
    """Phiên AI chỉ có kho sân tập; máy thi có kho đầy đủ."""
    assert cli.default_store(tmp_path, cmd) == tmp_path / "ext/entrade_1m"
    (tmp_path / "ext/entrade_yard").mkdir(parents=True)
    assert cli.default_store(tmp_path, cmd) == tmp_path / "ext/entrade_yard"
    assert cli.default_store(tmp_path, "run") == cli.default_store(tmp_path, "bars") == tmp_path / "ext/entrade_1m"


def test_a_yard_only_store_holds_the_same_bars_as_the_full_one(tmp_path):
    """Phiên AI chỉ có kho sân tập, máy thi có kho đầy đủ: phải ra cùng dấu nến, không thì ý nào cũng phải đăng ký lại."""
    full, yard = tmp_path / "full", tmp_path / "yard"
    fake.write_store(full, sessions(date(2025, 7, 1), date(2025, 7, 31)) + sessions(date(2026, 3, 2), date(2026, 3, 31))
                     + sessions(date(2026, 10, 1), date(2026, 10, 30)), seed=3)

    def server(url, params):
        month = full / params["symbol"] / f"{datetime.fromtimestamp(params['from'], import_entrade_1m.VN):%Y-%m}.parquet"
        df = pd.read_parquet(month) if month.is_file() else import_entrade_1m.parse({"t": []})
        t = [int(x.timestamp()) for x in df["ts"]]
        return {"t": t, **{k[0]: df[k].tolist() for k in ("open", "high", "low", "close", "volume")}}
    import_entrade_1m.run_yard(yard, server, pause=0)
    for first, last in fence.spans(fence.YARD):
        got, want = (bars.load(store, first, last, CAL, "research", 1) for store in (yard, full))
        assert got == want != []
    assert not list(yard.rglob("2026-01*")) and len(pd.read_parquet(yard / "VN30F1M/2025-07.parquet")["ts"].dt.date.unique()) == 8
