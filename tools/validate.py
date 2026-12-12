"""Verify founder-only source attribution and package layout offline."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse
import zipfile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--sync-notes', action='store_true')
parser.add_argument('--zip', type=Path)
args = parser.parse_args()

def require(ok, msg):
    if not ok:
        raise SystemExit(msg)

def read(path):
    return (ROOT / path).read_text(encoding='utf-8')

def urls(doc):
    return re.findall(r'\]\((https://[^)]+)\)', doc)

founders = {
    'Tomer Aharon': {'www.poptin.com': '/blog/', 'goprospero.com': '/blog/',
                     'www.linkedin.com': '/posts/tomer-aharon_'},
    'Gal Dubinski': {'chatway.app': '/blog/', 'premio.io': '/blog/', 'chaty.app': '/blog/',
                     'www.linkedin.com': '/posts/gal-dubinski_', 'www.producthunt.com': '/products/chaty'},
}
ledger = read('docs/field-notes.md')
parts = re.split(r'^## ', ledger, flags=re.M)[1:]
owners = [part.split(' | ', 1)[0] for part in parts]
require(len(parts) == 6 and set(owners) == set(founders), 'Wrong founder source map')
seen = {name: set() for name in founders}
for part, name in zip(parts, owners):
    source_line = next((x for x in part.splitlines() if x.startswith('**Sources:** ')), '')
    links = urls(source_line)
    require(len(links) >= 2 and len(links) == len(urls(part)), f'Invalid citations for {name}')
    for url in links:
        p = urlparse(url)
        scope = founders[name].get(p.hostname)
        require(scope and p.path.startswith(scope) and p.username is None and not p.query,
                 f'Source outside verified founder scope: {url}')
        seen[name].add(p.hostname)
require(all(seen[name] == set(founders[name]) for name in founders), 'Missing a verified public source family')

mapping = json.loads(read('docs/skill-map.json'))
expected = {p.name for p in (ROOT / 'skills').iterdir() if p.is_dir()}
require(set(mapping) == expected and len(expected) == 7, 'Expected the full seven-workflow pack')
for name, ids in mapping.items():
    require(all(type(i) is int and 0 <= i < len(parts) for i in ids)
            and len(set(ids)) == len(ids) and {owners[i] for i in ids} == set(founders),
            f'{name}: select relevant notes for both founders')
    body = read(f'skills/{name}/SKILL.md')
    start = re.match(r'^---\nname: ([a-z0-9-]+)\ndescription: (.+)\n---\n', body)
    require(start and start[1] == name and len(name) <= 64 and 20 < len(json.loads(start[2])) <= 1024,
            f'{name}: invalid skill metadata')
    require('(references/panel.md)' in body and 'AI-simulated discussion' in body
            and 'not participating' in body, f'{name}: missing reference or disclosure')
    generated = ('# Public business source notes\n\n'
                 'The cited work supports the method, not an attribution of the simulated advice.\n\n'
                 + '\n\n'.join('## ' + parts[i].strip() for i in ids) + '\n')
    ref = ROOT / 'skills' / name / 'references/panel.md'
    if args.sync_notes:
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_text(generated, encoding='utf-8')
    require(ref.is_file() and ref.read_text(encoding='utf-8') == generated, f'{name}: stale source notes')

m = json.loads(read('.claude-plugin/plugin.json'))
require(m['name'] == 'the-marketing-brain' and m['displayName'] == 'Marketing Brain - SaaS, eCommerce & Sales'
        and all(name in m['description'] for name in founders) and len(m['description']) <= 500,
        'Wrong plugin identity or listing')
icon = ROOT / m['icon']
require(icon.read_bytes()[:8] == b'\x89PNG\r\n\x1a\n'
        and icon.read_bytes()[16:24] == b'\0\0\x02\0\0\0\x02\0', 'Expected a 512×512 PNG')

if args.zip:
    paths = [ROOT / '.claude-plugin/plugin.json', icon, ROOT / 'README.md', ROOT / 'LICENSE']
    for folder in ('skills', 'examples', 'docs'):
        paths += [p for p in (ROOT / folder).rglob('*.md') if p.is_file()]
    package = {str(p.relative_to(ROOT)): p.read_bytes() for p in paths}
    with zipfile.ZipFile(args.zip, 'w', compression=zipfile.ZIP_DEFLATED) as out:
        for name, blob in sorted(package.items()):
            item = zipfile.ZipInfo(name, date_time=(2026, 12, 12, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            out.writestr(item, blob, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(args.zip) as release:
        require(release.testzip() is None and set(release.namelist()) == set(package), 'ZIP format mismatch')
        require(all(release.read(name) == blob for name, blob in package.items()), 'ZIP content mismatch')
        require(not any(name.startswith(('.git/', 'tools/', 'maintainers/'))
                        for name in release.namelist()), 'Unexpected internal or executable content')
    print(f'ZIP: {len(package)} matching files; no Git history or executable tools')
print('OK: seven skills, both founders, verified source families, disclaimer and icon')
