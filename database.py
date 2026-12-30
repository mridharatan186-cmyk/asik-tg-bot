import os
from typing import Optional, List, Dict, Any
import aiosqlite
import config
from config import BINANCE_API_KEY, BINANCE_API_SECRET
import db_driver as drv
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
_SETTINGS_CACHE: Optional[Dict[str, str]] = None


async def init_db():
    if drv.is_postgres():
        await drv.init_pool()
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                balance DOUBLE PRECISION DEFAULT 0.0,
                total_spent DOUBLE PRECISION DEFAULT 0.0,
                referred_by BIGINT DEFAULT NULL,
                referral_earnings DOUBLE PRECISION DEFAULT 0.0,
                active_promo TEXT DEFAULT '',
                is_banned INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            await drv.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS active_promo TEXT DEFAULT ''")
        except Exception:
            pass
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS coupons (
                code TEXT PRIMARY KEY,
                discount_percent DOUBLE PRECISION NOT NULL,
                max_uses INTEGER DEFAULT 0,
                used_count INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT DEFAULT ''
            )
        """)
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                name TEXT PRIMARY KEY
            )
        """)
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                price DOUBLE PRECISION NOT NULL,
                discount_percent DOUBLE PRECISION DEFAULT 0.0,
                delivery_type TEXT DEFAULT 'manual',
                delivery_content TEXT DEFAULT '',
                delivery_file_id TEXT DEFAULT '',
                category TEXT DEFAULT 'General',
                duration_days INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS stock_items (
                id SERIAL PRIMARY KEY,
                product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                is_sold INTEGER DEFAULT 0,
                sold_to BIGINT DEFAULT NULL,
                sold_at TIMESTAMP DEFAULT NULL
            )
        """)
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS product_plans (
                id SERIAL PRIMARY KEY,
                product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                label TEXT NOT NULL,
                duration_days INTEGER DEFAULT 0,
                price DOUBLE PRECISION NOT NULL
            )
        """)
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS deposits (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                method TEXT NOT NULL,
                amount DOUBLE PRECISION NOT NULL,
                crypto_amount DOUBLE PRECISION DEFAULT 0.0,
                trx_id TEXT UNIQUE,
                sender_info TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT NULL
            )
        """)
        await drv.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                original_price DOUBLE PRECISION NOT NULL,
                discount_applied DOUBLE PRECISION DEFAULT 0.0,
                final_price DOUBLE PRECISION NOT NULL,
                delivered_content TEXT DEFAULT '',
                status TEXT DEFAULT 'completed',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for k, v in DEFAULT_SETTINGS.items():
            await drv.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT DO NOTHING",
                (k, v),
            )
        for idx_sql in (
            "CREATE INDEX IF NOT EXISTS idx_users_ref ON users(referred_by)",
            "CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)",
            "CREATE INDEX IF NOT EXISTS idx_deposits_user ON deposits(user_id)",
            "CREATE INDEX IF NOT EXISTS idx_deposits_status ON deposits(status)",
            "CREATE INDEX IF NOT EXISTS idx_stock_prod_sold ON stock_items(product_id, is_sold)",
            "CREATE INDEX IF NOT EXISTS idx_plans_prod ON product_plans(product_id)",
        ):
            await drv.execute(idx_sql)
        await drv.execute(
            "INSERT INTO categories (name) SELECT DISTINCT COALESCE(NULLIF(TRIM(category), ''), 'General') FROM products ON CONFLICT DO NOTHING"
        )
    else:
        db_dir = os.path.dirname(os.path.abspath(config.DB_PATH))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        async with aiosqlite.connect(config.DB_PATH) as db:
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
                    active_promo TEXT DEFAULT '',
                    is_banned INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            try:
                await db.execute("ALTER TABLE users ADD COLUMN active_promo TEXT DEFAULT ''")
            except Exception:
                pass
            await db.execute("""
                CREATE TABLE IF NOT EXISTS coupons (
                    code TEXT PRIMARY KEY,
                    discount_percent REAL NOT NULL,
                    max_uses INTEGER DEFAULT 0,
                    used_count INTEGER DEFAULT 0,
                    is_active INTEGER DEFAULT 1,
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
async def get_all_settings() -> Dict[str, str]:
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is not None:
        return dict(_SETTINGS_CACHE)
    rows = await drv.fetchall("SELECT key, value FROM settings")
    _SETTINGS_CACHE = {r["key"]: r["value"] for r in rows}
    return dict(_SETTINGS_CACHE)


async def get_setting(key: str, default: str = "") -> str:
    s = await get_all_settings()
    return s.get(key, default)


async def set_setting(key: str, value: str):
    global _SETTINGS_CACHE
    await drv.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )
    if _SETTINGS_CACHE is not None:
        _SETTINGS_CACHE[key] = str(value)


