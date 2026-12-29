import asyncio
import logging
import os
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN
import database as db
from middlewares import RateLimitMiddleware
from handlers import start, wallet, shop, admin

logging.basicConfig(level=logging.INFO)


async def _start_health_server():
    port_str = os.getenv("PORT", "").strip()
    if not port_str:
        return
    app = web.Application()

    async def _health(_request):
        return web.Response(text="TOOLS BD Bot is running!")

    app.router.add_get("/", _health)
    app.router.add_get("/health", _health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(port_str))
    await site.start()
    logging.info("Health server listening on port %s", port_str)


async def main():
    if not BOT_TOKEN or BOT_TOKEN == "your_telegram_bot_token_here":
        raise RuntimeError("Please set BOT_TOKEN in your .env file!")

    await db.init_db()
    await _start_health_server()

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    rl = RateLimitMiddleware(min_interval_sec=0.15, max_per_10s=25)
    dp.message.middleware(rl)
    dp.callback_query.middleware(rl)

    dp.include_router(admin.router)
    dp.include_router(start.router)
    dp.include_router(wallet.router)
    dp.include_router(shop.router)

    logging.info("Bot is starting...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
