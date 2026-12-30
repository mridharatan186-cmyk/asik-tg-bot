import asyncio
import csv
import html
import io
import json
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import database as db
import license_api
from datetime import datetime, timedelta, timezone
from keyboards import (
    admin_main_kb,
    admin_products_kb,
    admin_product_edit_kb,
    deposit_approve_kb,
    cancel_kb,
)
from utils import is_admin, fmt_money

router = Router()


class AdminStates(StatesGroup):
    # Add Product
    prod_name = State()
    prod_category = State()
    prod_desc = State()
    prod_price = State()
    prod_disc = State()
    prod_type = State()
    prod_days = State()
    prod_content = State()

    # Edit single product field
    edit_prod_field = State()
    add_prod_stock = State()

    # Add product day plan
    plan_days = State()
    plan_price = State()

    # Add / rename category
    add_cat_name = State()
    rename_cat_name = State()

    # Add extra admin
    add_admin_id = State()

    # Add promo coupon
    coupon_code = State()
    coupon_disc = State()
    coupon_max = State()

    # Edit setting
    edit_setting_val = State()

    # User manage
    lookup_user_id = State()
    user_balance_delta = State()

    # License manage
    lookup_license_key = State()

    # Support reply
    reply_to_user = State()

    # Manual order delivery
    deliver_order_text = State()

    # Broadcast
    broadcast_msg = State()


def _admin_back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")]]
    )


@router.message(Command("admin"))
@router.message(F.text == "⚙️ Admin Panel")
async def open_admin_panel(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(
        "⚙️ **Admin Control Panel**\n\nControl everything from here:",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "adm_home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.clear()
    await callback.message.edit_text(
        "⚙️ **Admin Control Panel**\n\nControl everything from here:",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


# ---------------- STATS ----------------
@router.callback_query(F.data == "adm_stats")
async def cb_admin_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    s = await db.get_bot_stats()
    text = (
        f"📊 **Bot Statistics**\n\n"
        f"👥 Total Users: **{s['total_users']}**\n"
        f"🛒 Total Orders: **{s['total_orders']}**\n"
        f"💸 Total Sales: **{fmt_money(s['total_sales'])}**\n"
        f"💳 Approved Deposits: **{s['total_deposits']}** ({fmt_money(s['total_deposit_amount'])})\n"
        f"⏳ Pending Deposits: **{s['pending_deposits']}**"
    )
    await callback.message.edit_text(text, reply_markup=_admin_back_kb(), parse_mode="Markdown")
    await callback.answer()


# ---------------- PENDING DEPOSITS ----------------
@router.callback_query(F.data == "adm_deposits")
async def cb_admin_deposits(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    pending = await db.get_pending_deposits()
    if not pending:
        await callback.message.edit_text(
            "✅ No pending deposits right now.", reply_markup=_admin_back_kb()
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        f"💰 **Pending Deposits ({len(pending)})**\nSending each below for action:",
        reply_markup=_admin_back_kb(),
        parse_mode="Markdown",
    )
    for dep in pending[:10]:
        await callback.message.answer(
            f"🔔 **Deposit #{dep['id']}** ({dep['method'].upper()})\n"
            f"👤 User ID: `{dep['user_id']}` ({dep['sender_info']})\n"
            f"💰 Amount: **{fmt_money(dep['amount'])}**\n"
            f"🧾 TrxID: `{dep['trx_id']}`",
            reply_markup=deposit_approve_kb(dep["id"]),
            parse_mode="Markdown",
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_dep_approve_"))
async def cb_approve_deposit(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    dep_id = int(callback.data.split("_")[-1])
    dep = await db.approve_deposit(dep_id)
    if not dep:
        await callback.answer("⚠️ Already processed or not found.", show_alert=True)
        return

    ref_info = await db.credit_referral_commission(dep["user_id"], dep["amount"], event_type="deposit")

    await callback.message.edit_text(
        f"✅ **Deposit #{dep_id} APPROVED**\n"
        f"👤 User: `{dep['user_id']}` | Amount: **{fmt_money(dep['amount'])}** | TrxID: `{dep['trx_id']}`",
        parse_mode="Markdown",
    )
    try:
        await callback.bot.send_message(
            dep["user_id"],
            f"✅ **Deposit Approved (#{dep_id})!**\n\n"
            f"💰 **{fmt_money(dep['amount'])}** has been added to your balance!",
            parse_mode="Markdown",
        )
    except Exception:
        pass

    if ref_info:
        try:
            await callback.bot.send_message(
                ref_info["referrer_id"],
                f"🎉 You earned **{fmt_money(ref_info['commission'])}** ({ref_info['percent']}%) referral commission from a friend's deposit!",
                parse_mode="Markdown",
            )
        except Exception:
            pass
    await callback.answer("Approved!")


@router.callback_query(F.data.startswith("adm_dep_reject_"))
async def cb_reject_deposit(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    dep_id = int(callback.data.split("_")[-1])
    dep = await db.reject_deposit(dep_id)
    if not dep:
        await callback.answer("⚠️ Already processed or not found.", show_alert=True)
        return

    await callback.message.edit_text(
        f"❌ **Deposit #{dep_id} REJECTED**\n"
        f"👤 User: `{dep['user_id']}` | Amount: **{fmt_money(dep['amount'])}** | TrxID: `{dep['trx_id']}`",
        parse_mode="Markdown",
    )
    try:
        await callback.bot.send_message(
            dep["user_id"],
            f"❌ **Deposit Rejected (#{dep_id})**\n\n"
            f"Your {dep['method'].upper()} deposit of **{fmt_money(dep['amount'])}** (TrxID: `{dep['trx_id']}`) was rejected. Contact Support if needed.",
            parse_mode="Markdown",
        )
    except Exception:
        pass
    await callback.answer("Rejected!")


# ---------------- PRODUCTS MANAGEMENT ----------------
@router.callback_query(F.data == "adm_products")
async def cb_admin_products(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    prods = await db.get_products(active_only=False)
    await callback.message.edit_text(
        "🛒 **Manage Products**\nSelect a product to edit, or add a new one:",
        reply_markup=admin_products_kb(prods),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data == "adm_cats")
async def cb_admin_cats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    cats = await db.get_all_categories()
    rows = [
        [InlineKeyboardButton(text="➕ Add New Category", callback_data="adm_cat_add", style="success")]
    ]
    for idx, c in enumerate(cats):
        cnt = len(await db.get_products(active_only=False, category=c))
        rows.append([
            InlineKeyboardButton(text=f"📁 {c} ({cnt} products)", callback_data=f"adm_cat_open_{idx}", style="primary")
        ])
    rows.append([InlineKeyboardButton(text="🔙 Back to Products", callback_data="adm_products")])
    await callback.message.edit_text(
        "📁 **Manage Categories**\n\nTap a category to view its products, rename, or delete:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_cat_open_"))
async def cb_cat_open(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    idx = int(callback.data.split("_")[-1])
    cats = await db.get_all_categories()
    if idx < 0 or idx >= len(cats):
        await callback.answer("Category not found.", show_alert=True)
        return
    c = cats[idx]
    prods = await db.get_products(active_only=False, category=c)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🛒 View Products ({len(prods)})", callback_data=f"adm_cat_prods_{idx}", style="primary")],
            [
                InlineKeyboardButton(text="✏️ Rename Category", callback_data=f"adm_cat_ren_{idx}", style="success"),
                InlineKeyboardButton(text="🗑 Delete Category", callback_data=f"adm_cat_fdel_{idx}", style="danger"),
            ],
            [InlineKeyboardButton(text="🔙 Back to Categories", callback_data="adm_cats")],
        ]
    )
    await callback.message.edit_text(
        f"📁 **Category: {c}**\n\n• Products inside: **{len(prods)}**\n\nChoose an action:",
        reply_markup=kb,
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_cat_prods_"))
async def cb_cat_prods(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    idx = int(callback.data.split("_")[-1])
    cats = await db.get_all_categories()
    if idx < 0 or idx >= len(cats):
        return
    c = cats[idx]
    prods = await db.get_products(active_only=False, category=c)
    rows = [[InlineKeyboardButton(text="➕ Add New Product", callback_data="adm_prod_add", style="success")]]
    for p in prods:
        icon = "🟢" if p["is_active"] else "🔴"
        rows.append([
            InlineKeyboardButton(text=f"{icon} {p['name']} ({p['price']})", callback_data=f"adm_prod_edit_{p['id']}")
        ])
    rows.append([InlineKeyboardButton(text="🔙 Back", callback_data=f"adm_cat_open_{idx}")])
    await callback.message.edit_text(
        f"🛒 **Products in {c}**\nTap any product to edit or delete:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_cat_ren_"))
async def cb_cat_ren_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    idx = int(callback.data.split("_")[-1])
    cats = await db.get_all_categories()
    if idx < 0 or idx >= len(cats):
        return
    await state.update_data(ren_old_cat=cats[idx])
    await state.set_state(AdminStates.rename_cat_name)
    await callback.message.edit_text(
        f"✏️ **Rename Category `{cats[idx]}`**\n\nSend the new **Category Name**:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.rename_cat_name)
async def fsm_cat_rename(message: Message, state: FSMContext):
    data = await state.get_data()
    old_c = data["ren_old_cat"]
    new_c = (message.text or "").strip()
    await state.clear()
    if not new_c:
        await message.answer("❌ Invalid name.", reply_markup=admin_main_kb())
        return
    await db.rename_category(old_c, new_c)
    await message.answer(
        f"✅ Renamed **{old_c}** ➡️ **{new_c}**!",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("adm_cat_fdel_"))
async def cb_cat_force_del(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    idx = int(callback.data.split("_")[-1])
    cats = await db.get_all_categories()
    if idx < 0 or idx >= len(cats):
        return
    c = cats[idx]
    await db.delete_category_force(c)
    await callback.answer(f"Deleted category '{c}' & its products!", show_alert=True)
    await cb_admin_cats(callback)


@router.callback_query(F.data == "adm_cat_add")
async def cb_cat_add(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.add_cat_name)
    await callback.message.edit_text(
        "📁 **Add New Category**\n\nEnter the new **Category Name** (e.g. `VIP Tools`):",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.add_cat_name)
async def fsm_cat_add(message: Message, state: FSMContext):
    cat = message.text.strip()
    if cat:
        await db.add_category(cat)
    await state.clear()
    await message.answer(
        f"✅ Category **{cat}** added! Now you can select it when adding products.",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("adm_cat_del_"))
async def cb_cat_del(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    idx = int(callback.data.split("_")[-1])
    cats = await db.get_all_categories()
    if 0 <= idx < len(cats):
        cat_name = cats[idx]
        ok, prod_cnt = await db.delete_category(cat_name)
        if not ok:
            await callback.answer(
                f"⚠️ '{cat_name}' has {prod_cnt} product(s)! Move or delete those products first.",
                show_alert=True,
            )
            return
        await callback.answer(f"Deleted {cat_name}!")
    await cb_admin_cats(callback)


@router.callback_query(F.data == "adm_prod_add")
async def cb_admin_prod_add(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.prod_name)
    await callback.message.edit_text(
        "➕ **Add New Product (Step 1/6)**\n\nEnter the **Product Name**:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


async def _category_preset_kb() -> InlineKeyboardMarkup:
    cats = await db.get_all_categories()
    for default_c in ("PC Tool", "Phone Tool", "Automation Tools", "General"):
        if default_c not in cats:
            cats.append(default_c)
    rows = []
    for i in range(0, len(cats), 2):
        rows.append([
            InlineKeyboardButton(text=f"📁 {c}", callback_data=f"adm_pa_cat_{c[:40]}")
            for c in cats[i : i + 2]
        ])
    rows.append([InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_action")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _skip_or_cancel_kb(skip_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⏭ Skip", callback_data=skip_cb),
                InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_action"),
            ]
        ]
    )


def _disc_preset_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="0% (No Discount)", callback_data="adm_pa_disc_0"),
                InlineKeyboardButton(text="10% OFF", callback_data="adm_pa_disc_10"),
            ],
            [
                InlineKeyboardButton(text="20% OFF", callback_data="adm_pa_disc_20"),
                InlineKeyboardButton(text="50% OFF", callback_data="adm_pa_disc_50"),
            ],
            [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_action")],
        ]
    )


def _delivery_type_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔑 License (1-Device Key)", callback_data="adm_pa_type_license")],
            [InlineKeyboardButton(text="📦 Auto (Stock Lines)", callback_data="adm_pa_type_auto")],
            [InlineKeyboardButton(text="⚡ Instant (Fixed Text/Link)", callback_data="adm_pa_type_instant")],
            [InlineKeyboardButton(text="🛠 Manual (Admin Deliver)", callback_data="adm_pa_type_manual")],
            [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_action")],
        ]
    )


def _duration_preset_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1 Day", callback_data="adm_pa_days_1"),
                InlineKeyboardButton(text="2 Days", callback_data="adm_pa_days_2"),
                InlineKeyboardButton(text="7 Days", callback_data="adm_pa_days_7"),
            ],
            [
                InlineKeyboardButton(text="15 Days", callback_data="adm_pa_days_15"),
                InlineKeyboardButton(text="30 Days", callback_data="adm_pa_days_30"),
                InlineKeyboardButton(text="♾ Lifetime", callback_data="adm_pa_days_0"),
            ],
            [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_action")],
        ]
    )


async def _ask_step_price(target, state: FSMContext):
    await state.set_state(AdminStates.prod_price)
    text = "💵 **(Step 3/6)** Enter **Price** (numbers only, e.g. `150`):"
    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=cancel_kb(), parse_mode="Markdown")
    else:
        await target.answer(text, reply_markup=cancel_kb(), parse_mode="Markdown")


async def _ask_step_type(target, state: FSMContext):
    await state.set_state(AdminStates.prod_type)
    text = "⚡ **(Step 5/6)** Choose **Delivery Type** from the buttons below:"
    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=_delivery_type_kb(), parse_mode="Markdown")
    else:
        await target.answer(text, reply_markup=_delivery_type_kb(), parse_mode="Markdown")


async def _ask_step_content(target, state: FSMContext, dtype: str):
    await state.set_state(AdminStates.prod_content)
    if dtype == "auto":
        text = "📦 **(Step 6/6)** Send the initial **Stock Items** (one per line), or tap **Skip**:"
    elif dtype == "instant":
        text = "📦 **(Step 6/6)** Upload a **File** (`.zip`/`.exe`/`.txt`) OR send a **Link / Text** buyers will receive:"
    elif dtype == "license":
        text = "📦 **(Step 6/6)** Upload optional **Tool File** OR send **Download Link / Note** (or tap **Skip**):"
    else:
        text = "📦 **(Step 6/6)** Send a **Manual Delivery Note** or **File** for the buyer, or tap **Skip**:"
    kb = cancel_kb() if dtype == "instant" else _skip_or_cancel_kb("adm_pa_skip_content")
    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="Markdown")


