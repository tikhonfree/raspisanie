# График дежурств — Telegram Mini App

Приложение для учителя: автоматический график дежурств учеников для любых классов и дней недели,
учёт пропусков и отработок, автозамена, история, уведомления через бота, экспорт в PDF и Excel.

## Установка на сервер — одна команда

Нужен сервер Ubuntu/Debian (1 ГБ памяти достаточно) и бот, созданный у [@BotFather](https://t.me/BotFather).

```bash
curl -fsSL https://raw.githubusercontent.com/tikhonfree/raspisanie/HEAD/install.sh | sudo bash
```

Скрипт сам установит Docker, скачает приложение и спросит три вещи:

1. **Токен бота** — его выдаёт @BotFather (скрипт проверит, что токен рабочий).
2. **Ваш Telegram ID** — число, его показывает бот [@userinfobot](https://t.me/userinfobot).
   Несколько руководителей — через запятую.
3. **Домен** — можно просто нажать Enter: адрес вида `1-2-3-4.sslip.io` будет создан автоматически,
   HTTPS-сертификат получается сам.

После этого всё запускается само: база данных, бот, мини-приложение, ежедневные резервные копии.
Откройте своего бота в Telegram, нажмите «Старт» → кнопку «Открыть». Приложение запускается чистым:
сначала покажет в картинках, что и как настраивать, затем по шагам поможет добавить классы и учеников.

> Репозиторий должен быть публичным, иначе сервер не сможет его скачать.

### Управление

```bash
raspisanie status
```

| Команда | Что делает |
|---|---|
| `raspisanie status` | состояние контейнеров |
| `raspisanie logs` | журнал приложения |
| `raspisanie restart` | перезапуск |
| `raspisanie update` | обновить до последней версии |
| `raspisanie backup` | резервная копия прямо сейчас (`/opt/raspisanie/backups`) |
| `raspisanie restore файл.sql.gz` | восстановить из копии |
| `raspisanie config` | поменять токен, ID руководителей или домен |
| `raspisanie stop` / `start` | остановить / запустить |

Помощников руководитель приглашает в приложении: «Настройки → Помощники → Пригласить».

## Как выглядит

Скриншоты всех экранов настоящего приложения — в [`docs/screens/`](docs/screens):
обучение в картинках (00-guide), первая настройка (01–04), главная, расписание, отметка, ученики, история, настройки, тёмная тема (16–18).

## Статус

| Этап | Что | Статус |
|---|---|---|
| 1 | Анализ и бизнес-логика — [`docs/01-analysis.md`](docs/01-analysis.md) | ✅ |
| 2 | Архитектура, БД, API, алгоритм — [`docs/02-architecture.md`](docs/02-architecture.md) | ✅ |
| 3 | Дизайн — [`docs/03-ui-ux.md`](docs/03-ui-ux.md), прототип [`design/prototype.html`](design/prototype.html) | ✅ |
| 4 | Разработка: React-приложение, FastAPI, PostgreSQL, бот | ✅ |
| 5 | Тесты: движок (сценарии + property-based), API на SQLite и PostgreSQL | ✅ 29 тестов |
| 6 | Docker, HTTPS (Caddy), резервные копии, установка одной командой | ✅ |

Отличия реализации от документа архитектуры: одна установка на одного руководителя (ID из установки),
бот работает через polling в том же процессе, напоминания — встроенный цикл вместо APScheduler.

## Структура

```
backend/   FastAPI, движок расписания (app/engine), бот (app/bot.py), миграции, тесты
frontend/  React + TypeScript + Tailwind (мини-приложение)
deploy/    Caddyfile, скрипт резервного копирования
install.sh установщик
```

## Разработка

```bash
cd backend && pip install -r requirements-dev.txt && pytest
```

```bash
cd frontend && npm ci && npm run build
```

## Стек

React + TypeScript + Tailwind · Python + FastAPI · PostgreSQL + SQLAlchemy · aiogram 3 · Docker + Caddy (HTTPS).
