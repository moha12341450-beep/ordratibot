import sqlite3
from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils import executor

TOKEN = "حط_التوكن"
ADMIN_ID = 8530540808
BOT_USERNAME = "ordratibot"

bot = Bot(token=TOKEN)
dp = Dispatcher(bot)

# ===== DATABASE =====
conn = sqlite3.connect("bot.db")
cursor = conn.cursor()

cursor.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, points INTEGER DEFAULT 0, invited_by INTEGER)")
cursor.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price INTEGER)")
cursor.execute("CREATE TABLE IF NOT EXISTS force_channels (channel TEXT PRIMARY KEY)")
cursor.execute("CREATE TABLE IF NOT EXISTS tasks (channel TEXT PRIMARY KEY)")
cursor.execute("CREATE TABLE IF NOT EXISTS completed (user_id INTEGER, channel TEXT, PRIMARY KEY(user_id, channel))")
conn.commit()

# ===== CHECK =====
async def check_force(user_id):
    cursor.execute("SELECT channel FROM force_channels")
    for ch in cursor.fetchall():
        member = await bot.get_chat_member(ch[0], user_id)
        if member.status in ["left", "kicked"]:
            return False
    return True

def force_kb():
    kb = InlineKeyboardMarkup()
    cursor.execute("SELECT channel FROM force_channels")
    for ch in cursor.fetchall():
        kb.add(InlineKeyboardButton("📢 دخول", url=f"https://t.me/{ch[0].replace('@','')}"))
    kb.add(InlineKeyboardButton("✅ تحقق", callback_data="check"))
    return kb

def main_kb(is_admin=False):
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("💰 نقاطي", callback_data="points"),
        InlineKeyboardButton("🔗 دعوة", callback_data="invite"),
    )
    kb.add(
        InlineKeyboardButton("📢 المهام", callback_data="tasks"),
        InlineKeyboardButton("🛒 المتجر", callback_data="shop"),
    )
    if is_admin:
        kb.add(InlineKeyboardButton("👑 الأدمن", callback_data="admin"))
    return kb

# ===== START =====
@dp.message_handler(commands=['start'])
async def start(message: types.Message):
    uid = message.from_user.id
    args = message.get_args()

    if not await check_force(uid):
        return await message.answer("🚫 اشترك أول", reply_markup=force_kb())

    cursor.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    if not cursor.fetchone():
        invited = int(args) if args.isdigit() else None
        cursor.execute("INSERT INTO users VALUES (?, ?, ?)", (uid, 0, invited))
        conn.commit()

        if invited and invited != uid:
            cursor.execute("UPDATE users SET points = points + 100 WHERE user_id=?", (invited,))
            conn.commit()

    await message.answer("👋 أهلاً في اوردراتي", reply_markup=main_kb(uid == ADMIN_ID))

# ===== CHECK BTN =====
@dp.callback_query_handler(lambda c: c.data == "check")
async def check(call: types.CallbackQuery):
    if await check_force(call.from_user.id):
        await call.message.edit_text("✅ تم التحقق /start")
    else:
        await call.answer("❌ لسه", show_alert=True)

# ===== POINTS =====
@dp.callback_query_handler(lambda c: c.data == "points")
async def points(call: types.CallbackQuery):
    if not await check_force(call.from_user.id):
        return await call.message.edit_text("🚫 اشترك أول", reply_markup=force_kb())

    cursor.execute("SELECT points FROM users WHERE user_id=?", (call.from_user.id,))
    pts = cursor.fetchone()[0]
    await call.message.edit_text(f"💰 نقاطك: {pts}", reply_markup=main_kb())

# ===== INVITE =====
@dp.callback_query_handler(lambda c: c.data == "invite")
async def invite(call):
    link = f"https://t.me/{BOT_USERNAME}?start={call.from_user.id}"
    await call.message.edit_text(f"🔗 رابطك:\n{link}", reply_markup=main_kb())

