"""Persistência SQLite. Cada operação abre sua própria conexão."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone, timedelta


class Banco:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.conectar() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS pets (
                    pet_id TEXT PRIMARY KEY, prontuario TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS leituras (
                    id INTEGER PRIMARY KEY, pet_id TEXT NOT NULL REFERENCES pets(pet_id),
                    tipo TEXT NOT NULL, timestamp TEXT NOT NULL, payload TEXT NOT NULL,
                    UNIQUE(pet_id, tipo, timestamp));
                CREATE INDEX IF NOT EXISTS idx_leituras ON leituras(pet_id,tipo,timestamp DESC);
                CREATE TABLE IF NOT EXISTS recomendacoes (
                    id INTEGER PRIMARY KEY, pet_id TEXT NOT NULL REFERENCES pets(pet_id),
                    timestamp TEXT NOT NULL, payload TEXT NOT NULL);
            """)

    @contextmanager
    def conectar(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def salvar_pet(self, payload):
        with self.conectar() as db:
            db.execute(
                "INSERT INTO pets VALUES (?,?) ON CONFLICT(pet_id) DO UPDATE SET prontuario=excluded.prontuario",
                (payload["pet_id"], json.dumps(payload, ensure_ascii=False)),
            )

    def listar_pets(self):
        with self.conectar() as db:
            return [
                json.loads(r[0])
                for r in db.execute("SELECT prontuario FROM pets ORDER BY pet_id")
            ]

    def obter_pet(self, pet_id):
        with self.conectar() as db:
            row = db.execute(
                "SELECT prontuario FROM pets WHERE pet_id=?", (pet_id,)
            ).fetchone()
        if not row:
            raise KeyError("Pet não encontrado. Cadastre o prontuário primeiro.")
        return json.loads(row[0])

    def leitura(self, pet_id, tipo, payload):
        self.obter_pet(pet_id)
        with self.conectar() as db:
            # Reenvios do mesmo evento não duplicam o histórico.
            db.execute(
                "INSERT OR IGNORE INTO leituras(pet_id,tipo,timestamp,payload) VALUES (?,?,?,?)",
                (
                    pet_id,
                    tipo,
                    payload["timestamp"],
                    json.dumps(payload, ensure_ascii=False),
                ),
            )

    def leituras(self, pet_id, tipo, limite=100):
        with self.conectar() as db:
            rows = db.execute(
                "SELECT payload FROM leituras WHERE pet_id=? AND tipo=? ORDER BY timestamp DESC,id DESC LIMIT ?",
                (pet_id, tipo, limite),
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def dias_persistentes(self, pet_id, classe, ultimo_timestamp):
        """Conta dias consecutivos usando apenas a última observação de cada dia UTC."""
        query = """
            SELECT l.timestamp, l.payload
            FROM leituras AS l
            JOIN (
                SELECT MAX(timestamp) AS timestamp
                FROM leituras
                WHERE pet_id = ? AND tipo = 'comportamento'
                GROUP BY substr(timestamp, 1, 10)
            ) AS ultimas ON l.timestamp = ultimas.timestamp
            WHERE l.pet_id = ? AND l.tipo = 'comportamento'
            ORDER BY l.timestamp DESC
        """
        esperado = datetime.fromisoformat(ultimo_timestamp).date()
        count = 0
        with self.conectar() as db:
            for row in db.execute(query, (pet_id, pet_id)):
                dia = datetime.fromisoformat(row["timestamp"]).date()
                if dia != esperado or json.loads(row["payload"])["classe"] != classe:
                    break
                count += 1
                esperado -= timedelta(days=1)
        return count

    def salvar_recomendacao(self, pet_id, payload):
        with self.conectar() as db:
            cursor = db.execute(
                "INSERT INTO recomendacoes(pet_id,timestamp,payload) VALUES (?,?,?)",
                (
                    pet_id,
                    datetime.now(timezone.utc).isoformat(),
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            return cursor.lastrowid

    def recomendacoes(self, pet_id, limite=50):
        self.obter_pet(pet_id)
        with self.conectar() as db:
            rows = db.execute(
                "SELECT id,timestamp,payload FROM recomendacoes WHERE pet_id=? ORDER BY id DESC LIMIT ?",
                (pet_id, limite),
            ).fetchall()
        return [
            dict(json.loads(r["payload"]), id=r["id"], gerada_em=r["timestamp"])
            for r in rows
        ]
