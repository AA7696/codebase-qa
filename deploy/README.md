# Deploying to AWS Lightsail (Step 8.7)

One Ubuntu server runs everything with Docker Compose, behind Caddy for HTTPS. Steps marked
**(you)** need your AWS account, your domain registrar or your OpenAI account.

Measured memory: about 1.1 GB for all containers after indexing (NOTES.md, Step 8.5e), so pick
the **4 GB RAM** Lightsail plan; 2 GB would be tight while indexing or building images.

## 1. Create the server (you)

1. Lightsail → Create instance → Linux/Unix → **OS only: Ubuntu 24.04 LTS** → the 4 GB plan.
2. Under SSH key, create or upload a key and keep the private key safe on your PC.
3. After it starts: Networking → **Create static IP** and attach it to the instance.
4. Networking → IPv4 firewall: keep **SSH (22)**, add **HTTP (80)** and **HTTPS (443)**.
   Remove anything else. (Add 443 UDP too if offered, for HTTP/3; optional.)

## 2. Point the domain at it (you)

The app lives at `https://codebase-qa.in`, and `www.codebase-qa.in` redirects there.
In GoDaddy: My Products → `codebase-qa.in` → **DNS** (Manage DNS):

| Type | Name | Value | Note |
|---|---|---|---|
| A | `@` | the static IP | edit GoDaddy's existing `@` record (it points at a parking page) |
| CNAME | `www` | `codebase-qa.in` | GoDaddy usually has this already (`www` → `@`); keep it |

Also turn off any GoDaddy **domain forwarding**. Check from your PC (it can take from minutes
to a few hours): `nslookup codebase-qa.in` and `nslookup www.codebase-qa.in` show the static IP.

## 3. Prepare the server

```bash
ssh -i path/to/key.pem ubuntu@STATIC_IP
git clone https://github.com/AA7696/codebase-qa.git
cd codebase-qa
bash deploy/setup-server.sh        # updates, Docker, firewall (22/80/443), swap
exit                               # log in again so the docker group applies
```

## 4. Secrets (you), never in git

```bash
ssh -i path/to/key.pem ubuntu@STATIC_IP
cd codebase-qa
cp .env.example .env
nano .env       # fill POSTGRES_PASSWORD, OPENAI_API_KEY, OPENAI_MODEL, JWT_SECRET,
                # GITHUB_WEBHOOK_SECRET, INVITE_CODE, DOMAIN (generate: openssl rand -hex 32)
chmod 600 .env
```
`DATABASE_URL` in `.env` is only for running things outside Docker; the containers build their
own from `POSTGRES_PASSWORD`.

**(you)** In the OpenAI dashboard, set a monthly **spending limit** on the project whose key
you used. It is the backstop if anything else fails.

## 5. Start everything

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
```
The first build takes several minutes. Caddy gets the certificate on first start; open
`https://codebase-qa.in` and check the padlock.

## 6. Demo account and data

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec api \
  python -m scripts.create_demo_account demo@example.com     # asks for the password
```
The worker then indexes psf/requests for it (about 15 s). Log in as the demo account and
ask a question to check the whole flow.

## 7. Backups

```bash
bash deploy/backup.sh          # once now; writes ~/backups/codebase_qa-<time>.dump
crontab -e                     # add the daily line from the top of deploy/backup.sh
```
Restore drill (tested locally in Step 8.7e: counts matched exactly):
```bash
docker compose -f docker-compose.yml exec -T db psql -U app -d codebase_qa -c "create database restore_check"
docker compose -f docker-compose.yml exec -T db pg_restore -U app -d restore_check --no-owner < ~/backups/FILE.dump
docker compose -f docker-compose.yml exec -T db psql -U app -d restore_check -c "select count(*) from chunks"
docker compose -f docker-compose.yml exec -T db psql -U app -d codebase_qa -c "drop database restore_check"
```
**Open:** copying backups off the server (object storage or to your PC) is not decided yet.
Until then a lost server loses its backups too.

## 8. GitHub webhook (you, optional)

In a repository you index: Settings → Webhooks → Add webhook. Payload URL
`https://codebase-qa.in/webhooks/github`, content type `application/json`, secret = your
`GITHUB_WEBHOOK_SECRET`, events: just the push event.

## 9. Updating later

From your PC: `SERVER=ubuntu@STATIC_IP bash deploy/deploy.sh`

## Before it is public (checklist)

- [ ] `https://codebase-qa.in` works with a valid certificate; `http://` and `https://www.` redirect to it
- [ ] From your PC (not the server), these must all fail to connect:
      `curl -m 5 http://STATIC_IP:3000`, `:8000`, `:5432`, `:6379`
- [ ] `sudo ufw status` shows only 22, 80, 443; Lightsail's firewall matches
- [ ] `.env` is `chmod 600` and not in git (`git status` is clean)
- [ ] Sign-up without the invite code is refused; with it, it works
- [ ] The demo account can ask but not add, refresh or delete repositories
- [ ] OpenAI spending limit set
- [ ] A backup exists and the restore drill above worked once on the server
