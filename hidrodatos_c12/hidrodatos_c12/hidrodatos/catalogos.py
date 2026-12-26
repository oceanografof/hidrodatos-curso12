"""Datos de referencia (catálogos) y matriz de mapeo. Se cargan en el esquema ref de PostGIS.

Los datos de referencia son listas de valores permitidos; los acuerda el propietario del dato
con las áreas (no los decide solo el técnico). Cualquier valor nuevo en una fuente que no esté aquí
debe fallar la validación y escalarse al custodio.
"""

# Código maestro → (descripción oficial, valores en S1, valores en S2, valores en S3)
TIPO_ACTIVO = {
    "BOM": ("Bomba", ["Bomba", "BOMBA"], ["BOMBA CENTRIF.", "B-CEN"], []),
    "VAL": ("Válvula", ["Válvula"], ["VLV", "VALV."], []),
    "GEN": ("Generador", ["Generador"], ["GEN", "GEN. DIESEL"], []),
    "SNV": ("Sensor de nivel", ["Sensor de nivel"], ["SENSOR NIV.", "SENS-NIV"], []),
    "TAB": ("Tablero eléctrico", ["Tablero eléctrico"], ["TAB. ELEC.", "TAB-EL"], []),
    "PLU": ("Pluviómetro", ["Pluviómetro"], ["PLUVIOM.", "PLUV."], []),
    "CMP": ("Compuerta", ["Compuerta"], ["COMP. RADIAL", "COMPTA"], []),
    "TUB": ("Tubería", ["Tubería"], ["TUB", "TUB. ACERO"], []),
    "EST": ("Estación hidrometeorológica", ["Hidrométrica", "Meteorológica", "Pluviométrica"], [],
            ["Est.", "Estacion", "Pto.", "nombre de sitio"]),
}

# Valor de fuente → código maestro (tabla de homologación ref.homologacion_tipo)
HOMOLOGACION_TIPO = {}
for _cod, (_desc, _s1, _s2, _s3) in TIPO_ACTIVO.items():
    for _v in _s1:
        HOMOLOGACION_TIPO[("S1", _v)] = _cod
    for _v in _s2:
        HOMOLOGACION_TIPO[("S2", _v)] = _cod

# Inferencia del tipo cuando S2 lo trae vacío: primera palabra del nombre estandarizado
TIPO_POR_PALABRA = {"BOMBA": "BOM", "VALVULA": "VAL", "GENERADOR": "GEN", "SENSOR": "SNV",
                    "TABLERO": "TAB", "PLUVIOMETRO": "PLU", "COMPUERTA": "CMP", "TUBERIA": "TUB"}

ESTADO_ACTIVO = {"ACT": "Activo", "INA": "Inactivo", "FDS": "Fuera de servicio"}

# S2 <prioridad> 1-3 → criticidad de S1 (supuesto a validar con la Oficina Oeste)
PRIORIDAD_A_CRITICIDAD = {"1": "Alta", "2": "Media", "3": "Baja"}

# S5 viene en inglés: homologación semántica de la categoría
CATEGORIA_ZONA = {"Protected forest": "Bosque protegido", "Riparian buffer": "Franja de protección ribereña",
                  "Wetland": "Humedal", "Watershed reserve": "Reserva hídrica"}

# Matriz de mapeo del histórico S6 (cambio de esquema entre años)
MAPEO_S6 = {
    "v1": {"estacion": "estacion_id", "fecha_hora": "ts", "precip": "lluvia_mm", "nivel": "nivel_m", "temp": "temp_c"},
    "v2": {"estacion_id": "estacion_id", "ts": "ts", "lluvia_mm": "lluvia_mm", "nivel_m": "nivel_m", "temp_c": "temp_c"},
}

# Subcuencas: provisionales mientras no se cargue silver.subcuencas del Curso 11 (ver subcuencas_gold.py)
SUBCUENCAS = ["Río Grande Alto", "Quebrada Honda", "Río Chico", "Las Lajas", "El Caño", "Río Hondo",
              "La Pintada", "Cerro Azul", "Río Indio Bajo", "Los Higos", "Quebrada Seca", "El Embalse"]
