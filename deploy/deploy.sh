#!/usr/bin/env bash
# One-shot setup on a fresh Ubuntu 22.04/24.04 VPS. Run as a sudo user:
#   DOMAIN=omnitourism.example.com DB_PASS='strong-pass' bash deploy/deploy.sh
set -euo pipefail
: "${DOMAIN:?set DOMAIN}"; : "${DB_PASS:?set DB_PASS}"
APP=/var/www/omnitourism
SRC="$(cd "$(dirname "$0")/.." && pwd)"

sudo apt-get update
sudo apt-get install -y python3-venv python3-pip postgresql nginx curl
if ! command -v node >/dev/null; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

# PostgreSQL
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='omnitourism'" | grep -q 1 || \
  sudo -u postgres psql -c "CREATE USER omnitourism WITH PASSWORD '${DB_PASS}';"
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='omnitourism'" | grep -q 1 || \
  sudo -u postgres psql -c "CREATE DATABASE omnitourism OWNER omnitourism;"
sudo -u postgres psql -c "ALTER USER omnitourism CREATEDB;"   # lets `manage.py test` create a test DB

# App user + code
id omnitourism >/dev/null 2>&1 || sudo useradd --system --gid www-data --home "$APP" omnitourism
sudo mkdir -p "$APP"
sudo rsync -a --delete --exclude node_modules --exclude venv --exclude .env "$SRC"/ "$APP"/
sudo chown -R omnitourism:www-data "$APP"

# Backend
cd "$APP/backend"
if [ ! -f .env ]; then
  SECRET=$(python3 -c "import secrets;print(secrets.token_urlsafe(50))")
  sed -e "s|change-me-to-a-long-random-string|$SECRET|" -e "s|POSTGRES_PASSWORD=change-me|POSTGRES_PASSWORD=$DB_PASS|" \
      -e "s|omnitourism.example.com|$DOMAIN|g" .env.example | sudo -u omnitourism tee .env >/dev/null
  sudo chmod 600 .env
fi
sudo -u omnitourism python3 -m venv venv
sudo -u omnitourism ./venv/bin/pip install -q -r requirements.txt
sudo -u omnitourism bash -c "set -a; . ./.env; set +a; ./venv/bin/python manage.py migrate --noinput && ./venv/bin/python manage.py collectstatic --noinput && ./venv/bin/python manage.py seed_demo"

# Frontend
cd "$APP/frontend"
sudo -u omnitourism npm ci || sudo -u omnitourism npm install
sudo -u omnitourism npm run build

# Services
sudo cp "$APP/deploy/omnitourism.service" /etc/systemd/system/
sudo cp "$APP/deploy/omnitourism-expire.cron" /etc/cron.d/omnitourism
sed "s/omnitourism.example.com/$DOMAIN/" "$APP/deploy/nginx.conf" | sudo tee /etc/nginx/sites-available/omnitourism >/dev/null
sudo ln -sf /etc/nginx/sites-available/omnitourism /etc/nginx/sites-enabled/omnitourism
sudo rm -f /etc/nginx/sites-enabled/default
sudo systemctl daemon-reload
sudo systemctl enable --now omnitourism
sudo nginx -t && sudo systemctl reload nginx

echo "Done. Check: curl http://$DOMAIN/api/v1/health/"
echo "HTTPS: sudo apt-get install -y certbot python3-certbot-nginx && sudo certbot --nginx -d $DOMAIN"
