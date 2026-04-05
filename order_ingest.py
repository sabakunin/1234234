#!/usr/bin/env python3
"""
Локальный приём заявок в SQLite (тот же orders.db, что у bot.py / admin_bot.py).
Укажите URL в Vercel: ORDER_WEBHOOK_URL=https://ваш-сервер:8787/ingest

  set ORDER_WEBHOOK_SECRET=случайная_строка
  set DB_PATH=orders.db
  python order_ingest.py

Проксируйте 8787 через nginx + HTTPS. Без HTTPS Vercel может не достучаться.
"""
import json
import os
import sqlite3
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer


DB_PATH = os.environ.get("DB_PATH", "orders.db")
SECRET = os.environ.get("ORDER_WEBHOOK_SECRET", "")


def now():
    return datetime.now().strftime("%d.%m.%Y %H:%M")


def save_order_row(data, user_id, username, user_name):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO orders
            (order_id,user_id,username,user_name,coin,amount,rate,total,
             wallet,phone,full_name,card,bank,status,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',?)
            """,
            (
                str(data.get("order_id", "")),
                int(user_id),
                username or "",
                user_name or "",
                data.get("coin", "USDT"),
                float(data.get("amount", 0)),
                float(data.get("rate", 0)),
                float(str(data.get("total", 0)).replace(",", ".")),
                data.get("wallet", ""),
                data.get("phone", ""),
                data.get("name", ""),
                data.get("card", ""),
                data.get("bank", ""),
                now(),
            ),
        )


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path.rstrip("/") != "/ingest":
            self.send_error(404)
            return
        if SECRET:
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {SECRET}":
                self.send_error(403)
                return
        try:
            ln = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(ln) or b"{}")
        except Exception:
            self.send_error(400)
            return
        if body.get("type") != "new_order":
            self.send_response(200)
            self.end_headers()
            return
        uid = body.get("telegram_user_id")
        if uid is None:
            self.send_error(400, "telegram_user_id")
            return
        try:
            save_order_row(
                body,
                int(uid),
                body.get("telegram_username", ""),
                body.get("telegram_first_name", ""),
            )
        except Exception as e:
            self.send_error(500, str(e))
            return
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                user_id INTEGER,
                username TEXT DEFAULT '',
                user_name TEXT DEFAULT '',
                coin TEXT,
                amount REAL,
                rate REAL,
                total REAL,
                wallet TEXT,
                phone TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                card TEXT DEFAULT '',
                bank TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                created_at TEXT,
                closed_at TEXT
            );
            """
        )
    port = int(os.environ.get("PORT", "8787"))
    print(f"order_ingest http://0.0.0.0:{port}/ingest  DB={DB_PATH}")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
