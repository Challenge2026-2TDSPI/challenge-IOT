from datetime import datetime, timezone
from ia.motor_regras import analisar_prontuario
from ia.groq_client import gerar
from api import validacao as v


class Servico:
    def __init__(self, banco, gerador=gerar):
        self.banco = banco
        self.gerador = gerador

    def contexto(self, pet_id):
        context = self.banco.obter_pet(pet_id)
        avisos = []
        now = datetime.now(timezone.utc)
        for tipo, idade_maxima in (("ambiente", 900), ("comportamento", 86400)):
            readings = self.banco.leituras(pet_id, tipo, 1)
            context[tipo] = readings[0] if readings else {}
            if not readings:
                avisos.append(f"{tipo}: nenhuma leitura recebida.")
            elif (
                now - datetime.fromisoformat(readings[0]["timestamp"])
            ).total_seconds() > idade_maxima:
                avisos.append(
                    f"{tipo}: leitura desatualizada; excluída da análise atual."
                )
                context[tipo]["desatualizado"] = True
            if tipo == "comportamento" and readings:
                context[tipo]["dias_persistentes"] = self.banco.dias_persistentes(
                    pet_id, readings[0]["classe"], readings[0]["timestamp"]
                )
        context["avisos_dados"] = avisos
        return context

    def recomendar(self, pet_id):
        context = self.contexto(pet_id)
        entrada = dict(context)
        for tipo in ("ambiente", "comportamento"):
            if context[tipo].get("desatualizado"):
                entrada[tipo] = {}
        result = analisar_prontuario(entrada)
        result.update(self.gerador(result))
        result.pop("mensagem_padrao", None)
        result["avisos_dados"] = context["avisos_dados"]
        result["contexto_utilizado"] = entrada
        result["id"] = self.banco.salvar_recomendacao(pet_id, result)
        return result

    def despachar(self, metodo, partes, payload):
        if partes == ["api", "health"] and metodo == "GET":
            return 200, {"status": "ok"}
        if partes == ["api", "pets"]:
            if metodo == "GET":
                return 200, self.banco.listar_pets()
            if metodo == "POST":
                pet = v.prontuario(payload)
                self.banco.salvar_pet(pet)
                return 200, pet
        if len(partes) == 4 and partes[:2] == ["api", "pets"]:
            pet_id = v.pet_id(partes[2])
            recurso = partes[3]
            if recurso == "contexto" and metodo == "GET":
                return 200, self.contexto(pet_id)
            if recurso in ("ambiente", "comportamento"):
                if metodo == "POST":
                    leitura = getattr(v, recurso)(payload)
                    self.banco.leitura(pet_id, recurso, leitura)
                    return 201, leitura
                if metodo == "GET":
                    self.banco.obter_pet(pet_id)
                    return 200, self.banco.leituras(pet_id, recurso)
            if recurso == "recomendacoes":
                if metodo == "POST":
                    return 201, self.recomendar(pet_id)
                if metodo == "GET":
                    return 200, self.banco.recomendacoes(pet_id)
        return 404, {"erro": "Rota não encontrada."}
