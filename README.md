# AI Customer Support Agent

An AI-powered customer support inbox using LLM orchestration, retrieval-augmented generation (RAG), structured outputs and deterministic decision rules to answer emails or escalate them to a human.

**Python 3.13 · uv · FastAPI · Pydantic AI · Claude · PostgreSQL · React · Docker**

I built this project to explore what it takes to turn an LLM into a real application: email integration, persistent state, an admin dashboard, and measurable behavior — not just a chat interface.

> **The models propose. Python decides. Humans own sensitive actions.**

## Admin dashboard

![Customer Support Dashboard](docs/dashboard-preview.png)

*Illustrative preview reconstructed from the React dashboard source using synthetic test data and a sample response; not a live application screenshot.*

The dashboard provides three operational views: incoming events and retry status, support tickets with conversation history, and an editable knowledge base. An operator can also trigger inbox processing manually.

## How the agent works — LLM orchestration

The interesting part is not generating an email. It is deciding whether that email should be sent. A two-stage LLM pipeline uses a lightweight classifier (Claude Haiku) to route requests and a more capable support agent (Claude Sonnet) to retrieve policies and draft a response with Pydantic AI. Model IDs are configurable.

![Agent Architecture](docs/01-agent-architecture.png)

| Stage | Implementation |
|---|---|
| Classify | `classifier.py` — identifies topic, language and escalation flags using Haiku. |
| Retrieve & draft | `agent.py` — Sonnet uses knowledge tools and returns a structured Pydantic response. |
| Decide | `decide.py` + `rules.py` — validate the proposed action against explicit business rules. |
| Respond | `pipeline.py` — sends a threaded reply or acknowledgement, labels the email and saves the outcome. |

For example, a customer asking for product advice can receive an automatic answer. A customer requesting a refund or reporting a safety issue gets a human handoff instead. The model has no direct access to payment or fulfillment operations.

## The application behind the agent

The agent is only one piece of the system. A background poller handles incoming emails, while a separate FastAPI service powers the admin dashboard. Both use the same database.

![System Architecture](docs/02-system-architecture.png)

| Component | Technology and responsibility |
|---|---|
| Backend | Python, FastAPI, Uvicorn; uv manages dependencies and environments. |
| AI engine | Anthropic Claude via Pydantic AI; Pydantic validates schemas. Model IDs are configurable; OpenAI is an alternative integration. |
| Email | Gmail API with OAuth 2.0; polling, threaded replies and labels. |
| Storage | Supabase PostgreSQL via psycopg; events, tickets, messages and policies. |
| Dashboard | React, TypeScript, Vite, Tailwind CSS, shadcn/ui. View events, inspect tickets, edit policies and trigger inbox processing. |
| Deployment | Docker Compose runs separate API and poller services on a VPS. The admin UI is available through an SSH tunnel. |

## Retrieval-Augmented Generation (RAG)

The agent uses **section-based, tool-augmented retrieval** rather than embedding-based vector search.

Six Markdown files contain product documentation, support policies and business rules. Heading-based ingestion stores their content in PostgreSQL. During inference, the support LLM retrieves the information it needs using typed tools.

```mermaid
flowchart LR
    A["Markdown policies"] -->|Ingest by heading| B[("PostgreSQL")]
    C["Classifier LLM"] -->|Topic| D["Support LLM"]
    D -->|Tool call| E["list_sections / get_section"]
    E -->|Query| B
    B -->|Policy entries| E
    E -->|Retrieved context| D
    D -->|Structured output| F["Python decision gate"]
```

- **Tool calling:** `list_sections()` discovers available knowledge categories, while `get_section()` retrieves the corresponding policy entries.
- **Context grounding:** The support agent is instructed to retrieve brand and escalation policies alongside the classifier-selected topic before drafting a reply.
- **Structured outputs:** Pydantic validates the agent's response schema; output validators can request retries when a response is invalid.
- **Human escalation:** If the retrieved knowledge is insufficient or the proposed action violates business rules, the decision gate routes the request to human support.
- **Editable knowledge base:** The admin dashboard can update policies without changing Python code or redeploying the application.

For a small, organized knowledge base, section retrieval is a sensible starting point. Hybrid search using BM25 and vector similarity is a proposed extension for a larger knowledge catalog, not part of the current implementation.

## AI evaluation and regression testing

The project uses **Pydantic Evals** to evaluate the AI decision pipeline against a curated dataset of **18 golden emails** covering product advice, missing parts, refunds, shipping, multilingual requests, unknown topics and prompt injection.

Each email has two expected outputs — a knowledge base section and a reply/escalate decision — giving **36 checks per complete run**.

| Evaluator | What it measures | Cases |
|---|---|---:|
| `SectionMatches` | Whether the predicted knowledge base section matches the reference category | 18 |
| `ActionMatches` | Whether the final reply/escalate decision matches the expected action | 18 |

### Evaluation dataset coverage

```mermaid
pie showData
    title Expected decisions — 18 golden emails
    "Automatic reply" : 8
    "Human escalation" : 10
```

| Knowledge category | Cases | Coverage |
|---|---:|---|
| Paddle boards | 8 | ████████ |
| Shelving | 4 | ████ |
| Returns and warranty | 2 | ██ |
| Shipping | 2 | ██ |
| Other (unknown topics and prompt injection) | 2 | ██ |
| **Total** | **18** | |

The expected decision distribution is **8 automatic replies (44.4%)** and **10 human escalations (55.6%)**. These charts describe dataset composition and expected behavior, not measured accuracy or production outcomes.

