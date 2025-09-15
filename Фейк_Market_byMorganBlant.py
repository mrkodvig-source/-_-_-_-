"""
Реализация: pyTelegramBotAPI (telebot) + sqlite3
Настроить переменные в разделе CONFIG
"""

import os
import sqlite3
import random
import string
import time
import threading
from datetime import datetime
import telebot
from telebot import types

# ===== CONFIG =====
BOT_TOKEN = os.getenv('BOT_TOKEN') or 'Ваш токен'
ADMIN_ID = int(os.getenv('ADMIN_ID') or 'Ваш айди')  # ваш telegram id
BOT_USERNAME = os.getenv('BOT_USERNAME') or 'YourBotUsername'  # без @
YOOMONEY = os.getenv('YOOMONEY') or '41001234567890'
CRYPTOBOT_LINK = os.getenv('CRYPTOBOT') or 'https://t.me/CryptoBot'
SUPPORT_USERNAME = os.getenv('SUPPORT_USERNAME') or 'support_username'  # без @
DB_PATH = 'market_telebot.db'

bot = telebot.TeleBot(BOT_TOKEN)

# ===== DB setup =====

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        balance REAL DEFAULT 0,
        trxid TEXT,
        referred_by INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS platforms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform_id INTEGER,
        title TEXT,
        description TEXT,
        price REAL,
        available INTEGER DEFAULT 1,
        FOREIGN KEY(platform_id) REFERENCES platforms(id)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        item_id INTEGER,
        type TEXT,
        amount REAL,
        status TEXT,
        created_at TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS promo_codes (
        code TEXT PRIMARY KEY,
        amount REAL,
        uses_left INTEGER,
        max_uses INTEGER,
        created_by INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS promo_activations (
        code TEXT,
        user_id INTEGER,
        activated_at TEXT,
        PRIMARY KEY(code, user_id)
    )''')
    conn.commit()
    conn.close()

init_db()

# Seed platforms if empty
conn = sqlite3.connect(DB_PATH)
c = conn.cursor()
c.execute('SELECT COUNT(*) FROM platforms')
if c.fetchone()[0] == 0:
    for p in ['Steam', 'Mobile legend', 'BDO', '4game']:
        try:
            c.execute('INSERT INTO platforms(name) VALUES (?)', (p,))
        except:
            pass
    conn.commit()
conn.close()

# ===== Utilities =====

def get_conn():
    return sqlite3.connect(DB_PATH)


def ensure_user(user_id, referred_by=None):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT user_id FROM users WHERE user_id=?', (user_id,))
    if not cur.fetchone():
        trx = generate_trx(user_id)
        cur.execute('INSERT INTO users(user_id, trxid, referred_by) VALUES (?, ?, ?)', (user_id, trx, referred_by))
        conn.commit()
    conn.close()


def generate_trx(user_id):
    suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f'TRX{user_id}{suffix}'

# Simple state storage for admin flows and user flows
STATES = {}
# example: STATES[user_id] = {'state': 'adding_platform', 'data': {...}}

# ===== Keyboards =====

def main_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row('👤 Профиль')
    kb.row('🛒 Каталог', '🎟️ Активировать промокод')
    kb.row('✉️ Оставить отзыв', '🛠️ Поддержка')
    return kb


def profile_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row('💳 Пополнить баланс')
    kb.row('⬅️ В главное меню')
    return kb

# ===== Handlers =====

@bot.message_handler(commands=['start'])
def handle_start(message):
    args = message.text.split()
    referred_by = None
    # support start with: /start ref_<id> or t.me/Bot?start=ref_<id>
    if len(args) > 1:
        arg = args[1]
        if arg.startswith('ref_'):
            try:
                referred_by = int(arg.split('_',1)[1])
            except:
                referred_by = None
    else:
        # also check deep link in message.entities could be parsed but common clients pass args as one word
        pass
    ensure_user(message.from_user.id, referred_by)
    bot.send_message(message.chat.id, f'Привет, {message.from_user.first_name}! 👋\nЯ — Маркет игровых аккаунтов. Выберите опцию в меню:', reply_markup=main_keyboard())

@bot.message_handler(func=lambda m: m.text == '⬅️ В главное меню')
def back_to_main(message):
    bot.send_message(message.chat.id, 'Возвращаемся в главное меню.', reply_markup=main_keyboard())

@bot.message_handler(func=lambda m: m.text == '👤 Профиль')
def profile(message):
    ensure_user(message.from_user.id)
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT balance, trxid, referred_by FROM users WHERE user_id=?', (message.from_user.id,))
    row = cur.fetchone(); conn.close()
    balance, trx, referred_by = row
    referral_link = f'https://t.me/{BOT_USERNAME}?start=ref_{message.from_user.id}'
    text = (
        f'👤 Профиль\n\nБаланс: {balance:.2f} ₽\nУникальный TRXid: {trx}\n\n'
        f'Реферальная ссылка: {referral_link}\n' 
        f'Если по вашей ссылке пригласят пользователя и он пополнит баланс — вы получите 30% от пополнения. 🎁'
    )
    bot.send_message(message.chat.id, text, reply_markup=profile_keyboard())

@bot.message_handler(func=lambda m: m.text == '💳 Пополнить баланс')
def top_up(message):
    ensure_user(message.from_user.id)
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT trxid FROM users WHERE user_id=?', (message.from_user.id,))
    trx = cur.fetchone()[0]
    conn.close()
    text = (f'💳 Пополнение баланса\n\nЮMoney: {YOOMONEY}\nИли оплата через CryptoBot: {CRYPTOBOT_LINK}\n\n'
            f'Важно: для корректного пополнения укажите в комментарии платежа ваш TRXid: {trx}\n\n'
            'После оплаты нажмите кнопку ниже — администратор проверит платёж.')
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('✅ Я оплатил', callback_data='topup_paid'))
    bot.send_message(message.chat.id, text, reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data == 'topup_paid')
def topup_paid_callback(c):
    # create topup order
    ensure_user(c.from_user.id)
    conn = get_conn(); cur = conn.cursor()
    cur.execute('INSERT INTO orders(user_id, item_id, type, amount, status, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                (c.from_user.id, None, 'topup', None, 'pending', datetime.utcnow().isoformat()))
    order_id = cur.lastrowid
    conn.commit(); conn.close()
    bot.answer_callback_query(c.id, 'Заявка на пополнение отправлена администратору.')
    bot.send_message(ADMIN_ID, f'Новая заявка на пополнение: order_id={order_id} от @{c.from_user.username} ({c.from_user.id}). Проверьте платёж.')

@bot.message_handler(func=lambda m: m.text == '✉️ Оставить отзыв')
def leave_review(message):
    bot.send_message(message.chat.id, 'Напишите ваш отзыв в чат. Я перешлю его администратору.')
    STATES[message.from_user.id] = {'state': 'waiting_review'}

@bot.message_handler(func=lambda m: m.text == '🛠️ Поддержка')
def support(message):
    bot.send_message(message.chat.id, f'Для связи с поддержкой пишите: @{SUPPORT_USERNAME}')

# Promo activation
@bot.message_handler(func=lambda m: m.text == '🎟️ Активировать промокод')
def promo_start(message):
    bot.send_message(message.chat.id, 'Введите промокод, который вы получили:')
    STATES[message.from_user.id] = {'state': 'promo_wait_code'}

# Catalog
@bot.message_handler(func=lambda m: m.text == '🛒 Каталог')
def show_catalog(message):
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT id, name FROM platforms')
    rows = cur.fetchall(); conn.close()
    if not rows:
        bot.send_message(message.chat.id, 'Каталог пуст. Попросите администратора добавить площадки и товары.')
        return
    kb = types.InlineKeyboardMarkup()
    for r in rows:
        kb.add(types.InlineKeyboardButton(f'📁 {r[1]}', callback_data=f'platform_{r[0]}'))
    bot.send_message(message.chat.id, 'Выберите площадку:', reply_markup=kb)

# Admin: /admin
@bot.message_handler(commands=['admin'])
def admin_menu(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, 'Доступ запрещён.')
        return
    kb = types.InlineKeyboardMarkup()
    kb.row(types.InlineKeyboardButton('➕ Добавить площадку', callback_data='admin_add_platform'),
           types.InlineKeyboardButton('➖ Удалить площадку', callback_data='admin_del_platform'))
    kb.row(types.InlineKeyboardButton('➕ Добавить товар', callback_data='admin_add_item'),
           types.InlineKeyboardButton('➖ Удалить товар', callback_data='admin_del_item'))
    kb.row(types.InlineKeyboardButton('🎟️ Выдать промокод', callback_data='admin_create_promo'),
           types.InlineKeyboardButton('📦 Просмотр заявок', callback_data='admin_view_orders'))
    bot.send_message(message.chat.id, 'Админ-меню:', reply_markup=kb)

# Callback query handler
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    user_id = call.from_user.id
    data = call.data

    # Platform selection
    if data.startswith('platform_'):
        pid = int(data.split('_',1)[1])
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT id, title, price, available FROM items WHERE platform_id=?', (pid,))
        items = cur.fetchall(); conn.close()
        if not items:
            bot.answer_callback_query(call.id, 'В этой категории ещё нет товаров.')
            return
        kb = types.InlineKeyboardMarkup()
        for it in items:
            available = '✅' if it[3] else '❌'
            kb.add(types.InlineKeyboardButton(f'{available} {it[1]} — {it[2]:.2f} ₽', callback_data=f'item_{it[0]}'))
        bot.send_message(call.message.chat.id, 'Выберите товар:', reply_markup=kb)
        bot.answer_callback_query(call.id)
        return

    # Item view
    if data.startswith('item_'):
        item_id = int(data.split('_',1)[1])
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT title, description, price, available FROM items WHERE id=?', (item_id,))
        it = cur.fetchone(); conn.close()
        if not it:
            bot.answer_callback_query(call.id, 'Товар не найден', show_alert=True); return
        title, desc, price, available = it
        status = 'В наличии' if available else 'Нет в наличии'
        text = f'🧾 {title}\n\n{desc}\n\nЦена: {price:.2f} ₽\nСтатус: {status}'
        kb = types.InlineKeyboardMarkup()
        if available:
            kb.add(types.InlineKeyboardButton('🛒 Купить', callback_data=f'buy_{item_id}'))
        bot.send_message(call.message.chat.id, text, reply_markup=kb)
        bot.answer_callback_query(call.id)
        return

    # Buy flow
    if data.startswith('buy_'):
        item_id = int(data.split('_',1)[1])
        ensure_user(call.from_user.id)
        conn = get_conn(); cur = conn.cursor()
        cur.execute('INSERT INTO orders(user_id, item_id, type, amount, status, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                    (call.from_user.id, item_id, 'purchase', None, 'checking', datetime.utcnow().isoformat()))
        order_id = cur.lastrowid
        conn.commit(); conn.close()
        bot.answer_callback_query(call.id, 'Заявка создана, аккаунт проверяется...')
        # run delayed sequence in thread so we don't block
        threading.Thread(target=purchase_sequence, args=(call.message.chat.id, item_id, order_id), daemon=True).start()
        return

    # After purchase: пользователь нажал "Я оплатил"
    if data.startswith('paid_order_'):
        order_id = int(data.split('_',2)[2])
        conn = get_conn(); cur = conn.cursor()
        cur.execute('UPDATE orders SET status=? WHERE id=?', ('paid_waiting', order_id))
        conn.commit(); conn.close()
        bot.answer_callback_query(call.id, 'Спасибо, администрация проверит оплату.')
        # notify admin
        bot.send_message(ADMIN_ID, f'Платёж ожидает проверки. Order #{order_id} от @{call.from_user.username} ({call.from_user.id}).')
        return

    # Topup paid by user
    if data == 'topup_paid' or data == 'topup_paid':
        # handled elsewhere (callback_data 'topup_paid' created in top_up)
        bot.answer_callback_query(call.id)
        return

    # Admin callbacks
    if data == 'admin_add_platform' and user_id == ADMIN_ID:
        bot.answer_callback_query(call.id)
        bot.send_message(user_id, 'Отправьте название новой площадки (пример: Steam):')
        STATES[user_id] = {'state': 'admin_adding_platform'}
        return

    if data == 'admin_del_platform' and user_id == ADMIN_ID:
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT id, name FROM platforms')
        rows = cur.fetchall(); conn.close()
        if not rows:
            bot.answer_callback_query(call.id, 'Площадок нет.'); return
        kb = types.InlineKeyboardMarkup()
        for r in rows:
            kb.add(types.InlineKeyboardButton(r[1], callback_data=f'admin_del_platform_{r[0]}'))
        bot.send_message(user_id, 'Выберите площадку для удаления:', reply_markup=kb)
        bot.answer_callback_query(call.id)
        return

    if data.startswith('admin_del_platform_') and user_id == ADMIN_ID:
        pid = int(data.split('_',3)[3])
        conn = get_conn(); cur = conn.cursor()
        cur.execute('DELETE FROM platforms WHERE id=?', (pid,))
        # also delete items
        cur.execute('DELETE FROM items WHERE platform_id=?', (pid,))
        conn.commit(); conn.close()
        bot.answer_callback_query(call.id, 'Площадка и связанные товары удалены.')
        return

    if data == 'admin_add_item' and user_id == ADMIN_ID:
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT id, name FROM platforms')
        rows = cur.fetchall(); conn.close()
        if not rows:
            bot.answer_callback_query(call.id, 'Сначала добавьте площадку.'); return
        kb = types.InlineKeyboardMarkup()
        for r in rows:
            kb.add(types.InlineKeyboardButton(r[1], callback_data=f'admin_add_item_pl_{r[0]}'))
        bot.send_message(user_id, 'Выберите площадку для товара:', reply_markup=kb)
        bot.answer_callback_query(call.id)
        return

    if data.startswith('admin_add_item_pl_') and user_id == ADMIN_ID:
        pl_id = int(data.split('_',4)[4])
        STATES[user_id] = {'state': 'admin_adding_item', 'data': {'pl_id': pl_id, 'step': 'title'}}
        bot.send_message(user_id, 'Отправьте название товара:')
        bot.answer_callback_query(call.id)
        return

    if data.startswith('admin_create_promo') and user_id == ADMIN_ID:
        bot.send_message(user_id, 'Введите код промокода (пример: NEWUSER100):')
        STATES[user_id] = {'state': 'admin_creating_promo', 'data': {}}
        bot.answer_callback_query(call.id)
        return

    if data == 'admin_view_orders' and user_id == ADMIN_ID:
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT id, user_id, item_id, type, amount, status, created_at FROM orders ORDER BY created_at DESC LIMIT 50')
        rows = cur.fetchall(); conn.close()
        if not rows:
            bot.send_message(user_id, 'Заявок нет.')
            bot.answer_callback_query(call.id); return
        for r in rows:
            # For purchases item_id present, for topups item_id NULL
            if r[3] == 'topup':
                txt = f'Order #{r[0]} | user: {r[1]} | TOPUP | status: {r[5]} | created: {r[6]}'
                kb = types.InlineKeyboardMarkup()
                kb.add(types.InlineKeyboardButton('✅ Принять пополнение', callback_data=f'admin_approve_topup_{r[0]}'),
                       types.InlineKeyboardButton('❌ Отклонить', callback_data=f'admin_reject_topup_{r[0]}'))
                bot.send_message(user_id, txt, reply_markup=kb)
            else:
                txt = f'Order #{r[0]} | user: {r[1]} | ITEM {r[2]} | status: {r[5]} | created: {r[6]}'
                kb = types.InlineKeyboardMarkup()
                kb.add(types.InlineKeyboardButton('✅ Подтвердить оплату и выдать', callback_data=f'admin_complete_order_{r[0]}'),
                       types.InlineKeyboardButton('❌ Отклонить', callback_data=f'admin_reject_order_{r[0]}'))
                bot.send_message(user_id, txt, reply_markup=kb)
        bot.answer_callback_query(call.id)
        return

    # Admin approve topup
    if data.startswith('admin_approve_topup_') and user_id == ADMIN_ID:
        oid = int(data.split('_',3)[3])
        STATES[user_id] = {'state': 'admin_approve_topup_amount', 'data': {'order_id': oid}}
        bot.send_message(user_id, f'Введите сумму пополнения для order #{oid} (число в ₽):')
        bot.answer_callback_query(call.id)
        return

    if data.startswith('admin_reject_topup_') and user_id == ADMIN_ID:
        oid = int(data.split('_',3)[3])
        conn = get_conn(); cur = conn.cursor()
        cur.execute('UPDATE orders SET status=? WHERE id=?', ('rejected', oid))
        conn.commit(); conn.close()
        bot.send_message(user_id, f'Заявка #{oid} отклонена.')
        # notify user
        # fetch user
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT user_id FROM orders WHERE id=?', (oid,))
        row = cur.fetchone(); conn.close()
        if row:
            uid = row[0]
            bot.send_message(uid, f'Ваша заявка на пополнение #{oid} отклонена администратором.')
        bot.answer_callback_query(call.id)
        return

    # Admin complete purchase
    if data.startswith('admin_complete_order_') and user_id == ADMIN_ID:
        oid = int(data.split('_',3)[3])
        # ask admin to send account details to user
        STATES[user_id] = {'state': 'admin_complete_order', 'data': {'order_id': oid}}
        bot.send_message(user_id, f'Отправьте данные аккаунта для выдачи пользователю по order #{oid}:')
        bot.answer_callback_query(call.id)
        return

    if data.startswith('admin_reject_order_') and user_id == ADMIN_ID:
        oid = int(data.split('_',3)[3])
        conn = get_conn(); cur = conn.cursor()
        cur.execute('UPDATE orders SET status=? WHERE id=?', ('rejected', oid))
        conn.commit(); conn.close()
        bot.send_message(user_id, f'Заказ #{oid} отклонён.')
        # notify buyer
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT user_id FROM orders WHERE id=?', (oid,))
        row = cur.fetchone(); conn.close()
        if row:
            bot.send_message(row[0], f'Ваш заказ #{oid} отклонён администрацией.')
        bot.answer_callback_query(call.id)
        return

    # Delete item
    if data == 'admin_del_item' and user_id == ADMIN_ID:
        conn = get_conn(); cur = conn.cursor()
        cur.execute('SELECT id, title FROM items')
        rows = cur.fetchall(); conn.close()
        if not rows:
            bot.answer_callback_query(call.id, 'Товаров нет.'); return
        kb = types.InlineKeyboardMarkup()
        for r in rows:
            kb.add(types.InlineKeyboardButton(r[1], callback_data=f'admin_del_item_{r[0]}'))
        bot.send_message(user_id, 'Выберите товар для удаления:', reply_markup=kb)
        bot.answer_callback_query(call.id)
        return

    if data.startswith('admin_del_item_') and user_id == ADMIN_ID:
        iid = int(data.split('_',3)[3])
        conn = get_conn(); cur = conn.cursor()
        cur.execute('DELETE FROM items WHERE id=?', (iid,))
        conn.commit(); conn.close()
        bot.answer_callback_query(call.id, 'Товар удалён.')
        return

    # admin approve topup amount submit handled in message handler via STATES
    bot.answer_callback_query(call.id)


# Purchase sequence (delayed messages)

def purchase_sequence(chat_id, item_id, order_id):
    msg = bot.send_message(chat_id, 'Заявка создана, аккаунт проверяется...')
    time.sleep(2)
    try:
        bot.edit_message_text('Аккаунт валидный, переходим к оплате.', chat_id, msg.message_id)
    except Exception:
        bot.send_message(chat_id, 'Аккаунт валидный, переходим к оплате.')
    time.sleep(2)
    conn = get_conn(); cur = conn.cursor()
    cur.execute('SELECT title, price FROM items WHERE id=?', (item_id,))
    it = cur.fetchone(); conn.close()
    if not it:
        bot.send_message(chat_id, 'Ошибка: товар не найден.')
        return
    title, price = it
    pay_text = (f'Оплата за товар: {title}\nСумма: {price:.2f} ₽\n\n'
                f'Оплатите на ЮMoney: {YOOMONEY}\nИли через CryptoBot: {CRYPTOBOT_LINK}\n\n'
                'Для корректного проведения платежа укажите в комментарии TRXid вашего профиля (его можно посмотреть в Профиле).')
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('✅ Я оплатил', callback_data=f'paid_order_{order_id}'))
    bot.send_message(chat_id, pay_text, reply_markup=kb)

# Message handler for states and general
@bot.message_handler(func=lambda m: True)
def general_handler(message):
    uid = message.from_user.id
    txt = message.text
    # If user in state
    st = STATES.get(uid)
    if st:
        state = st.get('state')
        if state == 'waiting_review':
            # forward review to admin
            bot.send_message(ADMIN_ID, f'Отзыв от @{message.from_user.username} ({uid}):\n\n{txt}')
            bot.send_message(uid, 'Спасибо! Ваш отзыв отправлен администратору.')
            STATES.pop(uid, None)
            return
        if state == 'promo_wait_code':
            code = txt.strip().upper()
            conn = get_conn(); cur = conn.cursor()
            cur.execute('SELECT amount, uses_left FROM promo_codes WHERE code=?', (code,))
            row = cur.fetchone()
            if not row:
                bot.send_message(uid, 'Промокод не найден или недействителен.')
                STATES.pop(uid, None)
                conn.close(); return
            amount, uses_left = row
            cur.execute('SELECT 1 FROM promo_activations WHERE code=? AND user_id=?', (code, uid))
            if cur.fetchone():
                bot.send_message(uid, 'Вы уже активировали этот промокод ранее.')
                STATES.pop(uid, None); conn.close(); return
            if uses_left <= 0:
                bot.send_message(uid, 'У этого промокода закончились активации.')
                STATES.pop(uid, None); conn.close(); return
            # apply promo
            cur.execute('UPDATE promo_codes SET uses_left=uses_left-1 WHERE code=?', (code,))
            cur.execute('INSERT INTO promo_activations(code, user_id, activated_at) VALUES (?, ?, ?)', (code, uid, datetime.utcnow().isoformat()))
            cur.execute('UPDATE users SET balance=balance+? WHERE user_id=?', (amount, uid))
            conn.commit(); conn.close()
            bot.send_message(uid, f'Промокод активирован! На ваш баланс зачислено {amount:.2f} ₽. 🎉')
            STATES.pop(uid, None)
            return
        # Admin states
        if state == 'admin_adding_platform' and uid == ADMIN_ID:
            name = txt.strip()
            conn = get_conn(); cur = conn.cursor()
            try:
                cur.execute('INSERT INTO platforms(name) VALUES (?)', (name,))
                conn.commit(); bot.send_message(uid, f'Площадка "{name}" добавлена.')
            except sqlite3.IntegrityError:
                bot.send_message(uid, 'Площадка с таким именем уже существует.')
            conn.close(); STATES.pop(uid, None); return
        if state == 'admin_adding_item' and uid == ADMIN_ID:
            data = st.get('data', {})
            step = data.get('step')
            if step == 'title':
                data['title'] = txt.strip(); data['step'] = 'desc'
                STATES[uid]['data'] = data
                bot.send_message(uid, 'Отправьте описание товара:')
                return
            elif step == 'desc':
                data['desc'] = txt.strip(); data['step'] = 'price'
                STATES[uid]['data'] = data
                bot.send_message(uid, 'Укажите цену (только число):')
                return
            elif step == 'price':
                try:
                    price = float(txt.strip())
                except:
                    bot.send_message(uid, 'Неверный формат цены. Попробуйте ещё раз (только число).')
                    return
                pl_id = data.get('pl_id')
                title = data.get('title'); desc = data.get('desc')
                conn = get_conn(); cur = conn.cursor()
                cur.execute('INSERT INTO items(platform_id, title, description, price) VALUES (?, ?, ?, ?)', (pl_id, title, desc, price))
                conn.commit(); conn.close()
                bot.send_message(uid, 'Товар добавлен в каталог.')
                STATES.pop(uid, None); return
        if state == 'admin_creating_promo' and uid == ADMIN_ID:
            # first step: code
            code = txt.strip().upper()
            STATES[uid] = {'state': 'admin_creating_promo_amount', 'data': {'code': code}}
            bot.send_message(uid, 'Укажите сумму (в ₽):')
            return
        if state == 'admin_creating_promo_amount' and uid == ADMIN_ID:
            try:
                amount = float(txt.strip())
            except:
                bot.send_message(uid, 'Неверный формат суммы. Попробуйте ещё раз.'); return
            STATES[uid] = {'state': 'admin_creating_promo_uses', 'data': {'code': st['data']['code'], 'amount': amount}}
            bot.send_message(uid, 'Укажите максимальное количество активаций (целое число):')
            return
        if state == 'admin_creating_promo_uses' and uid == ADMIN_ID:
            try:
                uses = int(txt.strip())
            except:
                bot.send_message(uid, 'Неверный формат. Введите целое число.'); return
            data = st['data']
            code = data['code']; amount = data['amount']
            conn = get_conn(); cur = conn.cursor()
            try:
                cur.execute('INSERT INTO promo_codes(code, amount, uses_left, max_uses, created_by) VALUES (?, ?, ?, ?, ?)', (code, amount, uses, uses, uid))
                conn.commit(); bot.send_message(uid, f'Промокод {code} создан на сумму {amount:.2f} ₽, активаций: {uses}.')
            except sqlite3.IntegrityError:
                bot.send_message(uid, 'Промокод с таким кодом уже существует.')
            conn.close(); STATES.pop(uid, None); return
        if state == 'admin_approve_topup_amount' and uid == ADMIN_ID:
            try:
                amount = float(txt.strip())
            except:
                bot.send_message(uid, 'Неверный формат суммы. Попробуйте ещё раз.'); return
            order_id = st['data']['order_id']
            conn = get_conn(); cur = conn.cursor()
            cur.execute('SELECT user_id FROM orders WHERE id=?', (order_id,))
            row = cur.fetchone()
            if not row:
                bot.send_message(uid, 'Заявка не найдена.'); conn.close(); STATES.pop(uid, None); return
            user_id = row[0]
            # update order
            cur.execute('UPDATE orders SET status=?, amount=? WHERE id=?', ('completed', amount, order_id))
            # add to user balance
            cur.execute('UPDATE users SET balance = balance + ? WHERE user_id=?', (amount, user_id))
            # referral bonus 30%
            cur.execute('SELECT referred_by FROM users WHERE user_id=?', (user_id,))
            r = cur.fetchone()
            if r and r[0]:
                ref = r[0]
                bonus = round(amount * 0.3, 2)
                cur.execute('UPDATE users SET balance = balance + ? WHERE user_id=?', (bonus, ref))
                bot.send_message(ref, f'Вы получили {bonus:.2f} ₽ реферального бонуса (30%) от пополнения пользователя {user_id}.')
            conn.commit(); conn.close()
            bot.send_message(uid, f'Зачислено {amount:.2f} ₽ пользователю (order #{order_id}).')
            bot.send_message(user_id, f'Ваше пополнение на {amount:.2f} ₽ подтверждено администратором. Баланс обновлён.')
            STATES.pop(uid, None); return
        if state == 'admin_complete_order' and uid == ADMIN_ID:
            order_id = st['data']['order_id']
            account_text = txt.strip()
            conn = get_conn(); cur = conn.cursor()
            # mark order completed
            cur.execute('UPDATE orders SET status=? WHERE id=?', ('completed', order_id))
            # fetch buyer
            cur.execute('SELECT user_id FROM orders WHERE id=?', (order_id,))
            row = cur.fetchone()
            conn.commit(); conn.close()
            if row:
                buyer = row[0]
                bot.send_message(buyer, f'✅ Ваш заказ #{order_id} выполнен. Данные аккаунта:\n\n{account_text}')
                bot.send_message(uid, f'Заказ #{order_id} отмечен как выполненный и данные отправлены пользователю.')
            else:
                bot.send_message(uid, 'Не удалось найти пользователя для этого заказа.')
            STATES.pop(uid, None)
            return

    # If no state matched, default replies or FAQ
    # Simple handler for admin quick commands
    if txt and txt.startswith('/'):  # unknown command
        bot.send_message(message.chat.id, 'Неизвестная команда.')
        return

    # Default
    bot.send_message(message.chat.id, 'Выберите опцию в меню ⤵️', reply_markup=main_keyboard())


# ===== Start polling =====
if __name__ == '__main__':
    print('Bot started...')
    bot.infinity_polling()
