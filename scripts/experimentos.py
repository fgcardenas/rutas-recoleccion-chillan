"""Batería completa de experimentos. Guarda tablas y figuras en ``resultados/``.

    python scripts/experimentos.py                      # todos (varias decenas de minutos)
    python scripts/experimentos.py lunes semana         # solo algunos
    python scripts/experimentos.py --rapido             # prueba de funcionamiento

Los tres métodos (algoritmo genético, vecino más cercano y OR-Tools) no usan el tiempo como
criterio de parada: el algoritmo genético se detiene por generaciones y OR-Tools por cantidad de
soluciones. Por eso los resultados son los mismos en cualquier computador.
"""

import argparse
import json
import math
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from rutas import calendario, config, datos, grafo
from rutas import planificador as pl
from rutas.exacto import resolver_exacto
from rutas.instancias import cargar_instancia

OPTIMOS_CVRPLIB = {"A-n32-k5": 784, "A-n45-k6": 944, "A-n60-k9": 1354, "A-n80-k10": 1763}
ESTOCASTICOS = (pl.AG,)


class Ajustes:
    """Cuántas semillas y cuánta búsqueda usa cada tipo de experimento."""

    def __init__(self, rapido, procesos, salida):
        self.rapido, self.procesos, self.salida = rapido, procesos, salida

        # Semillas del algoritmo genético (el mínimo del enunciado es 5).
        self.semillas = 2 if rapido else 5  # comparación principal
        self.semillas_parametros = 2 if rapido else 5  # cruce, mutación y población
        self.semillas_cortas = 2 if rapido else 3  # los demás barridos

        # Soluciones de OR-Tools: normal y con seis veces más búsqueda.
        self.soluciones = 30 if rapido else config.ORTOOLS_SOLUCIONES
        self.soluciones_largas = 6 * self.soluciones


# ----------------------------------------------------------------------------------------
# Ejecución en paralelo
# ----------------------------------------------------------------------------------------
def _tarea(t):
    """Una corrida (se ejecuta en un proceso aparte)."""
    P, metodo, semilla = t["P"], t["metodo"], t["semilla"]
    r = pl.resolver(P, metodo, semilla, t.get("config"), soluciones_ortools=t["soluciones"])
    fila = {**t["etiqueta"], "metodo": t.get("nombre", metodo), "semilla": semilla}
    if r is None:
        return {**fila, "factible": False}, None
    fila.update(r["metricas"])
    fila["ejecucion_s"] = r["cpu_s"]
    fila["t_mejor_s"] = r.get("t_mejor_s")
    curva = None
    if "logbook" in r:
        log = r["logbook"]
        curva = list(zip(log.select("gen"), log.select("t"), log.select("min")))
    fila["rutas"] = json.dumps(r["rutas"])
    return fila, curva


def correr(aj, tareas, titulo):
    """Ejecuta las tareas en varios procesos. Devuelve la tabla de corridas y sus curvas."""
    t0 = time.time()
    print(f"  {titulo}: {len(tareas)} corridas…", flush=True)
    with ProcessPoolExecutor(max_workers=aj.procesos) as pool:
        salida = list(pool.map(_tarea, tareas))
    print(f"  {titulo}: listo en {time.time() - t0:.0f} s", flush=True)
    df = pd.DataFrame([f for f, _ in salida])
    df["gasto_clp"] = pl.gasto_combustible(df["combustible"])
    return df, [c for _, c in salida]


def tareas_de(aj, P, metodos, semillas, etiqueta, configs=None):
    """Una tarea por método; el algoritmo genético, una por semilla."""
    lista = []
    for m in metodos:
        extra = dict((configs or {}).get(m, {}))
        if m == pl.AG and aj.rapido:
            extra.update(pop=10, gens=20)
        for s in range(semillas if m in ESTOCASTICOS else 1):
            lista.append(
                dict(
                    P=P,
                    metodo=m,
                    semilla=s,
                    etiqueta=etiqueta,
                    config=extra,
                    soluciones=aj.soluciones,
                )
            )
    return lista


