from config import ROOT, DATA_DIR

CAMERA_INDEX = 0

MIN_CONTOUR_AREA = 1200

CSV_INTERVAL_SECONDS = 5

DATA_FILE_PATH = str(DATA_DIR / "comportamento.csv")

TRAINING_DATA_FILE_PATH = str(ROOT / "ia/dados/treino.csv")

MODEL_FILE_PATH = str(DATA_DIR / "modelo_comportamento.pkl")

WINDOW_NAME = "Clyvo Pet Monitor - Vision AI"

REGIONS = {
    "agua": {"x": 40, "y": 300, "w": 160, "h": 130},
    "racao": {"x": 230, "y": 300, "w": 160, "h": 130},
    "cama": {"x": 420, "y": 180, "w": 180, "h": 160},
}

FEATURE_COLUMNS = [
    "tempo_parado_seg",
    "tempo_agua_seg",
    "tempo_racao_seg",
    "tempo_cama_seg",
    "visitas_agua",
    "visitas_racao",
    "visitas_cama",
    "movimentos",
]

TARGET_COLUMN = "classe"
