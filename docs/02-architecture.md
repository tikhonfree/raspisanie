# Этап 2. Архитектура

Документ опирается на `01-analysis.md` (бизнес-правила и принятые решения).
Статус: **на согласование**. Код по этому документу пишется на этапе 4.

---

## 1. Ключевые архитектурные решения

| Решение | Почему |
|---|---|
| **Многопользовательский продукт («пространства»)** | «Универсально под всех»: любой учитель открывает бота и создаёт своё пространство. Данные пространств полностью изолированы. Добавить это сейчас дёшево, а переделывать потом дорого |
| **Все правила — настройки класса**, а не константы в коде | Дни недели, число дежурных, штраф за пропуск, лимиты задаёт учитель |
| **Журнал фактов + чистый движок расписания** | Движок — функция без БД и сети: на вход факты и настройки, на выход состояние и прогноз. Тестируется изолированно, детерминирован |
| **Монолит: FastAPI + бот + планировщик в одном Python-приложении** | Для нагрузки «сотни учителей» отдельные сервисы и брокер очередей не нужны: меньше точек отказа, проще развёртывание |
| **Авторизация только через Telegram `initData`** | Без паролей. Подпись проверяется на сервере при каждом запросе |
| **PostgreSQL** | Транзакции, ограничения уникальности (один ученик — одно место на дате), блокировки при пересчёте |

---

## 2. Компоненты системы

```mermaid
flowchart LR
    U[Учитель в Telegram] -->|открывает Mini App| FE[Frontend<br/>React + TS + Tailwind]
    U <-->|сообщения| TG[Telegram Bot API]
    FE -->|HTTPS /api/v1<br/>Authorization: tma initData| CADDY[Caddy<br/>HTTPS, статика]
    TG -->|webhook| CADDY
    CADDY --> API[Backend: FastAPI]
    subgraph Backend-контейнер
      API --> SVC[Сервисы]
      SVC --> ENG[Движок расписания<br/>чистые функции]
      BOT[Бот aiogram 3] --> SVC
      SCH[Планировщик APScheduler] --> SVC
    end
    SVC --> DB[(PostgreSQL)]
    SCH -->|уведомления| TG
    BK[Резервное копирование<br/>pg_dump по расписанию] --> DB
```

| Компонент | Технология | Назначение |
|---|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind, TanStack Query, React Router | Mini App: все экраны |
| Telegram SDK | `telegram-web-app.js` (официальный скрипт) + тонкая типизированная обёртка | Тема, кнопки «Назад»/главная, haptic, `initData` |
| Backend API | Python 3.12, FastAPI, Pydantic v2 | REST API |
| ORM и миграции | SQLAlchemy 2 (async) + asyncpg, Alembic | Работа с PostgreSQL |
| Бот | aiogram 3 (webhook) | Создание пространства, приглашения, уведомления, кнопка открытия Mini App |
| Планировщик | APScheduler 3, задачи в PostgreSQL | Напоминания по расписанию |
| Экспорт | WeasyPrint (PDF), openpyxl (Excel) | Выгрузка и печать |
| Прокси | Caddy 2 | HTTPS-сертификаты, раздача статики фронтенда, проксирование API |
| Тесты | pytest, Hypothesis; Vitest для фронтенда | Модульные, property-based и API-тесты |

**Почему не Celery/Redis:** задач немного (несколько напоминаний в день на пространство), APScheduler
с хранилищем в PostgreSQL справляется. Если нагрузка вырастет, отправку можно вынести в отдельный процесс.

**Почему официальный `telegram-web-app.js`, а не сторонний SDK:** он всегда актуален, а нужен
нам небольшой набор функций (тема, кнопки, `initData`, haptic). Тонкая обёртка на TS проще,
чем ещё одна зависимость.

---

## 3. Структура репозитория