async def _finalize_product(target, state: FSMContext, raw_content: str, file_id: str = ""):
    data = await state.get_data()
    dtype = data["delivery_type"]

    delivery_content = ""
    if dtype != "auto" and raw_content != "-":
        delivery_content = raw_content

    prod_id = await db.add_product(
        name=data["name"],
        description=data["description"],
        price=data["price"],
        discount_percent=data["discount_percent"],
        delivery_type=dtype,
        delivery_content=delivery_content,
        duration_days=int(data.get("duration_days") or 0),
        category=data.get("category", "General"),
        delivery_file_id=file_id,
    )

    added_stock = 0
    if dtype == "auto" and raw_content != "-":
        added_stock = await db.add_stock_items(prod_id, raw_content.splitlines())

    dur_info = ""
    if dtype == "license":
        d = int(data.get("duration_days") or 0)
        dur_info = f"\n• Validity: **{'Lifetime' if d == 0 else f'{d} Days'}** (1 Device)"

    await state.clear()
    summary = (
        f"✅ **Product Added (#{prod_id})!**\n"
        f"• Name: **{data['name']}**\n"
        f"• Category: **{data.get('category', 'General')}**\n"
        f"• Price: {fmt_money(data['price'])} (Discount: {data['discount_percent']}%)\n"
        f"• Type: {dtype.upper()}"
        + (f"\n• File Attached: Yes 📎" if file_id else "")
        + f"{dur_info}"
        + (f"\n• Stock Added: {added_stock} items" if dtype == "auto" else "")
    )
    if isinstance(target, CallbackQuery):
        done_kb = (
            InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="📅 Add More Day Plans (7d / 30d / Lifetime)", callback_data=f"adm_pe_plans_{prod_id}", style="success")],
                    [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
                ]
            )
            if dtype == "license"
            else admin_main_kb()
        )
        await target.message.edit_text(summary, reply_markup=done_kb, parse_mode="Markdown")
        bot = target.bot
    else:
        done_kb = (
            InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="📅 Add More Day Plans (7d / 30d / Lifetime)", callback_data=f"adm_pe_plans_{prod_id}", style="success")],
                    [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
                ]
            )
            if dtype == "license"
            else admin_main_kb()
        )
        await target.answer(summary, reply_markup=done_kb, parse_mode="Markdown")
        bot = target.bot

    # Auto-notify all users about the new product
    prod_obj = await db.get_product(prod_id)
    if prod_obj:
        pricing = await db.calculate_effective_price(prod_obj)
        disc_line = (
            f"🏷 Discount: **{pricing['total_discount_pct']:.0f}% OFF**\n"
            if pricing["total_discount_pct"] > 0
            else ""
        )
        notify_text = (
            f"🆕 **New Tool / Product Added!**\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🛍 **{data['name']}**\n"
            f"{data['description'] + chr(10) if data['description'] else ''}"
            f"💵 Price: **{fmt_money(pricing['final_price'])}**\n"
            f"{disc_line}"
            f"{'⏳ Validity: ' + ('Lifetime' if int(data.get('duration_days') or 0) == 0 else str(data.get('duration_days')) + ' Days') + ' (1 Device)' if dtype == 'license' else ''}"
        )
        notify_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🛒 View & Buy Now", callback_data=f"view_prod_{prod_id}", style="success")]
            ]
        )

        async def _notify_all_users():
            user_ids = await db.get_all_user_ids()
            for uid in user_ids:
                try:
                    await bot.send_message(
                        uid, notify_text, reply_markup=notify_kb, parse_mode="Markdown"
                    )
                    await asyncio.sleep(0.05)
                except Exception:
                    pass

        asyncio.create_task(_notify_all_users())


