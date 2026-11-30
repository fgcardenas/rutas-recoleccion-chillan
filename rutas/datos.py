"""Sectores de recolección: sintéticos (reproducibles con semilla fija) o cargados desde un CSV."""
import io
import re

import numpy as np
import osmnx as ox
import pandas as pd

from . import config

COLUMNAS = ["sector", "nodo", "lat", "lon", "demanda_kg", "frecuencia"]

# Límites del CSV de sectores. Son de seguridad y de sentido común: un archivo de sectores real
# pesa pocos KB, y los experimentos del proyecto llegan hasta 100 sectores.
MAX_SECTORES_CSV = 100
MAX_BYTES_CSV = 1_000_000
DISTANCIA_MAX_M = 1500                    # más lejos que esto de la red vial, el punto no sirve
RANGO_DEMANDA_KG = (10, 30000)            # el mismo que acepta el editor de la interfaz
RANGO_FRECUENCIA = (1, 3)
OBLIGATORIAS = ("lat", "lon", "demanda_kg", "frecuencia")
# El nombre del sector llega al HTML del mapa y a los CSV de salida. Solo se admiten letras,
# números y puntuación simple, y no puede empezar por =, +, -, @ (una planilla lo tomaría por fórmula).
NOMBRE_VALIDO = re.compile(r"^[\w(#][\w .,()#/+\-]{0,59}$")


def generar_sectores(G, n_sectores=config.N_SECTORES, semilla=config.SEMILLA_DATOS):
    """Devuelve (tabla de sectores, nodo del depósito).

    Con los valores por defecto genera exactamente los 25 sectores de los avances 1 y 2.
    Demanda por visita: lognormal de mediana 900 kg acotada a [300, 2500].
    Frecuencia semanal: 1, 2 o 3 visitas con probabilidades 0,3 / 0,4 / 0,3.
    """
    rng = np.random.default_rng(semilla)

    # Se sortean más candidatos que sectores para poder descartar nodos repetidos.
    m = n_sectores * 3
    ang = rng.uniform(0, 2 * np.pi, m)
    rad = config.RADIO_M * np.sqrt(rng.uniform(0, 1, m))
    lat_c = config.CENTRO[0] + rad * np.sin(ang) / 111320
    lon_c = config.CENTRO[1] + rad * np.cos(ang) / (111320 * np.cos(np.radians(config.CENTRO[0])))
    cand = ox.distance.nearest_nodes(G, X=lon_c, Y=lat_c)

    nodo_dep = ox.distance.nearest_nodes(G, X=config.DEPOSITO[1], Y=config.DEPOSITO[0])
    nodos = [n for n in pd.unique(cand) if n != nodo_dep][:n_sectores]

    frec = rng.choice([1, 2, 3], size=n_sectores, p=[0.3, 0.4, 0.3])
    dem = np.clip(np.round(rng.lognormal(np.log(900), 0.45, n_sectores), -1), 300, 2500)

    if len(nodos) != n_sectores:
        raise ValueError("La red no contiene suficientes nodos distintos para generar los sectores.")

    tabla = pd.DataFrame({
        "sector": [f"Sector {i + 1:02d}" for i in range(n_sectores)],
        "nodo": nodos,
        "lat": [G.nodes[n]["y"] for n in nodos],
        "lon": [G.nodes[n]["x"] for n in nodos],
        "demanda_kg": dem.astype(int),
        "frecuencia": frec,
    })
    return tabla[COLUMNAS], nodo_dep


def _numeros(crudo, columna, enteros=False):
    """Columna de texto a números. Acepta coma decimal; si falla, dice en qué fila y con qué valor."""
    texto = crudo[columna].str.strip().str.replace(",", ".", regex=False)
    numeros = pd.to_numeric(texto, errors="coerce")
    malos = numeros.isna() | np.isinf(numeros)
    if malos.any():
        fila = malos.idxmax()
        raise ValueError(f"Fila {fila + 2}: «{crudo[columna][fila]}» no es un número válido "
                         f"en la columna «{columna}».")
    if enteros and (numeros % 1 != 0).any():
        fila = (numeros % 1 != 0).idxmax()
        raise ValueError(f"Fila {fila + 2}: «{columna}» debe ser un número entero "
                         f"(se leyó «{crudo[columna][fila]}»; no uses separador de miles).")
    return numeros


def _en_rango(numeros, columna, minimo, maximo):
    fuera = (numeros < minimo) | (numeros > maximo)
    if fuera.any():
        fila = fuera.idxmax()
        raise ValueError(f"Fila {fila + 2}: «{columna}» vale {numeros[fila]:g} y debe estar "
                         f"entre {minimo:g} y {maximo:g}.")


