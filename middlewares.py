import time
from collections import defaultdict
from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
from config import ADMIN_IDS


class RateLimitMiddleware(BaseMiddleware):
    """Protects the bot from spam / flood / bot-attack bursts per user."""

    def __init__(self, min_interval_sec: float = 0.15, max_per_10s: int = 25):
        self.min_interval = min_interval_sec
        self.max_per_10s = max_per_10s
        self._last_seen: Dict[int, float] = {}
        self._burst: Dict[int, list[float]] = defaultdict(list)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if not user:
            return await handler(event, data)

        uid = user.id
        if uid in ADMIN_IDS:
            return await handler(event, data)

        now = time.monotonic()
        last = self._last_seen.get(uid, 0.0)
        if now - last < self.min_interval:
            if isinstance(event, CallbackQuery):
                await event.answer("⏳ Too fast! Please slow down.", show_alert=False)
            return None

        history = [t for t in self._burst[uid] if now - t <= 10.0]
        if len(history) >= self.max_per_10s:
            self._burst[uid] = history
            if isinstance(event, Message):
                await event.answer("⚠️ Too many requests! Please wait a few seconds.")
            elif isinstance(event, CallbackQuery):
                await event.answer("⚠️ Too many requests! Wait a few seconds.", show_alert=True)
            return None

        history.append(now)
        self._burst[uid] = history
        self._last_seen[uid] = now
        return await handler(event, data)
