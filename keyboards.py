from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from typing import List, Dict, Any
from utils import fmt_money


def main_menu_kb(admin: bool = False, emoji_ids: Dict[str, str] | None = None) -> ReplyKeyboardMarkup:
    e = emoji_ids or {}
    g = lambda k: (e.get(k) or "").strip() or None
    rows = [
        [KeyboardButton(text="🛒 BUY PRODUCTS", style="danger", icon_custom_emoji_id=g("menu_buy_emoji_id"))],
        [
            KeyboardButton(text="💳 Add Money", style="success", icon_custom_emoji_id=g("menu_add_emoji_id")),
            KeyboardButton(text="🔑 My Licenses", style="success", icon_custom_emoji_id=g("menu_lic_emoji_id")),
        ],
        [
            KeyboardButton(text="👤 Profile", style="primary", icon_custom_emoji_id=g("menu_prof_emoji_id")),
            KeyboardButton(text="📦 My Orders", style="primary", icon_custom_emoji_id=g("menu_ord_emoji_id")),
        ],
        [
            KeyboardButton(text="👥 Refer & Earn", style="success", icon_custom_emoji_id=g("menu_ref_emoji_id")),
            KeyboardButton(text="🏆 Leaderboard", style="success", icon_custom_emoji_id=g("menu_lead_emoji_id")),
        ],
        [
            KeyboardButton(text="📢 Main Channel", style="primary", icon_custom_emoji_id=g("menu_chan_emoji_id")),
            KeyboardButton(text="🆘 Support", style="danger", icon_custom_emoji_id=g("menu_supp_emoji_id")),
        ],
    ]
    if admin:
        rows.append([KeyboardButton(text="⚙️ Admin Panel", style="danger", icon_custom_emoji_id=g("menu_adm_emoji_id"))])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def force_join_kb(invite_link: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Join Channel", url=invite_link, style="primary")],
            [InlineKeyboardButton(text="✅ Check / Joined", callback_data="check_force_join", style="success")],
        ]
    )


