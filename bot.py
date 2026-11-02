"""Telegram bot. Reply keyboard is Help plus the mini app button."""

import logging

from telegram import (
    BotCommand,
    KeyboardButton,
    MenuButtonWebApp,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from config import BOT_TOKEN, MINIAPP_URL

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

    app = Application.builder().token(token).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    log.info("Starting Telegram bot")
    app.run_polling(allowed_updates=Update.ALL_TYPES)
