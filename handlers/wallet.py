import os
import re
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import database as db
from binance_api import verify_binance_payment
from config import ADMIN_IDS
from keyboards import add_money_kb, cancel_kb, deposit_approve_kb, force_join_kb
from utils import fmt_money, check_force_join
from handlers.start import ensure_access

router = Router()


class DepositStates(StatesGroup):
    waiting_binance_trx = State()
    waiting_manual_amount = State()
    waiting_manual_trx = State()


@router.message(F.text == "💳 Add Money")
async def menu_add_money(message: Message, state: FSMContext):
    await state.clear()
    if not await ensure_access(message):
        return
    banner_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "assets",
        "payment_banner.jpg",
    )
    caption = (
        "💳 **Add Money to Your Wallet**\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "💲 **Binance Pay** — Auto Verify (Instant)\n"
        "🩷 **bKash**, 🟠 **Nagad** & 🟣 **Rocket** — Fast Manual Confirm\n\n"
        "👇 Select a payment method below:"
    )
    s = await db.get_all_settings()
    kb = add_money_kb(s)
    if os.path.exists(banner_path):
        await message.answer_photo(
            photo=FSInputFile(banner_path),
            caption=caption,
            reply_markup=kb,
            parse_mode="Markdown",
        )
        return
    await message.answer(
        caption,
        reply_markup=kb,
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "deposit_history")
async def cb_deposit_history(callback: CallbackQuery):
    deps = await db.get_user_deposits(callback.from_user.id, limit=10)
    if not deps:
        await callback.answer("No deposit history yet.", show_alert=True)
        return
    lines = ["📜 **Your Recent Deposits**\n"]
    for d in deps:
        icon = "✅" if d["status"] == "approved" else ("❌" if d["status"] == "rejected" else "⏳")
        lines.append(
            f"{icon} **#{d['id']}** — {d['method'].upper()} | **{fmt_money(d['amount'])}** (`{d['status']}`)\n"
            f"   └ TrxID: `{d['trx_id']}`"
        )
    s = await db.get_all_settings()
    try:
        await callback.message.edit_text(
            "\n".join(lines), reply_markup=add_money_kb(s), parse_mode="Markdown"
        )
    except Exception:
        await callback.message.answer(
            "\n".join(lines), reply_markup=add_money_kb(s), parse_mode="Markdown"
        )
    await callback.answer()


# ---------------- BINANCE AUTO PAY ----------------
@router.callback_query(F.data == "deposit_binance")
async def cb_deposit_binance(callback: CallbackQuery, state: FSMContext):
    joined, link = await check_force_join(callback.bot, callback.from_user.id)
    if not joined:
        await callback.answer("🔒 Please join our channel first!", show_alert=True)
        await callback.message.answer("🔒 Please join our channel first:", reply_markup=force_join_kb(link))
        return
    if await db.get_setting("binance_enabled", "1") != "1":
        await callback.answer("❌ Binance payment is currently disabled.", show_alert=True)
        return

    user_deps = await db.get_user_deposits(callback.from_user.id, limit=10)
    pending_count = sum(1 for d in user_deps if d["status"] == "pending")
    if pending_count >= 2:
        await callback.answer("⏳ You already have 2 pending deposits. Wait for admin approval!", show_alert=True)
        return

    pay_id = await db.get_setting("binance_pay_id", "Not Set")
    rate = await db.get_setting("usdt_rate", "120")

    await state.set_state(DepositStates.waiting_binance_trx)
    caption = (
        f"🟡 **Binance Auto Payment**\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"1️⃣ Send USDT to Binance Pay ID / UID:\n`{pay_id}`\n"
        f"💱 Exchange Rate: **1 USDT = {rate} {fmt_money(0).split()[-1]}**\n\n"
        f"2️⃣ After sending, paste your **Binance Order ID** or **TxID** below.\n"
        f"⚡ Your balance will be verified & added automatically!"
    )
    logo_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "assets",
        "binance_logo.jpg",
    )
    await callback.answer()
    if os.path.exists(logo_path):
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.message.answer_photo(
            photo=FSInputFile(logo_path),
            caption=caption,
            reply_markup=cancel_kb(),
            parse_mode="Markdown",
        )
        return

    await callback.message.edit_text(
        caption,
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )


@router.message(DepositStates.waiting_binance_trx)
async def process_binance_trx(message: Message, state: FSMContext):
    trx_id = message.text.strip()
    if len(trx_id) < 4:
        await message.answer("❌ Invalid Order ID / TxID. Please try again.")
        return

    if await db.is_trx_used(trx_id):
        await message.answer("⚠️ This Transaction / Order ID has already been used!")
        await state.clear()
        return

    wait_msg = await message.answer("⏳ Verifying payment with Binance API...")
    api_key, api_secret = await db.get_binance_credentials()
    res = await verify_binance_payment(api_key, api_secret, trx_id)

    if not res.get("found"):
        await wait_msg.edit_text(
            f"❌ Verification Failed:\n{res.get('error', 'Not found.')}\n\n"
            f"Please double-check your Order ID / TxID or try again.",
            reply_markup=cancel_kb(),
        )
        return

    usdt_amount = float(res["amount"])
    try:
        rate = float(await db.get_setting("usdt_rate", "120"))
    except ValueError:
        rate = 120.0

    credited_amount = round(usdt_amount * rate, 2)
    await db.create_deposit(
        user_id=message.from_user.id,
        method="binance",
        amount=credited_amount,
        trx_id=trx_id,
        sender_info=res.get("source", "Binance"),
        crypto_amount=usdt_amount,
        status="approved",
    )
    await db.update_balance(message.from_user.id, credited_amount)
    ref_info = await db.credit_referral_commission(message.from_user.id, credited_amount, event_type="deposit")

    await state.clear()
    await wait_msg.edit_text(
        f"✅ **Binance Payment Verified!**\n\n"
        f"• Source: {res.get('source')}\n"
        f"• Crypto Received: **{usdt_amount} {res.get('currency', 'USDT')}**\n"
        f"• Credited Balance: **{fmt_money(credited_amount)}**\n"
        f"• Order/TxID: `{trx_id}`",
        parse_mode="Markdown",
    )

    if ref_info:
        try:
            await message.bot.send_message(
                ref_info["referrer_id"],
                f"🎉 You earned **{fmt_money(ref_info['commission'])}** ({ref_info['percent']}%) referral commission from a friend's deposit!",
                parse_mode="Markdown",
            )
        except Exception:
            pass


