# Deploying to a VPS

The public app at **https://csv.jlbou.dev** runs on a small VPS (Ubuntu 24.04, 2 vCPU, 2 GB RAM):
the Docker image from this repository, behind [Caddy](https://caddyserver.com) for HTTPS.
Why a VPS and not Cloud Run: [ADR-0002](adr/0002-host-the-container-on-a-vps-instead-of-cloud-run.md).

```
browser ──https──▶ Caddy (:443, certificates from Let's Encrypt)
                     ├─ csv.jlbou.dev
                     │    ├─ /         product site (static files built from website/)
                     │    ├─ /app/     analyzer container csv-web (127.0.0.1:8082, web/) ── tmpfs csv-analyses
                     │    └─ /privacy  static page
                     ├─ videotour.jlbou.dev ──▶ static files of another repository (/opt/videotour-ia)
                     ├─ s.jlbou.dev   ──▶ shared reports (files the app wrote, served as-is)
                     └─ jlbou.dev     ──▶ 302 to csv.jlbou.dev
```

Why the site is static and the analyzer sits at `/app`: [ADR-0003](adr/0003-replace-streamlit-with-server-rendered-pages.md).
A file dropped on the home page is posted straight to the analyzer (`/app/analyses`), which keeps
it in a memory-only volume while it is processed and the analysis for 30 minutes after the last
click (`web/store.py`). Old addresses still work: `/beta/…` (where the analyzer was built) and
`/upload` (where the home page posted before) lead to `/app`.

Server configuration lives in the repository, in `deploy/`: the Caddyfile and its static pages
(`deploy/caddy/`), the daily clean-up of expired share links (`deploy/systemd/`) and the script
that rebuilds and restarts everything (`deploy/update.sh`).

## 1. Server

Install Ubuntu 24.04 with an SSH key from the provider's panel, then as root:

```bash
timedatectl set-timezone Europe/Madrid
apt update && apt -y upgrade && apt -y install unattended-upgrades ufw
adduser --disabled-password --gecos "" USER && usermod -aG sudo USER
install -d -m 700 -o USER -g USER /home/USER/.ssh && install -m 600 -o USER -g USER /root/.ssh/authorized_keys /home/USER/.ssh/authorized_keys
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab
echo 'vm.swappiness=10' > /etc/sysctl.d/99-swappiness.conf && sysctl --system > /dev/null
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
```

Set a password for the user (`passwd USER`, needed by `sudo`), log in as that user in a second
window, and only then close root login and passwords:

```bash
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/00-hardening.conf
sudo sshd -t && sudo systemctl reload ssh
```

The file starts with `00-` because sshd keeps the first value it reads for each option.

> Interactive commands (`passwd`, `apt`, `docker run` pulling an image) read the keyboard and
> swallow lines pasted after them: paste them on their own.

## 2. App

```bash
sudo apt -y install docker.io docker-compose-v2 git
sudo install -d -o $USER -g $USER /opt/csv-analyser && git clone https://github.com/jlbou/csv-checkup.git /opt/csv-analyser
cd /opt/csv-analyser && sudo docker build -t csv-analyser .
sudo install -d -o 10001 -g 10001 /var/lib/csv-analyser /var/lib/csv-analyser/shares /var/lib/csv-analyser/shares/public
sudo install -d -m 700 -o 10001 -g 10001 /var/lib/csv-analyser/shares/meta
sh /opt/csv-analyser/deploy/update.sh
```

`deploy/update.sh` builds the image, builds the product site into `/var/lib/csv-analyser/site`
and starts the analyzer (`csv-web`, FastAPI at `/app`). The first time, Caddy isn't running yet,
so its last two lines fail; that is expected (step 3 starts it).

- `127.0.0.1:8082`: reachable only from the server itself. Docker opens published
  ports without going through `ufw`, so publishing on all interfaces would expose them unencrypted.
- `--memory`: a huge upload restarts a container, not the server.
- `/var/lib/csv-analyser` belongs to uid 10001, the user the containers run as. It holds the
  usage counts (`USAGE_LOG`, see below), the share links (`SHARES_DIR`: `shares/public` is
  what `s.jlbou.dev` serves, `shares/meta` (dates and a hash of each delete key) is never served)
  and the built site (`site/`).
- `csv-analyses` is a Docker volume of type `tmpfs` (512 MB, memory only) where analyses are kept
  between clicks; the container's own `/tmp`, where uploads are buffered, is `tmpfs` too.

## 3. Domain and HTTPS

1. DNS (Cloudflare): `A` records for `csv`, `s`, `videotour`, `@` and `www` → the server's IP, proxy status
   **DNS only** (with the proxy on, Cloudflare answers with its own addresses and Caddy can't
   get certificates the simple way).
2. Caddy, configured by `deploy/caddy/Caddyfile`, gets and renews the certificates by itself:

```bash
sudo mkdir -p /var/log/caddy
sudo docker run -d --name caddy --restart unless-stopped --network host -v /opt/csv-analyser/deploy/caddy:/etc/caddy:ro -v /var/lib/csv-analyser/site:/srv/site:ro -v /var/lib/csv-analyser/shares/public:/srv/shares:ro -v /opt/videotour-ia:/srv/videotour:ro -v caddy_data:/data -v caddy_config:/config -v /var/log/caddy:/var/log/caddy caddy:2
```

What the Caddyfile does:
- `csv.jlbou.dev`: the product site at `/` (a Content-Security-Policy that allows only the site's
  own files, and a 404 page), the analyzer at `/app/` (it sends its own Content-Security-Policy),
  uploads up to 32 MB, access log with shortened IPs kept 30 days, and the privacy page at
  `/privacy`. Older addresses are kept working: delete links made before the analyzer moved
  (`/?delete=…`) go to `/app/?delete=…`, `/beta/…` to `/app/…`, and a file posted to `/upload`
  is handed to `/app/analyses`.
- `s.jlbou.dev`: shared reports, on their own origin (report text comes from users), with
  `noindex`, `Referrer-Policy: no-referrer` (the link's address never reaches the map tile
  server) and a Content-Security-Policy that only allows the report's own inline code (with `eval`,
  which Vega needs to draw charts) and the map tiles. Missing or expired links show `static/expired.html`.