def resumir(df, grupos):
    """Media, desviación y mejor valor por grupo (la calidad, sobre corridas factibles)."""
    total = df.groupby(grupos, sort=False).agg(
        corridas=("semilla", "size"),
        factibles=("factible", "sum"),
        ejecucion_media_s=("ejecucion_s", "mean"),
    )
    ok = df[df["factible"].astype(bool)]
    calidad = ok.groupby(grupos, sort=False).agg(
        fitness_medio=("fitness", "mean"),
        fitness_desv=("fitness", "std"),
        fitness_mejor=("fitness", "min"),
        distancia_media_km=("distancia", "mean"),
        distancia_desv_km=("distancia", "std"),
        distancia_mejor_km=("distancia", "min"),
        combustible_medio_l=("combustible", "mean"),
        combustible_desv_l=("combustible", "std"),
        gasto_medio_clp=("gasto_clp", "mean"),
        camiones_medios=("camiones", "mean"),
        t_mejor_medio_s=("t_mejor_s", "mean"),
    )
    return total.join(calidad).reset_index()


def _flota_con_holgura(demanda_kg):
    """Camiones que pide la demanda con 15 % de holgura (como mínimo, la flota por defecto)."""
    return max(config.N_CAMIONES, math.ceil(demanda_kg / config.CAPACIDAD_KG * 1.15))


class Contexto:
    """Carga la red vial y los sectores, y arma los problemas de cada día."""

    def __init__(self):
        self.G = grafo.cargar_grafo()
        self.sectores, self.deposito = datos.cargar_sectores(self.G)

    def dia(self, dia, cantidad=config.N_SECTORES, dias=config.DIAS_LABORALES):
        """Un día del calendario balanceado con los primeros ``cantidad`` sectores."""
        tabla = calendario.asignar_dias(self.sectores.head(cantidad), dias)
        sel = calendario.sectores_del_dia(tabla, dia)
        flota = _flota_con_holgura(sel["demanda_kg"].sum())
        return pl.crear_problema(self.G, sel, self.deposito, flota)[0]


# ----------------------------------------------------------------------------------------
# Experimentos
# ----------------------------------------------------------------------------------------
def exp_lunes(aj, ctx):
    """Escenario principal: el lunes con los 120 sectores y 10 camiones."""
    P = ctx.dia("Lunes")
    df, curvas = correr(aj, tareas_de(aj, P, pl.METODOS, aj.semillas, {}), "Lunes")
    df.to_csv(aj.salida / "lunes_corridas.csv", index=False)

    res = resumir(df, ["metodo"])
    base = res.set_index("metodo")
    for ref, sufijo in ((pl.VECINO, "vecino"), (pl.ORTOOLS, "ortools")):
        for col, et in (
            ("distancia_media_km", "dist"),
            ("combustible_medio_l", "comb"),
            ("gasto_medio_clp", "gasto"),
            ("fitness_medio", "fit"),
        ):
            res[f"mejora_{et}_vs_{sufijo}_pct"] = (1 - res[col] / base.at[ref, col]) * 100
    res.to_csv(aj.salida / "lunes_resumen.csv", index=False)

    _wilcoxon_frente_a_ortools(aj, df, base)
    _grafico_lunes(aj, P, df, curvas, base)


def _wilcoxon_frente_a_ortools(aj, df, base):
    """Prueba de Wilcoxon: ¿el fitness del algoritmo es menor que el de OR-Tools?"""
    ag = df[df.metodo == pl.AG].sort_values("semilla")["fitness"]
    referencia = float(base.at[pl.ORTOOLS, "fitness_medio"])
    prueba = wilcoxon(ag - referencia, alternative="less") if len(ag) >= 5 else None
    pd.DataFrame(
        [
            {
                "comparacion": f"{pl.AG} frente a {pl.ORTOOLS} (fitness)",
                "semillas": len(ag),
                "estadistico": getattr(prueba, "statistic", float("nan")),
                "p_valor": getattr(prueba, "pvalue", float("nan")),
            }
        ]
    ).to_csv(aj.salida / "lunes_wilcoxon.csv", index=False)


def _promediar_curvas(series):
    """Promedia curvas de distinto largo extendiendo cada una con su último mejor valor."""
    validas = [list(s) for s in series if s]
    if not validas:
        return np.array([np.nan]), np.array([np.nan])
    largo = max(len(s) for s in validas)
    matriz = np.array([s + [s[-1]] * (largo - len(s)) for s in validas], dtype=float)
    return matriz.mean(axis=0), matriz.std(axis=0)


