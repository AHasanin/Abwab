# Abwab.ai Backend Service

Django REST Framework backend for managing customer accounts, credits/debits, and cross-account transfers.

## Key Features

- **Accounts**: Create, list, retrieve accounts (UUID primary keys).
- **Transactions**: Credit/debit with **atomic balance updates**, overdraft prevention, and **idempotency**.
- **Transfers**: Atomic cross-account transfers that create **linked debit/credit transactions**, with idempotency and ordered row-locking to avoid deadlocks.
- **Events**: Transaction creation emits an `Event` record (audit/event hook pattern).
- **API Docs**: OpenAPI schema + Swagger UI + ReDoc via `drf-spectacular`.
- **Testing**: `pytest` + `pytest-django` + `factory_boy`.

## Architecture (High Level)

- **Django + DRF** for HTTP API
- **PostgreSQL** in Docker / production runtime
- **SQLite in-memory** for tests (configured in `conftest.py` for speed)
- **Atomic operations** use `transaction.atomic()` and `select_for_update()`

## Quickstart (Local)

### 1) Create and activate a virtualenv

Windows PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 2) Install dependencies

```powershell
pip install -r requirements.txt
```

### 3) Configure environment

Copy `.env.example` to `.env` and adjust as needed.

### 4) Run migrations

```powershell
python manage.py migrate
```

### 5) Run the server

```powershell
python manage.py runserver
```

API base URL: `http://127.0.0.1:8000/api/`

## Quickstart (Docker)

```powershell
docker compose up --build
```

Service:
- API: `http://localhost:8000/api/`
- Swagger UI: `http://localhost:8000/api/docs/`
- ReDoc: `http://localhost:8000/api/redoc/`
- OpenAPI schema: `http://localhost:8000/api/schema/`

Stop:

```powershell
docker compose down
```

## API Endpoints

### Accounts

- `POST /api/accounts/`
- `GET /api/accounts/` (supports `?owner_name=...` and `?currency=...`)
- `GET /api/accounts/{account_id}/`

Create account:

```bash
curl -X POST http://localhost:8000/api/accounts/ \
  -H "Content-Type: application/json" \
  -d '{"owner_name":"Alice","currency":"USD"}'
```

### Transactions (nested under accounts)

- `GET /api/accounts/{account_id}/transactions/`
- `POST /api/accounts/{account_id}/transactions/`
- `GET /api/accounts/{account_id}/transactions/{transaction_id}/`

Create transaction (credit):

```bash
curl -X POST http://localhost:8000/api/accounts/<ACCOUNT_UUID>/transactions/ \
  -H "Content-Type: application/json" \
  -d '{
    "transaction_type":"CREDIT",
    "amount":"25.00",
    "description":"Initial top-up",
    "external_idempotency_key":"client-unique-key-123"
  }'
```

Idempotency behavior:
- If `external_idempotency_key` is provided and has been used before, the API returns the **original transaction** with HTTP `200`.
- If omitted / null, multiple requests can create multiple transactions.

### Transfers

- `GET /api/transfers/`
- `POST /api/transfers/`
- `GET /api/transfers/{transfer_id}/`

Create transfer:

```bash
curl -X POST http://localhost:8000/api/transfers/ \
  -H "Content-Type: application/json" \
  -d '{
    "from_account":"<FROM_ACCOUNT_UUID>",
    "to_account":"<TO_ACCOUNT_UUID>",
    "amount":"10.00",
    "description":"Payment",
    "external_idempotency_key":"transfer-key-001"
  }'
```

Notes:
- Transfers reject insufficient source funds.
- Cross-currency transfers are allowed; the amount is applied **as-is** to both accounts.

## Running Tests

Local:

```powershell
python -m pytest -v --tb=short
```

In Docker:

```powershell
docker compose -f docker-compose.test.yml up --build --abort-on-container-exit
```

## Future Enhancements

- Authentication/authorization (JWT/OAuth)
- Pagination for list endpoints
- Exchange-rate based currency conversion
- Rate limiting
- Webhooks / real message broker integration (RabbitMQ/Kafka)
- Audit logging enhancements and exports
