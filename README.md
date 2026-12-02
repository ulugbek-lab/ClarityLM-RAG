# ClarityLM RAG

A portfolio-focused, full-stack retrieval-augmented generation (RAG) application built with **React + TypeScript**, **FastAPI**, **Qdrant**, and a **TinyLlama 1.1B Chat model fine-tuned with LoRA**.

> Educational / local demonstration project. The model may produce inaccurate answers; verify responses against the cited source passages.

[Fine-tuning notebook and provenance](https://github.com/ulugbek-lab/ClarityLM) · [Developer portfolio](https://chris-portfolio-iota.vercel.app)

## Features

- React/TypeScript chat UI, responsive layout, loading and error feedback
- Upload PDF, TXT, or Markdown (up to 5 MiB); text is chunked and embedded
- Qdrant vector similarity search with source excerpts and scores
- Optional RAG toggle for comparing retrieved-context answers with model-only answers; explicit insufficient-context response when retrieval returns no eligible sources
- Fine-tuned ClarityLM LoRA adapter loaded through Hugging Face PEFT
- No authentication or persistent chat history (single-user local portfolio demo)

## Architecture

```mermaid
flowchart TD
    UI[React and TypeScript chat] --> API[FastAPI]
    API --> Upload[Document ingestion]
    Upload --> Extract[Text extraction and chunking]
    Extract --> Embed[MiniLM embeddings]
    Embed --> DB[(Qdrant)]
    API --> Query[Question and RAG toggle]
    Query -->|RAG on| Search[Embed question and retrieve]
    DB --> Search
    Search --> Filter[Similarity filter and context budget]
    Filter -->|Relevant excerpts| Prompt[Context-augmented prompt]
    Filter -->|No eligible excerpts| Empty[Insufficient-context response]
    Query -->|RAG off| Plain[Model-only prompt]
    Prompt --> LLM[TinyLlama plus ClarityLM LoRA]
    Plain --> LLM
    LLM --> Answer[Answer and retrieved source excerpts]
    Answer --> UI
    Empty --> UI
```

## Fine-tuned model: training evidence

ClarityLM uses TinyLlama 1.1B Chat with a LoRA adapter trained using 4-bit QLoRA. The companion repository records the original training run, including checkpoint-derived metrics and the complete logged history.

| Metric | Historical training result |
| --- | ---: |
| Instruction examples (notebook configuration) | 7,000 |
| Completed epochs / optimizer steps | 2 / 3,500 |
| First → last logged training loss | 1.4868 → 1.1513 |
| Relative training loss reduction | 22.57% |
| First → last logged training token accuracy | 61.86% → 69.47% |
| Saved adapter parameters | 1,126,400 |
| Adapter size | 2.16 MiB |

![ClarityLM training loss](https://raw.githubusercontent.com/ulugbek-lab/ClarityLM/main/evaluation/training_loss.svg)

![ClarityLM training token accuracy](https://raw.githubusercontent.com/ulugbek-lab/ClarityLM/main/evaluation/token_accuracy.svg)

[Training report and provenance](https://github.com/ulugbek-lab/ClarityLM/blob/main/evaluation/training_report.md) · [Metrics JSON](https://github.com/ulugbek-lab/ClarityLM/blob/main/evaluation/training_metrics.json)

These are historical training metrics, not held-out validation, answer correctness or RAG retrieval accuracy. The local RAG adapter has not been independently matched to the archived checkpoint. The backend loads a base model and PEFT adapter without configuring 4-bit inference.

To compare your local adapter with the recorded final checkpoint, run from the repository root (adjust the path if using a different adapter directory):

```bash
shasum -a 256 clarityLM/adapter_model.safetensors
```

Expected SHA-256 for the archived adapter: `ccff7a4cb1c28dfa9482a09b9bcf3d55c61929d88994e1ef28c47c7d69eaa1f0`. A matching hash establishes identical weight-file bytes, not identical runtime behavior.

## Retrieval and generation defaults

| Parameter | Default |
| --- | --- |
| Embeddings | sentence-transformers/all-MiniLM-L6-v2 |
| Similarity | Cosine |
| Retrieval candidates / returned sources | 5 / 2 |
| Minimum similarity | 0.25 |
| Chunk size / overlap | 1,200 / 200 characters |
| Context character budget | 4,000 |
| Generation | Up to 256 new tokens, temperature 0.2 |
| Question length | 3–4,000 characters after trimming |
| Upload / PDF page limit | 5 MiB / 100 pages |

Generation also checks the tokenized prompt against the model context capacity and caps new tokens to the remaining budget. Over-budget prompts return HTTP 422. Upload processing runs in a worker thread. These limits are not a measured retrieval-quality benchmark.

## Project layout

```text
app/
  api/routes.py
  core/config.py
  dto/Rag.py
  services/{embeddings_service,llm_service,qdrant_service,rag_service}.py
  main.py
utils/source_formatting.py
frontend/                # Vite + React + TypeScript
clarityLM/               # Local adapter; git-ignored
requirements.txt
.env.example
```

## Requirements

- Python 3.11, Node.js and npm
- A running Qdrant Cloud collection (or compatible Qdrant instance)
- Internet access on first run to download the TinyLlama and MiniLM base weights
- Local LoRA adapter files from your ClarityLM fine-tuning notebook, including `adapter_config.json` and `adapter_model.safetensors`

## Local setup

Clone the repository, then run from its root:

```bash
git clone https://github.com/ulugbek-lab/ClarityLM-RAG.git
cd ClarityLM-RAG
```

```bash
conda create -n claritylm_env python=3.11 -y
conda activate claritylm_env
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your **own** `QDRANT_URL` and `QDRANT_API_KEY`. Put your adapter inside `clarityLM/` or set `LLM_ADAPTER_PATH` to its location. **Do not commit model weights or `.env`.** The PEFT adapter is not the full model; the backend also loads the TinyLlama base model.

Start backend:

```bash
uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend: http://127.0.0.1:5173. The Vite proxy maps `/api/*` to FastAPI at `127.0.0.1:8000` and strips `/api`. To change backend host/port, adjust `frontend/vite.config.ts`.

## API

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/health` | GET | Process health |
| `/upload` | POST | Multipart `file` (PDF/TXT/MD, max 5 MiB) |
| `/query` | POST | JSON `{"question":"...","use_rag":true}` |
| `/ingest-path` | POST | Local filesystem ingestion; **disabled by default** |

`/query` responds with `answer` and `sources` containing text, score and metadata. A score is **similarity**, not an accuracy/confidence probability. Scanned PDFs with no extractable text are not supported. Uploading a file with the same filename replaces its earlier indexed chunks in this single-user demo. Replacement is not atomic: an upsert failure after deletion can lose the earlier indexed version. PDF page-specific citations are not available.

For local development only, enable folder ingestion with `ENABLE_INGEST_PATH=true` in `.env`. Do **not** enable it on a publicly accessible server.

## Testing and verification

```bash
conda activate claritylm_env
python -m pytest -q
python -m compileall -q app utils
cd frontend && npm run build
```

### Integration smoke test

Start both servers using the local setup instructions, then verify the following:

| Scenario | Expected behavior |
| --- | --- |
| GET `/health` | `{"status":"ok"}` |
| Upload a TXT containing `The project code is ORBIT-42.` | Successful ingestion with a positive chunk count |
| Ask `What is the project code?` with RAG on | Relevant source from the uploaded file; inspect the answer against the excerpt |
| Repeat with RAG off | No retrieved sources |
| Upload changed content under the same filename | Updated document chunks retrieved instead of the previous version |
| Unsupported extension or upload larger than 5 MiB | Appropriate validation error |
| Narrow browser viewport | Usable layout, including loading, empty and error states |

Use a dedicated test collection in Qdrant to avoid replacing real documents. These steps are verification instructions, not a claim that the current revision has passed an integration benchmark. Keep `.env`, adapter weights and generated caches out of version control.

## Deployment limitations

This repository is designed primarily for **local portfolio demonstrations**, not an unrestricted public service. A public deployment would require authentication, account isolation, abuse controls / rate limits, upload isolation, document deletion controls, privacy / retention policy, and a model inference host with sufficient RAM (and preferably GPU). A static frontend by itself cannot perform inference if the backend is offline. Chat history and displayed upload list exist only in browser memory, while indexed documents persist in Qdrant. Retrieved excerpts can contain untrusted instructions; prompt wording is not a security boundary. The loader does not configure 4-bit inference. No measured retrieval accuracy, answer faithfulness, latency or cost benchmark is established here.

## Related work

[ClarityLM model fine-tuning](https://github.com/ulugbek-lab/ClarityLM) — notebook, training report and checkpoint evidence.

ClarityLM-RAG extends the earlier [RAG learning implementation](https://github.com/ulugbek-lab/jaydari_rag) with document uploads, a RAG toggle and a TypeScript chat interface.
