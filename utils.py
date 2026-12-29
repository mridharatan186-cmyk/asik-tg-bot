import logging
import time
from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from config import ADMIN_IDS, CURRENCY
import database as db

_FJ_CACHE: dict[tuple[int, str], float] = {}


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS or user_id in db.EXTRA_ADMIN_SET


def fmt_money(amount: float) -> str:
    return f"{amount:,.2f} {CURRENCY}"


async def check_force_join(bot: Bot, user_id: int) -> tuple[bool, str]:
    """
    Returns (True, "") if user is allowed (force join disabled, admin, or already a member).
    Returns (False, invite_link) if user must join the channel first.
    """
    if is_admin(user_id):
        return True, ""

    enabled = await db.get_setting("force_join_enabled", "0")
    if enabled != "1":
        return True, ""

    channel = (await db.get_setting("force_join_channel", "")).strip()
    invite_link = (await db.get_setting("force_join_link", "")).strip() or "https://t.me"
    if not channel:
        return True, ""

    now = time.monotonic()
    cache_key = (user_id, channel)
    if _FJ_CACHE.get(cache_key, 0.0) > now:
        return True, ""

    try:
        member = await bot.get_chat_member(chat_id=channel, user_id=user_id)
        is_member = member.status in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.CREATOR,
        ) or (
            member.status == ChatMemberStatus.RESTRICTED
            and getattr(member, "is_member", False)
        )
        if is_member:
            _FJ_CACHE[cache_key] = now + 60.0
            return True, ""
        _FJ_CACHE.pop(cache_key, None)
        return False, invite_link
    except Exception as e:
        logging.warning("Force join check failed for channel=%s user=%s: %s", channel, user_id, e)
        return False, invite_link
