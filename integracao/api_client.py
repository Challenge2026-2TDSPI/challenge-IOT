import config  # noqa: F401 - carrega o ambiente compartilhado
import json
import os
import urllib.request
import urllib.error


class APIClient:
    def __init__(self, url=None, timeout=65):
        self.timeout = timeout
        self.url = (url or os.getenv("CLYVO_API_URL", "http://127.0.0.1:8000")).rstrip(
            "/"
        )

    def chamar(self, metodo, rota, payload=None):
        body = (
            None if payload is None else json.dumps(payload, allow_nan=False).encode()
        )
        request = urllib.request.Request(
            self.url + rota,
            data=body,
            method=metodo,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            try:
                message = json.load(exc).get("erro", f"HTTP {exc.code}")
            except (ValueError, AttributeError):
                message = f"HTTP {exc.code}"
            raise RuntimeError(message) from None
        except (OSError, ValueError):
            raise RuntimeError(
                "Não foi possível acessar a API. Execute python -m api.server."
            ) from None
