# VPN Mini App

Панель Telegram для одной подписки VLESS через WebSocket. Трафик снаружи идёт через бесплатный Cloudflare, поэтому клиенту доступен только этот протокол: Cloudflare проксирует HTTP(S), а UDP (Hysteria2) и Reality до origin не доходят. Бот открывает Mini App и принимает заявки. Доступ в sing-box появляется после кнопки «Принять».

## Архитектура

- `vpn-manager.service` — Telegram-бот. Второй процесс бота не запускается.
- `vpn-miniapp.service` — FastAPI на `127.0.0.1:8787`. Сейчас юнит работает от root, потому что ему нужны запись конфига sing-box и рестарт сервиса. Отдельный пользователь имеет смысл только вместе с правами на эти два действия.
- Nginx публикует панель, `/api/` и `/sub/` на `https://vpn.kapitanov.site`. WebSocket VLESS проксируется с `/edge-…` на `127.0.0.1:18080`. Файл сайта: `deploy/vpn-miniapp.nginx`.
- `sing-box.service` — боевой VPN. Меняются списки `users` и локальный Clash API `127.0.0.1:9090`.
- База `/root/vpn-manager/vpn.db`.
- Дополнительные VPN-ноды («дочки») — только edge: sing-box + nginx. Панель, бот и база на них не ставятся. Управление во вкладке «Сервера».

```text
Telegram -> бот и Mini App
Mini App -> Nginx :443 -> FastAPI -> SQLite
Клиент Clash -> Cloudflare -> Nginx /edge-… -> sing-box (main или дочка)
FastAPI -> менеджер конфига -> локальный sing-box
FastAPI -> SSH -> дочки (bootstrap + push UUID)
FastAPI -> Clash API 127.0.0.1:9090 (только основной узел)
```

## Структура

- `bot.py`, `database.py` — бот и общая база. Бот обрабатывает callback «Принять».
- `sb_store.py` — таблицы sing-box. Статус аккаунта: `pending`, `active`, `blocked`.
- `singbox/` — генерация, проверка и откат конфига.
- `services/` — срок, дельты трафика, наблюдаемые source IP, метрики хоста, уведомление админу.
- `api/` — авторизация Telegram и маршруты клиента и админа, включая `/api/admin/servers`.
- `services/daughter_*.py`, `services/remote_ssh.py` — bootstrap и push UUID на дочки по SSH.
- `miniapp/` — React-приложение на Material UI.
- `deploy/` — unit, сайт Nginx и шаблоны edge для дочек.

## Запуск

```bash
/root/vpn-manager/venv/bin/python main.py
/root/vpn-manager/venv-api/bin/uvicorn api.main:app --host 127.0.0.1 --port 8787
cd /root/vpn-manager/miniapp && npm install && npm run build
```

На сервере это делают systemd-юниты `vpn-manager.service` и `vpn-miniapp.service`.

Переменные в `.env`: `BOT_TOKEN`, `ADMIN_TELEGRAM_ID`, `MINIAPP_URL`, `MINIAPP_ORIGIN`, `SESSION_SECRET`, `CLASH_API_SECRET`, `CLASH_API_CONTROLLER`, `SINGBOX_APPLY_ENABLED`. Без `ADMIN_TELEGRAM_ID` бот и API не стартуют. Секреты в git не коммитятся.

Администратор — `ADMIN_TELEGRAM_ID`. Роль проверяется на API при каждом запросе.

## Mini App и домен

Публичный вход — один HTTPS-сайт из `deploy/vpn-miniapp.nginx`. Cloudflare стоит перед этим именем. Порт 443 на nginx принимает и панель, и WebSocket VLESS.

1. На сайте порта 80 есть только `/.well-known/acme-challenge/`.
2. Сертификат: `certbot certonly --webroot -w /var/www/html -d vpn.kapitanov.site`.
3. Сайт: `/etc/nginx/sites-available/vpn-miniapp`.
4. Статика: `/var/www/vpn-miniapp`.

В BotFather ничего менять не нужно для кнопки Web App. Бот показывает «Открыть VPN-панель» и пункт меню, если `MINIAPP_URL` задан.

Клиент открывает свой кабинет `/app`. Администратор из того же приложения попадает на `/admin` и может открыть свой кабинет.

## Пользователи

Кто сам открыл панель, получает аккаунт `pending`. Конфиг sing-box для него не меняется. Админу в Telegram приходит сообщение с кнопкой «Принять». Повторное открытие панели второе сообщение не шлёт. Та же кнопка есть в карточке пользователя, если сообщение в боте потерялось. «Отклонить» есть только в админке и ставит `blocked`. Пользователю бот ничего не пишет.

