"""Internal Skill helper: prepare an isolated case in the current workspace; never launch a model."""
import argparse
from pathlib import Path
import re
import shutil
import sys
from datetime import datetime
from uuid import uuid4
from common import read, write, sha, log
from bootstrap import require_platform
from arguments import add_request_arguments, read_submission
from records import case_record_paths, recording

SKILL_ROOT = Path(__file__).resolve().parents[1]


def output_stem(root, output, case):
    """Isolate damaged historical requests without risking an output overwrite."""
    reserved = set()
    warnings = []
    for previous in (root / 'workspace/runs').glob('*/request.json'):
        try:
            data = read(previous)
            if not isinstance(data, dict) or not isinstance(data.get('document'), str) or not data['document'].strip():
                raise ValueError('Expected an object with a nonempty document path')
            reserved.add((root / data['document']).resolve())
        except (OSError, ValueError, TypeError) as error:
            warnings.append(f'Cannot read output reservation from {previous}: {error}')
    # Unknown reservations get a fresh name rather than claiming the common FAQ name.
    stem = f'FAQ-{case}-{uuid4().hex[:8]}' if warnings else 'FAQ'
    def occupied(name):
        return ((output / f'{name}.docx').resolve() in reserved
                or any((output / f'{name}{suffix}').exists() for suffix in ('.docx', '.pdf')))
    if occupied(stem):
        stem = f'FAQ-{case}'
    if occupied(stem):
        raise ValueError('Output files already exist; choose another case ID or output directory')
    return stem, warnings

def resolve_file(value, root, allowed = None):

    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    if not path.is_file():
        raise ValueError(f'Input file not found: {path}')
    if allowed and path.suffix.lower() not in allowed:
        raise ValueError(f'Unsupported input format {path.suffix}; expected {sorted(allowed)}')
    return path


"""
========================================================================================================================
Import Input File
========================================================================================================================
"""
def import_file(path, root, run_dir, role):
    """Keep workspace inputs in place; snapshot external inputs inside the case."""

    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        dest = run_dir / 'inputs' / (role + path.suffix.lower())
        dest.parent.mkdir(parents = True, exist_ok = True)
        shutil.copyfile(path, dest)
        return dest.relative_to(root).as_posix()


