#!/usr/bin/env bash
# One-time setup on a new Ubuntu or Debian server. Run inside this folder: sudo bash server-setup.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
# Building the site needs more memory than a small server has.
if [ -z "$(swapon --show)" ]; then fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab || echo "No swap added"; fi
command -v docker >/dev/null || { apt-get update; apt-get install -y ca-certificates curl; curl -fsSL https://get.docker.com -o /tmp/get-docker.sh; sh /tmp/get-docker.sh; }
if [ ! -f .env ]; then
  ip=$(curl -fsS4 https://api.ipify.org)
  # sslip.io turns an IP address into a name, so HTTPS works without buying a domain.
  read -rp "Domain name (Enter for a free one): " domain
  pass=$(head -c 200 /dev/urandom | tr -dc 'a-zA-Z0-9' | cut -c1-20)
  db=$(head -c 300 /dev/urandom | tr -dc 'a-zA-Z0-9' | cut -c1-28)
  (umask 077; printf 'ADMIN_PASSWORD=%s\nPOSTGRES_PASSWORD=%s\nDOMAIN=%s\nCOMPOSE_FILE=docker-compose.yml:docker-compose.server.yml\n' "$pass" "$db" "${domain:-${ip//./-}.sslip.io}" > .env)
fi
docker compose up --build -d
. ./.env
echo
echo "Site:     https://$DOMAIN"
echo "Password: $ADMIN_PASSWORD"
echo "Checking real prices..."
sleep 15
docker compose exec -T api python -m market.check
