#!/usr/bin/env bash
# Chiave di Enable Banking per Alfred (lettura di Fineco). Prende il .pem scaricato
# alla registrazione e lo sigilla, con l'Application ID, in
# apps/alfred/bank-sealed-secret.yaml (Secret alfred-bank). La chiave non passa
# dal terminale; il .pem in chiaro resta dov'è e non va mai in Git.
#
# Uso (dalla root del repo, di solito tramite make):
#   scripts/alfred-bank-key.sh <application-id>.pem [application-id]
# L'Application ID è il nome del file; passarlo a parte serve solo se è stato rinominato.
set -euo pipefail

pem=${1:?file .pem mancante}
app_id=${2:-$(basename "$pem" .pem)}
out=apps/alfred/bank-sealed-secret.yaml
kust=apps/alfred/kustomization.yaml

[[ $app_id =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || {
  echo "'$app_id' non è un Application ID: passalo con ID=..." >&2; exit 1; }
grep -q -- '-----BEGIN .*PRIVATE KEY-----' "$pem" || { echo "$pem non è una chiave privata" >&2; exit 1; }

# Prima in un file temporaneo: se kubeseal fallisce, il secret precedente resta.
tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
PEM="$pem" APP_ID="$app_id" python3 -c '
import base64, json, os, sys
b64 = lambda b: base64.b64encode(b).decode()
json.dump({"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
           "metadata": {"name": "alfred-bank", "namespace": "alfred"},
           "data": {"ALFRED_BANK_APP_ID": b64(os.environ["APP_ID"].encode()),
                    "ALFRED_BANK_KEY": b64(open(os.environ["PEM"], "rb").read())}}, sys.stdout)' \
  | kubeseal --controller-namespace kube-system -o yaml > "$tmp"
cat "$tmp" > "$out"

grep -q 'bank-sealed-secret.yaml' "$kust" || KUST="$kust" python3 -c '
import os
path = os.environ["KUST"]
text = open(path).read()
anchor = "  - ghcr-pull-secret.yaml\n"
assert anchor in text, f"resources non riconosciute in {path}"
line = "  # alfred-bank: chiave di Enable Banking (make alfred-bank-key KEY=...)\n  - bank-sealed-secret.yaml\n"
open(path, "w").write(text.replace(anchor, line + anchor, 1))'

echo "scritti $out e $kust"
echo "→ commit + push; dopo il sync: kubectl -n alfred rollout restart deploy/alfred-backend"
