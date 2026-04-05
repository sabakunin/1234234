"""
bot.py — Основной бот для пользователей (крипто-обменник)

Запуск: python3 bot.py
"""
import logging
import json
import sqlite3
import os
from datetime import datetime
from telegram import Update, WebAppInfo, InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

# =============================
# НАСТРОЙКИ
# =============================
BOT_TOKEN  = os.environ.get("BOT_TOKEN", "8198079702:AAGSKPbc3PXVSiZ_yQYh7WSHuvtWVxQ1Gwk")
_murl = os.environ.get("MINI_APP_URL", "https://1234-delta-sooty.vercel.app/").strip()
MINI_APP_URL = _murl if _murl.endswith("/") else _murl + "/"
ADMIN_ID   = int(os.environ.get("ADMIN_ID", "8205036017"))
# Тот же токен, что в admin_bot.py — уведомления о заявках и чат приходят в админ-бот (нужен /start в нём)
ADMIN_BOT_TOKEN = os.environ.get("ADMIN_BOT_TOKEN", "8621925019:AAFBjInTnVUDgr26M4Zp2gNOy12eDhX5HCY")
_admin_ids_raw = [x for x in os.environ.get("ADMIN_NOTIFY_IDS", "8205036017").replace(" ", "").split(",") if x]
ADMIN_NOTIFY_IDS = [int(x) for x in _admin_ids_raw] or [8205036017]
DB_PATH    = os.environ.get("DB_PATH", "orders.db")
# =============================

ADM_MSG_STATE = 1

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)


def is_admin(user_id: int) -> bool:
    return user_id in set(ADMIN_NOTIFY_IDS) | {ADMIN_ID}


# ── БАЗА ДАННЫХ ──────────────────────────────────────────────────────────────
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
            from_role  TEXT,  -- 'user' | 'admin'
            text       TEXT,
            sent_at    TEXT
        );
        CREATE TABLE IF NOT EXISTS user_chat_ids (
            user_id    INTEGER PRIMARY KEY,
            chat_id    INTEGER
        );
        """)

def save_order(order_id, user_id, data):
    with db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO orders
            (order_id,user_id,username,user_name,coin,amount,rate,total,
             wallet,phone,full_name,card,bank,status,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',?)
        """, (
            order_id, user_id,
            data.get('username',''), data.get('user_name',''),
            data.get('coin','USDT'), float(data.get('amount',0)),
            float(data.get('rate',0)),
            float(str(data.get('total',0)).replace(',', '.').replace(' ', '')),
            data.get('wallet',''),
            data.get('phone',''), data.get('name',''),
            data.get('card',''), data.get('bank',''),
            now()
        ))

def get_user_pending(user_id):
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE user_id=? AND status='pending' ORDER BY created_at DESC LIMIT 1",
            (user_id,)
        ).fetchone()
    return dict(row) if row else None

def save_message(order_id, from_id, role, text):
    with db() as conn:
        conn.execute(
            "INSERT INTO chat_messages (order_id,from_id,from_role,text,sent_at) VALUES (?,?,?,?,?)",
            (order_id, from_id, role, text, now())
        )

def register_chat(user_id, chat_id):
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO user_chat_ids (user_id,chat_id) VALUES (?,?)",
            (user_id, chat_id)
        )

def get_chat_id(user_id):
    with db() as conn:
        row = conn.execute("SELECT chat_id FROM user_chat_ids WHERE user_id=?", (user_id,)).fetchone()
    return row['chat_id'] if row else None


def get_order_by_id(order_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
    return dict(row) if row else None


def get_pending_orders():
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE status='pending' ORDER BY created_at DESC LIMIT 30"
        ).fetchall()
    return [dict(r) for r in rows]


def update_order_status(order_id: str, status: str):
    with db() as conn:
        if status == "done":
            conn.execute(
                "UPDATE orders SET status=?, closed_at=? WHERE order_id=?",
                (status, now(), order_id),
            )
        else:
            conn.execute("UPDATE orders SET status=? WHERE order_id=?", (status, order_id))


def order_admin_keyboard(user_id: int, order_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Принять", callback_data=f"adm:a:{user_id}:{order_id}")],
            [InlineKeyboardButton("❌ Отменить", callback_data=f"adm:x:{user_id}:{order_id}")],
            [InlineKeyboardButton("💬 Написать клиенту", callback_data=f"adm:m:{user_id}:{order_id}")],
        ]
    )


