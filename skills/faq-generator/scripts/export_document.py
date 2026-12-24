"""Export the actual DOCX through Microsoft Word on Windows or macOS, with a receipt."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from common import read, write, sha

WORD_RENDERERS = ('Microsoft Word ExportAsFixedFormat', 'Microsoft Word SaveAs PDF')


"""
========================================================================================================================
Match PDF Export Receipt
========================================================================================================================
"""
def _matches_export(document, pdf, data):

    if (not isinstance(data,dict) or any(not isinstance(data.get(k),str) or not data[k].strip()
            for k in ('document_sha256','pdf_sha256','pdf','renderer'))):
        raise ValueError('Export receipt requires an object with document/PDF hashes, PDF path and renderer')
    return (
        data.get('document_sha256') == sha(document)
        and data.get('pdf_sha256') == sha(pdf)
        and Path(data.get('pdf', '')).resolve() == pdf.resolve()
        and data.get('renderer') in WORD_RENDERERS
    )


"""
========================================================================================================================
Check PDF Export Receipt
========================================================================================================================
"""
def verify_export(document, pdf, receipt):
    """Check the delivered PDF's receipt binds it to the current DOCX."""

    document, pdf, receipt = Path(document), Path(pdf), Path(receipt)
    if not pdf.is_file():
        return ['Required PDF is missing']
    if not receipt.is_file():
        return ['Required DOCX-to-PDF export receipt is missing']
    try:
        data = read(receipt)
        if not _matches_export(document, pdf, data):
            return ['Delivered PDF export receipt is stale or points to a different file']
    except (OSError, ValueError, TypeError) as error:
        return ['Invalid PDF export receipt: ' + str(error)]
    return []


"""
========================================================================================================================
Export Document to PDF
========================================================================================================================
"""
def export(document, output):

    if sys.platform not in ('win32', 'darwin'):
        raise ValueError('Only Windows and macOS are supported')
    document, output = Path(document).resolve(), Path(output).resolve()
    if not document.is_file() or document.suffix.lower() != '.docx' or output.suffix.lower() != '.pdf':
        raise ValueError('Expected an existing .docx input and a .pdf output')

    # Reuse Current Word Export
    from records import record_path
    receipt = record_path(output, '.export.json')
    if output.is_file() and receipt.is_file():
        try:
            if _matches_export(document, output, read(receipt)):
                return output
        except (OSError, ValueError, TypeError) as error:
            raise ValueError('Invalid existing export receipt; preserve the PDF and export to a new output path: '+str(error)) from error
    output.parent.mkdir(parents = True, exist_ok = True)

    # Stage Export Before Replacing the Delivered PDF
    with tempfile.TemporaryDirectory(prefix = 'faq-word-', dir = output.parent) as folder:
        folder = Path(folder)
        rendered = folder / output.name
        if sys.platform == 'win32':
            script = Path(__file__).with_name('export_pdf.ps1')
            command = ['powershell.exe', '-NoProfile', '-File', str(script),
                       '-Document', str(document), '-Output', str(rendered)]
            renderer_name = WORD_RENDERERS[0]
        else:
            # A Copy Prevents Reusing or Closing a Document Already Open in Word
            snapshot = folder / f'{folder.name}.docx'
            shutil.copyfile(document, snapshot)
            script = Path(__file__).with_name('export_pdf.js')
            command = ['/usr/bin/osascript', '-l', 'JavaScript', str(script), str(snapshot), str(rendered)]
            renderer_name = WORD_RENDERERS[1]
        try:
            subprocess.run(command, check = True, capture_output = True, text = True, timeout = 180, shell = False)
        except subprocess.CalledProcessError as error:
            detail = (error.stderr or error.stdout or str(error)).strip()
            raise ValueError('Microsoft Word export failed; check Word installation and automation permission: ' + detail) from error
        if not rendered.is_file():
            raise ValueError('Microsoft Word did not create a PDF')
        shutil.copyfile(rendered, output)

    # Save the DOCX-to-PDF Receipt
    write(receipt, dict(
        document_sha256 = sha(document),
        pdf_sha256      = sha(output),
        pdf             = str(output),
        renderer        = renderer_name,
    ))
    return output



"""
========================================================================================================================
Main Function
========================================================================================================================
"""
if __name__ == '__main__':

    parser = argparse.ArgumentParser(description = __doc__)
    parser.add_argument('document')
    parser.add_argument('output')
    args = parser.parse_args()
    try:
        from records import record_path
        result = export(args.document, args.output)
        print(dict(pdf=str(result), export_receipt=str(record_path(result, '.export.json'))))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'Export unavailable: {error}', file = sys.stderr)
        raise SystemExit(2)
