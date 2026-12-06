"""Record public updater responses before running the network-isolated browser test."""
from pathlib import Path
import json, sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

endpoints = [
    ('https://api.github.com/repos/MetaCubeX/metacubexd/releases/latest', 'application/vnd.github+json'),
    ('https://api.github.com/repos/Zephyruso/zashboard/releases/latest', 'application/vnd.github+json'),
    ('https://api.github.com/repos/MetaCubeX/mihomo/releases/latest', 'application/vnd.github+json'),
    ('https://api.github.com/repos/MetaCubeX/metacubexd/releases?per_page=10', 'application/vnd.github+json'),
    ('https://api.github.com/repos/MetaCubeX/mihomo/releases?per_page=10', 'application/vnd.github+json'),
    ('https://api.github.com/repos/MetaCubeX/mihomo/commits/Prerelease-Alpha', 'application/vnd.github.sha'),
]
records = {}
for url, accept in endpoints:
    request = Request(url, headers={'Accept':accept, 'User-Agent':'AGC-dashboard-isolated-test'})
    try:
        response = urlopen(request, timeout=30)
    except HTTPError as error:
        response = error
    with response:
        content_type = response.headers['Content-Type']
        assert content_type, url+' missing Content-Type'
        records[url] = {'status':response.status, 'contentType':content_type, 'body':response.read().decode()}
    print(url, records[url]['status'], flush=True)
Path(sys.argv[1]).write_text(json.dumps(records, indent=2)+'\n')
