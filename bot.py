import logging
from io import BytesIO

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonWebApp,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import ADMIN_TELEGRAM_ID, BOT_TOKEN, MINIAPP_URL
from config_utils import config_to_qr_png, normalize_config
from database import (
    add_config,
    delete_config,
    get_config,
    get_user,
    list_configs,
    list_users,
    next_slot,
    set_user_limit,
    upsert_user,
)
from limit_service import reconcile_user_limit
from panel_client import PanelClient

log = logging.getLogger(__name__)
panel = PanelClient()

BTN_CONFIGS = "🗂 Мои конфиги"
BTN_ADD = "➕ Добавить конфиг"
BTN_STATUS = "📊 Статус VPN"
BTN_HELP = "ℹ️ Помощь"
BTN_ADMIN = "🛠 Админка"
BTN_PANEL = "Открыть VPN-панель"


def is_admin(user) -> bool:
    return bool(user and user.id == ADMIN_TELEGRAM_ID)


def main_keyboard(user) -> ReplyKeyboardMarkup:
    # A reply-keyboard WebApp button opens the page without Telegram initData.
    # The menu button and an inline WebApp button do pass it.
    rows = [
        [KeyboardButton(BTN_CONFIGS), KeyboardButton(BTN_ADD)],
        [KeyboardButton(BTN_STATUS), KeyboardButton(BTN_HELP)],
    ]
    if is_admin(user):
        rows.append([KeyboardButton(BTN_ADMIN)])
    return ReplyKeyboardMarkup(
        rows,
        resize_keyboard=True,
        input_field_placeholder="Выберите действие…",
    )


def panel_inline_button() -> InlineKeyboardButton | None:
    if not MINIAPP_URL:
        return None
    return InlineKeyboardButton(BTN_PANEL, web_app=WebAppInfo(url=MINIAPP_URL))


