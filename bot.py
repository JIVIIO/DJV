import asyncio
import logging
import os
import re

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder

"""
Telegram bot implementation for the DJV project.

This bot guides users through a series of interactive narrative stages
and records each user's progress. It also provides administrative
commands for viewing statistics and broadcasting messages to all active
users.

Key features:
  * Multi‑step quest with binary and cipher puzzles.
  * In‑memory tracking of user stages.
  * /stat command to list all users and their current stage.
  * /rass command to send a broadcast message to all users.

Note: user data is stored only in memory, so it will reset if the bot
restarts. For production, consider persisting this information.
"""

logging.basicConfig(level=logging.INFO)

# Attempt to fetch the Telegram bot token from environment variables.
# If not present, try to read it from a local .env file. This allows
# developers to provide their API key without modifying the code.
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    # If no environment variable, look for a .env file in the current directory
    # and parse a line like BOT_TOKEN=<your token>. This is a simple parser
    # sufficient for loading a single key.
    from pathlib import Path

    env_path = Path(".env")
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("BOT_TOKEN="):
                BOT_TOKEN = line.partition("=")[2].strip()
                break

if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN must be set either via environment variable or in a .env file"
    )

bot = Bot(token=BOT_TOKEN, parse_mode="HTML")
dp = Dispatcher(storage=MemoryStorage())
router = Router()
dp.include_router(router)

# Dictionary for tracking users and their current stage.
# Example entry: {123456789: {"first_name": "Alice", "stage": "binary"}}
user_data: dict[int, dict[str, str]] = {}


# ====== TEXTS ======

INTRO_TEXT = (
    "👁 <b>Привет.</b> Ты здесь не случайно.\n\n"
    "Сейчас не важно, как меня зовут.\n"
    "И то, что ты читаешь это сообщение, уже значит одно —\n"
    "внутри тебя что-то проснулось.\n\n"
    "Ты стоишь на пороге между привычным сном и настоящей жизнью.\n"
    "И настоящим выбором.\n"
    "Выбором быть собой. Создать. Двигаться.\n\n"
    "Здесь, в <b>De. Ja. Vu</b>, начинается твоя новая глава.\n"
    "Глава, где тебя никто не остановит.\n"
    "Потому что здесь — пространство для тех, кто не ищет оправданий,\n"
    "а делает шаг.\n\n"
    "Проверь себя.\n"
    "Ты ведь уже чувствуешь этот внутренний импульс?\n"
    "Он не врёт. Он ведёт.\n\n"
    "<b>Готов?</b>\n"
    "Значит, пора.\n"
    "Ты искал код? — <b>Вот он.</b> Вход открыт. Назад ты уже не вернёшься."
)

GLITCH_TEMPLATE = (
    "Сбой в системе {name} Re-connect\n\n"
    "📡 [Ошибка 3102… Доступ к скрытым данным…]\n"
    "📡 [Отклонение в сознании обнаружено…]\n"
    "📡 [Они следят за тобой…]\n\n"
    "<b>Проснись... {name}</b>\n\n"
    "Ты это чувствуешь?\n"
    "Этот мир – не тот, каким кажется.\n"
    "Ты не должен был получить это сообщение.\n"
    "Но сбой уже произошёл.\n\n"
    "⚠ Внимание! Ты один из немногих, кто заметил несовпадения.\n"
    "Но Они знают, что ты здесь.\n\n"
    "🔴 Тебе нужно выбрать:"
)

BINARY_QUESTION = (
    "<b>Прежде чем мы начнём, ответь на вопрос.</b>\n"
    "Вопрос скрыт в бинарном коде. Напиши ответ одним сообщением.\n\n"
    "<code>"
    "01010100 01111001 00100000 01101001 01110011 01101011 01100001 01100101 01110100 "
    "00100000 01101111 01110100 01110110 01100101 01110100 00100000 01110011 01101110 "
    "01100001 01110010 01110101 01101010 01101001 00101100 00100000 01101110 01101111 "
    "00100000 01101111 01101110 00100000 01110110 01110011 01100101 01100111 01100100 "
    "01100001 00100000 01100010 01101100 01100001 00101110 00100000 01000010 01110100 "
    "01101111 01110100 01101111 00101100 00100000 01110111 01100001 01110011 00100000 "
    "01110100 01101111 01100101 00101110 00100000 01001001 01101100 01101100 01110101 "
    "01111001 01101001 01101001 00100000 01101100 01101001 01110011 01101000 00100000 "
    "01110100 01100101 01101110 01101001 00101100 00100000 01101111 01110100 01110111 "
    "01101100 01100101 01101011 01100001 01111001 01111001 00101110 00100000 01001011 "
    "01110100 01101111 00100000 01101010 01100101 00100000 01110100 01111001 00111111"
    "</code>"
)

