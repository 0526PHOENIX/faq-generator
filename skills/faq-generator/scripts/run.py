"""Prepare/cache inputs or replay deterministic stages after agent decisions."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import argparse
import subprocess
from pathlib import Path
from uuid import uuid4
from common import read, write, sha, log, check_generation_inputs, check_sample_request
from parse_source import parse
from build_template import ensure_template
from annotate import annotate
from generate_document import generate
from validate import validate
from export_document import export
from records import recording, case_record_paths


def adopt_legacy_receipts(config, paths):
    """Copy current receipts to the shared route; leave historical files intact."""
    for key, artifact, hash_key in (('document_receipt', 'document', 'output_sha256'),
                                     ('export_receipt', 'pdf', 'pdf_sha256')):
        if not config.get(artifact):
            continue
        target = Path(paths[key])
        if target.exists():
            continue
        suffix = '.manifest.json' if artifact == 'document' else '.export.json'
        legacy = Path(config.get(key) or Path(config[artifact]).with_suffix(suffix))
        if legacy.resolve() == target.resolve():
            continue
        try:
            receipt = read(legacy)
            if not isinstance(receipt, dict) or receipt.get(hash_key) != sha(config[artifact]):
                continue
            if artifact == 'pdf' and (receipt.get('document_sha256') != sha(config['document'])
                                     or Path(receipt.get('pdf', '')).resolve() != Path(config['pdf']).resolve()):
                continue
            write(target, receipt)
        except (OSError, ValueError, TypeError):
            # The normal generator/exporter will rebuild an absent or stale receipt.
            continue


"""
========================================================================================================================
Main Process
========================================================================================================================
"""
def run(config_path, prepare_only = False, validate_output = None, keep_records = None, rebuild_source_cache = False, finalize = False):

    if finalize and (prepare_only or rebuild_source_cache or validate_output is False):
        raise ValueError('--finalize cannot be combined with preparation, source recovery or --no-validate')
    if rebuild_source_cache and not prepare_only:
        raise ValueError('--rebuild-source-cache requires --prepare-only; inspect fresh source candidates and annotations before building')

    config = read(config_path)
    validation = config.get('validate', False) if validate_output is None else validate_output
    keep = config.get('keep_records', False) if keep_records is None else keep_records
    if not isinstance(validation, bool) or not isinstance(keep, bool):
        raise ValueError('Validation and record retention preferences must be booleans')
    # Finalization is an explicit validation request and must retain its evidence.
    validation = validation or finalize
    keep = validation or keep
    paths = case_record_paths(config, config_path)
    adopt_legacy_receipts(config, paths)
    config.update(paths)
    directory = Path(paths['records_dir'])
    # Persist CLI overrides so standalone validation uses the same record paths.
    config['validate'] = validation
    if keep_records is not None:
        config['keep_records'] = keep_records
    write(config_path, config)
    with recording(directory, keep, (paths['document_receipt'], paths['export_receipt'])):
        if finalize:
            result = finalize_review(config, config_path)
        else:
            result = _run(config_path, prepare_only, validation, rebuild_source_cache)
    result['records_retained'] = keep
    print(result)
    return result



def finalize_review(config, config_path):
    """Validate the reviewed artifacts without parsing, generating or exporting."""
    log(config['log'], 'final_validation_started', config = str(config_path))
    report = validate(config, config_path)
    report['phase'] = 'final_validation'
    if report['status'] != 'passed':
        # A non-passing check is a continuation point for the active Agent,
        # not permission to end a requested quality workflow with findings.
        report['continuation_required'] = True
        report['next_action'] = (
            'Continue this quality workflow: inspect errors/pending and repair supported '
            'content, layout or evidence issues. If artifacts change, regenerate, Word-export, '
            'inspect every page and write a fresh review before finalizing again. If only '
            'review is missing, complete inspection/review without unnecessary regeneration. '
            'Stop only for a concrete external/unsupported blocker or an explicit user stop; '
            'mechanical errors=[] does not clear pending visual gates.'
        )
    write(config['validation_output'], report)
    log(config['log'], 'final_validation_complete', status = report['status'])
    return report


def _run(config_path, prepare_only = False, validate_output = None, rebuild_source_cache = False):

    config = read(config_path)
    validate_output = config.get('validate', False) if validate_output is None else validate_output
    if not isinstance(validate_output, bool):
        raise ValueError('Validation preference must be a boolean')
    log(config['log'], 'run_started', config = str(config_path))
    try:
        # Parse and Cache Source
        parsed_output = (Path('workspace/parsed_source-recovered') / uuid4().hex
                         if rebuild_source_cache else config['parsed_output'])
        manifest = parse(config['source'], parsed_output)
        if rebuild_source_cache:
            config['source_cache_recovery'] = dict(previous_parsed_output=config['parsed_output'],
                previous_manifest=config.get('manifest'), next_action='Inspect source candidates and regenerate annotations/source previews before building')
            config['parsed_output'] = Path(parsed_output).as_posix()
            config['manifest'] = manifest.as_posix()
            write(config_path, config)
        if config.get('manifest') and Path(config['manifest']).resolve() != manifest.resolve():
            raise ValueError('Source hash changed; the agent must redo retrieval and grounding')
        if not config.get('manifest'):
            config['manifest'] = manifest.as_posix()
            write(config_path, config)
        if prepare_only:
            result = dict(status = 'prepared', manifest = config['manifest'], config = str(config_path))
            log(config['log'], 'case_prepared', **result)
            return result

        # Build Template and Annotations
        check_generation_inputs(config, config_path)
        profile=read(config['profile'])
        from sample_layout import validate_profile
        validate_profile(profile)
        check_sample_request(config,config_path)
        ensure_template(config['profile'], config['template'])
        annotations = annotate(config['manifest'], config['grounding'], config['profile'], Path(config['annotations']).parent, config['plan'])
        if Path(config['annotations']).resolve() != annotations.resolve():
            raise ValueError('Annotation manifest path mismatch')

        # Generate Document
        generate(config['plan'], config['annotations'], config['profile'], config['template'], config['document'])

        # Export Required PDF
        export_issue = None
        if config.get('pdf_required', False):
            try:
                export(config['document'], config['pdf'])
                log(config['log'], 'pdf_export_complete', document = config['document'], pdf = config['pdf'])
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                export_issue = str(error)
                log(config['log'], 'pdf_export_failed', error = export_issue)

        # Review Comes Before Final Validation
        report = dict(status = 'generated', document = config['document'],
                      pdf = config.get('pdf') if config.get('pdf_required', False) else None,
                      validation = 'awaiting_review' if validate_output else 'not_requested',
                      phase = 'generation', errors = [], pending = [])
        if validate_output:
            report['next_action'] = 'Inspect every Word-exported PDF page, write the current review, then run run.py CONFIG --finalize'
        if export_issue:
            report['status'] = 'failed'
            report['errors'].append('Required DOCX-to-PDF export failed: ' + export_issue)
            if validate_output:
                report['validation'] = 'blocked'
                report['next_action'] = 'Resolve the required Word PDF export before reviewing'
        if validate_output:
            # Replace any old pass with this generation-stage result. Only
            # explicit finalization may write a new quality-validation result.
            write(config['validation_output'], report)
        log(config['log'], 'run_complete', status = report['status'])
        return report
    except Exception as error:
        log(config['log'], 'run_failed', error = str(error))
        raise


"""
========================================================================================================================
Main Function
========================================================================================================================
"""
if __name__ == '__main__':

    cli = argparse.ArgumentParser(description = __doc__)
    cli.add_argument('config')
    cli.add_argument('--prepare-only', action = 'store_true', help = 'Parse/cache the source file and fill manifest; no plan or grounding required')
    cli.add_argument('--finalize', action = 'store_true', help = 'Validate recorded review and current artifacts without generation or Word export')
    cli.add_argument('--rebuild-source-cache', action='store_true', help='With --prepare-only, parse into a fresh workspace cache while preserving the old one')
    validation = cli.add_mutually_exclusive_group()
    validation.add_argument('--validate', dest = 'validation', action = 'store_true', help = 'Enable review workflow and retain records; finalize after recording review')
    validation.add_argument('--no-validate', dest = 'validation', action = 'store_false', help = 'Generate only; skip quality validation')
    retention = cli.add_mutually_exclusive_group()
    retention.add_argument('--keep-records', dest='keep_records', action='store_true')
    retention.add_argument('--no-keep-records', dest='keep_records', action='store_false')
    cli.set_defaults(keep_records=None)
    cli.set_defaults(validation = None)
    args = cli.parse_args()
    result = run(args.config, args.prepare_only, args.validation, args.keep_records, args.rebuild_source_cache, args.finalize)
    raise SystemExit(0 if result['status'] in ('generated', 'passed', 'prepared') else 2)
