"""Une datos, calendario y métodos: arma el problema de un día y lo resuelve."""

import time

import pandas as pd

from . import calendario, config
from .algoritmo_genetico import ejecutar_algoritmo_genetico
from .baselines import ortools_cvrp, vecino_mas_cercano
from .grafo import matrices
from .problema import Problema, evaluar_rutas

AG = "Algoritmo genético"  # nuestro algoritmo (con búsqueda local)
VECINO = "Vecino más cercano"
ORTOOLS = "OR-Tools"
METODOS = (AG, VECINO, ORTOOLS)


def crear_problema(
    G,
    seleccion,
    deposito,
    flota=config.N_CAMIONES,
    capacidad=config.CAPACIDAD_KG,
    pesos=config.PESOS,
    c0=config.C0,
    alpha=config.ALPHA,
):
    """CVRP de un día a partir de los sectores seleccionados. Devuelve (problema, nodos).

    ``pesos`` son los de (km, litros, horas) del fitness; ``c0`` es el consumo en L/km con el
    camión vacío y ``alpha`` el aumento de consumo a plena carga (0,30 = +30 %).
    """
    # Datos que no tienen sentido.
    if seleccion.empty:
        raise ValueError("No hay sectores programados para este día.")
    if min(pesos) < 0 or sum(pesos) <= 0:
        raise ValueError(
            "Los pesos del fitness no pueden ser negativos y al menos uno debe ser mayor que cero."
        )
    if c0 < 0 or alpha < 0:
        raise ValueError(
            "El consumo base y el aumento de consumo por carga no pueden ser negativos."
        )

    # La flota tiene que poder cargar todo lo del día.
    demandas = seleccion["demanda_kg"]
    if demandas.max() > capacidad:
        raise ValueError("Hay un sector cuya demanda supera la capacidad de un camión.")
    if demandas.sum() > flota * capacidad:
        raise ValueError(
            f"La demanda del día ({demandas.sum():,} kg) supera la capacidad de la "
            f"flota ({flota * capacidad:,} kg). Agrega camiones o capacidad."
        )

    # Distancias y tiempos por las calles entre el depósito y cada sector.
    nodos = [deposito] + seleccion["nodo"].tolist()
    D, T = matrices(G, nodos)
    P = Problema(
        D,
        T,
        [0] + demandas.tolist(),
        capacidad,
        flota,
        pesos=pesos,
        c0=c0,
        alpha=alpha,
        t_serv=config.T_SERVICIO_H,
    )
    return P, nodos


def escenario(G, sectores, deposito, dia, dias_laborales=config.DIAS_LABORALES, **kw):
    """Atajo: asigna el calendario, filtra el día y crea el problema."""
    tabla = calendario.asignar_dias(sectores, dias_laborales)
    seleccion = calendario.sectores_del_dia(tabla, dia)
    P, nodos = crear_problema(G, seleccion, deposito, **kw)
    return P, seleccion, nodos


def resolver(
    P,
    metodo,
    semilla=0,
    config_ag=None,
    limite_ortools=config.LIMITE_ORTOOLS_S,
    soluciones_ortools=config.ORTOOLS_SOLUCIONES,
    objetivo_ortools="distancia",
):
    """Resuelve con un método y devuelve rutas, métricas y tiempo (None si no hay solución).

    ``config_ag`` sobrescribe los hiperparámetros del algoritmo genético (``config.HP_GENETICO``);
    ``soluciones_ortools`` es el límite de soluciones de OR-Tools (``limite_ortools`` es solo un
    tope de tiempo de seguridad) y ``objetivo_ortools`` puede ser ``"distancia"`` o ``"ponderado"``.
    """
    inicio = time.perf_counter()
    extra = {}
    if P.n == 1:  # un solo sector: no hay nada que ordenar
        rutas = [[1]]
    elif metodo == AG:
        extra = ejecutar_algoritmo_genetico(
            P, semilla=semilla, **{**config.HP_GENETICO, **(config_ag or {})}
        )
        rutas = extra["rutas"]
    elif metodo == VECINO:
        rutas = vecino_mas_cercano(P)
    elif metodo == ORTOOLS:
        rutas = ortools_cvrp(
            P,
            limite_s=limite_ortools,
            objetivo=objetivo_ortools,
            soluciones=soluciones_ortools,
        )
    else:
        raise ValueError(f"Método desconocido: {metodo}")
    segundos = time.perf_counter() - inicio
    if rutas is None:
        return None
    return {
        **extra,
        "rutas": rutas,
        "metricas": evaluar_rutas(rutas, P),
        "cpu_s": segundos,
        "semilla": semilla,
    }


