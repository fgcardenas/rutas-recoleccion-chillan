"""Parámetros del problema y de los algoritmos. Todo supuesto del modelo vive aquí."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "data"
RESULTADOS = RAIZ / "resultados"
RUTA_GRAFO = DATOS / "chillan_drive.graphml"
CARPETA_INSTANCIAS = DATOS / "instancias"

SEMILLA_DATOS = 42

# --- Ubicaciones de referencia (el depósito es ficticio y se puede mover) ---
CENTRO = (-36.6066, -72.1034)      # centro de Chillán (referencia)
DEPOSITO = (-36.6290, -72.0900)    # depósito/planta ficticio

# --- Datos sintéticos de sectores ---
N_SECTORES = 25                    # mínimo exigido: 20 puntos de recolección
RADIO_M = 3500                     # los sectores se sortean dentro de este radio del centro
RADIO_RED_M = 5500                 # radio de la red vial que se descarga

# --- Flota (mínimo exigido: 3 camiones) ---
N_CAMIONES = 4
CAPACIDAD_KG = 9000

# --- Modelo de combustible: litros = km * C0 * (1 + ALPHA * carga/capacidad) ---
C0 = 0.45                          # L/km con camión vacío (supuesto)
ALPHA = 0.30                       # aumento de consumo a plena carga (+30 %, supuesto)

# --- Tiempo: viaje por calles + tiempo fijo de servicio en cada sector ---
T_SERVICIO_H = 8 / 60

# --- Función objetivo: suma ponderada + penalizaciones ---
PESOS = (1.0, 2.0, 5.0)            # (por km, por litro, por hora)
P_CAP, P_NOAT, P_FLOTA = 1000, 1000, 1000

# --- Semana ---
DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
DIAS_LABORALES = DIAS_SEMANA[:6]   # lunes a sábado

# Calendario usado en los avances 1 y 2: el lunes concentra todas las visitas.
CALENDARIO_AVANCE = {
    1: ("Lunes",),
    2: ("Lunes", "Jueves"),
    3: ("Lunes", "Miércoles", "Viernes"),
}

# --- Hiperparámetros ---
# AG base: configuración del Avance 2.
HP_BASE = dict(pop=150, gens=200, cxpb=0.85, mutpb=0.20, cruce="OX",
               mutacion="swap", torneo=3)
# AG híbrido (memético): AG + búsqueda local + control de diversidad.
HP_HIBRIDO = dict(pop=20, gens=200, cxpb=0.90, mutpb=0.30, cruce="OX",
                  mutacion="inversion", torneo=3, paciencia=40, vecinos=12,
                  limite_s=10.0)

LIMITE_ORTOOLS_S = 10
