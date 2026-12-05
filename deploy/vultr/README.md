# Deploy on Vultr (one server)

The whole app on one Vultr server, started with one command:

| Container | What it does |
|---|---|
| `web` | Caddy: serves the website, passes `/api/*` to the API, and gets the HTTPS certificate by itself |
| `api` | The FastAPI backend (`backend/Dockerfile`, the slim image: search queries are embedded on Cloudflare) |
| `db` | PostgreSQL 18 + pgvector, with a copy of the Neon database |

Website and API share one address (`https://<address>` and `https://<address>/api`), so there is
no CORS setup. Files: [docker-compose.prod.yml](../../docker-compose.prod.yml),
[Caddyfile](Caddyfile), [web.Dockerfile](web.Dockerfile), [copy-from-neon.sh](copy-from-neon.sh).

You need: a Vultr account, plus the values the Render API already uses: the Groq key, the
Cloudflare account id and token, the Google client id, and the Neon connection URL
(`DATABASE_URL`). All are in Render → rti-copilot-api → Environment.

## 1. Create the server

Vultr → **Deploy** → **Cloud Compute**:

- **Location:** Bangalore (or Delhi NCR / Mumbai).
- **Image:** Ubuntu 24.04 LTS **x64**. Not ARM: the OCR library (paddlepaddle 3.3.1) has no ARM
  Linux build, so the API image would not build.
- **Plan:** at least **2 vCPU / 4 GB**. Take **8 GB** if scanned PDFs will be shown: reading a
  scanned page (PaddleOCR) peaks at about 4 GB.
- **SSH key:** add yours (`cat ~/.ssh/id_ed25519.pub` on your laptop).
- Deploy, then copy the server's **IP address**.

Vultr bills by the hour for as long as the server exists, even when it is stopped.

## 2. Pick the address

HTTPS is required: browsers block location and Google sign-in on plain HTTP.

- **No domain:** use sslip.io, which points at the IP written into the name. For IP
  `139.84.10.20` the address is **`139-84-10-20.sslip.io`**. Nothing to set up.
- **Own domain:** add an `A` record for it (or a subdomain) pointing to the IP, and use that.

## 3. Prepare the server

```bash
ssh root@<IP>
curl -fsSL https://get.docker.com | sh
ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
# 4 GB of swap, so a memory peak slows the server down instead of killing the API
fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
git clone https://github.com/shivaansh0610-LUFFY/RTI-Copilot.git && cd RTI-Copilot
```

## 4. Write `.env`

`nano .env` in `RTI-Copilot/` and fill in:

```dotenv
SITE_ADDRESS=139-84-10-20.sslip.io
POSTGRES_PASSWORD=          # make one: openssl rand -hex 24
LLM_API_KEY=                # Groq
CLOUDFLARE_ACCOUNT_ID=
CLOUDFLARE_API_TOKEN=
GOOGLE_CLIENT_ID=           # leave empty for no sign-in button
```

`.env` is never committed. The feature switches (`USE_LLM_DRAFTING`, `USE_CORPUS_CITATIONS`,
`USE_PUBLIC_INFO_LOOKUP`) are already on in `docker-compose.prod.yml`. If the Groq or Cloudflare
values are missing, `docker compose` stops and names the one to add.

Keep `POSTGRES_PASSWORD` as it is once step 5 has run: the database keeps the password it was
created with, so a changed value in `.env` locks the API out.

## 5. Copy the database from Neon

Start only the database, then copy (Neon is only read, not changed):

```bash
docker compose -f docker-compose.prod.yml up -d db
NEON_DATABASE_URL='<Neon URL>' sh deploy/vultr/copy-from-neon.sh
```

It ends with `documents: 8, passages: 4789`. From here the Vultr site has its own database:
cases saved on the Vercel site after this do not appear on Vultr.

## 6. Start everything

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The first build takes about 5–10 minutes. Then check:

```bash
curl https://<address>/health          # {"status":"ok"}
docker compose -f docker-compose.prod.yml ps
```

Open `https://<address>` and draft a request end to end.

## 7. Google sign-in

Google Cloud console → APIs & Services → Credentials → the OAuth client → **Authorized JavaScript
origins** → add `https://<address>` → Save. It can take a few minutes to apply.

## Update after a merge

```bash
cd RTI-Copilot && git pull
docker compose -f docker-compose.prod.yml up -d --build
```

The database and the certificate are kept in Docker volumes, so they survive rebuilds and
reboots. The containers start again by themselves after a reboot.

## Back up the database

The database lives only on this server. To keep a copy on your laptop (run it on the laptop):

```bash
ssh root@<IP> 'cd RTI-Copilot && docker compose -f docker-compose.prod.yml exec -T db pg_dump -U rti rti_copilot' | gzip > rti-backup-$(date +%F).sql.gz
```

To restore it into a new server's empty database, at step 5 instead of the Neon copy:

```bash
gunzip -c rti-backup-<date>.sql.gz | ssh root@<IP> 'cd RTI-Copilot && docker compose -f docker-compose.prod.yml exec -T db psql -U rti -d rti_copilot -v ON_ERROR_STOP=1 --single-transaction -q'
```

Or turn on Vultr's Auto Backups for the server (about 20% more a month).

## When something is wrong

| Symptom | Look at |
|---|---|
| The site does not open, or a certificate error | `docker compose -f docker-compose.prod.yml logs web`: the address must point to this server's IP, and ports 80 and 443 must be open |
| "Failed to fetch", or drafting fails | `docker compose -f docker-compose.prod.yml logs api` (a missing key in `.env` shows here) |
| The API restarts during a scanned PDF | Out of memory: a bigger plan, or the swap from step 3 |
| Changed `.env` | Run step 6 again: `SITE_ADDRESS` and `GOOGLE_CLIENT_ID` are built into the website |
