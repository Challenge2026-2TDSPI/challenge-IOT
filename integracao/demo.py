"""Cenários simulados reproduzíveis. Datas relativas à execução."""

from datetime import datetime, timezone, timedelta, date
from integracao.api_client import APIClient

CENARIOS = {
    "rotina": "Rotina sem alertas",
    "baixa_atividade": "Baixa atividade persistente e condição registrada",
    "vacina_atrasada": "Vacina atrasada",
    "calor": "Ambiente quente",
}


def carregar_cenario(nome, client=None):
    if nome not in CENARIOS:
        raise ValueError("Cenário inexistente.")
    client = client or APIClient()
    today = date.today()
    now = datetime.now(timezone.utc)
    pet_id = "DEMO-" + nome.upper().replace("_", "-")
    pet = {
        "pet_id": pet_id,
        "nome": "Luna (demonstração)",
        "especie": "canina",
        "idade_anos": 6,
        "condicoes": ["sobrepeso em acompanhamento"]
        if nome == "baixa_atividade"
        else [],
        "medicamentos": [],
        "vacinas": [
            {
                "tipo": "polivalente",
                "ultima_aplicacao": (today - timedelta(days=365)).isoformat(),
                "proxima_dose": (
                    today + timedelta(days=-10 if nome == "vacina_atrasada" else 90)
                ).isoformat(),
            }
        ],
        "ultima_consulta": {"data": (today - timedelta(days=40)).isoformat()},
    }
    client.chamar("POST", "/api/pets", pet)
    prefix = f"/api/pets/{pet_id}"
    client.chamar(
        "POST",
        prefix + "/ambiente",
        {
            "temperatura_c": 36 if nome == "calor" else 25,
            "umidade_percentual": 60,
            "luminosidade": 1800,
            "timestamp": now.isoformat(),
            "origem": "simulacao",
        },
    )
    for days in range(2 if nome == "baixa_atividade" else 0, -1, -1):
        client.chamar(
            "POST",
            prefix + "/comportamento",
            {
                "classe": "baixa_atividade" if nome == "baixa_atividade" else "normal",
                "timestamp": (now - timedelta(days=days)).isoformat(),
                "origem": "simulacao",
                "metricas": {
                    "movimentos": 2 if nome == "baixa_atividade" else 30,
                    "tempo_parado_seg": 50,
                },
            },
        )
    return pet_id


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("--cenario", choices=CENARIOS, default="baixa_atividade")
    args = parser.parse_args()
    client = APIClient()
    pet_id = carregar_cenario(args.cenario, client)
    print(
        json.dumps(
            client.chamar("POST", f"/api/pets/{pet_id}/recomendacoes", {}),
            ensure_ascii=False,
            indent=2,
        )
    )
