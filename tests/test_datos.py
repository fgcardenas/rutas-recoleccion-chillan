"""Carga de sectores desde un CSV: lo que acepta y cada motivo por el que lo rechaza."""

import pandas as pd
import pytest

from rutas import config, datos
from rutas.datos import COLUMNAS, leer_sectores_csv

CABECERA = "sector,lat,lon,demanda_kg,frecuencia"


@pytest.fixture
def punto(chillan):
    """Coordenadas de un sector real de la red (para armar filas válidas)."""
    s = chillan[1].iloc[0]
    return s["lat"], s["lon"]


def csv(*filas, cabecera=CABECERA):
    return ("\n".join([cabecera, *filas]) + "\n").encode("utf-8")


def test_ida_y_vuelta_con_los_sectores_sinteticos(chillan):
    G, sectores, _ = chillan
    contenido = sectores.drop(columns="nodo").to_csv(index=False).encode("utf-8")
    tabla, avisos = leer_sectores_csv(contenido, G)
    assert list(tabla.columns) == COLUMNAS and avisos == []
    pd.testing.assert_frame_equal(tabla, sectores, check_dtype=False)


def test_acepta_punto_y_coma_coma_decimal_bom_y_encabezados_con_espacios(chillan, punto):
    lat, lon = punto
    texto = (
        f" Sector ; LAT ;Lon;Demanda_KG; frecuencia \nNorte;{str(lat).replace('.', ',')};"
        f"{str(lon).replace('.', ',')};900;2\n"
    )
    tabla, _ = leer_sectores_csv(b"\xef\xbb\xbf" + texto.encode("utf-8"), chillan[0])
    assert tabla.loc[0, "sector"] == "Norte" and tabla.loc[0, "demanda_kg"] == 900
    assert tabla.loc[0, "frecuencia"] == 2 and tabla.loc[0, "nodo"] == chillan[1].loc[0, "nodo"]


def test_sin_columna_sector_los_nombra_por_orden(chillan, punto):
    lat, lon = punto
    contenido = f"lat,lon,demanda_kg,frecuencia\n{lat},{lon},500,1\n{lat},{lon},700,3\n".encode()
    tabla, avisos = leer_sectores_csv(contenido, chillan[0])
    assert list(tabla["sector"]) == ["Sector 001", "Sector 002"]
    assert avisos and "comparten nodo" in avisos[0]  # dos puntos iguales caen en el mismo nodo


@pytest.mark.parametrize(
    "filas, mensaje",
    [
        (["A,{lat},{lon},900,4"], "entre 1 y 3"),
        (["A,{lat},{lon},900,0"], "entre 1 y 3"),
        (["A,{lat},{lon},5,1"], "entre 10 y 30000"),
        (["A,{lat},{lon},99999,1"], "entre 10 y 30000"),
        (["A,{lat},{lon},1.500,1"], "número entero"),  # separador de miles mal puesto
        (["A,{lat},{lon},abc,1"], "no es un número válido"),
        (["A,{lat},{lon},,1"], "no es un número válido"),
        (["A,95,{lon},900,1"], "entre -90 y 90"),
        (["A,{lon},{lat},900,1"], "red vial"),  # latitud y longitud invertidas
        (["A,{lat},{lon},900,1", "A,{lat},{lon},800,1"], "repetido"),
        (["<script>,{lat},{lon},900,1"], "no es válido"),
        (["=SUMA(A1),{lat},{lon},900,1"], "no es válido"),
        (["-cmd,{lat},{lon},900,1"], "no es válido"),
        (["`${{x}}`,{lat},{lon},900,1"], "no es válido"),  # {{ }}: llaves literales en format
    ],
)
def test_rechaza_datos_invalidos_con_un_mensaje_claro(chillan, punto, filas, mensaje):
    lat, lon = punto
    contenido = csv(*(f.format(lat=lat, lon=lon) for f in filas))
    with pytest.raises(ValueError, match=mensaje):
        leer_sectores_csv(contenido, chillan[0])


def test_nombres_con_acentos_y_puntuacion_simple_son_validos(chillan, punto):
    lat, lon = punto
    contenido = csv(
        f"Villa Ñuble (norte) #2,{lat},{lon},900,1", f"Población Los Álamos,{lat},{lon},800,2"
    )
    tabla, _ = leer_sectores_csv(contenido, chillan[0])
    assert list(tabla["sector"]) == ["Villa Ñuble (norte) #2", "Población Los Álamos"]


