"""Validação offline de contratos, persistência, regras, Groq e API HTTP real."""

import json
import httpx
import os
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
from unittest.mock import patch
from api.banco import Banco
from api.servico import Servico
from api.server import criar_servidor
from api import validacao as v
from ia.groq_client import gerar
from ia.motor_regras import analisar_prontuario
from integracao.api_client import APIClient
from integracao.demo import carregar_cenario


def pet():
    today = date.today()
    return {
        "pet_id": "PET-001",
        "nome": "Luna",
        "especie": "canina",
        "idade_anos": 6,
        "condicoes": [],
        "medicamentos": [],
        "vacinas": [
            {
                "tipo": "polivalente",
                "proxima_dose": (today + timedelta(days=90)).isoformat(),
            }
        ],
        "ultima_consulta": {"data": (today - timedelta(days=40)).isoformat()},
    }


def ambiental(**kwargs):
    return dict(
        {
            "temperatura_c": 25,
            "umidade_percentual": 60,
            "luminosidade": 1800,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "origem": "teste",
        },
        **kwargs,
    )


def behavior(classe="normal", days=0, **kwargs):
    return dict(
        {
            "classe": classe,
            "timestamp": (
                datetime.now(timezone.utc) - timedelta(days=days)
            ).isoformat(),
            "origem": "teste",
            "metricas": {"movimentos": 10},
        },
        **kwargs,
    )


class ServicoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.banco = Banco(Path(self.tmp.name) / "test.sqlite3")
        self.service = Servico(self.banco)
        self.service.despachar("POST", ["api", "pets"], pet())
        self.env = patch.dict(os.environ, {"GROQ_API_KEY": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def post(self, tipo, payload):
        return self.service.despachar(
            "POST", ["api", "pets", "PET-001", tipo], payload
        )[1]

    def test_persistencia_apos_reabrir(self):
        self.assertEqual(Banco(self.banco.path).obter_pet("PET-001")["nome"], "Luna")

    def test_atualizacao_preserva_leituras(self):
        self.post("ambiente", ambiental())
        p = pet()
        p["nome"] = "Luna atualizada"
        self.service.despachar("POST", ["api", "pets"], p)
        self.assertEqual(len(self.banco.leituras("PET-001", "ambiente")), 1)
        self.assertEqual(self.banco.obter_pet("PET-001")["nome"], p["nome"])

    def test_reenvio_evento_nao_duplica(self):
        p = ambiental()
        self.post("ambiente", p)
        self.post("ambiente", p)
        self.assertEqual(len(self.banco.leituras("PET-001", "ambiente")), 1)

    def test_evento_atrasado_nao_substitui_ultimo(self):
        self.post("ambiente", ambiental(temperatura_c=36))
        old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        self.post("ambiente", ambiental(timestamp=old, temperatura_c=20))
        self.assertEqual(
            self.service.contexto("PET-001")["ambiente"]["temperatura_c"], 36
        )

    def test_ambiente_antigo_excluido(self):
        old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        self.post("ambiente", ambiental(timestamp=old, temperatura_c=36))
        result = self.service.recomendar("PET-001")
        self.assertEqual(result["prioridade"], "baixa")
        self.assertTrue(result["avisos_dados"])
        self.assertEqual(result["contexto_utilizado"]["ambiente"], {})

    def test_comportamento_antigo_excluido(self):
        p = pet()
        p["condicoes"] = ["sobrepeso"]
        self.banco.salvar_pet(p)
        for day in (5, 4, 3):
            self.post("comportamento", behavior("baixa_atividade", day))
        self.assertEqual(self.service.recomendar("PET-001")["prioridade"], "baixa")

    def test_tres_dias_com_condicao_prioridade_alta(self):
        p = pet()
        p["condicoes"] = ["sobrepeso"]
        self.banco.salvar_pet(p)
        for day in (2, 1, 0):
            self.post("comportamento", behavior("baixa_atividade", day))
        r = self.service.recomendar("PET-001")
        self.assertEqual(r["prioridade"], "alta")
        self.assertIn("COMPORTAMENTO_PERSISTENTE_001", r["regras_acionadas"])

    def test_dia_ausente_interrompe_persistencia(self):
        for day in (3, 2, 0):
            self.post("comportamento", behavior("baixa_atividade", day))
        self.assertEqual(
            self.service.contexto("PET-001")["comportamento"]["dias_persistentes"], 1
        )

    def test_dispositivo_nao_inventa_dias(self):
        self.post("comportamento", behavior("baixa_atividade", dias_persistentes=3))
        self.assertEqual(
            self.service.contexto("PET-001")["comportamento"]["dias_persistentes"], 1
        )

    def test_mudanca_classe_interrompe_sequencia(self):
        for day in (2, 1):
            self.post("comportamento", behavior("baixa_atividade", day))
        self.post("comportamento", behavior("normal"))
        self.assertEqual(
            self.service.contexto("PET-001")["comportamento"]["dias_persistentes"], 1
        )

    def test_ultima_classe_de_cada_dia_define_persistencia(self):
        now = datetime.now(timezone.utc).replace(
            hour=12, minute=0, second=0, microsecond=0
        ) - timedelta(days=1)
        for day in (2, 1, 0):
            stamp = now - timedelta(days=day)
            self.post(
                "comportamento",
                behavior("baixa_atividade", timestamp=stamp.isoformat()),
            )
            self.post(
                "comportamento",
                behavior("normal", timestamp=(stamp - timedelta(hours=1)).isoformat()),
            )
        latest = self.banco.leituras("PET-001", "comportamento", 1)[0]
        self.assertEqual(
            self.banco.dias_persistentes(
                "PET-001", "baixa_atividade", latest["timestamp"]
            ),
            3,
        )
        self.post(
            "comportamento",
            behavior(
                "normal",
                timestamp=(now - timedelta(days=1) + timedelta(minutes=1)).isoformat(),
            ),
        )
        self.assertEqual(
            self.banco.dias_persistentes(
                "PET-001", "baixa_atividade", latest["timestamp"]
            ),
            1,
        )

    def test_calor_e_historico_auditavel(self):
        self.post("ambiente", ambiental(temperatura_c=36))
        r = self.service.recomendar("PET-001")
        self.assertEqual(r["prioridade"], "alta")
        self.assertNotIn("clínica", r["acao_sugerida"])
        self.assertIn("ventilação", r["mensagem"])
        self.assertEqual(r["orientacoes"][0]["categoria"], "ambiente")
        saved = self.banco.recomendacoes("PET-001")[0]
        self.assertEqual(saved["id"], r["id"])
        self.assertEqual(saved["contexto_utilizado"]["ambiente"]["temperatura_c"], 36)
        self.assertEqual(saved["fonte_mensagem"], "motor_regras")

    def test_cenario_rotina(self):
        self.post("ambiente", ambiental())
        self.post("comportamento", behavior())
        result = self.service.recomendar("PET-001")
        self.assertEqual(result["prioridade"], "baixa")
        self.assertEqual(result["avisos_dados"], [])

    def test_vacina_atrasada(self):
        p = pet()
        p["vacinas"][0]["proxima_dose"] = (date.today() - timedelta(days=2)).isoformat()
        self.banco.salvar_pet(p)
        self.assertIn(
            "VACINA_ATRASADA_001",
            self.service.recomendar("PET-001")["regras_acionadas"],
        )


class ValidacaoTest(unittest.TestCase):
    def test_nan_infinito_bool_e_faixas(self):
        for valor in (float("nan"), float("inf"), True, -50, 81, "25"):
            with self.subTest(valor=valor), self.assertRaises(v.EntradaInvalida):
                v.ambiente(ambiental(temperatura_c=valor))
        for valor in (-1, 101):
            with self.assertRaises(v.EntradaInvalida):
                v.ambiente(ambiental(umidade_percentual=valor))
        with self.assertRaises(v.EntradaInvalida):
            v.ambiente(ambiental(luminosidade=4096))

    def test_timestamp_sem_fuso_ou_futuro(self):
        for value in (
            "2026-01-01T10:00:00",
            "inválido",
            (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        ):
            with self.assertRaises(v.EntradaInvalida):
                v.ambiente(ambiental(timestamp=value))

    def test_normalizacao_utc(self):
        self.assertTrue(
            v.timestamp("2026-01-01T10:00:00-03:00").endswith("13:00:00+00:00")
        )

    def test_classe_invalida_e_metrica_negativa(self):
        with self.assertRaises(v.EntradaInvalida):
            v.comportamento(behavior("doente"))
        with self.assertRaises(v.EntradaInvalida):
            v.comportamento(behavior(metricas={"movimentos": -1}))

    def test_prontuario_incompleto_e_raiz(self):
        for p in ({}, [], None, "texto"):
            with self.assertRaises(v.EntradaInvalida):
                v.prontuario(p)

    def test_datas_invalidas_e_futuras(self):
        p = pet()
        p["vacinas"][0]["proxima_dose"] = "2026-02-30"
        with self.assertRaises(v.EntradaInvalida):
            v.prontuario(p)
        p = pet()
        p["ultima_consulta"]["data"] = (date.today() + timedelta(days=1)).isoformat()
        with self.assertRaises(v.EntradaInvalida):
            v.prontuario(p)


class GroqTest(unittest.TestCase):
    def setUp(self):
        p = pet()
        p.update(ambiente={}, comportamento={})
        self.result = analisar_prontuario(p)

    def reply(self, value):
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-teste",
                "object": "chat.completion",
                "created": 0,
                "model": "llama-3.3-70b-versatile",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(value)},
                    }
                ],
            },
        )

    def executar(self, handler, result=None):
        with patch.dict(os.environ, {"GROQ_API_KEY": "chave-ficticia"}):
            return gerar(
                result or self.result,
                httpx.Client(transport=httpx.MockTransport(handler)),
            )

    def test_sem_chave_fallback(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            r = gerar(self.result)
        self.assertEqual(r["fonte_mensagem"], "motor_regras")
        self.assertEqual(r["motivo_fallback"], "chave_nao_configurada")

    def test_sucesso_sdk_identifica_aplicativo_preserva_acao_e_privacidade(self):
        def handler(request):
            self.assertEqual(
                str(request.url), "https://api.groq.com/openai/v1/chat/completions"
            )
            self.assertEqual(request.headers["User-Agent"], "ClyvoMonitor/1.0")
            self.assertEqual(request.headers["Authorization"], "Bearer chave-ficticia")
            body = json.loads(request.content)
            self.assertNotIn("Luna", request.content.decode())
            self.assertNotIn("medicamentos", body["messages"][1]["content"])
            return self.reply(
                {
                    "mensagem": "Continue observando a rotina e mantendo os cuidados preventivos."
                }
            )

        r = self.executar(handler)
        self.assertEqual(r["fonte_mensagem"], "groq")
        self.assertIn(self.result["acao_sugerida"], r["mensagem"])
        self.assertIn(self.result["aviso"], r["mensagem"])

    def test_timeout_fallback_sem_repetir_chamada(self):
        calls = []

        def handler(request):
            calls.append(request)
            raise httpx.ReadTimeout("timeout simulado", request=request)

        r = self.executar(handler)
        self.assertEqual(r["motivo_fallback"], "groq_timeout")
        self.assertEqual(len(calls), 1)

    def test_http429_sem_expor_erro(self):
        r = self.executar(lambda req: httpx.Response(429, text="secreto"))
        self.assertEqual(r["motivo_fallback"], "groq_http_429")
        self.assertNotIn("secreto", json.dumps(r))

    def test_bloqueio1010_identificado_sem_expor_corpo(self):
        r = self.executar(
            lambda req: httpx.Response(403, text="error code: 1010 chave-ficticia")
        )
        self.assertEqual(r["motivo_fallback"], "groq_bloqueio_http_1010")
        self.assertNotIn("chave-ficticia", json.dumps(r))

    def test_permissao403_nao_e_confundida_com_bloqueio1010(self):
        r = self.executar(
            lambda req: httpx.Response(
                403, json={"error": {"message": "modelo restrito"}}
            )
        )
        self.assertEqual(r["motivo_fallback"], "groq_http_403")

    def test_chave401_identificada(self):
        r = self.executar(
            lambda req: httpx.Response(
                401, json={"error": {"message": "chave inválida"}}
            )
        )
        self.assertEqual(r["motivo_fallback"], "groq_http_401")

    def test_erro_conexao_identificado(self):
        def handler(request):
            raise httpx.ConnectError("sem conexão", request=request)

        r = self.executar(handler)
        self.assertEqual(r["motivo_fallback"], "groq_erro_conexao")

    def test_texto_invalido_e_dose_recusados(self):
        for value in (
            {"mensagem": ""},
            {"mensagem": "A prioridade agora é outra", "prioridade": "baixa"},
            {"mensagem": "Administre 10 mg do medicamento para o pet."},
        ):
            with self.subTest(value=value):
                self.assertEqual(
                    self.executar(lambda req: self.reply(value))["motivo_fallback"],
                    "groq_resposta_invalida",
                )

    def test_groq_nao_cria_encaminhamento_em_calor_isolado(self):
        context = pet()
        context.update(ambiente={"temperatura_c": 36}, comportamento={})
        result = analisar_prontuario(context)
        response = self.executar(
            lambda req: self.reply(
                {
                    "mensagem": "Procure uma clínica veterinária por causa do ambiente quente."
                }
            ),
            result,
        )
        self.assertEqual(
            response["motivo_fallback"], "groq_orientacao_ambiental_incompativel"
        )
        self.assertIn("ventilação", response["mensagem"])
        self.assertNotIn("Procure uma clínica", response["mensagem"])

    def test_groq_recebe_acoes_por_evidencia_e_aceita_texto_ambiental(self):
        context = pet()
        context.update(ambiente={"temperatura_c": 36}, comportamento={})
        result = analisar_prontuario(context)

        def handler(request):
            body = json.loads(request.content)
            sent = json.loads(body["messages"][1]["content"])
            self.assertEqual(sent["orientacoes"], result["orientacoes"])
            return self.reply(
                {
                    "mensagem": "O sensor registra calor no ambiente. Confira a leitura e ajuste as condições ambientais."
                }
            )

        response = self.executar(handler, result)
        self.assertEqual(response["fonte_mensagem"], "groq")
        self.assertIn(result["acao_sugerida"], response["mensagem"])

    def test_json_quebrado(self):
        r = self.executar(lambda req: self.reply("nao json"))
        self.assertEqual(r["motivo_fallback"], "groq_resposta_invalida")


class HTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.server = criar_servidor(
            "127.0.0.1", 0, Servico(Banco(Path(cls.tmp.name) / "api.sqlite3"))
        )
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.client = APIClient(f"http://127.0.0.1:{cls.server.server_address[1]}")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.tmp.cleanup()

    def test_health(self):
        self.assertEqual(self.client.chamar("GET", "/api/health"), {"status": "ok"})

    def test_desconhecido_404(self):
        with self.assertRaisesRegex(RuntimeError, "Pet não encontrado"):
            self.client.chamar("POST", "/api/pets/INEXISTENTE/ambiente", ambiental())

    def test_payload_invalido_400(self):
        with self.assertRaises(RuntimeError):
            self.client.chamar("POST", "/api/pets", [])

    def test_quatro_cenarios_http(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            for name, expected in [
                ("rotina", "baixa"),
                ("baixa_atividade", "alta"),
                ("vacina_atrasada", "alta"),
                ("calor", "alta"),
            ]:
                with self.subTest(name=name):
                    pet_id = carregar_cenario(name, self.client)
                    r = self.client.chamar(
                        "POST", f"/api/pets/{pet_id}/recomendacoes", {}
                    )
                    self.assertEqual(r["prioridade"], expected)
                    history = self.client.chamar(
                        "GET", f"/api/pets/{pet_id}/recomendacoes"
                    )
                    self.assertEqual(history[0]["id"], r["id"])

    def test_json_malformado(self):
        req = urllib.request.Request(
            self.client.url + "/api/pets",
            data=b"{oops",
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with self.assertRaises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req)
        self.assertEqual(exc.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
