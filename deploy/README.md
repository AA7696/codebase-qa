# Deploying to AWS EC2 (Step 8.7)

One Ubuntu server runs everything with Docker Compose, behind Caddy for HTTPS. Steps marked
**(you)** need your AWS account, your domain registrar or your OpenAI account.

Measured memory: about 1.1 GB for all containers after indexing (NOTES.md, Step 8.5e), so pick
an instance with **4 GB RAM**; 1 to 2 GB would be tight while indexing or building images.
(Lightsail would also work, but the account's credits do not cover it.)

## 1. Create the server (you)

EC2 console, in a region near you (for example Asia Pacific (Mumbai) ap-south-1):

1. **Launch instance.** Name `codebase-qa`. Image: **Ubuntu Server 24.04 LTS, 64-bit (x86)**.
   Do not pick an Arm (Graviton, `t4g`/`m7g`) type: the images are built and tested on x86.
2. **Instance type:** 2 vCPU and **4 GB**. If the account is on the Free plan, tick
   "Free tier eligible" and pick a 4 GB type from that list (for example `c7i-flex.large`);
   otherwise `t3.medium`.
3. **Key pair:** create one (RSA, `.pem`), download it and keep it safe. It is the only way in.
4. **Network settings → Edit**, security group `codebase-qa`, inbound rules:
   SSH 22 from **My IP**, HTTP 80 from anywhere, HTTPS 443 from anywhere. Nothing else.
5. **Storage:** 30 GiB **gp3** (images and build cache need room).
6. Launch. Then **Elastic IPs → Allocate**, and **Associate** it with the instance, so the
   address never changes (it also survives stopping the instance).

## 2. Point the domain at it (you)

The app lives at `https://codebase-qa.in`, and `www.codebase-qa.in` redirects there.
In GoDaddy: My Products → `codebase-qa.in` → **DNS** (Manage DNS):

| Type | Name | Value | Note |
|---|---|---|---|
| A | `@` | the Elastic IP | edit GoDaddy's existing `@` record (it points at a parking page) |
| CNAME | `www` | `codebase-qa.in` | GoDaddy usually has this already (`www` → `@`); keep it |

Also turn off any GoDaddy **domain forwarding**. Check from your PC (it can take from minutes
to a few hours): `nslookup codebase-qa.in` and `nslookup www.codebase-qa.in` show the Elastic IP.

## 3. Prepare the server

```bash
ssh -i path/to/key.pem ubuntu@ELASTIC_IP
git clone https://github.com/AA7696/codebase-qa.git
cd codebase-qa
bash deploy/setup-server.sh        # updates, Docker, firewall (22/80/443), swap
exit                               # log in again so the docker group applies
```

## 4. Secrets (you), never in git

```bash
ssh -i path/to/key.pem ubuntu@ELASTIC_IP
cd codebase-qa
cp .env.example .env
nano .env       # fill POSTGRES_PASSWORD, OPENAI_API_KEY, OPENAI_MODEL, JWT_SECRET,
                # GITHUB_WEBHOOK_SECRET, RESEND_API_KEY, EMAIL_FROM, DOMAIN (generate: openssl rand -hex 32)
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

From your PC: `SERVER=ubuntu@ELASTIC_IP bash deploy/deploy.sh`

## Before it is public (checklist)

- [ ] `https://codebase-qa.in` works with a valid certificate; `http://` and `https://www.` redirect to it
- [ ] From your PC (not the server), these must all fail to connect:
      `curl -m 5 http://ELASTIC_IP:3000`, `:8000`, `:5432`, `:6379`
- [ ] `sudo ufw status` shows only 22, 80, 443; the EC2 security group matches (SSH from your IP only)
- [ ] `.env` is `chmod 600` and not in git (`git status` is clean)
- [ ] Sign-up with a real email works (the code arrives), and so does Forgot password
- [ ] The demo account can ask but not add, refresh or delete repositories
- [ ] OpenAI spending limit set
- [ ] A backup exists and the restore drill above worked once on the server