def with_panel(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    button = panel_inline_button()
    if button:
        rows = [[button], *rows]
    return InlineKeyboardMarkup(rows)


def register_user(tg_user):
    upsert_user(
        tg_user.id,
        telegram_username=tg_user.username,
        telegram_first_name=tg_user.first_name,
    )


def user_label(user_record: dict) -> str:
    username = user_record.get("telegram_username")
    if username:
        return f"@{username}"
    return user_record.get("telegram_first_name") or str(user_record["telegram_id"])


def panel_client_name(tg_user, slot: int) -> str:
    label = f"@{tg_user.username}" if tg_user.username else (
        (tg_user.first_name or "").strip() or "user"
    )
    return f"{label} ({tg_user.id}) #{slot}"[:64]


def clients_by_id() -> dict[str, dict]:
    return {client["id"]: client for client in panel.list_clients()}


async def send_error(message, error):
    log.exception("Bot operation failed")
    await message.reply_text(f"Error: {error}")


async def show_configs(update: Update):
    tg_user = update.effective_user
    register_user(tg_user)
    user = get_user(tg_user.id)
    configs = list_configs(tg_user.id)
    keyboard = main_keyboard(tg_user)

    if not configs:
        await update.effective_message.reply_text(
            f"У вас пока нет конфигов (доступно: {user['max_configs']}).\n"
            f"Нажмите «{BTN_ADD}».",
            reply_markup=keyboard,
        )
        panel_markup = with_panel([])
        if panel_markup.inline_keyboard:
            await update.effective_message.reply_text(
                "Личный кабинет VLESS и Hysteria2:",
                reply_markup=panel_markup,
            )
        return

    try:
        panel_clients = clients_by_id()
        lines = [
            f"Ваши конфиги: {len(configs)}/{user['max_configs']}",
            "",
        ]
        buttons = []
        for config in configs:
            client = panel_clients.get(config["client_id"])
            enabled = bool(client and client.get("enabled"))
            online = bool(client and panel.is_client_online(client))
            if config["limit_disabled"]:
                status = "⛔ отключён лимитом"
            elif not enabled:
                status = "⚪ отключён"
            elif online:
                status = "🟢 online"
            else:
                status = "🔴 offline"
            lines.append(f"#{config['slot']} — {status}")

            row = [InlineKeyboardButton(
                f"Конфиг #{config['slot']}",
                callback_data=f"cfg:noop:{config['id']}",
            )]
            if not config["limit_disabled"]:
                row.extend(
                    [
                        InlineKeyboardButton(
                            "📥 Файл", callback_data=f"cfg:file:{config['id']}"
                        ),
                        InlineKeyboardButton(
                            "📷 QR", callback_data=f"cfg:qr:{config['id']}"
                        ),
                    ]
                )
            buttons.append(row)
            buttons.append(
                [
                    InlineKeyboardButton(
                        f"🗑 Удалить #{config['slot']}",
                        callback_data=f"cfg:delete:{config['id']}",
                    )
                ]
            )

        await update.effective_message.reply_text(
            "\n".join(lines),
            reply_markup=with_panel(buttons),
        )
    except Exception as exc:
        await send_error(update.effective_message, exc)


async def add_user_config(update: Update):
    tg_user = update.effective_user
    register_user(tg_user)
    user = get_user(tg_user.id)
    configs = list_configs(tg_user.id)
    if len(configs) >= user["max_configs"]:
        await update.effective_message.reply_text(
            f"Достигнут лимит: {len(configs)}/{user['max_configs']}.\n"
            "Удалите ненужный конфиг или обратитесь к администратору.",
            reply_markup=main_keyboard(tg_user),
        )
        return

    slot = next_slot(tg_user.id)
    name = panel_client_name(tg_user, slot)
    client = None
    try:
        client = panel.create_client(name)
        add_config(
            tg_user.id,
            client["id"],
            name,
            slot,
            public_key=client.get("publicKey"),
        )
        await update.effective_message.reply_text(
            f"✅ Конфиг #{slot} создан.",
            reply_markup=main_keyboard(tg_user),
        )
        await send_config_file(update.effective_message, tg_user.id, slot=slot)
    except Exception as exc:
        if client:
            try:
                panel.delete_client(client["id"])
            except Exception:
                log.exception("Failed to roll back panel client")
        await send_error(update.effective_message, exc)


def owned_config(config_id: int, telegram_id: int):
    return get_config(config_id, telegram_id)


async def send_config_file(message, telegram_id: int, *, config_id=None, slot=None):
    configs = list_configs(telegram_id)
    config = None
    if config_id is not None:
        config = owned_config(config_id, telegram_id)
    elif slot is not None:
        config = next((item for item in configs if item["slot"] == slot), None)
    if not config:
        await message.reply_text("Error: config not found")
        return
    if config["limit_disabled"]:
        await message.reply_text("Этот конфиг отключён лимитом.")
        return

    raw = panel.get_configuration(config["client_id"])
    content = normalize_config(raw).encode("utf-8")
    document = BytesIO(content)
    document.name = f"wg{config['slot']}.conf"
    await message.reply_document(
        document=document,
        filename=document.name,
        caption=f"AmneziaWG — конфиг #{config['slot']}",
    )


async def send_config_qr(message, telegram_id: int, config_id: int):
    config = owned_config(config_id, telegram_id)
    if not config:
        await message.reply_text("Error: config not found")
        return
    if config["limit_disabled"]:
        await message.reply_text("Этот конфиг отключён лимитом.")
        return

    raw = normalize_config(panel.get_configuration(config["client_id"]))
    image = BytesIO(config_to_qr_png(raw))
    image.name = f"wg{config['slot']}.png"
    await message.reply_photo(
        photo=image,
        caption=f"AmneziaWG — QR конфига #{config['slot']}",
    )


async def show_status(update: Update):
    tg_user = update.effective_user
    register_user(tg_user)
    configs = list_configs(tg_user.id)
    if not configs:
        await update.effective_message.reply_text(
            "У вас нет конфигов.",
            reply_markup=main_keyboard(tg_user),
        )
        return
    try:
        panel_clients = clients_by_id()
        lines = []
        for config in configs:
            client = panel_clients.get(config["client_id"])
            if config["limit_disabled"]:
                status = "⛔ отключён лимитом"
            elif client and panel.is_client_online(client):
                status = "🟢 online"
            elif client and client.get("enabled"):
                status = "🔴 offline"
            else:
                status = "⚪ отключён"
            address = client.get("address", "?") if client else "?"
            lines.append(f"#{config['slot']} · {address} · {status}")
        await update.effective_message.reply_text(
            "\n".join(lines),
            reply_markup=main_keyboard(tg_user),
        )
    except Exception as exc:
        await send_error(update.effective_message, exc)


async def show_admin(update: Update):
    if not is_admin(update.effective_user):
        await update.effective_message.reply_text("Access denied.")
        return
    await update.effective_message.reply_text(
        "Админка",
        reply_markup=InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("Пользователи", callback_data="admin:list:0")],
            ]
        ),
    )


