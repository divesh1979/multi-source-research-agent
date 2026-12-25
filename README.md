# Engineering Research Agent

A LangGraph application for collecting engineering-related web and Reddit sources,
scraping selected search results, and producing a structured research report. The CLI,
Streamlit dashboard, and FastAPI endpoint share the same workflow.

The agent reports only sources returned by its configured providers. If retrieval or
LLM synthesis is unavailable, it returns an explicit insufficient-evidence or
source-only report rather than presenting fabricated research as real.

## Workflow

```text
Query
  -> Planner
  -> Web search ---------> Scrape selected search results --+
  -> Reddit search -----------------------------------------+-> Aggregate
                                                               -> Synthesis
                                                               -> Report
```

Web search and Reddit retrieval run concurrently. Scraping waits for web search to
finish, so it can use actual search-result URLs. Search and Reddit query plans are
passed to their respective source tools.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-local.txt
cp .env.example .env
```

Set the provider credentials you want to use in `.env`. Search can use SerpAPI or
Tavily and then tries DuckDuckGo; Reddit can use PRAW credentials or its public
search endpoint. OpenAI and Bright Data are optional. If providers return no usable
results, the report says so instead of inventing source records.

Do not commit `.env` or share its credentials.

## Run

CLI:

```bash
python main.py --query "LangGraph Python package maintenance and release history"
```

Streamlit dashboard:

```bash
streamlit run app.py
```

The dashboard's search and Reddit limits apply to that run. The API is defined in
`api/index.py` and is configured for Vercel by `vercel.json`.

## Report and evidence

The report schema is in `schemas/output_models.py`. The bibliography is created from
retrieved result URLs, not from LLM-generated citation metadata. Finding citation IDs
are restricted to those retrieved URLs. Relevance is left unset because this version
does not calculate a relevance score.

This improves traceability but does not independently prove a source is accurate or
that it supports every generated sentence. Review cited sources before relying on
important claims. The current project runs a research workflow on demand; scheduled
monitoring, historical comparisons, notifications, and domain-specific source
connectors are future extensions.

## Tests

```bash
pytest tests/ -v
```

Tests use mocked provider responses for graph behavior and do not require live search
or Reddit access.

## Main project areas

- `agent/graph.py`, `agent/nodes.py`: LangGraph topology and node behavior.
- `schemas/`: workflow state and report models.
- `tools/`: web search, Reddit retrieval, scraping, and snapshot persistence.
- `prompts/templates.py`: query-planning and evidence-based synthesis prompts.
- `main.py`, `app.py`, `api/index.py`: CLI, dashboard, and API entry points.