def leer_sectores_csv(contenido, G):
    """Lee un CSV de sectores. Devuelve (tabla con las columnas de ``COLUMNAS``, avisos).

    ``contenido`` son los bytes del archivo. Columnas obligatorias: lat, lon, demanda_kg y
    frecuencia (1 a 3); opcional: sector. Acepta coma o punto y coma como separador y coma
    decimal. Cada punto se ubica en el nodo más cercano de la red vial ``G``, igual que los
    sectores sintéticos. Si algo no cumple lanza ValueError con la fila y el motivo, y no
    devuelve datos a medias.
    """
    if len(contenido) > MAX_BYTES_CSV:
        raise ValueError(f"El archivo pesa más de {MAX_BYTES_CSV // 1000} KB; un CSV de "
                         "sectores debería pesar mucho menos.")
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("latin-1")             # planillas exportadas en Windows
    if not texto.strip():
        raise ValueError("El archivo está vacío.")
    primera = texto.splitlines()[0]
    separador = ";" if primera.count(";") > primera.count(",") else ","
    try:
        crudo = pd.read_csv(io.StringIO(texto), sep=separador, dtype=str, skipinitialspace=True,
                            keep_default_na=False, nrows=MAX_SECTORES_CSV + 1)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise ValueError(f"No se pudo leer el CSV: {error}") from error
    crudo.columns = [c.strip().lower() for c in crudo.columns]
    faltan = [c for c in OBLIGATORIAS if c not in crudo.columns]
    if faltan:
        raise ValueError(f"Faltan columnas: {', '.join(faltan)}. Se esperan: sector (opcional), "
                         "lat, lon, demanda_kg y frecuencia.")
    if crudo.empty:
        raise ValueError("El archivo no tiene filas de datos.")
    if len(crudo) > MAX_SECTORES_CSV:
        raise ValueError(f"Hay más de {MAX_SECTORES_CSV} sectores; el máximo es "
                         f"{MAX_SECTORES_CSV}.")

    lat, lon = _numeros(crudo, "lat"), _numeros(crudo, "lon")
    _en_rango(lat, "lat", -90, 90)
    _en_rango(lon, "lon", -180, 180)
    demanda = _numeros(crudo, "demanda_kg", enteros=True)
    _en_rango(demanda, "demanda_kg", *RANGO_DEMANDA_KG)
    frecuencia = _numeros(crudo, "frecuencia", enteros=True)
    _en_rango(frecuencia, "frecuencia", *RANGO_FRECUENCIA)

    if "sector" in crudo.columns:
        nombres = crudo["sector"].str.strip()
        nombres = nombres.where(nombres != "", [f"Sector {i + 1:02d}" for i in range(len(crudo))])
    else:
        nombres = pd.Series([f"Sector {i + 1:02d}" for i in range(len(crudo))])
    for fila, nombre in enumerate(nombres):
        if not NOMBRE_VALIDO.fullmatch(nombre):
            raise ValueError(f"Fila {fila + 2}: el nombre «{nombre}» no es válido. Usa hasta 60 "
                             "letras, números, espacios o . , ( ) # / + - y no empieces con "
                             "=, +, - ni @.")
    if nombres.duplicated().any():
        raise ValueError(f"El nombre «{nombres[nombres.duplicated()].iloc[0]}» está repetido; "
                         "cada sector necesita un nombre distinto.")

    nodos, metros = ox.distance.nearest_nodes(G, X=lon.to_numpy(), Y=lat.to_numpy(),
                                              return_dist=True)
    lejos = metros > DISTANCIA_MAX_M
    if lejos.any():
        fila = int(np.argmax(lejos))
        raise ValueError(f"Fila {fila + 2}: el punto ({lat[fila]:g}, {lon[fila]:g}) queda a "
                         f"{metros[fila]:,.0f} m de la red vial de Chillán (máximo "
                         f"{DISTANCIA_MAX_M} m). ¿Están invertidas la latitud y la longitud?")

    tabla = pd.DataFrame({
        "sector": nombres.to_numpy(), "nodo": list(nodos),
        "lat": [G.nodes[n]["y"] for n in nodos], "lon": [G.nodes[n]["x"] for n in nodos],
        "demanda_kg": demanda.astype(int).to_numpy(), "frecuencia": frecuencia.astype(int).to_numpy(),
    })[COLUMNAS]
    avisos = []
    repetidos = tabla["nodo"].duplicated(keep=False)
    if repetidos.any():
        avisos.append(f"{int(repetidos.sum())} sectores comparten nodo de la red con otro "
                      "(quedan a distancia 0 entre sí).")
    return tabla, avisos
