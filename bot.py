"""Telegram bot. Reply keyboard is Help plus the mini app button."""

import asyncio
import logging

from telegram import (
    BotCommand,
    KeyboardButton,
    MenuButtonWebApp,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

import database
import sb_store
from config import ADMIN_TELEGRAM_ID, BOT_TOKEN, MINIAPP_URL

log = logging.getLogger(__name__)

BTN_PANEL = "Открыть VPN-панель"
BTN_HELP = "Помощь"

HELP_TEXT = (
    "Кнопка «Открыть VPN-панель» открывает личный кабинет.\n\n"
    "В панели одна ссылка-подписка: VLESS через WebSocket. "
    "Вставьте её в Clash или Hiddify."
)


def main_keyboard() -> ReplyKeyboardMarkup:
    panel = (
        KeyboardButton(BTN_PANEL, web_app=WebAppInfo(url=MINIAPP_URL))
        if MINIAPP_URL
        else KeyboardButton(BTN_PANEL)
    )
    return ReplyKeyboardMarkup(
        [[panel], [KeyboardButton(BTN_HELP)]],
        resize_keyboard=True,
    )


async def send_start(message):
    text = "Личный кабинет VPN."
    if not MINIAPP_URL:
        text = "Error: MINIAPP_URL is not set"
    await message.reply_text(text, reply_markup=main_keyboard())


async def send_help(message):
    await message.reply_text(HELP_TEXT, reply_markup=main_keyboard())


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_start(update.effective_message)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_help(update.effective_message)


async def approve_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None or query.from_user is None:
        return
    if query.from_user.id != ADMIN_TELEGRAM_ID:
        await query.answer("Недостаточно прав", show_alert=True)
        return
    data = query.data or ""
    prefix = "approve:"
    if not data.startswith(prefix) or not data[len(prefix):].isdigit():
        await query.answer()
        return
    telegram_id = int(data[len(prefix):])
    account = sb_store.get_account(telegram_id)
    if account is None:
        await query.answer("Аккаунт не найден", show_alert=True)
        return
    if account.get("status") != "pending":
        await query.answer("Уже обработан")
        try:
            await query.edit_message_text(f"Уже обработан {telegram_id}")
        except Exception:
            log.debug("Approve message was already edited", exc_info=True)
        return
    # Persist first, ack Telegram immediately. push_accounts (and SSH to daughters)
    # can take longer than the callback timeout and must not block the event loop.
    sb_store.update_account(telegram_id, status="active")
    sb_store.add_audit(query.from_user.id, "approve_user", telegram_id, "{}")
    await query.answer("Принят")
    try:
        from api.runtime import push_accounts
        from api.settings import load_settings

        await asyncio.to_thread(push_accounts, load_settings())
    except Exception:
        log.exception("Approve stored the account but sing-box was not updated")
        try:
            await query.edit_message_text(
                f"Принят {telegram_id}. Конфиг sing-box пока не обновлён, сверка повторит запись."
            )
        except Exception:
            log.debug("Failed to edit approve message after push error", exc_info=True)
        return
    try:
        await query.edit_message_text(f"Принят {telegram_id}")
    except Exception:
        log.debug("Failed to edit approve message after success", exc_info=True)


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.effective_message.text or "").strip()
    if text == BTN_HELP:
        await send_help(update.effective_message)
        return
    await send_start(update.effective_message)


async def post_init(application: Application):
    await application.bot.set_my_commands(
        [
            BotCommand("start", "Открыть панель"),
            BotCommand("help", "Помощь"),
        ]
    )
    if not MINIAPP_URL:
        return
    try:
        await application.bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="VPN-панель",
                web_app=WebAppInfo(url=MINIAPP_URL),
            )
        )
    except Exception:
        log.exception("Failed to set the mini app menu button")


def run_bot(token: str):
    if not token:
        raise RuntimeError("BOT_TOKEN is not set in .env")
    if not ADMIN_TELEGRAM_ID:
        raise RuntimeError("ADMIN_TELEGRAM_ID is not set in .env")

    database.init()
    app = Application.builder().token(token).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(approve_callback, pattern=r"^approve:\d+$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    log.info("Starting Telegram bot")
    app.run_polling(allowed_updates=Update.ALL_TYPES)
