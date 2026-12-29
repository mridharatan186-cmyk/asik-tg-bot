import html
import os
from urllib.parse import quote
from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    FSInputFile,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import database as db
from config import BOT_NAME, LOGO_PATH
from keyboards import main_menu_kb, force_join_kb, cancel_kb
from utils import check_force_join, is_admin, fmt_money

router = Router()
_BOT_USERNAME_CACHE: str = ""


async def _get_bot_username(bot) -> str:
    global _BOT_USERNAME_CACHE
    if not _BOT_USERNAME_CACHE:
        me = await bot.get_me()
        _BOT_USERNAME_CACHE = me.username or ""
    return _BOT_USERNAME_CACHE


class SupportStates(StatesGroup):
    waiting_message = State()


async def ensure_access(message: Message) -> bool:
    user = await db.upsert_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.full_name or "",
    )
    if user.get("is_banned"):
        await message.answer("🚫 Your account has been banned. Contact Support.")
        return False

    joined, link = await check_force_join(message.bot, message.from_user.id)
    if not joined:
        await message.answer(
            f"🔒 **{BOT_NAME} — Force Join Required**\n\n"
            f"Please join our official channel first to unlock the bot:",
            reply_markup=force_join_kb(link),
            parse_mode="Markdown",
        )
        return False
    return True


async def _send_welcome(target_message: Message, user_id: int, full_name: str):
    u = await db.get_user(user_id)
    bal = fmt_money(u["balance"]) if u else fmt_money(0)
    caption = (
        f"⚡️ **{BOT_NAME}-তে স্বাগতম!** ⚡️\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👋 হ্যালো, **{full_name}**\n"
        f"💰 ওয়ালেট ব্যালেন্স: **{bal}**\n\n"
        f"🤖 এখানে যেকোনো অটোমেশন টুলস (১ ডিভাইস লাইসেন্স) পাওয়া যায়\n"
        f"⚡️ ইনস্ট্যান্ট অটো ডেলিভারি ও Binance অটো পেমেন্ট\n"
        f"🩷 bKash / 🟠 Nagad দ্রুত ম্যানুয়াল কনফার্ম\n\n"
        f"👥 আমাদের অফিসিয়াল গ্রুপ:\nhttps://t.me/InstagramToolsBd\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👇 নিচের মেনু থেকে আপনার পছন্দের অপশনটি বেছে নিন:"
    )
    kb = main_menu_kb(is_admin(user_id), await db.get_all_settings())
    if os.path.exists(LOGO_PATH):
        try:
            await target_message.answer_photo(
                photo=FSInputFile(LOGO_PATH),
                caption=caption,
                reply_markup=kb,
                parse_mode="Markdown",
            )
            return
        except Exception:
            pass
    await target_message.answer(caption, reply_markup=kb, parse_mode="Markdown")


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    ref_id = None
    if command.args and command.args.startswith("ref_"):
        try:
            ref_id = int(command.args.split("_", 1)[1])
        except ValueError:
            ref_id = None

    user = await db.upsert_user(
        message.from_user.id,
        message.from_user.username or "",
        message.from_user.full_name or "",
        referred_by=ref_id,
    )
    if user.get("is_banned"):
        await message.answer("🚫 Your account has been banned. Contact Support.")
        return

    joined, link = await check_force_join(message.bot, message.from_user.id)
    if not joined:
        await message.answer(
            f"🔒 **Welcome to {BOT_NAME}!**\n\n"
            f"Please join our channel first, then tap **✅ Check / Joined**:",
            reply_markup=force_join_kb(link),
            parse_mode="Markdown",
        )
        return

    await _send_welcome(message, message.from_user.id, message.from_user.full_name)


@router.callback_query(F.data == "check_force_join")
async def cb_check_force_join(callback: CallbackQuery):
    joined, link = await check_force_join(callback.bot, callback.from_user.id)
    if not joined:
        await callback.answer("❌ You haven't joined the channel yet!", show_alert=True)
        return
    try:
        await callback.message.delete()
    except Exception:
        pass
    await _send_welcome(callback.message, callback.from_user.id, callback.from_user.full_name)


