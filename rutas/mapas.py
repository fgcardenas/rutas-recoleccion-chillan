"""Mapas Folium de las rutas sobre las calles reales."""

from html import escape

import folium
import networkx as nx

from . import config

# Color de cada método en los gráficos.
COLORES_METODOS = ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00", "#a65628"]

# En los mapas el color es del camión: diez colores que se distinguen sobre el fondo del mapa.
COLORES = [
    "#e6194b",
    "#1f5fd0",
    "#2ca02c",
    "#8e24aa",
    "#f57c00",
    "#111111",
    "#ff4fd8",
    "#00a3b4",
    "#8b5a2b",
    "#808000",
]

# Si hay más camiones que colores, los colores se repiten con otro tipo de línea.
TRAZOS = (None, "12 12", "2 12", "14 10 2 10")


def colores_por_metodo(nombres):
    """Color de cada método según su posición, igual en todos los gráficos."""
    return {n: COLORES_METODOS[i % len(COLORES_METODOS)] for i, n in enumerate(nombres)}


def estilo_camion(k):
    """(color, trazo) del camión ``k`` (desde 0).

    Primero cambia el color, con línea continua (trazo ``None``). Cuando se acaban los colores
    vuelven a empezar con el trazo siguiente.
    """
    vuelta, i = divmod(k, len(COLORES))
    return COLORES[i], TRAZOS[vuelta % len(TRAZOS)]


def _muestra(k):
    """Trozo de línea con el color y el trazo del camión ``k``, para leyendas."""
    color, trazo = estilo_camion(k)
    dash = f' stroke-dasharray="{trazo}"' if trazo else ""
    return (
        f'<svg width="46" height="10" style="vertical-align:middle">'
        f'<line x1="3" y1="5" x2="43" y2="5" stroke="{color}" stroke-width="5" '
        f'stroke-linecap="round"{dash}/></svg>'
    )


def _leyenda_camiones(n_camiones):
    """Cuadro fijo con el color (y trazo) de cada camión en el mapa comparativo."""
    filas = [f"<div>{_muestra(k)} Camión {k + 1}</div>" for k in range(n_camiones)]
    if n_camiones > len(COLORES):
        filas.append(
            f'<div style="font-size:12px">Desde el camión {len(COLORES) + 1} se repiten '
            f"los colores con otro tipo de línea.</div>"
        )
    return (
        '<div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:#fff;'
        "color:#222;border:1px solid #999;border-radius:4px;padding:6px 10px;"
        'max-width:230px;max-height:80%;overflow:auto;font:13px sans-serif">'
        "<b>Camiones</b>" + "".join(filas) + "</div>"
    )


def _mapa_base(zoom):
    """Mapa centrado en Chillán con un único fondo de OpenStreetMap, sin selector de fondo."""
    m = folium.Map(location=config.CENTRO, zoom_start=zoom, tiles=None)
    folium.TileLayer("OpenStreetMap", control=False).add_to(m)
    return m


def _coords_tramo(G, a, b, cache):
    if (a, b) not in cache:
        camino = nx.shortest_path(G, a, b, weight="length")
        puntos = [(G.nodes[camino[0]]["y"], G.nodes[camino[0]]["x"])]
        for u, v in zip(camino[:-1], camino[1:]):
            arista = min(G[u][v].values(), key=lambda e: e["length"])
            if "geometry" in arista:  # la calle tiene curvas
                puntos += [(y, x) for x, y in arista["geometry"].coords][1:]
            else:
                puntos.append((G.nodes[v]["y"], G.nodes[v]["x"]))
        cache[(a, b)] = puntos
    return cache[(a, b)]


def _puntos_ruta(G, ruta, nodos, cache):
    secuencia = [nodos[0]] + [nodos[c] for c in ruta] + [nodos[0]]
    puntos = []
    for a, b in zip(secuencia[:-1], secuencia[1:]):
        puntos += _coords_tramo(G, a, b, cache)
    return puntos


def mapa_rutas(G, rutas, seleccion, nodos):
    """Un método: una capa por camión, y cada sector muestra su orden de visita."""
    m = _mapa_base(13)
    cache, todos = {}, []

    for k, ruta in enumerate(rutas):
        color, trazo = estilo_camion(k)
        capa = folium.FeatureGroup(name=f"{_muestra(k)} Camión {k + 1}", show=True)

        puntos = _puntos_ruta(G, ruta, nodos, cache)
        todos += puntos
        folium.PolyLine(
            puntos, color=color, weight=5, opacity=0.8, dash_array=trazo, tooltip=f"Camión {k + 1}"
        ).add_to(capa)

        for orden, c in enumerate(ruta, 1):
            _marcador_de_parada(seleccion.iloc[c - 1], k, orden, color, trazo).add_to(capa)
        capa.add_to(m)

    deposito = (G.nodes[nodos[0]]["y"], G.nodes[nodos[0]]["x"])
    folium.Marker(
        deposito, tooltip="Depósito", icon=folium.Icon(color="black", icon="home")
    ).add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    _encuadrar(m, todos)
    return m


