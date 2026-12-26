"""Genera el PDF con las respuestas a las preguntas de sustentación (primera persona)."""
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

F = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("DV", F + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("DVB", F + "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("DVI", F + "DejaVuSans-Oblique.ttf"))
pdfmetrics.registerFont(TTFont("DVM", F + "DejaVuSansMono.ttf"))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DVB", italic="DVI", boldItalic="DVB")

AZUL, MORADO, GRIS = colors.HexColor("#1F3A68"), colors.HexColor("#5B2C8F"), colors.HexColor("#555555")
FONDO, FONDO2, LINEA = colors.HexColor("#F1EEF8"), colors.HexColor("#EEF3FA"), colors.HexColor("#C9C2DD")

st = {
    "titulo": ParagraphStyle("t", fontName="DVB", fontSize=19, leading=24, textColor=AZUL, spaceAfter=4),
    "sub": ParagraphStyle("s", fontName="DV", fontSize=10.5, leading=14, textColor=GRIS),
    "autor": ParagraphStyle("a", fontName="DVB", fontSize=10, leading=14, textColor=MORADO, spaceBefore=6),
    "h": ParagraphStyle("h", fontName="DVB", fontSize=13, leading=17, textColor=AZUL, spaceBefore=14, spaceAfter=6),
    "etq": ParagraphStyle("e", fontName="DVB", fontSize=8.5, leading=11, textColor=MORADO, spaceAfter=2),
    "voz": ParagraphStyle("v", fontName="DV", fontSize=10.5, leading=15, textColor=colors.black),
    "p": ParagraphStyle("p", fontName="DV", fontSize=9.6, leading=13.6, spaceAfter=5, alignment=TA_LEFT),
    "li": ParagraphStyle("li", fontName="DV", fontSize=9.6, leading=13.6, leftIndent=12, bulletIndent=2, spaceAfter=3),
    "cel": ParagraphStyle("c", fontName="DV", fontSize=8.6, leading=11.2),
    "celb": ParagraphStyle("cb", fontName="DVB", fontSize=8.6, leading=11.2, textColor=colors.white),
    "cod": ParagraphStyle("cod", fontName="DVM", fontSize=8.4, leading=11.5, textColor=colors.HexColor("#222222")),
    "pie": ParagraphStyle("pie", fontName="DVI", fontSize=8.5, leading=12, textColor=GRIS, spaceBefore=10),
}
P = lambda t, s="p": Paragraph(t, st[s])


def caja(etiqueta, flujo, fondo=FONDO):
    contenido = [P(etiqueta, "etq")] + flujo
    t = Table([[contenido]], colWidths=[17.2 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), fondo), ("BOX", (0, 0), (-1, -1), 0.6, LINEA),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return t


def tabla(filas, anchos):
    datos = [[P(c, "celb") for c in filas[0]]] + [[P(c, "cel") for c in f] for f in filas[1:]]
    t = Table(datos, colWidths=[a * cm for a in anchos], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), AZUL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("GRID", (0, 0), (-1, -1), 0.4, LINEA),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, FONDO2]),
                           ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                           ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def li(t):
    return Paragraph(t, st["li"], bulletText="•")


h = []
h += [P("Preguntas de sustentación · Curso 12", "titulo"),
      P("Integración, Calidad e Interoperabilidad de Datos · Caso HidroDatos · respuestas basadas en mi pipeline "
        "y en su ejecución real", "sub"),
      P("Jorge F. Rodríguez C., Oceanógrafo Físico con Ingeniería de Datos", "autor"),
      Spacer(1, 6),
      P("Cada respuesta tiene dos partes: <b>lo que digo</b> en la sustentación, en pocas frases, y <b>cómo lo "
        "demuestro</b>, con el comando o la cifra que puedo mostrar en vivo. Todas las cifras salen de ejecutar el "
        "pipeline con los datos del caso; las 24 pruebas de integración pasan.")]