@router.message(AdminStates.prod_name)
async def fsm_prod_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(AdminStates.prod_category)
    await message.answer(
        "📁 **Choose Category** (tap a button or type a custom category name):",
        reply_markup=await _category_preset_kb(),
        parse_mode="Markdown",
    )


@router.callback_query(AdminStates.prod_category, F.data.startswith("adm_pa_cat_"))
async def cb_pa_category(callback: CallbackQuery, state: FSMContext):
    cat = callback.data.replace("adm_pa_cat_", "", 1)
    await db.add_category(cat)
    await state.update_data(category=cat)
    await state.set_state(AdminStates.prod_desc)
    await callback.message.edit_text(
        "📝 **(Step 2/6)** Enter **Description**, or tap **Skip**:",
        reply_markup=_skip_or_cancel_kb("adm_pa_skip_desc"),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.prod_category)
async def fsm_prod_category(message: Message, state: FSMContext):
    cat = message.text.strip() or "General"
    await db.add_category(cat)
    await state.update_data(category=cat)
    await state.set_state(AdminStates.prod_desc)
    await message.answer(
        "📝 **(Step 2/6)** Enter **Description**, or tap **Skip**:",
        reply_markup=_skip_or_cancel_kb("adm_pa_skip_desc"),
        parse_mode="Markdown",
    )


@router.callback_query(AdminStates.prod_desc, F.data == "adm_pa_skip_desc")
async def cb_pa_skip_desc(callback: CallbackQuery, state: FSMContext):
    await state.update_data(description="")
    await _ask_step_price(callback, state)
    await callback.answer()


@router.message(AdminStates.prod_desc)
async def fsm_prod_desc(message: Message, state: FSMContext):
    desc = "" if message.text.strip() == "-" else message.text.strip()
    await state.update_data(description=desc)
    await _ask_step_price(message, state)


@router.message(AdminStates.prod_price)
async def fsm_prod_price(message: Message, state: FSMContext):
    try:
        price = float(message.text.strip())
        if price < 0:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Invalid price. Enter a valid number:")
        return
    await state.update_data(price=price)
    await state.set_state(AdminStates.prod_disc)
    await message.answer(
        "🏷 **(Step 4/6)** Choose **Discount %** or type a number (`0` - `95`):",
        reply_markup=_disc_preset_kb(),
        parse_mode="Markdown",
    )


@router.callback_query(AdminStates.prod_disc, F.data.startswith("adm_pa_disc_"))
async def cb_pa_disc(callback: CallbackQuery, state: FSMContext):
    disc = float(callback.data.split("_")[-1])
    await state.update_data(discount_percent=disc)
    await _ask_step_type(callback, state)
    await callback.answer()


@router.message(AdminStates.prod_disc)
async def fsm_prod_disc(message: Message, state: FSMContext):
    try:
        disc = float(message.text.strip())
        if disc < 0 or disc > 95:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Invalid discount. Enter a number between `0` and `95`:", parse_mode="Markdown")
        return
    await state.update_data(discount_percent=disc)
    await _ask_step_type(message, state)


@router.callback_query(AdminStates.prod_type, F.data.startswith("adm_pa_type_"))
async def cb_pa_type(callback: CallbackQuery, state: FSMContext):
    dtype = callback.data.split("_")[-1]
    await state.update_data(delivery_type=dtype, duration_days=0)
    if dtype == "license":
        await state.set_state(AdminStates.prod_days)
        await callback.message.edit_text(
            "⏳ **License Duration (Days)**\nSelect a preset or type custom days (e.g. `10`):",
            reply_markup=_duration_preset_kb(),
            parse_mode="Markdown",
        )
        await callback.answer()
        return
    await _ask_step_content(callback, state, dtype)
    await callback.answer()


@router.message(AdminStates.prod_type)
async def fsm_prod_type(message: Message, state: FSMContext):
    dtype = message.text.strip().lower()
    if dtype not in ("auto", "instant", "manual", "license"):
        await message.answer(
            "❌ Please tap one of the **Delivery Type** buttons below:",
            reply_markup=_delivery_type_kb(),
            parse_mode="Markdown",
        )
        return
    await state.update_data(delivery_type=dtype, duration_days=0)
    if dtype == "license":
        await state.set_state(AdminStates.prod_days)
        await message.answer(
            "⏳ **License Duration (Days)**\nSelect a preset or type custom days:",
            reply_markup=_duration_preset_kb(),
            parse_mode="Markdown",
        )
        return
    await _ask_step_content(message, state, dtype)


@router.callback_query(AdminStates.prod_days, F.data.startswith("adm_pa_days_"))
async def cb_pa_days(callback: CallbackQuery, state: FSMContext):
    days = int(callback.data.split("_")[-1])
    await state.update_data(duration_days=days)
    await _ask_step_content(callback, state, "license")
    await callback.answer()


@router.message(AdminStates.prod_days)
async def fsm_prod_days(message: Message, state: FSMContext):
    try:
        days = int(message.text.strip())
        if days < 0:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Enter a valid integer (or tap a button above):", parse_mode="Markdown")
        return
    await state.update_data(duration_days=days)
    await _ask_step_content(message, state, "license")


@router.callback_query(AdminStates.prod_content, F.data == "adm_pa_skip_content")
async def cb_pa_skip_content(callback: CallbackQuery, state: FSMContext):
    await _finalize_product(callback, state, "-", "")
    await callback.answer()


@router.message(AdminStates.prod_content)
async def fsm_prod_content(message: Message, state: FSMContext):
    if message.document:
        file_id = message.document.file_id
        caption = (message.caption or "").strip()
        await _finalize_product(message, state, caption or "-", file_id)
        return
    await _finalize_product(message, state, (message.text or "").strip(), "")


