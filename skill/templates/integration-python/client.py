"""Client HTTP minimal (stdlib). Réessaie UNIQUEMENT sur 502/504 et erreurs réseau, une seule fois."""
import json
import time
import urllib.error
import urllib.request


class NomadiaUnavailable(Exception):
    def __init__(self, msg, status=None, code=None, body=None):
        super().__init__(msg)
        self.status, self.code, self.body = status, code, body


def post(base_url, path, key, body, timeout, extra_headers=None, retries=1):
    url = f"{base_url.rstrip('/')}{path}"
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json", "x-api-key": key, **(extra_headers or {})}
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                b = json.loads(e.read().decode("utf-8"))
            except Exception:
                b = {}
            last = NomadiaUnavailable(f"HTTP {e.code} {b.get('code', '')}", e.code, b.get("code"), b)
            if e.code not in (502, 504):
                raise last
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = NomadiaUnavailable(f"réseau/délai : {e}")
        if attempt < retries:
            time.sleep(1.0)
    raise last
