"""Funciones comunes: limpieza de texto, coordenadas GMS, fechas, carga rápida a PostgreSQL y registro de resultados."""
import io
import json
import re
import unicodedata
from datetime import datetime

import pandas as pd

from .config import SALIDAS

try:
    from rapidfuzz.fuzz import ratio as _ratio

    def similitud(a: str, b: str) -> float:
        return round(_ratio(a or "", b or "") / 100.0, 4)
except ImportError:  # respaldo con la biblioteca estándar
    from difflib import SequenceMatcher

    def similitud(a: str, b: str) -> float:
        return round(SequenceMatcher(None, a or "", b or "").ratio(), 4)


# ----------------------------------------------------------------------------- texto
def normalizar(texto) -> str:
    """Regla de estandarización de nombres: MAYÚSCULAS, sin tildes, sin signos, sin espacios dobles."""
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return ""
    s = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    s = s.upper()
    s = re.sub(r"[^A-Z0-9() ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


ABREVIATURAS = {r"\bR\b": "RIO", r"\bQDA\b": "QUEBRADA", r"\bEST\b": "ESTACION", r"\bPTO\b": "PUNTO"}
PALABRAS_VACIAS = {"DE", "DEL", "LA", "EL", "LOS", "LAS"}


def nombre_para_comparar(texto) -> str:
    """Nombre estandarizado + quitar sufijos administrativos de S2 y expandir abreviaturas.
    Se conservan los sufijos que distinguen activos (B, C, II, NUEVA)."""
    s = normalizar(texto)
    s = re.sub(r"\(REG OESTE\)|\bREG OESTE\b", " ", s)
    s = re.sub(r"\bOESTE\s*$", " ", s.strip())
    for patron, reemplazo in ABREVIATURAS.items():
        s = re.sub(patron, reemplazo, s)
    return " ".join(t for t in s.split() if t not in PALABRAS_VACIAS)


def codigo_estandar(codigo) -> str:
    """bom-0042 / BOM 42 → BOM-0042 (prefijo en mayúsculas, guion, 4 dígitos)."""
    m = re.match(r"\s*([A-Za-z]+)[\s\-_]*0*(\d+)\s*$", str(codigo))
    return f"{m.group(1).upper()}-{int(m.group(2)):04d}" if m else str(codigo).strip().upper()


# ----------------------------------------------------------------------------- coordenadas
GMS = re.compile(r"""^\s*(\d+(?:\.\d+)?)\s*[°º]\s*(\d+(?:\.\d+)?)\s*['′]\s*(\d+(?:\.\d+)?)?\s*(?:["″]|'')?\s*([NSEOW])\s*$""", re.I)


def a_decimal(valor):
    """Grados decimales = G + M/60 + S/3600; oeste (O/W) y sur con signo negativo.
    Devuelve (valor_decimal, formato_origen)."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None, "nulo"
    txt = str(valor).strip()
    try:
        return float(txt), "decimal"
    except ValueError:
        pass
    m = GMS.match(txt)
    if not m:
        return None, "invalido"
    g, mi, se, h = float(m.group(1)), float(m.group(2)), float(m.group(3) or 0), m.group(4).upper()
    dec = g + mi / 60 + se / 3600
    return (-dec if h in ("S", "O", "W") else dec), "GMS"


def corregir_lat_lon(lat, lon):
    """Panamá: lat ≈ 7–10 N, lon ≈ -77…-83. Si vienen invertidas se intercambian."""
    if lat is None or lon is None:
        return lat, lon, False
    if abs(lat) > 30 and abs(lon) < 30:
        return lon, lat, True
    return lat, lon, False


# ----------------------------------------------------------------------------- fechas y estados
def fecha_instalacion(valor):
    """Acepta dd/mm/aaaa (convención de Panamá), aaaa-mm-dd y aaaa-mm. Devuelve (fecha, precisión)."""
    v = str(valor).strip()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", v):
        return pd.to_datetime(v, format="%d/%m/%Y").date(), "dia"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return pd.to_datetime(v, format="%Y-%m-%d").date(), "dia"
    if re.fullmatch(r"\d{4}-\d{2}", v):
        return pd.to_datetime(v + "-01", format="%Y-%m-%d").date(), "mes"
    return None, "invalida"


ESTADOS = {  # valor crudo normalizado → código del catálogo ref.estado_activo
    "ACTIVO": "ACT", "ACT": "ACT", "1": "ACT",
    "INACTIVO": "INA", "0": "INA",
    "FUERA DE SERVICIO": "FDS",
}
SEVERIDAD_ESTADO = {"ACT": 0, "INA": 1, "FDS": 2}   # en conflicto prevalece el más restrictivo


def homologar_estado(valor):
    return ESTADOS.get(normalizar(valor))


# ----------------------------------------------------------------------------- carga rápida
def copiar_df(df: pd.DataFrame, tabla: str, conn_raw, columnas=None):
    """COPY de un DataFrame a una tabla existente (mucho más rápido que to_sql para S6)."""
    columnas = columnas or list(df.columns)
    buf = io.StringIO()
    df[columnas].to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    with conn_raw.cursor() as cur:
        cur.copy_expert(f"COPY {tabla} ({', '.join(columnas)}) FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf)
    conn_raw.commit()


# ----------------------------------------------------------------------------- bitácora de resultados
RESULTADOS = SALIDAS / "resultados.json"


def registrar(seccion: str, clave: str, valor):
    datos = json.loads(RESULTADOS.read_text(encoding="utf-8")) if RESULTADOS.exists() else {}
    datos.setdefault(seccion, {})[clave] = valor
    datos["_actualizado"] = datetime.now().isoformat(timespec="seconds")
    RESULTADOS.write_text(json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def log(msg: str):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)
