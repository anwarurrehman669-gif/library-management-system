#!/bin/bash
# =====================================================================
#  AWS EC2 "User data" script  (Ubuntu 24.04)
#  Paste this whole file in:  Launch instance -> Advanced details -> User data
#  The server will set itself up and start the website on port 80.
#
#  CHANGE ONLY THIS LINE if your GitHub repo link is different:
REPO_URL="https://github.com/anwarurrehman669-gif/library-management-system.git"
# =====================================================================
set -e
exec > /var/log/lms-setup.log 2>&1

# 1) Install tools (Python 3 is already on Ubuntu; git may not be)
apt-get update -y
apt-get install -y git python3

# 2) Download the code from GitHub
rm -rf /opt/lms
git clone "$REPO_URL" /opt/lms
mkdir -p /var/lib/lms

# 3) Run the website as a service (starts automatically after reboot)
cat > /etc/systemd/system/lms.service <<'EOF'
[Unit]
Description=Library Management System
After=network-online.target

[Service]
WorkingDirectory=/opt/lms
Environment=PORT=80
Environment=LMS_DB=/var/lib/lms/library.db
ExecStart=/usr/bin/python3 /opt/lms/server.py
Restart=always

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now lms

# 4) Deployment pipeline: every minute, check GitHub for new code.
#    If something changed -> pull it and restart the website.
cat > /usr/local/bin/lms-update.sh <<'EOF'
#!/bin/bash
cd /opt/lms || exit 0
git fetch -q origin
LOCAL=$(git rev-parse HEAD)
REMOTE=$(git rev-parse @{u})
if [ "$LOCAL" != "$REMOTE" ]; then
  echo "$(date) new code found: $LOCAL -> $REMOTE"
  git reset -q --hard "$REMOTE"
  systemctl restart lms
  echo "$(date) deployed"
fi
EOF
chmod +x /usr/local/bin/lms-update.sh
echo '* * * * * root /usr/local/bin/lms-update.sh >> /var/log/lms-deploy.log 2>&1' > /etc/cron.d/lms-update

echo "SETUP DONE"