async def refresh_extra_admins():
    global EXTRA_ADMIN_SET
    raw = await get_setting("extra_admin_ids", "")
    EXTRA_ADMIN_SET = {int(x.strip()) for x in raw.split(",") if x.strip().isdigit()}


async def get_all_admin_ids() -> List[int]:
    await refresh_extra_admins()
    combined = list(config.ADMIN_IDS)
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
    existing = await drv.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))
    if existing:
        await drv.execute(
            "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
            (username or "", full_name or "", user_id),
        )
        return (await drv.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))) or existing

    valid_ref = None
    if referred_by and referred_by != user_id:
        ref_row = await drv.fetchone("SELECT user_id FROM users WHERE user_id = ?", (referred_by,))
        if ref_row:
            valid_ref = referred_by

    await drv.execute(
        "INSERT INTO users (user_id, username, full_name, referred_by) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (user_id, username or "", full_name or "", valid_ref),
    )
    return (await drv.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))) or {
        "user_id": user_id,
        "username": username or "",
        "full_name": full_name or "",
        "balance": 0.0,
        "total_spent": 0.0,
        "referred_by": valid_ref,
        "referral_earnings": 0.0,
        "is_banned": 0,
    }


async def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    return await drv.fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))


async def update_balance(user_id: int, delta: float):
    await drv.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (delta, user_id))


async def set_user_ban(user_id: int, banned: bool):
    await drv.execute(
        "UPDATE users SET is_banned = ? WHERE user_id = ?",
        (1 if banned else 0, user_id),
    )


