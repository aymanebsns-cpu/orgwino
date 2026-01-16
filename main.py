from telegram.ext import Updater, CommandHandler, MessageHandler, Filters
from telegram import ReplyKeyboardMarkup
from datetime import datetime, timedelta
import sqlite3
import os

# ================= CONFIG =================
TOKEN = os.getenv("BOT_TOKEN")   # Railway Environment Variable
ADMIN_ID = 7546883948

if not TOKEN:
    raise ValueError("BOT_TOKEN is not set")

# ================= DATABASE =================
conn = sqlite3.connect("orgwin.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS subscriptions (
    user_id INTEGER PRIMARY KEY,
    end_date TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS picks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match TEXT,
    pick TEXT,
    confidence INTEGER,
    date TEXT
)
""")
conn.commit()

# إضافة عمود type إن لم يكن موجودًا
try:
    cursor.execute("ALTER TABLE picks ADD COLUMN type TEXT")
    conn.commit()
except:
    pass

# ================= KEYBOARDS =================
ADMIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["➕ إضافة توقع"],
        ["🗑 إدارة الحذف"],
        ["📋 قائمة المشتركين"],
        ["🔔 إرسال إشعار"],
        ["📊 عرض التوقعات"]
    ],
    resize_keyboard=True
)

DELETE_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["🆔 حذف مباراة بـ ID"],
        ["❌ حذف كل التوقعات"],
        ["🔙 رجوع"]
    ],
    resize_keyboard=True
)

USER_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["🏆 فائز المباراة"],
        ["⚽ Over / Under"],
        ["📩 حالة الاشتراك"]
    ],
    resize_keyboard=True
)

# ================= HELPERS =================
def is_subscribed(user_id):
    if user_id == ADMIN_ID:
        return True
    cursor.execute("SELECT end_date FROM subscriptions WHERE user_id=?", (user_id,))
    row = cursor.fetchone()
    if not row:
        return False
    return datetime.fromisoformat(row[0]) >= datetime.now()

def send_notification(context):
    cursor.execute("SELECT user_id FROM subscriptions")
    users = cursor.fetchall()
    sent = 0
    for (uid,) in users:
        if is_subscribed(uid):
            try:
                context.bot.send_message(
                    chat_id=uid,
                    text="🔥 تم نشر توقعات ORGWIN اليوم\nادخل الآن للاطلاع عليها ⚽"
                )
                sent += 1
            except:
                pass
    return sent

# ================= START =================
def start(update, context):
    uid = update.effective_user.id
    if uid == ADMIN_ID:
        update.message.reply_text("👑 لوحة تحكم الأدمن", reply_markup=ADMIN_KEYBOARD)
    else:
        update.message.reply_text("👋 مرحبًا بك في ORGWIN VIP", reply_markup=USER_KEYBOARD)

# ================= PREDICTIONS =================
def predictions(update, context, pick_type=None):
    user = update.effective_user
    is_admin = user.id == ADMIN_ID

    if not is_admin and not is_subscribed(user.id):
        update.message.reply_text("❌ الاشتراك غير مفعل")
        return

    today = datetime.now().date().isoformat()

    if pick_type:
        cursor.execute(
            "SELECT id, match, pick, confidence, type FROM picks WHERE date=? AND type=?",
            (today, pick_type)
        )
    else:
        cursor.execute(
            "SELECT id, match, pick, confidence, type FROM picks WHERE date=?",
            (today,)
        )

    rows = cursor.fetchall()

    if not rows:
        update.message.reply_text("📭 لا توجد توقعات")
        return

    msg = "👑 *عرض كل التوقعات (أدمن)*\n\n" if is_admin else "⚽ *توقعات اليوم*\n\n"

    for pid, match, pick, conf, t in rows:
        icon = "🏆" if t == "WIN" or t is None else "⚽"
        if is_admin:
            msg += (
                f"🆔 {pid} | 📌 {t or 'WIN'}\n"
                f"{icon} {match}\n"
                f"➡️ {pick}\n"
                f"📊 {conf}%\n"
                "━━━━━━━━━━━━━━\n"
            )
        else:
            msg += (
                f"{icon} {match}\n"
                f"➡️ {pick}\n"
                f"📊 {conf}%\n"
                "━━━━━━━━━━━━━━\n"
            )

    if not is_admin:
        msg += f"\n🔒 ORGWIN VIP\n👤 @{user.username or 'user'}\n🆔 {user.id}"

    update.message.reply_text(msg, parse_mode="Markdown")

# ================= MENU =================
def menu(update, context):
    text = update.message.text.strip()
    user_id = update.effective_user.id

    if user_id == ADMIN_ID:
        if text.startswith("➕"):
            update.message.reply_text(
                "✏️ فائز المباراة:\n/addpick مباراة | الفريق | النسبة\n\n"
                "✏️ Over / Under:\n/addou مباراة | Over 2.5 | النسبة"
            )
        elif text.startswith("🗑"):
            update.message.reply_text("🗑 اختر نوع الحذف:", reply_markup=DELETE_KEYBOARD)
        elif text.startswith("🆔"):
            update.message.reply_text("/delpick ID")
        elif text.startswith("❌"):
            update.message.reply_text("/clearpicks")
        elif text.startswith("📋"):
            list_subscribers(update, context)
        elif text.startswith("🔔"):
            sent = send_notification(context)
            update.message.reply_text(f"🔔 تم إرسال الإشعار إلى {sent} مشترك")
        elif text.startswith("📊"):
            predictions(update, context)
    else:
        if text.startswith("🏆"):
            predictions(update, context, "WIN")
        elif text.startswith("⚽"):
            predictions(update, context, "OU")
        elif text.startswith("📩"):
            update.message.reply_text(
                "✅ اشتراكك مفعل" if is_subscribed(user_id) else "❌ اشتراكك غير مفعل"
            )

# ================= ADMIN COMMANDS =================
def addsub(update, context):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(context.args[0])
        days = int(context.args[1])
        end = datetime.now() + timedelta(days=days)
        cursor.execute("REPLACE INTO subscriptions VALUES (?,?)", (uid, end.isoformat()))
        conn.commit()
        update.message.reply_text("✅ تم تفعيل الاشتراك")
        context.bot.send_message(uid, "✅ تم تفعيل اشتراكك\n/start")
    except:
        update.message.reply_text("/addsub user_id days")

def addpick(update, context):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        match, pick, conf = " ".join(context.args).split("|")
        today = datetime.now().date().isoformat()
        cursor.execute(
            "INSERT INTO picks (match, pick, confidence, date, type) VALUES (?,?,?,?,?)",
            (match.strip(), pick.strip(), int(conf), today, "WIN")
        )
        conn.commit()
        update.message.reply_text("✅ تم إضافة توقع فائز المباراة")
    except:
        update.message.reply_text("/addpick مباراة | الفريق | النسبة")

def addou(update, context):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        match, pick, conf = " ".join(context.args).split("|")
        today = datetime.now().date().isoformat()
        cursor.execute(
            "INSERT INTO picks (match, pick, confidence, date, type) VALUES (?,?,?,?,?)",
            (match.strip(), pick.strip(), int(conf), today, "OU")
        )
        conn.commit()
        update.message.reply_text("✅ تم إضافة توقع Over / Under")
    except:
        update.message.reply_text("/addou مباراة | Over 2.5 | النسبة")

def delpick(update, context):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        pid = int(context.args[0])
        cursor.execute("DELETE FROM picks WHERE id=?", (pid,))
        conn.commit()
        update.message.reply_text("🗑 تم حذف التوقع")
    except:
        update.message.reply_text("/delpick ID")

def clearpicks(update, context):
    if update.effective_user.id != ADMIN_ID:
        return
    today = datetime.now().date().isoformat()
    cursor.execute("DELETE FROM picks WHERE date=?", (today,))
    conn.commit()
    update.message.reply_text("🗑 تم حذف كل توقعات اليوم")

def list_subscribers(update, context):
    if update.effective_user.id != ADMIN_ID:
        return
    now = datetime.now()
    cursor.execute("SELECT user_id, end_date FROM subscriptions")
    rows = cursor.fetchall()
    msg = "📋 *قائمة المشتركين النشطين*\n\n"
    for uid, end in rows:
        end_dt = datetime.fromisoformat(end)
        if end_dt >= now:
            remaining = (end_dt - now).days
            msg += f"🆔 {uid}\n⏳ متبقي: {remaining} يوم\n\n"
    update.message.reply_text(msg or "📭 لا يوجد مشتركين", parse_mode="Markdown")

# ================= BOT START =================
updater = Updater(TOKEN, use_context=True)
dp = updater.dispatcher

dp.add_handler(CommandHandler("start", start))
dp.add_handler(CommandHandler("addsub", addsub))
dp.add_handler(CommandHandler("addpick", addpick))
dp.add_handler(CommandHandler("addou", addou))
dp.add_handler(CommandHandler("delpick", delpick))
dp.add_handler(CommandHandler("clearpicks", clearpicks))
dp.add_handler(MessageHandler(Filters.text & ~Filters.command, menu))

updater.start_polling()
updater.idle()
