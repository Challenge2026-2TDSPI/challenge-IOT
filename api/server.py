"""Execute na raiz: python -m api.server"""

import argparse
import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from config import DATA_DIR
from api.banco import Banco
from api.servico import Servico
from api.validacao import EntradaInvalida
from ia.motor_regras import DadosInvalidosError


def criar_servidor(host, port, servico):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.executar("GET")

        def do_POST(self):
            self.executar("POST")

        def executar(self, metodo):
            self.connection.settimeout(20)
            try:
                payload = {}
                if metodo == "POST":
                    if self.headers.get("Transfer-Encoding"):
                        raise EntradaInvalida("Transfer-Encoding não suportado.")
                    size = int(self.headers.get("Content-Length", 0))
                    if size < 0 or size > 128_000:
                        self.responder(413, {"erro": "Corpo excede 128 KB."})
                        return
                    if size:
                        if "application/json" not in self.headers.get(
                            "Content-Type", ""
                        ):
                            self.responder(
                                415, {"erro": "Use Content-Type application/json."}
                            )
                            return
                        payload = json.loads(self.rfile.read(size))
                partes = [p for p in urlsplit(self.path).path.split("/") if p]
                status, result = servico.despachar(metodo, partes, payload)
            except KeyError:
                status, result = 404, {"erro": "Pet não encontrado."}
            except (
                ValueError,
                EntradaInvalida,
                DadosInvalidosError,
                UnicodeError,
            ) as exc:
                status, result = 400, {"erro": str(exc)}
            except Exception:
                logging.exception("Falha interna na API")
                status, result = (
                    500,
                    {"erro": "Falha interna. Consulte o terminal da API."},
                )
            self.responder(status, result)

        def responder(self, status, result):
            body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode(
                "utf-8"
            )
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((host, port), Handler)


def main():
    parser = argparse.ArgumentParser(description="API Clyvo Monitor IoT")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    banco = Banco(os.getenv("CLYVO_DB_PATH") or str(DATA_DIR / "clyvo.sqlite3"))
    server = criar_servidor(args.host, args.port, Servico(banco))
    print(f"API: http://{args.host}:{server.server_address[1]}/api/health", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
