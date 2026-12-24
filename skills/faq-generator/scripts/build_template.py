"""Build a case template only from the reviewed sample specification."""
import argparse
from pathlib import Path
from common import read,sha
from sample_layout import build_template,validate_profile,VERSION
from docx import Document
from sample_layout import header_alignment_matches

def ensure_template(profile_path,output):
    profile=read(profile_path);validate_profile(profile);output=Path(output)
    receipt=output.with_suffix('.json')
    if output.is_file() and receipt.is_file():
        saved=read(receipt)
        if (saved.get('layout_version')==VERSION and saved.get('template_sha256')==sha(output)
                and saved.get('profile_sha256')==sha(profile_path) and saved.get('sample_sha256')==sha(profile['sample'])):
            if header_alignment_matches(Document(output),profile):
                return output
        if saved.get('template_sha256')!=sha(output):
            raise ValueError('Case template was edited manually; preserve it and select a new output path before rebuilding')
    elif output.exists():
        raise ValueError('Unbound template: use a new case path and reviewed sample layout')
    return build_template(profile_path,output)

def build(profile_path,output):return build_template(profile_path,output)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('profile');cli.add_argument('output')
    args=cli.parse_args();print(build(args.profile,args.output))