"""
========================================================================================================================
Prepare FAQ Request
========================================================================================================================
"""
def prepare(question, solution, source = None, sample = None, case = None, pdf = None, root = None, language = None, validation = None, skill_root = None, output_dir = None, keep_records = None):

    require_platform()
    root = Path(root or Path.cwd()).resolve()
    skill_root = Path(skill_root or SKILL_ROOT).resolve()
    if root == skill_root or root.is_relative_to(skill_root):
        raise ValueError('Choose a workspace outside the installed Skill')
    if not isinstance(question, str):
        raise ValueError('A nonempty question is required')
    question = question.strip()
    if not question:
        raise ValueError('A nonempty question is required')

    # Output Defaults
    defaults = read(skill_root / 'defaults.json')
    output_language = language if language is not None else defaults.get('output_language', 'en')
    if not isinstance(output_language, str) or not output_language.strip():
        raise ValueError('Output language must be a nonempty language name or tag')
    output_language = output_language.strip()
    if output_language.casefold() in ('en', 'english', '英文', '英語'):
        output_language = 'en'
    pdf_required = defaults.get('pdf', True) if pdf is None else pdf
    if not isinstance(pdf_required, bool):
        raise ValueError('PDF preference must be a boolean')
    validation = defaults.get('validate', False) if validation is None else validation
    if not isinstance(validation, bool):
        raise ValueError('Validation preference must be a boolean')
    keep_records = defaults.get('keep_records', False) if keep_records is None else keep_records
    if not isinstance(keep_records, bool):
        raise ValueError('Record retention preference must be a boolean')
    retain_records = validation or keep_records
    if output_dir is not None and (not isinstance(output_dir, str) or not output_dir.strip()):
        raise ValueError('Output directory must be a nonempty path')
    output = Path(output_dir or '.').expanduser()
    output = (root / output).resolve()
    if output == skill_root or output.is_relative_to(skill_root):
        raise ValueError('Choose an output directory outside the installed Skill')
    if output.exists() and not output.is_dir():
        raise ValueError('Output directory is not a folder')

    # Input Files
    source_path = resolve_file(source if source is not None else skill_root / defaults['source'], root, {'.pdf'})
    sample_path = resolve_file(sample if sample is not None else skill_root / defaults['sample'], root, {'.pdf'})
    solution_path = resolve_file(solution, root, {'.txt', '.md'})
    if not solution_path.read_text(encoding = 'utf-8-sig').strip():
        raise ValueError('Solution must be a nonempty UTF-8 text file')

    # Case ID and Output Paths
    case = case or datetime.now().strftime('faq-%Y%m%d-%H%M%S-') + uuid4().hex[:6]
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', case) or case.upper() in {'CON', 'PRN', 'AUX', 'NUL', *[f'COM{i}' for i in range(1, 10)], *[f'LPT{i}' for i in range(1, 10)]}:
        raise ValueError('Case ID: 1-80 ASCII letters/numbers/hyphens/underscores; no Windows reserved names')
    run_dir = root / 'workspace/runs' / case
    if run_dir.exists():
        raise ValueError(f'Case already exists: {case}. Choose another ID to preserve previous work.')
    stem, warnings = output_stem(root, output, case)
    for warning in warnings:
        print('WARNING: ' + warning, file=sys.stderr)
    def output_path(suffix):
        path = output / (stem + suffix)
        return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
    output_setting = output.relative_to(root).as_posix() if output.is_relative_to(root) else output.as_posix()

    # Reject a damaged cache before creating an otherwise unusable case.
    from sample_layout import load_cached_profile, VERSION
    cache_root=root/'workspace/layout_specs'
    cached=cache_root/sha(sample_path)/f'layout-v{VERSION}.json'
    reviewed_profile=load_cached_profile(sample_path,cache_root) if cached.is_file() else None

    # Validate all user input before creating a case.
    run_dir.mkdir(parents = True)
    output.mkdir(parents = True, exist_ok = True)
    source_rel = import_file(source_path, root, run_dir, 'source')
    sample_rel = import_file(sample_path, root, run_dir, 'sample')
    # Installed assets may be beneath the workspace (project-scoped installs).
    # Snapshot them as well, so updates/removal of the Skill cannot change cases.
    for role, path in (('source', source_path), ('sample', sample_path)):
        if path.is_relative_to(skill_root):
            dest = run_dir / 'inputs' / (role + path.suffix.lower())
            dest.parent.mkdir(parents=True, exist_ok=True)
            if path != dest:
                shutil.copyfile(path, dest)
            if role == 'source':
                source_rel = dest.relative_to(root).as_posix()
            else:
                sample_rel = dest.relative_to(root).as_posix()

    # Always snapshot the solution: it is commonly edited for the next request.
    solution_copy = run_dir / 'inputs/solution.txt'
    solution_copy.parent.mkdir(parents = True, exist_ok = True)
    solution_copy.write_text(solution_path.read_text(encoding = 'utf-8-sig'), encoding = 'utf-8')

    # Every PDF uses reviewed layout specifications, including the bundled one.

    # Request Metadata
    request = dict(
        schema_version         = 1,
        case_id                = case,
        operation_contract_version = 1,
        question               = question,
        output_language        = output_language,
        source                 = source_rel,
        sample                 = sample_rel,
        solution               = solution_copy.relative_to(root).as_posix(),
        source_sha256          = sha(source_path),
        sample_sha256          = sha(sample_path),
        solution_sha256        = sha(solution_copy),
        source_defaulted       = source is None,
        sample_defaulted       = sample is None,
        profile                = f'workspace/runs/{case}/template/profile.json',
        template               = f'workspace/runs/{case}/template/template.docx',
        workspace              = f'workspace/runs/{case}',
        parsed_output          = 'workspace/parsed_source',
        output_dir             = output_setting,
        document               = output_path('.docx'),
        keep_records           = keep_records,
        retain_records         = retain_records,
        preparation_warnings   = warnings,
        pdf_requested          = pdf_required,
        validate               = validation,
        python_executable      = sys.executable,
        config                 = f'workspace/runs/{case}/run-config.json',
    )
    path = run_dir / 'request.json'
    request['layout_cache_status']='hit' if reviewed_profile is not None else 'miss'
    if reviewed_profile is not None:
        # Bind to the request's case snapshot, not the installed Skill asset.
        reviewed_profile['sample']=(root/sample_rel).resolve().as_posix()
        write(root/request['profile'],reviewed_profile)
        request['layout_cache']=cached.relative_to(root).as_posix()
    write(path, request)
    workspace = request['workspace']

    # Pipeline Configuration
    config = dict(
        request           = path.relative_to(root).as_posix(),
        operation_contract_version = 1,
        solution          = request['solution'],
        solution_sha256   = request['solution_sha256'],
        source            = source_rel,
        parsed_output     = request['parsed_output'],
        manifest          = None,
        plan              = f'{workspace}/plan.json',
        grounding         = f'{workspace}/grounding.json',
        profile           = request['profile'],
        template          = request['template'],
        annotations       = f'{workspace}/annotated_images/manifest.json',
        document          = request['document'],
        source_question   = question,
        output_language   = output_language,
        pdf_required      = pdf_required,
        validate          = validation,
        keep_records      = keep_records,
        records_dir       = f'{workspace}/records',
        pdf               = output_path('.pdf'),
        review            = f'{workspace}/review.json',
        validation_output = f'{workspace}/validation.json',
        log               = f'{workspace}/records/events.jsonl',
    )
    config.update(case_record_paths(config, root / request['config'], root=root))
    write(root / request['config'], config)

    if retain_records:
        with recording(run_dir / 'records', True):
            log(run_dir / 'records/events.jsonl', 'request_prepared', request = path.relative_to(root).as_posix())
    return path



def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_request_arguments(parser)
    args = parser.parse_args(argv)
    try:
        data = read_submission(args)
        path = prepare(data.get('question'), data.get('solution'), data.get('source'),
                       data.get('sample'), data.get('case'), data.get('pdf'),
                       language=data.get('language'), validation=data.get('validate'),
                       output_dir=data.get('output_dir'), keep_records=data.get('keep_records'))
        print(path)
        return 0
    except (ValueError, TypeError, OSError, UnicodeError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