Run the full evaluation suite:

```bash
uv run python -m evals.run_evals
```

The evaluator runs the decision pipeline without sending Gmail replies. It measures classification and action agreement, but does not independently score factual grounding, response quality or retrieval accuracy.

### Reliability and safeguards

- Unique Gmail message IDs protect against duplicate claims; failed events have a bounded retry count.
- Escalated threads remain with human support until the handoff label is removed.
- Structured outputs and deterministic rules reduce unsafe automation, but do not guarantee factual correctness or exactly-once email delivery.

### Gmail labels

The poller creates these labels on the test mailbox and uses them as the handoff signal:

| Label | Meaning |
|---|---|
| `ai-processed` | The message was handled. The poller skips anything that already has this label. |
| `needs-human` | The thread was escalated. Later messages on that thread are skipped until you remove this label in Gmail. |

To let the agent reply on an escalated thread again, remove `needs-human` from the thread, then send a new message. Do not run a second poller against the same inbox.

## How I would take it to production

The current architecture is intentionally simple. If this were supporting many businesses, more email traffic and a much larger catalog, I would keep the core AI pipeline and evolve the surrounding infrastructure.

**The following is a proposed architecture, not deployed infrastructure.**

![Production Architecture](docs/03-production-architecture.png)

### What changes, and why?

| Challenge | Proposed evolution |
|---|---|
| More incoming emails | **Gmail push → Google Pub/Sub → Kafka (Amazon MSK)**. Queue incoming work, absorb bursts and replay events. Partition by mailbox and thread to preserve ordering where needed. |
| More documents | **Amazon S3 + Elasticsearch**. Keep versioned source documents in S3 and index chunks for hybrid retrieval (BM25 keyword matching and vector similarity). |
| More traffic | **AWS ECS Fargate + Application Load Balancer**. Scale ingestion, AI workers, delivery and the API independently. |
| Repeated queries and quota limits | **Redis (ElastiCache)**. Use token-bucket rate limiting and cache versioned policy retrieval results, not customer-specific final replies. |
| Reliable state and email delivery | **Amazon RDS PostgreSQL + transactional outbox**. Store tickets and pending sends atomically, then deliver asynchronously with retries and reconciliation. |
| Safer automation | **Verifier + Python decision gate**. A separate LLM call checks the draft against freshly retrieved evidence for higher-risk cases. Python still makes the final decision; uncertain or disputed cases go to a human. |
| Operating in production | **OpenTelemetry, CloudWatch and Secrets Manager**. Trace model calls with sensitive data redacted, monitor errors and latency, protect credentials, and run regression evals before releases. |

The proposed worker harness (the code coordinating model calls, tools and checks) would preserve the classifier and agent flow, with the verifier added only when the extra latency and cost are justified:

`Classifier → RAG → Support Agent → Verifier (when needed) → Python Decide → Reply / Human`

PostgreSQL is still the source of truth for tickets and events; Redis is not a durable store, and Elasticsearch is a rebuildable search index. Source policies remain versioned in S3.

I would not introduce all of these services on day one. **SQS** is simpler than Kafka if there is only one consumer and no replay requirement. **pgvector** may be enough before a separate search cluster is warranted. **Temporal** becomes interesting if human approvals or fulfillment turn into long-running, crash-resilient workflows; the baseline does not need it.

For Gmail push, mailbox notifications carry history IDs rather than full messages. The ingestion service would fetch the changes, checkpoint progress and deduplicate events. An outbox makes the intent to send durable; Gmail delivery must still be reconciled after ambiguous failures.

## Try it locally

**Prerequisites:** Python 3.13, uv, Node.js 22+, Supabase, a dedicated Gmail test account and an Anthropic API key.

### Configure

```bash
uv sync --all-groups
cp .env.example .env
```

1. Enable Gmail API and create a desktop OAuth client in Google Cloud. Follow the [Google’s desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app).
2. Save its credentials locally as `credentials.json`, run `uv run python scripts/get_refresh_token.py`, and set the Google OAuth values in `.env`.
3. Configure `DATABASE_URL` (Supabase session pooler), `ANTHROPIC_API_KEY`, the model IDs, and dashboard credentials.
4. Link your Supabase project and apply migrations, then seed the knowledge base:

```bash
supabase db push
uv run python -m scripts.seed_knowledge_base
```

Never commit `.env`, OAuth credentials, or customer data. Google OAuth refresh tokens for external testing apps using Gmail scopes expire after seven days; regular use does not extend the [testing expiration](https://developers.google.com/identity/protocols/oauth2#expiration).

### Start

Run the following in three separate terminals:

```bash
uv run uvicorn app.main:app --reload --port 8000
```
```bash
uv run python -m app.poller
```
```bash
cd dashboard && npm ci && npm run dev
```

Open the Vite URL (usually `http://localhost:5173`), sign in and send a test email. Verify the API at `http://localhost:8000/health`.

### Docker

Alternatively, with the environment configured:

```bash
docker compose up --build
```

Dashboard: `http://127.0.0.1:8080`. Stop the local poller before starting a server poller for the same inbox.

## Project Structure

```text
app/ai/          Classifier, agent, schemas, decision rules
app/             FastAPI, Gmail integration, poller, pipeline, database
dashboard/       React administration UI
knowledge_base/  Markdown product policies
evals/           Golden emails and evaluation runner
scripts/         Gmail OAuth and knowledge ingestion
supabase/        PostgreSQL migrations
Dockerfile       Application image
docker-compose.yml
```