```
raspisanie/
├── docs/                      # документация этапов
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/versions/      # миграции БД
│   ├── app/
│   │   ├── main.py            # создание FastAPI, подключение роутеров, жизненный цикл
│   │   ├── config.py          # настройки из переменных окружения
│   │   ├── db.py              # движок SQLAlchemy, сессии
│   │   ├── models/            # ORM-модели (таблицы)
│   │   ├── schemas/           # Pydantic-схемы запросов и ответов
│   │   ├── api/
│   │   │   ├── deps.py        # авторизация initData, проверка доступа к пространству
│   │   │   └── routers/       # workspaces, groups, students, schedule, attendance, history, export…
│   │   ├── engine/            # ДВИЖОК РАСПИСАНИЯ (без БД и сети)
│   │   │   ├── types.py       # входные/выходные структуры
│   │   │   ├── state.py       # состояние класса: круг, долги, кредиты, серии
│   │   │   ├── replay.py      # проигрывание фактов
│   │   │   ├── projection.py  # построение прогноза
│   │   │   └── calendar.py    # даты дежурств с учётом каникул
│   │   ├── services/          # бизнес-операции: пересчёт, посещаемость, импорт, аудит
│   │   ├── telegram/
│   │   │   ├── auth.py        # проверка подписи initData
│   │   │   └── bot.py         # обработчики бота
│   │   ├── notifications/     # формирование и отправка уведомлений, задачи планировщика
│   │   └── exports/           # PDF и Excel
│   └── tests/
│       ├── engine/            # сценарии из анализа + property-based тесты
│       └── api/               # тесты API на тестовой БД
├── frontend/
│   ├── package.json, vite.config.ts, tailwind.config.ts
│   └── src/
│       ├── main.tsx, App.tsx  # точка входа, маршруты
│       ├── telegram/          # обёртка над Telegram WebApp
│       ├── api/               # клиент API и типы
│       ├── pages/             # Главная, Расписание, Ученики, Посещаемость, История, Настройки, Мастер
│       ├── components/        # карточки, списки, календарь, нижняя навигация, диалоги
│       └── styles/            # Tailwind, переменные темы Telegram
├── deploy/
│   ├── docker-compose.yml
│   ├── Caddyfile
│   ├── backup/                # скрипт и расписание резервного копирования
│   └── .env.example           # перечень переменных окружения (без секретов)
└── README.md                  # запуск и развёртывание
```

---

## 4. Модель данных

