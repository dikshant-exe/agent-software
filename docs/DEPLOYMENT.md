# Deployment guide

## Local development

```bash
python -m pip install -r requirements.txt
python -m agentos init
python -m agentos seed
python -m agentos run
```

Open http://127.0.0.1:8765.

## Docker Compose (recommended)

```bash
docker compose up -d
```

Configure via environment variables (see `docs/ENV.md` and `.env.example`).

## Production checklist

- [ ] Set `APP_SECRET` to a strong random value.
- [ ] Set `SESSION_COOKIE_SECURE=true` (requires HTTPS).
- [ ] Set `APP_ENV=production` and `APP_DEBUG=false`.
- [ ] Place the app behind a TLS-terminating reverse proxy (nginx, Cloudflare, etc.).
- [ ] Set `ALLOWED_HOSTS` to your domain(s).
- [ ] Configure `DB_PATH` on a persistent volume.
- [ ] Set up database backups (copy the SQLite file).
- [ ] Review `docs/SECURITY.md` and `docs/THREAT_MODEL.md`.
- [ ] Have legal review the draft documents in `legal/`.
- [ ] Do not commit `.env` or secrets to version control.

## Reverse proxy example (nginx)

```nginx
server {
    listen 443 ssl;
    server_name agentos.example.com;
    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```
