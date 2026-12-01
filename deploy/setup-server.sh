#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 server (Step 8.7a), on EC2 or any VM. Run on the server as the
# default user (ubuntu on EC2):   bash deploy/setup-server.sh
set -euo pipefail

echo "== Updates and packages"
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 git ufw unattended-upgrades

echo "== Automatic security updates"
sudo dpkg-reconfigure -f noninteractive unattended-upgrades

echo "== Docker for this user (takes effect at the next login)"
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

echo "== Firewall: only SSH, HTTP and HTTPS"
# Docker-published ports bypass ufw, so compose publishes only Caddy's 80 and 443 to the
# outside; the API and web app listen on 127.0.0.1. The EC2 security group should match.
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw --force enable

echo "== 2 GB swap, as headroom while indexing or building images"
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

sudo ufw status verbose
echo "Done. Log out and back in so the docker group applies, then follow deploy/README.md."
