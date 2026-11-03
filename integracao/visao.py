"""Envia a classe e métricas da webcam, sem imagens, à API."""

import os
from datetime import datetime, timezone
from integracao.api_client import APIClient


def enviar_comportamento(classe, metricas):
    if classe not in ("normal", "baixa_atividade", "agitacao"):
        return
    if os.getenv("CLYVO_ENVIAR_API", "1") != "1":
        return
    pet = os.getenv("CLYVO_PET_ID", "PET-001")
    APIClient(timeout=3).chamar(
        "POST",
        f"/api/pets/{pet}/comportamento",
        {
            "classe": str(classe),
            "metricas": metricas,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "origem": "webcam_opencv_sklearn",
        },
    )
