"""Línea de comandos: planificar un día o la semana completa.

Ejemplos:
    python -m rutas dia Martes
    python -m rutas dia Lunes --camiones 12 --metodos ag ortools
    python -m rutas semana --salida salidas/semana
"""

import argparse
import sys
from pathlib import Path

from . import config, datos, grafo, mapas
from . import planificador as pl

ALIAS = {"ag": pl.AG, "vecino": pl.VECINO, "ortools": pl.ORTOOLS}


def _dia(texto):
    limpio = texto.strip().lower().replace("é", "e").replace("á", "a")
    for d in config.DIAS_SEMANA:
        if d.lower().replace("é", "e").replace("á", "a") == limpio:
            return d
    raise argparse.ArgumentTypeError(f"Día no reconocido: {texto}")


def _argumentos(argv=None):
    p = argparse.ArgumentParser(
        prog="python -m rutas",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = p.add_subparsers(dest="comando", required=True)
    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument(
        "--dias-laborales", nargs="+", type=_dia, default=list(config.DIAS_LABORALES)
    )
    comun.add_argument("--sectores", type=int, default=config.N_SECTORES)
    comun.add_argument("--camiones", type=int, default=config.N_CAMIONES)
    comun.add_argument("--capacidad", type=int, default=config.CAPACIDAD_KG)
    comun.add_argument("--metodos", nargs="+", default=["todos"], choices=["todos", *ALIAS])
    comun.add_argument("--semilla", type=int, default=0)
    comun.add_argument(
        "--generaciones",
        type=int,
        default=config.HP_GENETICO["gens"],
        help="generaciones máximas del algoritmo genético",
    )
    comun.add_argument("--poblacion", type=int, default=config.HP_GENETICO["pop"])
    comun.add_argument("--cruce", choices=("OX", "PMX"), default=config.HP_GENETICO["cruce"])
    comun.add_argument(
        "--mutacion", choices=("swap", "inversion"), default=config.HP_GENETICO["mutacion"]
    )
    comun.add_argument("--mutpb", type=float, default=config.HP_GENETICO["mutpb"])
    comun.add_argument(
        "--objetivo-ortools",
        choices=("distancia", "ponderado"),
        default="distancia",
        help="objetivo de OR-Tools (distancia por defecto, o ponderado)",
    )
    comun.add_argument("--salida", type=Path, default=Path("salidas"))
    d = sub.add_parser("dia", parents=[comun], help="planifica un día")
    d.add_argument("dia", type=_dia)
    sub.add_parser("semana", parents=[comun], help="planifica la semana completa")
    return p.parse_args(argv)


def main(argv=None):
    a = _argumentos(argv)
    metodos = pl.METODOS if "todos" in a.metodos else tuple(ALIAS[m] for m in a.metodos)
    config_ag = {
        pl.AG: {
            "gens": a.generaciones,
            "pop": a.poblacion,
            "cruce": a.cruce,
            "mutacion": a.mutacion,
            "mutpb": a.mutpb,
        }
    }

    G = grafo.cargar_grafo()
    sectores, deposito = datos.cargar_sectores(G, cantidad=a.sectores)
    a.salida.mkdir(parents=True, exist_ok=True)

    if a.comando == "dia":
        codigo = _planificar_dia(a, G, sectores, deposito, metodos, config_ag)
    else:
        codigo = _planificar_semana(a, G, sectores, deposito, metodos, config_ag)

    if codigo == 0:
        print(f"\nArchivos guardados en {a.salida}/")
    return codigo


def _planificar_dia(a, G, sectores, deposito, metodos, config_ag):
    P, seleccion, nodos = pl.escenario(
        G, sectores, deposito, a.dia, a.dias_laborales, flota=a.camiones, capacidad=a.capacidad
    )
    print(f"{a.dia}: {P.n} sectores, {int(P.dem.sum()):,} kg, {P.K} camiones disponibles\n")

    resultados = {
        m: pl.resolver(
            P, m, a.semilla, config_ag.get(m), objetivo_ortools=a.objetivo_ortools
        )
        for m in metodos
    }
    tabla = pl.filas_comparacion(resultados)
    print(tabla.round(2).to_string(index=False))

    validos = {m: r for m, r in resultados.items() if r and r["metricas"]["factible"]}
    if not validos:
        print("\nNingún método encontró una solución factible.")
        return 1

    elegido = pl.AG if pl.AG in validos else next(iter(validos))
    mejora = pl.mejoras(resultados, elegido)
    if not mejora.empty:
        print(f"\nReducción de «{elegido}» frente a los demás (positivo = mejor):")
        print(mejora.round(2).to_string(index=False))

    rutas = validos[elegido]["rutas"]
    hoja = pl.detalle_rutas(P, seleccion, rutas)
    print(f"\nHoja de ruta ({elegido}):\n{hoja.to_string(index=False)}")

    base = a.salida / a.dia.lower()
    tabla.to_csv(f"{base}_comparacion.csv", index=False)
    hoja.to_csv(f"{base}_hoja_de_ruta.csv", index=False)
    mapas.mapa_rutas(G, rutas, seleccion, nodos).save(f"{base}_mapa.html")
    return 0


def _planificar_semana(a, G, sectores, deposito, metodos, config_ag):
    tabla, detalle = pl.planificar_semana(
        G,
        sectores,
        deposito,
        a.dias_laborales,
        metodos,
        a.semilla,
        a.camiones,
        a.capacidad,
        config_ag,
        progreso=lambda f, d: print(f"[{f:4.0%}] {d}", flush=True),
        objetivo_ortools=a.objetivo_ortools,
    )
    total = pl.totales_semana(tabla)
    print("\n" + tabla.round(2).to_string(index=False))
    print("\nTotal semanal por método:\n" + total.round(2).to_string(index=False))
    tabla.to_csv(a.salida / "semana_por_dia.csv", index=False)
    total.to_csv(a.salida / "semana_totales.csv", index=False)

    # Hoja de ruta y mapa de cada día, con el algoritmo genético si está.
    for dia, d in detalle.items():
        res = d["resultados"].get(pl.AG) or next(iter(d["resultados"].values()))
        if not (res and res["metricas"]["factible"]):
            continue
        base = a.salida / dia.lower()
        hoja = pl.detalle_rutas(d["problema"], d["seleccion"], res["rutas"])
        hoja.to_csv(f"{base}_hoja_de_ruta.csv", index=False)
        mapas.mapa_rutas(G, res["rutas"], d["seleccion"], d["nodos"]).save(f"{base}_mapa.html")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError) as error:
        sys.exit(f"Error: {error}")
