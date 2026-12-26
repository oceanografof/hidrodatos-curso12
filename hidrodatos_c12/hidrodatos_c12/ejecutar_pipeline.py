"""
Orquestador del pipeline HidroDatos · Curso 12 (de punta a punta).

    python ejecutar_pipeline.py              # levanta los servicios simulados S4 y S5 y ejecuta todo
    python ejecutar_pipeline.py --sin-mocks  # si ya tiene la API y el OGC API corriendo
    python ejecutar_pipeline.py --reprocesar 2026-10-20   # reprocesa una sola fecha, sin tocar las demás

Orden:
  1. Lab 1   integración de S1, S2, S3, S5, S6 en el esquema integracion (EPSG:32617)
  2. Lab 2   consumo de la API S4 (paginación, reintentos, UTC→local) y del OGC API S5 (bbox)
  3. Subcuencas (provisionales si no existe silver.subcuencas)
  4. Caso    perfil, estandarización, catálogos, conciliación, golden record, maestro de estaciones
  5. Gold    lectura canónica y gold.lluvia_subcuenca_diaria
  6. Caso    validaciones y reporte de calidad antes/después
  7. Exporte GeoPackage para QGIS y metadatos
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from hidrodatos import caso_calidad, lab1_integracion, lab2_consumo, subcuencas_gold  # noqa: E402
from hidrodatos.comun import RESULTADOS, log  # noqa: E402
from hidrodatos.config import DATOS, METEO_URL, OGC_URL, SALIDAS, motor  # noqa: E402
from hidrodatos.publicacion import exportar_qgis, metadatos  # noqa: E402


def levantar_mocks():
    procs = [subprocess.Popen([sys.executable, str(DATOS / "api_meteo_mock.py"), "--puerto", "8100", "--limite-minuto", "30"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
             subprocess.Popen([sys.executable, str(DATOS / "ogcapi_zonas_mock.py"), "--puerto", "8200"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    for url in (f"{METEO_URL}/salud", f"{OGC_URL}/"):
        for _ in range(40):
            try:
                if requests.get(url, timeout=1).ok:
                    break
            except requests.RequestException:
                time.sleep(0.25)
    return procs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sin-mocks", action="store_true")
    ap.add_argument("--reprocesar", metavar="AAAA-MM-DD", help="reprocesa solo esa fecha (canonico + gold)")
    a = ap.parse_args()
    if a.reprocesar:
        print(subcuencas_gold.reprocesar_fecha(motor(), a.reprocesar))
        return
    if RESULTADOS.exists():
        RESULTADOS.unlink()
    procs = [] if a.sin_mocks else levantar_mocks()
    t0 = time.time()
    try:
        lab1_integracion.ejecutar()
        gdf_s5 = lab2_consumo.ejecutar()
        lab1_integracion.integrar_s5(motor(), gdf_s5)          # S5 definitivo: el que entrega el servicio OGC
        subcuencas_gold.construir_subcuencas(motor())
        eng, a1, a2, m = caso_calidad.ejecutar()
        subcuencas_gold.ejecutar_gold()
        caso_calidad.cerrar(eng, a1, a2, m)
        exportar_qgis(eng)
        metadatos(eng)
    finally:
        for p in procs:
            p.terminate()
    log(f"Pipeline completo en {time.time() - t0:,.0f} s · resultados en {SALIDAS}")
    print(json.dumps(json.loads(RESULTADOS.read_text(encoding="utf-8")).get("caso_reporte", {}), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
