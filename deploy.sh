#!/bin/bash
# =============================================================================
# Rock & Roll Bingo — GCP Deploy Script
# Native gcloud + docker commands, no wrappers
#
# Usage:
#   chmod +x deploy.sh
#   ./deploy.sh
#
# Prerequisites:
#   - gcloud CLI installed and authenticated  (gcloud auth login)
#   - Docker installed locally
#   - .env file populated
# =============================================================================

set -euo pipefail

# ── Load .env ─────────────────────────────────────────────────────────────────
if [[ ! -f .env ]]; then
  echo "ERROR: .env not found. Copy .env.example to .env and fill in values."
  exit 1
fi
export $(grep -v '^#' .env | grep -v '^$' | xargs)

# ── Config ────────────────────────────────────────────────────────────────────
PROJECT="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID in .env}"
ZONE="${GCP_ZONE:-us-central1-a}"
VM_NAME="rockbingo-vm"
MACHINE_TYPE="e2-micro"          # free-tier eligible, plenty for this app
DISK_SIZE="20GB"
PORT=8888
IMAGE="rockbingo-app"

echo "============================================"
echo " 🎸 Rock & Roll Bingo — GCP Deploy"
echo " Project : $PROJECT"
echo " Zone    : $ZONE"
echo " VM      : $VM_NAME ($MACHINE_TYPE)"
echo "============================================"

# ── 1. Set project ────────────────────────────────────────────────────────────
gcloud config set project "$PROJECT"

# ── 2. Enable Compute API ─────────────────────────────────────────────────────
echo ""
echo "-- Enabling Compute Engine API --"
gcloud services enable compute.googleapis.com --quiet

# ── 3. Create firewall rule for port 8888 (idempotent) ───────────────────────
echo "-- Firewall: opening port $PORT --"
gcloud compute firewall-rules describe allow-rockbingo 2>/dev/null && echo "  rule exists, skipping" || \
gcloud compute firewall-rules create allow-rockbingo \
  --direction=INGRESS \
  --action=ALLOW \
  --rules=tcp:${PORT} \
  --source-ranges=0.0.0.0/0 \
  --target-tags=rockbingo \
  --description="Rock Bingo dashboard port"

# ── 4. Create the VM (idempotent) ─────────────────────────────────────────────
echo "-- Provisioning VM --"
if gcloud compute instances describe "$VM_NAME" --zone="$ZONE" &>/dev/null; then
  echo "  VM already exists, skipping creation"
else
  gcloud compute instances create "$VM_NAME" \
    --zone="$ZONE" \
    --machine-type="$MACHINE_TYPE" \
    --image-family=debian-12 \
    --image-project=debian-cloud \
    --boot-disk-size="$DISK_SIZE" \
    --boot-disk-type=pd-standard \
    --tags=rockbingo \
    --metadata=startup-script='#!/bin/bash
      apt-get update -qq
      apt-get install -y --no-install-recommends ca-certificates curl gnupg
      install -m 0755 -d /etc/apt/keyrings
      curl -fsSL https://download.docker.com/linux/debian/gpg \
        | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
      echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.gpg] \
        https://download.docker.com/linux/debian bookworm stable" \
        > /etc/apt/sources.list.d/docker.list
      apt-get update -qq
      apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
      systemctl enable --now docker
      usermod -aG docker $(logname 2>/dev/null || echo debian)'
  echo "  VM created — waiting 30s for startup script to finish"
  sleep 30
fi

# ── 5. Get external IP ────────────────────────────────────────────────────────
EXTERNAL_IP=$(gcloud compute instances describe "$VM_NAME" \
  --zone="$ZONE" \
  --format="get(networkInterfaces[0].accessConfigs[0].natIP)")

echo "  External IP: $EXTERNAL_IP"

# ── 6. Build Docker image locally ─────────────────────────────────────────────
echo "-- Building Docker image --"
docker build -t "$IMAGE":latest .

# ── 7. Save image to tar and SCP to VM ────────────────────────────────────────
echo "-- Transferring image to VM --"
docker save "$IMAGE":latest | gzip > /tmp/rockbingo-image.tar.gz

gcloud compute scp /tmp/rockbingo-image.tar.gz "$VM_NAME":/tmp/rockbingo-image.tar.gz \
  --zone="$ZONE"

rm /tmp/rockbingo-image.tar.gz

# ── 8. SCP compose file + .env to VM ─────────────────────────────────────────
echo "-- Uploading app files --"

# Write a VM-specific .env with the correct redirect URI
sed "s|SPOTIFY_REDIRECT_URI=.*|SPOTIFY_REDIRECT_URI=http://${EXTERNAL_IP}:${PORT}/callback|" \
  .env > /tmp/rockbingo.env

gcloud compute scp /tmp/rockbingo.env "$VM_NAME":/opt/rockbingo/.env \
  --zone="$ZONE" || \
gcloud compute ssh "$VM_NAME" --zone="$ZONE" \
  --command="mkdir -p /opt/rockbingo" && \
gcloud compute scp /tmp/rockbingo.env "$VM_NAME":/opt/rockbingo/.env \
  --zone="$ZONE"

gcloud compute scp docker-compose.yml "$VM_NAME":/opt/rockbingo/docker-compose.yml \
  --zone="$ZONE"

rm /tmp/rockbingo.env

# ── 9. Load image + start container on VM ─────────────────────────────────────
echo "-- Starting container on VM --"
gcloud compute ssh "$VM_NAME" --zone="$ZONE" --command="
  set -e

  # Load the image
  docker load < /tmp/rockbingo-image.tar.gz
  rm /tmp/rockbingo-image.tar.gz

  # Stop any existing container
  docker compose -f /opt/rockbingo/docker-compose.yml down 2>/dev/null || true

  # Start fresh
  docker compose -f /opt/rockbingo/docker-compose.yml --env-file /opt/rockbingo/.env up -d

  # Show status
  docker compose -f /opt/rockbingo/docker-compose.yml ps
"

# ── Done ──────────────────────────────────────────────────────────────────────
REDIRECT_URI="http://${EXTERNAL_IP}:${PORT}/callback"

echo ""
echo "============================================"
echo " ✅ Deployed!"
echo ""
echo " Dashboard : http://${EXTERNAL_IP}:${PORT}"
echo ""
echo " ⚠️  Add this to Spotify App Redirect URIs:"
echo " ${REDIRECT_URI}"
echo " → https://developer.spotify.com/dashboard"
echo ""
echo " Useful commands:"
echo " # View logs"
echo " gcloud compute ssh $VM_NAME --zone=$ZONE \\"
echo "   --command='docker logs -f rockbingo'"
echo ""
echo " # SSH to VM"
echo " gcloud compute ssh $VM_NAME --zone=$ZONE"
echo ""
echo " # Redeploy after code changes"
echo " ./deploy.sh"
echo "============================================"
