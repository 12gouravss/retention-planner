#!/usr/bin/env bash
# Puts the REST API on Azure:   bash azure/deploy.sh
# Takes it down again:          bash azure/deploy.sh remove
# Needs the Azure CLI and an account (Azure for Students is enough): az login
set -euo pipefail
cd "$(dirname "$0")"
GROUP=${GROUP:-retention-planner}
IMAGE=${IMAGE:-ghcr.io/12gouravss/retention-planner:latest}

command -v az >/dev/null || { echo "Install the Azure CLI first: https://learn.microsoft.com/cli/azure/install-azure-cli"; exit 1; }
az account show --query name -o tsv >/dev/null 2>&1 || { echo "Sign in first: az login"; exit 1; }
echo "Subscription: $(az account show --query name -o tsv)"

if [ "${1:-}" = remove ]; then
  az group delete --name "$GROUP"        # asks before it deletes
  exit
fi

# Student accounts may only use a few regions, and which ones differs. The account's own policy lists them.
if [ -z "${REGION:-}" ]; then
  allowed=$(az policy assignment list --query "[].parameters.listOfAllowedLocations.value[]" -o tsv 2>/dev/null || true)
  REGION=germanywestcentral
  if [ -n "$allowed" ]; then
    REGION=$(head -1 <<<"$allowed")
    for near in germanywestcentral westeurope swedencentral francecentral polandcentral northeurope switzerlandnorth italynorth spaincentral norwayeast; do
      if grep -qx "$near" <<<"$allowed"; then REGION=$near; break; fi
    done
  fi
fi
echo "Region: $REGION"

az provider register --namespace Microsoft.App --wait
az group create --name "$GROUP" --location "$REGION" -o none
KEY=${API_KEY:-$(openssl rand -hex 24)}
echo "Uploading, this takes a few minutes ..."
URL=$(az deployment group create --resource-group "$GROUP" --template-file main.bicep \
      --parameters image="$IMAGE" apiKey="$KEY" --query properties.outputs.url.value -o tsv)

for _ in $(seq 30); do
  if curl -fsS --max-time 20 "$URL/health" 2>/dev/null; then ready=yes; break; fi
  sleep 5
done
[ "${ready:-}" = yes ] || { echo "It does not answer yet. Look at: az containerapp logs show -n retention-api -g $GROUP"; exit 1; }
printf '\nThe API runs at %s/docs\nKey for the header X-API-Key (keep it private): %s\nTake it down: bash azure/deploy.sh remove\n' "$URL" "$KEY"
