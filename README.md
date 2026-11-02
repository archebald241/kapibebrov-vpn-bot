# VPN Mini App

Панель Telegram для VLESS Reality и Hysteria2. AmneziaWG и текущий бот остаются отдельными: Mini App только добавляет учёт sing-box.

## Архитектура

- `vpn-manager.service` — существующий бот AmneziaWG. Второй процесс бота не запускается.
- `vpn-miniapp.service` — FastAPI на `127.0.0.1:8787`.
- Nginx публикует Mini App на `https://vpn.kapitanov.site:8444`. Порт 443 занят VLESS Reality и не используется.
- `sing-box.service` — боевой VPN. Меняются только списки `users` и локальный Clash API `127.0.0.1:9090`.
- База `/root/vpn-manager/vpn.db`. Старые таблицы `users`, `configs`, `peer_state` не удаляются.

```text
Telegram -> бот (AmneziaWG) и Mini App
Mini App -> Nginx :8444 -> FastAPI -> SQLite
FastAPI -> менеджер конфига -> sing-box
FastAPI -> Clash API 127.0.0.1:9090
```

## Структура

- `bot.py`, `database.py`, `awg_manager` / `panel_client.py` — прежний бот.
- `sb_store.py` — новые таблицы sing-box.
- `singbox/` — генерация, проверка и откат конфига.
- `services/` — срок, дельты трафика, наблюдаемые source IP.
- `api/` — авторизация Telegram и маршруты клиента и админа.
- `miniapp/` — React-приложение.
- `deploy/` — unit и сайт Nginx.

## Запуск

```bash
/root/vpn-manager/venv/bin/python main.py
/root/vpn-manager/venv-api/bin/uvicorn api.main:app --host 127.0.0.1 --port 8787
cd /root/vpn-manager/miniapp && npm install && npm run build
```

На сервере это делают systemd-юниты `vpn-manager.service` и `vpn-miniapp.service`.

Переменные в `.env`: `MINIAPP_URL`, `MINIAPP_ORIGIN`, `SESSION_SECRET`, `CLASH_API_SECRET`, `CLASH_API_CONTROLLER`, `SINGBOX_APPLY_ENABLED`. Секреты в git не коммитятся.

Администратор — `ADMIN_TELEGRAM_ID`. Роль проверяется на API при каждом запросе.

## Mini App и домен

Порт 443 занят Reality, поэтому панель слушает TCP `8444`.

1. На сайте порта 80 есть только `/.well-known/acme-challenge/`.
2. Сертификат: `certbot certonly --webroot -w /var/www/html -d vpn.kapitanov.site`.
3. Сайт: `/etc/nginx/sites-available/vpn-miniapp`.
4. Статика: `/var/www/vpn-miniapp`.

В BotFather ничего менять не нужно для кнопки Web App. Бот показывает «Открыть VPN-панель» и пункт меню, если `MINIAPP_URL` задан.

Клиент открывает свой кабинет `/app`. Администратор из того же приложения попадает на `/admin` и может открыть свой кабинет.

## Пользователи

Админ создаёт доступ по Telegram ID. У аккаунта есть срок (или бессрочно), лимит трафика в гигабайтах (или безлимит), период `month` / `total`, лимит одновременных source IP и флаги VLESS / Hysteria2.

Исходный пользователь sing-box записан администратору без смены UUID и пароля. Сброс этих ключей требует отдельного подтверждения.

Удаление в панели удаляет только запись sing-box, не конфиги AmneziaWG.

## Что реально ограничивает доступ

- Срок. Просроченный пользователь убирается из `users`, конфиг применяется через `sing-box check`, текущие потоки закрываются Clash API.
- Трафик. Считается сумма входящего и исходящего. В базе хранится накопленное значение и курсор по id соединения: пишется только положительная разница. Рестарт sing-box не обнуляет базу и не начисляет трафик повторно. Хвост между опросом (около 5 секунд) и закрытием потока может не попасть в сумму.
- Сессии. Это не отказ на рукопожатии. Сборка `1.13.19` без `with_v2ray_api` не умеет лимитировать сессию VLESS или Hysteria2 в момент входа. Панель считает уникальные source IP и закрывает лишние через `DELETE /connections/{id}`. Два устройства за одним NAT выглядят как одно. Смена IP мобильной сети выглядит как новая сессия. В интерфейсе это написано прямо.

Общий файл `/etc/sing-box/clash.yaml` не изменяется.

## Конфиг sing-box

Единственная точка записи — `singbox/manager.py`.

1. Читается текущий файл.
2. Копия пишется в `/var/backups/sing-box/config-YYYYmmddTHHMMSSZ.json` с правами `0600`.
3. Новый JSON проходит разбор, `sing-box check` и сверку Reality private key, short ID, server name, сертификатов Hysteria2, портов и outbound `direct`.
4. Файл заменяется атомарно.
5. `systemctl restart sing-box` вызывается только если содержимое изменилось.
6. Проверяются TCP `443` и UDP `8443`.
7. При ошибке возвращается предыдущая копия и сервис перезапускается снова.

Повторно применить ту же неудачную версию процесс не будет, пока учётные данные в базе не изменятся.

Ручной JSON в админке не может сменить ключи, порты и список пользователей. Пользователи задаются только карточками. Кнопка «Синхронизировать из базы» собирает конфиг из SQLite.

## Откат

Последняя копия перед Mini App: путь в `/var/backups/vpn-miniapp-latest.path`.

Откат sing-box:

```bash
systemctl stop vpn-miniapp
cp /var/backups/sing-box/config-YYYYMMDDTHHMMSSZ.json /etc/sing-box/config.json
sing-box check -c /etc/sing-box/config.json
systemctl restart sing-box
ss -lntu | awk '$5 ~ /:443$/ || $5 ~ /:8443$/'
```

Откат панели, не трогая VPN:

```bash
systemctl disable --now vpn-miniapp
rm /etc/nginx/sites-enabled/vpn-miniapp
nginx -t && systemctl reload nginx
```

Бот AmneziaWG при этом не останавливается. Если кнопка Mini App мешает, очистите `MINIAPP_URL` и перезапустите только `vpn-manager.service`.

## Проверки

```bash
cd /root/vpn-manager
/root/vpn-manager/venv/bin/python -m unittest test_vpn_manager.py
/root/vpn-manager/venv-api/bin/pytest tests -q
systemctl is-active sing-box vpn-manager vpn-miniapp nginx
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1/
```

Тесты работают на временных файлах и не перезаписывают `/etc/sing-box/config.json`.