@router.callback_query(F.data.startswith("adm_prod_edit_"))
async def cb_admin_prod_edit(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    prod_id = int(callback.data.split("_")[-1])
    p = await db.get_product(prod_id)
    if not p:
        await callback.answer("Product not found.", show_alert=True)
        return

    pricing = await db.calculate_effective_price(p)
    stock_line = ""
    if p["delivery_type"] == "auto":
        cnt = await db.get_available_stock_count(prod_id)
        stock_line = f"\n📦 Available Stock: **{cnt}**"
    elif p["delivery_type"] == "license":
        d = int(p.get("duration_days") or 0)
        stock_line = f"\n⏳ License Duration: **{'Lifetime' if d == 0 else f'{d} Days'}** (1 Device)"

    text = (
        f"✏️ **Edit Product #{p['id']}**\n\n"
        f"• Name: **{p['name']}**\n"
        f"• Category: **{p.get('category') or 'General'}**\n"
        f"• Desc: {p['description'] or 'None'}\n"
        f"• Base Price: {fmt_money(p['price'])}\n"
        f"• Product Discount: **{p['discount_percent']}%**\n"
        f"• Final Price (with global): **{fmt_money(pricing['final_price'])}**\n"
        f"• Type: `{p['delivery_type']}` | File: {'Yes 📎' if p.get('delivery_file_id') else 'No'} | Active: {'Yes' if p['is_active'] else 'No'}"
        f"{stock_line}"
    )
    await callback.message.edit_text(
        text,
        reply_markup=admin_product_edit_kb(prod_id, bool(p["is_active"]), p["delivery_type"]),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_pe_toggle_"))
async def cb_pe_toggle(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    prod_id = int(callback.data.split("_")[-1])
    p = await db.get_product(prod_id)
    if not p:
        return
    new_state = 0 if p["is_active"] else 1
    await db.update_product_field(prod_id, "is_active", new_state)
    await callback.answer("Updated!")
    # Refresh view
    callback.data = f"adm_prod_edit_{prod_id}"
    await cb_admin_prod_edit(callback)


@router.callback_query(F.data.startswith("adm_pe_del_"))
async def cb_pe_delete(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    prod_id = int(callback.data.split("_")[-1])
    await db.delete_product(prod_id)
    await callback.answer("Product deleted!", show_alert=True)
    prods = await db.get_products(active_only=False)
    await callback.message.edit_text(
        "🛒 **Manage Products**", reply_markup=admin_products_kb(prods), parse_mode="Markdown"
    )


@router.callback_query(F.data.startswith("adm_pe_stock_"))
async def cb_pe_add_stock(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    prod_id = int(callback.data.split("_")[-1])
    await state.update_data(stock_prod_id=prod_id)
    await state.set_state(AdminStates.add_prod_stock)
    await callback.message.edit_text(
        "➕ Send new **Stock Items** (one per line):", reply_markup=cancel_kb()
    )
    await callback.answer()


@router.message(AdminStates.add_prod_stock)
async def fsm_add_prod_stock(message: Message, state: FSMContext):
    data = await state.get_data()
    prod_id = data["stock_prod_id"]
    count = await db.add_stock_items(prod_id, message.text.splitlines())
    await state.clear()
    await message.answer(f"✅ Added **{count}** stock items to Product #{prod_id}!", parse_mode="Markdown")


@router.callback_query(F.data.startswith("adm_pe_plans_"))
async def cb_pe_plans(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    prod_id = int(callback.data.split("_")[-1])
    p = await db.get_product(prod_id)
    if not p:
        return
    plans = await db.get_product_plans(prod_id)
    rows = [
        [InlineKeyboardButton(text="➕ Add Day Plan", callback_data=f"adm_plan_add_{prod_id}", style="success")]
    ]
    for pl in plans:
        rows.append([
            InlineKeyboardButton(
                text=f"🗑 {pl['label']} — {fmt_money(pl['price'])}",
                callback_data=f"adm_plan_del_{prod_id}_{pl['id']}",
                style="danger",
            )
        ])
    rows.append([InlineKeyboardButton(text="🔙 Back to Product", callback_data=f"adm_prod_edit_{prod_id}")])
    await callback.message.edit_text(
        f"📅 **Day Plans for {p['name']}**\n\n"
        f"Buyers will see these duration options inside this single product.\n"
        f"Tap a plan to delete it, or add a new one:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_plan_del_"))
async def cb_plan_delete(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    parts = callback.data.split("_")
    prod_id = int(parts[3])
    plan_id = int(parts[4])
    await db.delete_product_plan(plan_id)
    await callback.answer("Plan deleted!")
    callback.data = f"adm_pe_plans_{prod_id}"
    await cb_pe_plans(callback)


@router.callback_query(F.data.startswith("adm_plan_add_"))
async def cb_plan_add_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    prod_id = int(callback.data.split("_")[-1])
    await state.update_data(plan_prod_id=prod_id)
    await state.set_state(AdminStates.plan_days)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1 Day", callback_data="adm_pl_days_1"),
                InlineKeyboardButton(text="2 Days", callback_data="adm_pl_days_2"),
                InlineKeyboardButton(text="7 Days", callback_data="adm_pl_days_7"),
            ],
            [
                InlineKeyboardButton(text="15 Days", callback_data="adm_pl_days_15"),
                InlineKeyboardButton(text="30 Days", callback_data="adm_pl_days_30"),
                InlineKeyboardButton(text="♾ Lifetime", callback_data="adm_pl_days_0"),
            ],
            [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_action")],
        ]
    )
    await callback.message.edit_text(
        "⏳ **Add Day Plan — Step 1/2**\nSelect duration or type custom days (e.g. `10`):",
        reply_markup=kb,
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(AdminStates.plan_days, F.data.startswith("adm_pl_days_"))
async def cb_pl_days_pick(callback: CallbackQuery, state: FSMContext):
    days = int(callback.data.split("_")[-1])
    label = "Lifetime" if days == 0 else ("1 Day" if days == 1 else f"{days} Days")
    await state.update_data(plan_days=days, plan_label=label)
    await state.set_state(AdminStates.plan_price)
    await callback.message.edit_text(
        f"💵 **Add Day Plan — Step 2/2**\nEnter **Price** for **{label}**:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.plan_days)
async def fsm_pl_days(message: Message, state: FSMContext):
    try:
        days = int(message.text.strip())
        if days < 0:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Enter a valid integer (e.g. `7`, `30`, or `0` for Lifetime):", parse_mode="Markdown")
        return
    label = "Lifetime" if days == 0 else ("1 Day" if days == 1 else f"{days} Days")
    await state.update_data(plan_days=days, plan_label=label)
    await state.set_state(AdminStates.plan_price)
    await message.answer(
        f"💵 **Add Day Plan — Step 2/2**\nEnter **Price** for **{label}**:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )


@router.message(AdminStates.plan_price)
async def fsm_pl_price(message: Message, state: FSMContext):
    try:
        price = float(message.text.strip())
        if price < 0:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Invalid price. Enter a number:")
        return
    data = await state.get_data()
    prod_id = data["plan_prod_id"]
    await db.add_product_plan(prod_id, data["plan_label"], data["plan_days"], price)
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Add Another Day Plan", callback_data=f"adm_plan_add_{prod_id}", style="success")],
            [InlineKeyboardButton(text="📅 View All Day Plans", callback_data=f"adm_pe_plans_{prod_id}", style="primary")],
            [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
        ]
    )
    await message.answer(
        f"✅ Added plan **{data['plan_label']} — {fmt_money(price)}**!",
        reply_markup=kb,
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("adm_pe_"))
async def cb_pe_field(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    parts = callback.data.split("_")
    action = parts[2]  # name, desc, price, disc, content
    prod_id = int(parts[3])
    field_map = {
        "name": ("name", "Enter new **Product Name**:"),
        "cat": ("category", "Enter new **Category** (e.g. `Automation Tools`, `Proxy / VPN`):"),
        "desc": ("description", "Enter new **Description**:"),
        "price": ("price", "Enter new **Price** (number):"),
        "disc": ("discount_percent", "Enter new **Discount %** (0-95):"),
        "content": ("delivery_content", "Upload a new **File** OR send new **Delivery Text / Link**:"),
        "days": ("duration_days", "Enter new **License Duration (Days)** (`0` for Lifetime):"),
    }
    if action not in field_map:
        return
    db_field, prompt = field_map[action]
    await state.update_data(edit_prod_id=prod_id, edit_prod_field=db_field)
    await state.set_state(AdminStates.edit_prod_field)
    await callback.message.edit_text(prompt, reply_markup=cancel_kb(), parse_mode="Markdown")
    await callback.answer()


@router.message(AdminStates.edit_prod_field)
async def fsm_edit_prod_field(message: Message, state: FSMContext):
    data = await state.get_data()
    prod_id = data["edit_prod_id"]
    field = data["edit_prod_field"]
    if field == "delivery_content" and message.document:
        await db.update_product_field(prod_id, "delivery_file_id", message.document.file_id)
        if message.caption:
            await db.update_product_field(prod_id, "delivery_content", message.caption.strip())
        await state.clear()
        await message.answer("✅ Product file updated!", reply_markup=admin_main_kb())
        return
    val: object = (message.text or "").strip()
    if field in ("price", "discount_percent"):
        try:
            val = float(val)
            if field == "discount_percent" and (val < 0 or val > 95):
                raise ValueError()
            if field == "price" and val < 0:
                raise ValueError()
        except ValueError:
            await message.answer("❌ Invalid number. Try again:")
            return
    elif field == "duration_days":
        try:
            val = int(val)
            if val < 0:
                raise ValueError()
        except ValueError:
            await message.answer("❌ Invalid integer. Enter days (`0` for Lifetime):")
            return
    await db.update_product_field(prod_id, field, val)
    await state.clear()
    await message.answer("✅ Product updated!", reply_markup=admin_main_kb())


# ---------------- REFER & DISCOUNT ----------------
@router.callback_query(F.data == "adm_refer_disc")
async def cb_adm_refer_disc(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    comm = await db.get_setting("refer_commission", "5")
    trigger = (await db.get_setting("refer_trigger", "both")).upper()
    gdisc = await db.get_setting("global_discount", "0")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✏️ Edit Refer Commission ({comm}%)", callback_data="adm_set_refer_commission")],
            [InlineKeyboardButton(text=f"🔄 Refer Trigger: {trigger}", callback_data="adm_cycle_ref_trigger")],
            [InlineKeyboardButton(text=f"🏷 Edit Global Discount ({gdisc}%)", callback_data="adm_set_global_discount")],
            [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
        ]
    )
    await callback.message.edit_text(
        f"🎁 **Refer Commission & Global Discount**\n\n"
        f"• Referral Commission: **{comm}%**\n"
        f"• Commission Trigger: **{trigger}** (Deposit / Purchase / Both)\n"
        f"• Global Product Discount: **{gdisc}%** (added on top of product discount)",
        reply_markup=kb,
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data == "adm_cycle_ref_trigger")
async def cb_cycle_ref_trigger(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    order = ["both", "deposit", "purchase"]
    cur = (await db.get_setting("refer_trigger", "both")).lower()
    nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "both"
    await db.set_setting("refer_trigger", nxt)
    await cb_adm_refer_disc(callback)


# ---------------- PAYMENT SETTINGS ----------------
@router.callback_query(F.data == "adm_payments")
async def cb_adm_payments(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    s = await db.get_all_settings()
    bka_on = s.get("bkash_enabled", "1") == "1"
    nag_on = s.get("nagad_enabled", "1") == "1"
    rkt_on = s.get("rocket_enabled", "1") == "1"
    bin_on = s.get("binance_enabled", "1") == "1"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"🩷 bKash: {'ON 🟢' if bka_on else 'OFF 🔴'}", callback_data="adm_tog_pay_bkash"),
                InlineKeyboardButton(text=f"🟠 Nagad: {'ON 🟢' if nag_on else 'OFF 🔴'}", callback_data="adm_tog_pay_nagad"),
            ],
            [
                InlineKeyboardButton(text=f"🟣 Rocket: {'ON 🟢' if rkt_on else 'OFF 🔴'}", callback_data="adm_tog_pay_rocket"),
                InlineKeyboardButton(text=f"🟡 Binance: {'ON 🟢' if bin_on else 'OFF 🔴'}", callback_data="adm_tog_pay_binance"),
            ],
            [
                InlineKeyboardButton(text="🩷 Edit bKash No", callback_data="adm_set_bkash_number"),
                InlineKeyboardButton(text="🩷 bKash Note", callback_data="adm_set_bkash_note"),
            ],
            [
                InlineKeyboardButton(text="🟠 Edit Nagad No", callback_data="adm_set_nagad_number"),
                InlineKeyboardButton(text="🟠 Nagad Note", callback_data="adm_set_nagad_note"),
            ],
            [
                InlineKeyboardButton(text="🟣 Edit Rocket No", callback_data="adm_set_rocket_number"),
                InlineKeyboardButton(text="🟣 Rocket Note", callback_data="adm_set_rocket_note"),
            ],
            [
                InlineKeyboardButton(text="🟡 Binance Pay ID", callback_data="adm_set_binance_pay_id"),
                InlineKeyboardButton(text="💱 USDT Rate", callback_data="adm_set_usdt_rate"),
            ],
            [
                InlineKeyboardButton(text="🔑 Binance API Key", callback_data="adm_set_binance_api_key"),
                InlineKeyboardButton(text="🔐 Binance Secret", callback_data="adm_set_binance_api_secret"),
            ],
            [InlineKeyboardButton(text=f"💵 Min Deposit ({s.get('min_deposit', '10')})", callback_data="adm_set_min_deposit")],
            [
                InlineKeyboardButton(text="🎨 bKash Emoji ID", callback_data="adm_set_bkash_emoji_id"),
                InlineKeyboardButton(text="🎨 Nagad Emoji ID", callback_data="adm_set_nagad_emoji_id"),
            ],
            [
                InlineKeyboardButton(text="🎨 Rocket Emoji ID", callback_data="adm_set_rocket_emoji_id"),
                InlineKeyboardButton(text="🎨 Binance Emoji ID", callback_data="adm_set_binance_emoji_id"),
            ],
            [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
        ]
    )
    api_key_status = "Set ✅" if (await db.get_binance_credentials())[0] else "Not Set ❌"
    await callback.message.edit_text(
        f"💳 **Payment Settings**\n\n"
        f"• bKash: `{s.get('bkash_number')}` ({'ON 🟢' if bka_on else 'OFF 🔴'})\n"
        f"• Nagad: `{s.get('nagad_number')}` ({'ON 🟢' if nag_on else 'OFF 🔴'})\n"
        f"• Rocket: `{s.get('rocket_number')}` ({'ON 🟢' if rkt_on else 'OFF 🔴'})\n"
        f"• Binance Pay ID: `{s.get('binance_pay_id')}` ({'ON 🟢' if bin_on else 'OFF 🔴'})\n"
        f"• USDT Rate: **1 USDT = {s.get('usdt_rate')}**\n"
        f"• Min Deposit: **{s.get('min_deposit', '10')}**\n"
        f"• Binance API: {api_key_status}",
        reply_markup=kb,
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_tog_pay_"))
async def cb_toggle_payment_method(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    method = callback.data.replace("adm_tog_pay_", "", 1)
    if method not in ("bkash", "nagad", "rocket", "binance"):
        return
    key = f"{method}_enabled"
    cur = await db.get_setting(key, "1")
    new_val = "0" if cur == "1" else "1"
    await db.set_setting(key, new_val)

    status_label = "ON 🟢" if new_val == "1" else "OFF 🔴"
    notice = (
        f"🔔 **Payment Method Update**\n\n"
        f"💳 **{method.upper()}** is now **{status_label}**."
    )

    async def _notify_pay_toggle():
        for uid in await db.get_all_user_ids():
            try:
                await callback.bot.send_message(uid, notice, parse_mode="Markdown")
                await asyncio.sleep(0.05)
            except Exception:
                pass

    asyncio.create_task(_notify_pay_toggle())
    await cb_adm_payments(callback)


# ---------------- FORCE JOIN ----------------
@router.callback_query(F.data == "adm_force_join")
async def cb_adm_force_join(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    enabled = await db.get_setting("force_join_enabled", "0") == "1"
    ch = await db.get_setting("force_join_channel", "Not Set")
    link = await db.get_setting("force_join_link", "Not Set")

    toggle_label = "🔴 Turn OFF Force Join" if enabled else "🟢 Turn ON Force Join"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=toggle_label, callback_data="adm_toggle_fj")],
            [InlineKeyboardButton(text="📢 Edit Channel (@user or -100id)", callback_data="adm_set_force_join_channel")],
            [InlineKeyboardButton(text="🔗 Edit Invite Link", callback_data="adm_set_force_join_link")],
            [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
        ]
    )
    await callback.message.edit_text(
        f"🔒 <b>Force Join Settings</b>\n\n"
        f"• Status: <b>{'ON 🟢' if enabled else 'OFF 🔴'}</b>\n"
        f"• Channel: <code>{html.escape(ch or 'Not Set')}</code>\n"
        f"• Link: {html.escape(link)}\n\n"
        f"<i>Note: Bot must be an Admin in the Force Join channel!</i>",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "adm_toggle_fj")
async def cb_toggle_fj(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    cur = await db.get_setting("force_join_enabled", "0")
    await db.set_setting("force_join_enabled", "0" if cur == "1" else "1")
    await cb_adm_force_join(callback)


# ---------------- LINKS ----------------
@router.callback_query(F.data == "adm_links")
async def cb_adm_links(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    main_ch = await db.get_setting("main_channel_link", "")
    supp = await db.get_setting("support_link", "")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Edit Main Channel Link", callback_data="adm_set_main_channel_link")],
            [InlineKeyboardButton(text="🆘 Edit Support Link", callback_data="adm_set_support_link")],
            [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
        ]
    )
    await callback.message.edit_text(
        f"🔗 <b>Channel & Support Links</b>\n\n"
        f"• Main Channel: {html.escape(main_ch)}\n"
        f"• Support: {html.escape(supp)}",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


# ---------------- GENERIC SETTING EDITOR ----------------
SETTING_PROMPTS = {
    "refer_commission": "Enter new **Referral Commission %** (e.g. `5` or `10`, `0` to disable):",
    "min_deposit": "Enter **Minimum Deposit Amount** (e.g. `10` or `50`):",
    "bkash_emoji_id": "Enter **Telegram Custom Emoji ID** for bKash button (or `-` to clear):",
    "nagad_emoji_id": "Enter **Telegram Custom Emoji ID** for Nagad button (or `-` to clear):",
    "rocket_emoji_id": "Enter **Telegram Custom Emoji ID** for Rocket button (or `-` to clear):",
    "binance_emoji_id": "Enter **Telegram Custom Emoji ID** for Binance button (or `-` to clear):",
    "rocket_number": "Enter new **Rocket Number**:",
    "rocket_note": "Enter new **Rocket Instructions**:",
    "global_discount": "Enter new **Global Discount %** (e.g. `10`, `0` to disable):",
    "bkash_number": "Enter new **bKash Number**:",
    "bkash_note": "Enter new **bKash Instructions**:",
    "nagad_number": "Enter new **Nagad Number**:",
    "nagad_note": "Enter new **Nagad Instructions**:",
    "binance_pay_id": "Enter your **Binance Pay ID / UID**:",
    "usdt_rate": "Enter **USDT Rate** (how much 1 USDT equals in your currency, e.g. `120`):",
    "binance_api_key": "Enter your **Binance API Key**:",
    "binance_api_secret": "Enter your **Binance API Secret**:",
    "force_join_channel": "Enter **Force Join Channel** (`@channelusername` or `-1001234567890`):",
    "force_join_link": "Enter **Force Join Invite Link** (`https://t.me/...`):",
    "main_channel_link": "Enter **Main Channel Link** (`https://t.me/...`):",
    "support_link": "Enter **Support Link** (`https://t.me/...`):",
}


@router.callback_query(F.data.startswith("adm_set_"))
async def cb_set_setting_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.replace("adm_set_", "", 1)
    prompt = SETTING_PROMPTS.get(key, f"Enter new value for `{key}`:")
    await state.update_data(setting_key=key)
    await state.set_state(AdminStates.edit_setting_val)
    await callback.message.edit_text(prompt, reply_markup=cancel_kb(), parse_mode="Markdown")
    await callback.answer()


@router.message(AdminStates.edit_setting_val)
async def fsm_save_setting(message: Message, state: FSMContext):
    data = await state.get_data()
    key = data["setting_key"]
    val = message.text.strip()
    if key in ("bkash_emoji_id", "nagad_emoji_id", "rocket_emoji_id", "binance_emoji_id") and val == "-":
        val = ""

    if key in ("refer_commission", "global_discount", "usdt_rate", "min_deposit"):
        try:
            num = float(val)
            if num < 0:
                raise ValueError()
        except ValueError:
            await message.answer("❌ Please enter a valid non-negative number:")
            return

    await db.set_setting(key, val)
    await state.clear()
    await message.answer(f"✅ Updated `{key}` successfully!", reply_markup=admin_main_kb(), parse_mode="Markdown")

    notify_labels = {
        "bkash_number": "🩷 **bKash Number** has been updated!",
        "nagad_number": "🟠 **Nagad Number** has been updated!",
        "rocket_number": "🟣 **Rocket Number** has been updated!",
        "binance_pay_id": "🟡 **Binance Pay ID / UID** has been updated!",
        "usdt_rate": f"💱 **USDT Rate** updated: `1 USDT = {val}`",
    }
    if key in notify_labels:
        notice = f"🔔 **Payment Info Updated**\n\n{notify_labels[key]}"

        async def _notify_pay_change():
            for uid in await db.get_all_user_ids():
                try:
                    await message.bot.send_message(uid, notice, parse_mode="Markdown")
                    await asyncio.sleep(0.05)
                except Exception:
                    pass

        asyncio.create_task(_notify_pay_change())


# ---------------- USER MANAGEMENT (ALL USERS + SEARCH + DETAILS) ----------------
async def _build_user_detail_payload(uid: int):
    u = await db.get_user(uid)
    if not u:
        return None, None
    orders_cnt = await db.get_user_orders_count(uid)
    dep_cnt, dep_total = await db.get_user_deposits_total(uid)
    ref_cnt = await db.get_referral_count(uid)
    ban_label = "🔓 Unban User" if u["is_banned"] else "🚫 Ban User"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="💰 Add/Deduct Balance", callback_data=f"adm_ubal_{uid}"),
                InlineKeyboardButton(text="📦 User Orders", callback_data=f"adm_uorders_{uid}"),
            ],
            [InlineKeyboardButton(text=ban_label, callback_data=f"adm_uban_{uid}")],
            [
                InlineKeyboardButton(text="📋 All Users", callback_data="adm_users_list_0"),
                InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home"),
            ],
        ]
    )
    uname = f"@{u['username']}" if u.get("username") else "N/A"
    text = (
        f"👤 <b>User Details</b> (<code>{uid}</code>)\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• Name: <b>{html.escape(u['full_name'] or 'N/A')}</b> ({html.escape(uname)})\n"
        f"• Status: {'🚫 BANNED' if u['is_banned'] else '✅ Active'}\n"
        f"• Balance: <b>{html.escape(fmt_money(u['balance']))}</b>\n"
        f"• Total Spent (Uses): <b>{html.escape(fmt_money(u['total_spent']))}</b>\n"
        f"• Orders: <b>{orders_cnt}</b>\n"
        f"• Approved Deposits: <b>{dep_cnt}</b> ({html.escape(fmt_money(dep_total))})\n"
        f"• Referrals: <b>{ref_cnt}</b> | Ref Income: <b>{html.escape(fmt_money(u['referral_earnings']))}</b>\n"
        f"• Referred By: <code>{u['referred_by'] or 'None'}</code>\n"
        f"• Joined: {html.escape(str(u.get('created_at', '')))}"
    )
    return text, kb


@router.callback_query(F.data == "adm_users")
async def cb_adm_users(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.clear()
    s = await db.get_bot_stats()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"📋 View All Users ({s['total_users']})", callback_data="adm_users_list_0", style="primary")],
            [InlineKeyboardButton(text="🔍 Search User (ID / @user / Name)", callback_data="adm_user_search", style="success")],
            [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
        ]
    )
    await callback.message.edit_text(
        f"👤 **User Management**\n\n"
        f"• Total Users: **{s['total_users']}**\n\n"
        f"View all users sorted by usage, or search a specific user:",
        reply_markup=kb,
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_users_list_"))
async def cb_adm_users_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    page = max(0, int(callback.data.split("_")[-1]))
    per_page = 10
    users, total = await db.get_users_paginated(offset=page * per_page, limit=per_page)
    if not users and page > 0:
        page = 0
        users, total = await db.get_users_paginated(offset=0, limit=per_page)

    rows = []
    for u in users:
        status_dot = "🚫" if u["is_banned"] else "👤"
        label_name = u["full_name"] or (f"@{u['username']}" if u["username"] else str(u["user_id"]))
        rows.append([
            InlineKeyboardButton(
                text=f"{status_dot} {label_name[:18]} | Spent: {u['total_spent']:.0f} | Bal: {u['balance']:.0f}",
                callback_data=f"adm_uview_{u['user_id']}",
            )
        ])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Prev", callback_data=f"adm_users_list_{page - 1}"))
    if (page + 1) * per_page < total:
        nav.append(InlineKeyboardButton(text="Next ➡️", callback_data=f"adm_users_list_{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([
        InlineKeyboardButton(text="🔍 Search", callback_data="adm_user_search", style="success"),
        InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home"),
    ])

    total_pages = max(1, (total + per_page - 1) // per_page)
    await callback.message.edit_text(
        f"📋 **All Users** (Page {page + 1}/{total_pages} • Total: {total})\n"
        f"_Sorted by highest usage (Total Spent). Tap any user for full details:_",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data == "adm_user_search")
async def cb_adm_user_search(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.lookup_user_id)
    await callback.message.edit_text(
        "🔍 **Search User**\n\nSend **User ID**, **@username**, or **Name**:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.lookup_user_id)
async def fsm_lookup_user(message: Message, state: FSMContext):
    q = (message.text or "").strip()
    if not q:
        await message.answer("❌ Enter a User ID, @username, or Name:")
        return

    matches = await db.search_users(q, limit=10)
    if not matches:
        await message.answer("❌ No matching user found.", reply_markup=admin_main_kb())
        await state.clear()
        return

    await state.clear()
    if len(matches) == 1:
        text, kb = await _build_user_detail_payload(matches[0]["user_id"])
        await message.answer(text, reply_markup=kb, parse_mode="HTML")
        return

    rows = [
        [
            InlineKeyboardButton(
                text=f"👤 {(u['full_name'] or str(u['user_id']))[:20]} (@{u['username'] or 'N/A'}) — {u['total_spent']:.0f}",
                callback_data=f"adm_uview_{u['user_id']}",
            )
        ]
        for u in matches
    ]
    rows.append([InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")])
    await message.answer(
        f"🔍 **Found {len(matches)} Users**\nTap a user to view full details:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("adm_uview_"))
async def cb_adm_uview(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    uid = int(callback.data.split("_")[-1])
    text, kb = await _build_user_detail_payload(uid)
    if not text:
        await callback.answer("User not found.", show_alert=True)
        return
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("adm_uorders_"))
async def cb_adm_uorders(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    uid = int(callback.data.split("_")[-1])
    orders = await db.get_user_orders(uid, limit=10)
    if not orders:
        await callback.answer("This user has no orders yet.", show_alert=True)
        return
    lines = [f"📦 <b>Recent Orders for</b> <code>{uid}</code>\n"]
    for o in orders:
        lines.append(
            f"• <b>#{o['id']}</b> — {html.escape(o['product_name'])} | "
            f"<b>{html.escape(fmt_money(o['final_price']))}</b> ({html.escape(o['status'])})"
        )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🔙 Back to User", callback_data=f"adm_uview_{uid}")]]
    )
    await callback.message.edit_text("\n".join(lines), reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("adm_ubal_"))
async def cb_adm_ubal(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    uid = int(callback.data.split("_")[-1])
    await state.update_data(target_uid=uid)
    await state.set_state(AdminStates.user_balance_delta)
    await callback.message.edit_text(
        f"💰 Enter amount to **Add** (e.g. `100`) or **Deduct** (e.g. `-50`) for `{uid}`:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.user_balance_delta)
async def fsm_user_balance_delta(message: Message, state: FSMContext):
    try:
        delta = float(message.text.strip())
    except ValueError:
        await message.answer("❌ Enter a valid number (positive or negative):")
        return
    data = await state.get_data()
    uid = data["target_uid"]
    await db.update_balance(uid, delta)
    await state.clear()
    await message.answer(f"✅ Updated balance for `{uid}` by {fmt_money(delta)}.", reply_markup=admin_main_kb(), parse_mode="Markdown")


@router.callback_query(F.data.startswith("adm_uban_"))
async def cb_adm_uban(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    uid = int(callback.data.split("_")[-1])
    u = await db.get_user(uid)
    if not u:
        return
    new_ban = not bool(u["is_banned"])
    await db.set_user_ban(uid, new_ban)
    await callback.answer(f"User {'banned' if new_ban else 'unbanned'}!", show_alert=True)
    await callback.message.edit_text(
        f"✅ User `{uid}` is now **{'BANNED' if new_ban else 'ACTIVE'}**.",
        reply_markup=_admin_back_kb(),
        parse_mode="Markdown",
    )


# ---------------- BROADCAST ----------------
@router.callback_query(F.data == "adm_broadcast")
async def cb_adm_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.broadcast_msg)
    await callback.message.edit_text(
        "📢 **Broadcast**\n\nSend the message you want to broadcast to all users:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.broadcast_msg)
async def fsm_broadcast(message: Message, state: FSMContext):
    await state.clear()
    user_ids = await db.get_all_user_ids()
    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            await message.copy_to(uid)
            sent += 1
        except Exception:
            failed += 1
    await message.answer(
        f"📢 **Broadcast Complete**\n✅ Sent: {sent} | ❌ Failed: {failed}",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )


# ---------------- LICENSE CONTROL (FIREBASE) ----------------
@router.callback_query(F.data == "adm_licenses")
async def cb_adm_licenses(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.lookup_license_key)
    await callback.message.edit_text(
        "🔑 **Firebase License Control**\n\n"
        "Send a **License Key** (e.g. `FB-XXXX-XXXX-XXXX`) to inspect or manage:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.lookup_license_key)
async def fsm_lookup_license(message: Message, state: FSMContext):
    key = message.text.strip().upper()
    await state.clear()
    lic = await license_api.get_firebase_license(key)
    if not lic:
        await message.answer("❌ License key not found in Firebase.", reply_markup=admin_main_kb())
        return

    toggle_lbl = "⏸ Suspend" if lic["status"] == "active" else "▶️ Activate"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=toggle_lbl, callback_data=f"adm_lic_tog_{key}"),
                InlineKeyboardButton(text="🔄 Reset HWID", callback_data=f"adm_lic_rst_{key}"),
            ],
            [
                InlineKeyboardButton(text="⏳ +30 Days", callback_data=f"adm_lic_ext_{key}"),
                InlineKeyboardButton(text="🗑 Delete", callback_data=f"adm_lic_del_{key}"),
            ],
            [InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")],
        ]
    )
    await message.answer(
        f"🔑 **License `{lic['license_key']}`**\n\n"
        f"• Client: **{lic['client_name']}**\n"
        f"• Status: **{lic['status'].upper()}**\n"
        f"• HWID: `{lic['bound_hwid'] or 'Auto on 1st run'}`\n"
        f"• Expires: **{lic['expires_at']}**\n"
        f"• Last Seen: {lic['last_seen']} (IP: `{lic['last_ip']}`)\n"
        f"• Resends: {lic['total_resends']}\n"
        f"• Note: {lic['note'] or 'None'}",
        reply_markup=kb,
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("adm_lic_tog_"))
async def cb_lic_toggle(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.replace("adm_lic_tog_", "", 1)
    lic = await license_api.get_firebase_license(key)
    if not lic:
        await callback.answer("Not found.", show_alert=True)
        return
    new_status = "suspended" if lic["status"] == "active" else "active"
    ok = await license_api.patch_firebase_license(key, {"status": new_status})
    await callback.answer(f"Status -> {new_status}" if ok else "Failed!", show_alert=True)


@router.callback_query(F.data.startswith("adm_lic_rst_"))
async def cb_lic_reset_hwid(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.replace("adm_lic_rst_", "", 1)
    lic = await license_api.get_firebase_license(key)
    if not lic:
        await callback.answer("Not found.", show_alert=True)
        return
    new_sig = license_api.sign_license(key, "", lic["expires_at"], lic["created_at"])
    ok = await license_api.patch_firebase_license(key, {"bound_hwid": "", "auth_sig": new_sig})
    await callback.answer("HWID Reset! Ready for new 1st device." if ok else "Failed!", show_alert=True)


@router.callback_query(F.data.startswith("adm_lic_ext_"))
async def cb_lic_extend(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.replace("adm_lic_ext_", "", 1)
    lic = await license_api.get_firebase_license(key)
    if not lic:
        await callback.answer("Not found.", show_alert=True)
        return
    base_dt = datetime.now(timezone.utc)
    if lic["expires_at"] and lic["expires_at"] != "Lifetime":
        try:
            cur_dt = datetime.strptime(lic["expires_at"], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
            if cur_dt > base_dt:
                base_dt = cur_dt
        except ValueError:
            pass
    new_exp = license_api.fmt_utc_datetime(base_dt + timedelta(days=30))
    new_sig = license_api.sign_license(key, lic["bound_hwid"], new_exp, lic["created_at"])
    ok = await license_api.patch_firebase_license(
        key, {"expires_at": new_exp, "auth_sig": new_sig, "status": "active"}
    )
    await callback.answer(f"Extended to {new_exp}" if ok else "Failed!", show_alert=True)


@router.callback_query(F.data.startswith("adm_lic_del_"))
async def cb_lic_delete(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.replace("adm_lic_del_", "", 1)
    ok = await license_api.delete_firebase_license(key)
    if ok:
        await callback.message.edit_text(f"🗑 Deleted license `{key}` from Firebase.", reply_markup=_admin_back_kb(), parse_mode="Markdown")
    await callback.answer("Deleted!" if ok else "Failed!", show_alert=True)


# ---------------- SUPPORT REPLY ----------------
@router.callback_query(F.data.startswith("adm_reply_"))
async def cb_adm_reply(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    uid = int(callback.data.split("_")[-1])
    await state.update_data(reply_uid=uid)
    await state.set_state(AdminStates.reply_to_user)
    await callback.message.answer(
        f"💬 Type your reply to user `{uid}`:", reply_markup=cancel_kb(), parse_mode="Markdown"
    )
    await callback.answer()


@router.message(AdminStates.reply_to_user)
async def fsm_adm_reply(message: Message, state: FSMContext):
    data = await state.get_data()
    uid = data["reply_uid"]
    await state.clear()
    try:
        await message.bot.send_message(
            uid,
            f"💬 **Support Reply from Admin:**\n\n{message.text}",
            parse_mode="Markdown",
        )
        await message.answer(f"✅ Reply sent to `{uid}`!", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Failed to send reply: {e}")


# ---------------- MANAGE ADMINS ----------------
@router.callback_query(F.data == "adm_admins")
async def cb_adm_admins(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from config import ADMIN_IDS
    await db.refresh_extra_admins()
    rows = [
        [InlineKeyboardButton(text="➕ Add New Admin", callback_data="adm_admin_add", style="success")]
    ]
    for uid in sorted(db.EXTRA_ADMIN_SET):
        if uid not in ADMIN_IDS:
            rows.append([
                InlineKeyboardButton(text=f"🗑 Remove Admin: {uid}", callback_data=f"adm_admin_del_{uid}", style="danger")
            ])
    rows.append([InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")])
    super_list = ", ".join(f"`{x}`" for x in ADMIN_IDS) or "None"
    extra_list = ", ".join(f"`{x}`" for x in sorted(db.EXTRA_ADMIN_SET) if x not in ADMIN_IDS) or "None"
    await callback.message.edit_text(
        f"👑 **Manage Admins**\n\n"
        f"• Super Admins (`.env`): {super_list}\n"
        f"• Added Admins: {extra_list}\n\n"
        f"Tap **➕ Add New Admin** to add someone by their Telegram User ID:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data == "adm_admin_add")
async def cb_adm_admin_add(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.add_admin_id)
    await callback.message.edit_text(
        "👑 **Add New Admin**\n\nSend the **Telegram User ID** (numeric) of the person to make Admin:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.add_admin_id)
async def fsm_adm_admin_add(message: Message, state: FSMContext):
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("❌ Invalid User ID. Send a numeric Telegram User ID:")
        return
    uid = int(raw)
    await db.add_extra_admin(uid)
    await state.clear()
    await message.answer(
        f"✅ User `{uid}` is now an **Admin**! They can use `/admin` immediately.",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )
    try:
        await message.bot.send_message(
            uid,
            "👑 You have been promoted to **Admin** on **TOOLS BD**! Send `/start` or `/admin` to open the Admin Panel.",
            parse_mode="Markdown",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm_admin_del_"))
async def cb_adm_admin_del(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    uid = int(callback.data.split("_")[-1])
    await db.remove_extra_admin(uid)
    await callback.answer(f"Removed admin {uid}!", show_alert=True)
    await cb_adm_admins(callback)


# ---------------- PROMO / COUPON CODES ----------------
@router.callback_query(F.data == "adm_coupons")
async def cb_adm_coupons(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    coupons = await db.get_coupons()
    rows = [
        [InlineKeyboardButton(text="➕ Create Promo Code", callback_data="adm_coup_add", style="success")]
    ]
    for c in coupons:
        lim = "∞" if c["max_uses"] == 0 else str(c["max_uses"])
        rows.append([
            InlineKeyboardButton(
                text=f"🗑 {c['code']} ({c['discount_percent']:.0f}% OFF | {c['used_count']}/{lim})",
                callback_data=f"adm_coup_del_{c['code']}",
                style="danger",
            )
        ])
    rows.append([InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")])
    await callback.message.edit_text(
        "🎟 **Promo / Coupon Codes**\n\nCreate discount codes for buyers or tap an existing code to delete:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data == "adm_coup_add")
async def cb_coup_add(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.coupon_code)
    await callback.message.edit_text(
        "🎟 **Create Promo Code (1/3)**\n\nEnter the **Code** (e.g. `TOOLS20`):",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.coupon_code)
async def fsm_coup_code(message: Message, state: FSMContext):
    code = (message.text or "").strip().upper().replace(" ", "")
    if len(code) < 2 or len(code) > 24:
        await message.answer("❌ Enter a valid code (2–24 characters, no spaces):")
        return
    await state.update_data(coupon_code=code)
    await state.set_state(AdminStates.coupon_disc)
    await message.answer(
        f"🏷 **(2/3)** Enter **Discount %** for `{code}` (1 to 95):",
        parse_mode="Markdown",
    )


@router.message(AdminStates.coupon_disc)
async def fsm_coup_disc(message: Message, state: FSMContext):
    try:
        disc = float(message.text.strip())
        if disc <= 0 or disc > 95:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Enter a number between `1` and `95`:", parse_mode="Markdown")
        return
    await state.update_data(coupon_disc=disc)
    await state.set_state(AdminStates.coupon_max)
    await message.answer(
        "🔢 **(3/3)** Enter **Max Uses** (e.g. `50`, or `0` for Unlimited):",
        parse_mode="Markdown",
    )


@router.message(AdminStates.coupon_max)
async def fsm_coup_max(message: Message, state: FSMContext):
    try:
        max_uses = int(message.text.strip())
        if max_uses < 0:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Enter a non-negative integer (`0` for unlimited):", parse_mode="Markdown")
        return
    data = await state.get_data()
    await db.create_coupon(data["coupon_code"], data["coupon_disc"], max_uses)
    await state.clear()
    lim = "Unlimited" if max_uses == 0 else str(max_uses)
    await message.answer(
        f"✅ **Promo Code Created!**\n• Code: `{data['coupon_code']}`\n• Discount: **{data['coupon_disc']:.0f}% OFF**\n• Max Uses: **{lim}**",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("adm_coup_del_"))
async def cb_coup_del(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    code = callback.data.replace("adm_coup_del_", "", 1)
    await db.delete_coupon(code)
    await callback.answer(f"Deleted {code}!")
    await cb_adm_coupons(callback)


# ---------------- EXPORT ALL DATA BACKUP ----------------
@router.callback_query(F.data == "adm_export")
async def cb_adm_export(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer("⏳ Generating backup...")
    data = await db.export_all_data()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    # 1. Full JSON backup
    json_bytes = json.dumps(data, indent=2, default=str, ensure_ascii=False).encode("utf-8")
    await callback.message.answer_document(
        BufferedInputFile(json_bytes, filename=f"tools_bd_full_backup_{stamp}.json"),
        caption=(
            f"📥 <b>Full Database Backup</b>\n"
            f"• Users: {len(data['users'])}\n"
            f"• Products: {len(data['products'])}\n"
            f"• Orders: {len(data['orders'])}\n"
            f"• Deposits: {len(data['deposits'])}"
        ),
        parse_mode="HTML",
    )

    # 2. Users CSV
    u_buf = io.StringIO()
    u_writer = csv.writer(u_buf)
    u_writer.writerow(["user_id", "username", "full_name", "balance", "total_spent", "referred_by", "referral_earnings", "is_banned", "created_at"])
    for u in data["users"]:
        u_writer.writerow([u["user_id"], u["username"], u["full_name"], u["balance"], u["total_spent"], u["referred_by"], u["referral_earnings"], u["is_banned"], u["created_at"]])
    await callback.message.answer_document(
        BufferedInputFile(u_buf.getvalue().encode("utf-8-sig"), filename=f"users_{stamp}.csv"),
        caption="👥 Users CSV Export",
    )

    # 3. Orders CSV
    o_buf = io.StringIO()
    o_writer = csv.writer(o_buf)
    o_writer.writerow(["id", "user_id", "product_name", "original_price", "discount_applied", "final_price", "status", "created_at"])
    for o in data["orders"]:
        o_writer.writerow([o["id"], o["user_id"], o["product_name"], o["original_price"], o["discount_applied"], o["final_price"], o["status"], o["created_at"]])
    await callback.message.answer_document(
        BufferedInputFile(o_buf.getvalue().encode("utf-8-sig"), filename=f"orders_{stamp}.csv"),
        caption="📦 Orders CSV Export",
    )


# ---------------- PENDING MANUAL ORDERS ----------------
@router.callback_query(F.data == "adm_orders")
async def cb_adm_orders(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    orders = await db.get_pending_orders(limit=10)
    if not orders:
        await callback.message.edit_text(
            "✅ No pending manual orders right now.", reply_markup=_admin_back_kb()
        )
        await callback.answer()
        return

    await callback.message.edit_text(
        f"📦 **Pending Manual Orders ({len(orders)})**\nChoose an action below:",
        reply_markup=_admin_back_kb(),
        parse_mode="Markdown",
    )
    for o in orders:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Deliver", callback_data=f"adm_ord_deliv_{o['id']}"),
                    InlineKeyboardButton(text="❌ Cancel & Refund", callback_data=f"adm_ord_refund_{o['id']}"),
                ]
            ]
        )
        await callback.message.answer(
            f"🛒 **Order #{o['id']}**\n"
            f"👤 User ID: `{o['user_id']}`\n"
            f"🛍 Product: **{o['product_name']}**\n"
            f"💳 Paid: **{fmt_money(o['final_price'])}**",
            reply_markup=kb,
            parse_mode="Markdown",
        )
    await callback.answer()


@router.callback_query(F.data.startswith("adm_ord_deliv_"))
async def cb_ord_deliver_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    order_id = int(callback.data.split("_")[-1])
    await state.update_data(deliver_order_id=order_id)
    await state.set_state(AdminStates.deliver_order_text)
    await callback.message.answer(
        f"📦 Send the **Delivery Content / Key / Details** for Order #{order_id}:",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(AdminStates.deliver_order_text)
async def fsm_ord_deliver_finish(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data["deliver_order_id"]
    content = message.text.strip()
    await state.clear()

    order = await db.deliver_manual_order(order_id, content)
    if not order:
        await message.answer("⚠️ Order already processed or not found.", reply_markup=admin_main_kb())
        return

    await message.answer(
        f"✅ Order #{order_id} marked **COMPLETED** and delivered!",
        reply_markup=admin_main_kb(),
        parse_mode="Markdown",
    )
    try:
        await message.bot.send_message(
            order["user_id"],
            f"✅ **Order #{order_id} Delivered!**\n\n"
            f"🛍 Product: **{order['product_name']}**\n"
            f"📦 **Delivery:**\n`{content}`",
            parse_mode="Markdown",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("adm_ord_refund_"))
async def cb_ord_refund(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    order_id = int(callback.data.split("_")[-1])
    order = await db.cancel_refund_order(order_id)
    if not order:
        await callback.answer("⚠️ Already processed or not found.", show_alert=True)
        return

    await callback.message.edit_text(
        f"❌ **Order #{order_id} Cancelled & Refunded** ({fmt_money(order['final_price'])} returned to `{order['user_id']}`).",
        parse_mode="Markdown",
    )
    try:
        await callback.bot.send_message(
            order["user_id"],
            f"❌ **Order #{order_id} Cancelled & Refunded**\n\n"
            f"🛍 Product: **{order['product_name']}**\n"
            f"💰 **{fmt_money(order['final_price'])}** has been refunded to your wallet.",
            parse_mode="Markdown",
        )
    except Exception:
        pass
    await callback.answer("Refunded!")
