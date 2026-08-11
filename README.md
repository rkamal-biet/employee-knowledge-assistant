# Employee Knowledge Assistant (Graph RAG)

Internal knowledge assistant that answers questions about employees, teams, projects, skills and reporting relationships using **Graph RAG** — combining vector search (Postgres + pgvector) with graph traversal (Neo4j), answered by OpenAI `gpt-4o-mini`.

## Architecture

```
Streamlit UI (8501)
      │  X-API-Key
      ▼
FastAPI backend (8000)
  ├── Postgres + pgvector ── structured data (employees, projects, docs, logs)
  │                          + chunk embeddings (text-embedding-3-small, 1536-d)
  ├── Neo4j ──────────────── entities & relationships (WORKS_IN, REPORTS_TO,
  │                          HAS_SKILL, WORKS_ON, BELONGS_TO)
  └── OpenAI ─────────────── gpt-4o-mini (answers) + text-embedding-3-small
```

**/ask pipeline:** embed question → cosine search over pgvector chunks → detect entity names in question → fetch Cypher facts from Neo4j → combine both contexts → `gpt-4o-mini` → answer + sources + graph facts.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Streamlit |
| Backend | FastAPI (Pydantic validation, slowapi rate limiting, API-key auth, CORS) |
| Structured + Vector DB | PostgreSQL 16 + pgvector (1536-dim) |
| Graph DB | Neo4j 5 |
| LLM | OpenAI `gpt-4o-mini` |
| Embeddings | OpenAI `text-embedding-3-small` |
| Deployment | Docker, docker compose, GitHub Actions CI/CD |

## Data Preparation (raw files → sample_data.json)

`data/sample_data.json` is not handwritten — it is built from raw source files in `raw_data/`, simulating a real-world pipeline:

| Raw file | Format | Becomes |
|---|---|---|
| `raw_data/employee_roster.xlsx` | Excel (3 sheets: Employees, Departments, Projects) | structured records |
| `raw_data/documents/*.md` | Markdown with YAML front matter (title, doc_type, related_entity) | documents |
| `raw_data/documents/*.pdf` | PDF (leave policy, onboarding guide) | documents (text extracted via pypdf) |

Rebuild the dataset after editing any raw file:

```bash
pip install openpyxl pypdf          # data-prep only dependencies
python -m scripts.prepare_dataset   # writes data/sample_data.json
python -m scripts.ingest            # then re-ingest into Postgres + Neo4j
```

## Quick Start

```bash
# 1. Configure secrets
cp .env.example .env        # then edit: set OPENAI_API_KEY and API_KEY

# 2. Start everything
docker compose up --build

# 3. Load sample data (12 employees, 5 projects, 7 documents)
docker compose exec backend python -m scripts.ingest
```

Then open:

- Streamlit UI → http://localhost:8501
- API docs (Swagger) → http://localhost:8000/docs
- Neo4j Browser → http://localhost:7474 (user `neo4j`, password from `.env`)

### Run locally without Docker

```bash
pip install -r requirements.txt
# start Postgres (with pgvector) and Neo4j yourself, set .env with localhost hosts
uvicorn backend.app.main:app --reload            # backend on :8000
python -m scripts.ingest                          # load sample data
streamlit run frontend/streamlit_app.py           # UI on :8501
```

## API Endpoints

All endpoints (except `/health`) require header `X-API-Key: <API_KEY from .env>`.

| Method | Path | Rate limit | Description |
|---|---|---|---|
| GET | `/health` | — | Health check |
| POST | `/employees` | — | Create employee (Postgres + Neo4j) |
| GET | `/employees` | — | List employees |
| GET | `/employees/{id}/relationships` | — | Graph relationships of an employee |
| POST | `/projects` / GET `/projects` | — | Create / list projects |
| POST | `/departments` / GET `/departments` | — | Create / list departments |
| POST | `/documents` | 20/min | Upload doc → chunk → embed → pgvector |
| GET | `/documents` | — | List documents |
| POST | `/search` | 10/min | Semantic vector search |
| POST | `/ask` | 5/min | Graph RAG question answering |
| GET | `/stats` | — | Row counts + graph stats |

Rate-limit exceeded returns `429` with `{"detail": "Rate limit exceeded. Please try again later."}`.

## Database Schema

**Postgres:** `departments`, `employees` (FK department, self-FK manager), `projects`, `documents`, `chunks` (text + `vector(1536)` embedding), `questions` (Q&A log), `api_logs` (request log).

**Neo4j graph model:**

```
(Employee)-[:WORKS_IN]->(Department)
(Employee)-[:REPORTS_TO]->(Employee)
(Employee)-[:HAS_SKILL]->(Skill)
(Employee)-[:WORKS_ON]->(Project)
(Project)-[:BELONGS_TO]->(Department)
```

## Example Questions

- Who reports to Rahul Sharma?
- Which employees know Python?
- Who is working on Project Alpha?
- Which employees belong to the Data Science department?
- Who can replace an employee with FastAPI and Neo4j skills?
- What is the annual leave policy?

## Tests

```bash
pip install pytest
pytest tests/ -v
```

## CI/CD

`.github/workflows/ci-cd.yml` runs on push to `main`: installs deps → runs tests → builds & pushes Docker images → deploys to AWS EC2 over SSH.

Required GitHub Secrets: `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`.

### Cloud deployment (assignment requirement)

- **AWS**: EC2 with docker compose (automated via the workflow above), or App Runner using the pushed images.
- **Azure**: Azure Container Apps / App Service pointing at the Docker Hub images; use Azure Database for PostgreSQL (enable pgvector) + Neo4j Aura.
- **GCP**: Cloud Run for backend + frontend images; Cloud SQL Postgres (pgvector) + Neo4j Aura.

For managed clouds, point `POSTGRES_HOST`, `NEO4J_URI` etc. at the managed services via environment variables.

## Project Structure

```
employee-knowledge-assistant/
├── backend/app/
│   ├── main.py            # FastAPI app, all routes, rate limits, CORS
│   ├── config.py          # pydantic-settings (.env)
│   ├── database.py        # SQLAlchemy + pgvector init
│   ├── models.py          # Postgres tables
│   ├── schemas.py         # Pydantic request/response models
│   ├── security.py        # X-API-Key auth
│   ├── graph.py           # Neo4j client (upserts + Cypher queries)
│   └── services/
│       ├── embeddings.py  # OpenAI embeddings + chunking
│       └── rag.py         # Graph RAG pipeline
├── frontend/streamlit_app.py
├── scripts/
│   ├── prepare_dataset.py # raw_data/ (xlsx, md, pdf) -> sample_data.json
│   └── ingest.py          # Sample-data ingestion (Postgres + Neo4j + embeddings)
├── raw_data/              # Simulated raw sources: Excel roster, md docs, PDFs
├── data/sample_data.json  # Generated by prepare_dataset.py
├── tests/test_basic.py
├── db/init.sql
├── docker-compose.yml
└── .github/workflows/ci-cd.yml
```