def test_rechaza_un_nombre_con_salto_de_linea(chillan, punto):
    lat, lon = punto
    contenido = f'sector,lat,lon,demanda_kg,frecuencia\n"A\nB",{lat},{lon},900,1\n'.encode()
    with pytest.raises(ValueError, match="no es válido"):
        leer_sectores_csv(contenido, chillan[0])


def test_el_mensaje_indica_la_fila_del_archivo(chillan, punto):
    lat, lon = punto
    contenido = csv(f"A,{lat},{lon},900,1", f"B,{lat},{lon},900,7")  # el error es la 3.ª línea
    with pytest.raises(ValueError, match="Fila 3"):
        leer_sectores_csv(contenido, chillan[0])


def test_rechaza_columnas_faltantes_archivo_vacio_y_exceso_de_filas(chillan, punto):
    lat, lon = punto
    G = chillan[0]
    with pytest.raises(ValueError, match="Faltan columnas: frecuencia"):
        leer_sectores_csv(f"sector,lat,lon,demanda_kg\nA,{lat},{lon},900\n".encode(), G)
    with pytest.raises(ValueError, match="vacío"):
        leer_sectores_csv(b"  \n", G)
    with pytest.raises(ValueError, match="no tiene filas"):
        leer_sectores_csv(csv(), G)
    muchas = [f"S{i},{lat},{lon},900,1" for i in range(datos.MAX_SECTORES_CSV + 1)]
    with pytest.raises(ValueError, match="Hay más de"):
        leer_sectores_csv(csv(*muchas), G)
    with pytest.raises(ValueError, match="pesa más"):
        leer_sectores_csv(b"x" * (datos.MAX_BYTES_CSV + 1), G)


def test_los_sectores_del_proyecto_vienen_del_archivo_del_repositorio(chillan):
    G, sectores, deposito = chillan
    assert len(sectores) == config.N_SECTORES == 120
    assert list(sectores.columns) == COLUMNAS
    assert sectores["nodo"].is_unique and deposito not in set(sectores["nodo"])
    assert sectores["sector"].is_unique and sectores["sector"].iloc[-1] == "Sector 120"
    assert (
        sectores["demanda_kg"].between(300, 2500).all()
        and sectores["frecuencia"].between(1, 3).all()
    )
    # Las coordenadas son las del nodo de la red vial al que pertenece cada sector.
    assert all(
        G.nodes[n]["y"] == lat and G.nodes[n]["x"] == lon
        for n, lat, lon in zip(sectores["nodo"], sectores["lat"], sectores["lon"])
    )


def test_al_pedir_menos_sectores_se_usan_los_primeros(chillan):
    G = chillan[0]
    todos, deposito = datos.cargar_sectores(G)
    for cantidad in (config.MIN_SECTORES, 25, 60, 119):
        tabla, dep = datos.cargar_sectores(G, cantidad)
        pd.testing.assert_frame_equal(tabla, todos.head(cantidad))
        assert dep == deposito


def test_el_archivo_coincide_con_el_sorteo_con_semilla_fija(chillan):
    """Si NumPy cambiara su generador, fallaría aquí y no en silencio: el archivo manda."""
    G, sectores, deposito = chillan
    sorteados, dep = datos.sectores_a_pedido(G, config.MAX_SECTORES)
    pd.testing.assert_frame_equal(sorteados, sectores, check_dtype=False)
    assert dep == deposito


def test_a_pedido_los_primeros_25_vienen_de_generar_sectores(chillan):
    G = chillan[0]
    tabla, dep = datos.sectores_a_pedido(G, 25)
    base, nodo = datos.generar_sectores(G)
    pd.testing.assert_frame_equal(tabla, base)
    assert dep == nodo


def test_a_pedido_al_subir_la_cantidad_solo_agrega_sectores(chillan):
    G = chillan[0]
    todos, deposito = datos.sectores_a_pedido(G, config.MAX_SECTORES)
    for cantidad in (config.MIN_SECTORES, 25, 26, 60):
        tabla, _ = datos.sectores_a_pedido(G, cantidad)
        pd.testing.assert_frame_equal(tabla, todos.head(cantidad), check_dtype=False)
    assert len(todos) == config.MAX_SECTORES
    assert todos["nodo"].is_unique and deposito not in set(todos["nodo"])


@pytest.mark.parametrize("cantidad", [config.MIN_SECTORES - 1, config.MAX_SECTORES + 1])
def test_rechaza_cantidades_fuera_de_rango(chillan, cantidad):
    for funcion in (datos.sectores_a_pedido, datos.cargar_sectores):
        with pytest.raises(ValueError, match="entre 20 y 120"):
            funcion(chillan[0], cantidad)
