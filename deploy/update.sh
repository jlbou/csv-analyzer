#!/bin/sh
# Rebuild and restart everything that comes from this repository (see docs/deploy-vps.md):
# the product site and the analyzer, then reload Caddy.
# Run on the server after `git pull`:   sh /opt/csv-analyser/deploy/update.sh
set -eu
cd "$(dirname "$0")/.."

IMAGE=csv-analyser
DATA=/var/lib/csv-analyser

sudo docker build -t "$IMAGE" .

# Analyses, kept between clicks: memory only (tmpfs), 512 MB at most.
sudo docker volume inspect csv-analyses >/dev/null 2>&1 || \
  sudo docker volume create --driver local --opt type=tmpfs --opt device=tmpfs \
    --opt o=size=512m,uid=10001,gid=10001,mode=0700 csv-analyses

# Product site: static files that Caddy serves from /srv/site.
sudo install -d -o 10001 -g 10001 "$DATA/site"
sudo docker run --rm -v "$DATA/site:/out" "$IMAGE" python -m csv_analyzer.website.build --out /out

# Only this container is managed here. The Streamlit analyzer (csv-analyser) and the upload
# bridge (csv-bridge) that came before are removed by hand once the switch is checked
# (docs/deploy-vps.md, "Removing Streamlit").
sudo docker rm -f csv-web 2>/dev/null || true

# Your networks (deploy/visits.py --add-me), read-only: usage events from them get "own".
# And when bots came (written by visits.py), which the usage summary leaves out.
sudo install -d -m 755 /var/lib/csv-visits

# The analyzer at /app (web/). Its /tmp is memory too: nothing a visitor sends touches the disk.
sudo docker run -d --name csv-web --restart unless-stopped \
  -p 127.0.0.1:8082:8082 --memory 1000m --memory-swap 1500m \
  --tmpfs /tmp:size=64m,mode=1777 \
  -e ANALYSES_DIR=/analyses -v csv-analyses:/analyses \
  -e USAGE_LOG=/data/usage.jsonl -e SHARES_DIR=/data/shares -v "$DATA:/data" \
  -e OWN_NETWORKS=/own/own-networks.txt -e BOT_REQUESTS=/own/bot-requests.jsonl -v /var/lib/csv-visits:/own:ro \
  "$IMAGE"

sudo docker exec caddy caddy validate --config /etc/caddy/Caddyfile
sudo docker exec caddy caddy reload --config /etc/caddy/Caddyfile
echo "Updated: https://csv.jlbou.dev"
