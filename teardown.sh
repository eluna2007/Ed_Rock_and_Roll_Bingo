#!/bin/bash
# =============================================================================
# Rock & Roll Bingo — GCP Teardown
# Removes the VM and firewall rule to stop incurring costs
# =============================================================================

set -euo pipefail

export $(grep -v '^#' .env | grep -v '^$' | xargs)

PROJECT="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID in .env}"
ZONE="${GCP_ZONE:-us-central1-a}"
VM_NAME="rockbingo-vm"

echo "This will delete:"
echo "  - VM: $VM_NAME (zone: $ZONE)"
echo "  - Firewall rule: allow-rockbingo"
read -p "Continue? (y/N) " confirm
[[ "$confirm" =~ ^[Yy]$ ]] || { echo "Aborted."; exit 0; }

gcloud config set project "$PROJECT"

gcloud compute instances delete "$VM_NAME" --zone="$ZONE" --quiet && \
  echo "✅ VM deleted" || echo "VM not found, skipping"

gcloud compute firewall-rules delete allow-rockbingo --quiet && \
  echo "✅ Firewall rule deleted" || echo "Rule not found, skipping"

echo "Done. No further GCP charges for this project."
