"""Registro local das métricas capturadas pela câmera."""

import csv
from datetime import datetime, timezone
from pathlib import Path


class CSVLogger:
    headers = [
        "timestamp",
        "regiao_atual",
        "status",
        "tempo_parado_seg",
        "tempo_agua_seg",
        "tempo_racao_seg",
        "tempo_cama_seg",
        "visitas_agua",
        "visitas_racao",
        "visitas_cama",
        "movimentos",
    ]

    def __init__(self, file_path):
        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            with self.file_path.open("w", newline="", encoding="utf-8") as file:
                csv.writer(file).writerow(self.headers)

    def save(self, data):
        row = [datetime.now(timezone.utc).isoformat()]
        row.extend(data[field] for field in self.headers[1:])
        with self.file_path.open("a", newline="", encoding="utf-8") as file:
            csv.writer(file).writerow(row)