@router.callback_query(F.data == "cancel_action")
async def cb_cancel_action(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await callback.message.edit_text("❌ Action cancelled.")
    except Exception:
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.message.answer("❌ Action cancelled.")
    await callback.answer()


@router.message(F.text == "👤 Profile")
async def show_profile(message: Message):
    if not await ensure_access(message):
        return
    u = await db.get_user(message.from_user.id)
    ref_count = await db.get_referral_count(message.from_user.id)
    orders_count = await db.get_user_orders_count(message.from_user.id)
    comm_pct = await db.get_setting("refer_commission", "0")
    bot_username = await _get_bot_username(message.bot)
    ref_link = f"https://t.me/{bot_username}?start=ref_{message.from_user.id}"
    share_msg = quote(f"🔥 Join {BOT_NAME} for instant 1-Device Tool Licenses & Auto Payment! {ref_link}")
    uname = f"@{u['username']}" if u.get("username") else "N/A"

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📤 Share Now", url=f"https://t.me/share/url?url={quote(ref_link)}&text={share_msg}", style="primary")],
            [
                InlineKeyboardButton(text="📜 Recharge History", callback_data="deposit_history", style="success"),
                InlineKeyboardButton(text="🛍 Buy History", callback_data="buy_history", style="success"),
            ],
            [InlineKeyboardButton(text="🔍 Track Order", callback_data="track_order", style="danger")],
        ]
    )

    text = (
        f"👤 **{BOT_NAME} — Profile**\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📛 Name: **{u['full_name']}**\n"
        f"🔗 Username: {uname}\n"
        f"🆔 User ID: `{u['user_id']}`\n"
        f"💰 Balance: **{fmt_money(u['balance'])}**\n"
        f"📦 Total Orders: **{orders_count}**\n\n"
        f"🔗 Ref Link:\n`{ref_link}`\n"
        f"👥 Total Referrals: **{ref_count}** ({comm_pct}%)\n"
        f"💸 Total Ref Income: **{fmt_money(u['referral_earnings'])}**"
    )
    await message.answer(text, reply_markup=kb, parse_mode="Markdown")


@router.message(F.text == "👥 Refer & Earn")
async def show_refer_and_earn(message: Message):
    if not await ensure_access(message):
        return
    u = await db.get_user(message.from_user.id)
    ref_count = await db.get_referral_count(message.from_user.id)
    comm_pct = await db.get_setting("refer_commission", "0")
    bot_username = await _get_bot_username(message.bot)
    ref_link = f"https://t.me/{bot_username}?start=ref_{message.from_user.id}"

    share_msg = quote(f"🔥 Join {BOT_NAME} for instant 1-Device Tool Licenses & Auto Payment! {ref_link}")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📤 Share Referral Link", url=f"https://t.me/share/url?url={quote(ref_link)}&text={share_msg}")]
        ]
    )
    text = (
        f"👥 **{BOT_NAME} — Refer & Earn**\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Invite your friends and earn **{comm_pct}% commission** every time they deposit or buy a tool!\n\n"
        f"• Total Referrals: **{ref_count}**\n"
        f"• Total Earned: **{fmt_money(u['referral_earnings'])}**\n\n"
        f"🔗 **Your Invite Link:**\n`{ref_link}`"
    )
    await message.answer(text, reply_markup=kb, parse_mode="Markdown")


@router.message(F.text == "🆘 Support")
async def show_support(message: Message):
    if not await ensure_access(message):
        return
    support_link = await db.get_setting("support_link", "https://t.me/your_support")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Contact Support", url=support_link)],
            [InlineKeyboardButton(text="✉️ Send Message to Admin", callback_data="support_ticket")],
        ]
    )
    await message.answer(
        f"🆘 <b>{html.escape(BOT_NAME)} — Support Center</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Need help with a deposit, tool, or HWID reset?\n"
        f"Contact our support or send a direct message to Admin below:",
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.callback_query(F.data == "support_ticket")
async def cb_support_ticket(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SupportStates.waiting_message)
    await callback.message.edit_text(
        "✉️ **Message Admin**\n\nType your message or issue below and Admin will reply shortly:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(SupportStates.waiting_message)
async def fsm_support_message(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("✅ Your message has been sent to Admin! You will receive a reply here soon.")

    reply_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Reply to User", callback_data=f"adm_reply_{message.from_user.id}")]
        ]
    )
    for admin_id in await db.get_all_admin_ids():
        try:
            await message.bot.send_message(
                admin_id,
                f"📩 **New Support Message**\n"
                f"👤 From: {message.from_user.full_name} (@{message.from_user.username or 'N/A'})\n"
                f"🆔 ID: `{message.from_user.id}`\n\n"
                f"💬 Message:\n{message.text}",
                reply_markup=reply_kb,
                parse_mode="Markdown",
            )
        except Exception:
            pass


@router.message(F.text == "📢 Main Channel")
async def show_main_channel(message: Message):
    if not await ensure_access(message):
        return
    channel_link = await db.get_setting("main_channel_link", "https://t.me/your_main_channel")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📢 Open Main Channel", url=channel_link)]]
    )
    await message.answer(
        f"📢 <b>{html.escape(BOT_NAME)} — Official Main Channel</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Stay updated with tool updates, offers & news:\n{html.escape(channel_link)}",
        reply_markup=kb,
        parse_mode="HTML",
    )