CIPHER_QUESTION = (
    "<b>Второй уровень.</b>\n"
    "Разгадай послание. Ответ тоже напиши одним сообщением.\n\n"
    "•• ••• ••••••• •• ••••, •• ••• •••••• •••• ••••. •• - ••••••, ••••••• •••••• ••••••••• ••••••••••.\n\n"
    "• - Буквы.\n\n"
    "20 30 2 21 13 19 18 17 1 20 1 15 16 20 13 9 18 1, 15 21 13 9 18 19 3 4 1 20 1 8 4 1 13 20 6 2 1.\n\n"
    "20 30 - 20 3 18 6 5 24, 12 1 20 1 18 19 19 16 18 9 26 5 12 17 18 15 2 25 4 9 20 8 18 6 1 12 9 20 5 20 18 6.\n"
)

FINAL_TEXT = (
    "<b>Код принят.</b>\n\n"
    "Ты был спрятан от мира, но мир всегда ждал тебя.\n"
    "Ты — творец, который пришёл пробудить реальность.\n\n"
    "Добро пожаловать в De. Ja. Vu.\n"
    "Дальше будет только глубже. 🜁"
)

# Expected normalized answers for puzzles
EXPECTED_2 = (
    "ты был спрятан от мира но мир всегда ждал тебя ты творец который пришёл пробудить реальность"
)


class RiddleStates(StatesGroup):
    """Finite state machine for the puzzle stages."""

    BINARY = State()
    CIPHER = State()


