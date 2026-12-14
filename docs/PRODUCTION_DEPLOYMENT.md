# Wesal.ai Production Deployment & CRM Cutover Runbook

This guide takes **Wesal.ai** (`JARVIS/backend`) into production and connects it securely to the live **Sales Management CRM** (`sales-management`).

---

## 1. Architecture & Multi-Worker Safety
- **Process model**: Run `uvicorn main:app --workers 4 --proxy-headers` behind Nginx HTTPS.
- **Distributed scheduler lock**: Email polling, 24x7 appointment reminders, Sunday executive reports, and Daily Gita auto-scripts use atomic MongoDB leases (`scheduler_locks`), so multiple Uvicorn workers never double-send messages.
- **Subscription & Permission Enforcement**:
  - CRM pushes plan changes, PayU upgrades/renewals, custom module overrides, suspension/expiry, and role RBAC changes to `/api/v1/internal/workspaces/provision` and `/revoke`.
  - On company deletion in CRM (`SaasAdmin::deleteCompany`), CRM calls `DELETE /api/v1/internal/workspaces/{company_id}` to purge tenant data from MongoDB.
  - Wesal.ai re-validates CRM entitlement automatically every `ENTITLEMENT_RECHECK_SECONDS=60` and enforces plan `monthly_run_limit` (`200` / `500` / `2000`) via `usage_ledger`.

---

## 2. Generate Shared Secrets
Generate two separate 48+ character random hex strings:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```
Use the first for `INTERNAL_SERVICE_KEY` (must match identically in **both** CRM `.env` and Wesal.ai `backend/.env`), and the second for `WEBHOOK_HMAC_SECRET`.

---

## 3. Configure Environment Files

### A. Wesal.ai (`backend/.env`)
Start from `.env.example` and verify every production value:
- `APP_ENV=production`
- `STRICT_PROD_CHECKS=true`
- `CRM_BASE_URL=https://crm.yourdomain.com`
- `WESAL_PUBLIC_URL=https://ai.yourdomain.com`
- `INTERNAL_SERVICE_KEY=<same-as-crm>`
- `WEBHOOK_HMAC_SECRET=<unique-secret>`
- `CORS_ALLOWED_ORIGINS=https://crm.yourdomain.com,https://ai.yourdomain.com`
- `TRUSTED_HOSTS=ai.yourdomain.com,127.0.0.1,localhost`
- `ALLOW_STANDALONE_AUTH=false` (forces multi-tenant CRM licensing)
- `REQUIRE_MONGODB=true`
- `MONGODB_URI=mongodb://127.0.0.1:27017`
- `MONGODB_DB=wesal_prod`
- `OPENAI_API_KEY=sk-...`

### B. CRM (`sales-management/.env`)
Set/verify:
- `CI_ENV=production`
- `BASE_URL=https://crm.yourdomain.com/`
- `WESAL_AI_URL=https://ai.yourdomain.com`
- `WESAL_AI_TIMEOUT=6.0`
- `INTERNAL_SERVICE_KEY=<same-as-wesal>`
- `PAYU_MODE=live`, `PAYU_MERCHANT_KEY=...`, `PAYU_MERCHANT_SALT=...`, `PAYU_BASE_URL=https://secure.payu.in/_payment`

---

## 4. Start Wesal.ai (Docker OR Systemd)

### Option A: Docker Compose
```bash
cd JARVIS/deploy
docker compose -f docker-compose.prod.yml up -d --build
```

### Option B: Linux Systemd + Nginx
1. Install Python dependencies in `.venv` (`pip install -r backend/requirements.txt`).
2. Copy `deploy/wesal-ai.service` to `/etc/systemd/system/wesal-ai.service` and start:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now wesal-ai
   ```
3. Install `deploy/nginx-wesal.conf` under `/etc/nginx/sites-available/wesal-ai.conf`, run Certbot for TLS, test & reload Nginx:
   ```bash
   sudo nginx -t && sudo systemctl reload nginx
   ```

---

## 5. Post-Deploy Verification Checklist
1. **Liveness**: `curl -fsS https://ai.yourdomain.com/healthz` -> `{"status":"ok",...}`
2. **Readiness + MongoDB**: `curl -fsS https://ai.yourdomain.com/readyz` -> `"ready": true, "database": {"ok": true, "engine": "mongodb"}, "warnings": []`
3. **Security Headers**: `curl -I https://ai.yourdomain.com/healthz` -> check `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Strict-Transport-Security`.
4. **CRM ↔ Wesal SSO**: Sign in to CRM, open **Wesal.ai** from sidebar -> auto-redirects with `sso_token` and lands cleanly on `https://ai.yourdomain.com/admin`.
5. **Booking & Google OAuth**: Verify `WESAL_PUBLIC_URL` renders in copied booking links (`https://ai.yourdomain.com/book/<slug>`) and Google OAuth redirect URIs match `https://crm.yourdomain.com/...` in Google Cloud Console.
6. **Subscription & Quota**: Verify `/api/v1/connection/status` returns live `subscription_status`, `monthly_run_limit`, and `runs_remaining_month`, and verify SuperAdmin suspension revokes Wesal sessions immediately.
