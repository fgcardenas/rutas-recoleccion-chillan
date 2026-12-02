"""Parámetros del problema y de los algoritmos. Todo supuesto del modelo vive aquí."""

from pathlib import Path

# --- Carpetas y archivos ---
RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "data"
RESULTADOS = RAIZ / "resultados"
RUTA_GRAFO = DATOS / "chillan_drive.graphml"
ARCHIVO_SECTORES = DATOS / "sectores.csv"
CARPETA_INSTANCIAS = DATOS / "instancias"

# --- Ubicaciones (el depósito es ficticio) ---
CENTRO = (-36.6066, -72.1034)
DEPOSITO = (-36.6290, -72.0900)

# --- Sectores de recolección ---
SEMILLA_DATOS = 42
N_SECTORES = 120
MIN_SECTORES, MAX_SECTORES = 20, 120  # rango que se puede pedir en la interfaz
RADIO_M = 3500  # los sectores se sortean dentro de este radio del centro
RADIO_RED_M = 5500  # radio de la red vial que se descarga

# --- Flota ---
N_CAMIONES = 10  # un día de 120 sectores necesita al menos 5
MIN_CAMIONES, MAX_CAMIONES = 3, 40  # 40 = 10 colores por 4 tipos de línea
CAPACIDAD_KG = 9000

# --- Combustible: litros = km * C0 * (1 + ALPHA * carga / capacidad) ---
C0 = 0.45  # L/km con el camión vacío (supuesto)
ALPHA = 0.30  # aumento de consumo a plena carga (supuesto)
PRECIO_LITRO_CLP = 1000  # supuesto; se cambia en la interfaz

# --- Tiempo: viaje por calles más un tiempo fijo en cada sector ---
T_SERVICIO_H = 8 / 60

# --- Función objetivo: suma ponderada más penalizaciones ---
PESOS = (1.0, 2.0, 5.0)  # por km, por litro y por hora
P_CAP, P_NOAT, P_FLOTA = 1000, 1000, 1000

# --- Semana ---
DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
DIAS_LABORALES = DIAS_SEMANA[:6]

# --- Algoritmo genético ---
# Se detiene por generaciones, nunca por tiempo: el resultado solo depende de la semilla.
HP_GENETICO = dict(
    pop=20,
    gens=200,
    cxpb=0.90,
    mutpb=0.30,
    cruce="OX",
    mutacion="inversion",
    torneo=3,
    paciencia=40,  # generaciones sin mejora antes de detenerse
    vecinos=12,
    limite_s=None,
)

# --- OR-Tools ---
# Se detiene por cantidad de soluciones, no por tiempo. El tiempo es solo un tope de seguridad.
ORTOOLS_SOLUCIONES = 300
LIMITE_ORTOOLS_S = 60
