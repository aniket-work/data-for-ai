#!/bin/bash
# Starts the local model server for this lesson: llama.cpp, OpenAI-compatible API on 127.0.0.1 only.
# usage: ./run-llm.sh path/to/Qwen3-4B-Instruct-2507-Q4_K_M.gguf [port] [parallel slots]
MODEL=${1:?usage: ./run-llm.sh path/to/model.gguf [port] [slots]}
PORT=${2:-8881}
SLOTS=${3:-4}
exec llama-server -m "$MODEL" --host 127.0.0.1 --port "$PORT" -c $((SLOTS * 4096)) -np "$SLOTS" --jinja -t 8