def format_admin_order_line(o: dict) -> str:
    bank = o.get("bank") or "—"
    wallet = (o.get("wallet") or "").strip()
    is_sell = not wallet
    tot = float(o.get("total") or 0)
    if is_sell:
        return (
            f"📋 <b>#{o['order_id']}</b> продажа USDT\n"
            f"💰 <b>{tot:.0f} ₽</b> на карту · ≈ {o['amount']} USDT · курс {o['rate']}\n"
            f"🏦 {bank}\n"
            f"👤 {o.get('full_name') or '—'} · 📱 {o.get('phone') or '—'}"
        )
    return (
        f"📋 <b>#{o['order_id']}</b>\n"
        f"💵 {o['amount']} {o['coin']} → {o['total']} руб. · {o['rate']} руб.\n"
        f"🔑 <code>{wallet}</code>\n"
        f"🏦 {bank} · 👤 {o.get('full_name') or '—'}"
    )


def now():
    return datetime.now().strftime('%d.%m.%Y %H:%M')


async def notify_admins_via_admin_bot(text: str, parse_mode: str = "HTML") -> bool:
    """Пуш в отдельный админ-бот. Вернёт True, если хотя бы одному админу ушло."""
    if not ADMIN_BOT_TOKEN or not ADMIN_NOTIFY_IDS:
        return False
    from telegram import Bot
    abot = Bot(token=ADMIN_BOT_TOKEN)
    ok = False
    for aid in ADMIN_NOTIFY_IDS:
        try:
            await abot.send_message(aid, text, parse_mode=parse_mode)
            ok = True
        except Exception as e:
            logger.error(f"Admin-bot notify → {aid}: {e}")
    return ok


# ── ХЭНДЛЕРЫ ─────────────────────────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    register_chat(user.id, update.effective_chat.id)
    kb = [[InlineKeyboardButton("🚀 Открыть обменник", web_app=WebAppInfo(url=MINI_APP_URL))]]
    extra = ""
    if is_admin(user.id):
        extra = "\n\n👑 <b>Оператор:</b> /admin — панель, /pending — заявки."
    await update.message.reply_text(
        f"👋 Привет, {user.first_name}!\n\n"
        "💱 Я — крипто-обменник.\n"
        "Продажа USDT за рубли на карту.\n\n"
        "👇 Нажми кнопку ниже:"
        + extra,
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode="HTML",
    )
    await context.bot.set_chat_menu_button(
        chat_id=update.effective_chat.id,
        menu_button=MenuButtonWebApp(text="💱 Обменник", web_app=WebAppInfo(url=MINI_APP_URL))
    )