def normalize_answer(text: str) -> str:
    """Normalize a user's answer by stripping non‑alphanumeric characters and
    converting to lowercase. Multiple spaces are reduced to a single space.
    """
    text = text.lower()
    text = re.sub(r"[^a-zа-яё0-9\s-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_binary_correct(text: str) -> bool:
    """Check if the answer to the binary question contains 'я вселенная'."""
    norm = normalize_answer(text)
    return "я вселенная" in norm


def is_cipher_correct(text: str) -> bool:
    """Check if the answer to the cipher question matches the expected text."""
    norm = normalize_answer(text)
    expected = normalize_answer(EXPECTED_2)
    return norm == expected


def intro_keyboard() -> InlineKeyboardMarkup:
    """Return the inline keyboard for the intro stage."""
    kb = InlineKeyboardBuilder()
    kb.add(
        InlineKeyboardButton(
            text="🟥 Хочу (Красная таблетка)", callback_data="want_red"
        ),
        InlineKeyboardButton(
            text="🟦 Не хочу (Синяя таблетка)", callback_data="no_blue"
        ),
    )
    kb.row(
        InlineKeyboardButton(
            text="💬 Чат De. Ja. Vu",
            url="https://t.me/your_chat_link_here",
        )
    )
    kb.row(
        InlineKeyboardButton(
            text="📡 Канал De. Ja. Vu",
            url="https://t.me/your_channel_link_here",
        )
    )
    return kb.as_markup()


def glitch_keyboard() -> InlineKeyboardMarkup:
    """Return the inline keyboard for the glitch stage."""
    kb = InlineKeyboardBuilder()
    kb.add(
        InlineKeyboardButton(
            text="🔴 Я хочу знать правду",
            callback_data="know_truth",
        )
    )
    return kb.as_markup()


@router.message(CommandStart())
@router.message(Command("reset"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    """Start or reset the quest for a user."""
    await state.clear()
    # remove user command message for cleanliness
    try:
        await message.delete()
    except Exception:
        pass

    # record user and stage
    user_data[message.from_user.id] = {
        "first_name": message.from_user.first_name or "Путник",
        "stage": "intro",
    }

    sent = await message.answer(INTRO_TEXT, reply_markup=intro_keyboard())
    await state.update_data(intro_msg_id=sent.message_id)


@router.callback_query(F.data == "no_blue")
async def cb_no_blue(callback: CallbackQuery, state: FSMContext) -> None:
    """Handle the blue pill: restart the quest."""
    try:
        await callback.message.delete()
    except Exception:
        pass
    await state.clear()

    # update user stage
    user_data[callback.from_user.id] = {
        "first_name": callback.from_user.first_name or "Путник",
        "stage": "intro",
    }

    sent = await callback.message.answer(INTRO_TEXT, reply_markup=intro_keyboard())
    await state.update_data(intro_msg_id=sent.message_id)
    await callback.answer()


@router.callback_query(F.data == "want_red")
async def cb_want_red(callback: CallbackQuery, state: FSMContext) -> None:
    """Handle the red pill: move to glitch stage."""
    try:
        await callback.message.delete()
    except Exception:
        pass

    name = callback.from_user.first_name or "Путник"
    glitch_text = GLITCH_TEMPLATE.format(name=name)

    # update user stage
    user_data[callback.from_user.id] = {
        "first_name": name,
        "stage": "glitch",
    }

    sent = await callback.message.answer(glitch_text, reply_markup=glitch_keyboard())
    await state.update_data(glitch_msg_id=sent.message_id)
    await callback.answer()


@router.callback_query(F.data == "know_truth")
async def cb_know_truth(callback: CallbackQuery, state: FSMContext) -> None:
    """Transition from glitch to the binary puzzle."""
    data = await state.get_data()
    glitch_id = data.get("glitch_msg_id")
    if glitch_id:
        try:
            await bot.delete_message(callback.message.chat.id, glitch_id)
        except Exception:
            pass

    try:
        await callback.message.delete()
    except Exception:
        pass

    # update user stage
    user_data[callback.from_user.id] = {
        "first_name": callback.from_user.first_name or "Путник",
        "stage": "binary",
    }

    q = await callback.message.answer(BINARY_QUESTION)
    await state.set_state(RiddleStates.BINARY)
    await state.update_data(binary_msg_id=q.message_id)
    await callback.answer()


@router.message(RiddleStates.BINARY)
async def handle_binary_answer(message: Message, state: FSMContext) -> None:
    """Evaluate the user's answer to the binary puzzle."""
    if is_binary_correct(message.text or ""):
        data = await state.get_data()
        q_id = data.get("binary_msg_id")

        # Update user stage
        user_data[message.from_user.id]["stage"] = "cipher"

        if q_id:
            try:
                await bot.delete_message(message.chat.id, q_id)
            except Exception:
                pass
        try:
            await message.delete()
        except Exception:
            pass

        q2 = await message.answer(CIPHER_QUESTION)
        await state.set_state(RiddleStates.CIPHER)
        await state.update_data(cipher_msg_id=q2.message_id)
    else:
        await message.reply("Подумай хорошо.")


@router.message(RiddleStates.CIPHER)
async def handle_cipher_answer(message: Message, state: FSMContext) -> None:
    """Evaluate the user's answer to the cipher puzzle."""
    if is_cipher_correct(message.text or ""):
        data = await state.get_data()
        q_id = data.get("cipher_msg_id")

        # Update user stage
        user_data[message.from_user.id]["stage"] = "finished"

        if q_id:
            try:
                await bot.delete_message(message.chat.id, q_id)
            except Exception:
                pass
        try:
            await message.delete()
        except Exception:
            pass

        await state.clear()
        await message.answer(FINAL_TEXT)
    else:
        await message.reply("Подумай еще.")


@router.message(Command("stat"))
async def cmd_stat(message: Message) -> None:
    """List all users and their current stage."""
    if not user_data:
        await message.answer("Нет активных пользователей.")
        return

    lines = ["ID | Имя | Этап"]
    for uid, data_user in user_data.items():
        name = data_user.get("first_name", "Неизвестно")
        stage = data_user.get("stage", "неизвестно")
        lines.append(f"{uid} | {name} | {stage}")

    await message.answer("\n".join(lines))


@router.message(Command("rass"))
async def cmd_rass(message: Message) -> None:
    """Broadcast a message to all active users.

    Usage:
        /rass текст сообщения
    """
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("Использование: /rass текст_сообщения")
        return

    broadcast = parts[1].strip()
    if not user_data:
        await message.answer("Нет активных пользователей для рассылки.")
        return

    count = 0
    for uid in list(user_data.keys()):
        try:
            await bot.send_message(uid, broadcast)
            count += 1
        except Exception:
            # ignore failures
            pass
    await message.answer(f"Рассылка отправлена {count} пользователям.")


async def main() -> None:
    """Run the bot."""
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())