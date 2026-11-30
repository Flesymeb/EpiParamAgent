# Screening with task context

The default five-dimension screen retains each 0–4 score and its reason. The LLM combines this evidence with the research question and review criteria to assign S/P/U. No weighted total or score threshold replaces its tag. `screening run --no-prefer-llm-tier` explicitly selects the legacy threshold path; `--prefer-llm-tier` is the default. Reports list strong candidates in input order and show their five dimensions, tag and review flags separately; the CSV retains every record. Missing source material or an invalid response may require review even when a model tag exists.

The recommended standalone module uses the same executor as the end-to-end workflow:

```bash
.venv/bin/metaagent screening task \
  --task-config configs/templates/review_task.yaml \
  --input path/to/bibliography.jsonl --input-mode raw_search \
  --output-dir runs/screening_task --dry-run --json
```

Remove `--dry-run` to execute only Screening. CSV and JSONL inputs may use PMID, DOI or a traceable source record ID. The task supplies the research question, original eligibility protocol and independent SCREENING model configuration. No Coding or Synthesis executes. Planning does not write output or call a service. `screening protocol-run` also accepts `--research-question` when a separate protocol is preferred; the older profile-based `screening run` remains compatible.

The research question gives context; review criteria determine eligibility. A downstream parameter or pooling target cannot narrow a complete review protocol. Missing abstracts/indexing do not establish exclusion. Keywords and MeSH are indexing context, not proof that a primary method or estimate was reported. Scientific decisions still require exact source evidence and ordinary protocol reduction. Original source-roster IDs are replaced with opaque transport IDs in model requests and mapped back after strict response-ID validation.
