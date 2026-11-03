"""Inicia API, painel e MQTT em um único terminal. Use --camera para incluir a webcam."""

import argparse
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent


def escolher_python():
    candidato = (
        ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    return str(candidato) if candidato.is_file() else sys.executable


def porta_livre(porta):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", porta))
        except OSError as error:
            raise RuntimeError(
                f"Porta {porta} ocupada. Encerre a execução anterior ou escolha outra porta."
            ) from error


def porta(valor):
    numero = int(valor)
    if not 1 <= numero <= 65535:
        raise argparse.ArgumentTypeError("A porta deve estar entre 1 e 65535.")
    return numero


class Servicos:
    def __init__(self, python, env):
        self.python = python
        self.env = env
        self.processos = []
        self.leitores = []

    def iniciar(self, nome, argumentos, obrigatorio=False):
        options = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        processo = subprocess.Popen(
            [self.python, "-u", *argumentos],
            cwd=ROOT,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **options,
        )
        self.processos.append((nome, processo, obrigatorio))

        def mostrar_log():
            try:
                for linha in processo.stdout:
                    print(f"[{nome}] {linha.rstrip()}", flush=True)
            finally:
                processo.stdout.close()

        leitor = threading.Thread(target=mostrar_log, daemon=True)
        leitor.start()
        self.leitores.append(leitor)
        return processo

    def verificar(self):
        for nome, processo, obrigatorio in self.processos:
            if obrigatorio and processo.poll() is not None:
                raise RuntimeError(
                    f"{nome} foi encerrado (código {processo.returncode}). Veja o log acima."
                )

    def aguardar(self, processo, url, timeout=45):
        limite = time.monotonic() + timeout
        while time.monotonic() < limite:
            self.verificar()
            if processo.poll() is not None:
                raise RuntimeError("O serviço encerrou antes de ficar disponível.")
            try:
                with urllib.request.urlopen(url, timeout=1) as resposta:
                    if resposta.status == 200:
                        return
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(0.2)
        raise RuntimeError(
            f"O serviço não ficou disponível em {timeout} segundos: {url}"
        )

    def encerrar(self):
        # Encerra somente os processos criados por este inicializador.
        for _, processo, _ in reversed(self.processos):
            if processo.poll() is None:
                try:
                    if os.name == "nt":
                        processo.send_signal(signal.CTRL_BREAK_EVENT)
                    else:
                        os.killpg(processo.pid, signal.SIGTERM)
                except (OSError, ProcessLookupError):
                    pass
        for _, processo, _ in reversed(self.processos):
            try:
                processo.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    processo.kill()
                else:
                    try:
                        os.killpg(processo.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                processo.wait(timeout=5)
        for leitor in self.leitores:
            leitor.join(timeout=1)


def main():
    parser = argparse.ArgumentParser(
        description="Inicia o Clyvo Monitor com um único comando."
    )
    parser.add_argument(
        "--camera",
        action="store_true",
        help="Inclui a webcam e treina o modelo se ele não existir.",
    )
    parser.add_argument(
        "--sem-mqtt",
        action="store_true",
        help="Executa somente API e painel, para usar as demos.",
    )
    parser.add_argument(
        "--sem-navegador",
        action="store_true",
        help="Não abre o navegador automaticamente.",
    )
    parser.add_argument("--porta-api", type=porta, default=8000)
    parser.add_argument("--porta-painel", type=porta, default=8501)
    args = parser.parse_args()
    servicos = None
    try:
        if args.porta_api == args.porta_painel:
            raise RuntimeError("API e painel precisam usar portas diferentes.")
        porta_livre(args.porta_api)
        porta_livre(args.porta_painel)
        destino = ROOT / ".env"
        if not destino.exists():
            with destino.open("x", encoding="utf-8") as file:
                file.write((ROOT / ".env.example").read_text(encoding="utf-8"))
        from config import carregar_env

        carregar_env()
        python = escolher_python()
        imports = ["streamlit", "pandas", "groq"]
        if not args.sem_mqtt:
            imports.append("paho.mqtt.client")
        if args.camera:
            imports.extend(["cv2", "sklearn"])
        codigo = "; ".join("import " + item for item in imports)
        check = subprocess.run(
            [python, "-c", codigo], capture_output=True, text=True, timeout=30
        )
        if check.returncode:
            raise RuntimeError(
                "Dependências ausentes ou incompatíveis. Instale requirements.txt na .venv antes de iniciar.\n"
                + check.stderr.strip()
            )
        api_url = f"http://127.0.0.1:{args.porta_api}"
        painel_url = f"http://127.0.0.1:{args.porta_painel}"
        env = dict(
            os.environ,
            CLYVO_API_URL=api_url,
            PYTHONIOENCODING="utf-8",
            PYTHONUNBUFFERED="1",
        )
        servicos = Servicos(python, env)
        api = servicos.iniciar(
            "API", ["-m", "api.server", "--port", str(args.porta_api)], obrigatorio=True
        )
        servicos.aguardar(api, api_url + "/api/health")
        if not args.sem_mqtt:
            servicos.iniciar("MQTT", ["-m", "integracao.mqtt_ingest"])
        painel = servicos.iniciar(
            "PAINEL",
            [
                "-m",
                "streamlit",
                "run",
                "dashboard/app.py",
                "--server.address=127.0.0.1",
                f"--server.port={args.porta_painel}",
                "--server.headless=true",
                "--browser.gatherUsageStats=false",
            ],
            obrigatorio=True,
        )
        servicos.aguardar(painel, painel_url + "/_stcore/health")
        if args.camera:
            from ia.visao.config import MODEL_FILE_PATH

            if not Path(MODEL_FILE_PATH).exists():
                treino = servicos.iniciar("TREINO", ["-m", "ia.visao.ia_model"])
                if treino.wait() != 0:
                    raise RuntimeError("O treino do modelo falhou. Veja o log TREINO.")
            servicos.iniciar("CAMERA", ["-m", "ia.visao.main"])
        print(
            f"\nClyvo Monitor pronto: {painel_url}\nCtrl+C encerra todos os serviços.\n",
            flush=True,
        )
        if not args.sem_navegador:
            try:
                webbrowser.open(painel_url)
            except webbrowser.Error:
                print("Abra o endereço do painel no navegador.", flush=True)
        opcionais_encerrados = set()
        while True:
            servicos.verificar()
            for nome, processo, obrigatorio in servicos.processos:
                if (
                    not obrigatorio
                    and nome != "TREINO"
                    and processo.poll() is not None
                    and nome not in opcionais_encerrados
                ):
                    print(
                        f"[{nome}] Encerrado. API e painel continuam disponíveis; veja o log acima.",
                        flush=True,
                    )
                    opcionais_encerrados.add(nome)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nEncerrando o Clyvo Monitor...", flush=True)
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"\nERRO: {error}", file=sys.stderr, flush=True)
        return 1
    finally:
        if servicos:
            servicos.encerrar()


if __name__ == "__main__":

    def interromper(signum, frame):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, interromper)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, interromper)
    raise SystemExit(main())
