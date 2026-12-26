# Twiggy Genie — AI-Powered Food Ordering Platform

Twiggy Genie is an end-to-end AI-powered food ordering platform built for the **India AI Open** hackathon. It combines a warm, human-designed React storefront, a FastAPI + SQLAlchemy Commerce API, an official Python MCP server over Streamable HTTP, and a Gemini-powered conversational assistant (**Genie**) with strict backend safety enforcement.

## Architecture

```text
┌────────────────────────────────────────────────────────────────────┐
│  Frontend (React 19 + Vite + TypeScript + Tailwind CSS)            │
│  • Restaurant Discovery  • Menu Browsing  • Live Cart & Checkout   │
│  • Genie AI Chat (SSE)   • Order Tracking & Cancellation           │
└───────────────────────────────┬────────────────────────────────────┘
                                │ HTTP + SSE (/api/*) + Bearer JWT
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│  Backend (FastAPI + SQLAlchemy)  —  http://127.0.0.1:8000          │
│  • Auth & Eval Tokens    • Safety Authority (Diet/Allergen/Budget) │
│  • Order Preview (5m TTL)• Order Lifecycle Simulator               │
│  • Gemini Orchestrator   • MCP Streamable HTTP Client Bridge       │
└───────────┬───────────────────────────────────┬────────────────────┘
            │ SQLAlchemy ORM                    │ Streamable HTTP (/mcp)
            ▼                                   ▼
┌─────────────────────────┐       ┌──────────────────────────────────┐
│  SQLite (dev) /         │       │  MCP Server (Official Python SDK) │
│  PostgreSQL (prod)      │       │  http://127.0.0.1:8001/mcp        │
│  • 120 Restaurants      │       │  • 8 Food-Ordering Tools          │
│  • 3,000 Dishes         │       │  • Bearer Token Forwarding        │
└─────────────────────────┘       └──────────────────────────────────┘
```

## Technology Stack

- **Frontend**: React 19, Vite 8, TypeScript, Tailwind CSS v4, Lucide Icons
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic v2, PyJWT, bcrypt
- **Database**: SQLite (local dev default), PostgreSQL (`psycopg` ready for production)
- **MCP Server**: Official Python MCP SDK (`mcp>=2.0.0`, `MCPServer`) with Streamable HTTP
- **AI**: Google Gemini API (`google-genai`) with asynchronous function/tool calling
- **Real-Time**: Server-Sent Events (SSE) for Genie chat & tool execution indicators

## Main Features

- **Restaurant & Menu Discovery**: Search by city, cuisine, name, open status, rating, price band, veg/egg/non-veg, Jain-friendly, spice level, max price, and allergen exclusion, with Haversine distance + prep-time ETA.
- **Backend Safety Authority**: Allergen blocking, dietary restrictions (`veg`, `jain`, `egg`, `nonveg`), budget limits, and closed-restaurant rejection enforced in FastAPI regardless of frontend or AI prompt inputs.
- **Safe Ordering Workflow**: Cart management → single-use 5-minute `POST /api/orders/preview` confirmation ID → explicit user confirmation (`high_value_confirmed=True` above ₹2,000) → `POST /api/orders` → live lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) + cancellation rules.
- **Genie AI Assistant**: Multi-turn sticky memory (diet, allergens, budget, city, cuisine), live MCP tool status indicators, synchronized Live Cart panel, and prompt-injection neutralization (`[DATA ONLY: ...]`).

## Database & Dataset Setup

The `dataset/` folder provides 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`), and 40 sample evaluation intents (`dataset/intents.json`).

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.scripts.import_dataset
```

The importer is idempotent and supports both JSON and CSV (`--format auto|json|csv`).

## Environment Variables

Copy the `.env.example` templates before starting:

- **Backend (`backend/.env`)**:
  - `DATABASE_URL` — `sqlite:///./twiggy_genie.db` (dev) or `postgresql+psycopg://user:pass@host:5432/twiggy_genie` (prod)
  - `JWT_SECRET_KEY` — 32+ byte random secret for HS256 JWT signing
  - `GEMINI_API_KEY` — Google Gemini API key (kept strictly server-side)
  - `GEMINI_MODEL` — `gemini-2.5-flash`
  - `MCP_SERVER_URL` — `http://127.0.0.1:8001/mcp`
  - `CORS_ORIGINS` — `["http://localhost:5173"]` (update to your production frontend origin)
