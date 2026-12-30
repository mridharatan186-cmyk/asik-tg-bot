import asyncio
import os
from aiogram import Bot
from aiogram.types import InputSticker, FSInputFile
import config
import database as db

ITEMS = [
    ("01_buy_products_cart.tgs", "🛒", "menu_buy_emoji_id"),
    ("02_add_money_wallet.tgs", "💳", "menu_add_emoji_id"),
    ("03_my_licenses_key_shield.tgs", "🔑", "menu_lic_emoji_id"),
    ("04_profile_user.tgs", "👤", "menu_prof_emoji_id"),
    ("05_my_orders_package.tgs", "📦", "menu_ord_emoji_id"),
    ("06_refer_earn_gift.tgs", "🎁", "menu_ref_emoji_id"),
    ("07_leaderboard_trophy.tgs", "🏆", "menu_lead_emoji_id"),
    ("08_main_channel_megaphone.tgs", "📢", "menu_chan_emoji_id"),
    ("09_support_headset.tgs", "🆘", "menu_supp_emoji_id"),
    ("10_admin_panel_gear.tgs", "⚙️", "menu_adm_emoji_id"),
    ("11_payment_rocket.tgs", "🚀", "rocket_emoji_id"),
    ("12_payment_bkash.tgs", "🩷", "bkash_emoji_id"),
    ("13_payment_nagad.tgs", "🟠", "nagad_emoji_id"),
    ("14_payment_binance.tgs", "🟡", "binance_emoji_id"),
    ("15_shop_category.tgs", "📁", "cat_emoji_id"),
    ("16_shop_product_cart.tgs", "🛍", "cart_emoji_id"),
    ("17_shop_buy_now.tgs", "✅", "buy_now_emoji_id"),
    ("18_shop_back.tgs", "🔙", "back_emoji_id"),
]


async def main():
    tgs_dir = os.path.join("assets", "animations", "tg_bot_emojis", "tgs")
    bot = Bot(token=config.BOT_TOKEN)
    me = await bot.get_me()
    set_name = f"toolsbd_icons_v2_by_{me.username}"

    try:
        await bot.create_new_sticker_set(
            user_id=config.ADMIN_IDS[0],
            name=set_name,
            title="TOOLS BD Animated Icons",
            stickers=[
                InputSticker(
                    sticker=FSInputFile(os.path.join(tgs_dir, fn)),
                    format="animated",
                    emoji_list=[em],
                )
                for fn, em, _ in ITEMS
            ],
            sticker_type="custom_emoji",
        )
        print("Created sticker set:", set_name)
    except Exception as e:
        print("Create note:", e)

    st = await bot.get_sticker_set(set_name)
    ids = [s.custom_emoji_id for s in st.stickers]
    await db.init_db()
    for idx, (_, _, key) in enumerate(ITEMS):
        if idx < len(ids):
            await db.set_setting(key, ids[idx])
    await bot.session.close()
    print(f"Saved {len(ids)} animated emoji IDs to DB!")


if __name__ == "__main__":
    asyncio.run(main())