Админ создаёт доступ по Telegram ID сразу в статусе `active`, и конфиг применяется сразу. У аккаунта есть срок (или бессрочно), лимит трафика в гигабайтах (или безлимит), период `month` / `total`, лимит одновременных source IP и флаг VLESS.

Удаление в панели удаляет запись sing-box.

## Что реально ограничивает доступ

- Подтверждение. Пока статус `pending`, пользователя нет в `users` и ссылка подписки отвечает 404.
- Срок. Просроченный пользователь убирается из `users`, конфиг применяется через `sing-box check`, текущие потоки закрываются Clash API.
- Трафик. Считается сумма входящего и исходящего. В базе хранится накопленное значение и курсор по id соединения: пишется только положительная разница. Рестарт sing-box не обнуляет базу и не начисляет трафик повторно. Обычный опрос — около 5 секунд. Если у открытого аккаунта использовано больше 95% лимита, опрос учащается примерно до 1 секунды. Хвост между опросом и закрытием потока может не попасть в сумму.
- Сессии. Это не отказ на рукопожатии. Панель считает уникальные клиентские IP из Clash API и закрывает лишние через `DELETE /connections/{id}`. Клиентский IP доходит так: Cloudflare `CF-Connecting-IP` → nginx `real_ip` → `X-Forwarded-For` → sing-box. Без этого куска все соединения выглядят как `127.0.0.1` и счётчик сессий залипает на 1. Два устройства за одним NAT выглядят как одно. Смена IP мобильной сети выглядит как новая сессия. Snippet: `deploy/cloudflare-realip.nginx`.

Подписка отдаёт заголовок `subscription-userinfo`, чтобы Clash и Hiddify показывали расход и срок. Внутри профиля один или несколько узлов VLESS через WebSocket: основной плюс дочки со статусом bootstrap `ok`. Тот же `vless_uuid` на всех нодах. Ссылку подписки заново вставлять не нужно — достаточно обновления профиля в клиенте.

### Дочки («Сервера»)

1. В админке: имя, IP, SSH-пароль root, домен.
2. DNS/Cloudflare на домен дочки настраиваешь сам до запуска скрипта.
3. «Запустить скрипт» сначала проверяет Ubuntu/Debian, свободные TCP 80/443, localhost 18080/9090 и резолв домена, затем ставит sing-box, nginx и сертификат. Панель и порт 8787 на дочку не ставятся.
4. Основной сервис по SSH пушит список UUID при reconcile. Трафик и лимит сессий с дочек в этой версии не учитываются.

Общий файл `/etc/sing-box/clash.yaml` не изменяется.

## Конфиг sing-box

Единственная точка записи — `singbox/manager.py`.

1. Читается текущий файл.
2. Копия пишется в `/var/backups/sing-box/config-YYYYmmddTHHMMSSZ.json` с правами `0600`.
3. Новый JSON проходит разбор, `sing-box check` и сверку неизменяемых полей.
4. Файл заменяется атомарно.
5. `systemctl restart sing-box` вызывается только если содержимое изменилось.
6. Проверяются TCP `443` и UDP `8443`.
7. При ошибке возвращается предыдущая копия и сервис перезапускается снова.

Кнопка «Принять», создание и правки в админке применяют конфиг сразу. Фоновый цикл дополнительно сверяет базу примерно раз в 30 секунд. Повторно применить ту же неудачную версию процесс не будет, пока учётные данные в базе не изменятся.

Ручной JSON в админке не может сменить ключи, порты и список пользователей. Пользователи задаются только карточками. Кнопка «Синхронизировать из базы» собирает конфиг из SQLite.

На странице «Сервер» видны загрузка процессора, память, диск и скорость сети. Считаются они из `/proc` на самой машине. На компьютере без `/proc` блок метрик пустой.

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

Бот при этом не останавливается. Если кнопка Mini App мешает, очистите `MINIAPP_URL` и перезапустите только `vpn-manager.service`.

Копия базы, отдельно от копий конфига sing-box:

```bash
sqlite3 /root/vpn-manager/vpn.db ".backup /var/backups/sing-box/vpn-$(date -u +%Y%m%dT%H%M%SZ).db"
```

## Проверки на сервере

```bash
systemctl is-active sing-box vpn-manager vpn-miniapp nginx
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1/
```
