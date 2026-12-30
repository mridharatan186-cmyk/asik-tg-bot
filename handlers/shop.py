import html
import re
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, CopyTextButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import database as db
import license_api
from keyboards import products_list_kb, categories_list_kb, product_detail_kb, force_join_kb, cancel_kb
from utils import fmt_money, check_force_join
from handlers.start import ensure_access

router = Router()


class TrackOrderStates(StatesGroup):
    waiting_order_id = State()


class PromoStates(StatesGroup):
    waiting_code = State()


async def build_products_payload(category: str | None = None):
    products = await db.get_products(active_only=True, category=category)
    enriched = []
    for p in products:
        pricing = await db.calculate_effective_price(p)
        p_copy = dict(p)
        p_copy.update(pricing)
        enriched.append(p_copy)
    return enriched


@router.message(F.text.in_({"🛒 BUY PRODUCTS", "🛒 Products"}))
async def show_products(message: Message):
    if not await ensure_access(message):
        return
    cats = await db.get_categories()
    if not cats:
        await message.answer("🛒 No products are available right now. Check back later!")
        return
    s = await db.get_all_settings()
    glob_disc = float(s.get("global_discount", "0") or 0)
    header = "🛒 **Please select a category:**\n"
    if glob_disc > 0:
        header += f"🔥 *Global Sale Active: Extra {glob_disc:.0f}% OFF!*\n"
    await message.answer(header, reply_markup=categories_list_kb(cats, s), parse_mode="Markdown")


