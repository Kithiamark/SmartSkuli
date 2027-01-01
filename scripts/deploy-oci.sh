#!/usr/bin/env bash
# Deploy SmartSkuli Backend (FastAPI + PostgreSQL 16 + Redis 7 + Caddy HTTPS)
# to an Oracle Cloud Ubuntu VM via SSH + Docker Compose.
#
# Usage:
#   ./scripts/deploy-oci.sh ubuntu@92.4.129.65 [92-4-129-65.sslip.io]

set -euo pipefail

TARGET="${1:-ubuntu@92.4.129.65}"
API_DOMAIN="${2:-92-4-129-65.sslip.io}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
REMOTE_DIR="~/smartskuli"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Syncing backend & infra files to ${TARGET}:${REMOTE_DIR}"
rsync -az --delete \
  --exclude '.venv' \
  --exclude '__pycache__' \
  --exclude '.pytest_cache' \
  --exclude '.ruff_cache' \
  --exclude 'uploads' \
  --exclude '.env' \
  -e "ssh -i ${SSH_KEY}" \
  "${ROOT_DIR}/backend" \
  "${ROOT_DIR}/infra" \
  "${ROOT_DIR}/docker-compose.prod.yml" \
  "${TARGET}:${REMOTE_DIR}/"

echo "==> Ensuring .env.prod exists on server and rebuilding containers"
ssh -i "${SSH_KEY}" "${TARGET}" "API_DOMAIN='${API_DOMAIN}' bash -s" << 'REMOTE'
set -euo pipefail
cd ~/smartskuli

if [ ! -f .env.prod ]; then
  PG_ADMIN_PASS="$(openssl rand -hex 20)"
  PG_APP_PASS="$(openssl rand -hex 20)"
  JWT_SECRET="$(openssl rand -hex 48)"
  FERNET_KEY="$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"

  cat > .env.prod << EOF
API_DOMAIN=${API_DOMAIN}
ENVIRONMENT=staging
DEBUG=false

POSTGRES_ADMIN_USER=smartskuli
POSTGRES_ADMIN_PASSWORD=${PG_ADMIN_PASS}
POSTGRES_APP_PASSWORD=${PG_APP_PASS}
POSTGRES_DB=smartskuli

DATABASE_URL=postgresql+asyncpg://smartskuli_app:${PG_APP_PASS}@postgres:5432/smartskuli
MIGRATION_DATABASE_URL=postgresql+asyncpg://smartskuli:${PG_ADMIN_PASS}@postgres:5432/smartskuli
REDIS_URL=redis://redis:6379/0

JWT_SECRET_KEY=${JWT_SECRET}
CREDENTIALS_ENCRYPTION_KEY=${FERNET_KEY}
COOKIE_SECURE=true
COOKIE_SAMESITE=lax

MPESA_DEFAULT_MODE=sandbox_mock
MPESA_CALLBACK_BASE_URL=https://${API_DOMAIN}
VISA_GATEWAY_MODE=sandbox_mock
WHATSAPP_PROVIDER_MODE=sandbox_mock

CORS_ORIGINS=http://localhost:5174,http://127.0.0.1:5174,https://${API_DOMAIN}
CORS_ORIGIN_REGEX=^https://.*\.vercel\.app$
EOF
  chmod 600 .env.prod
  echo "Generated fresh secrets in ~/smartskuli/.env.prod"
fi

# Update smartskuli_app password in Postgres if init.sql used default
set -a
source .env.prod
set +a

docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build postgres redis

echo "==> Waiting for PostgreSQL..."
until docker exec smartskuli-postgres pg_isready -U "${POSTGRES_ADMIN_USER}" -d "${POSTGRES_DB}" >/dev/null 2>&1; do
  sleep 2
done

# Sync the non-superuser RLS role password with .env.prod
docker exec smartskuli-postgres psql -U "${POSTGRES_ADMIN_USER}" -d "${POSTGRES_DB}" \
  -c "ALTER ROLE smartskuli_app WITH PASSWORD '${POSTGRES_APP_PASSWORD}';" >/dev/null

echo "==> Building & starting FastAPI backend + Caddy HTTPS"
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build backend caddy

echo "==> Running Alembic migrations"
docker exec smartskuli-backend alembic upgrade head

echo "==> Done! Live health check:"
sleep 3
curl -fsS "https://${API_DOMAIN}/api/v1/health" || curl -fsS "http://127.0.0.1/api/v1/health" || true
echo ""
REMOTE
