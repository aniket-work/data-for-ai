#!/bin/bash
# Runs the whole redaction inside a fresh network namespace that has NO network at all, only loopback.
# If the model or the script tried to call out, it would fail. Needs util-linux unshare (user namespaces).
# usage: ./airgap_demo.sh [note id]
NOTE=${1:-N05}
MODEL=${MODEL:-models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf}
exec unshare -rn bash -c '
ip link set lo up
echo "Inside a network namespace with no network. Interfaces:"; ip -brief link | sed "s/^/  /"
echo; echo "Can we reach the internet?"; curl -sS -m 5 https://huggingface.co -o /dev/null 2>&1 | sed "s/^/  /"
echo; echo "Starting the local model server on 127.0.0.1:8883 ..."
llama-server -m "'"$MODEL"'" --host 127.0.0.1 --port 8883 -c 4096 -np 1 --jinja -t 8 > /dev/null 2>&1 &
until curl -s 127.0.0.1:8883/health | grep -q ok; do sleep 1; done
echo "  ready. Redacting note '"$NOTE"' with the network cut:"; echo
LLM_BASE_URL=http://127.0.0.1:8883/v1 python redact.py --method hybrid --only '"$NOTE"' --show
kill %1
'