@router.callback_query(F.data == "back_to_cats")
async def cb_back_to_cats(callback: CallbackQuery):
    cats = await db.get_categories()
    if not cats:
        await callback.message.edit_text("🛒 No products are available right now.")
        return
    s = await db.get_all_settings()
    await callback.message.edit_text(
        "🛒 **Please select a category:**",
        reply_markup=categories_list_kb(cats, s),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cat_idx_"))
async def cb_select_category(callback: CallbackQuery):
    idx = int(callback.data.split("_")[-1])
    cats = await db.get_categories()
    if idx < 0 or idx >= len(cats):
        await callback.answer("Category not found.", show_alert=True)
        return
    cat = cats[idx]
    items = await build_products_payload(category=cat)
    s = await db.get_all_settings()
    await callback.message.edit_text(
        f"📁 **Category: {cat}**\n\nSelect a product to view details & buy:",
        reply_markup=products_list_kb(items, show_back_cats=True, emoji_ids=s),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_products")
async def cb_back_to_products(callback: CallbackQuery):
    cats = await db.get_categories()
    if not cats:
        await callback.message.edit_text("🛒 No products are available right now.")
        return
    s = await db.get_all_settings()
    await callback.message.edit_text(
        "🛒 **Please select a category:**",
        reply_markup=categories_list_kb(cats, s),
        parse_mode="Markdown",
    )
    await callback.answer()


async def _render_product_detail(target_msg, user_id: int, prod_id: int, edit: bool = True):
    product = await db.get_product(prod_id)
    if not product or not product["is_active"]:
        return False

    promo = await db.get_valid_user_promo(user_id)
    promo_pct = float(promo["discount_percent"]) if promo else 0.0

    plans = await db.get_product_plans(prod_id)
    enriched_plans = []
    for pl in plans:
        pl_pr = await db.calculate_effective_price(
            product, override_price=float(pl["price"]), promo_discount=promo_pct
        )
        enriched_plans.append({**pl, "final_price": pl_pr["final_price"], "original_price": pl_pr["original_price"]})

    pricing = await db.calculate_effective_price(product, promo_discount=promo_pct)
    stock_info = ""
    if product["delivery_type"] == "auto":
        stock_count = await db.get_available_stock_count(prod_id)
        stock_info = f"\n📦 In Stock: **{stock_count}**"
    elif product["delivery_type"] == "license":
        if enriched_plans:
            stock_info = "\n🔑 **Select a Duration Plan below** (1 Device Lock)"
        else:
            days = int(product.get("duration_days") or 0)
            dur_label = f"{days} Days" if days > 0 else "Lifetime"
            stock_info = f"\n🔑 License Validity: **{dur_label}** (1 Device Lock)"

    if enriched_plans:
        disc_txt = f" (`{pricing['total_discount_pct']:.0f}% OFF`)" if pricing["total_discount_pct"] > 0 else ""
        price_line = f"💵 Plans Available{disc_txt}:"
    elif pricing["total_discount_pct"] > 0:
        price_line = (
            f"💵 Price: ~{fmt_money(pricing['original_price'])}~ ➡️ **{fmt_money(pricing['final_price'])}** "
            f"(`{pricing['total_discount_pct']:.0f}% OFF`)"
        )
    else:
        price_line = f"💵 Price: **{fmt_money(pricing['final_price'])}**"

    promo_line = f"\n🎟 Active Promo: **{promo['code']}** (-{promo_pct:.0f}%)" if promo else ""
    text = (
        f"🛍 **{product['name']}**\n\n"
        f"{product['description'] or 'No description.'}\n\n"
        f"{price_line}"
        f"{promo_line}"
        f"{stock_info}\n"
        f"⚡ Delivery: **{product['delivery_type'].upper()}**"
    )
    s = await db.get_all_settings()
    kb = product_detail_kb(prod_id, enriched_plans, s, active_promo=promo)
    if edit:
        await target_msg.edit_text(text, reply_markup=kb, parse_mode="Markdown")
    else:
        await target_msg.answer(text, reply_markup=kb, parse_mode="Markdown")
    return True


@router.callback_query(F.data.startswith("view_prod_"))
async def cb_view_product(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[-1])
    ok = await _render_product_detail(callback.message, callback.from_user.id, prod_id, edit=True)
    if not ok:
        await callback.answer("❌ Product not found or unavailable.", show_alert=True)
        return
    await callback.answer()


@router.callback_query(F.data.startswith("apply_promo_"))
async def cb_apply_promo(callback: CallbackQuery, state: FSMContext):
    prod_id = int(callback.data.split("_")[-1])
    await state.update_data(promo_prod_id=prod_id)
    await state.set_state(PromoStates.waiting_code)
    await callback.message.answer(
        "🎟 **Apply Promo / Coupon Code**\n\nEnter your Promo Code (e.g. `TOOLS20`):",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(PromoStates.waiting_code)
async def fsm_apply_promo(message: Message, state: FSMContext):
    code = (message.text or "").strip().upper()
    data = await state.get_data()
    prod_id = data.get("promo_prod_id")
    c = await db.get_coupon(code)
    if not c or not c["is_active"] or (c["max_uses"] > 0 and c["used_count"] >= c["max_uses"]):
        await message.answer("❌ Invalid or expired Promo Code! Try again or tap Close:", reply_markup=cancel_kb())
        return
    await db.set_user_promo(message.from_user.id, c["code"])
    await state.clear()
    await message.answer(f"✅ Promo **{c['code']}** (-{c['discount_percent']:.0f}%) applied!", parse_mode="Markdown")
    if prod_id:
        await _render_product_detail(message, message.from_user.id, prod_id, edit=False)


@router.callback_query(F.data.startswith("clear_promo_"))
async def cb_clear_promo(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[-1])
    await db.set_user_promo(callback.from_user.id, "")
    await callback.answer("Promo removed!")
    await _render_product_detail(callback.message, callback.from_user.id, prod_id, edit=True)


async def _execute_purchase(callback: CallbackQuery, prod_id: int, plan_id: int | None = None):
    joined, link = await check_force_join(callback.bot, callback.from_user.id)
    if not joined:
        await callback.answer("🔒 Please join our channel first!", show_alert=True)
        await callback.message.answer("🔒 Please join our channel first:", reply_markup=force_join_kb(link))
        return
    result = await db.purchase_product(callback.from_user.id, prod_id, plan_id=plan_id)

    if not result["ok"]:
        await callback.answer(f"❌ {result['error']}", show_alert=True)
        return

    order_id = result["order_id"]
    prod = result["product"]
    pricing = result["pricing"]
    delivered = result["delivered_content"]
    status = result["status"]

    # Referral commission on purchase (if enabled)
    ref_info = await db.credit_referral_commission(
        callback.from_user.id, pricing["final_price"], event_type="purchase"
    )
    if ref_info:
        try:
            await callback.bot.send_message(
                ref_info["referrer_id"],
                f"🎉 You earned **{fmt_money(ref_info['commission'])}** ({ref_info['percent']}%) referral commission from a friend's purchase!",
                parse_mode="Markdown",
            )
        except Exception:
            pass

    if status == "completed":
        lic_info = result.get("license_info")
        copy_kb = None
        if lic_info and lic_info.get("license_key"):
            lic_key = lic_info["license_key"]
            delivery_html = (
                f"🔑 License Key: <tg-spoiler><code>{html.escape(lic_key)}</code></tg-spoiler>\n"
                f"⏳ Validity: <b>{html.escape(lic_info['expires_at'])}</b>\n"
                f"🔒 Device Lock: 1 Device (Auto-locks on 1st run)"
            )
            if prod.get("delivery_content"):
                delivery_html += f"\nℹ️ {html.escape(prod['delivery_content'])}"
            copy_kb = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="📋 Copy License Key", copy_text=CopyTextButton(text=lic_key), style="primary")]
                ]
            )
        else:
            delivery_html = f"<tg-spoiler><code>{html.escape(delivered)}</code></tg-spoiler>"
            if delivered and len(delivered) <= 256:
                copy_kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="📋 Copy Delivery", copy_text=CopyTextButton(text=delivered), style="primary")]
                    ]
                )

        await callback.message.edit_text(
            f"✅ <b>Order #{order_id} Completed!</b>\n\n"
            f"🛍 Product: <b>{html.escape(prod['name'])}</b>\n"
            f"💳 Paid: <b>{html.escape(fmt_money(pricing['final_price']))}</b>\n\n"
            f"📦 <b>Your Delivery (Tap to reveal):</b>\n{delivery_html}",
            reply_markup=copy_kb,
            parse_mode="HTML",
        )
        if prod.get("delivery_file_id"):
            try:
                await callback.message.answer_document(
                    document=prod["delivery_file_id"],
                    caption=f"📎 File for **{prod['name']}** (Order #{order_id})",
                    parse_mode="Markdown",
                )
            except Exception:
                pass
    else:
        await callback.message.edit_text(
            f"⏳ **Order #{order_id} Placed!**\n\n"
            f"🛍 Product: **{prod['name']}**\n"
            f"💳 Paid: **{fmt_money(pricing['final_price'])}**\n\n"
            f"ℹ️ {delivered}",
            parse_mode="Markdown",
        )
        for admin_id in await db.get_all_admin_ids():
            try:
                await callback.bot.send_message(
                    admin_id,
                    f"🛒 **New Manual Order #{order_id}**\n"
                    f"👤 User: {callback.from_user.full_name} (`{callback.from_user.id}`)\n"
                    f"🛍 Product: **{prod['name']}**\n"
                    f"💳 Paid: {fmt_money(pricing['final_price'])}",
                    parse_mode="Markdown",
                )
            except Exception:
                pass
    await callback.answer("Purchase successful!")


