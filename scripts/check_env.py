import importlib
import sys

mods = [
    "django", "rest_framework", "corsheaders", "rest_framework_simplejwt",
    "channels", "xgboost", "sentence_transformers", "PIL", "psycopg2",
    "pandas", "scipy", "daphne", "dotenv", "joblib", "sklearn", "cv2",
    "numpy", "filters",
]
for m in mods:
    name = "django_filters" if m == "filters" else m
    try:
        mod = importlib.import_module(name)
        print(f"{name:28s} OK      {getattr(mod, '__version__', '')}")
    except Exception as exc:  # noqa: BLE001
        print(f"{name:28s} MISSING {type(exc).__name__}")
print("python", sys.version)
