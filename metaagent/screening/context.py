"""Source-only bibliographic context shared by standalone and workflow screening."""

from __future__ import annotations
from metaagent.screening.metadata_completion import FIELDS, get_field, source_preprint_versions


def metadata_text(value):
    """Render known bibliographic containers without serializing arbitrary payloads."""
    if value is None:
        return ""
    if isinstance(value, (str, int, float)):
        return str(value).strip()
    if isinstance(value, list):
        return "; ".join(filter(None, (metadata_text(v) for v in value)))
    if isinstance(value, dict):
        # Europe PMC / NCBI keyword and controlled-vocabulary containers.
        keys = (
            "keyword",
            "keywords",
            "meshHeading",
            "meshHeadingList",
            "descriptorName",
            "DescriptorName",
            "qualifierName",
            "QualifierName",
            "qualifierNameList",
            "name",
            "term",
            "text",
            "value",
            "pubType",
            "language",
        )
        return "; ".join(
            filter(None, (metadata_text(value[k]) for k in keys if k in value))
        )
    return ""


def bibliographic_context(paper):
    result = {field: metadata_text(get_field(paper, field)) for field in FIELDS}
    # These display fields must not become enrichment targets or evidence of
    # publication availability. In particular, database creation is indexing.
    for name, aliases in {
        "citation": ("Citation", "citation"),
        "create_date": ("Create Date", "create_date", "create date"),
        "source_version": ("source_version",),
        "preprint_version": ("preprint_version",),
    }.items():
        result[name] = next((metadata_text(paper[k]) for k in aliases if metadata_text(paper.get(k))), "")
    notes = []
    source_versions = source_preprint_versions(paper)
    if source_versions:
        notes.append("Source URL version: " + "; ".join(
            f"{server} {identifier} v{number}" for server, identifier, number in source_versions) +
            ". Journal identifiers or journal dates cannot establish this preprint version's timing.")
        if not result["source_version"]:
            result["source_version"] = "; ".join(f"{server} {identifier} v{number}" for server, identifier, number in source_versions)
        if len(source_versions) > 1:
            notes.append("Source URLs name different preprint versions; the intended version is unresolved.")
    if result["publication_date"] and result["publication_date"] == result["issue_publication_date"]:
        notes.append("Publication Date repeats the journal issue date.")
    online = get_field(paper, "online_publication_date")
    if isinstance(online, list) and len(set(filter(None, map(metadata_text, online)))) > 1:
        notes.append("Multiple unassigned online dates are supplied; the applicable date is unresolved.")
    if not result["online_publication_date"] and not result["preprint_publication_date"]:
        if result["issue_publication_date"]:
            notes.append("Only journal issue timing is supplied; earlier publication availability is unknown.")
        elif not result["publication_date"]:
            notes.append("No publication-availability date is supplied.")
        else:
            notes.append("The supplied Publication Date has no specified online, issue or preprint role.")
    history = get_field(paper, "publication_date_history")
    if isinstance(history, list):
        allowed = {"article_electronic", "epublish", "aheadofprint", "pubmed", "entrez", "pmc-release"}
        entries = [entry for entry in history if isinstance(entry, dict)
                   and entry.get("status") in allowed and isinstance(entry.get("date"), str)]
        if entries:
            notes.append("PubMed date roles: " + "; ".join(
                entry["status"] + "=" + entry["date"] for entry in entries) + ".")
        publication = {e["date"] for e in entries if e["status"] in {"article_electronic", "epublish", "aheadofprint"}}
        indexing = {e["date"] for e in entries if e["status"] in {"pubmed", "entrez"}}
        # ISO dates are supplied by the XML parser. Comparisons only describe
        # provenance ambiguity, never infer eligibility or choose an earliest date.
        import re
        if len(publication) > 1:
            notes.append("Publication history contains different electronic or ahead-of-print dates; the applicable version and first availability remain unresolved.")
        online_dates = [metadata_text(v) for v in online] if isinstance(online, list) else [metadata_text(online)]
        if any(re.fullmatch(r"\d{4}-\d{2}-\d{2}", idx)
               and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) and idx < date
               for idx in indexing for date in online_dates):
            notes.append("Indexing precedes the supplied electronic date; that electronic date alone cannot establish first availability. First availability is unresolved. Indexing dates are not publication dates.")
    result["date_context_notes"] = " ".join(notes)
    return result


def normalize_bibliographic_aliases(paper):
    """Add established legacy aliases while preserving every existing nonblank value."""
    destinations = {
        "title": "Title",
        "abstract": "Abstract",
        "keywords": "Keywords",
        "year": "Publication Year",
        "journal": "Journal/Book",
        "authors": "Authors",
    }
    for canonical, destination in destinations.items():
        if not paper.get(destination):
            value = get_field(paper, canonical)
            if value is not None:
                paper[destination] = value
    if not paper.get("PMID") and paper.get("pmid"):
        paper["PMID"] = paper["pmid"]
    return paper