# ------------------------------------------------------------------ 1
h += [KeepTogether([P("1 · ¿Qué ocurre si el pipeline se ejecuta dos veces el mismo día?", "h"),
      caja("LO QUE DIGO", [P("No pasa nada: obtengo exactamente el mismo resultado, sin duplicados. Mi pipeline es "
        "<b>idempotente</b>, es decir, ejecutarlo una o varias veces con los mismos datos de entrada deja la base en el "
        "mismo estado. Y los identificadores maestros no cambian: un consumidor que guardó MA-000016 lo sigue "
        "encontrando al día siguiente.", "voz")])]),
      Spacer(1, 6),
      P("<b>Por qué funciona así.</b> Cuatro decisiones de diseño lo garantizan:"),
      li("Cada etapa <b>reemplaza</b> su tabla completa en lugar de agregar filas. Una segunda corrida no suma lecturas "
         "a las que ya había."),
      li("Las <b>claves únicas</b> lo impiden aunque algo fallara: <font name='DVM'>id_maestro</font> en el maestro, "
         "<font name='DVM'>(id_subcuenca, fecha)</font> en el Gold y <font name='DVM'>(fuente, id_fuente)</font> en la "
         "tabla de correspondencias. La base rechaza un duplicado en vez de guardarlo."),
      li("Los <b>identificadores maestros son estables</b>: antes de asignar, el pipeline lee la tabla de "
         "correspondencias anterior y reutiliza el MA-###### que ya tenía cada código de fuente. Solo un activo nuevo "
         "recibe un número nuevo."),
      li("Si la segunda corrida agota el límite de la API externa (30 solicitudes por minuto), el cliente no falla: "
         "espera lo que indica <font name='DVM'>Retry-After</font> y continúa."),
      caja("CÓMO LO DEMUESTRO", [
          P("Calculé una huella digital (MD5) del maestro y del Gold, ejecuté de nuevo el pipeline completo y la volví a "
            "calcular:", "p"),
          tabla([["Momento", "Maestro de activos", "Gold de lluvia", "Lecturas"],
                 ["Antes", "a7aae462…", "7aa07dbf…", "710 176"],
                 ["Después de otra corrida completa", "a7aae462…", "7aa07dbf…", "710 176"]], [5.4, 4, 4, 2.8]),
          Spacer(1, 4),
          P("En la segunda corrida se reutilizaron los 1 634 identificadores y se crearon 0 nuevos.", "p")], FONDO2)]

# ------------------------------------------------------------------ 2
h += [KeepTogether([P("2 · ¿Cómo se reprocesa una fecha sin afectar las demás?", "h"),
      caja("LO QUE DIGO", [P("Con una sola instrucción: <font name='DVM'>python ejecutar_pipeline.py --reprocesar "
        "2026-10-20</font>. Dentro de una <b>transacción</b> borra esa fecha en la lectura canónica y en el Gold, y la "
        "recalcula desde la zona de integración. Una transacción es todo o nada: si algo falla a la mitad, PostgreSQL "
        "deshace el cambio y la fecha queda como estaba. Las demás fechas no se tocan.", "voz")])]),
      Spacer(1, 6),
      P("<b>Por qué funciona así.</b> El Gold tiene como clave <font name='DVM'>(id_subcuenca, fecha)</font>, así que "
        "una fecha es una porción bien delimitada de la tabla. El filtro se escribe como un rango "
        "(<font name='DVM'>ts &gt;= fecha AND ts &lt; fecha + 1</font>), lo que aprovecha el índice por estación y hora. "
        "Además el reproceso es idempotente: hacerlo dos veces da lo mismo que una."),
      caja("CÓMO LO DEMUESTRO", [
          P("La prueba automática <font name='DVM'>test_reprocesar_una_fecha_no_toca_las_demas_y_es_idempotente</font> "
            "reprocesa el 20 de octubre dos veces y comprueba que la huella de todas las demás fechas no cambia. "
            "Resultado de cada ejecución: 624 lecturas canónicas antes y después, 12 filas en el Gold (una por "
            "subcuenca).", "p"),
          P("<b>Algo que aprendí con esta prueba.</b> La primera vez falló por 0,1 mm en un día. La causa era que la "
            "lluvia se sumaba en precisión simple, y el resultado de esa suma depende del orden en que se suman las "
            "filas; la carga completa y el reproceso las sumaban en orden distinto. Lo corregí sumando en "
            "<font name='DVM'>numeric</font>, que es exacto. Desde entonces la prueba pasa siempre.", "p")], FONDO2)]