- `videotour.jlbou.dev`: VideoTour IA, plain files from its own repository, already built there.
  Update it with `git -C /opt/videotour-ia pull`; Caddy needs no reload. Its visits:
  `visits --site videotour`.
- `jlbou.dev` and `www`: a temporary (302) redirect to the app until there is a main site.

After changing the Caddyfile (`git pull`), apply it without downtime:

```bash
sudo docker exec caddy caddy validate --config /etc/caddy/Caddyfile && sudo docker exec caddy caddy reload --config /etc/caddy/Caddyfile
```

## 4. Daily clean-up of expired share links

```bash
sudo cp /opt/csv-analyser/deploy/systemd/csv-analyser-purge.* /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now csv-analyser-purge.timer
```

Run it by hand with `sudo systemctl start csv-analyser-purge`; see when it last ran with
`systemctl list-timers csv-analyser-purge.timer` and what it did with
`journalctl -u csv-analyser-purge`.

## Updating

```bash
cd /opt/csv-analyser && git pull && sh deploy/update.sh
```

## Checking it works

- `curl -s https://csv.jlbou.dev/app/healthz` answers `{"ok":true}`; `curl -sI https://csv.jlbou.dev` answers `200`;
  `curl -sI https://jlbou.dev` answers `302`.
- Upload: `curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' -F file=@/opt/csv-analyser/data/clients_purchases.csv https://csv.jlbou.dev/app/analyses`
  answers `303 https://csv.jlbou.dev/app/a/…`.
- `sudo docker ps` shows `csv-web` and `caddy` as `Up`.
- `curl -sI https://s.jlbou.dev/doesnotexist` answers `404` with the expired page.
- Logs: `sudo docker logs --tail 50 csv-web`, `sudo docker logs --tail 50 caddy`.
- Memory while analysing a big file: `sudo docker stats --no-stream; free -h`.

## Removing Streamlit (once, after the switch to the new analyzer)

