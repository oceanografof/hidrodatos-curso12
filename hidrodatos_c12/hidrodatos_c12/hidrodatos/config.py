"""
Configuración central del pipeline HidroDatos · Curso 12.

Todas las credenciales se leen de variables de entorno (nunca del código):
    PG_URL          postgresql+psycopg2://usuario@host:5432/hidrodatos
    METEO_API_KEY   clave de la API de la red meteorológica (S4)
    METEO_URL       URL base de la API S4       (por defecto http://localhost:8100/v1)
    OGC_URL         URL base del OGC API S5     (por defecto http://localhost:8200)
    HD_DATOS        carpeta con los archivos fuente (por defecto ./datos)
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DATOS = Path(os.environ.get("HD_DATOS", RAIZ / "datos"))
SALIDAS = RAIZ / "salidas"
SALIDAS.mkdir(exist_ok=True)

METEO_URL = os.environ.get("METEO_URL", "http://localhost:8100/v1")
OGC_URL = os.environ.get("OGC_URL", "http://localhost:8200")

CRS_TRABAJO = 32617          # UTM 17N: un solo CRS de trabajo para unir y medir
CRS_WEB = 4326               # WGS84 / CRS84 para publicar en la web
ZONA_HORARIA = "America/Panama"

# Umbrales de conciliación (Estudio de Caso, Paso 4)
UMBRAL_R2 = 0.90             # similitud de nombre + tipo + misma fecha de instalación
UMBRAL_R3_SIM = 0.80         # similitud mínima para la regla espacial
UMBRAL_R3_DIST = 50.0        # metros
UMBRAL_R4_DIST = 100.0       # homónimo con fecha distinta a menos de 100 m → revisión manual
UMBRAL_ESTACION_M = 50.0     # S4/S3 ↔ S1: misma estación si está a menos de 50 m


def pg_url() -> str:
    url = os.environ.get("PG_URL")
    if not url:
        raise RuntimeError("Defina la variable de entorno PG_URL (vea .env.example)")
    return url


def motor():
    from sqlalchemy import create_engine
    return create_engine(pg_url(), future=True)