@router.callback_query(F.data.startswith("buy_prod_"))
async def cb_buy_product(callback: CallbackQuery):
    prod_id = int(callback.data.split("_")[-1])
    await _execute_purchase(callback, prod_id, plan_id=None)


@router.callback_query(F.data.startswith("buy_plan_"))
async def cb_buy_plan(callback: CallbackQuery):
    parts = callback.data.split("_")
    prod_id = int(parts[2])
    plan_id = int(parts[3])
    await _execute_purchase(callback, prod_id, plan_id=plan_id)


@router.message(F.text == "📦 My Orders")
async def show_my_orders(message: Message):
    if not await ensure_access(message):
        return
    orders = await db.get_user_orders(message.from_user.id, limit=10)
    if not orders:
        await message.answer("📦 You haven't placed any orders yet.")
        return

    lines = ["📦 **Your Recent Orders**\n"]
    for o in orders:
        lines.append(
            f"• **#{o['id']}** — {o['product_name']} | {fmt_money(o['final_price'])} ({o['status']})\n"
            f"  └ `{o['delivered_content']}`"
        )
    await message.answer("\n".join(lines), parse_mode="Markdown")


@router.callback_query(F.data == "buy_history")
async def cb_buy_history(callback: CallbackQuery):
    orders = await db.get_user_orders(callback.from_user.id, limit=10)
    if not orders:
        await callback.answer("🛍 You haven't bought anything yet.", show_alert=True)
        return
    lines = ["🛍 **Your Buy History**\n"]
    for o in orders:
        lines.append(
            f"• **#{o['id']}** — {o['product_name']} | **{fmt_money(o['final_price'])}** (`{o['status']}`)\n"
            f"  └ `{o['delivered_content']}`"
        )
    await callback.message.answer("\n".join(lines), parse_mode="Markdown")
    await callback.answer()


