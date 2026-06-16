# AI Agent for Bitrix24 Open Lines

An MVP AI assistant for **Bitrix24 Open Lines**: it chats with customers,
answers questions from a knowledge base (RAG), collects customer data through
follow-up questions and writes it into a **CRM lead card**, and **hands the
conversation off to a human manager** when needed.

> Built as the **budget variant** from the spec: no A2A, no Vector Store API,
> no MCP Hub. Direct REST + a self-hosted RAG (embeddings + search).
> Running cost comes down to paying only for YandexGPT calls.

## What already works (demo)

- ✅ Dialogue with **context retention** (remembers previous messages).
- ✅ **Data collection** from the conversation + follow-up questions, never asked twice.
- ✅ **RAG** — answers grounded in a knowledge base (FAISS + embeddings, offline fallback).
- ✅ Writes collected data into the **CRM lead card** (`crm.lead.add/update`).
- ✅ **Handoff to a manager** once all data is collected or the bot is stuck.
- ✅ **Fine-tuning support**: export all conversations via `/admin/export`.
- ✅ Runs **with no cloud and no API keys** (DEMO mode) — for a quick check.

## Quick start (DEMO, no keys)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # or minimal: pydantic pydantic-settings numpy httpx
python -m scripts.demo_cli               # local chat with the bot in your terminal
```

Example dialogue:

```
Customer> I need a wheelchair for my mother
Bot>       ...answer from the knowledge base + a follow-up question
           [saved to lead card]: {'product_interest': 'wheelchair', 'patient': 'a relative'}
Customer> I'm in Kazan, my name is Pyotr, phone +7 912 345 67 89
Bot>       Thank you! Passing your request to a manager...
           [conversation handed off to a manager]
```

> Note: the demo knowledge base and bot replies ship in Russian, matching the
> target client (Bitrix24 / YandexGPT / med-ob.ru). The codebase and docs are in
> English. Swap `knowledge_base/` and the prompt in `app/agent.py` for any language.

## Run as a service

```bash
uvicorn app.main:app --reload --port 8080
```

- `GET  /health` — status, mode (demo/prod), active RAG backend.
- `POST /bitrix/webhook` — incoming Open Lines bot events.
- `GET  /admin/export` — export all conversations (for fine-tuning).

Test the webhook locally (simplified JSON format):

```bash
curl -X POST localhost:8080/bitrix/webhook \
  -H "Content-Type: application/json" \
  -d '{"dialog_id":"1","text":"tell me about wheelchairs"}'
```

## Architecture

```
Customer in an Open Lines chat
        │
        ▼  webhook (ONIMBOTMESSAGEADD)
┌─────────────────────────────────────────────┐
│  FastAPI (app/main.py)                        │
│  └─ Agent (app/agent.py) — orchestrator       │
│       ├─ Memory  (SQLite → YDB in prod)       │  context + collected data
│       ├─ RAG     (FAISS / TF-IDF fallback)    │  knowledge base search
│       ├─ LLM     (YandexGPT / Mock)           │  answer generation
│       ├─ Dialog  (data collection, qualifying)│  follow-up questions
│       └─ CRM     (Bitrix24 REST)              │  lead card + handoff
└─────────────────────────────────────────────┘
        Deployment: Yandex Cloud Serverless Containers
```

| Layer | File | Purpose |
|-------|------|---------|
| Config | `app/config.py` | toggle demo/prod via `.env` |
| Memory | `app/memory/storage.py` | context, collected data, status |
| RAG | `app/rag/` | knowledge base loading, embeddings, search |
| LLM | `app/llm/` | YandexGPT + mock for demo |
| Dialog | `app/dialog/qualification.py` | data extraction, follow-up questions |
| CRM | `app/crm/bitrix.py` | imbot + crm.lead |
| Agent | `app/agent.py` | per-message processing pipeline |

## Going to PROD

1. Fill in `.env` (see `.env.example`): `APP_MODE=prod`, YandexGPT key,
   `folder_id`, Bitrix24 webhook.
2. Register the Open Lines bot (`imbot.register`), point its event handler at
   `/bitrix/webhook`, set `BITRIX_BOT_ID`.
3. Create the custom lead fields in CRM (`UF_CRM_PATIENT`, `UF_CRM_CONDITION`,
   `UF_CRM_PRODUCT`, `UF_CRM_IPRA`) — see `app/crm/bitrix.py:LEAD_FIELD_MAP`.
4. Export the real knowledge base into `knowledge_base/` as `.md`/`.txt`.
5. Build and deploy the image to Yandex Cloud Serverless Containers.

### Deploy to Yandex Cloud

```bash
docker build -t cr.yandex/<registry-id>/ol-bot:1.0 .
docker push  cr.yandex/<registry-id>/ol-bot:1.0

yc serverless container create --name ol-bot
yc serverless container revision deploy \
  --container-name ol-bot \
  --image cr.yandex/<registry-id>/ol-bot:1.0 \
  --cores 1 --memory 1GB --concurrency 8 \
  --environment APP_MODE=prod,YANDEX_FOLDER_ID=...,BITRIX_BOT_ID=... \
  --service-account-id <sa-id>
```

## Storage

Locally/demo — SQLite (`app/memory/storage.py`). In prod the `ConversationStore`
interface is swapped for **YDB** (Serverless) using the same set of methods, so
all data stays within the chosen cloud (a hard requirement of the spec).

## Fine-tuning

`GET /admin/export` returns all conversations as JSON. This data feeds: improving
the RAG knowledge base and building few-shot examples / a dataset for model
fine-tuning.

## Tests

```bash
python -m pytest -q
```

## Status & MVP limitations

This is a **demonstration MVP** to validate the approach. Out of scope for the
demo (delivered during the contracted implementation phase): the full
qualification/product-selection scenario against the real price list, production
error handling and retries, YDB integration, full real knowledge-base ingestion,
load testing and scaling.
