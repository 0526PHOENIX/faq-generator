"""Keyword candidates only; the active agent must visually inspect the results."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import argparse
import re
from common import read, write


"""
========================================================================================================================
Search Source Pages
========================================================================================================================
"""
def search(manifest, query, limit = 8):

    data = read(manifest)

    # Search Terms
    terms = re.findall(r'[\w-]+', query.casefold())
    results = []

    # Score Page Matches
    for page in data['pages']:
        text = page['text'].casefold()
        score = sum(min(text.count(term), 5) for term in terms)
        if score:
            results.append(dict(score = score, **page, candidates = [im for im in data['images'] if im['id'] in page['images']]))
    return sorted(results, key = lambda row: (-row['score'], row['page']))[:limit]


"""
========================================================================================================================
Main Function
========================================================================================================================
"""
if __name__ == '__main__':

    cli = argparse.ArgumentParser(description = __doc__)
    cli.add_argument('manifest')
    cli.add_argument('query')
    cli.add_argument('--limit', type = int, default = 8)
    cli.add_argument('--output', required = True)
    args = cli.parse_args()
    write(args.output, search(args.manifest, args.query, args.limit))
