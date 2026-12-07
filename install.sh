#!/usr/bin/env bash
# Установка «Графика дежурств» на сервер одной командой:
#
#   curl -fsSL https://raw.githubusercontent.com/tikhonfree/raspisanie/HEAD/install.sh | sudo bash
#
# Скрипт спросит токен бота и ваш Telegram ID, сам настроит HTTPS, базу данных,
# резервное копирование и запустит бота. Повторный запуск обновляет приложение.
#
# Можно без вопросов: BOT_TOKEN=... ADMIN_IDS=... [DOMAIN=...] bash install.sh
set -euo pipefail
# Весь скрипт внутри функции: bash прочитает его целиком до запуска,
# поэтому обновление файла через git во время работы ему не мешает.
main() {

REPO_URL="${REPO_URL:-https://github.com/tikhonfree/raspisanie.git}"
BRANCH="${BRANCH:-}"
DIR="${INSTALL_DIR:-/opt/raspisanie}"

c_ok=$'\e[32m'; c_err=$'\e[31m'; c_b=$'\e[1m'; c_dim=$'\e[2m'; c_0=$'\e[0m'
say()  { echo "${c_b}==>${c_0} $*"; }
ok()   { echo "${c_ok}✔${c_0} $*"; }
fail() { echo "${c_err}✘ $*${c_0}" >&2; exit 1; }
ask()  { # ask "Вопрос" ПЕРЕМЕННАЯ [по умолчанию]
  local q="$1" var="$2" def="${3:-}" ans=""
  if [ -n "$def" ]; then q="$q ${c_dim}[$def]${c_0}"; fi
  read -r -p "$q: " ans < /dev/tty || fail "Не удалось прочитать ответ (нет терминала)"
  printf -v "$var" '%s' "${ans:-$def}"
}

[ "$(id -u)" -eq 0 ] || fail "Запустите от имени root: добавьте sudo перед bash"
[ -r /dev/tty ] || [ -n "${BOT_TOKEN:-}" ] || fail "Нет терминала для вопросов. Передайте BOT_TOKEN и ADMIN_IDS через переменные окружения"

echo
echo "${c_b}📋 Установка «График дежурств» — Telegram Mini App${c_0}"
echo

# ---------------------------------------------------------------- 1. системные пакеты и Docker
need_pkg() { command -v "$1" >/dev/null 2>&1; }
if need_pkg apt-get; then
  if ! need_pkg git || ! need_pkg curl || ! need_pkg openssl; then
    say "Устанавливаю git, curl, openssl…"
    apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git curl openssl ca-certificates >/dev/null
  fi
fi
need_pkg git && need_pkg curl && need_pkg openssl || fail "Нужны git, curl и openssl. Установите их и запустите скрипт снова"

if ! need_pkg docker; then
  say "Устанавливаю Docker (несколько минут)…"
  if ! curl -fsSL https://get.docker.com | sh >/dev/null 2>&1; then
    need_pkg apt-get || fail "Не удалось установить Docker автоматически. Установите его вручную: https://docs.docker.com/engine/install/"
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io >/dev/null
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker-compose-v2 >/dev/null 2>&1 \
      || DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker-compose-plugin >/dev/null 2>&1 || true
  fi
  systemctl enable --now docker >/dev/null 2>&1 || true
fi
docker compose version >/dev/null 2>&1 || fail "Не найден docker compose. Установите пакет docker-compose-plugin"
ok "Docker готов"

# Если Docker Hub недоступен (бывает на серверах в России) — подключаем зеркала
if ! docker pull -q postgres:16-alpine >/dev/null 2>&1; then
  say "Docker Hub недоступен, подключаю зеркала…"
  mkdir -p /etc/docker
  [ -f /etc/docker/daemon.json ] && cp /etc/docker/daemon.json /etc/docker/daemon.json.bak
  cat > /etc/docker/daemon.json <<'JSON'
{ "registry-mirrors": ["https://mirror.gcr.io", "https://dockerhub.timeweb.cloud", "https://huecker.io"] }
JSON
  systemctl restart docker
  sleep 3
  docker pull -q postgres:16-alpine >/dev/null 2>&1 || fail "Не удаётся скачать образы Docker. Проверьте интернет на сервере"
fi

# ---------------------------------------------------------------- 2. код приложения
if [ -d "$DIR/.git" ]; then
  say "Обновляю код в $DIR…"
  git -C "$DIR" fetch -q origin
  git -C "$DIR" reset -q --hard "origin/${BRANCH:-$(git -C "$DIR" rev-parse --abbrev-ref HEAD)}"
else
  say "Скачиваю приложение в $DIR…"
  git clone -q ${BRANCH:+-b "$BRANCH"} "$REPO_URL" "$DIR" || fail "Не удалось скачать $REPO_URL. Репозиторий должен быть публичным"
fi
cd "$DIR"
ok "Код получен ($(git rev-parse --short HEAD))"

# ---------------------------------------------------------------- 3. настройки
if [ -f .env ] && [ -z "${RECONFIGURE:-}" ]; then
  ok "Настройки уже есть (.env). Чтобы ввести их заново: RECONFIGURE=1 bash install.sh"
  set -a; . ./.env; set +a
else
  echo
  echo "${c_b}Шаг 1 из 3. Токен бота${c_0}"
  echo "  Откройте @BotFather в Telegram → /newbot → придумайте имя → скопируйте токен."
  while :; do
    [ -n "${BOT_TOKEN:-}" ] || ask "  Вставьте токен" BOT_TOKEN
    BOT_TOKEN="$(echo "$BOT_TOKEN" | tr -d '[:space:]')"
    if ! [[ "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]]; then
      echo "  ${c_err}Это не похоже на токен (пример: 1234567890:AAH…).${c_0}"; BOT_TOKEN=""; continue
    fi
    [ -n "${SKIP_TOKEN_CHECK:-}" ] && break  # только для автотестов установщика
    resp="$(curl -s --max-time 15 "https://api.telegram.org/bot${BOT_TOKEN}/getMe" || true)"
    if echo "$resp" | grep -q '"ok":true'; then
      BOT_NAME="$(echo "$resp" | sed -n 's/.*"username":"\([^"]*\)".*/\1/p')"
      ok "Бот найден: @${BOT_NAME}"; break
    elif [ -z "$resp" ]; then
      echo "  ${c_dim}Не удалось проверить токен (нет связи с api.telegram.org). Продолжаю.${c_0}"; break
    else
      echo "  ${c_err}Telegram не принял токен. Проверьте и вставьте ещё раз.${c_0}"; BOT_TOKEN=""
    fi
  done

  echo
  echo "${c_b}Шаг 2 из 3. Ваш Telegram ID${c_0}"
  echo "  Напишите боту @userinfobot — он ответит числом (Id). Несколько ID — через запятую."
  while :; do
    [ -n "${ADMIN_IDS:-}" ] || ask "  Ваш ID" ADMIN_IDS
    ADMIN_IDS="$(echo "$ADMIN_IDS" | tr -d '[:space:]')"
    [[ "$ADMIN_IDS" =~ ^[0-9]+(,[0-9]+)*$ ]] && break
    echo "  ${c_err}ID — это только цифры, например 123456789.${c_0}"; ADMIN_IDS=""
  done
  ok "Руководитель: $ADMIN_IDS"

  echo
  echo "${c_b}Шаг 3 из 3. Адрес сайта (для HTTPS)${c_0}"
  IP="$(curl -4 -s --max-time 10 https://api.ipify.org || curl -4 -s --max-time 10 https://ifconfig.me || true)"
  AUTO_DOMAIN=""
  [ -n "$IP" ] && AUTO_DOMAIN="${IP//./-}.sslip.io"
  if [ -z "${DOMAIN:-}" ]; then
    echo "  Если есть свой домен, направьте его на IP сервера ${IP:-?} и введите его."
    echo "  Нет домена — просто нажмите Enter, адрес будет создан автоматически."
    ask "  Домен" DOMAIN "$AUTO_DOMAIN"
  fi
  DOMAIN="$(echo "$DOMAIN" | tr -d '[:space:]' | sed -e 's#^https\?://##' -e 's#/.*$##')"
  [ -n "$DOMAIN" ] || fail "Не удалось определить адрес сервера. Укажите домен: DOMAIN=example.ru bash install.sh"
  TIMEZONE="${TIMEZONE:-Europe/Moscow}"

  umask 077
  cat > .env <<ENV
# Создано install.sh $(date '+%Y-%m-%d %H:%M'). Не публикуйте этот файл: в нём токен бота.
BOT_TOKEN=${BOT_TOKEN}
ADMIN_IDS=${ADMIN_IDS}
DOMAIN=${DOMAIN}
WEBAPP_URL=https://${DOMAIN}
TIMEZONE=${TIMEZONE}
POSTGRES_PASSWORD=$(openssl rand -hex 24)
ENV
  chmod 600 .env
  umask 022
  set -a; . ./.env; set +a
  ok "Настройки сохранены в $DIR/.env"
fi

# ---------------------------------------------------------------- 4. порты и запуск
if need_pkg ufw && ufw status 2>/dev/null | grep -q "Status: active"; then
  ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
fi
port_owner() {  # кто держит порт $1, кроме нашего Caddy: docker:имя | service:юнит:программа | pid:номер:программа
  local c pid unit name
  c="$(docker ps --filter "publish=$1" --format '{{.Names}}' 2>/dev/null | grep -v '^raspisanie-' | head -1 || true)"
  if [ -n "$c" ]; then echo "docker:$c"; return 0; fi
  pid="$(ss -ltnpH "sport = :$1" 2>/dev/null | grep -v docker-proxy | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2 || true)"
  [ -n "$pid" ] || return 0
  unit="$(ps -o unit= -p "$pid" 2>/dev/null | tr -d ' ' || true)"
  name="$(ps -o comm= -p "$pid" 2>/dev/null | tr -d ' ' || true)"
  if [[ "$unit" == *.service ]]; then echo "service:$unit:$name"; else echo "pid:$pid:$name"; fi
}
free_port() {
  local p="$1" o kind rest desc A=""
  o="$(port_owner "$p")"; [ -n "$o" ] || return 0
  kind="${o%%:*}"; rest="${o#*:}"
  case "$kind" in
    docker)  desc="контейнер Docker «$rest»" ;;
    service) desc="служба ${rest%%:*} (${rest#*:})" ;;
    *)       desc="программа ${rest#*:} (PID ${rest%%:*})" ;;
  esac
  echo
  echo "${c_err}Порт $p занят: $desc.${c_0}"
  echo "  Приложению нужны порты 80 и 443 — через них выдаётся HTTPS-сертификат, без него Telegram не откроет приложение."
  echo "  Если через $desc работает другой сайт или панель, они перестанут открываться."
  ask "  Остановить и отключить автозапуск? (да/нет)" A "нет"
  [ "$A" = "да" ] || fail "Освободите порт $p и запустите установку снова"
  case "$kind" in
    docker)  docker update --restart=no "$rest" >/dev/null 2>&1 || true; docker stop "$rest" >/dev/null ;;
    service) systemctl disable --now "${rest%%:*}" >/dev/null 2>&1 || true ;;
    *)       kill "${rest%%:*}" 2>/dev/null || true ;;
  esac
  sleep 3
  [ -z "$(port_owner "$p")" ] || fail "Порт $p всё ещё занят. Освободите его вручную и запустите установку снова"
  ok "Порт $p освобождён"
}
free_port 80
free_port 443