def _grafico_lunes(aj, P, df, curvas, base):
    """Convergencia del algoritmo frente a los otros métodos, y gasto en combustible."""
    fig, (ax_curva, ax_gasto) = plt.subplots(1, 2, figsize=(13, 5.2))

    # Convergencia: se promedian todas las semillas extendiendo las que terminaron antes.
    series = [
        [x[2] for x in c]
        for (_, f), c in zip(df.iterrows(), curvas)
        if f["metodo"] == pl.AG and c
    ]
    media, desv = _promediar_curvas(series)
    generaciones = range(len(media))
    ax_curva.plot(generaciones, media, color="#1f77b4", lw=2, label=pl.AG)
    ax_curva.fill_between(generaciones, media - desv, media + desv, alpha=0.18, color="#1f77b4")
    for metodo, color, estilo in ((pl.ORTOOLS, "#d62728", "--"), (pl.VECINO, "#7f7f7f", ":")):
        ax_curva.axhline(base.at[metodo, "fitness_medio"], color=color, ls=estilo, label=metodo)
    ax_curva.set(
        xlabel="Generación",
        ylabel="Mejor fitness (menor es mejor)",
        title=f"Lunes, {P.n} sectores: convergencia del algoritmo genético",
    )
    ax_curva.grid(alpha=0.25)
    ax_curva.legend(loc="center left", fontsize=8.5)

    # Zoom sobre el tramo del AG y OR-Tools para que la bajada no quede aplastada por el vecino.
    if np.isfinite(media).all():
        zoom = ax_curva.inset_axes([0.44, 0.42, 0.53, 0.44])
        zoom.plot(generaciones, media, color="#1f77b4", lw=1.8)
        zoom.fill_between(generaciones, media - desv, media + desv, alpha=0.18, color="#1f77b4")
        ortools_fit = base.at[pl.ORTOOLS, "fitness_medio"]
        zoom.axhline(ortools_fit, color="#d62728", ls="--", lw=1.2)
        piso = min(float((media - desv).min()), ortools_fit)
        techo = max(float((media + desv).max()), ortools_fit)
        margen = max(0.3, (techo - piso) * 0.15)
        zoom.set_ylim(piso - margen, techo + margen)
        zoom.set_title("Detalle: AG vs OR-Tools", fontsize=8.5)
        zoom.tick_params(labelsize=8)
        zoom.grid(alpha=0.25)

    # Gasto en combustible de cada método.
    orden = base.reindex(pl.METODOS)
    colores = ["#1f77b4", "#7f7f7f", "#d62728"]
    ax_gasto.bar(range(len(orden)), orden["gasto_medio_clp"] / 1000, color=colores)
    ax_gasto.set_xticks(range(len(orden)), orden.index)
    ax_gasto.set(
        ylabel=f"Miles de pesos (a ${config.PRECIO_LITRO_CLP} el litro)",
        title="Gasto en combustible del lunes (menos es mejor)",
    )
    ax_gasto.grid(axis="y", alpha=0.25)
    _guardar(fig, aj.salida / "lunes_convergencia.png")


def _guardar(fig, ruta):
    fig.tight_layout()
    fig.savefig(ruta, dpi=150)
    plt.close(fig)


def _problemas_semana(ctx, dias=config.DIAS_LABORALES, cantidad=config.N_SECTORES):
    """{día: problema} del calendario balanceado."""
    tabla = calendario.asignar_dias(ctx.sectores.head(cantidad), dias)
    problemas = {}
    for dia in dias:
        sel = calendario.sectores_del_dia(tabla, dia)
        if not sel.empty:
            flota = _flota_con_holgura(sel["demanda_kg"].sum())
            problemas[dia] = pl.crear_problema(ctx.G, sel, ctx.deposito, flota)[0]
    return problemas


