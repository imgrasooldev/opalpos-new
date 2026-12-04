#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 server for OpalPOS. Run as the admin user (e.g. ubuntu):
#   sudo bash server-setup.sh "<admin public key>" "<GitHub deploy public key>"
#
# - your admin key, then password login and root login turned off (keys only)
# - "deploy" user for GitHub Actions (Docker only, no sudo), app folder /opt/opalpos
# - firewall: only SSH, HTTP, HTTPS; fail2ban for SSH; automatic security updates
# - Docker with log limits, swap, nightly database backup cron
# Safe to run again.
set -euo pipefail

ADMIN_KEY="${1:?first argument: admin SSH public key}"
DEPLOY_KEY="${2:?second argument: GitHub deploy SSH public key}"
ADMIN_USER="${SUDO_USER:?run with sudo from the admin user}"
APP_DIR=/opt/opalpos
export DEBIAN_FRONTEND=noninteractive
# Wait for apt locks (automatic updates may be running on a fresh server).
apt-get() { command apt-get -o DPkg::Lock::Timeout=900 "$@"; }

add_key() { # user key
  local home
  home=$(getent passwd "$1" | cut -d: -f6)
  install -d -m 700 -o "$1" -g "$1" "$home/.ssh"
  touch "$home/.ssh/authorized_keys"
  grep -qF "$2" "$home/.ssh/authorized_keys" || echo "$2" >>"$home/.ssh/authorized_keys"
  chown "$1:$1" "$home/.ssh/authorized_keys"
  chmod 600 "$home/.ssh/authorized_keys"
}

echo "== packages"
timedatectl set-timezone UTC
apt-get update -q
apt-get -y -q upgrade
apt-get install -y -q ca-certificates curl gnupg ufw fail2ban unattended-upgrades rclone

echo "== docker"
if ! command -v docker >/dev/null; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    >/etc/apt/sources.list.d/docker.list
  apt-get update -q
  apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
cat >/etc/docker/daemon.json <<'EOF'
{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "5" }, "live-restore": true }
EOF
systemctl restart docker

echo "== users"
add_key "$ADMIN_USER" "$ADMIN_KEY"
id deploy >/dev/null 2>&1 || adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
add_key deploy "$DEPLOY_KEY"
install -d -o deploy -g deploy "$APP_DIR" "$APP_DIR/backups" "$APP_DIR/caddy"

echo "== ssh: keys only"
cat >/etc/ssh/sshd_config.d/10-opalpos.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
MaxAuthTries 4
EOF
mkdir -p /run/sshd
sshd -t
systemctl reload ssh

echo "== firewall"
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable

cat >/etc/fail2ban/jail.local <<'EOF'
[sshd]
enabled = true
maxretry = 5
bantime = 1h
EOF
systemctl enable --now fail2ban
systemctl restart fail2ban

echo "== automatic security updates"
cat >/etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF

echo "== swap"
if ! swapon --show | grep -q .; then
  fallocate -l 4G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >>/etc/fstab
fi

echo "== nightly backup (03:30 UTC)"
cat >/etc/cron.d/opalpos-backup <<EOF
30 3 * * * deploy bash $APP_DIR/backup.sh >> $APP_DIR/backups/backup.log 2>&1
EOF

echo "Done. Next: put .env in $APP_DIR (owner deploy, mode 600), then run the GitHub deploy workflow."
