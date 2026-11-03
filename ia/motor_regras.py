"""Prioriza cuidados a partir do prontuário e das observações consolidadas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any


NIVEIS = {"baixa": 1, "media": 2, "alta": 3, "critica": 4}


class DadosInvalidosError(ValueError):
    """Indica que o prontuário não possui a estrutura mínima esperada."""


@dataclass(frozen=True)
class RegraAcionada:
    codigo: str
    prioridade: str
    evidencia: str
    categoria: str
    acao_sugerida: str


def _converter_data(valor: str, campo: str) -> date:
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except (TypeError, ValueError) as erro:
        raise DadosInvalidosError(
            f"O campo '{campo}' deve usar o formato AAAA-MM-DD."
        ) from erro


def validar_prontuario(prontuario: dict[str, Any]) -> None:
    """Valida a estrutura mínima do contexto usado pelas regras."""

    campos_obrigatorios = (
        "pet_id",
        "nome",
        "vacinas",
        "ultima_consulta",
        "comportamento",
        "ambiente",
    )
    ausentes = [campo for campo in campos_obrigatorios if campo not in prontuario]
    if ausentes:
        raise DadosInvalidosError(
            "Campos obrigatórios ausentes: " + ", ".join(ausentes)
        )

    if not isinstance(prontuario["vacinas"], list):
        raise DadosInvalidosError("O campo 'vacinas' deve ser uma lista.")

    if not isinstance(prontuario["ultima_consulta"], dict):
        raise DadosInvalidosError("O campo 'ultima_consulta' deve ser um objeto.")

    if not isinstance(prontuario["comportamento"], dict):
        raise DadosInvalidosError("O campo 'comportamento' deve ser um objeto.")

    if not isinstance(prontuario["ambiente"], dict):
        raise DadosInvalidosError("O campo 'ambiente' deve ser um objeto.")


def _avaliar_comportamento(prontuario: dict[str, Any]) -> list[RegraAcionada]:
    comportamento = prontuario["comportamento"]
    classe = comportamento.get("classe")
    dias = int(comportamento.get("dias_persistentes", 0))
    condicoes = prontuario.get("condicoes", [])

    if classe == "baixa_atividade" and dias >= 3 and condicoes:
        return [
            RegraAcionada(
                codigo="COMPORTAMENTO_PERSISTENTE_001",
                categoria="comportamento",
                acao_sugerida="entrar em contato com a clínica para avaliar a baixa atividade persistente, considerando o histórico do pet",
                prioridade="alta",
                evidencia=f"baixa atividade registrada por {dias} dias",
            )
        ]

    if classe == "baixa_atividade" and dias >= 3:
        return [
            RegraAcionada(
                codigo="COMPORTAMENTO_PERSISTENTE_002",
                categoria="comportamento",
                acao_sugerida="acompanhar a atividade do pet e consultar a clínica se a alteração persistir",
                prioridade="media",
                evidencia=f"baixa atividade registrada por {dias} dias",
            )
        ]

    if classe == "agitacao" and dias >= 3:
        return [
            RegraAcionada(
                codigo="AGITACAO_PERSISTENTE_001",
                categoria="comportamento",
                acao_sugerida="acompanhar a agitação do pet e consultar a clínica se a alteração persistir",
                prioridade="media",
                evidencia=f"agitação registrada por {dias} dias",
            )
        ]

    return []


def _avaliar_vacinas(
    prontuario: dict[str, Any], data_referencia: date
) -> list[RegraAcionada]:
    regras: list[RegraAcionada] = []

    for indice, vacina in enumerate(prontuario["vacinas"]):
        if not isinstance(vacina, dict) or "proxima_dose" not in vacina:
            raise DadosInvalidosError(
                f"A vacina de índice {indice} não possui 'proxima_dose'."
            )

        tipo = vacina.get("tipo", "não identificada")
        proxima_dose = _converter_data(
            vacina["proxima_dose"], f"vacinas[{indice}].proxima_dose"
        )
        dias = (proxima_dose - data_referencia).days

        if dias < 0:
            regras.append(
                RegraAcionada(
                    codigo="VACINA_ATRASADA_001",
                    categoria="vacinacao",
                    acao_sugerida="agendar com a clínica a regularização da vacinação",
                    prioridade="alta",
                    evidencia=f"vacina {tipo} atrasada há {abs(dias)} dias",
                )
            )
        elif dias == 0:
            regras.append(
                RegraAcionada(
                    codigo="VACINA_PROXIMA_001",
                    categoria="vacinacao",
                    acao_sugerida="conferir a carteira de vacinação e programar a próxima dose com a clínica",
                    prioridade="alta",
                    evidencia=f"vacina {tipo} com dose prevista para hoje",
                )
            )
        elif dias <= 7:
            regras.append(
                RegraAcionada(
                    codigo="VACINA_PROXIMA_001",
                    categoria="vacinacao",
                    acao_sugerida="conferir a carteira de vacinação e programar a próxima dose com a clínica",
                    prioridade="media",
                    evidencia=f"vacina {tipo} prevista para daqui a {dias} dias",
                )
            )

    return regras


def _avaliar_consulta(
    prontuario: dict[str, Any], data_referencia: date
) -> list[RegraAcionada]:
    valor = prontuario["ultima_consulta"].get("data")
    if not valor:
        raise DadosInvalidosError("A última consulta deve possuir o campo 'data'.")

    ultima_consulta = _converter_data(valor, "ultima_consulta.data")
    dias = (data_referencia - ultima_consulta).days

    if dias >= 365:
        return [
            RegraAcionada(
                codigo="CONSULTA_PREVENTIVA_001",
                categoria="consulta",
                acao_sugerida="agendar uma consulta preventiva de rotina",
                prioridade="media",
                evidencia=f"última consulta registrada há {dias} dias",
            )
        ]
    return []


def _avaliar_ambiente(prontuario: dict[str, Any]) -> list[RegraAcionada]:
    ambiente = prontuario["ambiente"]
    regras: list[RegraAcionada] = []

    temperatura = ambiente.get("temperatura_c")
    if temperatura is not None:
        temperatura = float(temperatura)
        if temperatura >= 35:
            regras.append(
                RegraAcionada(
                    codigo="TEMPERATURA_ELEVADA_002",
                    categoria="ambiente",
                    acao_sugerida="conferir a leitura e o posicionamento do sensor, reduzir a exposição ao calor, melhorar a ventilação, manter água disponível e observar o pet",
                    prioridade="alta",
                    evidencia=f"temperatura do ambiente de {temperatura:.1f} °C (não é uma medição corporal)",
                )
            )
        elif temperatura >= 30:
            regras.append(
                RegraAcionada(
                    codigo="TEMPERATURA_ELEVADA_001",
                    categoria="ambiente",
                    acao_sugerida="conferir a leitura e o posicionamento do sensor, reduzir a exposição ao calor, melhorar a ventilação, manter água disponível e observar o pet",
                    prioridade="media",
                    evidencia=f"temperatura do ambiente de {temperatura:.1f} °C (não é uma medição corporal)",
                )
            )

    umidade = ambiente.get("umidade_percentual")
    if umidade is not None:
        umidade = float(umidade)
        if umidade < 30 or umidade > 75:
            regras.append(
                RegraAcionada(
                    codigo="UMIDADE_FORA_FAIXA_001",
                    categoria="ambiente",
                    acao_sugerida="conferir a leitura do sensor e as condições de umidade e ventilação do ambiente",
                    prioridade="baixa",
                    evidencia=f"umidade ambiental de {umidade:.1f}%",
                )
            )

    return regras


def _mensagem_padrao(
    nome: str, prioridade: str, evidencias: list[str], acao: str
) -> str:
    resumo = "; ".join(evidencias)
    return (
        f"{nome}: identificamos os seguintes pontos de atenção: {resumo}. "
        f"A prioridade é {prioridade}. Recomendamos {acao}. "
        "Esta orientação é informativa e não representa um diagnóstico."
    )


def analisar_prontuario(
    prontuario: dict[str, Any], data_referencia: date | None = None
) -> dict[str, Any]:
    """Aplica as regras e devolve a recomendação estruturada."""

    validar_prontuario(prontuario)
    referencia = data_referencia or date.today()

    regras = [
        *_avaliar_comportamento(prontuario),
        *_avaliar_vacinas(prontuario, referencia),
        *_avaliar_consulta(prontuario, referencia),
        *_avaliar_ambiente(prontuario),
    ]

    if not regras:
        regras = [
            RegraAcionada(
                codigo="ACOMPANHAMENTO_ROTINA_001",
                categoria="rotina",
                acao_sugerida="manter o acompanhamento preventivo",
                prioridade="baixa",
                evidencia="nenhum ponto de atenção identificado pelas regras atuais",
            )
        ]

    prioridade = max(regras, key=lambda regra: NIVEIS[regra.prioridade]).prioridade
    regra_principal = next(regra for regra in regras if regra.prioridade == prioridade)
    evidencias = [regra.evidencia for regra in regras]
    orientacoes = [
        {
            "codigo_regra": regra.codigo,
            "categoria": regra.categoria,
            "prioridade": regra.prioridade,
            "evidencia": regra.evidencia,
            "acao_sugerida": regra.acao_sugerida,
        }
        for regra in sorted(regras, key=lambda item: NIVEIS[item.prioridade], reverse=True)
    ]
    acao = "; ".join(dict.fromkeys(item["acao_sugerida"] for item in orientacoes))

    return {
        "pet_id": prontuario["pet_id"],
        "data_referencia": referencia.isoformat(),
        "prioridade": prioridade,
        "codigo_regra": regra_principal.codigo,
        "regras_acionadas": [regra.codigo for regra in regras],
        "evidencias": evidencias,
        "acao_sugerida": acao,
        "orientacoes": orientacoes,
        "mensagem_padrao": _mensagem_padrao(
            prontuario["nome"], prioridade, evidencias, acao
        ),
        "aviso": (
            "A recomendação oferece apoio informativo e não substitui "
            "avaliação veterinária."
        ),
    }
