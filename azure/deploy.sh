#!/usr/bin/env bash
# Puts the REST API and the daily job on Azure:   bash azure/deploy.sh
# Takes everything down again:                    bash azure/deploy.sh remove
# Needs the Azure CLI and an account (Azure for Students is enough): az login
set -euo pipefail
cd "$(dirname "$0")"
GROUP=${GROUP:-retention-planner}
# The image that GitHub built from exactly this version of the code.
IMAGE=${IMAGE:-ghcr.io/12gouravss/retention-planner:$(git rev-parse HEAD 2>/dev/null || echo latest)}

command -v az >/dev/null || { echo "Install the Azure CLI first: https://learn.microsoft.com/cli/azure/install-azure-cli"; exit 1; }
az account show --query name -o tsv >/dev/null 2>&1 || { echo "Sign in first: az login"; exit 1; }
echo "Subscription: $(az account show --query name -o tsv)"

if [ "${1:-}" = remove ]; then
  az group delete --name "$GROUP"        # asks before it deletes, also all uploaded files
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

for service in App OperationalInsights Storage ManagedIdentity; do az provider register --namespace "Microsoft.$service" --wait; done
az group create --name "$GROUP" --location "$REGION" -o none
# An update keeps the key that other programs already use.
KEY=${API_KEY:-$(az containerapp secret show -n retention-api -g "$GROUP" --secret-name api-key --query value -o tsv 2>/dev/null || true)}
KEY=${KEY:-$(openssl rand -hex 24)}
PERSON=$(az ad signed-in-user show --query id -o tsv 2>/dev/null || true)

# An environment that Azure made as "express" can't run jobs. Change it first, or make a new one if Azure refuses.
PLACE=$(az group show --name "$GROUP" --query id -o tsv)/providers/Microsoft.App/managedEnvironments/retention-environment
PLACE="https://management.azure.com$PLACE?api-version=2025-10-02-preview"
place() { az rest --method get --url "$PLACE" --query "properties.$1" -o tsv 2>/dev/null || true; }
# Azure may say "Succeeded" for a moment before it really starts, so it has to say so three times in a row.
settled() {
  local calm=0 state
  for _ in $(seq 90); do
    state=$(place provisioningState)
    case "$state" in Succeeded | Failed | Canceled | "") calm=$((calm + 1)) ;; *) calm=0 ;; esac
    [ "$calm" -ge 3 ] && return
    sleep "${PAUSE:-10}"
  done
}
settled
if [ "$(place environmentMode)" = Express ]; then
  echo "Changing the environment, so that it can run jobs ..."
  az rest --method patch --url "$PLACE" --body '{"properties":{"environmentMode":"WorkloadProfiles"}}' -o none || true
  settled
  if [ "$(place environmentMode)" = Express ]; then
    read -rp "Azure refuses the change. Delete the API and its environment and make them new? The address changes, the key stays. Type yes: " answer
    [ "$answer" = yes ] || { echo "Nothing was deleted."; exit 1; }
    az containerapp delete -n retention-api -g "$GROUP" --yes -o none
    az containerapp env delete -n retention-environment -g "$GROUP" --yes -o none
  fi
fi
echo "Uploading, this takes a few minutes ..."
problem=$(mktemp)
for try in $(seq 15); do
  if az deployment group create --resource-group "$GROUP" --name main --template-file main.bicep \
    --parameters image="$IMAGE" apiKey="$KEY" personId="$PERSON" -o none 2>"$problem"; then break; fi
  if ! grep -q "InProgress" "$problem" || [ "$try" = 15 ]; then cat "$problem"; exit 1; fi
  echo "Azure is still busy with the environment. Trying again in a minute ..."
  sleep "${PAUSE:-60}"
done
output() { az deployment group show --resource-group "$GROUP" --name main --query "properties.outputs.$1.value" -o tsv; }
URL=$(output url)

for _ in $(seq 30); do
  if curl -fsS --max-time 20 "$URL/health" 2>/dev/null; then ready=yes; break; fi
  sleep 5
done
[ "${ready:-}" = yes ] || { echo "It does not answer yet. Look at: az containerapp logs show -n retention-api -g $GROUP"; exit 1; }
printf '\nThe API runs at %s/docs\n' "$URL"
echo "The key stays in Azure. Show it only when you need it:"
echo "  az containerapp secret show -n retention-api -g $GROUP --secret-name api-key --query value -o tsv"
echo "Try the daily job:       bash azure/try_job.sh"
echo "Take everything down:    bash azure/deploy.sh remove"
cat <<TEXT

To let GitHub deploy after every push, add these three variables (they are no passwords) at
https://github.com/12gouravss/retention-planner/settings/variables/actions
  AZURE_CLIENT_ID        $(output githubClient)
  AZURE_TENANT_ID        $(az account show --query tenantId -o tsv)
  AZURE_SUBSCRIPTION_ID  $(az account show --query id -o tsv)
TEXT
