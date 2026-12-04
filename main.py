import asyncio
import logging
import random
import sqlite3
import time
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
)

# ================= НАСТРОЙКИ БОТА =================
BOT_TOKEN = "9053021536:AAEl41KWdFgWVehVvovRKDokF6su60g8BCU"
ADMIN_IDS = [1467680433]  # ВСТАВЬ СЮДА СВОЙ TELEGRAM ID (можно несколько через запятую)
BOT_USERNAME = "Artik_BET_bot"  # Юзернейм твоего бота без @ (для рефералок)
# ==================================================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ================= БАЗА ДАННЫХ (SQLite) =================
conn = sqlite3.connect("artik_bet.db")
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    balance INTEGER DEFAULT 0,
    referrer_id INTEGER DEFAULT NULL,
    last_bonus INTEGER DEFAULT 0,
    total_deposited INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS promocodes (
    code TEXT PRIMARY KEY,
    reward INTEGER,
    uses_left INTEGER
)
""")
conn.commit()


def get_user(user_id: int, username: str = "Игрок", referrer_id: int = None):
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    if not user:
        cursor.execute(
            "INSERT INTO users (user_id, username, balance, referrer_id) VALUES (?, ?, 0, ?)",
            (user_id, username, referrer_id),
        )
        conn.commit()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = cursor.fetchone()
    return user


def update_balance(user_id: int, amount: int):
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


# ================= СОСТОЯНИЯ (FSM) =================
class AdminStates(StatesGroup):
    waiting_for_give_id = State()
    waiting_for_give_amount = State()
    waiting_for_promo_data = State()
    waiting_for_broadcast = State()


class UserStates(StatesGroup):
    waiting_for_promo = State()
    waiting_for_custom_deposit = State()


# ================= КЛАВИАТУРЫ =================
def main_menu_kb(user_id: int):
    buttons = [
        [KeyboardButton(text="🧊 Ледяные Кейсы"), KeyboardButton(text="⚡ Апгрейдер")],
        [KeyboardButton(text="🏔 Айсберг (Игра)"), KeyboardButton(text="❄️ Ледяной Бонус")],
        [KeyboardButton(text="⭐ Пополнить"), KeyboardButton(text="👤 Профиль / Промо")],
    ]
    # Кнопка админки добавляется ТОЛЬКО если ID совпадает с ADMIN_IDS
    if is_admin(user_id):
        buttons.append([KeyboardButton(text="👑 АДМИН-ПАНЕЛЬ")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


# ================= СТАРТ И ПРОФИЛЬ =================
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    args = message.text.split()
    ref_id = None
    if len(args) > 1 and args[1].isdigit():
        potential_ref = int(args[1])
        if potential_ref != message.from_user.id:
            ref_id = potential_ref

    user = get_user(message.from_user.id, message.from_user.username or message.from_user.first_name, ref_id)

    welcome_text = (
        f"❄️ <b>Добро пожаловать в ледяное казино Artik_BET!</b> ❄️\n\n"
        f"Здесь холодный расчёт встречается с горячим азартом.\n"
        f"Твой баланс: <b>{user[2]} ⭐</b>\n\n"
        f"🧊 Открывай арктические кейсы\n"
        f"⚡ Прокачивай выигрыши в Апгрейдере\n"
        f"🏔 Покоряй вершину Айсберга\n\n"
        f"<i>Выбери раздел в меню ниже:</i>"
    )
    await message.answer(welcome_text, parse_mode="HTML", reply_markup=main_menu_kb(message.from_user.id))


@dp.message(F.text == "👤 Профиль / Промо")
async def profile_handler(message: types.Message):
    user = get_user(message.from_user.id)
    cursor.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (message.from_user.id,))
    refs_count = cursor.fetchone()[0]

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎟 Ввести промокод", callback_data="enter_promo")],
            [InlineKeyboardButton(text="📤 Вывод звёзд / Призов", callback_data="withdraw_info")],
        ]
    )

    text = (
        f"🧊 <b>ПРОФИЛЬ ИГРОКА ARTIK_BET</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🆔 Твой ID: <code>{user[0]}</code>\n"
        f"💰 Баланс: <b>{user[2]} ⭐</b>\n"
        f"💎 Всего пополнено: <b>{user[5]} ⭐</b>\n"
        f"👥 Приглашено друзей: <b>{refs_count}</b>\n\n"
        f"🔗 <b>Твоя реферальная ссылка (+10% от депозитов друзей):</b>\n"
        f"<code>https://t.me/{BOT_USERNAME}?start={user[0]}</code>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=kb)


@dp.callback_query(F.data == "withdraw_info")
async def withdraw_callback(call: types.CallbackQuery):
    user = get_user(call.from_user.id)
    if user[2] < 100:
        await call.answer("❌ Минимальный вывод от 100 ⭐!", show_alert=True)
    else:
        await call.message.answer(
            "❄️ <b>Заявка на вывод</b>\n\n"
            "https://t.me/contact/1796420774:Z8eQuGe6SL_rYmLH связь с админестраторам для вывода не спамте он может занят",
            parse_mode="HTML",
        )
        await call.answer()


# ================= ПРОМОКОДЫ =================
@dp.callback_query(F.data == "enter_promo")
async def enter_promo_start(call: types.CallbackQuery, state: FSMContext):
    await call.message.answer("🎟 Введи промокод:")
    await state.set_state(UserStates.waiting_for_promo)
    await call.answer()


@dp.message(UserStates.waiting_for_promo)
async def process_promo(message: types.Message, state: FSMContext):
    code = message.text.strip().upper()
    cursor.execute("SELECT reward, uses_left FROM promocodes WHERE code = ?", (code,))
    promo = cursor.fetchone()

    if not promo or promo[1] <= 0:
        await message.answer("❌ Промокод не найден или закончился.")
    else:
        cursor.execute("UPDATE promocodes SET uses_left = uses_left - 1 WHERE code = ?", (code,))
        update_balance(message.from_user.id, promo[0])
        await message.answer(f"✅ Промокод активирован! Начислено <b>+{promo[0]} ⭐</b>", parse_mode="HTML")

    await state.clear()


# ================= ПОПОЛНЕНИЕ TELEGRAM STARS (XTR) =================
@dp.message(F.text == "⭐ Пополнить")
async def deposit_menu(message: types.Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⭐ 25 Звёзд", callback_data="buy_stars_25"),
                InlineKeyboardButton(text="⭐ 50 Звёзд", callback_data="buy_stars_50"),
            ],
            [
                InlineKeyboardButton(text="⭐ 100 Звёзд", callback_data="buy_stars_100"),
                InlineKeyboardButton(text="⭐ 500 Звёзд", callback_data="buy_stars_500"),
            ],
            [InlineKeyboardButton(text="✏️ Своя сумма", callback_data="buy_stars_custom")],
        ]
    )
    await message.answer(
        "💎 <b>Пополнение баланса Artik_BET</b>\n\n"
        "Оплата происходит мгновенно через официальные <b>Telegram Stars</b>.\n"
        "Выбери пакет звёзд:",
        parse_mode="HTML",
        reply_markup=kb,
    )


async def send_stars_invoice(chat_id: int, amount: int):
    prices = [LabeledPrice(label=f"Пополнение Artik_BET ({amount} ⭐)", amount=amount)]
    await bot.send_invoice(
        chat_id=chat_id,
        title="Пополнение баланса Artik_BET",
        description=f"Зачисление {amount} ⭐ на игровой баланс ледяного казино.",
        payload=f"stars_dep_{amount}",
        provider_token="",  # Для Telegram Stars токен ОБЯЗАТЕЛЬНО пустой!
        currency="XTR",
        prices=prices,
    )


@dp.callback_query(F.data.startswith("buy_stars_"))
async def process_buy_stars(call: types.CallbackQuery, state: FSMContext):
    val = call.data.split("_")[2]
    if val == "custom":
        await call.message.answer("✏️ Введи количество звёзд для пополнения (от 1 до 10000):")
        await state.set_state(UserStates.waiting_for_custom_deposit)
    else:
        await send_stars_invoice(call.from_user.id, int(val))
    await call.answer()


@dp.message(UserStates.waiting_for_custom_deposit)
async def process_custom_stars(message: types.Message, state: FSMContext):
    if not message.text.isdigit() or not (1 <= int(message.text) <= 10000):
        await message.answer("❌ Введи корректное число от 1 до 10000.")
        return
    amount = int(message.text)
    await state.clear()
    await send_stars_invoice(message.from_user.id, amount)


@dp.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@dp.message(F.successful_payment)
async def successful_payment_handler(message: types.Message):
    amount = message.successful_payment.total_amount
    user_id = message.from_user.id
    user = get_user(user_id)

    update_balance(user_id, amount)
    cursor.execute("UPDATE users SET total_deposited = total_deposited + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()

    # Реферальный бонус 10%
    if user[3]:
        ref_bonus = max(1, int(amount * 0.1))
        update_balance(user[3], ref_bonus)
        try:
            await bot.send_message(user[3], f"👥 Ваш реферал пополнил баланс! Вам начислено <b>+{ref_bonus} ⭐</b>", parse_mode="HTML")
        except Exception:
            pass

    await message.answer(
        f"❄️ <b>Оплата прошла успешно!</b>\n"
        f"На твой счёт зачислено: <b>+{amount} ⭐</b>\n"
        f"Удачи в игре!",
        parse_mode="HTML",
    )


# ================= ЛЕДЯНЫЕ КЕЙСЫ =================
CASES = {
    "snow": {"name": "❄️ Снежный кейс", "price": 15, "rewards": [(5, 50), (15, 30), (30, 15), (75, 5)]},
    "ice": {"name": "🧊 Ледяной сундук", "price": 50, "rewards": [(20, 45), (50, 35), (120, 15), (300, 5)]},
    "arctic": {"name": "💎 Сердце Арктики", "price": 150, "rewards": [(60, 45), (160, 35), (400, 15), (1000, 5)]},
}


@dp.message(F.text == "🧊 Ледяные Кейсы")
async def cases_menu(message: types.Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❄️ Снежный кейс — 15 ⭐", callback_data="open_case_snow")],
            [InlineKeyboardButton(text="🧊 Ледяной сундук — 50 ⭐", callback_data="open_case_ice")],
            [InlineKeyboardButton(text="💎 Сердце Арктики — 150 ⭐", callback_data="open_case_arctic")],
        ]
    )
    await message.answer(
        "🧊 <b>ЛЕДЯНЫЕ КЕЙСЫ ARTIK_BET</b>\n\n"
        "Расколи ледяной блок и забери награду:\n"
        "• ❄️ <b>Снежный (15 ⭐)</b> — выигрыш до 75 ⭐\n"
        "• 🧊 <b>Ледяной (50 ⭐)</b> — выигрыш до 300 ⭐\n"
        "• 💎 <b>Сердце Арктики (150 ⭐)</b> — выигрыш до 1000 ⭐",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("open_case_"))
async def open_case_handler(call: types.CallbackQuery):
    case_key = call.data.split("_")[2]
    case = CASES[case_key]
    user = get_user(call.from_user.id)

    if user[2] < case["price"]:
        await call.answer("❌ Недостаточно звёзд на балансе!", show_alert=True)
        return

    update_balance(call.from_user.id, -case["price"])

    # Выбор награды по весам
    population = [r[0] for r in case["rewards"]]
    weights = [r[1] for r in case["rewards"]]
    win_amount = random.choices(population, weights=weights, k=1)[0]

    update_balance(call.from_user.id, win_amount)
    new_bal = get_user(call.from_user.id)[2]

    msg = await call.message.answer(f"⛏ Раскалываем <b>{case['name']}</b>...", parse_mode="HTML")
    await asyncio.sleep(1.2)
    await msg.edit_text(
        f"🎉 <b>Кейс открыт!</b> ({case['name']})\n\n"
        f"💎 Твой выигрыш: <b>+{win_amount} ⭐</b>\n"
        f"💰 Текущий баланс: <b>{new_bal} ⭐</b>",
        parse_mode="HTML",
    )
    await call.answer()


# ================= АПГРЕЙДЕР =================
@dp.message(F.text == "⚡ Апгрейдер")
async def upgrader_menu(message: types.Message):
    user = get_user(message.from_user.id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="75% (x1.3)", callback_data="upg_75_1.3"),
                InlineKeyboardButton(text="50% (x1.9)", callback_data="upg_50_1.9"),
            ],
            [
                InlineKeyboardButton(text="25% (x3.8)", callback_data="upg_25_3.8"),
                InlineKeyboardButton(text="10% (x9.0)", callback_data="upg_10_9.0"),
            ],
        ]
    )
    await message.answer(
        f"⚡ <b>ЛЕДЯНОЙ АПГРЕЙДЕР</b>\n\n"
        f"Ставка фиксированная: <b>20 ⭐</b> (или весь баланс, если меньше 20, но от 5 ⭐).\n"
        f"Твой баланс: <b>{user[2]} ⭐</b>\n\n"
        f"Выбери шанс успешного апгрейда:",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("upg_"))
async def process_upgrade(call: types.CallbackQuery):
    _, chance_str, mult_str = call.data.split("_")
    chance = int(chance_str)
    mult = float(mult_str)

    user = get_user(call.from_user.id)
    bet = 20 if user[2] >= 20 else user[2]

    if bet < 5:
        await call.answer("❌ Минимальная ставка для апгрейда — 5 ⭐!", show_alert=True)
        return

    update_balance(call.from_user.id, -bet)
    roll = random.uniform(0, 100)

    if roll <= chance:
        win = int(bet * mult)
        update_balance(call.from_user.id, win)
        res_text = (
            f"✅ <b>АПГРЕЙД УСПЕШЕН!</b> (Шанс {chance}%)\n\n"
            f"⚡ Выигрыш: <b>+{win} ⭐</b>\n"
            f"💰 Новый баланс: <b>{get_user(call.from_user.id)[2]} ⭐</b>"
        )
    else:
        res_text = (
            f"💥 <b>АПГРЕЙД СГОРЕЛ!</b> (Шанс {chance}%)\n\n"
            f"❄️ Потеряно: <b>-{bet} ⭐</b>\n"
            f"💰 Новый баланс: <b>{get_user(call.from_user.id)[2]} ⭐</b>"
        )

    await call.message.edit_text(res_text, parse_mode="HTML")
    await call.answer()


# ================= ДОПОЛНИТЕЛЬНАЯ ИГРА: АЙСБЕРГ =================
@dp.message(F.text == "🏔 Айсберг (Игра)")
async def iceberg_menu(message: types.Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⛏ Ставка 10 ⭐", callback_data="iceberg_start_10"),
                InlineKeyboardButton(text="⛏ Ставка 30 ⭐", callback_data="iceberg_start_30"),
            ],
            [InlineKeyboardButton(text="⛏ Ставка 100 ⭐", callback_data="iceberg_start_100")],
        ]
    )
    await message.answer(
        "🏔 <b>ПОКОРЕНИЕ АЙСБЕРГА</b>\n\n"
        "Поднимайся всё выше по ледяным уступам! С каждым шагом множитель растёт, но лёд может треснуть в любой момент.\n"
        "Выбери ставку для старта:",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("iceberg_start_"))
async def iceberg_start(call: types.CallbackQuery):
    bet = int(call.data.split("_")[2])
    user = get_user(call.from_user.id)
    if user[2] < bet:
        await call.answer("❌ Недостаточно звёзд!", show_alert=True)
        return

    update_balance(call.from_user.id, -bet)
    await iceberg_step(call, bet, 1.0)


async def iceberg_step(call: types.CallbackQuery, bet: int, mult: float):
    win_now = int(bet * mult)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"⬆️ Лезть выше (шанс 70%)", callback_data=f"ice_up_{bet}_{mult}")],
            [InlineKeyboardButton(text=f"💰 Забрать {win_now} ⭐", callback_data=f"ice_take_{win_now}")],
        ]
    )
    await call.message.edit_text(
        f"🏔 <b>Ты на уступе Айсберга!</b>\n\n"
        f"Ставка: <b>{bet} ⭐</b>\n"
        f"Текущий множитель: <b>x{mult:.2f}</b>\n"
        f"Можно забрать сейчас: <b>{win_now} ⭐</b>",
        parse_mode="HTML",
        reply_markup=kb,
    )
    await call.answer()


@dp.callback_query(F.data.startswith("ice_up_"))
async def iceberg_climb(call: types.CallbackQuery):
    _, _, bet_str, mult_str = call.data.split("_")
    bet = int(bet_str)
    mult = float(mult_str)

    if random.random() <= 0.70:  # 70% шанс пройти выше
        new_mult = round(mult + 0.35, 2)
        await iceberg_step(call, bet, new_mult)
    else:
        await call.message.edit_text(
            f"💥 <b>ЛЁД ТРЕСНУЛ!</b>\n\n"
            f"Ты сорвался с уступа x{mult:.2f} и потерял ставку <b>{bet} ⭐</b>.",
            parse_mode="HTML",
        )
        await call.answer()


@dp.callback_query(F.data.startswith("ice_take_"))
async def iceberg_take(call: types.CallbackQuery):
    win = int(call.data.split("_")[2])
    update_balance(call.from_user.id, win)
    await call.message.edit_text(
        f"🏆 <b>УСПЕШНЫЙ СПУСК!</b>\n\n"
        f"Ты вовремя остановился и забрал <b>+{win} ⭐</b>!",
        parse_mode="HTML",
    )
    await call.answer()


# ================= ЕЖЕДНЕВНЫЙ ЛЕДЯНОЙ БОНУС =================
@dp.message(F.text == "❄️ Ледяной Бонус")
async def daily_bonus(message: types.Message):
    user = get_user(message.from_user.id)
    now = int(time.time())
    cooldown = 86400  # 24 часа

    if now - user[4] < cooldown:
        rem = cooldown - (now - user[4])
        hours = rem // 3600
        mins = (rem % 3600) // 60
        await message.answer(f"⏳ Льдина ещё заморожена! Возвращайся через <b>{hours} ч. {mins} мин.</b>", parse_mode="HTML")
        return

    bonus = random.randint(2, 10)
    cursor.execute("UPDATE users SET balance = balance + ?, last_bonus = ? WHERE user_id = ?", (bonus, now, message.from_user.id))
    conn.commit()

    await message.answer(
        f"❄️ <b>Ты расколол ежедневную льдину!</b>\n"
        f"Твой бонус: <b>+{bonus} ⭐</b>",
        parse_mode="HTML",
    )


# ================= АДМИН-ПАНЕЛЬ (ТОЛЬКО ДЛЯ ADMIN_IDS) =================
@dp.message(F.text == "👑 АДМИН-ПАНЕЛЬ")
@dp.message(Command("admin"))
async def admin_panel(message: types.Message):
    # Жёсткая проверка прав доступа
    if not is_admin(message.from_user.id):
        return  # Обычным игрокам бот вообще ничего не ответит

    cursor.execute("SELECT COUNT(*), SUM(balance), SUM(total_deposited) FROM users")
    stats = cursor.fetchone()

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💸 Выдать / Списать звёзды", callback_data="adm_give_stars")],
            [InlineKeyboardButton(text="🎟 Создать промокод", callback_data="adm_create_promo")],
            [InlineKeyboardButton(text="📢 Рассылка игрокам", callback_data="adm_broadcast")],
        ]
    )

    text = (
        f"👑 <b>ПАНЕЛЬ УПРАВЛЕНИЯ ARTIK_BET</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👥 Всего игроков: <b>{stats[0]}</b>\n"
        f"💰 Звёзд на балансах: <b>{stats[1] or 0} ⭐</b>\n"
        f"💎 Всего пополнено: <b>{stats[2] or 0} ⭐</b>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=kb)


@dp.callback_query(F.data == "adm_give_stars")
async def adm_give_start(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return
    await call.message.answer("🆔 Введи Telegram ID игрока:")
    await state.set_state(AdminStates.waiting_for_give_id)
    await call.answer()


@dp.message(AdminStates.waiting_for_give_id)
async def adm_give_id(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not message.text.isdigit():
        await message.answer("❌ ID должен состоять из цифр.")
        return
    await state.update_data(target_id=int(message.text))
    await message.answer("💰 Введи сумму звёзд (можно с минусом, например `-50`, чтобы списать):")
    await state.set_state(AdminStates.waiting_for_give_amount)


@dp.message(AdminStates.waiting_for_give_amount)
async def adm_give_amount(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        amount = int(message.text)
    except ValueError:
        await message.answer("❌ Введи целое число.")
        return

    data = await state.get_data()
    target_id = data["target_id"]
    get_user(target_id)
    update_balance(target_id, amount)

    await message.answer(f"✅ Баланс игрока <code>{target_id}</code> изменён на <b>{amount} ⭐</b>", parse_mode="HTML")
    try:
        await bot.send_message(target_id, f"👑 Администратор начислил вам <b>{amount} ⭐</b>!", parse_mode="HTML")
    except Exception:
        pass
    await state.clear()


@dp.callback_query(F.data == "adm_create_promo")
async def adm_promo_start(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return
    await call.message.answer("🎟 Введи данные промокода через пробел:\n<code>НАЗВАНИЕ НАГРАДА КОЛ_ВО_АКТИВАЦИЙ</code>\nПример: <code>ARTIK2026 50 10</code>", parse_mode="HTML")
    await state.set_state(AdminStates.waiting_for_promo_data)
    await call.answer()


@dp.message(AdminStates.waiting_for_promo_data)
async def adm_promo_save(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("❌ Неверный формат. Пример: <code>ICE50 50 5</code>", parse_mode="HTML")
        return

    code, reward, uses = parts[0].upper(), int(parts[1]), int(parts[2])
    cursor.execute("INSERT OR REPLACE INTO promocodes VALUES (?, ?, ?)", (code, reward, uses))
    conn.commit()
    await message.answer(f"✅ Промокод <code>{code}</code> на <b>{reward} ⭐</b> ({uses} исп.) создан!", parse_mode="HTML")
    await state.clear()


@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast_start(call: types.CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return
    await call.message.answer("📢 Отправь текст сообщения для рассылки всем игрокам:")
    await state.set_state(AdminStates.waiting_for_broadcast)
    await call.answer()


@dp.message(AdminStates.waiting_for_broadcast)
async def adm_broadcast_send(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    sent = 0
    for u in users:
        try:
            await bot.send_message(u[0], message.text)
            sent += 1
        except Exception:
            pass
    await message.answer(f"✅ Рассылка завершена! Доставлено: <b>{sent}</b> игрокам.", parse_mode="HTML")
    await state.clear()


# ================= ЗАПУСК БОТА =================
async def main():
    print("❄️ Бот Artik_BET успешно запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