async def show_admin_users(message):
    users = list_users()
    buttons = [
        [
            InlineKeyboardButton(
                f"{user_label(user)} · {user['config_count']}/{user['max_configs']}",
                callback_data=f"admin:user:{user['telegram_id']}",
            )
        ]
        for user in users
    ]
    if not buttons:
        buttons = [[InlineKeyboardButton("Пока пусто", callback_data="admin:noop:0")]]
    buttons.append([InlineKeyboardButton("⬅️ Назад", callback_data="admin:menu:0")])
    await message.reply_text(
        f"Пользователи: {len(users)}",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def show_admin_user(message, telegram_id: int):
    user = get_user(telegram_id)
    if not user:
        await message.reply_text("Error: user not found")
        return
    configs = list_configs(telegram_id)
    disabled = sum(bool(config["limit_disabled"]) for config in configs)
    await message.reply_text(
        f"Пользователь: {user_label(user)}\n"
        f"Telegram ID: {telegram_id}\n"
        f"Лимит: {user['max_configs']}\n"
        f"Конфигов: {len(configs)}\n"
        f"Отключено лимитом: {disabled}",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "✏️ Изменить лимит",
                        callback_data=f"admin:set:{telegram_id}",
                    )
                ],
                [InlineKeyboardButton("⬅️ К списку", callback_data="admin:list:0")],
            ]
        ),
    )


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split(":")
    section, action = parts[0], parts[1]

    try:
        if section == "cfg":
            if action in {"noop", "cancel"}:
                return
            config_id = int(parts[2])
            config = owned_config(config_id, update.effective_user.id)
            if not config:
                await query.message.reply_text("Access denied.")
                return
            if action == "file":
                await send_config_file(
                    query.message, update.effective_user.id, config_id=config_id
                )
            elif action == "qr":
                await send_config_qr(
                    query.message, update.effective_user.id, config_id
                )
            elif action == "delete":
                await query.message.reply_text(
                    f"Удалить конфиг #{config['slot']}?",
                    reply_markup=InlineKeyboardMarkup(
                        [
                            [
                                InlineKeyboardButton(
                                    "Да, удалить",
                                    callback_data=f"cfg:confirm:{config_id}",
                                ),
                                InlineKeyboardButton(
                                    "Отмена", callback_data="cfg:cancel:0"
                                ),
                            ]
                        ]
                    ),
                )
            elif action == "confirm":
                panel.delete_client(config["client_id"])
                delete_config(config_id, update.effective_user.id)
                reconcile_user_limit(update.effective_user.id, panel)
                await query.message.reply_text(
                    f"Конфиг #{config['slot']} удалён.",
                    reply_markup=main_keyboard(update.effective_user),
                )
        elif section == "admin":
            if not is_admin(update.effective_user):
                await query.message.reply_text("Access denied.")
                return
            if action in {"menu", "noop"}:
                await show_admin(update)
            elif action == "list":
                await show_admin_users(query.message)
            elif action == "user":
                await show_admin_user(query.message, int(parts[2]))
            elif action == "set":
                target = int(parts[2])
                context.user_data["admin_limit_target"] = target
                await query.message.reply_text(
                    f"Введите новый лимит конфигов для Telegram ID {target} "
                    "(целое число от 0 до 1000):"
                )
    except Exception as exc:
        await send_error(query.message, exc)


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.effective_message.text or "").strip()
    tg_user = update.effective_user
    register_user(tg_user)

    target = context.user_data.get("admin_limit_target")
    if target is not None and is_admin(tg_user):
        try:
            limit = int(text)
            if not 0 <= limit <= 1000:
                raise ValueError("limit must be between 0 and 1000")
            set_user_limit(target, limit)
            result = reconcile_user_limit(target, panel)
            context.user_data.pop("admin_limit_target", None)
            await update.effective_message.reply_text(
                f"Лимит изменён на {limit}.\n"
                f"Активных слотов: {len(result['enabled_ids'])}\n"
                f"Отключено лимитом: {len(result['disabled_ids'])}",
                reply_markup=main_keyboard(tg_user),
            )
        except ValueError as exc:
            await update.effective_message.reply_text(f"Error: {exc}")
        except Exception as exc:
            context.user_data.pop("admin_limit_target", None)
            await send_error(update.effective_message, exc)
        return

    if text == BTN_PANEL:
        markup = with_panel([])
        if markup.inline_keyboard:
            await update.effective_message.reply_text(
                "Личный кабинет VLESS и Hysteria2:",
                reply_markup=markup,
            )
        return

    if text == BTN_CONFIGS:
        await show_configs(update)
    elif text == BTN_ADD:
        await add_user_config(update)
    elif text == BTN_STATUS:
        await show_status(update)
    elif text == BTN_HELP:
        await help_cmd(update, context)
    elif text == BTN_ADMIN and is_admin(tg_user):
        await show_admin(update)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register_user(update.effective_user)
    user = get_user(update.effective_user.id)
    await update.effective_message.reply_text(
        f"AmneziaWG VPN\n\n"
        f"Ваш лимит конфигов: {user['config_count']}/{user['max_configs']}\n"
        "Каждый конфиг предназначен строго для одного устройства.",
        reply_markup=main_keyboard(update.effective_user),
    )
    await show_configs(update)