### 4.1. ER-диаграмма

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : "состоит"
    WORKSPACE ||--o{ MEMBERSHIP : "участники"
    WORKSPACE ||--o{ INVITE : "приглашения"
    WORKSPACE ||--o{ GROUP : "классы"
    WORKSPACE ||--o{ CALENDAR_PERIOD : "каникулы и праздники"
    WORKSPACE ||--o{ AUDIT_LOG : "журнал"
    WORKSPACE ||--o{ NOTIFICATION : "уведомления"
    GROUP ||--o{ STUDENT : "ученики"
    GROUP ||--o{ DUTY_DATE : "даты дежурств"
    STUDENT ||--o{ STUDENT_EXCLUSION : "временные исключения"
    STUDENT ||--o{ LEDGER_ADJUSTMENT : "ручные корректировки"
    DUTY_DATE ||--o{ DUTY_SLOT : "места"
    DUTY_DATE ||--o{ DUTY_UNAVAILABLE : "не было в школе"
    STUDENT ||--o{ DUTY_SLOT : "назначен / фактически"

    USER {
        bigint id PK
        bigint telegram_id UK
        text first_name
        text username
        timestamptz created_at
    }
    WORKSPACE {
        uuid id PK
        text name
        text timezone
        date year_start
        date year_end
        jsonb notify_settings
        timestamptz created_at
    }
    MEMBERSHIP {
        uuid workspace_id FK
        bigint user_id FK
        text role "owner | assistant"
        timestamptz created_at
    }
    INVITE {
        text code PK
        uuid workspace_id FK
        text role
        timestamptz expires_at
        bigint used_by FK
    }
    GROUP {
        uuid id PK
        uuid workspace_id FK
        text name "8А"
        smallint_arr weekdays "4 = четверг"
        smallint seats_default "2"
        smallint duties_per_absence "1..3"
        smallint max_consecutive "null = без ограничения"
        smallint max_debt "null = без ограничения"
        bool auto_substitute
        bool archived
    }
    STUDENT {
        uuid id PK
        uuid group_id FK
        text full_name
        int position "порядок в очереди"
        date active_from
        date archived_at "null = активен"
    }
    STUDENT_EXCLUSION {
        uuid id PK
        uuid student_id FK
        date date_from
        date date_to "null = бессрочно"
        text reason
    }
    LEDGER_ADJUSTMENT {
        uuid id PK
        uuid student_id FK
        date effective_date
        text kind "debt | credit | served_in_round"
        int delta
        text reason
        bigint author_id FK
    }
    CALENDAR_PERIOD {
        uuid id PK
        uuid workspace_id FK
        uuid group_id "null = все классы"
        date date_from
        date date_to
        text kind "no_duty"
        text title "Зимние каникулы"
    }
    DUTY_DATE {
        uuid id PK
        uuid group_id FK
        date date
        smallint seats
        text status "planned | done | cancelled"
        text cancel_reason
        bool locked
    }
    DUTY_SLOT {
        uuid id PK
        uuid duty_date_id FK
        smallint seat_no
        uuid planned_student_id FK
        text planned_kind "regular | makeup | manual"
        text attendance "pending | present | absent"
        uuid actual_student_id FK
        text actual_kind "regular | makeup | extra"
        bool pinned
        text note
    }
    DUTY_UNAVAILABLE {
        uuid duty_date_id FK
        uuid student_id FK
        text note
    }
    AUDIT_LOG {
        bigint id PK
        uuid workspace_id FK
        bigint actor_id FK "null = система"
        text action
        text entity
        uuid entity_id
        jsonb before
        jsonb after
        text reason
        timestamptz created_at
    }
    NOTIFICATION {
        uuid id PK
        uuid workspace_id FK
        bigint user_id FK
        text kind
        jsonb payload
        timestamptz send_at
        timestamptz sent_at
        text status
    }
```

### 4.2. Назначение таблиц

| Таблица | Что хранит | Важные ограничения |
|---|---|---|
| `users` | Пользователи Telegram, открывавшие приложение | `telegram_id` уникален |
| `workspaces` | Пространство учителя: часовой пояс, границы учебного года, время уведомлений | — |
| `memberships` | Кто имеет доступ к пространству и с какой ролью | PK (`workspace_id`, `user_id`); у пространства ровно один `owner` |
| `invites` | Одноразовые ссылки-приглашения для помощника | Срок действия 48 ч, одно использование |
| `groups` | Класс и **все его правила** | `weekdays` не пустой; `seats_default` 1–5 |
| `students` | Ученики и порядок очереди | Удаление = архивирование (`archived_at`), записи истории не теряются |
| `student_exclusions` | Временные исключения из очереди | Периоды одного ученика не пересекаются |
| `ledger_adjustments` | Стартовое состояние из мастера настройки и ручные корректировки долга/кредита | Обязателен `reason` и автор |
| `calendar_periods` | Каникулы, праздники, карантин | — |
| `duty_dates` | Дата дежурства класса | UNIQUE (`group_id`, `date`) |
| `duty_slots` | Место: кто назначен, кто дежурил, отметка | UNIQUE (`duty_date_id`, `seat_no`); частичные UNIQUE (`duty_date_id`, `planned_student_id`) и (`duty_date_id`, `actual_student_id`) — **один ученик не стоит дважды на одной дате** |
| `duty_unavailable` | Кого не было в школе в этот день (не назначался, поэтому без штрафа). Нужна, чтобы автозамена не предлагала их снова | PK (`duty_date_id`, `student_id`) |
| `audit_log` | Журнал всех изменений: кто, что, до/после, причина | Только добавление записей, без изменения и удаления |
| `notifications` | Очередь исходящих уведомлений (outbox) | Отправка повторяется при ошибке |

### 4.3. Факты и прогноз в одной таблице

- `duty_dates.status = done` (или дата в прошлом) — **факт**. Движок только читает его.
- `status = planned` в будущем — **прогноз**. Пересчёт перезаписывает такие места, кроме `pinned = true`.
- `locked = true` — дата зафиксирована (уведомление отправлено). Пересчёт не меняет её молча,
  а отмечает конфликт и уведомляет учителя.
- Прошедшая дата без отметки считается «не отмечено». Для расчёта она засчитывается как
  выполненная по плану, но подсвечивается в интерфейсе.

---

## 5. Алгоритм (спецификация движка)

Правила из раздела 5 анализа, обобщённые на несколько мест и настраиваемые параметры.

### 5.1. Входные данные (на один класс)

- ученики: позиция, `active_from`, `archived_at`, периоды исключений;
- настройки класса: `seats_default`, `duties_per_absence` (k), `max_consecutive`, `max_debt`;
- даты дежурств: `weekdays` класса в пределах учебного года минус `calendar_periods`;
- прошлые факты: места (`planned`, `attendance`, `actual`), отменённые даты, `duty_unavailable`;
- корректировки `ledger_adjustments`;
- закрепления на будущих датах.

### 5.2. Состояние

```
served        — множество учеников, выполнивших очередное дежурство в текущем круге
debt[s]       — число невыполненных штрафных отработок
debt_since[s] — дата появления самого старого непогашенного долга (для очерёдности)
credit[s]     — число внеочередных дежурств, засчитываемых в следующих кругах
streak[s]     — сколько дат подряд (среди дат дежурства класса) ученик дежурил
```

`available(D)` — ученики, активные на дату D (`active_from ≤ D`, не в архиве, не исключены на D).

### 5.3. Вспомогательные операции

```
ensure_round(D):
    если available(D) ⊆ served:            # все доступные отдежурили — новый круг
        served = ∅
        для s по позиции: если credit[s] > 0: credit[s] -= 1; served += s

credit_duty(s, hint, D):                   # ученик s реально отдежурил
    ensure_round(D)
    если hint == makeup и debt[s] > 0:  debt[s] -= 1          → makeup
    иначе если hint == regular и s ∉ served: served += s     → regular
    иначе если debt[s] > 0:             debt[s] -= 1          → makeup
    иначе если s ∉ served:              served += s          → regular
    иначе:                               credit[s] += 1       → extra

register_absence(s, D):                    # назначенный ученик не пришёл
    add = k - 1                            # k = duties_per_absence
    если max_debt задан: add = min(add, max_debt - debt[s]), не меньше 0
    если add < k - 1: предупреждение «достигнут лимит долга»
    debt[s] += add; если debt[s] стал > 0 впервые: debt_since[s] = D
    # невыполненная обязанность остаётся: s ∉ served или debt не уменьшен
```

При k = 1 долг не растёт: ученик остаётся первым невыполнившим и получает ближайшее место
(вариант «обмен»). При k = 2 получается поведение из ТЗ.

### 5.4. Выбор одного дежурного

```
pick(D, taken):                            # taken — уже стоящие или недоступные на D
    кандидаты = available(D) − taken
    ok(s) = max_consecutive не задан или streak[s] < max_consecutive

    1. должники = [s ∈ кандидаты: debt[s] > 0 и ok(s)]
       если есть → min по (debt_since, позиция), тип makeup
    2. ensure_round(D)
       очередные = [s ∈ кандидаты − served: ok(s)]
       если есть → min по позиции, тип regular
    3. внеочередные = [s ∈ кандидаты ∩ served: ok(s)]     # маленький класс, все остальные заняты
       если есть → min по позиции, тип extra (получит кредит)
    4. повторить 1–3 без проверки ok(s)                    # лимит «подряд» мягкий
    5. никого → место не заполнено, предупреждение «не хватает учеников»
```

### 5.5. Проигрывание прошлого (replay)

```
для каждой даты D по возрастанию, до сегодняшнего дня включительно:
    применить ledger_adjustments с effective_date = D
    если дата отменена: пропустить (streak не меняется)
    для каждого места:
        если attendance == absent: register_absence(planned, D)
        если actual задан и (attendance ≠ absent или actual ≠ planned):
            actual_kind = credit_duty(actual, planned_kind, D)
    streak: отдежурившие на D → +1, остальные → 0
```

Типы `actual_kind` записываются обратно в БД для статистики и истории.

### 5.6. Прогноз

```
для каждой будущей даты D до конца учебного года:
    taken = закреплённые на D
    для закреплённых: credit_duty(s, manual, D)
    пока мест заполнено < seats(D):
        s, kind = pick(D, taken); taken += s; credit_duty(s, kind, D)
    обновить streak
```

### 5.7. Автозамена при отметке «отсутствовал»

1. Отсутствующий: `attendance = absent`.
2. Состояние проигрывается до D, учитываются остальные места на D.
3. `taken` = все назначенные и фактические на D + `duty_unavailable` на D.
4. `pick(D, taken)` → `actual_student`. Учитель может заменить его любым учеником класса.
5. Если замены тоже нет в школе, учитель жмёт «тоже отсутствует». Ученик попадает в
   `duty_unavailable` (без штрафа), система берёт следующего.
6. Будущее пересчитывается (раздел 6).

### 5.8. Мастер первой настройки (стартовое состояние)

Учитель указывает дату начала учёта, затем:

- кто уже дежурил в текущем круге → `ledger_adjustments(kind = served_in_round)`;
- у кого есть неотработанные пропуски и сколько дежурств → `ledger_adjustments(kind = debt)`.

Это первые события журнала, дальше всё работает по общим правилам.

---

## 6. Пересчёт расписания (сервис)

Вызывается после любого изменения: ученики, настройки, календарь, отметки, закрепления.

1. Транзакция и блокировка строки класса (`SELECT … FOR UPDATE`), чтобы два пользователя
   не пересчитали класс одновременно.
2. Загрузить входные данные (раздел 5.1).
3. Replay прошлого, затем прогноз до конца учебного года.
4. Сравнить прогноз с сохранёнными будущими местами:
   - незакреплённые и незафиксированные места обновить;
   - для `locked`-дат при расхождении — не менять, а создать предупреждение учителю.
5. Записать в `audit_log` одно событие «пересчёт» с причиной и списком изменённых назначений.
6. Если изменения попали в горизонт уведомлений — поставить уведомление «расписание изменилось».

Объём (около 40 дат × 30 учеников) — миллисекунды, поэтому пересчёт всегда полный, без инкрементальных
оптимизаций и связанных с ними ошибок.

---

## 7. API

Базовый путь `/api/v1`. Формат JSON. Каждый запрос Mini App несёт заголовок
`Authorization: tma <initData>`. Все пути внутри пространства проверяют членство.
Ошибки: `{"error": {"code": "...", "message": "текст на русском"}}`.

### 7.1. Профиль и пространство

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/me` | Пользователь и его пространства с ролями |
| POST | `/workspaces` | Создать пространство (первый вход) |
| GET / PATCH | `/workspaces/{ws}` | Название, часовой пояс, учебный год, уведомления |
| POST | `/workspaces/{ws}/invites` | Создать ссылку-приглашение помощника (только владелец) |
| POST | `/invites/{code}/accept` | Принять приглашение |
| GET | `/workspaces/{ws}/members` | Участники |
| DELETE | `/workspaces/{ws}/members/{user}` | Удалить помощника |

### 7.2. Классы и ученики

| Метод | Путь | Назначение |
|---|---|---|
| GET / POST | `/workspaces/{ws}/groups` | Список / создание класса с правилами |
| PATCH / DELETE | `/groups/{g}` | Изменить правила / архивировать класс |
| GET | `/groups/{g}/students` | Ученики в порядке очереди, с долгом, кредитом, статусом |
| POST | `/groups/{g}/students` | Добавить одного |
| POST | `/groups/{g}/students/bulk` | Массово: текст, одно ФИО в строке. Ответ — предпросмотр и дубликаты, затем подтверждение |
| PUT | `/groups/{g}/students/order` | Новый порядок очереди (список id) |
| PATCH / DELETE | `/students/{s}` | Изменить ФИО / архивировать |
| POST | `/students/{s}/exclusions` | Временно исключить (с, по, причина) |
| DELETE | `/exclusions/{id}` | Вернуть в очередь досрочно |
| POST | `/students/{s}/adjustments` | Ручная корректировка долга/кредита (обязательна причина) |
| GET | `/students/{s}/stats` | Дежурств, пропусков, отработок, замен, текущий долг |
| POST | `/groups/{g}/baseline` | Мастер: дата начала, кто дежурил в текущем круге, начальные долги |

### 7.3. Календарь

| Метод | Путь | Назначение |
|---|---|---|
| GET / POST | `/workspaces/{ws}/calendar` | Периоды без дежурств |
| DELETE | `/calendar/{id}` | Удалить период |

### 7.4. Расписание и посещаемость

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/workspaces/{ws}/schedule?group=&from=&to=` | Даты с местами: факт / прогноз / закреплено |
| GET | `/workspaces/{ws}/dashboard` | Ближайшие дежурства, неотмеченные даты, предупреждения, статистика |
| PATCH | `/duty-dates/{d}` | Число мест на дату, отмена/возврат дежурства с причиной |
| PUT | `/slots/{id}/pin` | Ручное назначение ученика на будущее место |
| DELETE | `/slots/{id}/pin` | Снять закрепление |
| POST | `/duty-dates/{d}/attendance` | Отметить все места даты разом: present/absent |
| POST | `/slots/{id}/attendance` | Отметить одно место (absent запускает автозамену) |
| PUT | `/slots/{id}/actual` | Вручную выбрать, кто фактически дежурил |
| POST | `/duty-dates/{d}/unavailable` | «Замены тоже нет в школе» → следующий кандидат |

### 7.5. История и экспорт

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/workspaces/{ws}/history?group=&student=&from=&to=&cursor=` | Прошедшие дежурства: назначен, фактически, отметка, причина замены |
| GET | `/workspaces/{ws}/audit?cursor=` | Журнал изменений |
| GET | `/workspaces/{ws}/export/schedule.pdf?group=&from=&to=` | PDF для печати |
| GET | `/workspaces/{ws}/export/schedule.xlsx?…` | Excel |
| GET | `/workspaces/{ws}/export/stats.xlsx` | Статистика по ученикам |

Файлы отдаются по одноразовой ссылке, потому что внутри Telegram скачивание по ссылке
с заголовком авторизации не работает. Сначала `POST …/export` возвращает ссылку на 5 минут,
затем Mini App открывает её через `Telegram.WebApp.openLink` (или бот присылает файл в чат).

### 7.6. Служебные

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/telegram/webhook` | Обновления бота (проверка `X-Telegram-Bot-Api-Secret-Token`) |
| GET | `/health` | Проверка живости для Docker |

---

## 8. Telegram-интеграция

**Бот:**
- `/start` — приветствие и кнопка «Открыть приложение» (Mini App);
- `/start inv_<код>` — принять приглашение помощника;
- меню бота — кнопка Mini App;
- `/today` — кто дежурит сегодня (быстрый ответ без открытия приложения).

**Уведомления (только руководителю и помощникам):**

| Тип | Когда (по умолчанию, настраивается) | Текст |
|---|---|---|
| Напоминание о дежурстве | Накануне в 18:00 | «Завтра, чт 10.12, дежурит 8А: Петров, Иванов (отработка)». Кнопка «Открыть» |
| Отметить посещаемость | В день дежурства в 15:00, повтор на следующий день, если не отмечено | «Отметьте дежурство 8А за 10.12». Кнопки «Все пришли» / «Открыть» |
| Изменение расписания | Сразу после пересчёта, если изменились даты в горизонте 14 дней | Что было → что стало, и почему |
| Предупреждения | При возникновении | Достигнут лимит долга; не хватает учеников на места |

Кнопка «Все пришли» в напоминании отмечает посещаемость прямо из чата.

**Mini App:** тема из `themeParams` (светлая/тёмная автоматически), `BackButton` для навигации,
`HapticFeedback` на отметках, `MainButton` для главного действия экрана.

---

## 9. Безопасность

| Мера | Реализация |
|---|---|
| Подлинность пользователя | Проверка `initData`: HMAC-SHA256, ключ = HMAC_SHA256("WebAppData", bot_token); сравнение в постоянное время; `auth_date` не старше 24 ч |
| Доступ | Каждый запрос к данным пространства проверяет членство. Владелец управляет помощниками, остальные права одинаковые |
| Изоляция пространств | Все запросы фильтруются по `workspace_id` через общую зависимость; тесты на попытку доступа к чужим данным |
| Бот | Секретный токен webhook; токен бота только в переменной окружения |
| Персональные данные | Храним только ФИО учеников (без телефонов, дат рождения, Telegram учеников). ФИО не пишутся в логи. Сервер в РФ (152-ФЗ). Владелец может удалить пространство полностью |
| Сеть | Наружу открыт только Caddy (443/80); PostgreSQL — во внутренней сети Docker |
| Журналирование | `audit_log` только на добавление; техлоги без персональных данных |
| Резервные копии | Ежедневный `pg_dump`, шифрование, хранение 14 дневных и 8 недельных копий, по желанию копия на внешнее хранилище; инструкция по восстановлению с проверкой |
| Ограничение частоты | Лимит запросов на пользователя (защита от ошибок клиента и перебора) |

---

## 10. Тестирование движка (план для этапа 5)

- Все 9 сценариев из анализа — отдельные тесты с таблицами «ожидается/получено».
- Те же сценарии для 2 и 3 мест на дату и для k = 1, 2, 3.
- Ограничения: `max_consecutive`, `max_debt`, маленький класс (мест больше, чем учеников).
- Каникулы, отмена даты, исключение и возвращение, архивирование с долгом, новый ученик посреди круга.
- Мастер настройки: стартовое состояние → правильное продолжение очереди.
- Правка прошлого → прогноз меняется только начиная с этой даты.
- Property-based (Hypothesis): случайные последовательности событий, после каждой проверяются
  инварианты из раздела 7 анализа.
- API: авторизация (поддельный и просроченный `initData`), изоляция пространств, уникальность мест.
