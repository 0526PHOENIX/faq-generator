"""Shared JSON, provenance and geometry contracts; paths are workspace-relative."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import hashlib
import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from operations import check_operation_inventory


"""
========================================================================================================================
Read JSON
========================================================================================================================
"""
def read(path):

    return json.loads(Path(path).read_text(encoding = 'utf-8-sig'))


"""
========================================================================================================================
Write JSON
========================================================================================================================
"""
def write(path, data):

    path = Path(path)
    path.parent.mkdir(parents = True, exist_ok = True)
    content = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.' + path.name + '.', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


"""
========================================================================================================================
File Hash
========================================================================================================================
"""
def sha(path):

    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_pdf(manifest, manifest_path):
    """Prefer the cache-owned snapshot; legacy manifests retain their bytes."""
    snapshot = Path(manifest_path).parent / 'source.pdf'
    path = snapshot if snapshot.is_file() else Path(manifest['source'])
    if sha(path) != manifest['source_sha256']:
        raise ValueError('Original source PDF changed; parse and ground the new source')
    return path


def source_manifest_sha(path, selected_ids):
    """Keep unrelated optional crops from invalidating an existing case.

    With no excluded crops this is the original file hash. Parser manifests
    use write()'s canonical JSON; removing added candidates reconstructs the
    original bytes and therefore preserves existing annotation receipts.
    """
    manifest = read(path)
    excluded = {item['id'] for item in manifest['images']
                if item.get('extraction') == 'agent_page_crop' and item['id'] not in selected_ids}
    if not excluded:
        return sha(path)
    manifest['images'] = [item for item in manifest['images'] if item['id'] not in excluded]
    for page in manifest['pages']:
        page['images'] = [image_id for image_id in page['images'] if image_id not in excluded]
    serialized = json.dumps(manifest, ensure_ascii=False, indent=2) + '\n'
    # write_text uses native line endings; retain the current manifest's style
    # so an added optional crop does not change older Windows receipts either.
    if b'\r\n' in Path(path).read_bytes():
        serialized = serialized.replace('\n', '\r\n')
    encoded = serialized.encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


"""
========================================================================================================================
Event Log
========================================================================================================================
"""
def log(path, stage, **details):

    from records import log_path
    path = log_path(path)
    if path is None:
        return
    path.parent.mkdir(parents = True, exist_ok = True)
    with path.open('a', encoding = 'utf-8') as stream:
        stream.write(json.dumps(dict(time = datetime.now(timezone.utc).isoformat(), stage = stage, **details), ensure_ascii = False) + '\n')


"""
========================================================================================================================
Check Bounding Box
========================================================================================================================
"""
def bbox(values):

    if not isinstance(values, list) or len(values) != 4:
        raise ValueError('Bounding box requires four normalized XYXY numbers')
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in values):
        raise ValueError('Bounding box must contain finite numbers')
    x0, y0, x1, y1 = values
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError('Bounding box must satisfy 0 <= min < max <= 1')
    return values


"""
========================================================================================================================
Check Operation Plan
========================================================================================================================
"""
def check_plan(plan):

    if not isinstance(plan, dict):
        raise ValueError('Plan must be an object')
    if not isinstance(plan.get('question'), str) or not plan['question'].strip() or not isinstance(plan.get('steps'), list) or not plan['steps']:
        raise ValueError('Question and steps are required')
    ids = set()
    for step in plan['steps']:
        if not isinstance(step, dict) or not isinstance(step.get('id'), str) or not step['id'].strip() or step['id'] in ids:
            raise ValueError('Step IDs must be unique and nonempty')
        ids.add(step['id'])
        for key in ('instruction', 'target_ui_element', 'search_query', 'solution_evidence'):
            if not isinstance(step.get(key), str) or not step[key].strip():
                raise ValueError(f'Missing {key} in {step["id"]}')
        if step.get('action_type') not in ('Click', 'Select', 'Input', 'Navigate', 'Observe'):
            raise ValueError('Unknown action_type')
        substeps = step.get('substeps', [])
        if not isinstance(substeps, list):
            raise ValueError('substeps must be a list')
        child_ids = set()
        for substep in substeps:
            if (not isinstance(substep, dict) or not isinstance(substep.get('id'), str)
                    or not substep['id'].strip() or substep['id'] in child_ids):
                raise ValueError('Substep IDs must be unique and nonempty within each step')
            child_ids.add(substep['id'])
            if not isinstance(substep.get('instruction'), str) or not substep['instruction'].strip():
                raise ValueError('Substep instruction is required')
            if not isinstance(substep.get('solution_evidence'), str) or not substep['solution_evidence'].strip():
                raise ValueError('Substep solution_evidence is required')
    return plan


def check_generation_inputs(config, config_path=None):
    """Cheap production invariants, independent of optional visual/content QA."""
    plan = check_plan(read(config['plan']))
    for key in ('solution', 'solution_sha256', 'description', 'summary', 'reference'):
        if not isinstance(plan.get(key), str) or not plan[key].strip():
            raise ValueError(f'Plan {key} must be a nonempty string')
    metadata = plan.get('metadata')
    if not isinstance(metadata, dict):
        raise ValueError('Plan metadata must be an object')
    for key in ('update_date', 'visibility', 'product', 'document_number', 'audience', 'software', 'author', 'reviewer', 'contact'):
        if not isinstance(metadata.get(key), str) or not metadata[key].strip():
            raise ValueError(f'Metadata {key} must be a nonempty string; explicitly mark unknown values')
    keywords = metadata.get('keywords')
    if not isinstance(keywords, list) or not keywords or any(not isinstance(v, str) or not v.strip() for v in keywords):
        raise ValueError('Metadata keywords must be a nonempty list of strings')
    for step in plan['steps']:
        if not isinstance(step.get('screenshot_note'), str) or not step['screenshot_note'].strip():
            raise ValueError('Step screenshot_note must be a nonempty string')
    for requested, planned in (('source_question', 'source_question'), ('output_language', 'output_language')):
        if requested in config and plan.get(planned) != config[requested]:
            raise ValueError(f'Plan {planned} differs from the case request')

    # New configs bind the original request explicitly. Older saved cases can
    # still use the sibling request, or their recorded plan hash if none exists.
    request_path = config.get('request')
    if request_path is None:
        sibling = Path(config_path or config['plan']).with_name('request.json')
        if sibling.is_file():
            request_path = sibling
    request = read(request_path) if request_path is not None else None
    if request_path is not None and not isinstance(request, dict):
        raise ValueError('Original request must be a JSON object')
    if request is not None:
        for key in ('source', 'solution'):
            actual = config['source'] if key == 'source' else plan['solution']
            if Path(actual).resolve() != Path(request[key]).resolve():
                raise ValueError(f'{key.capitalize()} path differs from the original request')
            if sha(actual) != request[key + '_sha256']:
                raise ValueError(f'{key.capitalize()} attachment changed from the original request')
        if plan.get('source_question') != request['question'] or plan.get('output_language') != request['output_language']:
            raise ValueError('Plan question/language differs from the original request')
    if config.get('solution') and Path(plan['solution']).resolve() != Path(config['solution']).resolve():
        raise ValueError('Solution path differs from the case request')
    solution_hash = sha(plan['solution'])
    if solution_hash != plan['solution_sha256'] or (config.get('solution_sha256') and solution_hash != config['solution_sha256']):
        raise ValueError('Solution attachment changed')
    solution = Path(plan['solution']).read_text(encoding='utf-8-sig')
    if not solution.strip():
        raise ValueError('Solution must be nonempty')
    for step in plan['steps']:
        for action in [step, *step.get('substeps', [])]:
            if action['solution_evidence'] not in solution:
                raise ValueError(f'Solution evidence missing: {action["id"]}')
    # New requests require the independent atomic-operation inventory before
    # changing template/annotation/output artifacts. Legacy generation stays
    # available, but final QA requires this inventory for every case.
    versions = (config.get('operation_contract_version'), (request or {}).get('operation_contract_version'))
    if any(value is not None and (type(value) is not int or value != 1) for value in versions):
        raise ValueError('Unsupported operation contract version')
    if 1 in versions:
        check_operation_inventory(plan)
    return plan


"""
========================================================================================================================
Check Step Sequence
========================================================================================================================
"""
def check_sample_request(config, config_path=None):
    """Bind the reviewed sample in both generation and standalone QA."""
    request_path=config.get('request')
    if request_path is None:
        sibling=Path(config_path or config['plan']).with_name('request.json')
        if sibling.is_file():request_path=sibling
    if request_path is None:return
    request=read(request_path)
    if not isinstance(request,dict):raise ValueError('Original request must be a JSON object')
    if 'sample' not in request and 'sample_sha256' not in request:return
    if not isinstance(request.get('sample'),str) or not isinstance(request.get('sample_sha256'),str):
        raise ValueError('Original request must record both sample path and hash')
    profile=read(config['profile'])
    if (Path(profile['sample']).resolve()!=Path(request['sample']).resolve()
            or sha(profile['sample'])!=request['sample_sha256']):
        raise ValueError('Layout sample differs from the original request')


def check_sequences(entry, step=None):
    """Number only explicitly declared substeps, restarting at one in each step.

    Historical main-step sequence fields are ignored for simple steps. A declared
    substep must be identified by substep_id so stale main-step numbers cannot
    accidentally become substep numbers.
    """
    substeps = (step or {}).get('substeps', [])
    if len(substeps) < 2:
        return False
    ordered = [substep['id'] for substep in substeps]
    seen = set()
    for box in entry['boxes']:
        substep_id = box.get('substep_id')
        if substep_id is None:
            continue
        if substep_id not in ordered:
            raise ValueError('Box substep_id is not declared in this step')
        sequence = box.get('sequence')
        expected = ordered.index(substep_id) + 1
        if sequence is not None and (isinstance(sequence, bool) or not isinstance(sequence, int) or sequence != expected):
            raise ValueError('Sequence must match the substep order')
        seen.add(substep_id)
    if seen != set(ordered):
        raise ValueError('Each ordered substep requires a grounded box')
    return True


def annotation_boxes(entry, step=None):
    """Normalize model geometry into the sole supported annotation numbering rule."""
    numbered = check_sequences(entry, step)
    substeps = (step or {}).get('substeps', [])
    ordered = [substep['id'] for substep in substeps]
    boxes = []
    for original in entry['boxes']:
        box = {key: value for key, value in original.items()
               if key not in ('sequence', 'target_step_id', 'label_position')}
        if numbered and original.get('substep_id') is not None:
            box['sequence'] = ordered.index(original['substep_id']) + 1
            if 'label_position' in original:
                box['label_position'] = original['label_position']
        boxes.append(box)
    return boxes
