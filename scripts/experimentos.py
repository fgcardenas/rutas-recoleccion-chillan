"""Batería completa de experimentos. Guarda tablas y figuras en ``resultados/``.

    python scripts/experimentos.py                      # todos (20 a 40 minutos)
    python scripts/experimentos.py lunes semana         # solo algunos
    python scripts/experimentos.py --rapido             # prueba de funcionamiento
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
ESTOCASTICOS = (pl.HIBRIDO, pl.HIBRIDO_D, pl.AG_BASE)
METRICAS = ("distancia", "combustible", "tiempo_h", "camiones", "fitness")


class Ajustes:
    def __init__(self, rapido, procesos, salida):
        self.rapido, self.procesos, self.salida = rapido, procesos, salida
        self.semillas = 2 if rapido else 10          # escenario principal
        self.semillas_cortas = 2 if rapido else 5    # barridos largos (mínimo exigido: 5)
        self.limite = 1.0 if rapido else 10.0
        self.limite_largo = 2.0 if rapido else 60.0


# ------------------------------------------------------------------ Ejecución en paralelo
def _tarea(t):
    """Una corrida (se ejecuta en un proceso aparte)."""
    P, metodo, semilla = t["P"], t["metodo"], t["semilla"]
    r = pl.resolver(P, metodo, semilla, t.get("config"), t.get("limite", 10.0))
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
    t0 = time.time()
    print(f"  {titulo}: {len(tareas)} corridas…", flush=True)
    with ProcessPoolExecutor(max_workers=aj.procesos) as pool:
        salida = list(pool.map(_tarea, tareas))
    print(f"  {titulo}: listo en {time.time() - t0:.0f} s", flush=True)
    return pd.DataFrame([f for f, _ in salida]), [c for _, c in salida]


def tareas_de(aj, P, metodos, semillas, etiqueta, configs=None, limite=None):
    lista = []
    limite = limite or aj.limite
    for m in metodos:
        extra = dict((configs or {}).get(m, {}))
        if m in (pl.HIBRIDO, pl.HIBRIDO_D):
            extra.setdefault("limite_s", limite)
        if m == pl.AG_BASE and aj.rapido:
            extra.update(pop=30, gens=20)
        for s in range(semillas if m in ESTOCASTICOS else 1):
            lista.append(dict(P=P, metodo=m, semilla=s, etiqueta=etiqueta, config=extra,
                              limite=limite))
    return lista


def resumir(df, grupos):
    """Media, desviación y mejor valor por grupo (la calidad, sobre corridas factibles)."""
    total = df.groupby(grupos, sort=False).agg(corridas=("semilla", "size"),
                                              factibles=("factible", "sum"),
                                              ejecucion_media_s=("ejecucion_s", "mean"))
    ok = df[df["factible"].astype(bool)]
    calidad = ok.groupby(grupos, sort=False).agg(
        fitness_medio=("fitness", "mean"), fitness_desv=("fitness", "std"),
        fitness_mejor=("fitness", "min"), distancia_media_km=("distancia", "mean"),
        distancia_desv_km=("distancia", "std"), distancia_mejor_km=("distancia", "min"),
        combustible_medio_l=("combustible", "mean"), combustible_desv_l=("combustible", "std"),
        camiones_medios=("camiones", "mean"), t_mejor_medio_s=("t_mejor_s", "mean"))
    return total.join(calidad).reset_index()


class Contexto:
    """Carga perezosa del grafo y de los problemas de Chillán."""

    def __init__(self):
        self.G = grafo.cargar_grafo()
        self.sectores, self.deposito = datos.generar_sectores(self.G)

    def dia(self, dia, tipo=calendario.AVANCE, dias=config.DIAS_LABORALES):
        return pl.escenario(self.G, self.sectores, self.deposito, dia, tipo, dias)[0]

    def grande(self, n):
        """n sectores con flota proporcional a la demanda (15 % de holgura)."""
        if n == config.N_SECTORES:
            return self.dia("Lunes")
        tabla, dep = datos.generar_sectores(self.G, n)
        flota = math.ceil(tabla["demanda_kg"].sum() / config.CAPACIDAD_KG * 1.15)
        return pl.crear_problema(self.G, tabla, dep, flota)[0]


# ------------------------------------------------------------------ Experimentos
def exp_lunes(aj, ctx):
    """Escenario principal: 25 sectores, 4 camiones."""
    P = ctx.dia("Lunes")
    df, curvas = correr(aj, tareas_de(aj, P, pl.METODOS, aj.semillas, {}), "Lunes")
    df.to_csv(aj.salida / "lunes_corridas.csv", index=False)
    res = resumir(df, ["metodo"])
    opt_f = resolver_exacto(P, "ponderado", inicial=_mejor_factible(df, "fitness"))
    opt_d = resolver_exacto(P, "distancia", inicial=_mejor_factible(df, "distancia"))
    res["sobre_optimo_fitness_pct"] = (res["fitness_medio"] / opt_f["valor"] - 1) * 100
    res["sobre_optimo_distancia_pct"] = (res["distancia_media_km"] / opt_d["valor"] - 1) * 100
    base = res.set_index("metodo")
    for ref, sufijo in ((pl.VECINO, "vecino"), (pl.ORTOOLS, "ortools")):
        for col, et in (("distancia_media_km", "dist"), ("combustible_medio_l", "comb"),
                        ("fitness_medio", "fit")):
            res[f"mejora_{et}_vs_{sufijo}_pct"] = (1 - res[col] / base.at[ref, col]) * 100
    res.to_csv(aj.salida / "lunes_resumen.csv", index=False)

    # Prueba pareada por semilla: ¿la diferencia AG híbrido - AG base puede ser azar?
    pares = df.pivot_table(index="semilla", columns="metodo", values="fitness")[
        [pl.HIBRIDO, pl.AG_BASE]].dropna()
    prueba = wilcoxon(pares[pl.HIBRIDO], pares[pl.AG_BASE])
    pd.DataFrame([{"comparacion": f"{pl.HIBRIDO} vs {pl.AG_BASE} (fitness)",
                   "pares": len(pares), "estadistico": prueba.statistic,
                   "p_valor": prueba.pvalue}]).to_csv(aj.salida / "lunes_wilcoxon.csv", index=False)

    fig, ax = plt.subplots(figsize=(10, 5.5))
    rejilla = np.linspace(0.05, aj.limite, 300)
    for metodo, color in ((pl.AG_BASE, "#1f77b4"), (pl.HIBRIDO, "#2ca02c")):
        series = []
        for (_, f), c in zip(df.iterrows(), curvas):
            if f["metodo"] == metodo and c:
                t = np.array([x[1] for x in c])
                v = np.array([x[2] for x in c])
                idx = np.searchsorted(t, rejilla, side="right") - 1
                series.append(np.where(idx >= 0, v[np.clip(idx, 0, None)], np.nan))
        m = np.array(series)
        validas = ~np.isnan(m).any(axis=0)
        media, desv = m[:, validas].mean(0), m[:, validas].std(0)
        ax.plot(rejilla[validas], media, label=metodo, color=color, lw=2)
        ax.fill_between(rejilla[validas], media - desv, media + desv, alpha=0.15, color=color)
    ax.axhline(base.at[pl.ORTOOLS, "fitness_medio"], color="#d62728", ls="--", label=pl.ORTOOLS)
    ax.axhline(opt_f["valor"], color="black", ls=":", label="Óptimo demostrado")
    ax.set(xlabel="Segundos", ylabel="Mejor fitness (menor es mejor)",
           title="Lunes, 25 sectores: convergencia en el tiempo (media ± DE)",
           ylim=(opt_f["valor"] - 1.5, opt_f["valor"] + 25))
    ax.grid(alpha=0.25)
    ax.legend()
    _guardar(fig, aj.salida / "lunes_convergencia.png")


def _mejor_factible(df, columna):
    ok = df[df["factible"].astype(bool)]
    return json.loads(ok.loc[ok[columna].idxmin(), "rutas"])


def _guardar(fig, ruta):
    fig.tight_layout()
    fig.savefig(ruta, dpi=150)
    plt.close(fig)


def _problemas_semana(ctx):
    """{(calendario, día): problema} de los dos calendarios."""
    problemas = {}
    for tipo in (calendario.BALANCEADO, calendario.AVANCE):
        tabla = calendario.asignar_dias(ctx.sectores, tipo)
        for dia in config.DIAS_SEMANA:
            sel = calendario.sectores_del_dia(tabla, dia)
            if not sel.empty:
                problemas[tipo, dia] = pl.crear_problema(ctx.G, sel, ctx.deposito)[0]
    return problemas


def _optimo_de(P):
    inicial = pl.resolver(P, pl.HIBRIDO, config_ag={"limite_s": 3.0})["rutas"]
    return (resolver_exacto(P, "ponderado", inicial=inicial),
            resolver_exacto(P, "distancia", inicial=inicial))


def exp_semana(aj, ctx):
    """Todos los días de los dos calendarios, con el óptimo demostrado de cada uno."""
    problemas = _problemas_semana(ctx)
    tareas, optimos = [], []
    for (tipo, dia), P in problemas.items():
        tareas += tareas_de(aj, P, pl.METODOS, aj.semillas_cortas,
                            {"calendario": tipo, "dia": dia})
    df, _ = correr(aj, tareas, "Semana")
    print("  Óptimos exactos de cada día…", flush=True)
    for (tipo, dia), P in problemas.items():
        f, d = _optimo_de(P)
        optimos.append({"calendario": tipo, "dia": dia, "sectores": P.n,
                        "demanda_kg": int(P.dem.sum()), "fitness_optimo": f["valor"],
                        "fitness_demostrado": f["optimo"], "distancia_optima_km": d["valor"],
                        "distancia_demostrada": d["optimo"], "rutas_evaluadas": f["rutas_evaluadas"]})
    optimos = pd.DataFrame(optimos)
    optimos.to_csv(aj.salida / "optimos.csv", index=False)
    df.to_csv(aj.salida / "semana_corridas.csv", index=False)

    dias = resumir(df, ["calendario", "dia", "metodo"]).merge(
        optimos[["calendario", "dia", "sectores", "fitness_optimo", "distancia_optima_km"]],
        on=["calendario", "dia"])
    dias["sobre_optimo_fitness_pct"] = (dias["fitness_medio"] / dias["fitness_optimo"] - 1) * 100
    dias["corridas_en_optimo_fitness"] = [
        int(((df.calendario == f.calendario) & (df.dia == f.dia) & (df.metodo == f.metodo)
             & (df.factible.astype(bool)) & (df.fitness <= f.fitness_optimo + 1e-3)).sum())
        for f in dias.itertuples()]
    dias.to_csv(aj.salida / "semana_por_dia.csv", index=False)

    completo = dias.groupby(["calendario", "metodo"], sort=False)["factibles"].min() > 0
    total = dias.groupby(["calendario", "metodo"], sort=False)[
        ["distancia_media_km", "combustible_medio_l", "fitness_medio", "fitness_optimo",
         "distancia_optima_km", "corridas", "corridas_en_optimo_fitness"]].sum().reset_index()
    total["todos_los_dias_factibles"] = completo.values
    total["sobre_optimo_fitness_pct"] = (total["fitness_medio"] / total["fitness_optimo"] - 1) * 100
    for ref, sufijo in ((pl.VECINO, "vecino"), (pl.ORTOOLS, "ortools")):
        refs = total[total.metodo == ref].set_index("calendario")
        for col, et in (("distancia_media_km", "dist"), ("combustible_medio_l", "comb"),
                        ("fitness_medio", "fit")):
            total[f"mejora_{et}_vs_{sufijo}_pct"] = [
                (1 - f[col] / refs.at[f.calendario, col]) * 100 for _, f in total.iterrows()]
    total.to_csv(aj.salida / "semana_totales.csv", index=False)

    d = dias[dias.calendario == calendario.BALANCEADO]
    nombres = [x for x in config.DIAS_SEMANA if x in set(d.dia)]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ancho = 0.8 / len(pl.METODOS)
    for i, m in enumerate(pl.METODOS):
        v = d[d.metodo == m].set_index("dia").reindex(nombres)
        ax.bar(np.arange(len(nombres)) + i * ancho, v["fitness_medio"], ancho, label=m)
    ax.set_xticks(np.arange(len(nombres)) + 0.4 - ancho / 2, nombres)
    ax.set(ylabel="Fitness medio (menor es mejor)", title="Semana balanceada: fitness por día")
    ax.legend(ncols=3, fontsize=8)
    ax.set_ylim(0, d["fitness_medio"].max() * 1.25)
    _guardar(fig, aj.salida / "semana.png")


def exp_variantes(aj, ctx):
    """Semana balanceada trabajando lunes a viernes, a sábado o a domingo."""
    tareas = []
    metodos = (pl.HIBRIDO, pl.VECINO, pl.ORTOOLS)
    for nombre, n_dias in (("Lunes a viernes", 5), ("Lunes a sábado", 6), ("Lunes a domingo", 7)):
        dias = config.DIAS_SEMANA[:n_dias]
        tabla = calendario.asignar_dias(ctx.sectores, calendario.BALANCEADO, dias)
        for dia in dias:
            sel = calendario.sectores_del_dia(tabla, dia)
            P = pl.crear_problema(ctx.G, sel, ctx.deposito)[0]
            tareas += tareas_de(aj, P, metodos, aj.semillas_cortas,
                                {"jornada": nombre, "dias": n_dias, "dia": dia,
                                 "demanda_kg": int(sel.demanda_kg.sum())})
    df, _ = correr(aj, tareas, "Variantes de jornada")
    df.to_csv(aj.salida / "variantes_corridas.csv", index=False)
    por_dia = df.groupby(["jornada", "dias", "dia", "metodo"], sort=False).agg(
        demanda_kg=("demanda_kg", "first"), distancia=("distancia", "mean"),
        combustible=("combustible", "mean"), tiempo_h=("tiempo_h", "mean"),
        fitness=("fitness", "mean"), camiones=("camiones", "mean"),
        factible=("factible", "min")).reset_index()
    res = por_dia.groupby(["jornada", "metodo"], sort=False).agg(
        distancia_semana_km=("distancia", "sum"), combustible_semana_l=("combustible", "sum"),
        horas_semana=("tiempo_h", "sum"), fitness_semana=("fitness", "sum"),
        camiones_max_dia=("camiones", "max"), demanda_max_dia_kg=("demanda_kg", "max"),
        factible=("factible", "min")).reset_index()
    res.to_csv(aj.salida / "variantes_resumen.csv", index=False)


def exp_operadores(aj, ctx):
    """Cruce y mutación en el AG base y en el híbrido (lunes)."""
    P = ctx.dia("Lunes")
    tareas = []
    for algoritmo in (pl.AG_BASE, pl.HIBRIDO):
        for cruce in ("OX", "PMX"):
            for mut in ("swap", "inversion"):
                nombre = f"{cruce} + {'intercambio' if mut == 'swap' else 'inversión'}"
                tareas += tareas_de(aj, P, (algoritmo,), aj.semillas,
                                    {"configuracion": nombre},
                                    {algoritmo: {"cruce": cruce, "mutacion": mut}})
    df, curvas = correr(aj, tareas, "Operadores")
    df.to_csv(aj.salida / "operadores_corridas.csv", index=False)
    resumir(df, ["metodo", "configuracion"]).to_csv(
        aj.salida / "operadores_resumen.csv", index=False)

    fig, ax = plt.subplots(figsize=(10, 5.5))
    base = df.metodo == pl.AG_BASE
    for nombre in df.configuracion.unique():
        m = np.array([[x[2] for x in c] for (_, f), c in zip(df.iterrows(), curvas)
                      if f["metodo"] == pl.AG_BASE and f["configuracion"] == nombre])
        ax.plot(m.mean(0), label=nombre)
        ax.fill_between(range(m.shape[1]), m.mean(0) - m.std(0), m.mean(0) + m.std(0), alpha=0.12)
    ax.set(xlabel="Generación", ylabel="Mejor fitness", ylim=(df[base].fitness.min() - 2, 160),
           title="AG base: efecto del cruce y la mutación (media ± DE)")
    ax.grid(alpha=0.25)
    ax.legend()
    _guardar(fig, aj.salida / "operadores.png")


def exp_parametros(aj, ctx):
    """Efecto del tamaño de población y de la probabilidad de mutación."""
    lunes, grande = ctx.dia("Lunes"), ctx.grande(50)
    planes = (
        (pl.AG_BASE, lunes, "Lunes (25)", "pop", (50, 150, 300)),
        (pl.AG_BASE, lunes, "Lunes (25)", "mutpb", (0.05, 0.2, 0.4)),
        (pl.HIBRIDO, grande, "50 sectores", "pop", (10, 20, 40)),
        (pl.HIBRIDO, grande, "50 sectores", "mutpb", (0.1, 0.3, 0.6)),
    )
    tareas = []
    for metodo, P, escenario, parametro, valores in planes:
        for v in valores:
            tareas += tareas_de(aj, P, (metodo,), aj.semillas_cortas,
                                {"escenario": escenario, "parametro": parametro, "valor": v},
                                {metodo: {parametro: v}})
    df, _ = correr(aj, tareas, "Parámetros")
    df.to_csv(aj.salida / "parametros_corridas.csv", index=False)
    res = resumir(df, ["metodo", "escenario", "parametro", "valor"])
    res.to_csv(aj.salida / "parametros_resumen.csv", index=False)

    nombres = {"pop": "Tamaño de población", "mutpb": "Probabilidad de mutación"}
    fig, ejes = plt.subplots(2, 2, figsize=(11, 7.5))
    for ax, (metodo, _, escenario, parametro, _v) in zip(ejes.flat, planes):
        r = res[(res.metodo == metodo) & (res.parametro == parametro)]
        ax.bar([str(v if parametro == "mutpb" else int(v)) for v in r.valor], r.fitness_medio,
               yerr=r.fitness_desv, capsize=5, color="#4c78a8")
        ax.set(title=f"{metodo}, {escenario}", xlabel=nombres[parametro], ylabel="Fitness medio")
        bajo = (r.fitness_medio - r.fitness_desv.fillna(0)).min()
        alto = (r.fitness_medio + r.fitness_desv.fillna(0)).max()
        ax.set_ylim(bajo - (alto - bajo) * 0.5 - 0.5, alto + (alto - bajo) * 0.1 + 0.5)
    _guardar(fig, aj.salida / "parametros.png")


def exp_componentes(aj, ctx):
    """Ablación: qué aporta cada pieza del híbrido, con el mismo tiempo máximo."""
    variantes = (
        ("AG base (200 generaciones)", pl.AG_BASE, {}),
        ("Híbrido sin búsqueda local", pl.HIBRIDO, {"usar_busqueda_local": False,
                                                    "gens": 100000, "paciencia": 100000}),
        ("Híbrido completo", pl.HIBRIDO, {}),
    )
    tareas = []
    for escenario, P in (("Lunes (25)", ctx.dia("Lunes")), ("50 sectores", ctx.grande(50))):
        for nombre, metodo, cfg in variantes:
            for t in tareas_de(aj, P, (metodo,), aj.semillas_cortas, {"escenario": escenario},
                               {metodo: cfg}):
                tareas.append({**t, "nombre": nombre})
    df, _ = correr(aj, tareas, "Componentes")
    df.to_csv(aj.salida / "componentes_corridas.csv", index=False)
    resumir(df, ["escenario", "metodo"]).to_csv(aj.salida / "componentes_resumen.csv", index=False)


def _comparar_grandes(aj, problemas, clave, titulo, referencias=(pl.ORTOOLS,)):
    """Híbrido, AG base y referencias; cada OR-Tools se repite con seis veces más tiempo."""
    tareas = []
    metodos = (pl.HIBRIDO, pl.AG_BASE, pl.VECINO, *referencias)
    for nombre, P in problemas:
        tareas += tareas_de(aj, P, metodos, aj.semillas_cortas, {clave: nombre})
        for ref in referencias:
            tareas.append(dict(P=P, metodo=ref, semilla=0, etiqueta={clave: nombre},
                               limite=aj.limite_largo,
                               nombre=f"{ref[:-1]}, {aj.limite_largo:.0f} s)"))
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
    """Chillán con 25, 50 y 100 sectores."""
    tamanos = (25, 50) if aj.rapido else (25, 50, 100)
    df, res = _comparar_grandes(aj, [(f"{n} sectores", ctx.grande(n)) for n in tamanos],
                                "escenario", "Escalado", (pl.ORTOOLS, pl.ORTOOLS_P))
    df.to_csv(aj.salida / "escalado_corridas.csv", index=False)
    for referencia, columna in ((pl.ORTOOLS, "mejora_fit_vs_ortools_pct"),
                                (pl.ORTOOLS_P, "mejora_fit_vs_ortools_ponderado_pct")):
        ref = res[res.metodo == referencia].set_index("escenario")["fitness_medio"]
        res[columna] = [(1 - f.fitness_medio / ref[f.escenario]) * 100 for f in res.itertuples()]
    res.to_csv(aj.salida / "escalado_resumen.csv", index=False)
    res["mejora_sobre_vecino_pct"] = [
        (1 - f.fitness_medio / res[(res.escenario == f.escenario)
                                   & (res.metodo == pl.VECINO)].fitness_medio.iat[0]) * 100
        for f in res.itertuples()]
    _barras(res[res.metodo != pl.VECINO], "escenario", "mejora_sobre_vecino_pct",
            "Chillán: reducción de fitness frente a vecino más cercano (mayor es mejor)",
            "Reducción (%)", aj.salida / "escalado.png")


def exp_cvrplib(aj, ctx):
    """Instancias de Augerat (solo distancia) con óptimo conocido."""
    nombres = list(OPTIMOS_CVRPLIB)[:2] if aj.rapido else list(OPTIMOS_CVRPLIB)
    df, res = _comparar_grandes(aj, [(n, cargar_instancia(n)) for n in nombres],
                                "instancia", "CVRPLIB")
    df.to_csv(aj.salida / "cvrplib_corridas.csv", index=False)
    res["optimo"] = res.instancia.map(OPTIMOS_CVRPLIB)
    res["brecha_media_pct"] = (res.distancia_media_km / res.optimo - 1) * 100
    res["brecha_mejor_pct"] = (res.distancia_mejor_km / res.optimo - 1) * 100
    columnas = ["instancia", "metodo", "corridas", "factibles", "optimo", "distancia_media_km",
                "distancia_desv_km", "distancia_mejor_km", "brecha_media_pct",
                "brecha_mejor_pct", "ejecucion_media_s"]
    res[columnas].to_csv(aj.salida / "cvrplib_resumen.csv", index=False)
    _barras(res[res.metodo != pl.VECINO], "instancia", "brecha_media_pct",
            "Brecha media frente al óptimo conocido (menor es mejor)", "Brecha (%)",
            aj.salida / "cvrplib.png")


EXPERIMENTOS = {"lunes": exp_lunes, "semana": exp_semana, "variantes": exp_variantes,
                "operadores": exp_operadores, "parametros": exp_parametros,
                "componentes": exp_componentes, "escalado": exp_escalado, "cvrplib": exp_cvrplib}


def guardar_entorno(aj):
    paquetes = ("osmnx", "deap", "ortools", "numpy", "pandas", "networkx", "scipy", "streamlit")
    info = {"fecha": time.strftime("%Y-%m-%d"), "python": platform.python_version(),
            "sistema": f"{platform.system()} {platform.machine()}",
            "nucleos": os.cpu_count(), "procesos_en_paralelo": aj.procesos,
            "limite_s": aj.limite, "semillas": aj.semillas,
            "semillas_barridos": aj.semillas_cortas,
            "paquetes": {p: version(p) for p in paquetes}}
    (aj.salida / "entorno.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n",
                                            encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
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