def filas_comparacion(resultados, completo=False):
    """Tabla comparativa a partir de {método: resultado}.

    Con ``completo=True`` agrega las columnas de restricciones incumplidas.
    """
    columnas = dict(
        distancia="Distancia (km)",
        combustible="Combustible (L)",
        tiempo_h="Tiempo acumulado (h)",
        camiones="Camiones",
        fitness="Fitness",
    )
    if completo:
        columnas.update(
            combustible="Combustible estimado (L)",
            no_atendidos="Omitidos",
            duplicados="Duplicados",
            invalidos="Índices inválidos",
            exceso_kg="Sobrecarga (kg)",
            extra_camiones="Camiones sobre flota",
        )
    filas = []
    for metodo, res in resultados.items():
        if res is None:
            filas.append({"Método": metodo, "Estado": "Sin solución"})
            continue
        m = res["metricas"]
        filas.append(
            {
                "Método": metodo,
                "Estado": "Factible" if m["factible"] else "No factible",
                **{et: m[k] for k, et in columnas.items()},
                "Ejecución (s)": res["cpu_s"],
            }
        )
    return pd.DataFrame(filas)


def gasto_combustible(litros, precio_litro=config.PRECIO_LITRO_CLP):
    """Gasto en pesos chilenos de ``litros`` de combustible, a ``precio_litro`` pesos por litro."""
    return litros * precio_litro


def mejoras(resultados, referencia_de):
    """% de reducción de ``referencia_de`` frente a cada otro método factible (positivo = mejor)."""
    propio = resultados.get(referencia_de)
    if not propio or not propio["metricas"]["factible"]:
        return pd.DataFrame()
    filas = []
    for metodo, res in resultados.items():
        if metodo == referencia_de or not res or not res["metricas"]["factible"]:
            continue
        fila = {"Frente a": metodo}
        for k, et in (
            ("distancia", "Distancia (%)"),
            ("combustible", "Combustible (%)"),
            ("fitness", "Fitness (%)"),
        ):
            base = res["metricas"][k]
            fila[et] = (base - propio["metricas"][k]) / base * 100 if base else 0.0
        filas.append(fila)
    return pd.DataFrame(filas)


def detalle_rutas(P, seleccion, rutas):
    """Hoja de ruta: orden de visita de cada camión con su carga acumulada."""
    filas = []
    for k, ruta in enumerate(rutas, 1):
        carga, km, prev = 0.0, 0.0, 0
        for orden, c in enumerate(ruta, 1):
            s = seleccion.iloc[c - 1]
            km += P.Dl[prev][c]
            carga += P.deml[c]
            prev = c
            filas.append(
                {
                    "Camión": k,
                    "Orden": orden,
                    "Sector": s["sector"],
                    "Demanda (kg)": int(s["demanda_kg"]),
                    "Carga acumulada (kg)": int(carga),
                    "Km acumulados": round(km, 2),
                }
            )
        filas.append(
            {
                "Camión": k,
                "Orden": len(ruta) + 1,
                "Sector": "Regreso al depósito",
                "Demanda (kg)": 0,
                "Carga acumulada (kg)": int(carga),
                "Km acumulados": round(km + P.Dl[prev][0], 2),
            }
        )
    return pd.DataFrame(filas)


