# Model providers

AXIOM sends extracted course text or retrieved text chunks to a language model.
The embedding vectors stay in PostgreSQL for similarity search; vectors are not
sent as prompt content. Provider checks read the model catalog before a request,
and a failed call moves on to the next reachable provider.

## Provider order

With `LLM_PROVIDER=auto`, AXIOM tries:

1. NVIDIA NIM, when `NVIDIA_API_KEY` is set.
2. The optional generic OpenAI-compatible endpoint, when `LLM_API_KEY` is set.
3. Ollama models discovered from its running/installed model list.
4. LM Studio models discovered from its local model API.

Set `LLM_PROVIDER` to `nvidia`, `api`, `ollama`, or `lmstudio` to put one first.
The other available providers remain fallbacks. `/api/ai/providers` and the
Settings page show live preflight results without revealing API keys.

## NVIDIA NIM

The initial hosted model is `qwen/qwen4-35b-a3b`, using
`https://integrate.api.nvidia.com/v1`. NVIDIA's model page currently reports a
free API endpoint, function calling, and structured output. Endpoint availability
and rate limits can change. See the [model page](https://build.nvidia.com/qwen/qwen4-35b-a3b/build)
and [NIM LLM API reference](https://docs.api.nvidia.com/nim/reference/llm-apis).

Set in `backend/.env`:

```ini
NVIDIA_API_KEY=your-key
NVIDIA_MODEL=qwen/qwen4-35b-a3b
LLM_PROVIDER=auto
```

## Ollama and LM Studio

Ollama's default endpoint is `http://localhost:11434/v1`. It discovers models
from Ollama's API and prefers a currently loaded model. LM Studio's default is
`http://localhost:1234/v1`; its model API reports available and loaded models.
For both, start the local server and load/download models through that app. AXIOM
uses the model IDs returned by the server, not a hard-coded local model name.

```ini
OLLAMA_BASE_URL=http://localhost:11434/v1
LM_STUDIO_BASE_URL=http://localhost:1234/v1
LLM_PROVIDER=auto
```

Docker Compose maps these to `host.docker.internal`; direct local development
uses `localhost`. See the official [Ollama API](https://docs.ollama.com/api)
and [LM Studio model list API](https://lmstudio.ai/docs/developer/rest/list).

## Limited-RAM local models

Local providers are optional. Hosted NVIDIA NIM or generic API providers keep
working unchanged; AXIOM tries the reachable provider chain in order and falls
back to deterministic rule-based output when no model is available.

For a machine with about 8 GB of RAM (or less), prefer one small quantized
model at a time:

- Chat: a 1B–3B instruction model in 4-bit quantization, for example
  `qwen2.5:3b`, `llama3.2:3b`, or a similar small GGUF in LM Studio. Keep the
  model context small (for example 2048–4096 tokens) and avoid loading several
  models at once.
- Embeddings: `nomic-embed-text` (small, 768-dimensional) is a practical local
  embedding model. Reindex materials after changing embedding providers so all
  chunks in a classroom share one embedding space.

Ollama examples:

```powershell
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

Set in `backend/.env` to prefer local models while keeping cloud fallback:

```ini
LLM_PROVIDER=local                 # local first: Ollama, LM Studio, then NVIDIA/API
OLLAMA_BASE_URL=http://localhost:11434/v1
EMBEDDING_PROVIDER=ollama          # or auto to keep NVIDIA first
LOCAL_LLM_TIMEOUT_SECONDS=120
LOCAL_LLM_MAX_TOKENS=0             # e.g. 800 to cap local completion length
```

`LLM_PROVIDER=ollama` or `LLM_PROVIDER=lmstudio` puts one specific local server
first. `LLM_PROVIDER=auto` keeps hosted providers first and still falls back to
local models. If the local server is not running, `/api/ai/providers` and the
Settings page report it as unavailable without affecting hosted providers.

## PDF indexing and embeddings

For PDFs with selectable text, AXIOM extracts page text, tokenizes it, builds
overlapping chunks, creates embeddings and stores chunks, vectors, page numbers,
topic scope, and source metadata in PostgreSQL. The chat prompt receives the
best matching text chunks, with citations.

Embedding models are discovered independently from chat models. With
`EMBEDDING_PROVIDER=auto`, AXIOM tries NVIDIA NIM, a configured compatible API,
then embedding models discovered from Ollama or LM Studio. Local model names do
not need to be set. NVIDIA's Nemotron Embed endpoint uses `passage` for document
chunks and `query` for searches. If no embedding model is available, AXIOM
reports and uses deterministic hashed TF-IDF vectors. Keep documents in one
embedding space; reindex them after changing embedding providers.

The default NVIDIA settings are:

```ini
NVIDIA_EMBEDDING_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_EMBEDDING_MODEL=nvidia/nemotron-3.5-embed-8b
EMBEDDING_PROVIDER=auto
```

NVIDIA currently marks the Embed 8B model as a free endpoint. See its
[official API reference](https://build.nvidia.com/nvidia/nemotron-3_5-embed-8b/apireference).

Scanned syllabus PDFs of up to 15 pages can use a vision-capable provider to
read page images. For longer scans, upload a searchable PDF or split out the
selected subject section so AXIOM does not mix subjects. Notes should be
searchable PDFs or text files; unsupported scans are reported rather than
silently indexed as empty content.