# Команда для управления: raspisanie status | logs | restart | update | backup | restore <файл> | config
cat > /usr/local/bin/raspisanie <<CLI
#!/usr/bin/env bash
cd "$DIR" || exit 1
case "\${1:-help}" in
  status)  docker compose ps ;;
  logs)    docker compose logs -f --tail=100 app ;;
  restart) docker compose restart app ;;
  update)  git -C "$DIR" fetch -q origin && git -C "$DIR" reset -q --hard '@{u}' && bash "$DIR/install.sh" ;;
  stop)    docker compose stop ;;
  start)   docker compose up -d ;;
  backup)  f="backups/raspisanie_manual_\$(date +%Y-%m-%d_%H%M).sql.gz"
           docker compose exec -T db pg_dump -U raspisanie -d raspisanie --clean --if-exists | gzip > "\$f" && echo "Готово: $DIR/\$f" ;;
  restore) [ -f "\${2:-}" ] || { echo "Укажите файл: raspisanie restore backups/имя.sql.gz"; exit 1; }
           read -r -p "Текущие данные будут заменены копией \$2. Продолжить? (да/нет) " a; [ "\$a" = "да" ] || exit 1
           docker compose stop app && gunzip -c "\$2" | docker compose exec -T db psql -q -U raspisanie -d raspisanie >/dev/null \
             && docker compose start app && echo "Восстановлено" ;;
  config)  RECONFIGURE=1 bash "$DIR/install.sh" ;;
  doctor)  bash "$DIR/deploy/doctor.sh" ;;
  *) echo "Команды: raspisanie status | logs | restart | update | stop | start | backup | restore <файл> | config | doctor" ;;