# ---------------- BKASH / NAGAD / ROCKET MANUAL ----------------
@router.callback_query(F.data.in_({"deposit_bkash", "deposit_nagad", "deposit_rocket"}))
async def cb_deposit_manual(callback: CallbackQuery, state: FSMContext):
    joined, link = await check_force_join(callback.bot, callback.from_user.id)
    if not joined:
        await callback.answer("🔒 Please join our channel first!", show_alert=True)
        await callback.message.answer("🔒 Please join our channel first:", reply_markup=force_join_kb(link))
        return

    user_deps = await db.get_user_deposits(callback.from_user.id, limit=10)
    pending_count = sum(1 for d in user_deps if d["status"] == "pending")
    if pending_count >= 2:
        await callback.answer("⏳ You already have 2 pending deposits. Wait for admin approval!", show_alert=True)
        return
    method = callback.data.replace("deposit_", "", 1)
    if await db.get_setting(f"{method}_enabled", "1") != "1":
        await callback.answer(f"❌ {method.upper()} is currently disabled.", show_alert=True)
        return
    titles = {"bkash": "🩷 bKash", "nagad": "🟠 Nagad", "rocket": "🟣 Rocket"}
    title = titles.get(method, method.upper())
    number = await db.get_setting(f"{method}_number", "Not Set")
    note = await db.get_setting(f"{method}_note", "Send Money and submit TrxID.")
    min_dep = await db.get_setting("min_deposit", "10")

    await state.update_data(deposit_method=method)
    await state.set_state(DepositStates.waiting_manual_amount)

    caption = (
        f"{title} **Manual Deposit**\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📱 Number: `{number}`\n"
        f"💵 Min Deposit: **{min_dep}**\n"
        f"ℹ️ {note}\n\n"
        f"👉 Enter the **Amount** you sent (numbers only):"
    )
    logo_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "assets",
        f"{method}_logo.jpg",
    )
    await callback.answer()
    if os.path.exists(logo_path):
        try:
            await callback.message.delete()
        except Exception:
            pass
        await callback.message.answer_photo(
            photo=FSInputFile(logo_path),
            caption=caption,
            reply_markup=cancel_kb(),
            parse_mode="Markdown",
        )
        return

    await callback.message.edit_text(
        caption,
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )


@router.message(DepositStates.waiting_manual_amount)
async def process_manual_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.strip())
        if amount <= 0:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Please enter a valid positive number for the amount.")
        return

    try:
        min_dep = float(await db.get_setting("min_deposit", "10") or 0)
    except ValueError:
        min_dep = 0.0
    if amount < min_dep:
        await message.answer(f"❌ Minimum deposit is **{fmt_money(min_dep)}**. Please enter at least {min_dep}:", parse_mode="Markdown")
        return

    await state.update_data(deposit_amount=amount)
    await state.set_state(DepositStates.waiting_manual_trx)
    await message.answer(
        "🧾 Now enter your **Transaction ID (TrxID)** (and optionally sender last 4 digits):",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )


@router.message(DepositStates.waiting_manual_trx)
async def process_manual_trx(message: Message, state: FSMContext):
    trx_id = (message.text or "").strip()
    if not re.match(r"^[A-Za-z0-9\-_.: ]{6,80}$", trx_id):
        await message.answer("❌ Invalid TrxID. Enter a valid Transaction ID (at least 6 characters).")
        return

    if await db.is_trx_used(trx_id):
        await message.answer("⚠️ This TrxID has already been submitted!")
        await state.clear()
        return

    data = await state.get_data()
    method = data["deposit_method"]
    amount = data["deposit_amount"]

    dep_id = await db.create_deposit(
        user_id=message.from_user.id,
        method=method,
        amount=amount,
        trx_id=trx_id,
        sender_info=f"@{message.from_user.username or 'N/A'}",
        status="pending",
    )
    await state.clear()

    await message.answer(
        f"⏳ **Deposit Request Submitted (#{dep_id})**\n\n"
        f"• Method: **{method.upper()}**\n"
        f"• Amount: **{fmt_money(amount)}**\n"
        f"• TrxID: `{trx_id}`\n\n"
        f"Admin will verify and confirm your balance shortly.",
        parse_mode="Markdown",
    )

    # Notify all admins
    admin_text = (
        f"🔔 **New {method.upper()} Deposit Request (#{dep_id})**\n\n"
        f"👤 User: {message.from_user.full_name} (`{message.from_user.id}`)\n"
        f"💰 Amount: **{fmt_money(amount)}**\n"
        f"🧾 TrxID: `{trx_id}`"
    )
    for admin_id in ADMIN_IDS:
        try:
            await message.bot.send_message(
                admin_id,
                admin_text,
                reply_markup=deposit_approve_kb(dep_id),
                parse_mode="Markdown",
            )
        except Exception:
            pass
