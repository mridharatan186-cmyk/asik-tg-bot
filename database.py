import os
import aiosqlite
from typing import Optional, List, Dict, Any
from config import DB_PATH, BINANCE_API_KEY, BINANCE_API_SECRET
import license_api


DEFAULT_SETTINGS = {
    "refer_commission": "5",
    "refer_trigger": "both",
    "global_discount": "0",
    "min_deposit": "10",
    "force_join_enabled": "1",
    "force_join_channel": "@InstagramToolsBd",
    "force_join_link": "https://t.me/InstagramToolsBd",
    "main_channel_link": "https://t.me/InstagramToolsBd",
    "support_link": "https://t.me/your_support",
    "bkash_number": "01700000000",
    "bkash_note": "Send Money (Personal) to this bKash number, then enter Amount & TrxID.",
    "nagad_number": "01800000000",
    "nagad_note": "Send Money (Personal) to this Nagad number, then enter Amount & TrxID.",
    "rocket_number": "01900000000",
    "rocket_note": "Send Money (Personal) to this Rocket number, then enter Amount & TrxID.",
    "binance_pay_id": "Not Set",
    "usdt_rate": "120",
    "binance_api_key": "",
    "binance_api_secret": "",
    "binance_enabled": "1",
    "bkash_enabled": "1",
    "nagad_enabled": "1",
    "rocket_enabled": "1",
    "bkash_emoji_id": "",
    "nagad_emoji_id": "",
    "rocket_emoji_id": "",
    "binance_emoji_id": "",
    "extra_admin_ids": "6930090558",
}

EXTRA_ADMIN_SET: set[int] = set()


async def init_db():
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("PRAGMA synchronous=NORMAL;")
        await db.execute("PRAGMA busy_timeout=5000;")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                balance REAL DEFAULT 0.0,
                total_spent REAL DEFAULT 0.0,
                referred_by INTEGER DEFAULT NULL,
                referral_earnings REAL DEFAULT 0.0,
                is_banned INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT DEFAULT ''
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                name TEXT PRIMARY KEY
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                price REAL NOT NULL,
                discount_percent REAL DEFAULT 0.0,
                delivery_type TEXT DEFAULT 'manual',
                delivery_content TEXT DEFAULT '',
                delivery_file_id TEXT DEFAULT '',
                category TEXT DEFAULT 'General',
                duration_days INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for col_sql in (
            "ALTER TABLE products ADD COLUMN duration_days INTEGER DEFAULT 0",
            "ALTER TABLE products ADD COLUMN delivery_file_id TEXT DEFAULT ''",
            "ALTER TABLE products ADD COLUMN category TEXT DEFAULT 'General'",
        ):
            try:
                await db.execute(col_sql)
            except Exception:
                pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS stock_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                is_sold INTEGER DEFAULT 0,
                sold_to INTEGER DEFAULT NULL,
                sold_at TIMESTAMP DEFAULT NULL,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS product_plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                label TEXT NOT NULL,
                duration_days INTEGER DEFAULT 0,
                price REAL NOT NULL,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS deposits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                method TEXT NOT NULL,
                amount REAL NOT NULL,
                crypto_amount REAL DEFAULT 0.0,
                trx_id TEXT UNIQUE,
                sender_info TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                original_price REAL NOT NULL,
                discount_applied REAL DEFAULT 0.0,
                final_price REAL NOT NULL,
                delivered_content TEXT DEFAULT '',
                status TEXT DEFAULT 'completed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for k, v in DEFAULT_SETTINGS.items():
            await db.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )
        # Indexes for fast lookups at 1,000+ users scale
        for idx_sql in (
            "CREATE INDEX IF NOT EXISTS idx_users_ref ON users(referred_by)",
            "CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)",
            "CREATE INDEX IF NOT EXISTS idx_deposits_user ON deposits(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_deposits_status ON deposits(status)",
            "CREATE INDEX IF NOT EXISTS idx_stock_prod_sold ON stock_items(product_id, is_sold)",
            "CREATE INDEX IF NOT EXISTS idx_plans_prod ON product_plans(product_id)",
        ):
            await db.execute(idx_sql)
        await db.execute(
            "INSERT OR IGNORE INTO categories (name) SELECT DISTINCT COALESCE(NULLIF(TRIM(category), ''), 'General') FROM products"
        )
        await db.commit()
    await refresh_extra_admins()


