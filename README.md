# Telegram Shop & Auto-Payment Bot

A full-featured Telegram bot built with Python (`aiogram 3`, `aiosqlite`, `aiohttp`) supporting:

- **Profile**: Balance, Total Spent, Order count, Referral link, Referral count & earnings.
- **Add Money**:
  - **Binance Auto Payment**: Automatically verifies Binance Pay Order ID / Transaction ID or Spot Deposit TxID via Binance API (`BINANCE_API_KEY` & `BINANCE_API_SECRET`) and credits balance using the configurable USDT exchange rate.
  - **bKash & Nagad (Manual Confirm)**: Users submit Amount & TrxID; Admins receive instant notification with **Approve / Reject** buttons.
- **Products & Discount System**:
  - Supports **Auto-delivery** (unique stock lines), **Instant** (fixed text/link), and **Manual** delivery.
  - Per-product Discount % + Global Sale Discount % (shown with original & discounted price).
- **Force Join**: Configurable required channel with **Join** & **Check / Joined** verification.
- **Referral Commission**: Editable percentage in Admin Panel, credited on deposits & purchases.
- **Support & Main Channel Links**: Configurable directly from Admin Panel.
- **Full Admin Panel** (`/admin` or `⚙️ Admin Panel`): Manage products, stock, discounts, referral commission, payment numbers/API, pending deposits, force join, links, user balances/bans, broadcast, and stats.

## Setup

1. Copy `.env.example` to `.env` and fill in your credentials:
   - `BOT_TOKEN` from `@BotFather`
   - `ADMIN_IDS` (your numeric Telegram User ID from `@userinfobot`)
   - `BINANCE_API_KEY` and `BINANCE_API_SECRET` (Enable **Read** permission on Binance API; you can also set/update them inside the Admin Panel)
2. Install dependencies:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Run the bot:
   ```powershell
   python bot.py
   ```
