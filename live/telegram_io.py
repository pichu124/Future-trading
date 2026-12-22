"""Gửi/đọc Telegram NGOÀI vòng giao dịch (sự cố 21/12/2026).

13:01:29 getUpdates treo 10 s (ConnectTimeout tới api.telegram.org) ngay trong `Runner.step()`: lần ping broker cuối
của vòng đó cũ đi 10 s trước khi tới `risk.check` ⇒ risk tưởng broker mất kết nối (10,0 s > 10 s) ⇒ hedge khẩn cấp
huỷ stop ⇒ vị thế đóng sau 42 s. Gửi cảnh báo cũng vậy: `telegram.notify` thử lại nhiều lần, mỗi lần tới 10 s.

Ở đây:
- `notify(text)` chỉ xếp hàng rồi trả ngay (hàm đồng bộ ⇒ hợp với mọi chỗ gọi `res = notify(...)`); `run_sender()`
  (tác vụ nền) gửi lần lượt từng tin trong luồng phụ, giữ thứ tự. Hàng đợi có trần, đầy thì bỏ tin CŨ nhất.
- `fetch_commands()` trả ngay các lệnh `run_poller()` (tác vụ nền) đã đọc được; mỗi lệnh trả đúng một lần.
- Bị huỷ (runner thoát) ⇒ `run_sender` cố gửi nốt hàng đợi trong `drain_timeout_s` (báo cáo cuối ngày xếp hàng ngay
  trước đó), quá hạn thì bỏ — không để Telegram chết giữ tiến trình lại.
Lỗi gửi/đọc chỉ ghi log + đếm; nội dung tin không ghi lại ở đây (runner đã log).
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from typing import Any, Awaitable, Callable, Optional

log = logging.getLogger(__name__)


class TelegramIO:
    def __init__(self, send: Callable[[str], Any], fetch: Optional[Callable[[], list[str]]] = None, *,
                 poll_s: float = 3.0, idle_s: float = 0.2, drain_timeout_s: float = 20.0, max_queue: int = 500):
        self._send, self._fetch = send, fetch
        self.poll_s, self.idle_s, self.drain_timeout_s = poll_s, idle_s, drain_timeout_s
        self._out: deque[str] = deque(maxlen=max_queue)
        self._cmds: list[str] = []
        self._counts = {"sent": 0, "send_errors": 0, "dropped": 0, "polls": 0, "poll_errors": 0}

    # ------------------------------------------------------------------ phía runner (không chờ mạng) ----

    def notify(self, text: str) -> None:
        if len(self._out) == self._out.maxlen:
            self._counts["dropped"] += 1
            log.warning("telegram_io: hàng đợi đầy (%d) ⇒ bỏ tin cũ nhất", self._out.maxlen)
        self._out.append(str(text))

    async def fetch_commands(self) -> list[str]:
        out, self._cmds = self._cmds, []
        return out

    def pending(self) -> tuple[str, ...]:
        return tuple(self._out)

    def stats(self) -> dict:
        return {**self._counts, "queued": len(self._out)}

    def tasks(self) -> list[Callable[[], Awaitable[None]]]:
        """Các tác vụ nền cho `Runner(background=...)`."""
        return [self.run_sender] + ([self.run_poller] if self._fetch is not None else [])

    # ------------------------------------------------------------------ tác vụ nền ----

    async def _send_one(self, text: str) -> None:
        try:
            await asyncio.to_thread(self._send, text)
            self._counts["sent"] += 1
        except Exception as exc:
            self._counts["send_errors"] += 1
            log.warning("telegram_io: gửi lỗi: %s: %s", type(exc).__name__, exc)

    async def run_sender(self) -> None:
        try:
            while True:
                if self._out:
                    await self._send_one(self._out.popleft())
                else:
                    await asyncio.sleep(self.idle_s)
        except asyncio.CancelledError:
            await self._drain()
            raise

    async def _drain(self) -> None:
        deadline = time.monotonic() + self.drain_timeout_s
        while self._out:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            text = self._out.popleft()
            try:
                await asyncio.wait_for(self._send_one(text), timeout=left)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                break
        if self._out:
            log.warning("telegram_io: thoát còn %d tin chưa gửi (Telegram không trả lời trong %.0f s)",
                        len(self._out), self.drain_timeout_s)

    async def run_poller(self) -> None:
        if self._fetch is None:
            return
        while True:
            try:
                cmds = await asyncio.to_thread(self._fetch)
                self._counts["polls"] += 1
                self._cmds.extend(cmds or [])
            except Exception as exc:
                self._counts["poll_errors"] += 1
                log.warning("telegram_io: đọc lệnh lỗi: %s: %s", type(exc).__name__, exc)
            await asyncio.sleep(self.poll_s)
