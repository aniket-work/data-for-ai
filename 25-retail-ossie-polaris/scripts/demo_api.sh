#!/usr/bin/env bash
# Friendly read-only demo of the semantic-model API. Expects TOKEN in the environment.
set -euo pipefail
BASE=http://localhost:8181/api/catalog/polaris/v1/ashgrove/namespaces/retail/semantic-models
echo "GET list semantic models"
curl -sS -H "Authorization: Bearer $TOKEN" -H "Polaris-Realm: POLARIS" "$BASE" | python3 -m json.tool
echo
echo "GET ashgrove_retail"
curl -sS -H "Authorization: Bearer $TOKEN" -H "Polaris-Realm: POLARIS" "$BASE/ashgrove_retail" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); m=json.loads(d["document"]["semantic_model"]); print("entity-version:", d["entity-version"]); print("version:", d["document"]["version"]); print("metrics:", ", ".join(x["name"] for x in m["metrics"])); print("document keys:", list(d["document"].keys()))'
