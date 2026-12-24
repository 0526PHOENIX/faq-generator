"""Generate only from reviewed sample layouts; no fixed-template fallback."""
import argparse
from annotation_legend import annotation_legend  # Preserve the existing import API.
from generate_sample_document import generate

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for flag in ('plan','annotations','profile','template','output'):cli.add_argument('--'+flag,required=True)
    from records import record_path
    a=cli.parse_args()
    result=generate(a.plan,a.annotations,a.profile,a.template,a.output)
    print(dict(document=str(result),document_receipt=str(record_path(result,'.manifest.json'))))