# ---------------- SETTINGS (WITH FAST IN-MEMORY CACHE) ----------------
_SETTINGS_CACHE: Optional[Dict[str, str]] = None


async def get_all_settings() -> Dict[str, str]:
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is not None:
        return dict(_SETTINGS_CACHE)
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT key, value FROM settings") as cur:
            rows = await cur.fetchall()
            _SETTINGS_CACHE = {r[0]: r[1] for r in rows}
            return dict(_SETTINGS_CACHE)


async def get_setting(key: str, default: str = "") -> str:
    s = await get_all_settings()
    return s.get(key, default)


async def set_setting(key: str, value: str):
    global _SETTINGS_CACHE
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
        await db.commit()
    if _SETTINGS_CACHE is not None:
        _SETTINGS_CACHE[key] = str(value)


async def refresh_extra_admins():
    global EXTRA_ADMIN_SET
    raw = await get_setting("extra_admin_ids", "")
    EXTRA_ADMIN_SET = {int(x.strip()) for x in raw.split(",") if x.strip().isdigit()}


async def get_all_admin_ids() -> List[int]:
    from config import ADMIN_IDS
    await refresh_extra_admins()
    combined = list(ADMIN_IDS)
    for uid in sorted(EXTRA_ADMIN_SET):
        if uid not in combined:
            combined.append(uid)
    return combined


async def add_extra_admin(uid: int):
    await refresh_extra_admins()
    EXTRA_ADMIN_SET.add(int(uid))
    await set_setting("extra_admin_ids", ",".join(str(x) for x in sorted(EXTRA_ADMIN_SET)))


async def remove_extra_admin(uid: int):
    await refresh_extra_admins()
    EXTRA_ADMIN_SET.discard(int(uid))
    await set_setting("extra_admin_ids", ",".join(str(x) for x in sorted(EXTRA_ADMIN_SET)))


async def get_binance_credentials() -> tuple[str, str]:
    api_key = await get_setting("binance_api_key") or BINANCE_API_KEY
    api_secret = await get_setting("binance_api_secret") or BINANCE_API_SECRET
    return api_key.strip(), api_secret.strip()


# ---------------- USERS ----------------
async def upsert_user(
    user_id: int, username: str, full_name: str, referred_by: Optional[int] = None
) -> Dict[str, Any]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            existing = await cur.fetchone()

        if existing:
            await db.execute(
                "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
                (username or "", full_name or "", user_id),
            )
            await db.commit()
            async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
                return dict(await cur.fetchone())

        # Prevent self-referral or invalid referrer
        valid_ref = None
        if referred_by and referred_by != user_id:
            async with db.execute(
                "SELECT user_id FROM users WHERE user_id = ?", (referred_by,)
            ) as cur:
                if await cur.fetchone():
                    valid_ref = referred_by

        await db.execute(
            "INSERT INTO users (user_id, username, full_name, referred_by) VALUES (?, ?, ?, ?)",
            (user_id, username or "", full_name or "", valid_ref),
        )
        await db.commit()
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            return dict(await cur.fetchone())


async def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def update_balance(user_id: int, delta: float):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?", (delta, user_id)
        )
        await db.commit()


async def set_user_ban(user_id: int, banned: bool):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_banned = ? WHERE user_id = ?",
            (1 if banned else 0, user_id),
        )
        await db.commit()