# ===== TASKS =====
@dp.callback_query_handler(lambda c: c.data == "tasks")
async def tasks(call):
    uid = call.from_user.id

    if not await check_force(uid):
        return await call.message.edit_text("🚫 اشترك أول", reply_markup=force_kb())

    kb = InlineKeyboardMarkup()
    cursor.execute("SELECT channel FROM tasks")

    for ch in cursor.fetchall():
        cursor.execute("SELECT * FROM completed WHERE user_id=? AND channel=?", (uid, ch[0]))
        if cursor.fetchone():
            continue

        kb.add(InlineKeyboardButton(f"دخول {ch[0]}", url=f"https://t.me/{ch[0].replace('@','')}"))
        kb.add(InlineKeyboardButton("تحقق", callback_data=f"task_{ch[0]}"))

    if not kb.inline_keyboard:
        return await call.answer("🎉 خلصت", show_alert=True)

    await call.message.edit_text("📢 المهام:", reply_markup=kb)

@dp.callback_query_handler(lambda c: c.data.startswith("task_"))
async def task_check(call):
    ch = call.data.replace("task_", "")
    uid = call.from_user.id

    if not await check_force(uid):
        return await call.answer("🚫 اشترك", show_alert=True)

    member = await bot.get_chat_member(ch, uid)
    if member.status in ["left", "kicked"]:
        return await call.answer("❌ ادخل القناة", show_alert=True)

    cursor.execute("SELECT * FROM completed WHERE user_id=? AND channel=?", (uid, ch))
    if cursor.fetchone():
        return await call.answer("❗ مسبقًا", show_alert=True)

    cursor.execute("INSERT INTO completed VALUES (?, ?)", (uid, ch))
    cursor.execute("UPDATE users SET points = points + 50 WHERE user_id=?", (uid,))
    conn.commit()

    await call.answer("✅ +50", show_alert=True)

# ===== SHOP =====
@dp.callback_query_handler(lambda c: c.data == "shop")
async def shop(call):
    cursor.execute("SELECT * FROM products")
    items = cursor.fetchall()

    kb = InlineKeyboardMarkup()
    for i in items:
        kb.add(InlineKeyboardButton(f"{i[1]} - {i[2]} نقطة", callback_data=f"buy_{i[0]}"))

    await call.message.edit_text("🛒 اختر:", reply_markup=kb)

@dp.callback_query_handler(lambda c: c.data.startswith("buy_"))
async def buy(call):
    item_id = int(call.data.split("_")[1])

    cursor.execute("SELECT price FROM products WHERE id=?", (item_id,))
    price = cursor.fetchone()[0]

    cursor.execute("SELECT points FROM users WHERE user_id=?", (call.from_user.id,))
    pts = cursor.fetchone()[0]

    if pts < price:
        return await call.answer("❌ ما يكفي", show_alert=True)

    cursor.execute("UPDATE users SET points = points - ? WHERE user_id=?", (price, call.from_user.id))
    conn.commit()

    await call.answer("✅ تم", show_alert=True)

# ===== ADMIN =====
@dp.callback_query_handler(lambda c: c.data == "admin")
async def admin(call):
    if call.from_user.id != ADMIN_ID:
        return
    await call.message.edit_text("👑 أوامر:\n/addforce\n/addtask\n/addproduct")

@dp.message_handler(commands=['addforce'])
async def add_force(message):
    if message.from_user.id != ADMIN_ID: return
    cursor.execute("INSERT OR IGNORE INTO force_channels VALUES (?)", (message.get_args(),))
    conn.commit()
    await message.answer("✅ قناة")

@dp.message_handler(commands=['addtask'])
async def add_task(message):
    if message.from_user.id != ADMIN_ID: return
    cursor.execute("INSERT OR IGNORE INTO tasks VALUES (?)", (message.get_args(),))
    conn.commit()
    await message.answer("✅ مهمة")

@dp.message_handler(commands=['addproduct'])
async def add_product(message):
    if message.from_user.id != ADMIN_ID: return
    name, price = message.get_args().split(",")
    cursor.execute("INSERT INTO products (name, price) VALUES (?, ?)", (name, int(price)))
    conn.commit()
    await message.answer("✅ منتج")

print("Bot running...")
executor.start_polling(dp)
