"""Read-only release discovery. Never downloads or executes an installer."""
import json, re
from urllib.request import Request, urlopen
from core import VERSION

REPOSITORY = "oscarkrugerms/evidence"
API = "https://api.github.com/repos/" + REPOSITORY + "/releases?per_page=30"
RELEASES = "https://github.com/" + REPOSITORY + "/releases"

def version(value):
    m = re.fullmatch(r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", str(value))
    return tuple(map(int, m.groups())) if m else None

def select_release(items, current=VERSION, previews=False):
    local = version(current)
    if local is None or not isinstance(items, list):
        raise ValueError("Resposta de versões inválida.")
    options = []
    for item in items:
        if not isinstance(item, dict) or item.get("draft") is not False:
            continue
        if item.get("prerelease") is not False and not previews:
            continue
        v = version(item.get("tag_name"))
        if v is None or v <= local:
            continue
        # Construct canonical URL ourselves; never trust asset redirection from metadata.
        tag = item["tag_name"]
        options.append((v, {"versao": tag.lstrip("v"), "pre_release": item.get("prerelease") is True,
                            "url": RELEASES + "/tag/" + tag}))
    return max(options, key=lambda x: x[0])[1] if options else None

def check(previews=False, fetch=urlopen):
    req = Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "Evidence/" + VERSION})
    with fetch(req, timeout=10) as response:
        if response.geturl() != API:
            raise ValueError("Redirecionamento inesperado na consulta.")
        data = response.read(2*1024*1024+1)
    if len(data) > 2*1024*1024:
        raise ValueError("Resposta excessiva.")
    return select_release(json.loads(data), previews=previews)