async def get_referral_count(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def get_user_orders_count(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM orders WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def get_all_user_ids() -> List[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users WHERE is_banned = 0") as cur:
            rows = await cur.fetchall()
            return [r[0] for r in rows]


async def get_users_paginated(offset: int = 0, limit: int = 10) -> tuple[List[Dict[str, Any]], int]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT COUNT(*) FROM users") as cur:
            total = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT * FROM users ORDER BY total_spent DESC, created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
        return rows, total


async def search_users(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    q = query.strip().lstrip("@")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if q.isdigit():
            async with db.execute(
                "SELECT * FROM users WHERE user_id = ? OR LOWER(username) LIKE LOWER(?) LIMIT ?",
                (int(q), f"%{q}%", limit),
            ) as cur:
                return [dict(r) for r in await cur.fetchall()]
        async with db.execute(
            "SELECT * FROM users WHERE LOWER(username) LIKE LOWER(?) OR LOWER(full_name) LIKE LOWER(?) ORDER BY total_spent DESC LIMIT ?",
            (f"%{q}%", f"%{q}%", limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_user_deposits_total(user_id: int) -> tuple[int, float]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM deposits WHERE user_id = ? AND status = 'approved'",
            (user_id,),
        ) as cur:
            row = await cur.fetchone()
            return (row[0], float(row[1])) if row else (0, 0.0)


async def credit_referral_commission(
    buyer_id: int, purchase_or_deposit_amount: float, event_type: str = "both"
) -> Optional[Dict[str, Any]]:
    """Credits referral commission to the referrer if applicable. Returns info dict or None."""
    trigger = (await get_setting("refer_trigger", "both")).strip().lower()
    if trigger != "both" and event_type != "both" and trigger != event_type:
        return None

    comm_str = await get_setting("refer_commission", "0")
    try:
        comm_pct = float(comm_str)
    except ValueError:
        comm_pct = 0.0

    if comm_pct <= 0 or purchase_or_deposit_amount <= 0:
        return None

    user = await get_user(buyer_id)
    if not user or not user.get("referred_by"):
        return None

    referrer_id = user["referred_by"]
    commission = round(purchase_or_deposit_amount * (comm_pct / 100.0), 2)
    if commission <= 0:
        return None

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET balance = balance + ?, referral_earnings = referral_earnings + ? WHERE user_id = ?",
            (commission, commission, referrer_id),
        )
        await db.commit()
    return {"referrer_id": referrer_id, "commission": commission, "percent": comm_pct}


# ---------------- PRODUCTS & STOCK ----------------
async def add_product(
    name: str,
    description: str,
    price: float,
    discount_percent: float = 0.0,
    delivery_type: str = "manual",
    delivery_content: str = "",
    duration_days: int = 0,
    category: str = "General",
    delivery_file_id: str = "",
) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO products (name, description, price, discount_percent, delivery_type, delivery_content, duration_days, category, delivery_file_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                name,
                description,
                price,
                discount_percent,
                delivery_type,
                delivery_content,
                duration_days,
                category or "General",
                delivery_file_id or "",
            ),
        )
        await db.commit()
        return cur.lastrowid


async def get_categories() -> List[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT DISTINCT COALESCE(NULLIF(TRIM(category), ''), 'General') AS cat FROM products WHERE is_active = 1 ORDER BY cat ASC"
        ) as cur:
            return [r[0] for r in await cur.fetchall()]


async def get_all_categories() -> List[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name FROM categories ORDER BY name ASC") as cur:
            cats = [r[0] for r in await cur.fetchall()]
        async with db.execute(
            "SELECT DISTINCT COALESCE(NULLIF(TRIM(category), ''), 'General') FROM products"
        ) as cur:
            for r in await cur.fetchall():
                if r[0] not in cats:
                    cats.append(r[0])
        return sorted(cats)


async def add_category(name: str):
    clean = name.strip()
    if not clean:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (clean,))
        await db.commit()


async def delete_category(name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM categories WHERE name = ?", (name,))
        await db.execute("UPDATE products SET category = 'General' WHERE category = ?", (name,))
        await db.commit()


async def get_products(active_only: bool = True, category: Optional[str] = None) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        clauses = []
        params: List[Any] = []
        if active_only:
            clauses.append("is_active = 1")
        if category is not None:
            clauses.append("COALESCE(NULLIF(TRIM(category), ''), 'General') = ?")
            params.append(category)
        query = "SELECT * FROM products"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY id DESC"
        async with db.execute(query, tuple(params)) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]


async def get_product(product_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM products WHERE id = ?", (product_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def update_product_field(product_id: int, field: str, value: Any):
    allowed = {
        "name",
        "description",
        "price",
        "discount_percent",
        "delivery_type",
        "delivery_content",
        "delivery_file_id",
        "category",
        "duration_days",
        "is_active",
    }
    if field not in allowed:
        raise ValueError("Invalid product field")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE products SET {field} = ? WHERE id = ?", (value, product_id))
        await db.commit()


async def delete_product(product_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM products WHERE id = ?", (product_id,))
        await db.commit()


async def add_stock_items(product_id: int, items: List[str]) -> int:
    clean_items = [i.strip() for i in items if i.strip()]
    if not clean_items:
        return 0
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(
            "INSERT INTO stock_items (product_id, content) VALUES (?, ?)",
            [(product_id, item) for item in clean_items],
        )
        await db.commit()
        return len(clean_items)


async def get_available_stock_count(product_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM stock_items WHERE product_id = ? AND is_sold = 0",
            (product_id,),
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def add_product_plan(product_id: int, label: str, duration_days: int, price: float) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO product_plans (product_id, label, duration_days, price) VALUES (?, ?, ?, ?)",
            (product_id, label.strip(), int(duration_days), float(price)),
        )
        await db.commit()
        return cur.lastrowid


async def get_product_plans(product_id: int) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM product_plans WHERE product_id = ? ORDER BY id ASC",
            (product_id,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_product_plan(plan_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM product_plans WHERE id = ?", (plan_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def delete_product_plan(plan_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM product_plans WHERE id = ?", (plan_id,))
        await db.commit()


async def calculate_effective_price(product: Dict[str, Any], override_price: Optional[float] = None) -> Dict[str, float]:
    """Calculates final price considering product discount and global discount."""
    orig = float(override_price if override_price is not None else product["price"])
    prod_disc = float(product.get("discount_percent") or 0.0)
    try:
        glob_disc = float(await get_setting("global_discount", "0"))
    except ValueError:
        glob_disc = 0.0

    # Apply the higher discount or combined? Using max(prod_disc, glob_disc) or sequential:
    # Using sequential or combined capped at 95% is clear; let's use product discount + global discount capped at 95%,
    # or if product has specific discount, apply both sequentially.
    total_disc_pct = min(95.0, max(0.0, prod_disc) + max(0.0, glob_disc))
    final_price = round(orig * (1.0 - total_disc_pct / 100.0), 2)
    return {
        "original_price": orig,
        "product_discount": prod_disc,
        "global_discount": glob_disc,
        "total_discount_pct": total_disc_pct,
        "final_price": final_price,
    }


async def purchase_product(user_id: int, product_id: int, plan_id: Optional[int] = None) -> Dict[str, Any]:
    """Atomically checks balance, stock (if auto), deducts balance, and creates order."""
    product = await get_product(product_id)
    if not product or not product["is_active"]:
        return {"ok": False, "error": "Product is not available."}

    plan = None
    if plan_id is not None:
        plan = await get_product_plan(plan_id)
        if not plan or plan["product_id"] != product_id:
            return {"ok": False, "error": "Selected plan is not available."}

    override_price = float(plan["price"]) if plan else None
    pricing = await calculate_effective_price(product, override_price=override_price)
    final_price = pricing["final_price"]
    order_prod_name = f"{product['name']} ({plan['label']})" if plan else product["name"]
    effective_days = int(plan["duration_days"]) if plan else int(product.get("duration_days") or 0)

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute(
                "SELECT balance, is_banned, username, full_name FROM users WHERE user_id = ?", (user_id,)
            ) as cur:
                u = await cur.fetchone()
            if not u:
                await db.rollback()
                return {"ok": False, "error": "User not found."}
            if u["is_banned"]:
                await db.rollback()
                return {"ok": False, "error": "Your account is banned."}
            if u["balance"] < final_price:
                await db.rollback()
                return {
                    "ok": False,
                    "error": f"Insufficient balance. Need {final_price:.2f}, you have {u['balance']:.2f}.",
                }

            delivered = ""
            status = "completed"
            if product["delivery_type"] == "auto":
                async with db.execute(
                    "SELECT id, content FROM stock_items WHERE product_id = ? AND is_sold = 0 ORDER BY id ASC LIMIT 1",
                    (product_id,),
                ) as cur:
                    stock = await cur.fetchone()
                if not stock:
                    await db.rollback()
                    return {"ok": False, "error": "Out of stock! Please check back later."}
                delivered = stock["content"]
                await db.execute(
                    "UPDATE stock_items SET is_sold = 1, sold_to = ?, sold_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (user_id, stock["id"]),
                )
            elif product["delivery_type"] == "instant":
                delivered = product.get("delivery_content") or "Thank you for your purchase!"
            elif product["delivery_type"] == "license":
                # Deduct balance first; release lock before calling Firebase API
                await db.execute(
                    "UPDATE users SET balance = balance - ?, total_spent = total_spent + ? WHERE user_id = ?",
                    (final_price, final_price, user_id),
                )
                await db.commit()
            else:
                # manual delivery
                delivered = product.get("delivery_content") or "Order received. Admin will deliver shortly."
                status = "pending"

            if product["delivery_type"] != "license":
                await db.execute(
                    "UPDATE users SET balance = balance - ?, total_spent = total_spent + ? WHERE user_id = ?",
                    (final_price, final_price, user_id),
                )
                cur = await db.execute(
                    """INSERT INTO orders (user_id, product_id, product_name, original_price, discount_applied, final_price, delivered_content, status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        user_id,
                        product_id,
                        order_prod_name,
                        pricing["original_price"],
                        pricing["total_discount_pct"],
                        final_price,
                        delivered,
                        status,
                    ),
                )
                order_id = cur.lastrowid
                await db.commit()
                return {
                    "ok": True,
                    "order_id": order_id,
                    "product": product,
                    "pricing": pricing,
                    "delivered_content": delivered,
                    "status": status,
                }
        except Exception as e:
            await db.rollback()
            return {"ok": False, "error": f"Transaction failed: {e}"}

    # Handle Firebase License generation outside SQLite write lock
    client_label = u["full_name"] or (f"@{u['username']}" if u["username"] else f"User {user_id}")
    dur_days = effective_days
    lic_res = await license_api.create_firebase_license(
        client_name=client_label,
        duration_days=dur_days,
        bound_hwid="",
        note=f"TG:{user_id} | {order_prod_name}",
    )
    if not lic_res.get("ok"):
        # Refund user if Firebase failed
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE users SET balance = balance + ?, total_spent = total_spent - ? WHERE user_id = ?",
                (final_price, final_price, user_id),
            )
            await db.commit()
        return {"ok": False, "error": f"License generation failed (balance refunded): {lic_res.get('error')}"}

    delivered = (
        f"🔑 License Key: {lic_res['license_key']}\n"
        f"⏳ Validity: {lic_res['expires_at']}\n"
        f"🔒 Device Lock: 1 Device (Auto-locks on 1st run)"
    )
    if product.get("delivery_content"):
        delivered += f"\nℹ️ {product['delivery_content']}"

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO orders (user_id, product_id, product_name, original_price, discount_applied, final_price, delivered_content, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'completed')""",
            (
                user_id,
                product_id,
                order_prod_name,
                pricing["original_price"],
                pricing["total_discount_pct"],
                final_price,
                delivered,
            ),
        )
        order_id = cur.lastrowid
        await db.commit()

    return {
        "ok": True,
        "order_id": order_id,
        "product": product,
        "pricing": pricing,
        "delivered_content": delivered,
        "status": "completed",
        "license_info": lic_res,
    }


async def get_user_orders(user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_order_by_id(order_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM orders WHERE id = ? AND user_id = ?",
            (order_id, user_id),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_top_buyers_leaderboard(limit: int = 15) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT u.user_id, u.total_spent, COUNT(o.id) AS order_count
               FROM users u
               LEFT JOIN orders o ON o.user_id = u.user_id AND o.status != 'cancelled'
               WHERE u.total_spent > 0
               GROUP BY u.user_id
               ORDER BY u.total_spent DESC
               LIMIT ?""",
            (limit,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


# ---------------- DEPOSITS ----------------
async def is_trx_used(trx_id: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id FROM deposits WHERE LOWER(trx_id) = LOWER(?)", (trx_id.strip(),)
        ) as cur:
            return (await cur.fetchone()) is not None


async def create_deposit(
    user_id: int,
    method: str,
    amount: float,
    trx_id: str,
    sender_info: str = "",
    crypto_amount: float = 0.0,
    status: str = "pending",
) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO deposits (user_id, method, amount, crypto_amount, trx_id, sender_info, status)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, method, amount, crypto_amount, trx_id.strip(), sender_info, status),
        )
        await db.commit()
        return cur.lastrowid


async def get_deposit(deposit_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM deposits WHERE id = ?", (deposit_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_pending_deposits() -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM deposits WHERE status = 'pending' ORDER BY id ASC"
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def approve_deposit(deposit_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute("SELECT * FROM deposits WHERE id = ?", (deposit_id,)) as cur:
                dep = await cur.fetchone()
            if not dep or dep["status"] != "pending":
                await db.rollback()
                return None

            await db.execute(
                "UPDATE deposits SET status = 'approved', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (deposit_id,),
            )
            await db.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (dep["amount"], dep["user_id"]),
            )
            await db.commit()
            result = dict(dep)
            result["status"] = "approved"
            return result
        except Exception:
            await db.rollback()
            return None


async def reject_deposit(deposit_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM deposits WHERE id = ?", (deposit_id,)) as cur:
            dep = await cur.fetchone()
        if not dep or dep["status"] != "pending":
            return None
        await db.execute(
            "UPDATE deposits SET status = 'rejected', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (deposit_id,),
        )
        await db.commit()
        result = dict(dep)
        result["status"] = "rejected"
        return result


async def get_user_deposits(user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM deposits WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_user_license_orders(user_id: int, limit: int = 15) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT o.* FROM orders o
               JOIN products p ON o.product_id = p.id
               WHERE o.user_id = ? AND p.delivery_type = 'license'
               ORDER BY o.id DESC LIMIT ?""",
            (user_id, limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_pending_orders(limit: int = 15) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM orders WHERE status = 'pending' ORDER BY id ASC LIMIT ?",
            (limit,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def deliver_manual_order(order_id: int, delivered_content: str) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)) as cur:
            order = await cur.fetchone()
        if not order or order["status"] != "pending":
            return None
        await db.execute(
            "UPDATE orders SET status = 'completed', delivered_content = ? WHERE id = ?",
            (delivered_content, order_id),
        )
        await db.commit()
        res = dict(order)
        res["status"] = "completed"
        res["delivered_content"] = delivered_content
        return res


async def cancel_refund_order(order_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        try:
            async with db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)) as cur:
                order = await cur.fetchone()
            if not order or order["status"] != "pending":
                await db.rollback()
                return None
            await db.execute(
                "UPDATE orders SET status = 'cancelled', delivered_content = 'Cancelled & Refunded by Admin' WHERE id = ?",
                (order_id,),
            )
            await db.execute(
                "UPDATE users SET balance = balance + ?, total_spent = MAX(0, total_spent - ?) WHERE user_id = ?",
                (order["final_price"], order["final_price"], order["user_id"]),
            )
            await db.commit()
            res = dict(order)
            res["status"] = "cancelled"
            return res
        except Exception:
            await db.rollback()
            return None


# ---------------- STATS ----------------
async def get_bot_stats() -> Dict[str, Any]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as c:
            total_users = (await c.fetchone())[0]
        async with db.execute("SELECT COUNT(*), COALESCE(SUM(final_price), 0) FROM orders") as c:
            row = await c.fetchone()
            total_orders, total_sales = row[0], row[1]
        async with db.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM deposits WHERE status = 'approved'"
        ) as c:
            row = await c.fetchone()
            total_deposits, total_deposit_amount = row[0], row[1]
        async with db.execute(
            "SELECT COUNT(*) FROM deposits WHERE status = 'pending'"
        ) as c:
            pending_deposits = (await c.fetchone())[0]
        return {
            "total_users": total_users,
            "total_orders": total_orders,
            "total_sales": total_sales,
            "total_deposits": total_deposits,
            "total_deposit_amount": total_deposit_amount,
            "pending_deposits": pending_deposits,
        }