# ------------------------------------------------------------------ 3
h += [KeepTogether([P("3 · ¿Cómo sabe el consumidor que los datos de hoy son confiables?", "h"),
      caja("LO QUE DIGO", [P("No le pido que confíe: le doy señales que puede verificar él mismo. Antes de usar el "
        "dato consulta <font name='DVM'>/salud</font>, que no requiere clave, y en cada fila de lluvia viene cuántas "
        "estaciones la respaldan y qué tan completo está el día. Además, nada se publica sin haber pasado antes las "
        "reglas de validación dentro del flujo.", "voz")])]),
      Spacer(1, 6),
      P("Esta es la respuesta real de <font name='DVM'>GET /salud</font>:"),
      caja("RESPUESTA DE LA API", [P(
          "{ \"estado\": \"ok\", \"bd\": \"ok\",<br/>"
          "&nbsp;&nbsp;\"ultima_fecha_lluvia\": \"2026-10-31\", \"dias_de_atraso\": 56,<br/>"
          "&nbsp;&nbsp;\"procesado_en\": \"2026-12-26 13:48\", \"completitud_ultimo_dia_pct\": 99.0,<br/>"
          "&nbsp;&nbsp;\"reglas_con_fallas\": \"1 de 6\", \"registros_en_cuarentena\": 69 }", "cod")],
          colors.HexColor("#F7F7F7")),
      Spacer(1, 6),
      tabla([["Señal", "Qué le dice al consumidor"],
             ["Frescura: <font name='DVM'>dias_de_atraso</font>",
              "Si el dato es de hoy. Cuenta los días desde la última lluvia registrada; como los datos del caso terminan el "
              "31 de octubre, el número crece un día por cada día que pasa (56 el 26 de diciembre). Con la carga nocturna "
              "la meta es como máximo 1 día, y si se pasa se alerta al custodio."],
             ["<font name='DVM'>completitud_pct</font> y <font name='DVM'>n_estaciones</font> en cada fila",
              "Si ese día está completo. Por ejemplo, 98,6 % significa que faltó alguna lectura horaria de la red externa."],
             ["Reglas con fallas y cuarentena", "Cuántas validaciones fallaron y cuántos registros se apartaron, con su motivo."],
             ["Contrato y linaje", "La especificación OpenAPI y la ficha ISO 19115 dicen de dónde viene cada dato y cómo se calcula."]],
            [5.6, 11.6]),
      Spacer(1, 4),
      P("<b>Un límite que declaro abiertamente:</b> las 12 subcuencas son provisionales, porque la capa oficial del "
        "Curso 11 no venía en el paquete. La propia API lo informa en el campo <font name='DVM'>origen</font> de cada "
        "subcuenca. Cuando se cargue la capa oficial, el pipeline la usa automáticamente.")]

# ------------------------------------------------------------------ 4
h += [KeepTogether([P("4 · ¿Qué pasa con un registro rechazado y quién lo corrige?", "h"),
      caja("LO QUE DIGO", [P("Un registro rechazado no se borra ni se corrige a mano en el maestro. Va a una tabla de "
        "<b>cuarentena</b> con el motivo, la regla que falló, la acción tomada y el responsable. Se corrige en el "
        "<b>sistema de origen</b>, y la siguiente corrida lo vuelve a evaluar. Si lo arreglara solo en el maestro, la "
        "próxima carga traería otra vez el error de la fuente.", "voz")])]),
      Spacer(1, 6),
      P("La cuarentena real de esta ejecución tiene 69 registros:"),
      tabla([["N.º", "Motivo", "Acción", "Quién lo corrige"],
             ["52", "Lecturas de la red externa sin lluvia (nulas)", "Rechazadas: no entran a la suma diaria",
              "El custodio lo reporta a la Red Meteorológica Nacional"],
             ["8", "Activos de S2 sin tipo; se infirió del nombre", "Aceptados con advertencia",
              "Oficina Regional Oeste, en su sistema SIGMA-Oeste"],
             ["4", "Códigos repetidos en el XML con estados distintos", "Aceptados con el estado más restrictivo",
              "Oficina Regional Oeste, en SIGMA-Oeste"],
             ["4", "Estaciones externas a 14–52 km de la cuenca", "Excluidas del Gold", "El propietario del dato decide si se usan"],
             ["1", "BOM-6038: mismo nombre que ACT-1064, a 58 m, con otra fecha", "Pendiente de revisión manual",
              "Analista de gestión de activos (custodio)"]],
            [1.2, 6.1, 4.6, 5.3]),
      Spacer(1, 6),
      P("<b>Los roles.</b> El <b>propietario del dato</b> (la Jefatura de Operaciones) aprueba las reglas y los "
        "catálogos. El <b>custodio</b> (el analista de gestión de activos) revisa la cuarentena, decide los casos "
        "dudosos y coordina la corrección con la fuente. El <b>equipo técnico</b> mantiene el pipeline y las reglas. "
        "Cuando una corrección no puede hacerse en el origen, se deja como regla en el catálogo, aprobada por el "
        "propietario, para que se aplique igual en cada corrida.")]