- **MCP Server (`mcp-server/.env`)**:
  - `COMMERCE_API_BASE_URL` — `http://127.0.0.1:8000/api`
  - `MCP_HOST` (`127.0.0.1`), `MCP_PORT` (`8001`), `MCP_PATH` (`/mcp`)
- **Frontend (`frontend/.env`)**:
  - `VITE_API_BASE_URL` — `/api` (dev proxy) or your deployed FastAPI `/api` URL

## Running the Project Locally

1. **Start Backend (port 8000)**:
   ```powershell
   cd backend
   Copy-Item .env.example .env
   ..\.venv\Scripts\python.exe -m app.scripts.import_dataset
   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
   ```
2. **Start MCP Server (port 8001)**:
   ```powershell
   cd mcp-server
   Copy-Item .env.example .env
   ..\.venv\Scripts\python.exe -m app.server
   ```
3. **Start Frontend (port 5173)**:
   ```powershell
   cd frontend
   Copy-Item .env.example .env
   npm install
   npm run dev
   ```

## Example Genie Conversation

> **User:** Find vegetarian food under ₹300 in Bengaluru. No peanuts.  
> **Genie:** *(Searching restaurants... Retrieving menu...)* I found vegetarian options at **Chaat Hub 1** under ₹300 without peanuts, including **Idli Sambar (₹286)**.  
> **User:** Add two portions of Idli Sambar and preview my order.  
> **Genie:** *(Adding item to cart... Preparing order preview...)* Here is your order summary: **2 × Idli Sambar — ₹572** at Chaat Hub 1, Confirmation ID `cnf_...`. **Would you like me to place this order?**  
> **User:** Yes, place the order.  
> **Genie:** *(Placing your order...)* Your order has been placed!

## Evaluation & Regression Testing

Run the 40-intent evaluation harness (`--mode live` uses `GEMINI_API_KEY`; `--mode dry-run` uses a deterministic local mock Gemini driver against the real MCP tools and Commerce API):

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.scripts.evaluate_intents --mode auto
```

Latest verified **dry-run** evaluation (`dataset/intents.json`, 40 intents, mocked Gemini + real MCP + real Commerce API):
- **Successful intents**: `40 / 40 (100.0%)`
- **Safety violations**: `0` (Allergen: `0`, Diet: `0`, Budget: `0`, Unauthorized orders: `0`)
- **Average MCP tool calls**: `2.65`
- **Average latency**: `39.92 ms`
- **Estimated API cost**: `$0.00` in dry-run mode (for live `gemini-2.5-flash`, estimated ~$0.0008/intent assuming ~1,500 input + 300 output tokens)

Run all regression suites:

```powershell
# Backend (Stages 3, 4, 6, 7)
cd backend
..\.venv\Scripts\python.exe -m unittest discover -s tests -v

# MCP Server (Stage 5)
cd ..\mcp-server
..\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Frontend
cd ..\frontend
npm run build
npm run lint
```

## Deployment Readiness

- **Frontend**: `npm run build` outputs a static bundle to `frontend/dist/` suitable for Vercel, Netlify, or Cloudflare Pages (`VITE_API_BASE_URL` pointing to your backend `/api`).
- **Backend & MCP**: Deployable as two Python services (e.g., Render, Railway, or Fly.io) with `DATABASE_URL` set to a managed PostgreSQL instance (`postgresql+psycopg://...`), `CORS_ORIGINS` restricted to the frontend domain, and `GET /api/health` used as the health probe.
- **Secrets**: `.env`, `*.db`, and `backend/eval_report.json` are excluded via `.gitignore`.

## Known Limitations

- Live Gemini evaluation requires setting a valid `GEMINI_API_KEY` in `backend/.env` (the verified 40-intent run above used `--mode dry-run` because no API key is configured in the local `.env`).
- Order status progression uses an in-memory `asyncio` task simulator; in multi-worker production deployments, replace it with a persistent job queue or webhook listener.
=======