async def handle_webapp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Данные из Mini App (sendData)"""
    msg = update.effective_message
    if not msg or not msg.web_app_data:
        logger.warning("WEB_APP_DATA handler: нет web_app_data в апдейте")
        return
    raw = msg.web_app_data.data
    user = update.effective_user
    register_chat(user.id, update.effective_chat.id)
    logger.info(f"WebApp [{user.id}]: {raw[:200]}")

    try:
        data = json.loads(raw)
    except Exception:
        await update.message.reply_text("❌ Ошибка данных.")
        return

    t = data.get('type')

    # ── НОВАЯ ЗАЯВКА ──────────────────────────────────────────────────────
    if t == 'new_order':
        order_id = str(data.get('order_id', int(datetime.now().timestamp()) % 1000000))
        save_order(order_id, user.id, data)

        a      = data.get('amount', 0)
        coin   = data.get('coin', 'USDT')
        total  = data.get('total', 0)
        rate   = data.get('rate', 0)
        wallet = (data.get('wallet') or '').strip()
        phone  = data.get('phone', '—')
        fio    = data.get('name', '—')
        card   = data.get('card', '')
        bank   = data.get('bank', '')
        is_sell = data.get('side') == 'sell' or not wallet

        card_str = f"\n💳 Карта: {card}" if card else ""
        bank_str = f"\n🏦 Банк получения: {bank}" if bank else ""

        if is_sell:
            user_confirm = (
                f"📤 <b>Заявка #{order_id} отправлена оператору</b>\n\n"
                f"💰 К получению: <b>{total} ₽</b>\n"
                f"💎 ≈ {a} USDT · курс {rate} ₽\n"
                f"{bank_str}\n\n"
                f"⏳ <b>Ожидайте подтверждения</b> — оператор примет или отменит заявку."
            )
            admin_text = (
                f"📨 <b>НОВАЯ ЗАЯВКА #{order_id}</b> · продажа USDT\n\n"
                f"👤 {user.first_name}{' (@' + user.username + ')' if user.username else ''}\n"
                f"🆔 ID: <code>{user.id}</code>\n\n"
                f"💰 <b>{total} ₽</b> на карту\n"
                f"💎 ≈ {a} {coin} · курс {rate} ₽\n"
                f"📋 {fio} · 📱 {phone}"
                f"{card_str}{bank_str}"
            )
        else:
            user_confirm = (
                f"📤 <b>Заявка #{order_id} отправлена оператору</b>\n\n"
                f"💵 {a} {coin} → <b>{total} руб.</b>\n"
                f"📊 Курс: {rate} руб.\n"
                f"🔑 Кошелёк: <code>{wallet}</code>\n\n"
                f"⏳ <b>Ожидайте подтверждения</b> — оператор примет или отменит заявку."
            )
            admin_text = (
                f"📨 <b>НОВАЯ ЗАЯВКА #{order_id}</b>\n\n"
                f"👤 {user.first_name}{' (@' + user.username + ')' if user.username else ''}\n"
                f"🆔 ID: <code>{user.id}</code>\n\n"
                f"💵 <b>{a} {coin} → {total} руб.</b>\n"
                f"📊 Курс: {rate} руб.\n"
                f"🔑 <code>{wallet}</code>\n\n"
                f"📋 Реквизиты клиента:\n"
                f"📱 {phone} | 👤 {fio}"
                f"{card_str}{bank_str}"
            )

        await update.message.reply_text(user_confirm, parse_mode="HTML")

        kb = order_admin_keyboard(user.id, order_id)
        for aid in set(ADMIN_NOTIFY_IDS) | {ADMIN_ID}:
            try:
                await context.bot.send_message(aid, admin_text, parse_mode="HTML", reply_markup=kb)
            except Exception as e:
                logger.error(f"Admin notify → {aid}: {e}")

    # ── СОХРАНЕНИЕ РЕКВИЗИТОВ ─────────────────────────────────────────────
    elif t == 'save_reqs':
        phone = data.get('phone', '—')
        fio   = data.get('name', '—')
        card  = data.get('card', '')
        bank  = data.get('bank', '')
        card_str = f"\n💳 Карта: <code>{card}</code>" if card else ""
        bank_str = f"\n🏦 Банк: {bank}" if bank else ""
        # Отправляем ТОЛЬКО самому пользователю — не админу
        await update.message.reply_text(
            f"✅ <b>Реквизиты сохранены!</b>\n\n"
            f"📱 Телефон: <code>{phone}</code>\n"
            f"👤 ФИО: {fio}"
            f"{card_str}{bank_str}\n\n"
            "Они будут прикреплены к вашим заявкам автоматически.",
            parse_mode="HTML"
        )
    else:
        await update.message.reply_text("✅ Получено.")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Текст от пользователя = сообщение оператору по активной заявке"""
    user = update.effective_user
    register_chat(user.id, update.effective_chat.id)
    text = update.message.text

    if is_admin(user.id):
        await update.message.reply_text(
            "👑 Вы в режиме администратора.\n"
            "/admin — панель · /pending — заявки.\n"
            "Ответ клиенту — через кнопку «Написать» под заявкой."
        )
        return

    order = get_user_pending(user.id)
    if not order:
        await update.message.reply_text(
            "У вас нет активных заявок.\n"
            "Откройте обменник чтобы создать заявку.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("💱 Обменник", web_app=WebAppInfo(url=MINI_APP_URL))
            ]])
        )
        return

    order_id = order['order_id']
    save_message(order_id, user.id, 'user', text)

    uname = f" (@{user.username})" if user.username else ""
    fwd = (
        f"💬 <b>Сообщение от {user.first_name}{uname}</b> по заявке #{order_id}:\n\n"
        f"{text}\n\n"
        f"Ответьте кнопкой «Написать клиенту» под заявкой #{order_id}."
    )
    if not await notify_admins_via_admin_bot(fwd):
        try:
            await context.bot.send_message(ADMIN_ID, fwd, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Forward to admin (fallback user bot) failed: {e}")

    await update.message.reply_text("💬 Сообщение отправлено оператору.")


async def rates_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📊 <b>Текущие курсы:</b>\n\n"
        "💵 <b>USDT</b>\n"
        "• до 23$ — 84,77 руб.\n• 23–34$ — 85,64 руб.\n"
        "• 34–150$ — 86,50 руб.\n• 150–300$ — 86,93 руб.\n"
        "• 300$+ — 87,36 руб.\n\n"
        "💎 <b>TON</b> — 107,13 руб.\n\n"
        "Мин. USDT: 12.27 | Мин. TON: 9.71",
        parse_mode="HTML"
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "ℹ️ <b>Помощь:</b>\n"
        "/start — открыть обменник\n"
        "/rates — текущие курсы\n\n"
        "Если у вас есть активная заявка — напишите сюда: сообщение уйдёт оператору "
        "(ответ придёт из этого чата).",
        parse_mode="HTML"
    )


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    await update.message.reply_text(
        "👑 <b>Админ-панель</b>\n\n"
        "Смотрите уведомления <b>в этом же боте</b> — под заявкой кнопки.\n"
        "/pending — заявки из базы (нужен webhook или sendData).\n\n"
        "✅ Принять — сделка выполнена · ❌ Отменить · 💬 Написать клиенту",
        parse_mode="HTML",
    )