def exp_semana(aj, ctx):
    """Todos los días de la semana (lunes a sábado) con los 120 sectores."""
    tareas = []
    for dia, P in _problemas_semana(ctx).items():
        tareas += tareas_de(aj, P, pl.METODOS, aj.semillas_cortas, {"dia": dia})
    df, _ = correr(aj, tareas, "Semana")
    df.to_csv(aj.salida / "semana_corridas.csv", index=False)
    dias = resumir(df, ["dia", "metodo"])
    dias.to_csv(aj.salida / "semana_por_dia.csv", index=False)

    completo = dias.groupby("metodo", sort=False)["factibles"].min() > 0
    total = (
        dias.groupby("metodo", sort=False)[
            ["distancia_media_km", "combustible_medio_l", "gasto_medio_clp", "fitness_medio"]
        ]
        .sum()
        .reset_index()
    )
    total["todos_los_dias_factibles"] = completo.values
    total["gasto_anual_estimado_clp"] = total["gasto_medio_clp"] * 52
    for ref, sufijo in ((pl.VECINO, "vecino"), (pl.ORTOOLS, "ortools")):
        r = total.set_index("metodo").loc[ref]
        for col, et in (
            ("distancia_media_km", "dist"),
            ("combustible_medio_l", "comb"),
            ("fitness_medio", "fit"),
        ):
            total[f"mejora_{et}_vs_{sufijo}_pct"] = (1 - total[col] / r[col]) * 100
    total.to_csv(aj.salida / "semana_totales.csv", index=False)

    nombres = [x for x in config.DIAS_SEMANA if x in set(dias.dia)]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ancho = 0.8 / len(pl.METODOS)
    for i, m in enumerate(pl.METODOS):
        v = dias[dias.metodo == m].set_index("dia").reindex(nombres)
        ax.bar(np.arange(len(nombres)) + i * ancho, v["fitness_medio"], ancho, label=m)
    ax.set_xticks(np.arange(len(nombres)) + 0.4 - ancho / 2, nombres)
    ax.set(ylabel="Fitness medio (menor es mejor)", title="Semana balanceada: fitness por día")
    ax.legend(ncols=3, fontsize=8)
    ax.set_ylim(0, dias["fitness_medio"].max() * 1.25)
    _guardar(fig, aj.salida / "semana.png")


def exp_variantes(aj, ctx):
    """Semana balanceada trabajando lunes a viernes, a sábado o a domingo."""
    tareas = []
    for nombre, n_dias in (("Lunes a viernes", 5), ("Lunes a sábado", 6), ("Lunes a domingo", 7)):
        dias = config.DIAS_SEMANA[:n_dias]
        for dia, P in _problemas_semana(ctx, dias).items():
            tareas += tareas_de(
                aj,
                P,
                pl.METODOS,
                aj.semillas_cortas,
                {
                    "jornada": nombre,
                    "dias": n_dias,
                    "dia": dia,
                    "demanda_kg": int(P.dem.sum()),
                    "sectores": P.n,
                },
            )
    df, _ = correr(aj, tareas, "Variantes de jornada")
    df.to_csv(aj.salida / "variantes_corridas.csv", index=False)
    por_dia = (
        df.groupby(["jornada", "dias", "dia", "metodo"], sort=False)
        .agg(
            sectores=("sectores", "first"),
            demanda_kg=("demanda_kg", "first"),
            distancia=("distancia", "mean"),
            combustible=("combustible", "mean"),
            gasto_clp=("gasto_clp", "mean"),
            tiempo_h=("tiempo_h", "mean"),
            fitness=("fitness", "mean"),
            camiones=("camiones", "mean"),
            factible=("factible", "min"),
        )
        .reset_index()
    )
    res = (
        por_dia.groupby(["jornada", "metodo"], sort=False)
        .agg(
            distancia_semana_km=("distancia", "sum"),
            combustible_semana_l=("combustible", "sum"),
            gasto_semana_clp=("gasto_clp", "sum"),
            horas_semana=("tiempo_h", "sum"),
            fitness_semana=("fitness", "sum"),
            camiones_max_dia=("camiones", "max"),
            sectores_max_dia=("sectores", "max"),
            demanda_max_dia_kg=("demanda_kg", "max"),
            factible=("factible", "min"),
        )
        .reset_index()
    )
    res.to_csv(aj.salida / "variantes_resumen.csv", index=False)


