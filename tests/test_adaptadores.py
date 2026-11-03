import unittest
import os
from datetime import datetime, timezone
from unittest.mock import patch
from integracao.mqtt_ingest import converter_payload

from ia.visao.metricas import BehaviorMetrics
from integracao.visao import enviar_comportamento


class AdaptadoresTest(unittest.TestCase):
    def test_payload_original_esp32(self):
        pet, p = converter_payload(
            {"temperatura": 31.2, "umidade": 64, "luminosidade": 1800}, "PET-001"
        )
        self.assertEqual(pet, "PET-001")
        self.assertEqual(p["temperatura_c"], 31.2)
        self.assertEqual(p["origem"], "esp32_mqtt_recebimento")

    def test_payload_identificado(self):
        pet, p = converter_payload(
            {
                "pet_id": "OUTRO",
                "temperatura_c": 25,
                "umidade_percentual": 50,
                "luminosidade": 1000,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            "PET-001",
        )
        self.assertEqual(pet, "OUTRO")
        self.assertEqual(p["origem"], "esp32_mqtt")

    def test_payload_invalido_recusado(self):
        for payload in ([], {}, {"temperatura": 30, "umidade": 300, "luminosidade": 1}):
            with self.assertRaises(ValueError):
                converter_payload(payload, "PET-001")

    def test_movimento_zera_tempo_parado(self):
        m = BehaviorMetrics()
        m.still_time = 100
        m.update(True, "agua")
        self.assertEqual(m.to_dict()["tempo_parado_seg"], 0)
        self.assertEqual(m.get_alert(), "Status normal")

    def test_webcam_envia_metricas_sem_dias(self):
        with (
            patch.dict(os.environ, {"CLYVO_ENVIAR_API": "1"}),
            patch("integracao.visao.APIClient") as client,
        ):
            enviar_comportamento("normal", {"movimentos": 10})
            args = client.return_value.chamar.call_args.args
            self.assertEqual(args[2]["classe"], "normal")
            self.assertNotIn("dias_persistentes", args[2])

    def test_modelo_ausente_nao_envia_classe_invalida(self):
        with (
            patch.dict(os.environ, {"CLYVO_ENVIAR_API": "1"}),
            patch("integracao.visao.APIClient") as client,
        ):
            enviar_comportamento("modelo_nao_treinado", {})
            client.assert_not_called()
