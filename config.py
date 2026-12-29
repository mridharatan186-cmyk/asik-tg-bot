import os
from dotenv import load_dotenv

load_dotenv()

BOT_NAME = os.getenv("BOT_NAME", "TOOLS BD")
LOGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "tools_bd_logo.jpg")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = [
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
]
BINANCE_API_KEY = os.getenv("BINANCE_API_KEY", "")
BINANCE_API_SECRET = os.getenv("BINANCE_API_SECRET", "")
CURRENCY = os.getenv("CURRENCY", "BDT")
DB_PATH = os.getenv("DB_PATH", "bot_database.db")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# Firebase License Auth Config (loaded from .env)
FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "")
FIREBASE_API_KEY = os.getenv("FIREBASE_API_KEY", "")
LICENSE_SIGN_SECRET = os.getenv("LICENSE_SIGN_SECRET", "")