def exp_operadores(aj, ctx):
    """Cruce (OX o PMX) y mutación (intercambio o inversión) del algoritmo genético."""
    P = ctx.dia("Lunes", 100)
    tareas = []
    for cruce in ("OX", "PMX"):
        for mut in ("swap", "inversion"):
            nombre = f"{cruce} + {'intercambio' if mut == 'swap' else 'inversión'}"
            tareas += tareas_de(
                aj,
                P,
                (pl.AG,),
                aj.semillas_parametros,
                {"configuracion": nombre},
                {pl.AG: {"cruce": cruce, "mutacion": mut}},
            )
    df, curvas = correr(aj, tareas, "Operadores")
    df.to_csv(aj.salida / "operadores_corridas.csv", index=False)
    res = resumir(df, ["configuracion"])
    res.to_csv(aj.salida / "operadores_resumen.csv", index=False)

    fig, ax = plt.subplots(figsize=(10, 5.5))
    for nombre in df.configuracion.unique():
        cs = [
            [x[2] for x in c]
            for (_, f), c in zip(df.iterrows(), curvas)
            if f["configuracion"] == nombre and c
        ]
        media, desv = _promediar_curvas(cs)
        ax.plot(media, label=nombre)
        ax.fill_between(range(len(media)), media - desv, media + desv, alpha=0.12)
    ax.set(
        xlabel="Generación",
        ylabel="Mejor fitness (menor es mejor)",
        title=f"Algoritmo genético ({P.n} sectores): efecto del cruce y la mutación",
    )
    ax.grid(alpha=0.25)
    ax.legend()
    _guardar(fig, aj.salida / "operadores.png")


def exp_parametros(aj, ctx):
    """Efecto del tamaño de población y de la probabilidad de mutación, en dos tamaños."""
    escenarios = (("50 sectores", ctx.dia("Lunes", 50)), ("120 sectores", ctx.dia("Lunes", 120)))
    planes = (("pop", (5, 10, 20, 40)), ("mutpb", (0.0, 0.1, 0.3, 0.6, 1.0)))
    tareas = []
    for escenario, P in escenarios:
        for parametro, valores in planes:
            for v in valores:
                tareas += tareas_de(
                    aj,
                    P,
                    (pl.AG,),
                    aj.semillas_parametros,
                    {"escenario": escenario, "parametro": parametro, "valor": v},
                    {pl.AG: {parametro: v}},
                )
    df, _ = correr(aj, tareas, "Parámetros")
    df.to_csv(aj.salida / "parametros_corridas.csv", index=False)
    res = resumir(df, ["escenario", "parametro", "valor"])
    res.to_csv(aj.salida / "parametros_resumen.csv", index=False)

    nombres = {"pop": "Tamaño de población", "mutpb": "Probabilidad de mutación"}
    fig, ejes = plt.subplots(2, 2, figsize=(11, 8))
    for fila, (escenario, P) in zip(ejes, escenarios):
        for ax, (parametro, _v) in zip(fila, planes):
            r = res[(res.escenario == escenario) & (res.parametro == parametro)]
            ax.bar(
                [str(v if parametro == "mutpb" else int(v)) for v in r.valor],
                r.fitness_medio,
                yerr=r.fitness_desv,
                capsize=5,
                color="#4c78a8",
            )
            ax.set(
                title=f"Algoritmo genético, lunes de {P.n} sectores ({escenario})",
                xlabel=nombres[parametro],
                ylabel="Fitness medio",
            )
            bajo = (r.fitness_medio - r.fitness_desv.fillna(0)).min()
            alto = (r.fitness_medio + r.fitness_desv.fillna(0)).max()
            ax.set_ylim(bajo - (alto - bajo) * 0.5 - 0.5, alto + (alto - bajo) * 0.1 + 0.5)
    _guardar(fig, aj.salida / "parametros.png")


def exp_componentes(aj, ctx):
    """Ablación: qué aporta la búsqueda local al algoritmo genético, con las mismas generaciones."""
    variantes = (
        ("Sin búsqueda local", {"usar_busqueda_local": False}),
        ("Algoritmo genético completo", {}),
    )
    tareas = []
    for escenario, P in (
        ("Lunes (50 sectores)", ctx.dia("Lunes", 50)),
        ("Lunes (100 sectores)", ctx.dia("Lunes", 100)),
    ):
        for nombre, cfg in variantes:
            for t in tareas_de(
                aj, P, (pl.AG,), aj.semillas_cortas, {"escenario": escenario}, {pl.AG: cfg}
            ):
                tareas.append({**t, "nombre": nombre})
    df, _ = correr(aj, tareas, "Componentes")
    df.to_csv(aj.salida / "componentes_corridas.csv", index=False)
    resumir(df, ["escenario", "metodo"]).to_csv(aj.salida / "componentes_resumen.csv", index=False)


