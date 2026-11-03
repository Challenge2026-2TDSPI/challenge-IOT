"""Regressão da priorização e validação do motor de regras."""

import unittest
from datetime import date
from ia.motor_regras import DadosInvalidosError, analisar_prontuario


class MotorRegrasTest(unittest.TestCase):
    def setUp(self):
        self.prontuario = {
            "pet_id": "PET-001",
            "nome": "Luna",
            "condicoes": ["sobrepeso"],
            "vacinas": [{"tipo": "polivalente", "proxima_dose": "2026-09-14"}],
            "ultima_consulta": {"data": "2025-10-10"},
            "comportamento": {"classe": "baixa_atividade", "dias_persistentes": 3},
            "ambiente": {"temperatura_c": 31.2, "umidade_percentual": 64},
        }

    def test_comportamento_tem_prioridade_sobre_alertas_menores(self):
        result = analisar_prontuario(self.prontuario, date(2026, 9, 11))
        self.assertEqual(result["prioridade"], "alta")
        self.assertEqual(result["codigo_regra"], "COMPORTAMENTO_PERSISTENTE_001")
        self.assertIn("VACINA_PROXIMA_001", result["regras_acionadas"])
        self.assertIn("TEMPERATURA_ELEVADA_001", result["regras_acionadas"])

    def test_campos_obrigatorios_sao_validados(self):
        del self.prontuario["pet_id"]
        with self.assertRaises(DadosInvalidosError):
            analisar_prontuario(self.prontuario)


class AcoesContextuaisTest(unittest.TestCase):
    def contexto(self, temperatura=36):
        return {
            'pet_id': 'PET-001', 'nome': 'Luna', 'condicoes': [],
            'vacinas': [], 'ultima_consulta': {'data': '2026-10-01'},
            'comportamento': {'classe': 'normal', 'dias_persistentes': 1},
            'ambiente': {'temperatura_c': temperatura, 'umidade_percentual': 60},
        }

    def analisar(self, contexto):
        return analisar_prontuario(contexto, date(2026, 10, 30))

    def test_calor_isolado_nao_encaminha_clinica(self):
        for temperatura in (30, 34.9, 35, 36, 40):
            with self.subTest(temperatura=temperatura):
                result = self.analisar(self.contexto(temperatura))
                self.assertNotIn('clínica', result['acao_sugerida'])
                self.assertIn('sensor', result['acao_sugerida'])
                self.assertIn('ventilação', result['acao_sugerida'])
                self.assertIn('água', result['acao_sugerida'])
                self.assertIn('não é uma medição corporal', result['evidencias'][0])
                self.assertTrue(all(o['categoria'] == 'ambiente' for o in result['orientacoes']))

    def test_prioridade_alta_nao_define_acao_clinica(self):
        result = self.analisar(self.contexto())
        self.assertEqual(result['prioridade'], 'alta')
        self.assertNotIn('clínica', result['acao_sugerida'])

    def test_condicao_registrada_sem_alteracao_nao_cria_encaminhamento(self):
        context = self.contexto()
        context['condicoes'] = ['sobrepeso']
        self.assertNotIn('clínica', self.analisar(context)['acao_sugerida'])

    def test_calor_com_baixa_atividade_mantem_acoes_separadas(self):
        context = self.contexto()
        context['condicoes'] = ['sobrepeso']
        context['comportamento'] = {'classe': 'baixa_atividade', 'dias_persistentes': 3}
        result = self.analisar(context)
        acoes = {o['categoria']: o['acao_sugerida'] for o in result['orientacoes']}
        self.assertIn('clínica', acoes['comportamento'])
        self.assertIn('baixa atividade persistente', acoes['comportamento'])
        self.assertNotIn('clínica', acoes['ambiente'])
        self.assertIn(acoes['comportamento'], result['acao_sugerida'])
        self.assertIn(acoes['ambiente'], result['acao_sugerida'])

    def test_calor_com_vacina_atrasada_mantem_motivo_do_contato(self):
        context = self.contexto()
        context['vacinas'] = [{'tipo': 'polivalente', 'proxima_dose': '2026-10-20'}]
        result = self.analisar(context)
        acoes = {o['categoria']: o['acao_sugerida'] for o in result['orientacoes']}
        self.assertIn('regularização da vacinação', acoes['vacinacao'])
        self.assertNotIn('clínica', acoes['ambiente'])

    def test_umidade_isolada_recebe_acao_ambiental(self):
        context = self.contexto(25)
        context['ambiente']['umidade_percentual'] = 85
        result = self.analisar(context)
        self.assertEqual(result['orientacoes'][0]['categoria'], 'ambiente')
        self.assertIn('umidade', result['acao_sugerida'])
        self.assertNotIn('clínica', result['acao_sugerida'])

    def test_consulta_preventiva_recebe_agendamento_de_rotina(self):
        context = self.contexto(25)
        context['ultima_consulta']['data'] = '2025-01-01'
        result = self.analisar(context)
        self.assertEqual(result['acao_sugerida'], 'agendar uma consulta preventiva de rotina')

    def test_rotina_continua_sem_alerta(self):
        result = self.analisar(self.contexto(29.9))
        self.assertEqual(result['acao_sugerida'], 'manter o acompanhamento preventivo')
        self.assertEqual(result['orientacoes'][0]['categoria'], 'rotina')
