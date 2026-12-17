# Expense Tracker API

Бэкенд приложения для учёта личных и семейных финансов: доходы и расходы по категориям, группы (семья), аналитика, диаграмма, экспорт, регулярные платежи и рекомендации. Итоговый учебный проект (вариант 6).

## Возможности
- Регистрация, вход, обновление токена (refresh с ротацией и отзывом), смена пароля, выход. Пароли хранятся как bcrypt, токены JWT.
- Категории пользователя.
- Транзакции: создание, чтение, правка, удаление; пагинация, фильтры по категории, типу, датам и группе; сортировка по дате, категории и сумме.
- Группы: CRUD, участники, общие транзакции видны всем участникам, аналитика по группе с вкладом каждого.
- Аналитика: итоги и баланс, разбивка по категориям с долями, ряды по дням, неделям, месяцам и годам.
- Круговая диаграмма расходов в SVG: `GET /api/v1/analytics/expenses-pie.svg`.
- Экспорт в CSV и XLSX (с защитой от CSV-инъекций).
- Регулярные платежи: напоминания о просроченных и ближайших, кнопка «провести платёж» создаёт транзакцию и переносит срок.
- Рекомендации: экспертная система на правилах (норма сбережений, перерасход, доминирующая категория, рост расходов за 30 дней, нагрузка регулярных платежей). Внешняя нейросеть не используется, поэтому работает офлайн и предсказуемо.
- Защита от SQL-инъекций: все запросы идут через SQLAlchemy с параметрами, вход проверяет Pydantic.

## Стек
Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL (Docker) или SQLite (локально), pytest.

## Запуск через Docker Compose
```bash
docker compose up --build
```
Сервис доступен на http://localhost:8000, документация на http://localhost:8000/docs. База создаётся автоматически при первом запуске: сервис сам применяет миграции Alembic.

## Запуск без Docker
```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```
Используется локальная SQLite `data/app.db`, она создаётся сама.

## Тесты
```bash
pytest
```
Тесты работают на SQLite в памяти. Покрытие считает pytest-cov, сейчас около 99%. Сквозной сценарий (семейный бюджет) лежит в `tests/e2e/test_e2e_flow.py`. Примеры запросов: `examples/requests.http`.

## Миграции вручную
```bash
alembic upgrade head
```
Сервис применяет их сам при старте, ручной запуск нужен только для проверки. Внешние ключи включены и в SQLite, поэтому каскады работают так же, как в PostgreSQL.

## Структура
```
app/
  api/        роутеры и зависимости
  core/       настройки, безопасность, ошибки
  db/         база: базовый класс, сессии, автомиграции
  models/     ORM-модели
  schemas/    схемы Pydantic
  services/   бизнес-логика (auth, groups, finance, analytics, charts, recurring, recommendations, export)
alembic/      миграции
tests/        тесты и E2E
```

## Модель данных (3НФ)
- `users` (id, first_name, last_name, login, hashed_password)
- `refresh_tokens` (user_id, jti_hash, expires_at, revoked)
- `groups` (id, name, owner_id) и `group_members` (group_id, user_id, role): связь многие ко многим. Поле `owner_id` оставлено в `groups` намеренно: по заданию в таблице групп должна быть ссылка на пользователя, а роль `owner` в `group_members` нужна для проверки прав внутри группы
- `categories` (id, name, user_id), имя уникально для пользователя
- `transactions` (id, title, type, amount, date, category_id, user_id, group_id)
- `recurring_payments` (id, title, type, amount, period, next_due, is_active, category_id, user_id)

## Эндпоинты (`/api/v1`)
| Группа | Путь |
|---|---|
| auth | POST `/auth/register` (JSON), `/auth/login` (форма OAuth2: поля `username` и `password`, где username это логин), `/auth/refresh`, `/auth/logout`, `/auth/change-password`; GET `/auth/me` |
| categories | POST, GET, GET `{id}`, PUT `{id}`, DELETE `{id}` на `/categories` |
| transactions | POST, GET (список), GET `{id}`, PATCH `{id}`, DELETE `{id}` на `/transactions` (список: `limit`, `offset`, `category_id`, `type`, `date_from`, `date_to`, `group_id`, `sort_by`, `order`) |
| groups | POST, GET, GET `{id}`, PUT `{id}`, DELETE `{id}` на `/groups`; POST `/groups/{id}/members`; DELETE `/groups/{id}/members/{member_id}`; GET `/groups/{id}/analytics` |
| analytics | GET `/analytics/summary`, `/analytics/by-period`, `/analytics/expenses-pie.svg`; GET `/recommendations` (на уровне `/api/v1`) |
| recurring | POST, GET, GET `{id}`, PATCH `{id}`, DELETE `{id}` на `/recurring-payments`; GET `/recurring-payments/reminders`; POST `/recurring-payments/{id}/pay` |
| export | GET `/export/transactions.csv`, `/export/transactions.xlsx` |
