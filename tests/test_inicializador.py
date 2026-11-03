"""Inicialização conjunta, falhas e encerramento sem serviços externos."""

import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest.mock import patch

from iniciar import ROOT, Servicos, escolher_python, porta_livre
from integracao.mqtt_ingest import main as iniciar_mqtt


def livre():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class InicializadorTest(unittest.TestCase):
    def test_porta_ocupada_nao_e_reutilizada(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            with self.assertRaisesRegex(RuntimeError, "ocupada"):
                porta_livre(sock.getsockname()[1])

    def test_prefere_python_da_venv(self):
        with tempfile.TemporaryDirectory() as tmp, patch("iniciar.ROOT", Path(tmp)):
            path = (
                Path(tmp)
                / ".venv"
                / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            )
            path.parent.mkdir(parents=True)
            path.touch()
            self.assertEqual(escolher_python(), str(path))

    def test_encerramento_finaliza_todos_os_filhos(self):
        manager = Servicos(sys.executable, dict(os.environ))
        try:
            children = [
                manager.iniciar(n, ["-c", "import time; time.sleep(60)"])
                for n in ("A", "B")
            ]
            manager.encerrar()
            self.assertTrue(all(child.poll() is not None for child in children))
        finally:
            manager.encerrar()

    def test_falha_de_servico_obrigatorio_e_detectada(self):
        manager = Servicos(sys.executable, dict(os.environ))
        try:
            child = manager.iniciar(
                "TESTE", ["-c", "raise SystemExit(7)"], obrigatorio=True
            )
            child.wait(timeout=10)
            with self.assertRaisesRegex(RuntimeError, "TESTE"):
                manager.verificar()
        finally:
            manager.encerrar()

    def test_mqtt_tenta_novamente_desde_primeira_conexao(self):
        with patch("integracao.mqtt_ingest.mqtt.Client") as factory:
            client = factory.return_value
            client.loop_forever.side_effect = KeyboardInterrupt
            iniciar_mqtt()
            client.connect_async.assert_called_once()
            client.loop_forever.assert_called_once_with(retry_first_connection=True)
            client.disconnect.assert_called_once()

    def test_cli_inicia_api_e_painel_mesmo_sem_broker_e_encerra_ambos(self):
        with tempfile.TemporaryDirectory(prefix="clyvo inicializador ") as tmp:
            project = Path(tmp) / "projeto"
            shutil.copytree(
                ROOT,
                project,
                ignore=shutil.ignore_patterns(
                    ".venv",
                    "venv",
                    "__pycache__",
                    ".ruff_cache",
                    ".env",
                    "data",
                    "tests",
                ),
            )
            api_port, ui_port, mqtt_port = livre(), livre(), livre()
            while len({api_port, ui_port, mqtt_port}) != 3:
                api_port, ui_port, mqtt_port = livre(), livre(), livre()
            env = dict(
                os.environ,
                GROQ_API_KEY="",
                MQTT_BROKER="127.0.0.1",
                MQTT_PORT=str(mqtt_port),
            )
            log_path = Path(tmp) / "saida.log"
            with log_path.open("w", encoding="utf-8") as log:
                options = (
                    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                    if os.name == "nt"
                    else {}
                )
                process = subprocess.Popen(
                    [
                        sys.executable,
                        str(project / "iniciar.py"),
                        "--sem-navegador",
                        "--porta-api",
                        str(api_port),
                        "--porta-painel",
                        str(ui_port),
                    ],
                    cwd=tmp,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    **options,
                )
                try:
                    urls = [
                        f"http://127.0.0.1:{api_port}/api/health",
                        f"http://127.0.0.1:{ui_port}/_stcore/health",
                    ]
                    deadline = time.monotonic() + 45
                    ready = False
                    while time.monotonic() < deadline and process.poll() is None:
                        try:
                            for url in urls:
                                with urllib.request.urlopen(url, timeout=1) as response:
                                    self.assertEqual(response.status, 200)
                            ready = True
                            break
                        except OSError:
                            time.sleep(0.2)
                    self.assertTrue(ready, log_path.read_text(encoding="utf-8"))
                    self.assertTrue((project / ".env").exists())
                finally:
                    if os.name == "nt":
                        process.send_signal(signal.CTRL_BREAK_EVENT)
                    else:
                        process.terminate()
                    try:
                        process.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        if os.name == "nt":
                            subprocess.run(
                                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                capture_output=True,
                                check=False,
                            )
                        else:
                            process.kill()
                        process.wait(timeout=5)
            for port in (api_port, ui_port):
                with socket.socket() as sock:
                    sock.settimeout(1)
                    self.assertNotEqual(sock.connect_ex(("127.0.0.1", port)), 0)
