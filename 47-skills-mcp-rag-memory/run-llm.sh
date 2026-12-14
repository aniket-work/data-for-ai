#!/bin/bash
# Starts the local model server this lesson uses (llama.cpp, OpenAI-compatible API on 127.0.0.1:8871).
# Download a Qwen3 4B Instruct GGUF first (for example Qwen3-4B-Instruct-2507-Q4_K_M.gguf) and pass its path.
MODEL=${1:?usage: ./run-llm.sh path/to/model.gguf}
exec llama-server -m "$MODEL" --host 127.0.0.1 --port 8871 -c 16384 -np 1 --jinja --cache-ram 512