@router.callback_query(F.data == "track_order")
async def cb_track_order(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TrackOrderStates.waiting_order_id)
    await callback.message.answer(
        "🔍 **Track Order**\n\nEnter your **Order ID** number (e.g. `1` or `12`):",
        reply_markup=cancel_kb(),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.message(TrackOrderStates.waiting_order_id)
async def fsm_track_order(message: Message, state: FSMContext):
    raw = message.text.strip().lstrip("#")
    if not raw.isdigit():
        await message.answer("❌ Please enter a valid numeric Order ID (e.g. `5`):", parse_mode="Markdown")
        return
    await state.clear()
    order = await db.get_order_by_id(int(raw), message.from_user.id)
    if not order:
        await message.answer("❌ Order not found under your account.")
        return
    await message.answer(
        f"🔍 **Order #{order['id']} Status**\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🛍 Product: **{order['product_name']}**\n"
        f"💳 Paid: **{fmt_money(order['final_price'])}**\n"
        f"📌 Status: **{order['status'].upper()}**\n"
        f"📦 Delivery:\n`{order['delivered_content']}`",
        parse_mode="Markdown",
    )


@router.message(F.text == "🏆 Leaderboard")
async def show_leaderboard(message: Message):
    if not await ensure_access(message):
        return
    top = await db.get_top_buyers_leaderboard(limit=15)
    if not top:
        await message.answer(
            "🏆 **TOP BUYERS LEADERBOARD**\n\nNo purchases recorded yet. Be the #1 buyer!",
            parse_mode="Markdown",
        )
        return

    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    blocks = ["🎁 <b>TOP BUYERS LEADERBOARD</b>\n"]
    for idx, row in enumerate(top, start=1):
        uid_str = str(row["user_id"])
        masked = f"{uid_str[:3]}***{uid_str[-2:]}" if len(uid_str) >= 5 else uid_str
        rank = medals.get(idx, f"#{idx}")
        blocks.append(
            f"<blockquote>{rank} <b>User ID:</b> <code>{masked}</code>\n"
            f"💰 <b>Total Buy:</b> {fmt_money(row['total_spent'])} • 🛒 <b>Orders:</b> {row['order_count']}x</blockquote>"
        )
    await message.answer("\n".join(blocks), parse_mode="HTML")


@router.message(F.text == "🔑 My Licenses")
async def show_my_licenses(message: Message):
    if not await ensure_access(message):
        return
    orders = await db.get_user_license_orders(message.from_user.id, limit=15)
    if not orders:
        await message.answer(
            "🔑 You don't have any tool licenses yet.\nTap **🛒 Products** to buy a 1-Device License!",
            parse_mode="Markdown",
        )
        return

    buttons = []
    for o in orders:
        m = re.search(r"FB-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}", o["delivered_content"] or "")
        if m:
            key = m.group(0)
            buttons.append(
                [InlineKeyboardButton(text=f"🔑 {o['product_name']} ({key})", callback_data=f"mylic_{key}")]
            )

    if not buttons:
        await message.answer("🔑 No active license keys found in your orders.")
        return

    await message.answer(
        "🔑 **Your Tool Licenses (1-Device)**\n\nTap a license key to check live status & HWID lock:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("mylic_"))
async def cb_check_my_license(callback: CallbackQuery):
    key = callback.data.replace("mylic_", "", 1)
    lic = await license_api.get_firebase_license(key)
    if not lic:
        await callback.answer("❌ License not found or removed.", show_alert=True)
        return

    hwid_text = f"<code>{html.escape(lic['bound_hwid'])}</code> (Locked 🔒)" if lic["bound_hwid"] else "Auto-Locks on 1st Run 🔓"
    copy_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 Copy License Key", copy_text=CopyTextButton(text=lic["license_key"]), style="primary")]
        ]
    )
    await callback.message.answer(
        f"🔑 <b>License Details</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• Key: <tg-spoiler><code>{html.escape(lic['license_key'])}</code></tg-spoiler>\n"
        f"• Status: <b>{html.escape(lic['status'].upper())}</b>\n"
        f"• Device (1-Device): {hwid_text}\n"
        f"• Expires: <b>{html.escape(lic['expires_at'])}</b>\n"
        f"• Last Seen: {html.escape(lic['last_seen'])}",
        reply_markup=copy_kb,
        parse_mode="HTML",
    )
    await callback.answer()
