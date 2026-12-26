"""
Convierte el histórico S6 (CSV comprimido) a Parquet: un archivo por año.
Ejecútelo una vez antes del Laboratorio No. 1 (requiere pandas y pyarrow, incluidos en requirements.txt):

    python convertir_a_parquet.py

Resultado: lecturas_2020.parquet … lecturas_2025.parquet en esta misma carpeta.
Observe el tamaño de cada archivo antes y después, y compare los tiempos de lectura.
"""
import time
from pathlib import Path
import pandas as pd

AQUI = Path(__file__).resolve().parent
for csv in sorted(AQUI.glob("lecturas_*.csv.gz")):
    destino = csv.with_name(csv.name.replace(".csv.gz", ".parquet"))
    df = pd.read_csv(csv)
    # Se respetan los nombres de columna de cada año: el cambio de esquema es parte del ejercicio.
    fecha = "fecha_hora" if "fecha_hora" in df.columns else "ts"
    df[fecha] = pd.to_datetime(df[fecha])
    df.to_parquet(destino, index=False, compression="snappy")
    t = time.perf_counter(); pd.read_parquet(destino); tp = time.perf_counter() - t
    t = time.perf_counter(); pd.read_csv(csv); tc = time.perf_counter() - t
    print(f"{destino.name}: {len(df):>7,} filas · CSV.gz {csv.stat().st_size / 1e6:5.1f} MB ({tc:.2f} s) · "
          f"Parquet {destino.stat().st_size / 1e6:5.1f} MB ({tp:.2f} s) · columnas {list(df.columns)}")
