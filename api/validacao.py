"""Contratos de entrada comuns à API e aos testes."""

from datetime import datetime, timezone, date
import math
import re


class EntradaInvalida(ValueError):
    pass


def objeto(value):
    if not isinstance(value, dict):
        raise EntradaInvalida("O corpo deve ser um objeto JSON.")
    return value


def texto(value, campo, maximo=120):
    if not isinstance(value, str) or not value.strip() or len(value) > maximo:
        raise EntradaInvalida(f"{campo}: informe texto de 1 a {maximo} caracteres.")
    return value.strip()


def pet_id(value):
    value = texto(value, "pet_id", 60)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise EntradaInvalida("pet_id: use letras, números, hífen ou sublinhado.")
    return value


def numero(value, campo, minimo, maximo, inteiro=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EntradaInvalida(f"{campo}: informe um número.")
    if not math.isfinite(value) or not minimo <= value <= maximo:
        raise EntradaInvalida(f"{campo}: valor fora da faixa {minimo} a {maximo}.")
    if inteiro and int(value) != value:
        raise EntradaInvalida(f"{campo}: informe um inteiro.")
    return int(value) if inteiro else float(value)


def data(value, campo):
    try:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError()
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        raise EntradaInvalida(f"{campo}: use AAAA-MM-DD.") from None


def timestamp(value):
    try:
        if not isinstance(value, str):
            raise ValueError()
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError()
        if (dt - datetime.now(timezone.utc)).total_seconds() > 300:
            raise ValueError()
        return dt.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError):
        raise EntradaInvalida(
            "timestamp: use ISO 8601 com fuso, sem data futura."
        ) from None


def ambiente(payload):
    p = objeto(payload)
    return {
        "temperatura_c": numero(p.get("temperatura_c"), "temperatura_c", -40, 80),
        "umidade_percentual": numero(
            p.get("umidade_percentual"), "umidade_percentual", 0, 100
        ),
        "luminosidade": numero(p.get("luminosidade"), "luminosidade", 0, 4095, True),
        "timestamp": timestamp(p.get("timestamp")),
        "origem": texto(p.get("origem"), "origem"),
    }


def comportamento(payload):
    p = objeto(payload)
    if p.get("classe") not in ("normal", "baixa_atividade", "agitacao"):
        raise EntradaInvalida("classe: use normal, baixa_atividade ou agitacao.")
    result = {key: p[key] for key in ("classe",)}
    result.update(
        timestamp=timestamp(p.get("timestamp")), origem=texto(p.get("origem"), "origem")
    )
    metrics = objeto(p.get("metricas", {}))
    result["metricas"] = {}
    for key in (
        "tempo_parado_seg",
        "tempo_agua_seg",
        "tempo_racao_seg",
        "tempo_cama_seg",
        "visitas_agua",
        "visitas_racao",
        "visitas_cama",
        "movimentos",
    ):
        if key in metrics:
            result["metricas"][key] = numero(metrics[key], key, 0, 1_000_000_000)
    # dias_persistentes nunca é aceito do dispositivo: é calculado pelo histórico.
    return result


def prontuario(payload):
    p = objeto(payload)
    result = {
        "pet_id": pet_id(p.get("pet_id")),
        "nome": texto(p.get("nome"), "nome"),
        "especie": texto(p.get("especie"), "especie"),
        "idade_anos": numero(p.get("idade_anos"), "idade_anos", 0, 100),
    }
    for key in ("condicoes", "medicamentos"):
        values = p.get(key, [])
        if not isinstance(values, list) or len(values) > 50:
            raise EntradaInvalida(f"{key}: informe lista de até 50 textos.")
        result[key] = [texto(v, key, 200) for v in values]
    vacinas = p.get("vacinas")
    if not isinstance(vacinas, list) or len(vacinas) > 100:
        raise EntradaInvalida("vacinas: informe lista de até 100 objetos.")
    result["vacinas"] = []
    for v in vacinas:
        objeto(v)
        vaccine = {
            "tipo": texto(v.get("tipo"), "tipo"),
            "proxima_dose": data(v.get("proxima_dose"), "proxima_dose").isoformat(),
        }
        if v.get("ultima_aplicacao"):
            dt = data(v["ultima_aplicacao"], "ultima_aplicacao")
            if dt > date.today() or dt > date.fromisoformat(vaccine["proxima_dose"]):
                raise EntradaInvalida("Datas da vacina inconsistentes.")
            vaccine["ultima_aplicacao"] = dt.isoformat()
        result["vacinas"].append(vaccine)
    consulta = objeto(p.get("ultima_consulta"))
    dt = data(consulta.get("data"), "ultima_consulta.data")
    if dt > date.today():
        raise EntradaInvalida("A última consulta não pode estar no futuro.")
    result["ultima_consulta"] = {"data": dt.isoformat()}
    if consulta.get("motivo"):
        result["ultima_consulta"]["motivo"] = texto(consulta["motivo"], "motivo", 300)
    # Leituras são recebidas nas rotas próprias; não vêm embutidas no cadastro.
    return result
