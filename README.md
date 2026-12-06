# График дежурств — Telegram Mini App

Приложение для учителя: автоматический график дежурств учеников (по умолчанию 8А — четверг, 9А — пятница),
учёт пропусков и отработок, автозамена, история, уведомления через бота, экспорт в PDF и Excel.

## Статус

| Этап | Что | Статус |
|---|---|---|
| 1 | Анализ и бизнес-логика — [`docs/01-analysis.md`](docs/01-analysis.md) | ✅ согласован |
| 2 | Архитектура, БД, API, алгоритм — [`docs/02-architecture.md`](docs/02-architecture.md) | на согласовании |
| 3 | Дизайн — [`docs/03-ui-ux.md`](docs/03-ui-ux.md), прототип [`design/prototype.html`](design/prototype.html) | на согласовании |
| 4 | Разработка (frontend, backend, PostgreSQL, Telegram) | не начат |
| 5 | Тестирование | не начат |
| 6 | Развёртывание (Docker, VPS, HTTPS) | не начат |

## Как посмотреть дизайн

Скачайте `design/prototype.html` и откройте в любом браузере (на компьютере или телефоне).
Скриншоты экранов — в [`design/screens/`](design/screens).

## Стек

React + TypeScript + Tailwind · Python + FastAPI · PostgreSQL + SQLAlchemy · aiogram 3 · Docker + Caddy (HTTPS).
