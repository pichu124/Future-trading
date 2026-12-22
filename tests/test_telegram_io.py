"""Telegram I/O tách khỏi vòng giao dịch (live/telegram_io.py) — sự cố 21/12/2026.

13:01:29 getUpdates treo 10 s (ConnectTimeout) NGAY TRONG `step()` của runner ⇒ lần ping broker cuối cũ đi 10 s ⇒
risk tưởng broker mất kết nối ⇒ hedge khẩn cấp huỷ stop ⇒ vị thế bị đóng sau 42 s. Gửi/đọc Telegram không được làm
vòng giao dịch phải chờ mạng.
"""
import asyncio
import threading
import time

from live.telegram_io import TelegramIO


def _run(coro):
    return asyncio.run(coro)


def test_notify_returns_immediately_even_when_send_hangs():
    release = threading.Event()
    sent: list[str] = []

    def send(text):
        release.wait(5)
        sent.append(text)

    io = TelegramIO(send=send, idle_s=0.01)

    async def main():
        task = asyncio.create_task(io.run_sender())
        t0 = time.monotonic()
        assert io.notify("a") is None and io.notify("b") is None
        assert time.monotonic() - t0 < 0.05                   # không chờ mạng
        await asyncio.sleep(0.05)
        assert sent == []                                     # đang treo ở "a"
        release.set()
        for _ in range(100):
            if len(sent) == 2:
                break
            await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    _run(main())
    assert sent == ["a", "b"]                                 # giữ thứ tự


def test_send_error_does_not_stop_sender():
    sent: list[str] = []

    def send(text):
        if text == "lỗi":
            raise ConnectionError("Telegram timeout")
        sent.append(text)

    io = TelegramIO(send=send, idle_s=0.01)

    async def main():
        task = asyncio.create_task(io.run_sender())
        io.notify("lỗi")
        io.notify("ok")
        for _ in range(100):
            if sent:
                break
            await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    _run(main())
    assert sent == ["ok"] and io.stats()["send_errors"] == 1


def test_cancel_drains_queue_within_timeout():
    """Báo cáo cuối ngày được xếp hàng ngay trước khi runner huỷ tác vụ nền ⇒ vẫn phải gửi đi."""
    sent: list[str] = []
    io = TelegramIO(send=sent.append, idle_s=10, drain_timeout_s=2)

    async def main():
        task = asyncio.create_task(io.run_sender())
        await asyncio.sleep(0.02)
        io.notify("📊 Báo cáo")
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    _run(main())
    assert sent == ["📊 Báo cáo"]


def test_drain_gives_up_after_timeout():
    def send(text):
        time.sleep(0.3)

    io = TelegramIO(send=send, idle_s=10, drain_timeout_s=0.1)

    async def main():
        task = asyncio.create_task(io.run_sender())
        await asyncio.sleep(0.02)
        for i in range(5):
            io.notify(str(i))
        t0 = time.monotonic()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return time.monotonic() - t0

    assert _run(main()) < 1.0                                 # không treo lúc thoát vì Telegram chết


def test_queue_is_bounded_and_drops_oldest():
    io = TelegramIO(send=lambda t: None, max_queue=3)
    for i in range(5):
        io.notify(str(i))
    assert list(io.pending()) == ["2", "3", "4"] and io.stats()["dropped"] == 2


def test_fetch_commands_never_waits_for_network():
    release = threading.Event()
    calls = {"n": 0}

    def fetch():
        calls["n"] += 1
        if calls["n"] == 1:
            release.wait(5)                                   # lần đầu treo như 21/12
            return ["status"]
        return []

    io = TelegramIO(send=lambda t: None, fetch=fetch, poll_s=0.01)

    async def main():
        task = asyncio.create_task(io.run_poller())
        await asyncio.sleep(0.05)
        t0 = time.monotonic()
        assert await io.fetch_commands() == []                # poller đang treo, runner không chờ
        assert time.monotonic() - t0 < 0.05
        release.set()
        got = []
        for _ in range(100):
            got += await io.fetch_commands()
            if got:
                break
            await asyncio.sleep(0.01)
        assert got == ["status"]
        assert await io.fetch_commands() == []                # mỗi lệnh trả đúng một lần
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    _run(main())


def test_poll_error_is_counted_and_polling_continues():
    calls = {"n": 0}

    def fetch():
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("ConnectTimeout")
        return ["kill"] if calls["n"] == 2 else []

    io = TelegramIO(send=lambda t: None, fetch=fetch, poll_s=0.01)

    async def main():
        task = asyncio.create_task(io.run_poller())
        got = []
        for _ in range(200):
            got += await io.fetch_commands()
            if got:
                break
            await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return got

    assert _run(main()) == ["kill"] and io.stats()["poll_errors"] == 1


def test_without_fetch_poller_returns_and_commands_empty():
    io = TelegramIO(send=lambda t: None)
    _run(io.run_poller())
    assert _run(io.fetch_commands()) == []


def test_tasks_lists_sender_and_poller():
    assert len(TelegramIO(send=lambda t: None, fetch=lambda: []).tasks()) == 2
    assert len(TelegramIO(send=lambda t: None).tasks()) == 1


def test_run_with_telegram_serves_startup_otp_and_flushes_final_report():
    """Tác vụ Telegram phải chạy từ TRƯỚC startup (live chờ /otp ở đó) và gửi nốt báo cáo cuối ngày khi runner xong."""
    from live.runner import _run_with_telegram

    sent: list[str] = []
    inbox = [["otp 123456"]]
    io = TelegramIO(send=sent.append, fetch=lambda: inbox.pop() if inbox else [], poll_s=0.01, idle_s=0.01)

    class FakeRunner:
        async def run(self):
            io.notify("⏳ Chờ OTP")
            got = []
            for _ in range(200):
                got += await io.fetch_commands()
                if got:
                    break
                await asyncio.sleep(0.01)
            io.notify("📊 Báo cáo")
            return 0 if got == ["otp 123456"] else 9

    assert _run(_run_with_telegram(FakeRunner(), io)) == 0
    assert sent == ["⏳ Chờ OTP", "📊 Báo cáo"]