def _comparar_grandes(aj, problemas, clave, titulo, referencias=(pl.ORTOOLS,)):
    """Los tres métodos; OR-Tools se repite con seis veces más soluciones."""
    tareas = []
    for nombre, P in problemas:
        tareas += tareas_de(aj, P, pl.METODOS, aj.semillas_cortas, {clave: nombre})
        for ref in referencias:
            tareas.append(
                dict(
                    P=P,
                    metodo=ref,
                    semilla=0,
                    etiqueta={clave: nombre},
                    soluciones=aj.soluciones_largas,
                    nombre=f"{ref} ({aj.soluciones_largas} soluciones)",
                )
            )
    df, _ = correr(aj, tareas, titulo)
    return df, resumir(df, [clave, "metodo"])


def _barras(res, clave, columna, titulo, etiqueta, ruta):
    tabla = res.pivot(index=clave, columns="metodo", values=columna)
    tabla = tabla.reindex(res[clave].unique())[list(res.metodo.unique())]
    ax = tabla.plot(kind="bar", figsize=(11, 5.5), rot=0, width=0.8)
    ax.set(title=titulo, ylabel=etiqueta, xlabel="")
    ax.legend(fontsize=8, ncols=3)
    # Si un método queda peor que la referencia (valor negativo), su barra debe verse.
    ax.set_ylim(min(0, np.nanmin(tabla.values) * 1.2), np.nanmax(tabla.values) * 1.3)
    ax.axhline(0, color="black", lw=0.8)
    _guardar(ax.figure, ruta)


def exp_escalado(aj, ctx):
    """Chillán con 25, 50, 100 y 120 sectores (el lunes de cada conjunto)."""
    tamanos = (25, 50, 100) if aj.rapido else (25, 50, 100, 120)
    df, res = _comparar_grandes(
        aj, [(f"{n} sectores", ctx.dia("Lunes", n)) for n in tamanos], "escenario", "Escalado"
    )
    df.to_csv(aj.salida / "escalado_corridas.csv", index=False)
    ref = res[res.metodo == pl.ORTOOLS].set_index("escenario")["fitness_medio"]
    res["mejora_fit_vs_ortools_pct"] = [
        (1 - f.fitness_medio / ref[f.escenario]) * 100 for f in res.itertuples()
    ]
    res.to_csv(aj.salida / "escalado_resumen.csv", index=False)
    res["mejora_sobre_vecino_pct"] = [
        (
            1
            - f.fitness_medio
            / res[(res.escenario == f.escenario) & (res.metodo == pl.VECINO)].fitness_medio.iat[0]
        )
        * 100
        for f in res.itertuples()
    ]
    _barras(
        res[res.metodo != pl.VECINO],
        "escenario",
        "mejora_sobre_vecino_pct",
        "Chillán: reducción de fitness frente a vecino más cercano (mayor es mejor)",
        "Reducción (%)",
        aj.salida / "escalado.png",
    )


def exp_optimos(aj, ctx):
    """Óptimo demostrado de cada día con 25 sectores (un día completo no cabe en el exacto)."""
    problemas = _problemas_semana(ctx, cantidad=25)
    tareas = []
    for dia, P in problemas.items():
        tareas += tareas_de(aj, P, pl.METODOS, aj.semillas_cortas, {"dia": dia})
    df, _ = correr(aj, tareas, "Óptimos")
    df.to_csv(aj.salida / "optimos_corridas.csv", index=False)
    print("  Óptimos exactos de cada día…", flush=True)
    filas = []
    for dia, P in problemas.items():
        inicial = pl.resolver(P, pl.ORTOOLS, soluciones_ortools=aj.soluciones)["rutas"]
        f = resolver_exacto(P, "ponderado", inicial=inicial)
        d = resolver_exacto(P, "distancia", inicial=inicial)
        sub = df[(df.dia == dia) & (df.metodo == pl.AG) & (df.factible.astype(bool))]
        filas.append(
            {
                "dia": dia,
                "sectores": P.n,
                "demanda_kg": int(P.dem.sum()),
                "fitness_optimo": f["valor"],
                "fitness_demostrado": f["optimo"],
                "distancia_optima_km": d["valor"],
                "distancia_demostrada": d["optimo"],
                "rutas_evaluadas": f["rutas_evaluadas"],
                "fitness_ag_medio": sub.fitness.mean(),
                "ag_sobre_optimo_pct": (sub.fitness.mean() / f["valor"] - 1) * 100,
                "semillas_en_optimo": int((sub.fitness <= f["valor"] + 1e-3).sum()),
                "semillas": len(sub),
                "fitness_ortools": float(
                    df[(df.dia == dia) & (df.metodo == pl.ORTOOLS)].fitness.iloc[0]
                ),
                "fitness_vecino": float(
                    df[(df.dia == dia) & (df.metodo == pl.VECINO)].fitness.iloc[0]
                ),
            }
        )
    pd.DataFrame(filas).to_csv(aj.salida / "optimos.csv", index=False)