async def configs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_configs(update)


async def add_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await add_user_config(update)


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_status(update)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🗂 Мои конфиги — список устройств, файл, QR и удаление\n"
        "➕ Добавить конфиг — создать отдельный peer для нового устройства\n"
        "📊 Статус VPN — подключения всех устройств\n\n"
        "Один конфиг можно использовать только на одном устройстве.\n"
        "Личный кабинет VLESS и Hysteria2 — кнопка под следующим сообщением или меню «VPN-панель».",
        reply_markup=main_keyboard(update.effective_user),
    )
    panel_markup = with_panel([])
    if panel_markup.inline_keyboard:
        await update.effective_message.reply_text(
            "Личный кабинет VLESS и Hysteria2:",
            reply_markup=panel_markup,
        )


async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_admin(update)


async def post_init(application: Application):
    await application.bot.set_my_commands(
        [
            BotCommand("start", "Начать"),
            BotCommand("configs", "Мои конфиги"),
            BotCommand("add", "Добавить конфиг"),
            BotCommand("status", "Статус VPN"),
            BotCommand("help", "Помощь"),
            BotCommand("admin", "Админка"),
        ]
    )
    if MINIAPP_URL:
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
    app.add_handler(CommandHandler(["configs", "config"], configs_cmd))
    app.add_handler(CommandHandler("add", add_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    log.info("Starting Telegram bot")
    app.run_polling(allowed_updates=Update.ALL_TYPES)
