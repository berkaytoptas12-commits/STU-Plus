#!/usr/bin/env bash
# Reference: serving the four endpoints STU Plus uses with vLLM inside the closed network.
# Flags change between vLLM releases and model families -- check `vllm serve --help` and each model card.
# The app only needs OpenAI-compatible endpoints; any of these can live on separate GPUs/servers.
set -euo pipefail

# 1) Chat + vision model (answers, query planning, judge, VLM table extraction).
#    Tool calling must be enabled for the agent tools; a reasoning parser keeps thinking out of the answer.
#    Prefix caching reuses the computed start of a prompt: the fixed instructions and tool definitions of every
#    request, and within one question the sources again in every tool round and in the correction (each of them
#    extends the same messages). Recent vLLM has it on by default; the flag makes it explicit for older releases.
#    --enable-prompt-tokens-details reports the cached part, shown in the app's time panel ("from cache").
vllm serve "${CHAT_MODEL:?set CHAT_MODEL to your Qwen model path}" \
  --port 8000 --served-model-name chat \
  --enable-auto-tool-choice --tool-call-parser hermes \
  --reasoning-parser qwen3 \
  --max-model-len 65536 \
  --enable-prefix-caching --enable-prompt-tokens-details \
  --limit-mm-per-prompt '{"image": 4}' &

# 2) Embeddings (pooling runner). Older vLLM: --task embed
vllm serve "${EMBED_MODEL:-Qwen/Qwen3-Embedding-0.6B}" --port 8001 --runner pooling &

# 3) Reranker. Qwen3-Reranker must be loaded as a sequence classifier; the app adds its prompt template.
vllm serve "${RERANK_MODEL:-Qwen/Qwen3-Reranker-0.6B}" --port 8002 --runner pooling \
  --hf_overrides '{"architectures":["Qwen3ForSequenceClassification"],"classifier_from_token":["no","yes"],"is_original_qwen3_reranker":true}' &
#    bge-reranker-v2-m3 needs no overrides:  vllm serve BAAI/bge-reranker-v2-m3 --port 8002 --runner pooling

wait
