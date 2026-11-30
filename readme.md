# EpiParamAgent

EpiParamAgent runs epidemiological systematic reviews from literature retrieval through screening, full-text extraction, and parameter synthesis. You can run the workflow end to end or start from records, documents, or estimates you already have.

## Setup

Python 3.11 or later is required. In a repository checkout, install with `uv sync --locked --extra langextract` and copy `.env.example` to `.env.local`. Set a model and credentials for your provider before running model-backed stages. If you use MinerU for PDF parsing, configure its endpoint and key as well.

```bash
uv sync --locked --extra langextract
cp .env.example .env.local
uv run --no-sync metaagent --help
```

## Run a review

Copy and adapt one of the task templates in `configs/templates/`. The templates show how to specify a research question, search queries, eligibility criteria, an extraction codebook, and synthesis settings. The default example requires a local Pi 1.3.0 executable for synthesis. The deterministic template uses a predefined analysis protocol and does not require Pi.

```bash
uv run --no-sync metaagent workflow validate --task-config configs/templates/review_task.yaml --json
uv run --no-sync metaagent workflow plan --task-config configs/templates/review_task.yaml --output-dir runs/example --json
uv run --no-sync metaagent workflow run --task-config configs/templates/review_task.yaml --output-dir runs/example --limit 100 --json
uv run --no-sync metaagent workflow status --output-dir runs/example --json
```

Validation and planning run locally. The `--limit 100` example retrieves a subset. Omit it when running a full review. Outputs and run manifests are written to the selected directory.

Use `metaagent pubmed --help`, `metaagent screening --help`, `metaagent coding --help`, and `metaagent synthesis --help` for individual stages. The `review` and `annotations` commands support inspecting and correcting workflow outputs.
