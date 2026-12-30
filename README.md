# TOOLS BD — Telegram Shop & License Bot

Professional Telegram Shop & 1-Device License Automation Bot built with `aiogram 3`, supporting **Neon PostgreSQL** (`DATABASE_URL`) and **SQLite** (`bot_database.db`).

## Folder Structure
- `bot.py` — Main bot entry point + Render HTTP health server
- `config.py` — Environment variables loader (`.env`)
- `database.py` & `db_driver.py` — Dual PostgreSQL / SQLite database layer
- `binance_api.py` — Binance Pay & Deposit auto-verification client
- `license_api.py` — Firebase Firestore 1-Device License generator & controller
- `keyboards.py` — Colored Reply & Inline keyboards
- `middlewares.py` — Anti-flood / rate-limit protection
- `utils.py` — Admin check, currency formatting, cached Force Join verification
- `handlers/` — Bot handlers (`start.py`, `wallet.py`, `shop.py`, `admin.py`)
- `assets/` — Brand logos (`tools_bd_logo.jpg`, `payment_banner.jpg`, `bkash_logo.jpg`, `nagad_logo.jpg`, `binance_logo.jpg`), `animations/`, and `archive/`
- `scripts/` — Utility scripts (`upload_animated_emojis.py`)
- `Dockerfile` & `render.yaml` — Cloud deployment configuration
- `start_bot.bat` — Windows 1-click local launcher
