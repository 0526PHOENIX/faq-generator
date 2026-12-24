"""Render every document section using the same reviewed sample grammar."""
from pathlib import Path
from records import record_path
from docx import Document
from common import read,write,sha,log,check_plan
from sample_layout import validate_profile,render_document,screenshot_alignment,header_alignment_matches
from editable_shapes import MODE,check_screenshot_height
from table_properties import has_table_properties, STYLE_VERSION

def generate(plan_path,annotated_path,profile_path,template_path,output):
    plan=check_plan(read(plan_path));annotations=read(annotated_path);profile=read(profile_path)
    validate_profile(profile);ids=[s['id'] for s in plan['steps']]
    template_receipt=read(Path(template_path).with_suffix('.json'))
    if (template_receipt.get('layout_version')!=2 or template_receipt.get('profile_sha256')!=sha(profile_path)
            or template_receipt.get('sample_sha256')!=sha(profile['sample']) or template_receipt.get('template_sha256')!=sha(template_path)):
        raise ValueError('Template must be rebuilt from this reviewed v2 sample specification')
    doc=Document(template_path)
    if not header_alignment_matches(doc,profile):
        raise ValueError('Template header alignment differs from the reviewed sample; rebuild the case template')
    if annotations.get('annotation_mode')!=MODE or [i['step_id'] for i in annotations['images']]!=ids:
        raise ValueError('Editable annotations must match the planned steps')
    for image in annotations['images']:check_screenshot_height(image['path'],profile)
    output=Path(output);receipt=record_path(output, '.manifest.json')
    expected=dict(annotation_mode=MODE,generator_version=5,layout_version=2,sample_sha256=sha(profile['sample']),
        plan_sha256=sha(plan_path),annotated_manifest_sha256=sha(annotated_path),template_sha256=sha(template_path),
        profile_sha256=sha(profile_path),step_ids=ids)
    if screenshot_alignment(profile)!='center':expected['screenshot_alignment']=screenshot_alignment(profile)
    if has_table_properties(profile):expected['table_style_version']=STYLE_VERSION
    if output.exists() and receipt.exists():
        saved=read(receipt)
        if all(saved.get(k)==v for k,v in expected.items()) and saved.get('output_sha256')==sha(output):
            log(output.parent/'events.jsonl','document_cache_hit',output=str(output));return output
    doc.core_properties.language=plan.get('output_language','en')
    assets,figures=render_document(doc,profile,plan,annotations)
    output.parent.mkdir(parents=True,exist_ok=True);doc.save(output)
    write(receipt,dict(**expected,figures=figures,layout_assets=assets,output_sha256=sha(output)))
    log(output.parent/'events.jsonl','document_complete',output=str(output),steps=len(ids))
    return output