def add_money_kb(emoji_ids: Dict[str, str] | None = None) -> InlineKeyboardMarkup:
    e = emoji_ids or {}
    bin_id = (e.get("binance_emoji_id") or "").strip() or None
    bka_id = (e.get("bkash_emoji_id") or "").strip() or None
    nag_id = (e.get("nagad_emoji_id") or "").strip() or None
    rkt_id = (e.get("rocket_emoji_id") or "").strip() or None

    rows = []
    manual_row = []
    if e.get("bkash_enabled", "1") == "1":
        manual_row.append(
            InlineKeyboardButton(
                text="🩷 bKash (Manual)",
                callback_data="deposit_bkash",
                style="danger",
            )
        )
    if e.get("nagad_enabled", "1") == "1":
        manual_row.append(
            InlineKeyboardButton(
                text="🟠 Nagad (Manual)",
                callback_data="deposit_nagad",
                style="success",
            )
        )
    if manual_row:
        rows.append(manual_row)

    second_row = []
    if e.get("rocket_enabled", "1") == "1":
        second_row.append(
            InlineKeyboardButton(
                text="🟣 Rocket (Manual)",
                callback_data="deposit_rocket",
                style="primary",
            )
        )
    if e.get("binance_enabled", "1") == "1":
        second_row.append(
            InlineKeyboardButton(
                text="💲 Binance (Auto)",
                callback_data="deposit_binance",
                style="success",
            )
        )
    if second_row:
        rows.append(second_row)

    rows.append([InlineKeyboardButton(text="📜 Deposit History", callback_data="deposit_history", style="primary")])
    rows.append([InlineKeyboardButton(text="❌ Close", callback_data="cancel_action", style="danger")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Close", callback_data="cancel_action", style="danger")]]
    )


def categories_list_kb(categories: List[str], emoji_ids: Dict[str, str] | None = None) -> InlineKeyboardMarkup:
    e = emoji_ids or {}
    cat_id = (e.get("cat_emoji_id") or "").strip() or None
    rows = []
    for i in range(0, len(categories), 2):
        row = []
        for j, cat in enumerate(categories[i : i + 2]):
            btn_style = "success" if ((i // 2) % 2 == 0) else "danger"
            row.append(
                InlineKeyboardButton(
                    text=cat if cat_id else f"📁 {cat}",
                    callback_data=f"cat_idx_{i + j}",
                    style=btn_style,
                    icon_custom_emoji_id=cat_id,
                )
            )
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def products_list_kb(
    items: List[Dict[str, Any]],
    show_back_cats: bool = True,
    emoji_ids: Dict[str, str] | None = None,
) -> InlineKeyboardMarkup:
    e = emoji_ids or {}
    cart_id = (e.get("cart_emoji_id") or "").strip() or None
    back_id = (e.get("back_emoji_id") or "").strip() or None
    rows = []
    for i in range(0, len(items), 2):
        row = []
        for p in items[i : i + 2]:
            btn_style = "primary" if ((i // 2) % 2 == 0) else "success"
            row.append(
                InlineKeyboardButton(
                    text=p["name"] if cart_id else f"🛒 {p['name']}",
                    callback_data=f"view_prod_{p['id']}",
                    style=btn_style,
                    icon_custom_emoji_id=cart_id,
                )
            )
        rows.append(row)
    if show_back_cats:
        rows.append([
            InlineKeyboardButton(
                text="Back" if back_id else "🔙 Back",
                callback_data="back_to_cats",
                style="danger",
                icon_custom_emoji_id=back_id,
            )
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def product_detail_kb(
    product_id: int,
    plans: List[Dict[str, Any]] | None = None,
    emoji_ids: Dict[str, str] | None = None,
    active_promo: Dict[str, Any] | None = None,
) -> InlineKeyboardMarkup:
    e = emoji_ids or {}
    back_id = (e.get("back_emoji_id") or "").strip() or None
    buy_id = (e.get("buy_now_emoji_id") or "").strip() or None
    rows = []
    if plans:
        for idx, pl in enumerate(plans):
            btn_style = "success" if idx % 2 == 0 else "primary"
            rows.append([
                InlineKeyboardButton(
                    text=f"⏳ {pl['label']} — {fmt_money(pl['final_price'])}",
                    callback_data=f"buy_plan_{product_id}_{pl['id']}",
                    style=btn_style,
                    icon_custom_emoji_id=buy_id,
                )
            ])
    else:
        rows.append([
            InlineKeyboardButton(
                text="Buy Now" if buy_id else "✅ Buy Now",
                callback_data=f"buy_prod_{product_id}",
                style="success",
                icon_custom_emoji_id=buy_id,
            )
        ])
    if active_promo:
        rows.append([
            InlineKeyboardButton(
                text=f"🎟 Promo: {active_promo['code']} (-{active_promo['discount_percent']:.0f}%) ✖",
                callback_data=f"clear_promo_{product_id}",
                style="primary",
            )
        ])
    else:
        rows.append([
            InlineKeyboardButton(
                text="🎟 Apply Promo Code",
                callback_data=f"apply_promo_{product_id}",
                style="primary",
            )
        ])
    rows.append([
        InlineKeyboardButton(
            text="Back" if back_id else "🔙 Back",
            callback_data="back_to_products",
            style="danger",
            icon_custom_emoji_id=back_id,
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def deposit_approve_kb(deposit_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Approve", callback_data=f"adm_dep_approve_{deposit_id}"
                ),
                InlineKeyboardButton(
                    text="❌ Reject", callback_data=f"adm_dep_reject_{deposit_id}"
                ),
            ]
        ]
    )


def admin_main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🛒 Manage Products", callback_data="adm_products"),
                InlineKeyboardButton(text="📦 Pending Orders", callback_data="adm_orders"),
            ],
            [
                InlineKeyboardButton(text="💰 Pending Deposits", callback_data="adm_deposits"),
                InlineKeyboardButton(text="🔑 License Control", callback_data="adm_licenses"),
            ],
            [
                InlineKeyboardButton(text="🎁 Refer & Discount", callback_data="adm_refer_disc"),
                InlineKeyboardButton(text="🎟 Promo Codes", callback_data="adm_coupons"),
            ],
            [
                InlineKeyboardButton(text="💳 Payment Settings", callback_data="adm_payments"),
                InlineKeyboardButton(text="🔒 Force Join", callback_data="adm_force_join"),
            ],
            [
                InlineKeyboardButton(text="🔗 Links (Channel/Support)", callback_data="adm_links"),
                InlineKeyboardButton(text="👤 User Manage", callback_data="adm_users"),
            ],
            [
                InlineKeyboardButton(text="📢 Broadcast", callback_data="adm_broadcast"),
                InlineKeyboardButton(text="👑 Manage Admins", callback_data="adm_admins"),
            ],
            [
                InlineKeyboardButton(text="📊 Bot Stats", callback_data="adm_stats"),
                InlineKeyboardButton(text="📥 Export Backup", callback_data="adm_export"),
            ],
        ]
    )


def admin_products_kb(products: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="➕ Add New Product", callback_data="adm_prod_add"),
            InlineKeyboardButton(text="📁 Manage Categories", callback_data="adm_cats"),
        ]
    ]
    for p in products:
        status_icon = "🟢" if p["is_active"] else "🔴"
        cat = p.get("category") or "General"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{status_icon} [{cat}] {p['name']} ({p['price']})",
                    callback_data=f"adm_prod_edit_{p['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="🔙 Admin Menu", callback_data="adm_home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_product_edit_kb(product_id: int, is_active: bool, delivery_type: str) -> InlineKeyboardMarkup:
    toggle_text = "🔴 Disable Product" if is_active else "🟢 Enable Product"
    rows = [
        [
            InlineKeyboardButton(text="✏️ Edit Name", callback_data=f"adm_pe_name_{product_id}"),
            InlineKeyboardButton(text="📁 Edit Category", callback_data=f"adm_pe_cat_{product_id}"),
        ],
        [
            InlineKeyboardButton(text="📝 Edit Desc", callback_data=f"adm_pe_desc_{product_id}"),
            InlineKeyboardButton(text="💵 Edit Price", callback_data=f"adm_pe_price_{product_id}"),
        ],
        [
            InlineKeyboardButton(text="🏷 Edit Discount %", callback_data=f"adm_pe_disc_{product_id}"),
            InlineKeyboardButton(text="📦 Edit Delivery/File", callback_data=f"adm_pe_content_{product_id}"),
        ],
    ]
    if delivery_type == "auto":
        rows.append(
            [InlineKeyboardButton(text="➕ Add Auto Stock Items", callback_data=f"adm_pe_stock_{product_id}")]
        )
    elif delivery_type == "license":
        rows.append([
            InlineKeyboardButton(text="⏳ Edit Duration (Days)", callback_data=f"adm_pe_days_{product_id}"),
            InlineKeyboardButton(text="📅 Manage Day Plans", callback_data=f"adm_pe_plans_{product_id}"),
        ])
    rows.extend([
        [InlineKeyboardButton(text=toggle_text, callback_data=f"adm_pe_toggle_{product_id}")],
        [InlineKeyboardButton(text="🗑 Delete Product", callback_data=f"adm_pe_del_{product_id}")],
        [InlineKeyboardButton(text="🔙 Back to Products", callback_data="adm_products")],
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)
