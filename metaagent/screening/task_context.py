"""Source-review-bound task questions and explicit eligibility context.

Only task definitions are consumed here, never candidate labels or estimates.
"""
from copy import deepcopy
from pathlib import Path
import hashlib
import json

import yaml

TASK_CONTEXT_FILE = Path(__file__).resolve().parents[2] / 'configs/benchmark_v0/screening_tasks.yaml'
DEFINITION_FIELDS = ('research_question', 'parameter_focus', 'parameter_exclude',
                     'disease', 'topic', 'endpoint_constraints')


def definition_hash(task):
    return hashlib.sha256(json.dumps({key: task.get(key) for key in DEFINITION_FIELDS},
                                    sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_task_contexts(path=None):
    resource = yaml.safe_load(Path(path or TASK_CONTEXT_FILE).read_text(encoding='utf-8'))
    if not isinstance(resource, dict) or not isinstance(resource.get('profiles'), dict):
        raise ValueError('Screening task context must contain a profiles mapping')
    return resource


def apply_task_context(config, task, *, path=None):
    """Apply curated wording only to the same profile and source review.

    Caller overrides for unrelated/custom tasks are preserved. The original
    benchmark task remains intact and its criteria are retained for provenance.
    """
    profile = str(task.get('profile') or config.get('profile_id') or '').upper()
    if path is None and (not profile or not task.get('source_review_pmid')):
        return deepcopy(config)
    try:
        resource = load_task_contexts(path)
    except FileNotFoundError:
        # Curated wording is optional; the caller's original task remains valid.
        # An explicitly supplied path must still resolve so typos are visible.
        if path is not None:
            raise
        return deepcopy(config)
    entry = resource['profiles'].get(profile)
    if not entry or str(task.get('source_review_pmid') or '') != entry['source_review_pmid']:
        return deepcopy(config)
    if definition_hash(task) != entry['source_definition_sha256']:
        # Metadata can continue to grow, but revised scientific definitions must
        # not be silently replaced by an older wording revision.
        return deepcopy(config)
    result = deepcopy(config)
    for field in ('research_question', 'disease_focus', 'disease_exclude',
                  'parameter_focus', 'parameter_exclude'):
        result[field] = entry[field]
    for field in ('parameter_category', 'parameter_notes'):
        if field in entry:
            result[field] = entry[field]
    result.setdefault('policies', {})['parameter_scoring_note'] = (
        'Eligibility criteria: ' + entry['eligibility'] + '\n'
        'Interpretation: ' + entry['interpretation'] + '\n'
        'At title/abstract screening, distinguish unmet criteria from unavailable details. '
        'Retain a concrete task-relevant contribution with unresolved details as P; '
        'confirmed violations of explicit criteria remain exclusions. '
        'Do not require contribution to one selected pooled estimate.'
    )
    result['task_context'] = {'version': resource['version'], 'profile': profile,
                              'source_review_pmid': entry['source_review_pmid'],
                              'source_research_question': task.get('research_question', '')}
    return result
