"""Complete PubMed retrieval with date partitioning and cached NCBI evidence."""
from __future__ import annotations

from datetime import date, timedelta
import hashlib
import fcntl
import json
import os
from pathlib import Path
import tempfile
import time
import xml.etree.ElementTree as ET

import requests

METADATA_PARSER_VERSION = 'article-ids-v2'

class PubMed:
    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.calls = []

    def request(self, operation, params):
        for attempt in range(5):
            # Serialize request start times across concurrent public reruns.
            lockpath = Path(tempfile.gettempdir()) / f"metaagent-ncbi-{os.getuid()}.lock"
            with lockpath.open('a+') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                lock.seek(0)
                previous = float(lock.read() or '0')
                time.sleep(max(0, .36 - (time.time() - previous)))
                lock.seek(0)
                lock.truncate()
                lock.write(str(time.time()))
                lock.flush()
                fcntl.flock(lock, fcntl.LOCK_UN)
            try:
                response = self.session.get(
                    f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/{operation}.fcgi",
                    params={"db": "pubmed", "tool": "MetaAgentEpi", **params}, timeout=90)
                response.raise_for_status()
                if not response.content or b"<ERROR>" in response.content:
                    raise ValueError("Empty response or NCBI ERROR element")
                return response
            except (requests.RequestException, ValueError):
                if attempt == 4:
                    raise RuntimeError(f"PubMed {operation} failed after 5 attempts") from None
                time.sleep(2 ** attempt)

    def search(self, query, start=date(1800, 1, 1), end=None, root_query=None):
        if end is None:
            raise ValueError("Explicit historical upper bound required; absent end must never default to today")
        if start > end:
            raise ValueError("Historical lower bound exceeds upper bound")
        params = {"term": query, "retmode": "json", "retmax": 9999}
        response = self.request("esearch", params)
        evidence = self.directory / ("esearch_" + hashlib.sha256(response.content).hexdigest() + ".json")
        evidence.write_bytes(response.content)
        obj = response.json()["esearchresult"]
        call = {"query": query, "count": int(obj["count"]), "querytranslation": obj.get("querytranslation"),
                "warninglist": obj.get("warninglist"), "errorlist": obj.get("errorlist"),
                "response_path": str(evidence), "response_sha256": hashlib.sha256(response.content).hexdigest()}
        self.calls.append(call)
        if obj.get("errorlist"):
            raise ValueError(f"NCBI query errors: {obj['errorlist']}")
        if call["count"] <= 9999:
            ids = obj.get("idlist", [])
            if len(ids) != call["count"]:
                raise ValueError("Incomplete ESearch ID export")
            return set(ids)
        if start >= end:
            raise ValueError("Single-day result exceeds PubMed export bound; no truncation allowed")
        mid = start + (end - start) // 2
        union = set()
        for lo, hi in ((start, mid), (mid + timedelta(days=1), end)):
            clause = f'("{lo:%Y/%m/%d}"[Date - Publication] : "{hi:%Y/%m/%d}"[Date - Publication])'
            original = root_query or query
            union.update(self.search(f"({original}) AND {clause}", lo, hi, original))
        if len(union) != call["count"]:
            raise ValueError("Date-partitioned union differs from parent query count")
        return union

    def records(self, ids):
        cache = self.directory / "records"
        cache.mkdir(exist_ok=True)
        def valid_cache(identity):
            path = cache / f'{identity}.json'
            try:
                return json.loads(path.read_text()).get('metadata_parser_version') == METADATA_PARSER_VERSION
            except (OSError, ValueError):
                return False
        missing = [i for i in sorted(ids) if not valid_cache(i)]
        for offset in range(0, len(missing), 200):
            batch = missing[offset:offset + 200]
            response = self.request("efetch", {"id": ",".join(batch), "retmode": "xml"})
            raw = self.directory / (hashlib.sha256(",".join(batch).encode()).hexdigest()[:20] + ".xml")
            raw.write_bytes(response.content)
            root = ET.fromstring(response.content)
            for article in list(root):
                pmid = article.findtext(".//MedlineCitation/PMID") or article.findtext(".//BookDocument/PMID")
                if not pmid:
                    continue
                def txt(path):
                    el = article.find(path)
                    return "".join(el.itertext()).strip() if el is not None else ""
                # ReferenceList also contains ArticleId elements. Only the
                # article's own direct identifier list belongs to this record.
                id_nodes = article.findall("./PubmedData/ArticleIdList/ArticleId")
                if not id_nodes:
                    id_nodes = article.findall("./BookDocument/ArticleIdList/ArticleId")
                identifiers = {e.attrib.get("IdType"): e.text for e in id_nodes}
                abstract = "\n".join((e.attrib.get("Label", "") + ": " if e.attrib.get("Label") else "") + "".join(e.itertext()) for e in article.findall(".//AbstractText"))
                row = {"record_id": "pmid:" + pmid, "pmid": pmid, "doi": identifiers.get("doi"),
                       "pmcid": identifiers.get("pmc"), "title": txt(".//ArticleTitle"), "abstract": abstract,
                       "journal": txt(".//Journal/Title"), "pub_types": [e.text for e in article.findall(".//PublicationType")],
                       "metadata_provider": "NCBI EFetch", "metadata_xml_sha256": hashlib.sha256(response.content).hexdigest(),
                       "metadata_xml_path": str(raw), "url": "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/"}
                row['metadata_parser_version'] = METADATA_PARSER_VERSION
                row['metadata_identifier_scope'] = 'direct_article_id_list_only'
                (cache / f"{pmid}.json").write_text(json.dumps(row, ensure_ascii=False) + "\n")
        absent = [i for i in ids if not (cache / f"{i}.json").exists()]
        if absent:
            raise ValueError(f"EFetch missing {len(absent)} requested records")
        return [json.loads((cache / f"{i}.json").read_text()) for i in sorted(ids)]
