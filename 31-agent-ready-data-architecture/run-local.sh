#!/usr/bin/env bash
# Start the whole Quillfield AADA stack locally. Needs Python 3.11+, git, curl, and an OpenAI-compatible local LLM
# with tool calling on $LLM_URL (default http://127.0.0.1:8090/v1), for example llama.cpp:
#   llama-server -m qwen2.5-7b-instruct-q4_k_m.gguf --port 8090 -c 12288 --jinja
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p .runtime data
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate; pip install -q -r requirements.txt
OPA=.runtime/opa
if [ ! -x "$OPA" ]; then
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) A=opa_linux_amd64_static ;; Linux-aarch64) A=opa_linux_arm64_static ;;
    Darwin-arm64) A=opa_darwin_arm64_static ;; Darwin-x86_64) A=opa_darwin_amd64 ;; *) echo "download OPA v1.23.0 manually into $OPA"; exit 1 ;;
  esac
  curl -fsSL -o "$OPA" "https://github.com/open-policy-agent/opa/releases/download/v1.23.0/$A"; chmod +x "$OPA"
fi
"$OPA" test interface/policy -v | tail -n 3
[ -f data/finance.duckdb ] || python foundation/seed.py
python foundation/oms_api.py > .runtime/oms.log 2>&1 &
"$OPA" run --server --addr 127.0.0.1:8181 --log-level error interface/policy/aada.rego interface/policy/data.json > .runtime/opa.log 2>&1 &
sleep 2
python -m interface.mcp_server > .runtime/mcp.log 2>&1 &
sleep 2
if [ ! -f data/candidates.json ]; then echo "GraphRAG: extracting candidate facts with the local LLM (takes a minute or two)"; python -m brain.graphrag | tail -n 12; fi
echo "AADA Console: http://127.0.0.1:5065"
exec python app/console.py