def resumen_camiones(P, rutas):
    """Cifras de cada camión: sectores, carga, ocupación, distancia, combustible y tiempo.

    Cada ruta se evalúa por separado con ``evaluar_rutas``, la misma función de todos los
    métodos, así la suma por camión coincide con el total de la solución.
    """
    filas = []
    for k, ruta in enumerate(rutas, 1):
        m = evaluar_rutas([ruta], P)
        carga = sum(P.deml[c] for c in ruta)
        filas.append(
            {
                "Camión": k,
                "Sectores": len(ruta),
                "Carga (kg)": int(carga),
                "Ocupación (%)": carga / P.Q * 100,
                "Distancia (km)": m["distancia"],
                "Combustible (L)": m["combustible"],
                "Tiempo (h)": m["tiempo_h"],
            }
        )
    return pd.DataFrame(filas)


def planificar_semana(
    G,
    sectores,
    deposito,
    dias_laborales=config.DIAS_LABORALES,
    metodos=METODOS,
    semilla=0,
    flota=config.N_CAMIONES,
    capacidad=config.CAPACIDAD_KG,
    config_ag=None,
    limite_ortools=config.LIMITE_ORTOOLS_S,
    progreso=None,
    pesos=config.PESOS,
    c0=config.C0,
    alpha=config.ALPHA,
    objetivo_ortools="distancia",
):
    """Resuelve cada día de la semana con cada método.

    Devuelve (tabla por día y método, {día: detalle}). Los días sin sectores aparecen con
    cero kilómetros para que la semana quede completa. ``pesos``, ``c0`` y ``alpha`` son los
    de ``crear_problema``.
    """
    tabla = calendario.asignar_dias(sectores, dias_laborales)
    filas, detalle = [], {}
    for i, dia in enumerate(config.DIAS_SEMANA):
        if progreso:
            progreso(i / len(config.DIAS_SEMANA), dia)
        seleccion = calendario.sectores_del_dia(tabla, dia)
        base = {
            "Día": dia,
            "Sectores": len(seleccion),
            "Demanda (kg)": int(seleccion["demanda_kg"].sum()),
        }
        if seleccion.empty:
            filas += [_fila_sin_recoleccion(base, m) for m in metodos]
            continue

        P, nodos = crear_problema(G, seleccion, deposito, flota, capacidad, pesos, c0, alpha)

        resultados = {
            m: resolver(
                P,
                m,
                semilla,
                (config_ag or {}).get(m),
                limite_ortools,
                objetivo_ortools=objetivo_ortools,
            )
            for m in metodos
        }
        for fila in filas_comparacion(resultados).to_dict("records"):
            filas.append({**base, **fila})
        detalle[dia] = dict(problema=P, seleccion=seleccion, nodos=nodos, resultados=resultados)
    if progreso:
        progreso(1.0, "Listo")
    return pd.DataFrame(filas), detalle


def _fila_sin_recoleccion(base, metodo):
    """Fila en cero para un día sin recolección, así la semana queda completa."""
    return {
        **base,
        "Método": metodo,
        "Estado": "Sin recolección",
        "Distancia (km)": 0.0,
        "Combustible (L)": 0.0,
        "Tiempo acumulado (h)": 0.0,
        "Camiones": 0,
        "Fitness": 0.0,
        "Ejecución (s)": 0.0,
    }


def totales_semana(tabla_semana):
    """Suma semanal por método. Solo se marca factible si todos los días lo fueron."""
    grupos = tabla_semana.groupby("Método", sort=False)
    total = grupos[
        ["Distancia (km)", "Combustible (L)", "Tiempo acumulado (h)", "Fitness", "Ejecución (s)"]
    ].sum(min_count=1)
    total.insert(
        0,
        "Semana factible",
        grupos["Estado"].agg(lambda s: s.isin(["Factible", "Sin recolección"]).all()),
    )
    return total.reset_index()
