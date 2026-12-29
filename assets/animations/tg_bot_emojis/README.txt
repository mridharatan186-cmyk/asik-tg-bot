Telegram Bot Animated Emoji Pack (Lottie .json + Telegram .tgs)
================================================================

Folder Structure:
- json/        -> 18 pure-vector Lottie JSON files (512x512, 60fps, <= 3.0s, zero raster images)
- tgs/         -> 18 ready-to-upload Telegram .tgs files (gzipped Lottie JSON, all < 10 KB)
- extras/      -> 5 extra alternate icons (Crown, Gold Coin, Flying Cash, Diamond Gem, Checkmark)
- preview.html -> Open in any browser to view all 23 animations playing live

Main Menu (10 Buttons):
01. BUY PRODUCTS   -> 01_buy_products_cart (.json / .tgs)
02. Add Money      -> 02_add_money_wallet (.json / .tgs)
03. My Licenses    -> 03_my_licenses_key_shield (.json / .tgs)
04. Profile        -> 04_profile_user (.json / .tgs)
05. My Orders      -> 05_my_orders_package (.json / .tgs)
06. Refer & Earn   -> 06_refer_earn_gift (.json / .tgs)
07. Leaderboard    -> 07_leaderboard_trophy (.json / .tgs)
08. Main Channel   -> 08_main_channel_megaphone (.json / .tgs)
09. Support        -> 09_support_headset (.json / .tgs)
10. Admin Panel    -> 10_admin_panel_gear (.json / .tgs)

Payment Buttons:
11. Rocket         -> 11_payment_rocket (.json / .tgs)
12. bKash          -> 12_payment_bkash (.json / .tgs)
13. Nagad          -> 13_payment_nagad (.json / .tgs)
14. Binance        -> 14_payment_binance (.json / .tgs)

Shop Buttons:
15. Category       -> 15_shop_category (.json / .tgs)
16. Product Cart   -> 16_shop_product_cart (.json / .tgs)
17. Buy Now        -> 17_shop_buy_now (.json / .tgs)
18. Back           -> 18_shop_back (.json / .tgs)

How to get custom_emoji_id for your Telegram Bot:
1. Open @Stickers on Telegram -> send /newemojipack -> choose "Animated emoji".
2. Upload the .tgs files from tgs/ one by one and assign any fallback emoji.
   (Note: If you ever want to convert .json -> .tgs, a .tgs file is just gzip-compressed Lottie JSON!)
3. Publish the pack -> send /publish.
4. Forward any emoji from your published pack to @ShowJsonBot to get its custom_emoji_id!