esac
CLI
chmod +x /usr/local/bin/raspisanie

mkdir -p backups
say "Собираю и запускаю приложение (первый раз — 3–5 минут)…"
docker compose up -d --build --remove-orphans >/tmp/raspisanie-install.log 2>&1 || {
  tail -30 /tmp/raspisanie-install.log; echo; bash "$DIR/deploy/doctor.sh" || true
  fail "Не удалось запустить. Полный журнал: /tmp/raspisanie-install.log"; }


say "Жду, пока приложение запустится и получит HTTPS-сертификат…"
for i in $(seq 1 "${WAIT_TRIES:-60}"); do
  if curl -fsk --max-time 5 "https://${DOMAIN}/health" >/dev/null 2>&1; then READY=1; break; fi
  sleep 5
done
if [ -n "${READY:-}" ] && ! curl -fs --max-time 5 "https://${DOMAIN}/health" >/dev/null 2>&1; then
  echo "  ${c_dim}Сертификат HTTPS ещё выпускается — обычно это занимает до минуты.${c_0}"
fi

echo
if [ -n "${READY:-}" ]; then
  ok "${c_b}Готово! Приложение работает: https://${DOMAIN}${c_0}"
else
  echo "${c_err}Приложение запущено, но адрес https://${DOMAIN} пока не открывается. Ищу причину…${c_0}"
  echo
  bash "$DIR/deploy/doctor.sh" || true
fi
echo
echo "Что дальше:"
echo "  1. Откройте своего бота${BOT_NAME:+ @$BOT_NAME} в Telegram и нажмите «Старт»."
echo "  2. Нажмите кнопку «📋 Открыть график» — запустится мастер настройки."
echo
echo "Управление: ${c_b}raspisanie${c_0} status | logs | restart | update | backup | restore | config | doctor"
echo "Резервные копии базы делаются каждый день в $DIR/backups"
}
main "$@"