def exp_cvrplib(aj, ctx):
    """Instancias de Augerat (solo distancia) con óptimo conocido."""
    nombres = list(OPTIMOS_CVRPLIB)[:2] if aj.rapido else list(OPTIMOS_CVRPLIB)
    df, res = _comparar_grandes(
        aj, [(n, cargar_instancia(n)) for n in nombres], "instancia", "CVRPLIB"
    )
    df.to_csv(aj.salida / "cvrplib_corridas.csv", index=False)
    res["optimo"] = res.instancia.map(OPTIMOS_CVRPLIB)
    res["brecha_media_pct"] = (res.distancia_media_km / res.optimo - 1) * 100
    res["brecha_mejor_pct"] = (res.distancia_mejor_km / res.optimo - 1) * 100
    columnas = [
        "instancia",
        "metodo",
        "corridas",
        "factibles",
        "optimo",
        "distancia_media_km",
        "distancia_desv_km",
        "distancia_mejor_km",
        "brecha_media_pct",
        "brecha_mejor_pct",
        "ejecucion_media_s",
    ]
    res[columnas].to_csv(aj.salida / "cvrplib_resumen.csv", index=False)
    _barras(
        res[res.metodo != pl.VECINO],
        "instancia",
        "brecha_media_pct",
        "Brecha media frente al óptimo conocido (menor es mejor)",
        "Brecha (%)",
        aj.salida / "cvrplib.png",
    )


EXPERIMENTOS = {
    "lunes": exp_lunes,
    "semana": exp_semana,
    "variantes": exp_variantes,
    "operadores": exp_operadores,
    "parametros": exp_parametros,
    "componentes": exp_componentes,
    "escalado": exp_escalado,
    "optimos": exp_optimos,
    "cvrplib": exp_cvrplib,
}


def guardar_entorno(aj):
    paquetes = ("osmnx", "deap", "ortools", "numpy", "pandas", "networkx", "scipy", "streamlit")
    info = {
        "fecha": time.strftime("%Y-%m-%d"),
        "python": platform.python_version(),
        "sistema": f"{platform.system()} {platform.machine()}",
        "nucleos": os.cpu_count(),
        "procesos_en_paralelo": aj.procesos,
        "ortools_soluciones": aj.soluciones,
        "semillas": aj.semillas,
        "semillas_barridos": aj.semillas_cortas,
        "semillas_operadores_y_parametros": aj.semillas_parametros,
        "precio_litro_clp": config.PRECIO_LITRO_CLP,
        "paquetes": {p: version(p) for p in paquetes},
    }
    (aj.salida / "entorno.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("experimentos", nargs="*", help=f"entre: {', '.join(EXPERIMENTOS)}")
    p.add_argument("--rapido", action="store_true", help="versión corta, sin valor estadístico")
    p.add_argument("--procesos", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    p.add_argument("--salida", type=Path)
    a = p.parse_args()
    desconocidos = set(a.experimentos) - set(EXPERIMENTOS)
    if desconocidos:
        p.error(f"experimentos desconocidos: {', '.join(desconocidos)}")
    # La prueba rápida no pisa los resultados publicados.
    salida = a.salida or (config.RAIZ / "salidas" / "rapido" if a.rapido else config.RESULTADOS)
    salida.mkdir(parents=True, exist_ok=True)
    aj = Ajustes(a.rapido, a.procesos, salida)
    guardar_entorno(aj)
    ctx = Contexto()
    inicio = time.time()
    for nombre in a.experimentos or EXPERIMENTOS:
        print(f"== {nombre} ==", flush=True)
        EXPERIMENTOS[nombre](aj, ctx)
    print(f"Terminado en {(time.time() - inicio) / 60:.1f} min. Resultados en {salida}/")


if __name__ == "__main__":
    main()
