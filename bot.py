import os
import sqlite3
import random
from datetime import datetime, timedelta
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# --- База данных ---
conn = sqlite3.connect('banana.db', check_same_thread=False)
cursor = conn.cursor()

# Таблица пользователей
cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        size REAL DEFAULT 0.0,
        last_banan TIMESTAMP
    )
''')

# Таблица для топа по чатам (группам)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS chat_stats (
        chat_id INTEGER,
        user_id INTEGER,
        size REAL DEFAULT 0.0,
        PRIMARY KEY (chat_id, user_id)
    )
''')

# Таблица для промокодов (обновлённая)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS promocodes (
        code TEXT PRIMARY KEY,
        amount REAL,
        max_uses INTEGER DEFAULT 1,
        used_count INTEGER DEFAULT 0,
        used_by TEXT DEFAULT '',
        created_at TIMESTAMP
    )
''')
conn.commit()

def get_user(user_id, username="", first_name=""):
    cursor.execute('SELECT size, last_banan FROM users WHERE user_id = ?', (user_id,))
    result = cursor.fetchone()
    if result:
        return {'size': result[0], 'last_banan': result[1]}
    else:
        cursor.execute('INSERT INTO users (user_id, username, first_name, size, last_banan) VALUES (?, ?, ?, 0, NULL)', 
                      (user_id, username, first_name))
        conn.commit()
        return {'size': 0.0, 'last_banan': None}

def update_user(user_id, size, username="", first_name=""):
    cursor.execute('UPDATE users SET size = ?, username = ?, first_name = ? WHERE user_id = ?', 
                  (size, username, first_name, user_id))
    conn.commit()

def update_last_banan(user_id):
    cursor.execute('UPDATE users SET last_banan = ? WHERE user_id = ?', 
                  (datetime.now(), user_id))
    conn.commit()

def update_chat_stats(chat_id, user_id, size):
    cursor.execute('''
        INSERT INTO chat_stats (chat_id, user_id, size) 
        VALUES (?, ?, ?)
        ON CONFLICT(chat_id, user_id) 
        DO UPDATE SET size = ?
    ''', (chat_id, user_id, size, size))
    conn.commit()

def get_top_global(limit=10):
    cursor.execute('''
        SELECT user_id, username, first_name, size 
        FROM users 
        ORDER BY size DESC 
        LIMIT ?
    ''', (limit,))
    return cursor.fetchall()

def get_top_chat(chat_id, limit=10):
    cursor.execute('''
        SELECT cs.user_id, u.username, u.first_name, cs.size 
        FROM chat_stats cs
        JOIN users u ON cs.user_id = u.user_id
        WHERE cs.chat_id = ?
        ORDER BY cs.size DESC 
        LIMIT ?
    ''', (chat_id, limit))
    return cursor.fetchall()

def create_promocode(code, amount, max_uses=1):
    cursor.execute('''
        INSERT INTO promocodes (code, amount, max_uses, used_count, created_at) 
        VALUES (?, ?, ?, 0, ?)
    ''', (code, amount, max_uses, datetime.now()))
    conn.commit()

def use_promocode(code, user_id):
    cursor.execute('SELECT amount, max_uses, used_count, used_by FROM promocodes WHERE code = ?', (code,))
    result = cursor.fetchone()
    
    if not result:
        return None, "Промокод не найден!"
    
    amount, max_uses, used_count, used_by = result
    
    # Проверяем, не использовал ли этот пользователь уже промокод
    used_list = used_by.split(',') if used_by else []
    if str(user_id) in used_list:
        return None, "Ты уже использовал этот промокод!"
    
    # Проверяем лимит использований
    if used_count >= max_uses:
        return None, "Этот промокод уже использовал максимальное количество раз!"
    
    # Обновляем промокод
    new_used_by = used_by + f",{user_id}" if used_by else str(user_id)
    cursor.execute('''
        UPDATE promocodes 
        SET used_count = ?, used_by = ? 
        WHERE code = ?
    ''', (used_count + 1, new_used_by, code))
    conn.commit()
    
    return amount, None

# --- Команды ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = """🍌 Привет! Бананаметр — бот-линейка для групп (чатов)

Раз в час игрок может ввести команду /banan, чтобы увеличить банан 🍌 🍌 🍌

Мои команды — /help"""
    await update.message.reply_text(text)

async def banan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    user_id = user.id
    chat_id = chat.id
    username = user.username or user.first_name
    first_name = user.first_name
    
    user_data = get_user(user_id, username, first_name)
    
    # Проверка времени
    if user_data['last_banan']:
        last_time = datetime.fromisoformat(user_data['last_banan'])
        time_diff = datetime.now() - last_time
        if time_diff < timedelta(hours=1):
            remaining = timedelta(hours=1) - time_diff
            minutes = remaining.seconds // 60
            seconds = remaining.seconds % 60
            
            await update.message.reply_text(
                f"[{user.first_name}](tg://user?id={user_id}), повтори через {minutes} минут {seconds} секунд\n"
                f"Текущий размер - {user_data['size']:.1f} см. 🍌",
                parse_mode='Markdown'
            )
            return
    
    # Рандомный рост от -5 до +20
    growth = round(random.uniform(-5, 20), 1)
    new_size = round(user_data['size'] + growth, 1)
    if new_size < 0:
        new_size = 0
    
    update_user(user_id, new_size, username, first_name)
    update_last_banan(user_id)
    update_chat_stats(chat_id, user_id, new_size)
    
    # Форматируем сообщение
    if growth >= 0:
        await update.message.reply_text(
            f"[{user.first_name}](tg://user?id={user_id}), твой банан вырос на {growth} см!\n"
            f"Текущий размер - {new_size} см! 🍌",
            parse_mode='Markdown'
        )
    else:
        await update.message.reply_text(
            f"[{user.first_name}](tg://user?id={user_id}), твой банан уменьшился на {abs(growth)} см!\n"
            f"Текущий размер - {new_size} см! 🍌",
            parse_mode='Markdown'
        )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = """🍌 Команды бота:

/banan - начать игру или увеличить банан
/promo [код] - активировать промокод
/top - топ игроков и групп
/help - помощь по боту

Больше функций открываются при добавлении бота в группу (чат)"""
    await update.message.reply_text(text)

async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    top_users = get_top_global(10)
    
    if not top_users or all(t[3] == 0 for t in top_users):
        await update.message.reply_text("🍌 ТОП лучших игроков:\n\nЧтобы попасть в этот список, начните игру с помощью команды /banan")
        return
    
    text = "🍌 ТОП лучших игроков:\n\n"
    for i, (user_id, username, first_name, size) in enumerate(top_users, 1):
        name = username if username else first_name
        if not name:
            name = f"User_{user_id}"
        text += f"{i}. {name} - {size} см.\n"
    
    await update.message.reply_text(text)

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    chat_id = chat.id
    
    # Проверяем, что это группа
    if chat.type not in ["group", "supergroup"]:
        await update.message.reply_text("❌ Эта команда работает только в группах!")
        return
    
    top_users = get_top_chat(chat_id, 10)
    
    if not top_users or all(t[3] == 0 for t in top_users):
        await update.message.reply_text("🍌 Топ-10 игроков чата:\n\nПока никто не играл. Начните с /banan!")
        return
    
    text = "🍌 Топ-10 игроков чата:\n\n"
    for i, (user_id, username, first_name, size) in enumerate(top_users, 1):
        name = username if username else first_name
        if not name:
            name = f"User_{user_id}"
        text += f"{i}. {name} - {size} см.\n"
    
    await update.message.reply_text(text)

async def promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id
    username = user.username or user.first_name
    first_name = user.first_name
    
    # Проверяем, что ввели код
    if not context.args:
        await update.message.reply_text("❌ Использование: /promo [код]\nПример: /promo BANANA100")
        return
    
    code = context.args[0].upper()
    
    # Активируем промокод
    amount, error = use_promocode(code, user_id)
    
    if error:
        await update.message.reply_text(f"❌ {error}")
        return
    
    # Добавляем сантиметры
    user_data = get_user(user_id, username, first_name)
    new_size = round(user_data['size'] + amount, 1)
    update_user(user_id, new_size, username, first_name)
    
    # Обновляем статистику чата (если есть)
    if update.effective_chat.type in ["group", "supergroup"]:
        update_chat_stats(update.effective_chat.id, user_id, new_size)
    
    await update.message.reply_text(
        f"🎉 [{user.first_name}](tg://user?id={user_id}), ты активировал промокод {code}!\n"
        f"Ты получил +{amount} см!\n"
        f"Текущий размер - {new_size} см! 🍌",
        parse_mode='Markdown'
    )

# --- Команда для создания промокодов (только для тебя, админа) ---
async def create_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Только для твоего Telegram ID (замени на свой)
    ADMIN_ID = 1755334942
    
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав для создания промокодов!")
        return
    
    if len(context.args) < 2:
        await update.message.reply_text("❌ Использование: /createpromo [код] [сантиметры] [макс_использований]\n"
                                       "Пример: /createpromo BANANA100 100 5\n"
                                       "Если не указать макс_использований, будет 1")
        return
    
    code = context.args[0].upper()
    try:
        amount = float(context.args[1])
    except:
        await update.message.reply_text("❌ Сантиметры должны быть числом!")
        return
    
    # Лимит использований (по умолчанию 1)
    max_uses = 1
    if len(context.args) >= 3:
        try:
            max_uses = int(context.args[2])
        except:
            await update.message.reply_text("❌ Максимум использований должно быть целым числом!")
            return
    
    create_promocode(code, amount, max_uses)
    
    uses_text = f"раз (максимум {max_uses} использований)" if max_uses > 1 else "раз"
    await update.message.reply_text(f"✅ Промокод создан!\n"
                                   f"Код: {code}\n"
                                   f"Награда: {amount} см.\n"
                                   f"Лимит: {max_uses} {uses_text}")

# --- Команда для просмотра всех промокодов (админ) ---
async def list_promos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ADMIN_ID = 1755334942 
    
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав!")
        return
    
    cursor.execute('SELECT code, amount, max_uses, used_count FROM promocodes ORDER BY created_at DESC')
    promos = cursor.fetchall()
    
    if not promos:
        await update.message.reply_text("📭 Промокодов пока нет")
        return
    
    text = "📋 Список промокодов:\n\n"
    for code, amount, max_uses, used_count in promos:
        text += f"🔹 {code} — {amount} см. (использован {used_count}/{max_uses})\n"
    
    await update.message.reply_text(text)

# --- Запуск ---
def main():
    token = os.environ.get("8208368401:AAFBWu0k2a4Y1NLB0xwPj3hHitIfJ7QsdIc")
    if not token:
        print("Ошибка: не найден 8208368401:AAFBWu0k2a4Y1NLB0xwPj3hHitIfJ7QsdIc)
        return
    
    app = Application.builder().token(token).build()

# Команды
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("banan", banan))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("top", top_command))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("promo", promo))
    app.add_handler(CommandHandler("createpromo", create_promo))
    app.add_handler(CommandHandler("listpromos", list_promos))  # Просмотр всех промокодов
    
    print("🍌 Бананаметр бот запущен!")
    app.run_polling()

if name == "main":
    main()