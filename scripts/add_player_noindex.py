#!/usr/bin/env python3
"""One-off: add <meta name="robots" content="noindex, follow"> to every existing
docs/players/*.html as a single new line right after the line holding <head>.
Touches nothing else in the file. Idempotent: files already carrying a robots
meta are skipped. New regenerations get the tag from generate_entity_pages.py.
"""
import glob, os, sys

TAG = '<meta name="robots" content="noindex, follow">'
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

changed = skipped = 0
for path in sorted(glob.glob(os.path.join(HERE, "docs", "players", "*.html"))):
    with open(path, "r", encoding="utf-8", newline="") as f:
        html = f.read()
    if 'name="robots"' in html:
        skipped += 1
        continue
    i = html.index("<head>")
    j = html.index("\n", i) + 1
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(html[:j] + TAG + "\n" + html[j:])
    changed += 1
print(f"added: {changed}  already had it: {skipped}")
sys.exit(0)