async def pending_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    orders = get_pending_orders()
    if not orders:
        await update.message.reply_text("✅ Нет активных заявок.")
        return
    for o in orders[:15]:
        txt = format_admin_order_line(o)
        kb = order_admin_keyboard(o["user_id"], o["order_id"])
        await update.message.reply_text(txt, parse_mode="HTML", reply_markup=kb)


async def admin_accept_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    if not is_admin(q.from_user.id):
        await q.answer("Нет доступа", show_alert=True)
        return
    parts = q.data.split(":", 3)
    if len(parts) < 4 or parts[0] != "adm" or parts[1] not in ("a", "x"):
        await q.answer()
        return
    action = parts[1]
    try:
        uid = int(parts[2])
        oid = parts[3]
    except (ValueError, IndexError):
        await q.answer("Ошибка данных", show_alert=True)
        return
    await q.answer()
    row = get_order_by_id(oid)
    if row and row.get("status") != "pending":
        await q.message.reply_text(f"#{oid} уже обработана.")
        try:
            await q.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
    chat_u = get_chat_id(uid) or uid
    if action == "a":
        if row:
            update_order_status(oid, "done")
        try:
            await context.bot.send_message(
                chat_u,
                f"✅ <b>Заявка #{oid} принята оператором!</b>\n\n"
                f"Сделка закрыта. Спасибо! 🎉",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"accept notify user: {e}")
        try:
            await q.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        await q.message.reply_text(f"✅ Заявка #{oid} принята (закрыта).")
    else:
        if row:
            update_order_status(oid, "cancelled")
        try:
            await context.bot.send_message(
                chat_u,
                f"❌ <b>Заявка #{oid} отменена.</b>\n\n"
                f"Если это ошибка — создайте новую заявку в обменнике.",
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error(f"cancel notify user: {e}")
        try:
            await q.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        await q.message.reply_text(f"❌ Заявка #{oid} отменена.")


async def adm_msg_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data or not q.data.startswith("adm:m:"):
        return ConversationHandler.END
    if not is_admin(q.from_user.id):
        await q.answer("Нет доступа", show_alert=True)
        return ConversationHandler.END
    parts = q.data.split(":", 3)
    if len(parts) < 4:
        await q.answer()
        return ConversationHandler.END
    try:
        uid = int(parts[2])
        oid = parts[3]
    except ValueError:
        await q.answer()
        return ConversationHandler.END
    await q.answer()
    context.user_data["adm_reply_uid"] = uid
    context.user_data["adm_reply_oid"] = oid
    await q.message.reply_text(
        f"✏️ Введите сообщение клиенту по заявке <b>#{oid}</b>.\n/cancel — отмена.",
        parse_mode="HTML",
    )
    return ADM_MSG_STATE


async def adm_msg_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = context.user_data.get("adm_reply_uid")
    oid = context.user_data.get("adm_reply_oid")
    if uid is None or not oid:
        await update.message.reply_text("Сессия сброшена. Нажмите «Написать» снова.")
        return ConversationHandler.END
    text = (update.message.text or "").strip()
    if not text:
        await update.message.reply_text("Пустое сообщение.")
        return ADM_MSG_STATE
    chat_u = get_chat_id(uid) or uid
    save_message(oid, update.effective_user.id, "admin", text)
    try:
        await context.bot.send_message(
            chat_u,
            f"📨 <b>Оператор</b> по заявке #{oid}:\n\n{text}",
            parse_mode="HTML",
        )
        await update.message.reply_text("✅ Сообщение отправлено клиенту.")
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка отправки: {e}")
    context.user_data.pop("adm_reply_uid", None)
    context.user_data.pop("adm_reply_oid", None)
    return ConversationHandler.END


async def adm_msg_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("adm_reply_uid", None)
    context.user_data.pop("adm_reply_oid", None)
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END


def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("rates", rates_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("pending", pending_cmd))
    app.add_handler(CallbackQueryHandler(admin_accept_cancel, pattern=r"^adm:[ax]:"))
    app.add_handler(
        ConversationHandler(
            entry_points=[CallbackQueryHandler(adm_msg_start, pattern=r"^adm:m:")],
            states={
                ADM_MSG_STATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, adm_msg_send)],
            },
            fallbacks=[CommandHandler("cancel", adm_msg_cancel)],
            per_message=False,
        )
    )
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_webapp), group=-1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info("Основной бот запущен...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
