#!/usr/bin/env bash
set -Eeuo pipefail

MARKER="managed-by-omni-education-app1"
APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
WEB_DIR="/var/www/app1"
SERVICE="/etc/systemd/system/app1.service"
SITE="/etc/nginx/sites-available/app1"
ENABLED_SITE="/etc/nginx/sites-enabled/app1"
HOST="${APP1_HOST:-}"

fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }

[[ $EUID -ne 0 ]] || fail "Run as your regular Ubuntu user, not root; sudo is used when required."
[[ $APP_DIR =~ ^/[a-zA-Z0-9_./-]+$ ]] || fail "The project path must not contain spaces or special characters."
[[ $HOST =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || fail "Set APP1_HOST to the EC2 public IP or hostname."
[[ -f "$APP_DIR/frontend/dist/index.html" ]] || fail "frontend/dist is missing; pull the committed build from GitHub."
command -v sudo >/dev/null || fail "sudo is required."
sudo -v

if [[ -e "$SERVICE" ]] && ! sudo grep -Fq "$MARKER" "$SERVICE"; then
  fail "$SERVICE already exists and is not managed by this project."
fi
unit_path="$(systemctl show -p FragmentPath --value app1.service)"
[[ -z $unit_path || $unit_path == "$SERVICE" ]] || fail "Another app1.service exists at $unit_path."
if [[ -e "$SITE" ]] && ! sudo grep -Fq "$MARKER" "$SITE"; then
  fail "$SITE already exists and is not managed by this project."
fi
if [[ -e "$ENABLED_SITE" || -L "$ENABLED_SITE" ]]; then
  [[ -L "$ENABLED_SITE" && "$(readlink "$ENABLED_SITE")" == "$SITE" ]] ||
    fail "$ENABLED_SITE is already in use."
fi
if [[ -d "$WEB_DIR" ]] && [[ ! -f "$WEB_DIR/.app1-managed" ]] &&
   [[ -n "$(sudo find "$WEB_DIR" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
  fail "$WEB_DIR is not empty and is not managed by this project."
fi
if [[ ! -f "$SERVICE" ]] && [[ -n "$(ss -H -ltn 'sport = :9001')" ]]; then
  fail "Port 9001 is already in use."
fi
if [[ ! -f "$SITE" ]] && [[ -n "$(ss -H -ltn 'sport = :8001')" ]]; then
  fail "Port 8001 is already in use."
fi
if ! systemctl is-active --quiet nginx && [[ -n "$(ss -H -ltn 'sport = :80')" ]]; then
  fail "Nginx is not running and port 80 is already in use; installing or starting Nginx could conflict."
fi
if [[ -e "$APP_DIR/.env" ]] && ! grep -Fxq "# $MARKER" "$APP_DIR/.env"; then
  fail "The existing .env is not managed by this deployment; it will not be overwritten."
fi

if [[ ! -e /swapfile ]]; then
  if ! sudo fallocate -l 1536M /swapfile; then
    sudo dd if=/dev/zero of=/swapfile bs=1M count=1536 status=progress
  fi
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  if ! sudo grep -Eq '^[[:space:]]*/swapfile[[:space:]]' /etc/fstab; then
    printf '/swapfile none swap sw 0 0\n' | sudo tee -a /etc/fstab >/dev/null
  fi
elif ! swapon --noheadings --show=NAME | grep -Fxq /swapfile; then
  printf 'Warning: /swapfile already exists but is not active; leaving it unchanged.\n' >&2
fi

sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-upgrade python3-pip python3-venv postgresql nginx git
sudo apt-get clean
sudo nginx -t

role_exists="$(sudo -u postgres psql -X -Atqc "SELECT 1 FROM pg_roles WHERE rolname = 'appuser'")"
db_owner="$(sudo -u postgres psql -X -Atqc "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = 'db1'")"
if [[ ! -f "$APP_DIR/.env" && ( -n $role_exists || -n $db_owner ) ]]; then
  fail "appuser or db1 already exists but this deployment has no managed .env; refusing to reuse or change it."
fi
[[ -z $db_owner || $db_owner == appuser ]] || fail "Existing db1 is not owned by appuser."

umask 077
if [[ ! -f "$APP_DIR/.env" ]]; then
  python3 - "$APP_DIR/.env" "$HOST" <<'PY'
import secrets
import sys
from pathlib import Path

path = Path(sys.argv[1])
host = sys.argv[2]
with path.open("x", encoding="utf-8") as file:
    file.write(
        "# managed-by-omni-education-app1\n"
        f"DJANGO_SECRET_KEY={secrets.token_hex(32)}\n"
        "DJANGO_DEBUG=0\n"
        f"DJANGO_ALLOWED_HOSTS={host},localhost,127.0.0.1\n"
        "POSTGRES_DB=db1\n"
        "POSTGRES_USER=appuser\n"
        f"POSTGRES_PASSWORD={secrets.token_hex(32)}\n"
        "POSTGRES_HOST=127.0.0.1\n"
        "POSTGRES_PORT=5432\n"
        "DJANGO_STATIC_ROOT=/var/www/app1/static\n"
        "DJANGO_MEDIA_ROOT=/var/www/app1/media\n"
    )
PY
fi
chmod 600 "$APP_DIR/.env"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/python" -m pip install --no-cache-dir -r "$APP_DIR/backend/requirements.txt"

db_password="$("$APP_DIR/.venv/bin/python" - "$APP_DIR/.env" "$HOST" <<'PY'
import re
import sys
from dotenv import dotenv_values

config = dotenv_values(sys.argv[1])
expected = {
    "DJANGO_DEBUG": "0",
    "POSTGRES_DB": "db1",
    "POSTGRES_USER": "appuser",
    "POSTGRES_HOST": "127.0.0.1",
    "POSTGRES_PORT": "5432",
    "DJANGO_STATIC_ROOT": "/var/www/app1/static",
    "DJANGO_MEDIA_ROOT": "/var/www/app1/media",
}
if any(config.get(key) != value for key, value in expected.items()):
    sys.exit("Existing .env does not match app1 deployment settings.")
if sys.argv[2] not in config.get("DJANGO_ALLOWED_HOSTS", "").split(","):
    sys.exit("APP1_HOST does not match DJANGO_ALLOWED_HOSTS in the existing .env.")
if not re.fullmatch(r"[0-9a-f]{64}", config.get("POSTGRES_PASSWORD", "")):
    sys.exit("Existing .env has an invalid app1 database password.")
if not re.fullmatch(r"[0-9a-f]{64}", config.get("DJANGO_SECRET_KEY", "")):
    sys.exit("Existing .env has an invalid app1 Django secret.")
print(config["POSTGRES_PASSWORD"])
PY
)"
if [[ -z $role_exists ]]; then
  printf "CREATE ROLE appuser LOGIN PASSWORD '%s';\n" "$db_password" |
    sudo -u postgres psql -X -v ON_ERROR_STOP=1
fi
unset db_password
if [[ -z $db_owner ]]; then
  sudo -u postgres createdb -O appuser db1
fi

sudo install -d -m 755 "$WEB_DIR"
sudo touch "$WEB_DIR/.app1-managed"
sudo install -d -o "$(id -un)" -g www-data -m 2750 "$WEB_DIR/static" "$WEB_DIR/media"
install -d -m 700 "$APP_DIR/private_admissions"
sudo cp -a "$APP_DIR/frontend/dist/." "$WEB_DIR/"
sudo chmod -R a+rX "$WEB_DIR/assets"
sudo chmod a+r "$WEB_DIR/index.html"
cd "$APP_DIR"
env -i HOME="$HOME" PATH=/usr/bin:/bin "$APP_DIR/.venv/bin/python" manage.py migrate --noinput
env -i HOME="$HOME" PATH=/usr/bin:/bin "$APP_DIR/.venv/bin/python" manage.py collectstatic --noinput
chmod -R u=rwX,g=rX,o= "$WEB_DIR/static"

tmp_dir="$(mktemp -d)"
trap 'rm -rf -- "$tmp_dir"' EXIT
cat >"$tmp_dir/app1.service" <<EOF
# $MARKER
[Unit]
Description=OmniEducation app1
After=network.target postgresql.service

[Service]
User=$(id -un)
Group=www-data
WorkingDirectory=$APP_DIR
Environment=PYTHONPATH=$APP_DIR/backend
Environment=DJANGO_TEST_SQLITE=0
EnvironmentFile=$APP_DIR/.env
UMask=0027
ExecStart=$APP_DIR/.venv/bin/gunicorn config.wsgi:application --workers 1 --bind 127.0.0.1:9001
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
cat >"$tmp_dir/app1.nginx" <<EOF
# $MARKER
server {
    listen 8001;
    server_name _;
    root $WEB_DIR;
    index index.html;
    client_max_body_size 20M;

    location /api/ {
        proxy_pass http://127.0.0.1:9001;
        proxy_set_header Host \$http_host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
    location /admin/ {
        proxy_pass http://127.0.0.1:9001;
        proxy_set_header Host \$http_host;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
    location /static/ { alias $WEB_DIR/static/; }
    location /media/ { alias $WEB_DIR/media/; }
    location / { try_files \$uri \$uri/ /index.html; }
}
EOF
sudo install -m 644 "$tmp_dir/app1.service" "$SERVICE"
sudo systemctl daemon-reload
sudo systemctl enable app1.service
sudo systemctl restart app1.service
sudo systemctl is-active --quiet app1.service || fail "app1.service failed to start."

if [[ -f "$SITE" ]]; then sudo cp -p "$SITE" "$tmp_dir/previous-site"; fi
site_was_enabled=0
if [[ -L "$ENABLED_SITE" ]]; then site_was_enabled=1; fi
sudo install -m 644 "$tmp_dir/app1.nginx" "$SITE"
if [[ $site_was_enabled -eq 0 ]]; then sudo ln -s "$SITE" "$ENABLED_SITE"; fi
if ! sudo nginx -t; then
  if [[ -f "$tmp_dir/previous-site" ]]; then
    sudo cp -p "$tmp_dir/previous-site" "$SITE"
  else
    sudo rm -f "$SITE"
  fi
  if [[ $site_was_enabled -eq 0 ]]; then sudo rm -f "$ENABLED_SITE"; fi
  fail "Nginx configuration test failed; app1 site configuration was restored."
fi
if systemctl is-active --quiet nginx; then
  sudo systemctl reload nginx
else
  sudo systemctl start nginx
fi
"$APP_DIR/.venv/bin/python" - "$HOST" <<'PY'
import http.client
import sys

connection = http.client.HTTPConnection("127.0.0.1", 8001, timeout=15)
for path, expected in (("/", 200), ("/api/auth/token/", 405)):
    connection.request("GET", path, headers={"Host": sys.argv[1]})
    response = connection.getresponse()
    response.read()
    if response.status != expected:
        sys.exit(f"Health check failed: {path} returned {response.status}, expected {expected}.")
connection.close()
PY
printf '\nApp1 deployed at http://%s:8001/\n' "$HOST"
printf 'HTTP is not encrypted. Configure HTTPS before using real accounts or student data.\n'
