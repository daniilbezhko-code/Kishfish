# Управление доступами сотрудников (Django)

Сайт для учёта сотрудников, ресурсов и прав доступа с REST API для внешних интеграций.

## Сущности

| Модель | Назначение |
|---|---|
| `Department` | Отдел |
| `Employee` | Сотрудник (статус, внешний ID из HR-системы, отдел, привязка к учётной записи Django) |
| `Resource` | Ресурс: приложение, БД, сервер, репозиторий, облако и т.д. (`slug`, критичность, владелец) |
| `AccessGrant` | Право сотрудника на ресурс: уровень `read` / `write` / `admin`, срок действия, основание, отзыв |
| `ApiKey` | Ключ интеграции (в БД только SHA-256 хэш; права «чтение» или «чтение и запись») |
| `AuditLog` | Журнал всех изменений доступов и ключей |

Ключевые правила:
- у сотрудника не больше одного открытого доступа на ресурс (повторная выдача обновляет уровень и срок);
- при увольнении все его доступы отзываются автоматически (`Employee.save()`), откуда бы ни пришло изменение;
- сотрудников и ресурсы не удаляют (увольнение / `is_active=false`), чтобы сохранялась история;
- всё изменяется через `access/services.py`, поэтому каждое действие попадает в аудит.

## Быстрый старт

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py makemigrations access
python manage.py migrate
python manage.py createsuperuser        # is_staff=True, сможет менять данные
python manage.py runserver
```

- Сайт: http://127.0.0.1:8000/ (вход: `/accounts/login/`)
- Админка: http://127.0.0.1:8000/admin/ (доступы, журнал и ключи там только для чтения)
- Ключи интеграций: раздел «Интеграции» или `python manage.py create_api_key hr-sync --write`

Права в вебе: любой вошедший пользователь видит данные, менять могут только `is_staff`.

## REST API (`/api/v1/`)

Аутентификация: `Authorization: Bearer <ключ>` или `X-API-Key: <ключ>` (либо сессия Django).
Ключ без `can_write` может только читать.

| Метод и путь | Что делает |
|---|---|
| `GET/POST /employees/` | Список (фильтры `status`, `department`, `q`, `updated_since`) / создание |
| `GET/PATCH /employees/{id}/` | Карточка / изменение |
| `GET /employees/{id}/access/` | Действующие доступы сотрудника |
| `POST /employees/{id}/dismiss/` | Уволить и отозвать все доступы |
| `GET/POST /resources/`, `GET/PATCH /resources/{id}/` | Ресурсы |
| `GET /resources/{id}/access/` | Кто имеет доступ к ресурсу |
| `GET/POST /grants/` | Список (`employee`, `resource`, `level`, `active`) / выдача |
| `POST /grants/{id}/revoke/` | Отозвать доступ (`{"reason": "..."}`) |
| `GET /access/check/` | Проверка: `?employee=<email\|external_id\|id>&resource=<slug\|id>&level=read` |
| `GET /audit/` | Журнал (`employee`, `resource`, `action`, `since`) |

Примеры:

```bash
KEY=acs_xxx
# выдать доступ, сотрудник и ресурс указываются по email/external_id и slug
curl -X POST http://localhost:8000/api/v1/grants/ \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"employee":"ivan@example.com","resource":"crm","level":"write","expires_at":"2027-01-31T23:59:59Z","reason":"Проект X"}'

# проверить доступ (всегда 200, смотрите поля allowed и reason)
curl -H "Authorization: Bearer $KEY" \
  "http://localhost:8000/api/v1/access/check/?employee=ivan@example.com&resource=crm&level=read"
# {"allowed": true, "reason": "ok", "level": "write", ...}

# инкрементальная синхронизация из HR
curl -H "Authorization: Bearer $KEY" "http://localhost:8000/api/v1/employees/?updated_since=2026-12-01T00:00:00Z"
```

Коды `reason` в `/access/check/`: `ok`, `no_grant`, `insufficient_level`, `employee_not_found`,
`resource_not_found`, `employee_dismissed`, `resource_disabled`.

## Прямой доступ к БД для BI и отчётов

Лучше использовать PostgreSQL (задайте `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`)
и отдельную роль только для чтения:

```sql
CREATE ROLE bi_reader LOGIN PASSWORD '...';
GRANT CONNECT ON DATABASE access_db TO bi_reader;
GRANT USAGE ON SCHEMA public TO bi_reader;
GRANT SELECT ON access_employee, access_resource, access_accessgrant, access_department, access_auditlog TO bi_reader;
-- таблицу access_apikey не выдавайте
```

## Продакшен

Задайте `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`;
запускайте через gunicorn за HTTPS-прокси и выполните `collectstatic`.

## Тесты

```bash
python manage.py test
```

## Что можно добавить дальше

Согласование заявок на доступ, исходящие вебхуки при изменении прав, OIDC/SSO-вход, группы и роли
(набор доступов по должности), напоминания о пересмотре доступов, OpenAPI-схема (`drf-spectacular`).