async def get_referral_count(user_id: int) -> int:
    return int(await drv.fetchval("SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,)) or 0)


async def get_user_orders_count(user_id: int) -> int:
    return int(await drv.fetchval("SELECT COUNT(*) FROM orders WHERE user_id = ?", (user_id,)) or 0)


async def get_all_user_ids() -> List[int]:
    rows = await drv.fetchall("SELECT user_id FROM users WHERE is_banned = 0")
    return [r["user_id"] for r in rows]


async def get_users_paginated(offset: int = 0, limit: int = 10) -> tuple[List[Dict[str, Any]], int]:
    total = int(await drv.fetchval("SELECT COUNT(*) FROM users") or 0)
    rows = await drv.fetchall(
        "SELECT * FROM users ORDER BY total_spent DESC, created_at DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    return rows, total


async def search_users(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    q = query.strip().lstrip("@")
    if q.isdigit():
        return await drv.fetchall(
            "SELECT * FROM users WHERE user_id = ? OR LOWER(username) LIKE LOWER(?) LIMIT ?",
            (int(q), f"%{q}%", limit),
        )
    return await drv.fetchall(
        "SELECT * FROM users WHERE LOWER(username) LIKE LOWER(?) OR LOWER(full_name) LIKE LOWER(?) ORDER BY total_spent DESC LIMIT ?",
        (f"%{q}%", f"%{q}%", limit),
    )


async def get_user_deposits_total(user_id: int) -> tuple[int, float]:
    row = await drv.fetchone(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS tot FROM deposits WHERE user_id = ? AND status = 'approved'",
        (user_id,),
    )
    return (int(row["cnt"]), float(row["tot"])) if row else (0, 0.0)


async def credit_referral_commission(
    buyer_id: int, purchase_or_deposit_amount: float, event_type: str = "both"
) -> Optional[Dict[str, Any]]:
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

    await drv.execute(
        "UPDATE users SET balance = balance + ?, referral_earnings = referral_earnings + ? WHERE user_id = ?",
        (commission, commission, referrer_id),
    )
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
    return await drv.insert_returning_id(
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


async def get_categories() -> List[str]:
    rows = await drv.fetchall(
        "SELECT DISTINCT COALESCE(NULLIF(TRIM(category), ''), 'General') AS cat FROM products WHERE is_active = 1 ORDER BY cat ASC"
    )
    return [r["cat"] for r in rows]


async def get_all_categories() -> List[str]:
    rows1 = await drv.fetchall("SELECT name FROM categories ORDER BY name ASC")
    cats = [r["name"] for r in rows1]
    rows2 = await drv.fetchall(
        "SELECT DISTINCT COALESCE(NULLIF(TRIM(category), ''), 'General') AS cat FROM products"
    )
    for r in rows2:
        if r["cat"] not in cats:
            cats.append(r["cat"])
    return sorted(cats)


async def add_category(name: str):
    clean = name.strip()
    if not clean:
        return
    await drv.execute("INSERT INTO categories (name) VALUES (?) ON CONFLICT DO NOTHING", (clean,))


async def rename_category(old_name: str, new_name: str):
    clean_new = new_name.strip()
    if not clean_new or clean_new == old_name:
        return
    await drv.execute("INSERT INTO categories (name) VALUES (?) ON CONFLICT DO NOTHING", (clean_new,))
    await drv.execute("UPDATE products SET category = ? WHERE COALESCE(NULLIF(TRIM(category), ''), 'General') = ?", (clean_new, old_name))
    await drv.execute("DELETE FROM categories WHERE name = ?", (old_name,))


async def delete_category_force(name: str):
    await drv.execute("DELETE FROM products WHERE COALESCE(NULLIF(TRIM(category), ''), 'General') = ?", (name,))
    await drv.execute("DELETE FROM categories WHERE name = ?", (name,))


async def delete_category(name: str) -> tuple[bool, int]:
    cnt = int(
        await drv.fetchval(
            "SELECT COUNT(*) FROM products WHERE COALESCE(NULLIF(TRIM(category), ''), 'General') = ?",
            (name,),
        )
        or 0
    )
    if cnt > 0:
        return False, cnt
    await drv.execute("DELETE FROM categories WHERE name = ?", (name,))
    return True, 0


async def get_products(active_only: bool = True, category: Optional[str] = None) -> List[Dict[str, Any]]:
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
    return await drv.fetchall(query, tuple(params))


async def get_product(product_id: int) -> Optional[Dict[str, Any]]:
    return await drv.fetchone("SELECT * FROM products WHERE id = ?", (product_id,))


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
    await drv.execute(f"UPDATE products SET {field} = ? WHERE id = ?", (value, product_id))


async def delete_product(product_id: int):
    await drv.execute("DELETE FROM products WHERE id = ?", (product_id,))


async def add_stock_items(product_id: int, items: List[str]) -> int:
    clean_items = [i.strip() for i in items if i.strip()]
    if not clean_items:
        return 0
    await drv.executemany(
        "INSERT INTO stock_items (product_id, content) VALUES (?, ?)",
        [(product_id, item) for item in clean_items],
    )
    return len(clean_items)


async def get_available_stock_count(product_id: int) -> int:
    return int(
        await drv.fetchval(
            "SELECT COUNT(*) FROM stock_items WHERE product_id = ? AND is_sold = 0",
            (product_id,),
        )
        or 0
    )


async def add_product_plan(product_id: int, label: str, duration_days: int, price: float) -> int:
    return await drv.insert_returning_id(
        "INSERT INTO product_plans (product_id, label, duration_days, price) VALUES (?, ?, ?, ?)",
        (product_id, label.strip(), int(duration_days), float(price)),
    )


async def get_product_plans(product_id: int) -> List[Dict[str, Any]]:
    return await drv.fetchall(
        "SELECT * FROM product_plans WHERE product_id = ? ORDER BY id ASC",
        (product_id,),
    )


async def get_product_plan(plan_id: int) -> Optional[Dict[str, Any]]:
    return await drv.fetchone("SELECT * FROM product_plans WHERE id = ?", (plan_id,))


async def delete_product_plan(plan_id: int):
    await drv.execute("DELETE FROM product_plans WHERE id = ?", (plan_id,))


# ---------------- COUPONS / PROMO CODES ----------------
async def create_coupon(code: str, discount_percent: float, max_uses: int = 0):
    clean = code.strip().upper()
    await drv.execute(
        "INSERT INTO coupons (code, discount_percent, max_uses, used_count, is_active) "
        "VALUES (?, ?, ?, 0, 1) ON CONFLICT(code) DO UPDATE SET discount_percent = excluded.discount_percent, max_uses = excluded.max_uses, is_active = 1",
        (clean, float(discount_percent), int(max_uses)),
    )


async def get_coupons() -> List[Dict[str, Any]]:
    return await drv.fetchall("SELECT * FROM coupons ORDER BY created_at DESC")


async def get_coupon(code: str) -> Optional[Dict[str, Any]]:
    clean = (code or "").strip().upper()
    if not clean:
        return None
    return await drv.fetchone("SELECT * FROM coupons WHERE UPPER(code) = ?", (clean,))


async def delete_coupon(code: str):
    await drv.execute("DELETE FROM coupons WHERE UPPER(code) = ?", (code.strip().upper(),))


async def set_user_promo(user_id: int, code: str):
    await drv.execute(
        "UPDATE users SET active_promo = ? WHERE user_id = ?",
        (code.strip().upper(), user_id),
    )


async def get_valid_user_promo(user_id: int) -> Optional[Dict[str, Any]]:
    u = await get_user(user_id)
    if not u or not u.get("active_promo"):
        return None
    c = await get_coupon(u["active_promo"])
    if not c or not c["is_active"]:
        return None
    if c["max_uses"] > 0 and c["used_count"] >= c["max_uses"]:
        return None
    return c


async def calculate_effective_price(
    product: Dict[str, Any],
    override_price: Optional[float] = None,
    promo_discount: float = 0.0,
) -> Dict[str, float]:
    orig = float(override_price if override_price is not None else product["price"])
    prod_disc = float(product.get("discount_percent") or 0.0)
    try:
        glob_disc = float(await get_setting("global_discount", "0"))
    except ValueError:
        glob_disc = 0.0

    total_disc_pct = min(95.0, max(0.0, prod_disc) + max(0.0, glob_disc) + max(0.0, promo_discount))
    final_price = round(orig * (1.0 - total_disc_pct / 100.0), 2)
    return {
        "original_price": orig,
        "product_discount": prod_disc,
        "global_discount": glob_disc,
        "promo_discount": promo_discount,
        "total_discount_pct": total_disc_pct,
        "final_price": final_price,
    }


async def purchase_product(
    user_id: int, product_id: int, plan_id: Optional[int] = None
) -> Dict[str, Any]:
    product = await get_product(product_id)
    if not product or not product["is_active"]:
        return {"ok": False, "error": "Product is not available."}

    plan = None
    if plan_id is not None:
        plan = await get_product_plan(plan_id)
        if not plan or plan["product_id"] != product_id:
            return {"ok": False, "error": "Selected plan is not available."}

    promo = await get_valid_user_promo(user_id)
    promo_pct = float(promo["discount_percent"]) if promo else 0.0
    promo_code = promo["code"] if promo else ""

    override_price = float(plan["price"]) if plan else None
    pricing = await calculate_effective_price(
        product, override_price=override_price, promo_discount=promo_pct
    )
    final_price = pricing["final_price"]
    order_prod_name = f"{product['name']} ({plan['label']})" if plan else product["name"]
    effective_days = int(plan["duration_days"]) if plan else int(product.get("duration_days") or 0)

    try:
        async with drv.transaction() as tx:
            for_upd = " FOR UPDATE" if tx.pg else ""
            u = await tx.fetchone(
                f"SELECT balance, is_banned, username, full_name FROM users WHERE user_id = ?{for_upd}",
                (user_id,),
            )
            if not u:
                return {"ok": False, "error": "User not found."}
            if u["is_banned"]:
                return {"ok": False, "error": "Your account is banned."}
            if float(u["balance"]) < final_price:
                return {
                    "ok": False,
                    "error": f"Insufficient balance. Need {final_price:.2f}, you have {float(u['balance']):.2f}.",
                }

            if promo_code:
                await tx.execute(
                    "UPDATE coupons SET used_count = used_count + 1 WHERE code = ?",
                    (promo_code,),
                )
                await tx.execute(
                    "UPDATE users SET active_promo = '' WHERE user_id = ?",
                    (user_id,),
                )

            delivered = ""
            status = "completed"
            if product["delivery_type"] == "auto":
                stock = await tx.fetchone(
                    f"SELECT id, content FROM stock_items WHERE product_id = ? AND is_sold = 0 ORDER BY id ASC LIMIT 1{for_upd}",
                    (product_id,),
                )
                if not stock:
                    return {"ok": False, "error": "Out of stock! Please check back later."}
                delivered = stock["content"]
                await tx.execute(
                    "UPDATE stock_items SET is_sold = 1, sold_to = ?, sold_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (user_id, stock["id"]),
                )
            elif product["delivery_type"] == "instant":
                delivered = product.get("delivery_content") or "Thank you for your purchase!"
            elif product["delivery_type"] == "license":
                await tx.execute(
                    "UPDATE users SET balance = balance - ?, total_spent = total_spent + ? WHERE user_id = ?",
                    (final_price, final_price, user_id),
                )
            else:
                delivered = product.get("delivery_content") or "Order received. Admin will deliver shortly."
                status = "pending"

            if product["delivery_type"] != "license":
                await tx.execute(
                    "UPDATE users SET balance = balance - ?, total_spent = total_spent + ? WHERE user_id = ?",
                    (final_price, final_price, user_id),
                )
                order_id = await tx.insert_returning_id(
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
                return {
                    "ok": True,
                    "order_id": order_id,
                    "product": product,
                    "pricing": pricing,
                    "delivered_content": delivered,
                    "status": status,
                }
    except Exception as e:
        return {"ok": False, "error": f"Transaction failed: {e}"}

    # Handle Firebase License generation outside DB write lock
    client_label = u["full_name"] or (f"@{u['username']}" if u["username"] else f"User {user_id}")
    lic_res = await license_api.create_firebase_license(
        client_name=client_label,
        duration_days=effective_days,
        bound_hwid="",
        note=f"TG:{user_id} | {order_prod_name}",
    )
    if not lic_res.get("ok"):
        await drv.execute(
            "UPDATE users SET balance = balance + ?, total_spent = total_spent - ? WHERE user_id = ?",
            (final_price, final_price, user_id),
        )
        return {"ok": False, "error": f"License generation failed (balance refunded): {lic_res.get('error')}"}

    delivered = (
        f"🔑 License Key: {lic_res['license_key']}\n"
        f"⏳ Validity: {lic_res['expires_at']}\n"
        f"🔒 Device Lock: 1 Device (Auto-locks on 1st run)"
    )
    if product.get("delivery_content"):
        delivered += f"\nℹ️ {product['delivery_content']}"

    order_id = await drv.insert_returning_id(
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
    return await drv.fetchall(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    )


async def get_order_by_id(order_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    return await drv.fetchone(
        "SELECT * FROM orders WHERE id = ? AND user_id = ?",
        (order_id, user_id),
    )


async def get_top_buyers_leaderboard(limit: int = 15) -> List[Dict[str, Any]]:
    return await drv.fetchall(
        """SELECT u.user_id, u.total_spent, COUNT(o.id) AS order_count
           FROM users u
           LEFT JOIN orders o ON o.user_id = u.user_id AND o.status != 'cancelled'
           WHERE u.total_spent > 0
           GROUP BY u.user_id, u.total_spent
           ORDER BY u.total_spent DESC
           LIMIT ?""",
        (limit,),
    )


# ---------------- DEPOSITS ----------------
async def is_trx_used(trx_id: str) -> bool:
    row = await drv.fetchone(
        "SELECT id FROM deposits WHERE LOWER(trx_id) = LOWER(?)",
        (trx_id.strip(),),
    )
    return row is not None


async def create_deposit(
    user_id: int,
    method: str,
    amount: float,
    trx_id: str,
    sender_info: str = "",
    crypto_amount: float = 0.0,
    status: str = "pending",
) -> int:
    return await drv.insert_returning_id(
        """INSERT INTO deposits (user_id, method, amount, crypto_amount, trx_id, sender_info, status)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (user_id, method, amount, crypto_amount, trx_id.strip(), sender_info, status),
    )


async def get_deposit(deposit_id: int) -> Optional[Dict[str, Any]]:
    return await drv.fetchone("SELECT * FROM deposits WHERE id = ?", (deposit_id,))


async def get_pending_deposits() -> List[Dict[str, Any]]:
    return await drv.fetchall("SELECT * FROM deposits WHERE status = 'pending' ORDER BY id ASC")


async def approve_deposit(deposit_id: int) -> Optional[Dict[str, Any]]:
    try:
        async with drv.transaction() as tx:
            for_upd = " FOR UPDATE" if tx.pg else ""
            dep = await tx.fetchone(f"SELECT * FROM deposits WHERE id = ?{for_upd}", (deposit_id,))
            if not dep or dep["status"] != "pending":
                return None
            await tx.execute(
                "UPDATE deposits SET status = 'approved', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (deposit_id,),
            )
            await tx.execute(
                "UPDATE users SET balance = balance + ? WHERE user_id = ?",
                (dep["amount"], dep["user_id"]),
            )
            result = dict(dep)
            result["status"] = "approved"
            return result
    except Exception:
        return None


async def reject_deposit(deposit_id: int) -> Optional[Dict[str, Any]]:
    dep = await drv.fetchone("SELECT * FROM deposits WHERE id = ?", (deposit_id,))
    if not dep or dep["status"] != "pending":
        return None
    await drv.execute(
        "UPDATE deposits SET status = 'rejected', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (deposit_id,),
    )
    result = dict(dep)
    result["status"] = "rejected"
    return result


async def get_user_deposits(user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    return await drv.fetchall(
        "SELECT * FROM deposits WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    )


async def get_user_license_orders(user_id: int, limit: int = 15) -> List[Dict[str, Any]]:
    return await drv.fetchall(
        """SELECT o.* FROM orders o
           JOIN products p ON o.product_id = p.id
           WHERE o.user_id = ? AND p.delivery_type = 'license'
           ORDER BY o.id DESC LIMIT ?""",
        (user_id, limit),
    )


async def get_pending_orders(limit: int = 15) -> List[Dict[str, Any]]:
    return await drv.fetchall(
        "SELECT * FROM orders WHERE status = 'pending' ORDER BY id ASC LIMIT ?",
        (limit,),
    )


async def deliver_manual_order(order_id: int, delivered_content: str) -> Optional[Dict[str, Any]]:
    order = await drv.fetchone("SELECT * FROM orders WHERE id = ?", (order_id,))
    if not order or order["status"] != "pending":
        return None
    await drv.execute(
        "UPDATE orders SET status = 'completed', delivered_content = ? WHERE id = ?",
        (delivered_content, order_id),
    )
    res = dict(order)
    res["status"] = "completed"
    res["delivered_content"] = delivered_content
    return res


async def cancel_refund_order(order_id: int) -> Optional[Dict[str, Any]]:
    try:
        async with drv.transaction() as tx:
            for_upd = " FOR UPDATE" if tx.pg else ""
            order = await tx.fetchone(f"SELECT * FROM orders WHERE id = ?{for_upd}", (order_id,))
            if not order or order["status"] != "pending":
                return None
            await tx.execute(
                "UPDATE orders SET status = 'cancelled', delivered_content = 'Cancelled & Refunded by Admin' WHERE id = ?",
                (order_id,),
            )
            await tx.execute(
                "UPDATE users SET balance = balance + ?, total_spent = CASE WHEN total_spent >= ? THEN total_spent - ? ELSE 0 END WHERE user_id = ?",
                (order["final_price"], order["final_price"], order["final_price"], order["user_id"]),
            )
            res = dict(order)
            res["status"] = "cancelled"
            return res
    except Exception:
        return None


# ---------------- STATS ----------------
async def get_bot_stats() -> Dict[str, Any]:
    total_users = int(await drv.fetchval("SELECT COUNT(*) FROM users") or 0)
    ord_row = await drv.fetchone("SELECT COUNT(*) AS cnt, COALESCE(SUM(final_price), 0) AS tot FROM orders")
    dep_row = await drv.fetchone("SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS tot FROM deposits WHERE status = 'approved'")
    pending_deposits = int(await drv.fetchval("SELECT COUNT(*) FROM deposits WHERE status = 'pending'") or 0)
    return {
        "total_users": total_users,
        "total_orders": int(ord_row["cnt"]) if ord_row else 0,
        "total_sales": float(ord_row["tot"]) if ord_row else 0.0,
        "total_deposits": int(dep_row["cnt"]) if dep_row else 0,
        "total_deposit_amount": float(dep_row["tot"]) if dep_row else 0.0,
        "pending_deposits": pending_deposits,
    }


async def export_all_data() -> Dict[str, Any]:
    return {
        "users": await drv.fetchall("SELECT * FROM users ORDER BY created_at DESC"),
        "categories": await drv.fetchall("SELECT * FROM categories ORDER BY name ASC"),
        "products": await drv.fetchall("SELECT * FROM products ORDER BY id ASC"),
        "product_plans": await drv.fetchall("SELECT * FROM product_plans ORDER BY id ASC"),
        "orders": await drv.fetchall("SELECT * FROM orders ORDER BY id DESC"),
        "deposits": await drv.fetchall("SELECT * FROM deposits ORDER BY id DESC"),
        "coupons": await drv.fetchall("SELECT * FROM coupons ORDER BY created_at DESC"),
        "settings": await drv.fetchall("SELECT * FROM settings ORDER BY key ASC"),
    }
