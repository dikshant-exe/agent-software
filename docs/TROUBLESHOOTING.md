# Troubleshooting

## Server won't start

- Check that `APP_SECRET` is set (or use the default for dev).
- Ensure `data/` directory is writable (SQLite needs it).
- Confirm port 8765 is not in use.

## "Authentication required" on API

- Send `X-API-Key: agentos_live_...` header, or use a session cookie from login.
- Verify the API key prefix matches `API_KEY_PREFIX`.

## 404 on `/api/...`

- The API is mounted under `/api/v1/...`, not `/api/...`. Use `/api/v1/tasks`, etc.

## Receipt verification fails

- Receipts are signed with `APP_SECRET`. If you changed `APP_SECRET` after creating receipts, old signatures will not verify.

## Database locked

- SQLite with WAL mode allows concurrent reads but one writer. Ensure only one process writes at a time, or migrate to PostgreSQL for high concurrency.

## Frontend not loading assets

- Ensure `frontend/static/` and `frontend/templates/` exist relative to the package.
- Check browser console for 404s on CSS/JS.

## Tests not running

- Python was not installed in the build environment. Install Python 3.9+ and run `python -m pytest tests/ -v`.
