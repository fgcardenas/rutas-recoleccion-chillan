"""Parámetros del problema y de los algoritmos. Todo supuesto del modelo vive aquí."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "data"
RESULTADOS = RAIZ / "resultados"
RUTA_GRAFO = DATOS / "chillan_drive.graphml"
CARPETA_INSTANCIAS = DATOS / "instancias"

SEMILLA_DATOS = 42
ARCHIVO_SECTORES = DATOS / "sectores.csv"   # los 120 sectores del proyecto (los mismos en todo computador)

# --- Ubicaciones de referencia (el depósito es ficticio y se puede mover) ---
CENTRO = (-36.6066, -72.1034)      # centro de Chillán (referencia)
DEPOSITO = (-36.6290, -72.0900)    # depósito/planta ficticio

# --- Datos sintéticos de sectores ---
N_SECTORES = 120                   # puntos de recolección del proyecto (mínimo exigido: 20)
MIN_SECTORES, MAX_SECTORES = 20, 120   # rango que se puede pedir en la interfaz
RADIO_M = 3500                     # los sectores se sortean dentro de este radio del centro
RADIO_RED_M = 5500                 # radio de la red vial que se descarga

# --- Flota (mínimo exigido: 3 camiones) ---
N_CAMIONES = 10                    # un día de los 120 sectores necesita al menos 5 camiones
MIN_CAMIONES, MAX_CAMIONES = 3, 40     # rango en la interfaz; 40 = 10 colores x 4 tipos de línea
CAPACIDAD_KG = 9000

# --- Modelo de combustible: litros = km * C0 * (1 + ALPHA * carga/capacidad) ---
C0 = 0.45                          # L/km con camión vacío (supuesto)
ALPHA = 0.30                       # aumento de consumo a plena carga (+30 %, supuesto)

# --- Gasto de combustible (supuesto: se puede cambiar en la interfaz) ---
PRECIO_LITRO_CLP = 1000            # pesos chilenos por litro de diésel

# --- Tiempo: viaje por calles + tiempo fijo de servicio en cada sector ---
T_SERVICIO_H = 8 / 60

# --- Función objetivo: suma ponderada + penalizaciones ---
PESOS = (1.0, 2.0, 5.0)            # (por km, por litro, por hora)
P_CAP, P_NOAT, P_FLOTA = 1000, 1000, 1000

# --- Semana ---
DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
DIAS_LABORALES = DIAS_SEMANA[:6]   # lunes a sábado

# --- Algoritmo genético con búsqueda local y control de diversidad ---
# Se detiene por generaciones (o por ``paciencia`` generaciones sin mejora), nunca por tiempo:
# así el resultado depende solo de la semilla y es el mismo en cualquier computador.
HP_GENETICO = dict(pop=20, gens=200, cxpb=0.90, mutpb=0.30, cruce="OX",
                   mutacion="inversion", torneo=3, paciencia=40, vecinos=12,
                   limite_s=None)

# --- OR-Tools ---
# Se detiene al encontrar ORTOOLS_SOLUCIONES soluciones, no por tiempo, para dar el mismo
# resultado en cualquier computador. El tiempo es solo un tope de seguridad.
ORTOOLS_SOLUCIONES = 300
LIMITE_ORTOOLS_S = 60
