#!/usr/bin/env bash
set -Eeuo pipefail
trap 'echo "Setup failed at line $LINENO. Inspect the error before rerunning." >&2' ERR
[[ $EUID -eq 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
source /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" == 22.04 ]] || { echo 'Ubuntu 22.04 LTS is required.' >&2; exit 1; }
SOURCE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR=/opt/campus-helpdesk
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y python3.10 python3.10-venv python3-pip nginx rsync ca-certificates
id helpdesk &>/dev/null || useradd --system --home-dir "$APP_DIR" --shell /usr/sbin/nologin helpdesk
install -d -o root -g helpdesk -m 0755 "$APP_DIR"
if [[ "$SOURCE_DIR" != "$APP_DIR" ]]; then
    rsync -a --exclude='.git' --exclude='.env' --exclude='.venv' --exclude='.venv310' --exclude='backend/instance' \
        --exclude='.uv-cache' --exclude='.python' --exclude='__pycache__' "$SOURCE_DIR/" "$APP_DIR/"
fi
python3.10 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt"
# Code is root-owned; the service can write only its backend/instance directory.
chown -R root:helpdesk "$APP_DIR"
chmod -R u=rwX,g=rX,o= "$APP_DIR"
chmod 0755 "$APP_DIR"

# Allow Nginx to access frontend static assets.
chmod 0755 "$APP_DIR/frontend"
chmod -R a+rX "$APP_DIR/frontend/static"

install -d -o helpdesk -g helpdesk -m 0700 "$APP_DIR/backend/instance"
if [[ ! -e /swapfile ]]; then
    fallocate -l 1G /swapfile
    chmod 0600 /swapfile
    mkswap /swapfile
fi
if ! swapon --show=NAME --noheadings | grep -qx '/swapfile'; then
    swapon /swapfile
fi
grep -qE '^/swapfile[[:space:]]' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
if [[ ! -f /etc/campus-helpdesk.env ]]; then
    install -m 0600 -o root -g root "$APP_DIR/.env.example" /etc/campus-helpdesk.env
    echo 'Created /etc/campus-helpdesk.env. Set SECRET_KEY, GCP values and TRUST_PROXY=true, then rerun setup.'
    exit 0
fi
chmod 0600 /etc/campus-helpdesk.env
# Validate configuration and cloud access before activating the service.
set -a
source /etc/campus-helpdesk.env
set +a
cd "$APP_DIR"
"$APP_DIR/.venv/bin/python" -c 'from backend.app import app; app.extensions["store"].count("categories")'
install -m 0644 "$APP_DIR/deployment/helpdesk.service" /etc/systemd/system/helpdesk.service
# Install Nginx configuration only on first deployment.
# Preserve existing HTTPS configuration during updates.
if [[ ! -f /etc/nginx/sites-available/campus-helpdesk ]]; then
    install -m 0644 "$APP_DIR/deployment/nginx-helpdesk.conf" /etc/nginx/sites-available/campus-helpdesk
else
    echo "Preserving existing Nginx configuration."
fi
ln -sfn /etc/nginx/sites-available/campus-helpdesk /etc/nginx/sites-enabled/campus-helpdesk
if [[ -L /etc/nginx/sites-enabled/default ]]; then unlink /etc/nginx/sites-enabled/default; fi
nginx -t
systemctl daemon-reload
systemctl enable helpdesk nginx
systemctl restart helpdesk
systemctl reload-or-restart nginx
echo 'CampusDesk installed. Initialize categories and the first administrator as described in README.md.'