# ------------------------------------------------------------------ 5
h += [KeepTogether([P("5 · ¿Qué cambiaría al migrar el flujo a la nube?", "h"),
      caja("LO QUE DIGO", [P("La lógica no cambia: el código Python, el SQL, las reglas de calidad, el contrato OpenAPI y "
        "el sistema de referencia siguen iguales. Cambia <b>dónde corre cada pieza y quién la administra</b>, y se "
        "agregan tres cosas que en local resolvía a mano: programación automática, manejo de secretos y monitoreo "
        "con alertas.", "voz")])]),
      Spacer(1, 6),
      tabla([["Pieza", "Hoy (local)", "En la nube (ejemplos en Azure / AWS)"],
             ["Base de datos", "PostgreSQL + PostGIS en mi equipo",
              "PostgreSQL administrado con PostGIS (Azure Database for PostgreSQL / Amazon RDS)"],
             ["Archivos S2, S3 y S6", "Carpeta <font name='DVM'>datos/</font>",
              "Almacenamiento de objetos (Blob Storage / S3); el histórico sigue en Parquet por año"],
             ["Ejecución", "<font name='DVM'>ejecutar_pipeline.py</font> a mano",
              "Programador con reintentos y alertas (Data Factory o Airflow / Step Functions)"],
             ["Claves y contraseñas", "Archivo <font name='DVM'>.env</font>",
              "Bóveda de secretos (Key Vault / Secrets Manager) e identidades administradas"],
             ["API", "uvicorn en el puerto 8300",
              "Contenedor detrás de un gestor de API con HTTPS, claves y límites (API Management / API Gateway)"],
             ["Monitoreo", "<font name='DVM'>accesos.log</font> y <font name='DVM'>/salud</font>",
              "Métricas y alertas administradas (Application Insights / CloudWatch)"]],
            [3.2, 4.4, 9.6]),
      Spacer(1, 6),
      P("<b>Lo que vigilaría en la migración:</b>"),
      li("<b>La hora.</b> Los servidores en la nube suelen estar en UTC. Mi pipeline ya convierte explícitamente a "
         "America/Panama, y ajusté la API para que calcule \"hoy\" en hora de Panamá y no con el reloj del servidor."),
      li("<b>La red y los datos sensibles.</b> La base no debe quedar expuesta a internet (conexión privada). El maestro "
         "de activos es infraestructura crítica: antes de subirlo hay que confirmar la clasificación del dato y la "
         "política de la institución sobre dónde puede residir."),
      li("<b>El costo.</b> Se paga por uso, así que conviene apagar o escalar a cero lo que no corre todo el día."),
      li("<b>La calidad del despliegue.</b> Las 24 pruebas de integración se ejecutarían automáticamente antes de cada "
         "publicación, contra una base de prueba.")]

# ------------------------------------------------------------------ cierre
h += [KeepTogether([P("Lo que debe recordar · dónde se ve en mi pipeline", "h"),
      tabla([["Principio", "Evidencia en mi solución"],
             ["Un pipeline confiable es idempotente", "Tablas reemplazadas, claves únicas, identificadores estables y huellas idénticas entre corridas"],
             ["La calidad se valida dentro del flujo", "6 reglas antes de publicar; lo que falla va a cuarentena, no al Gold"],
             ["Lo que no se monitorea falla en silencio", "<font name='DVM'>/salud</font>, bitácora de accesos e indicadores: frescura ≤ 1 día, errores 5xx ≤ 1 %, respuesta ≤ 500 ms"],
             ["Auditoría, métricas, alertas y linaje", "Cada fila lleva su fuente y fecha de carga; la tabla de correspondencias explica cada fusión; el Gold registra cuándo se procesó"],
             ["El flujo continúa (nube, IA y SIG)", "Datos en Parquet, servicio OGC API para SIG y un maestro con identificadores estables, listos para los próximos cursos"]],
            [5.2, 12])]),
      P("Jorge F. Rodríguez C., Oceanógrafo Físico con Ingeniería de Datos · Diplomado en Ingeniería de Datos con "
        "Especialización en SIG · diciembre de 2026", "pie")]


def pie_pagina(c, d):
    c.saveState(); c.setFont("DV", 8); c.setFillColor(GRIS)
    c.drawString(2.2 * cm, 1.2 * cm, "Curso 12 · Preguntas de sustentación · Caso HidroDatos")
    c.drawRightString(letter[0] - 2.2 * cm, 1.2 * cm, f"{d.page}")
    c.restoreState()


doc = SimpleDocTemplate(sys.argv[1], pagesize=letter, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=1.8 * cm,
                        bottomMargin=1.9 * cm, title="Preguntas de sustentación · Curso 12",
                        author="Jorge F. Rodríguez C.")
doc.build(h, onFirstPage=pie_pagina, onLaterPages=pie_pagina)
print("ok")
