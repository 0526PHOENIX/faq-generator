"""Shared FAQ inputs: explicit CLI arguments override submission JSON."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import json
from pathlib import Path


"""
========================================================================================================================
Request Arguments
========================================================================================================================
"""
def add_request_arguments(parser):

    for name in ('question', 'solution', 'source', 'sample', 'case'):
        parser.add_argument('--' + name)
    parser.add_argument('--submission', help = 'UTF-8 JSON submission; explicit CLI inputs take priority')
    parser.add_argument('--language', help = 'Output language; default English regardless of question language')
    parser.add_argument('--output-dir', help='Deliverable folder, relative to the project root or absolute; default project root')
    records = parser.add_mutually_exclusive_group()
    records.add_argument('--keep-records', dest='keep_records', action='store_true', help='Retain operational records in workspace')
    records.add_argument('--no-keep-records', dest='keep_records', action='store_false', help='Discard operational records unless validation is enabled (default)')
    parser.set_defaults(keep_records=None)

    pdf = parser.add_mutually_exclusive_group()
    pdf.add_argument('--pdf', dest = 'pdf', action = 'store_true', help = 'Include DOCX-derived PDF (default)')
    pdf.add_argument('--no-pdf', dest = 'pdf', action = 'store_false', help = 'Request DOCX only')
    validation = parser.add_mutually_exclusive_group()
    validation.add_argument('--validate', dest = 'validation', action = 'store_true', help = 'Request quality validation and visual review')
    validation.add_argument('--no-validate', dest = 'validation', action = 'store_false', help = 'Generate only (default)')
    parser.set_defaults(pdf = None, validation = None)


"""
========================================================================================================================
Read and Merge Submission
========================================================================================================================
"""
def read_submission(args):

    data = json.loads(Path(args.submission).read_text(encoding = 'utf-8-sig')) if args.submission else {}
    if not isinstance(data, dict):
        raise ValueError('Submission must be a JSON object')

    # None Means Unspecified; Explicit False Must Override JSON
    for name in ('question', 'solution', 'source', 'sample', 'case', 'language', 'pdf', 'output_dir', 'keep_records'):
        value = getattr(args, name)
        if value is not None:
            data[name] = value
    if args.validation is not None:
        data['validate'] = args.validation

    for name in ('question', 'solution', 'source', 'sample', 'case', 'language', 'output_dir'):
        if data.get(name) is not None and not isinstance(data[name], str):
            raise ValueError(f'Submission {name} must be a string')
    for name in ('pdf', 'validate', 'keep_records'):
        if data.get(name) is not None and not isinstance(data[name], bool):
            raise ValueError(f'Submission {name} must be a boolean')
    return data
