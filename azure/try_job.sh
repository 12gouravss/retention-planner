#!/usr/bin/env bash
# Uploads two example files, one good and one with a mistake, starts the job and shows both results.
set -euo pipefail
cd "$(dirname "$0")/.."
GROUP=${GROUP:-retention-planner}
STORAGE=$(az deployment group show -g "$GROUP" -n main --query properties.outputs.storage.value -o tsv)
files() { az storage blob "$@" --account-name "$STORAGE" --auth-mode login --only-show-errors; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
head -1001 data/telco_churn.csv > "$work/example.csv"
head -6 data/telco_churn.csv | sed 's/tenure/tenur/' > "$work/broken.csv"
for name in example broken; do
  for try in $(seq 12); do      # new permissions need a few minutes until they work everywhere
    if files upload -c incoming -f "$work/$name.csv" -n "$name.csv" --overwrite -o none 2>"$work/error"; then break; fi
    if [ "$try" = 12 ]; then cat "$work/error"; exit 1; fi
    echo "Waiting for the permission to upload ..."; sleep 15
  done
done

run=$(az containerapp job start -n retention-job -g "$GROUP" --query name -o tsv)
echo "Started $run"
for _ in $(seq 60); do
  state=$(az containerapp job execution show -n retention-job -g "$GROUP" --job-execution-name "$run" --query properties.status -o tsv)
  case $state in Succeeded | Failed) break ;; esac
  sleep 10
done
echo "Azure says: $state (Failed is right here, because broken.csv has to be noticed)"
for name in example broken; do
  printf '\n%s.csv\n' "$name"
  files download -c results -n "$name/summary.json" -f "$work/$name.json" -o none && cat "$work/$name.json"
done
printf '\n'
