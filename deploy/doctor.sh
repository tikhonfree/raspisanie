#!/usr/bin/env bash
# Проверка установки: raspisanie doctor
# Ищет, почему мини-приложение не открывается, и пишет, что сделать.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

c_ok=$'\e[32m'; c_err=$'\e[31m'; c_warn=$'\e[33m'; c_b=$'\e[1m'; c_0=$'\e[0m'
good() { echo "${c_ok}✔${c_0} $*"; }
bad()  { echo "${c_err}✘ $*${c_0}"; PROBLEMS=$((PROBLEMS + 1)); }
warn() { echo "${c_warn}! $*${c_0}"; }
fix()  { echo "    → $*"; }
PROBLEMS=0

DOMAIN="$(grep -E '^DOMAIN=' .env 2>/dev/null | cut -d= -f2- | tr -d '"')"
echo "${c_b}Проверка «График дежурств»${c_0}  адрес: https://${DOMAIN:-?}"
echo

# 1. Контейнеры
for svc in db app caddy; do
  st="$(docker compose ps --format '{{.State}} {{.Health}}' "$svc" 2>/dev/null | head -1)"
  case "$st" in
    "running healthy"|"running ") good "$svc: работает" ;;
    "running starting") warn "$svc: запускается, подождите минуту" ;;
    "") bad "$svc: не запущен"; fix "запустите: raspisanie start" ;;
    *) bad "$svc: $st"
       echo "    Последние строки журнала $svc:"; docker compose logs --tail=15 "$svc" 2>&1 | sed 's/^/      /' ;;
  esac
done

# 2. Приложение отвечает внутри сервера
if docker compose exec -T app python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)" >/dev/null 2>&1; then
  good "приложение отвечает"
else
  bad "приложение не отвечает"
  echo "    Последние строки журнала:"; docker compose logs --tail=20 app 2>&1 | sed 's/^/      /'
fi

# 3. Домен указывает на этот сервер
IP="$(curl -4 -s --max-time 8 https://api.ipify.org || curl -4 -s --max-time 8 https://ifconfig.me || true)"
DNS="$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk 'NR==1{print $1}')"
if [ -z "$DNS" ]; then
  bad "домен $DOMAIN не находится в DNS"; fix "проверьте написание домена: raspisanie config"
elif [ -n "$IP" ] && [ "$DNS" != "$IP" ]; then
  bad "домен $DOMAIN указывает на $DNS, а у сервера адрес $IP"; fix "поправьте A-запись домена или выберите адрес по умолчанию: raspisanie config"
else
  good "домен указывает на этот сервер ($DNS)"
fi

# 4. Порты 80 и 443: открыты ли и не заняты ли чужой программой
for p in 80 443; do
  other="$(docker ps --filter "publish=$p" --format '{{.Names}}' 2>/dev/null | grep -v '^raspisanie-' | head -1)"
  [ -n "$other" ] && other="контейнер Docker «$other»"
  if [ -z "$other" ] && command -v ss >/dev/null 2>&1; then
    other="$(ss -ltnpH "sport = :$p" 2>/dev/null | grep -v docker-proxy | grep -oE 'users:\(\("[^"]+' | head -1 | sed 's/users:(("//')"
  fi
  if [ -n "$other" ]; then
    bad "порт $p занят: $other"
    fix "запустите установку ещё раз — она покажет, кто занял порт, и предложит его освободить"
  elif timeout 3 bash -c "</dev/tcp/127.0.0.1/$p" 2>/dev/null; then
    good "порт $p открыт на сервере"
  else
    bad "порт $p никто не слушает"; fix "выполните: raspisanie start"
  fi
done

# 5. Брандмауэр на самом сервере
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  if ufw status | grep -qE '^(80|443)(/tcp)?\s+ALLOW'; then good "ufw пропускает 80 и 443"
  else bad "ufw закрывает порты 80/443"; fix "выполните: ufw allow 80/tcp && ufw allow 443/tcp"; fi
fi
if command -v iptables >/dev/null 2>&1 && iptables -S INPUT 2>/dev/null | grep -q -- '-P INPUT DROP'; then
  if ! iptables -S INPUT | grep -qE -- '--dport (80|443)'; then
    warn "iptables по умолчанию блокирует входящие соединения"
    fix "выполните: iptables -I INPUT -p tcp --dport 80 -j ACCEPT && iptables -I INPUT -p tcp --dport 443 -j ACCEPT"
  fi
fi

# 6. HTTPS-сертификат (по журналу Caddy)
# только сообщения о выпуске сертификата, без ошибок проксирования
LOG="$(docker compose logs --tail=400 caddy 2>&1 | grep -iE 'tls|acme|obtain|certificate')"
if curl -fs --max-time 8 --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/health" >/dev/null 2>&1; then
  good "HTTPS-сертификат получен"
elif [ "$DOMAIN" = "localhost" ] && curl -fsk --max-time 8 "https://localhost/health" >/dev/null 2>&1; then
  good "HTTPS работает (localhost — тестовый сертификат)"
elif echo "$LOG" | grep -qiE 'rateLimited|too many certificates|rate limit'; then
  bad "Let's Encrypt временно не выдаёт сертификаты для этого домена (лимит)"
  fix "лучше всего — свой домен: raspisanie config и введите его; или подождите несколько часов"
elif echo "$LOG" | grep -qiE 'lookup acme|letsencrypt.org.*(no such host|i/o timeout|connection refused)'; then
  bad "сервер не может связаться с Let's Encrypt (исходящие соединения или DNS)"
  fix "проверьте интернет на сервере: curl -I https://acme-v02.api.letsencrypt.org/directory"
  fix "если не открывается — напишите в поддержку хостинга, что нужен доступ к letsencrypt.org"
elif echo "$LOG" | grep -qiE 'Timeout during connect|likely firewall|Connection refused|urn:ietf:params:acme:error:connection'; then
  bad "Let's Encrypt не может достучаться до сервера по портам 80/443"
  fix "откройте порты 80 и 443 (TCP) в панели хостинга: раздел «Firewall», «Брандмауэр» или «Сеть»"
  fix "после этого: docker compose restart caddy  (сертификат придёт за 1–2 минуты)"
elif echo "$LOG" | grep -qiE 'NXDOMAIN|DNS problem|no valid A records'; then
  bad "Let's Encrypt не видит домен в DNS"; fix "проверьте домен: raspisanie config"
else
  warn "сертификата пока нет — Caddy ещё пытается его получить"
  echo "$LOG" | grep -iE 'error|obtain' | tail -5 | sed 's/^/      /'
  fix "подождите 2–3 минуты и запустите raspisanie doctor снова"
fi

echo
if [ "$PROBLEMS" -eq 0 ]; then
  echo "${c_ok}${c_b}Серьёзных проблем не найдено.${c_0} Откройте https://$DOMAIN в браузере, потом бота в Telegram."
else
  echo "${c_err}${c_b}Найдено проблем: $PROBLEMS.${c_0} Исправьте по подсказкам (→) и запустите raspisanie doctor снова."
fi
