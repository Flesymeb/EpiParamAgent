"""Explicit, bounded multi-source search and OA PDF retrieval."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import click
import requests

from metaagent.config import load_runtime_env
from tools.literature.sources import doi_norm, now, search, unpaywall

SOURCES = ('pubmed','europepmc','medrxiv','biorxiv','openalex','crossref')


def merge(records):
    """Merge only shared DOI or PMID without contradictory identifiers."""
    result=[]
    for row in records:
        row=dict(row); row['doi']=doi_norm(row.get('doi')); row['pmid']=str(row.get('pmid') or '').strip()
        row['sources']=[row.pop('source')]; row['source_records']=[{'source':row['sources'][0],'source_id':row.pop('source_id','')}]
        found=[]
        for i, other in enumerate(result):
            same=(row['doi'] and row['doi']==other.get('doi')) or (row['pmid'] and row['pmid']==other.get('pmid'))
            conflict=any(row.get(k) and other.get(k) and row[k]!=other[k] for k in ('doi','pmid'))
            if same and not conflict:found.append(i)
        # Ambiguous links must remain separate for review.
        if len(found)!=1:
            result.append(row);continue
        target=result[found[0]]
        for k,v in row.items():
            if k not in {'sources','source_records'} and not target.get(k) and v:target[k]=v
        target['sources']=list(dict.fromkeys(target['sources']+row['sources']))
        target['source_records'].extend(row['source_records'])
    for row in result:
        row['source'] = ','.join(row['sources'])
        # Make ambiguous records independently addressable by the workflow.
        row['record_id']='source:'+hashlib.sha256(json.dumps(row['source_records'],sort_keys=True).encode()).hexdigest()[:20]
    return result


@click.group()
def literature():
    """Search multiple literature sources and find open PDFs."""


@literature.command('search')
@click.option('--source','sources',multiple=True,type=click.Choice(SOURCES),required=True,help='Repeat for each source. Query syntax differs by source.')
@click.option('--query',required=True,help='Native query for the selected source(s).')
@click.option('--limit',type=click.IntRange(1,1000),default=100,show_default=True,help='Maximum records per source; results may be incomplete.')
@click.option('--out',type=click.Path(path_type=Path,file_okay=False),required=True,help='New output directory.')
def search_command(sources,query,limit,out):
    """Search a bounded subset and write source exports, merged JSONL and manifest."""
    load_runtime_env(); sources=list(dict.fromkeys(sources))
    if out.exists() and any(out.iterdir()): raise click.ClickException('Output directory must be empty')
    out.mkdir(parents=True,exist_ok=True); all_rows=[]; stats=[]
    for source in sources:
        try:
            rows,total,actual=search(source,query,limit)
            for row in rows:row['source']=source
            (out/(source+'.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
            all_rows.extend(rows)
            stats.append({'source':source,'query':actual,'total_matches':total,'retrieved':len(rows),'limit':limit,'complete':False,'reported_count_reached':total is not None and len(rows)>=total,'completion_note':'Count equality is not independently validated; bounded export is not certified complete.','status':'success'})
        except Exception as exc:
            stats.append({'source':source,'query':query,'status':'failed','error_type':type(exc).__name__})
    rows=merge(all_rows)
    (out/'records.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    manifest={'created_at':now(),'query_input':query,'source_results':stats,'records_before_merge':len(all_rows),'records_after_merge':len(rows),'merge_policy':'exact DOI or PMID with no conflicting IDs; possible duplicates and preprint/published versions require review','query_note':'Queries are source-specific. Results are bounded and not a claim of exhaustive systematic retrieval.'}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    click.echo(json.dumps(manifest,ensure_ascii=False))
    if any(s['status']=='failed' for s in stats):raise click.exceptions.Exit(1)


@literature.command('pdf')
@click.option('--doi',required=True,help='DOI of the target article.')
@click.option('--out',type=click.Path(path_type=Path,dir_okay=False),required=True,help='New PDF file path.')
def pdf_command(doi,out):
    """Find and download an OA PDF using Unpaywall; write provenance alongside it."""
    load_runtime_env()
    if out.exists() or out.with_suffix(out.suffix+'.json').exists():raise click.ClickException('Output PDF or provenance already exists')
    try:data=unpaywall(doi,os.getenv('UNPAYWALL_EMAIL') or os.getenv('NCBI_EMAIL',''))
    except Exception as exc:raise click.ClickException(f'Unpaywall lookup failed: {type(exc).__name__}') from exc
    locations=data.get('oa_locations') or []; errors=[]
    for loc in locations:
        url=loc.get('url_for_pdf') or ''
        if urlsplit(url).scheme not in ('http','https'):continue
        try:
            with requests.get(url,timeout=40,stream=True,headers={'User-Agent':'MetaAgent-Epi/0.3'}) as response:
                response.raise_for_status(); content=bytearray()
                for chunk in response.iter_content(65536):
                    content.extend(chunk)
                    if len(content)>50*1024*1024:raise ValueError('PDF exceeds 50 MiB')
                if not content.startswith(b'%PDF-'):raise ValueError('Response is not a PDF')
            out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(content)
            info={'doi':doi_norm(doi),'source':'unpaywall','url':url,'resolved_url':response.url,'license':loc.get('license'),'version':loc.get('version'),'retrieved_at':now(),'sha256':hashlib.sha256(content).hexdigest(),'bytes':len(content)}
            out.with_suffix(out.suffix+'.json').write_text(json.dumps(info,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            click.echo(json.dumps(info,ensure_ascii=False));return
        except (requests.RequestException,ValueError) as exc:errors.append(type(exc).__name__)
    raise click.ClickException('No downloadable OA PDF found' + (f' ({len(errors)} attempted)' if errors else ''))
