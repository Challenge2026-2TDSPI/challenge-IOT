"""Teste do painel com AppTest e API real local, sem câmera ou acesso à Groq."""

import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from api.banco import Banco
from api.servico import Servico
from api.server import criar_servidor
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class PainelTest(unittest.TestCase):
    def test_painel_cadastro_cenarios_recomendacoes_e_historico(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = criar_servidor(
                "127.0.0.1", 0, Servico(Banco(Path(tmp) / "ui.sqlite3"))
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.dict(
                    os.environ,
                    {
                        "GROQ_API_KEY": "",
                        "CLYVO_API_URL": f"http://127.0.0.1:{server.server_address[1]}",
                    },
                ):
                    app = AppTest.from_file(
                        str(ROOT / "dashboard/app.py"), default_timeout=30
                    ).run()
                    self.assertFalse(app.exception)
                    app.sidebar.button[0].click().run()
                    [b for b in app.button if b.label == "Gerar recomendação"][
                        0
                    ].click().run()
                    self.assertFalse(app.exception)
                    self.assertTrue(
                        any("Prioridade: BAIXA" in s.value for s in app.subheader)
                    )
                    self.assertTrue(app.dataframe)
                    app.sidebar.selectbox[0].select("baixa_atividade").run()
                    app.sidebar.button[0].click().run()
                    [b for b in app.button if b.label == "Gerar recomendação"][
                        0
                    ].click().run()
                    self.assertFalse(app.exception)
                    self.assertTrue(
                        any("Prioridade: ALTA" in s.value for s in app.subheader)
                    )
                    app.sidebar.selectbox[0].select("calor").run()
                    app.sidebar.button[0].click().run()
                    [b for b in app.button if b.label == "Gerar recomendação"][0].click().run()
                    self.assertFalse(app.exception)
                    textos = " ".join(m.value for m in app.markdown)
                    self.assertIn("ventilação", textos)
                    self.assertNotIn("entrar em contato com a clínica", textos)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
