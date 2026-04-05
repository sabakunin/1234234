"""
admin_bot.py — Бот для администратора (оператора)

Отдельный бот, запускается ПАРАЛЛЕЛЬНО с bot.py
Запуск: python3 admin_bot.py

Нужен отдельный BOT_TOKEN — создай у @BotFather командой /newbot
"""
import logging
import os
import sqlite3
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, ContextTypes,
    MessageHandler, CallbackQueryHandler, filters, ConversationHandler
)

# =============================
# НАСТРОЙКИ
# =============================
ADMIN_BOT_TOKEN = os.environ.get("ADMIN_BOT_TOKEN", "8621925019:AAFBjInTnVUDgr26M4Zp2gNOy12eDhX5HCY")
_ids_raw = [x for x in os.environ.get("ADMIN_IDS", "8205036017").replace(" ", "").split(",") if x]
ADMIN_IDS       = [int(x) for x in _ids_raw] or [8205036017]
USER_BOT_TOKEN  = os.environ.get("BOT_TOKEN", "8198079702:AAGSKPbc3PXVSiZ_yQYh7WSHuvtWVxQ1Gwk")
DB_PATH         = os.environ.get("DB_PATH", "orders.db")
# =============================

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

REPLY_STATE = 1


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id   TEXT PRIMARY KEY,
            user_id    INTEGER,
            username   TEXT DEFAULT '',
            user_name  TEXT DEFAULT '',
            coin       TEXT,
            amount     REAL,
            rate       REAL,
            total      REAL,
            wallet     TEXT,
            phone      TEXT DEFAULT '',
            full_name  TEXT DEFAULT '',
            card       TEXT DEFAULT '',
            bank       TEXT DEFAULT '',
            status     TEXT DEFAULT 'pending',
            created_at TEXT,
            closed_at  TEXT
        );
        CREATE TABLE IF NOT EXISTS chat_messages (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id   TEXT,
            from_id    INTEGER,
            from_role  TEXT,
            text       TEXT,
            sent_at    TEXT
        );
        CREATE TABLE IF NOT EXISTS user_chat_ids (
            user_id    INTEGER PRIMARY KEY,
            chat_id    INTEGER
        );
        """)

def now():
    return datetime.now().strftime('%d.%m.%Y %H:%M')

def is_admin(user_id):
    return user_id in ADMIN_IDS


# ── HELPERS ──────────────────────────────────────────────────────────────────
def get_order(order_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
    return dict(row) if row else None

def get_pending_orders():
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE status='pending' ORDER BY created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]

def get_all_orders(limit=20):
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]

def close_order(order_id):
    with db() as conn:
        conn.execute(
            "UPDATE orders SET status='done', closed_at=? WHERE order_id=?",
            (now(), order_id)
        )

def get_chat_id(user_id):
    with db() as conn:
        row = conn.execute("SELECT chat_id FROM user_chat_ids WHERE user_id=?", (user_id,)).fetchone()
    return row['chat_id'] if row else None

def save_message(order_id, from_id, role, text):
    with db() as conn:
        conn.execute(
            "INSERT INTO chat_messages (order_id,from_id,from_role,text,sent_at) VALUES (?,?,?,?,?)",
            (order_id, from_id, role, text, now())
        )

def format_order(o):
    st = o["status"]
    if st == "done":
        status = "✅ Завершена"
    elif st == "cancelled":
        status = "❌ Отменена"
    else:
        status = "⏳ Активна"
    card_str = f"\n💳 {o['card']}" if o.get('card') else ""
    bank_str = f"\n🏦 Банк: {o['bank']}" if o.get('bank') else ""
    un = f"@{o['username']}" if o.get('username') else "нет @username"
    wallet = (o.get("wallet") or "").strip()
    tot = float(o.get("total") or 0)
    if not wallet:
        body = (
            f"💰 <b>{tot:.0f} ₽</b> на карту\n"
            f"💎 ≈ {o['amount']} {o['coin']} · курс {o['rate']} ₽\n"
        )
    else:
        body = (
            f"💵 <b>{o['amount']} {o['coin']} → {o['total']} руб.</b>\n"
            f"📊 Курс: {o['rate']} руб.\n"
            f"🔑 <code>{wallet}</code>\n\n"
        )
    return (
        f"📋 <b>Заявка #{o['order_id']}</b> — {status}\n"
        f"👤 {o['user_name']} ({un}) | ID: <code>{o['user_id']}</code>\n\n"
        f"{body}"
        f"📱 {o['phone']} | 👤 {o['full_name']}"
        f"{card_str}{bank_str}\n"
        f"🕐 {o['created_at']}"
        + (f"\n🔒 Закрыта: {o['closed_at']}" if o.get('closed_at') else "")
    )


# ── KEYBOARDS ────────────────────────────────────────────────────────────────
def order_keyboard(order_id, status):
    if status == 'pending':
        return InlineKeyboardMarkup([
            [InlineKeyboardButton("💬 Написать клиенту", callback_data=f"msg:{order_id}")],
            [InlineKeyboardButton("✅ Закрыть сделку", callback_data=f"close:{order_id}")],
        ])
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Все заявки", callback_data="list_all")],
    ])


# ── COMMANDS ─────────────────────────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Нет доступа.")
        return
    pending = get_pending_orders()
    await update.message.reply_text(
        f"👑 <b>Панель администратора</b>\n\n"
        f"⏳ Активных заявок: <b>{len(pending)}</b>\n\n"
        f"Команды:\n"
        f"/pending — активные заявки\n"
        f"/all — все заявки\n"
        f"/order НОМЕР — конкретная заявка\n"
        f"/stats — статистика",
        parse_mode="HTML"
    )


async def pending_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    orders = get_pending_orders()
    if not orders:
        await update.message.reply_text("✅ Нет активных заявок!")
        return
    for o in orders[:10]:  # показываем максимум 10
        await update.message.reply_text(
            format_order(o),
            parse_mode="HTML",
            reply_markup=order_keyboard(o['order_id'], o['status'])
        )


async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    orders = get_all_orders(20)
    if not orders:
        await update.message.reply_text("Заявок пока нет.")
        return
    lines = []
    for o in orders:
        status = "✅" if o['status'] == 'done' else "⏳"
        lines.append(f"{status} #{o['order_id']} | {o['amount']} {o['coin']} → {o['total']} руб. | {o['created_at']}")
    await update.message.reply_text(
        "<b>Последние 20 заявок:</b>\n\n" + "\n".join(lines),
        parse_mode="HTML"
    )


async def order_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    args = context.args
    if not args:
        await update.message.reply_text("Использование: /order НОМЕР_ЗАЯВКИ")
        return
    o = get_order(args[0])
    if not o:
        await update.message.reply_text(f"Заявка #{args[0]} не найдена.")
        return
    await update.message.reply_text(
        format_order(o), parse_mode="HTML",
        reply_markup=order_keyboard(o['order_id'], o['status'])
    )


async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    with db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        done  = conn.execute("SELECT COUNT(*) FROM orders WHERE status='done'").fetchone()[0]
        pend  = conn.execute("SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
        vol   = conn.execute("SELECT SUM(total) FROM orders WHERE status='done'").fetchone()[0] or 0
    await update.message.reply_text(
        f"📊 <b>Статистика</b>\n\n"
        f"📝 Всего заявок: <b>{total}</b>\n"
        f"✅ Закрытых: <b>{done}</b>\n"
        f"⏳ Активных: <b>{pend}</b>\n"
        f"💰 Оборот (закрытые): <b>{vol:.0f} руб.</b>",
        parse_mode="HTML"
    )


# ── CALLBACK BUTTONS ─────────────────────────────────────────────────────────
async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not is_admin(query.from_user.id):
        await query.answer("Нет доступа.")
        return
    await query.answer()

    data = query.data

    if data.startswith("close:"):
        order_id = data.split(":")[1]
        o = get_order(order_id)
        if not o or o['status'] == 'done':
            await query.edit_message_reply_markup(None)
            await query.message.reply_text(f"Заявка #{order_id} уже закрыта или не найдена.")
            return

        close_order(order_id)

        # Отправить уведомление пользователю через основной бот
        user_id  = o['user_id']
        chat_id  = get_chat_id(user_id)
        if chat_id:
            try:
                from telegram import Bot
                user_bot = Bot(token=USER_BOT_TOKEN)
                await user_bot.send_message(
                    chat_id,
                    f"✅ <b>Заявка #{order_id} закрыта!</b>\n\n"
                    f"Обмен {o['amount']} {o['coin']} → {o['total']} руб. выполнен.\n"
                    f"Спасибо, что выбрали нас! 🎉\n\n"
                    f"По вопросам: @bybitobnl",
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.error(f"Send close notify: {e}")

        await query.edit_message_reply_markup(None)
        await query.message.reply_text(
            f"✅ Заявка #{order_id} закрыта. Пользователь уведомлён."
        )

    elif data.startswith("msg:"):
        order_id = data.split(":")[1]
        context.user_data['reply_to_order'] = order_id
        await query.message.reply_text(
            f"✏️ Введите сообщение для клиента по заявке #{order_id}:\n"
            f"(или /cancel для отмены)"
        )
        return REPLY_STATE

    elif data == "list_all":
        orders = get_all_orders(10)
        lines = [f"{'✅' if o['status']=='done' else '⏳'} #{o['order_id']} {o['amount']} {o['coin']} {o['created_at']}" for o in orders]
        await query.message.reply_text("\n".join(lines) or "Пусто.")


async def receive_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получаем текст ответа оператора и отправляем пользователю"""
    if not is_admin(update.effective_user.id):
        return ConversationHandler.END

    order_id = context.user_data.get('reply_to_order')
    if not order_id:
        return ConversationHandler.END

    msg_text = update.message.text
    o = get_order(order_id)
    if not o:
        await update.message.reply_text("Заявка не найдена.")
        return ConversationHandler.END

    user_id = o['user_id']
    chat_id = get_chat_id(user_id)
    if not chat_id:
        await update.message.reply_text("Не могу найти чат пользователя. Он должен написать /start боту.")
        return ConversationHandler.END

    save_message(order_id, update.effective_user.id, 'admin', msg_text)

    try:
        from telegram import Bot
        user_bot = Bot(token=USER_BOT_TOKEN)
        await user_bot.send_message(
            chat_id,
            f"📨 <b>Оператор</b> по заявке #{order_id}:\n\n{msg_text}",
            parse_mode="HTML"
        )
        await update.message.reply_text(f"✅ Сообщение отправлено клиенту.")
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка отправки: {e}")

    context.user_data.pop('reply_to_order', None)
    return ConversationHandler.END


async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop('reply_to_order', None)
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END


# ── MAIN ─────────────────────────────────────────────────────────────────────
def main():
    init_db()
    app = Application.builder().token(ADMIN_BOT_TOKEN).build()

    # Conversation для ответа клиенту
    reply_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(callback_handler, pattern="^msg:")],
        states={REPLY_STATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_reply)]},
        fallbacks=[CommandHandler("cancel", cancel_cmd)],
        per_message=False,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("pending", pending_cmd))
    app.add_handler(CommandHandler("all", all_cmd))
    app.add_handler(CommandHandler("order", order_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(reply_conv)
    app.add_handler(CallbackQueryHandler(callback_handler))

    logger.info("Админ-бот запущен...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
