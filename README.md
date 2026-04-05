# 🚀 Крипто-обменник Telegram Mini App

## Структура файлов

```
├── index.html        ← Фронтенд (Mini App)
├── bot.py            ← Telegram бот
├── bot-requirements.txt  ← Зависимости Python (боты / Docker)
└── README.md
```

---

## ⚙️ Шаг 1 — Создать бота

1. Открой [@BotFather](https://t.me/BotFather) в Telegram
2. Напиши `/newbot` и следуй инструкции
3. Скопируй **BOT_TOKEN**
4. В `bot.py` вставь токен: `BOT_TOKEN = "1234567890:AAHxxxxxxxx"`

---

## 🌐 Шаг 2 — Залить index.html на хостинг

Mini App **обязательно** должен быть на **HTTPS**. Варианты:

### Вариант A: GitHub Pages (бесплатно)
1. Создай репозиторий на GitHub
2. Залей `index.html`
3. Settings → Pages → Source: main / root
4. Получишь URL: `https://username.github.io/repo-name/`

### Вариант B: Vercel (бесплатно, быстро)
1. Иди на [vercel.com](https://vercel.com)
2. New Project → загрузи папку с `index.html`
3. Deploy → получишь URL типа `https://project.vercel.app`

### Вариант C: Netlify (бесплатно)
1. Иди на [netlify.com](https://netlify.com)
2. Перетащи папку с `index.html` в интерфейс
3. Получишь URL типа `https://project.netlify.app`

---

## 🔗 Шаг 3 — Зарегистрировать Mini App

1. В @BotFather напиши `/newapp`
2. Выбери своего бота
3. Дай название приложению
4. Вставь URL твоего `index.html`
5. Скопируй ссылку вида: `https://t.me/username/appname`

В `bot.py` замени:
```python
MINI_APP_URL = "https://ТВОЙ_ДОМЕН.com"
```

---

## 🤖 Шаг 4 — Запустить бота

### Локально (для теста):
```bash
pip install -r bot-requirements.txt
python bot.py
```

### На хостинге (например, Railway.app — бесплатно):
1. Зайди на [railway.app](https://railway.app)
2. New Project → Deploy from GitHub
3. Добавь переменную среды: `BOT_TOKEN=твой_токен`
4. Либо просто закачай файлы и запусти

### На VPS:
```bash
pip install -r bot-requirements.txt
nohup python bot.py &
```

---

## 📱 Как работает

- Пользователь открывает бота → жмёт кнопку **"Открыть обменник"**
- Открывается Mini App (`index.html`) прямо внутри Telegram
- Telegram автоматически передаёт данные пользователя (имя) в приложение
- Приложение работает полностью на фронтенде

---

## 🛠 Настройка курсов

Курсы USDT и TON настраиваются в `index.html` в объекте `rates` (строка ~330):

```javascript
const rates = { usdt: 86.50, ton: 107.13 };
const dynRates = {
  usdt: [
    [0,   23,  84.77],
    [23,  34,  85.64],
    [34,  150, 86.50],
    [150, 300, 86.93],
    [300, Infinity, 87.36]
  ],
  ton: [[0, Infinity, 107.13]]
};
```

Формат: `[от_суммы, до_суммы, курс_в_рублях]`

---

## ✅ Готово!

Открывай бота в Telegram и пользуйся 🎉
