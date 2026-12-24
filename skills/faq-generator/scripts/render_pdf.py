"""Render a PDF for the active agent's every-page visual review."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import argparse
from pathlib import Path
import pymupdf
from common import write, sha


"""
========================================================================================================================
Render PDF Pages
========================================================================================================================
"""
def render(source, output, dpi = 120):

    output = Path(output)
    output.mkdir(parents = True, exist_ok = True)
    doc = pymupdf.open(source)
    pages = []

    # Render Every Page
    for index, page in enumerate(doc):
        path = output / f'page-{index+1}.png'
        page.get_pixmap(dpi = dpi, alpha = False).save(path)
        pages.append(dict(page = index+1, path = path.as_posix(), sha256 = sha(path)))

    # Save Render Manifest
    write(output / 'manifest.json', dict(pdf_sha256 = sha(source), pages = pages))
    doc.close()


"""
========================================================================================================================
Main Function
========================================================================================================================
"""
if __name__ == '__main__':

    cli = argparse.ArgumentParser(description = __doc__)
    cli.add_argument('source')
    cli.add_argument('output')
    cli.add_argument('--dpi', type = int, default = 120)
    a = cli.parse_args()
    render(a.source, a.output, a.dpi)
