# Deploying RE Studio

RE Studio runs as one Docker Compose stack on a single Linux server: database, API, decompiler worker, AI worker,
and a Caddy web server. Caddy serves the frontend and gets an HTTPS certificate for you.

Vercel can't host the backend. The decompiler image is about 4 GB, jobs run for minutes, and the workers need a
disk that persists between requests and a sandboxed network. So run the whole stack on one server.

## 1. What you need

- **A server (VPS)** running Ubuntu 24.04, with at least **4 GB RAM** (8 GB is better for big APKs) and
  **40 GB+ disk**. Any provider works: Hetzner (cheapest, about €8/month for CPX31), DigitalOcean, Vultr, Linode,
  AWS Lightsail.
- **A domain** (or a subdomain such as `re.yourcompany.com`).
- **An AI key**: Claude (`ANTHROPIC_API_KEY`) or Gemini (`GEMINI_API_KEY`).

## 2. Point the domain at the server

At your domain registrar, add a DNS record:

| Type | Name | Value |
|------|------|-------|
| A    | `re` (or `@` for the bare domain) | your server's IPv4 address |

Wait until `ping re.yourcompany.com` shows the server's IP. HTTPS won't start until DNS resolves.

## 3. Install Docker on the server

SSH in (`ssh root@YOUR_SERVER_IP`), then:

```bash
curl -fsSL https://get.docker.com | sh
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
```

## 4. Get the code and configure it

```bash
git clone https://github.com/Hamza1889763/reverseengineering.git restudio
cd restudio
cp .env.production.example .env
openssl rand -hex 32   # run twice: one value for POSTGRES_PASSWORD, one for SECRET_KEY
nano .env              # fill in DOMAIN, the two secrets, and your AI key
```

If the repository is private, sign in to GitHub on the server first (a deploy key or `gh auth login`), or copy
the folder over with `scp -r`.

## 5. Start it

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

The first build takes 10 to 20 minutes because it downloads the decompilers. Then open
`https://re.yourcompany.com`.

**The first account you create becomes the admin.** Sign up straight away, before anyone else does.

To save typing, define an alias:

```bash
echo "alias dc='docker compose -f docker-compose.yml -f docker-compose.prod.yml'" >> ~/.bashrc && source ~/.bashrc
```

The rest of this guide uses `dc`.

## Day-to-day

| Task | Command |
|------|---------|
| See status | `dc ps` |
| Follow logs | `dc logs -f api ai-worker web` |
| Restart | `dc restart` |
| Update to the latest code | `git pull && dc up -d --build` |
| Stop everything | `dc down` (your data is kept) |

### Backups

Two volumes hold your data: the database (`pgdata`) and the uploaded and decompiled files (`storage`).

```bash
# database
dc exec -T db pg_dump -U re re | gzip > backup-$(date +%F).sql.gz
# files
dc run --rm --no-deps -v "$PWD:/backup" --entrypoint tar api czf /backup/storage-$(date +%F).tgz -C /data .
```

Copy both files off the server (with `scp`, or to object storage). Most providers also offer whole-server
snapshots for about 20% of the server price, which is the simplest option.

**Never run `dc down -v`.** The `-v` deletes both volumes.

## What the production setup changes

`docker-compose.prod.yml` sits on top of the normal compose file. It:

- closes the database and API ports, so only Caddy (80/443) is reachable from the internet;
- adds the `web` service (Caddy): it serves the built frontend, proxies `/api` to the API, allows uploads up to
  500 MB, sets security headers and renews HTTPS certificates itself;
- requires a real `POSTGRES_PASSWORD` and `SECRET_KEY` (startup fails if either is missing);
- sets secure cookies and allows CORS only from `https://$DOMAIN`;
- restarts every service automatically after a crash or reboot.

## Troubleshooting

- **The browser says the site isn't secure, or the connection fails.** DNS isn't pointing at the server yet, or
  ports 80/443 are blocked. Check with `dc logs web`.
- **"required variable POSTGRES_PASSWORD is missing".** `.env` is missing or incomplete. It must sit next to
  `docker-compose.yml`.
- **AI answers fail.** Check the key in `.env`, then run `dc up -d` to apply it. With the free Gemini plan, wait a
  minute when it reports it's busy.
- **The server runs out of memory during analysis.** Move to an 8 GB plan, or add swap:
  `fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile`.
