"""Treina o classificador de comportamento e salva sua avaliação local."""

import json
import math
import pickle
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier

from .config import (
    FEATURE_COLUMNS,
    MODEL_FILE_PATH,
    TARGET_COLUMN,
    TRAINING_DATA_FILE_PATH,
)


def train_model():
    dataset = pd.read_csv(TRAINING_DATA_FILE_PATH)
    required = FEATURE_COLUMNS + [TARGET_COLUMN]
    missing = set(required) - set(dataset.columns)
    if missing:
        raise ValueError("Colunas ausentes: " + ", ".join(sorted(missing)))
    if dataset[required].isna().any().any():
        raise ValueError("O dataset contém valores ausentes.")
    counts = dataset[TARGET_COLUMN].value_counts()
    if set(counts.index) != {"normal", "baixa_atividade", "agitacao"}:
        raise ValueError("O dataset deve conter as três classes de comportamento.")
    if counts.min() < 2 or math.ceil(len(dataset) * 0.25) < len(counts):
        raise ValueError(
            "Amostras insuficientes para a divisão estratificada de treino e teste."
        )

    x_train, x_test, y_train, y_test = train_test_split(
        dataset[FEATURE_COLUMNS],
        dataset[TARGET_COLUMN],
        test_size=0.25,
        random_state=42,
        stratify=dataset[TARGET_COLUMN],
    )
    model = DecisionTreeClassifier(random_state=42).fit(x_train, y_train)
    predictions = model.predict(x_test)
    report = {
        "total_amostras": len(dataset),
        "amostras_treino": len(x_train),
        "amostras_teste": len(x_test),
        "random_state": 42,
        "acuracia_holdout": accuracy_score(y_test, predictions),
        "classes": classification_report(
            y_test, predictions, output_dict=True, zero_division=0
        ),
    }
    model_path = Path(MODEL_FILE_PATH)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    with model_path.open("wb") as file:
        pickle.dump(model, file)
    model_path.with_name("avaliacao_modelo.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Modelo salvo em {model_path}")
    print(f"Acurácia no holdout: {report['acuracia_holdout']:.2%}")
    return report


if __name__ == "__main__":
    train_model()
