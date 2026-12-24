"""Parse once by content hash. Extract contextual page crops, never fabricate UI."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import argparse
import shutil
from importlib.metadata import version
from pathlib import Path
import pymupdf
import pymupdf4llm
from common import read, write, sha, log


"""
========================================================================================================================
Global Constant
========================================================================================================================
"""
PARSER_VERSION = 2


def cache_error(cache, reason):
    return ValueError(
        f"Source cache '{cache}' is incompatible or damaged: {reason}. "
        'Recover with run.py CONFIG --prepare-only --rebuild-source-cache, or parse_source.py SOURCE --output NEW_CACHE. '
        'The deliverable --output-dir does not change the source cache. Existing cache files are preserved.'
    )


"""
========================================================================================================================
Parse Source PDF
========================================================================================================================
"""
def parse(source, output):

    source, output = Path(source), Path(output)

    # Source Fingerprint
    fingerprint = sha(source)
    cache = output / fingerprint[:16]
    manifest = cache / 'manifest.json'
    signature = dict(parser_version = PARSER_VERSION, pymupdf = version('pymupdf'), pymupdf4llm = version('pymupdf4llm'))
    fallback_images = []

    # The shared cache must outlive the first case's input attachment.
    snapshot = cache / 'source.pdf'
    if snapshot.exists():
        if sha(snapshot) != fingerprint:
            raise cache_error(cache, 'Cached source PDF is damaged')
    else:
        cache.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, snapshot)

    # Reuse Parsed Source
    if manifest.exists():
        try:
            prior = read(manifest)
            if (not isinstance(prior, dict) or not isinstance(prior.get('parser'), dict)
                    or not isinstance(prior.get('source_sha256'), str)
                    or not isinstance(prior.get('markdown'), str)
                    or not isinstance(prior.get('images'), list)
                    or not isinstance(prior.get('pages'), list)
                    or any(not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ('path', 'sha256'))
                           for item in prior['images'])
                    or any(not isinstance(page, dict) or not isinstance(page.get('markdown'), str) for page in prior['pages'])):
                raise ValueError('Malformed source manifest')
        except (OSError, ValueError, TypeError) as error:
            raise cache_error(cache, str(error)) from error
        compatible = prior['parser'] == signature
        if prior['parser'] == dict(signature, parser_version=1):
            # Unrotated v1 extractions are unchanged. Keep their manifests and
            # annotation/document receipts byte-for-byte reusable.
            with pymupdf.open(snapshot) as legacy:
                compatible = all(page.rotation == 0 for page in legacy)
        valid = (
            prior['source_sha256'] == fingerprint
            and compatible
            # Optional crops belong to individual grounding choices. A missing
            # unused crop must not break other cases sharing the base cache;
            # annotate still verifies every selected image before using it.
            and all(Path(item['path']).is_file() and sha(item['path']) == item['sha256']
                    for item in prior['images'] if item.get('extraction') != 'agent_page_crop')
            and Path(prior['markdown']).is_file()
        )
        if not valid:
            raise cache_error(cache, 'Cache is incompatible or damaged')
        if 'markdown_sha256' in prior and all('markdown_sha256' in page for page in prior['pages']):
            text_files = [(prior['markdown'], prior['markdown_sha256'])]
            text_files.extend((page['markdown'], page['markdown_sha256']) for page in prior['pages'])
            if not all(Path(path).is_file() and sha(path) == expected for path, expected in text_files):
                raise cache_error(cache, 'Cached Markdown is missing or changed')
            log(output / 'events.jsonl', 'parse_cache_hit', manifest = str(manifest))
            return manifest

        # Refresh Legacy Text Caches Once Without Changing Their Paths or Image IDs
        fallback_images = [item for item in prior['images'] if item.get('extraction') == 'agent_page_crop']
        log(output / 'events.jsonl', 'parse_cache_upgrade', manifest = str(manifest))
    (cache / 'images').mkdir(parents = True, exist_ok = True)
    (cache / 'pages').mkdir(exist_ok = True)
    doc = pymupdf.open(source)
    pages, images, chunks, warnings = [], [], [], []
    pymupdf4llm.use_layout(False)

    # Extract Page Text and Images
    for index, page in enumerate(doc):
        number = index + 1
        text = page.get_text(sort = True)
        ids = []
        for n, info in enumerate(page.get_image_info()):
            rect = (pymupdf.Rect(info['bbox']) * page.rotation_matrix) & page.rect
            if rect.is_empty:
                continue
            image_id = f'p{number:04d}-img{n:03d}'
            path = cache / 'images' / f'{image_id}.png'
            pix = page.get_pixmap(matrix = pymupdf.Matrix(2, 2), clip = rect, alpha = False)
            pix.save(path)
            images.append(dict(
                id            = image_id,
                path          = path.as_posix(),
                page          = number,
                page_label    = page.get_label(),
                bbox_pdf      = list(rect),
                width         = pix.width,
                height        = pix.height,
                sha256        = sha(path),
                extraction    = 'page_crop',
                source_sha256 = fingerprint,
            ))
            ids.append(image_id)
        try:
            md = pymupdf4llm.to_markdown(doc, pages = [index], write_images = False, show_progress = False)
        except Exception as error:
            md = text
            warnings.append(dict(page = number, issue = 'markdown_fallback', detail = str(error)))
        refs = '\n'.join(f'![{image_id}](images/{image_id}.png)' for image_id in ids)
        chunk = f'<!-- PDF page {number}; label {page.get_label()} -->\n\n{md}\n\n{refs}\n'
        page_markdown = cache / 'pages' / f'{number:04d}.md'
        page_markdown.write_text(chunk.replace('](images/', '](../images/'), encoding = 'utf-8')
        chunks.append(chunk)
        pages.append(dict(
            page            = number,
            page_label      = page.get_label(),
            text            = text,
            images          = ids,
            markdown        = page_markdown.as_posix(),
            markdown_sha256 = sha(page_markdown),
        ))

    # Text-cache upgrades must preserve registered fallback image identities.
    for image in fallback_images:
        images.append(image)
        pages[image['page'] - 1]['images'].append(image['id'])

    # Save Source Manifest
    markdown = cache / 'source.md'
    markdown.write_text('\n\n'.join(chunks), encoding = 'utf-8')
    write(manifest, dict(
        schema_version  = 1,
        source          = snapshot.as_posix(),
        source_sha256   = fingerprint,
        parser          = signature,
        toc             = doc.get_toc(),
        markdown        = markdown.as_posix(),
        markdown_sha256 = sha(markdown),
        pages           = pages,
        images          = images,
        warnings        = warnings,
    ))
    doc.close()
    log(output / 'events.jsonl', 'parse_complete', manifest = str(manifest), pages = len(pages), images = len(images), warnings = warnings)
    return manifest


"""
========================================================================================================================
Main Function
========================================================================================================================
"""
if __name__ == '__main__':

    cli = argparse.ArgumentParser(description = __doc__)
    cli.add_argument('source')
    cli.add_argument('--output', default = 'workspace/parsed_source')
    args = cli.parse_args()
    print(parse(args.source, args.output))