def _marcador_de_parada(sector, k, orden, color, trazo):
    """Círculo numerado con el orden de visita; hueco y segmentado si el camión repite color."""
    if trazo:
        estilo = f"background:#fff;color:{color};border:3px dashed {color};line-height:20px"
    else:
        estilo = f"background:{color};color:#fff;border:2px solid #fff;line-height:22px"

    icono = folium.DivIcon(
        icon_size=(26, 26),
        icon_anchor=(13, 13),
        html=(
            f'<div style="box-sizing:border-box;border-radius:50%;width:26px;height:26px;'
            f'text-align:center;font:bold 13px sans-serif;{estilo}">{orden}</div>'
        ),
    )
    texto = (
        f"{escape(str(sector['sector']))}: camión {k + 1}, parada {orden}, "
        f"{int(sector['demanda_kg'])} kg"
    )
    return folium.Marker((sector["lat"], sector["lon"]), tooltip=texto, icon=icono)


def _encuadrar(m, puntos):
    """Ajusta el mapa para que se vean todos los puntos."""
    if puntos:
        m.fit_bounds(
            [
                [min(p[0] for p in puntos), min(p[1] for p in puntos)],
                [max(p[0] for p in puntos), max(p[1] for p in puntos)],
            ]
        )


def mapa_metodos(G, soluciones, seleccion, nodos, otros=None):
    """Compara métodos: una capa por método ({nombre: rutas}), que se ven de a una.

    El color distingue a los camiones (ver ``estilo_camion``) y una leyenda fija lo explica. Los
    métodos comparten colores, así que las capas son excluyentes. ``otros`` son los sectores que
    ese día no se visitan: se dibujan en gris para ver todos los puntos.
    """
    m = _mapa_base(14)
    cache = {}
    for i, (nombre, rutas) in enumerate(soluciones.items()):
        capa = folium.FeatureGroup(name=escape(nombre), overlay=False, show=(i == 0))
        for k, ruta in enumerate(rutas):
            color, trazo = estilo_camion(k)
            folium.PolyLine(
                _puntos_ruta(G, ruta, nodos, cache),
                color=color,
                weight=5,
                opacity=0.85,
                dash_array=trazo,
                tooltip=f"{nombre}, camión {k + 1}",
            ).add_to(capa)
        capa.add_to(m)
    _marcar_otros(m, otros)
    _marcar_puntos(m, G, seleccion, nodos[0])
    folium.LayerControl(collapsed=False).add_to(m)
    n_camiones = max((len(rutas) for rutas in soluciones.values()), default=0)
    m.get_root().html.add_child(folium.Element(_leyenda_camiones(n_camiones)))
    return m


def _marcar_otros(m, otros):
    """Sectores que no se visitan el día elegido: puntos grises."""
    if otros is None:
        return
    for _, f in otros.iterrows():
        folium.CircleMarker(
            (f["lat"], f["lon"]),
            radius=3,
            color="#9aa0a6",
            weight=1,
            fill=True,
            fill_color="#9aa0a6",
            fill_opacity=0.8,
            tooltip=f"{escape(str(f['sector']))}: no se visita este día "
            f"({f['demanda_kg']} kg, {f['frecuencia']} veces por semana)",
        ).add_to(m)


def _marcar_puntos(m, G, seleccion, deposito):
    """Un círculo por sector (con su demanda y frecuencia) y el marcador del depósito."""
    for _, f in seleccion.iterrows():
        folium.CircleMarker(
            (f["lat"], f["lon"]),
            radius=5,
            color="#222",
            fill=True,
            fill_color="#fff",
            fill_opacity=1,
            tooltip=f"{escape(str(f['sector']))}: {f['demanda_kg']} kg, "
            f"{f['frecuencia']} veces por semana",
        ).add_to(m)
    folium.Marker(
        (G.nodes[deposito]["y"], G.nodes[deposito]["x"]),
        tooltip="Depósito",
        icon=folium.Icon(color="black", icon="home"),
    ).add_to(m)


def mapa_sectores(G, seleccion, deposito, otros=None):
    """Vista previa sin rutas: dónde quedan los sectores antes de planificar."""
    m = _mapa_base(13)
    _marcar_otros(m, otros)
    _marcar_puntos(m, G, seleccion, deposito)
    lats = [*seleccion["lat"], G.nodes[deposito]["y"]]
    lons = [*seleccion["lon"], G.nodes[deposito]["x"]]
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])
    return m