Until 15 December 2026 `/app` was a Streamlit app (container `csv-analyser`) and the home page
posted files to an upload bridge (container `csv-bridge`, volume `csv-handoff`). `update.sh` no
longer starts or stops them: after deploying the switch and checking that `/app/` works, remove
them by hand. Nothing in `/var/lib/csv-analyser` (usage counts, share links, the site) belongs to
them, so it stays.

```bash
sudo docker ps -a --format '{{.Names}}\t{{.Image}}\t{{.Status}}'
sudo docker rm -f csv-analyser csv-bridge
sudo docker volume rm csv-handoff
sudo cp /opt/csv-analyser/deploy/systemd/csv-analyser-purge.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl start csv-analyser-purge && journalctl -u csv-analyser-purge -n 5 --no-pager
sudo docker image prune -f
```

The purge job used to run inside `csv-analyser`; the new service file runs it in `csv-web`.
`docker image prune` removes only images no container uses (the old Streamlit build).

## Usage statistics

Two sources, both without cookies:

- **Visits** (Caddy access log, `/var/log/caddy/csv.log`): client IPs are cut to /24 (IPv4) and
  /48 (IPv6) before they are written, and files older than 30 days are deleted. Read them with
  [GoAccess](https://goaccess.io) in the terminal (`sudo apt -y install goaccess` once):

  ```bash
  sudo goaccess /var/log/caddy/csv.log --log-format=CADDY
  ```

- **What people do in the app** (`utils/usage.py`): one line per visit, upload, failed upload and
  report, with a random per-session id and the shape of the data (rows, columns, MB), never file
  names or contents. A summary per day:

  ```bash
  sudo docker exec csv-web csv-analyzer usage
  ```

  Neither source can tell whether someone comes back on another day: that needs accounts.

- **Visits as plain text** (`deploy/visits.py`, standard library only): per day, visitors, pages,
  uploads, errors and bots, then the most visited pages and the sites people come from. A visitor
  is a browser that also loaded the page's own files (`/static/…`) that day; scripts from cloud
  servers that pose as browsers ask for pages only, and count as bots. So does anyone who asks
  for a hidden file or for three addresses that don't exist, whatever else they load. "Errors"
  are people's, plus every 5xx:

  ```bash
  sudo python3 /opt/csv-analyser/deploy/visits.py --days 7
  ```

  Your own visits go in their own column, "Own", once your network is marked as yours. Run
  this over SSH from each network you browse the site from (home, university); `SSH_CLIENT`
  is read by your shell, before sudo, which would drop it. The address is stored shortened,
  like in Caddy's log (`/var/lib/csv-visits/own-networks.txt`):

  ```bash
  visits --add-me "${SSH_CLIENT%% *}"
  ```

  A phone on mobile data changes network constantly: those visits still count as anyone's.
  The browser may reach the site over IPv6 while SSH uses IPv4 (or the other way round): that
  is a second network. `visits --networks` lists the busiest ones; add yours with
  `visits --add-me <network>`.

  The analyzer reads the same file (mounted read-only by `deploy/update.sh`): usage events
  from your networks get `"own": true`, never the address, and `stats` counts them in the
  `own` column instead of with everyone's. Events from before a network was marked stay as
  they were: the log has no address to check them against.

`stats` leaves bots out too, in a `bots` column. The analyzer can't recognize them, so
`visits.py` notes when they opened it (`/var/lib/csv-visits/bot-requests.jsonl`: times, no
addresses) and `stats` does that first. Run either once a month at least: Caddy deletes its log
after 30 days, and days never noted can't be cleaned afterwards.

Shortcuts on the server, added once to `~/.bashrc`:

```bash
stats()  { sudo python3 /opt/csv-analyser/deploy/visits.py --mark-bots; sudo docker exec csv-web csv-analyzer usage "$@"; }
visits() { sudo python3 /opt/csv-analyser/deploy/visits.py "$@"; }
```

## Performance

One core of this VPS is about 6 times slower than a recent laptop. The 43 MB, 90-column Airbnb
file takes about 13 s; typical files of a few MB take a few seconds. A plan with dedicated cores
is the fix if real users bring large files.
