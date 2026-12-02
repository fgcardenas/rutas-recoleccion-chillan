"""Calendario semanal: qué sectores se visitan cada día según su frecuencia.

Reparte las visitas de cada sector (1, 2 o 3 por semana) entre los días laborales elegidos,
de modo que la carga diaria sea lo más pareja posible y las visitas queden espaciadas.
"""
from . import config


def _ordenar_dias(dias):
    desconocidos = set(dias) - set(config.DIAS_SEMANA)
    if desconocidos:
        raise ValueError(f"Días no reconocidos: {', '.join(sorted(desconocidos))}.")
    ordenados = [d for d in config.DIAS_SEMANA if d in dias]
    if not ordenados:
        raise ValueError("Elige al menos un día laboral.")
    return ordenados


def patrones(frecuencia, dias_laborales):
    """Combinaciones de días, uniformemente espaciadas, para una frecuencia semanal."""
    D = len(dias_laborales)
    if frecuencia > D:
        raise ValueError(f"Una frecuencia de {frecuencia} visitas necesita al menos "
                         f"{frecuencia} días laborales.")
    resultado = []
    for inicio in range(D):
        indices = sorted({(inicio + (k * D) // frecuencia) % D for k in range(frecuencia)})
        patron = tuple(dias_laborales[i] for i in indices)
        if patron not in resultado:
            resultado.append(patron)
    return resultado


def asignar_dias(sectores, dias_laborales=config.DIAS_LABORALES):
    """Devuelve una copia de ``sectores`` con la columna ``dias`` (tupla de días de visita)."""
    tabla = sectores.copy()
    dias = _ordenar_dias(dias_laborales)
    carga = {d: 0.0 for d in dias}
    asignacion = {}
    # Primero los sectores que más pesan en la semana: son los más difíciles de acomodar.
    orden = sorted(tabla.index,
                   key=lambda i: (-tabla.at[i, "demanda_kg"] * tabla.at[i, "frecuencia"], i))
    for i in orden:
        dem = float(tabla.at[i, "demanda_kg"])
        opciones = patrones(int(tabla.at[i, "frecuencia"]), dias)
        # Se elige el patrón que deja la suma de cuadrados de las cargas diarias más baja.
        mejor = min(opciones, key=lambda p: sum((carga[d] + dem) ** 2 - carga[d] ** 2 for d in p))
        asignacion[i] = mejor
        for d in mejor:
            carga[d] += dem
    tabla["dias"] = [asignacion[i] for i in tabla.index]
    return tabla


def sectores_del_dia(tabla, dia):
    """Sectores que corresponde visitar un día (la tabla debe tener la columna ``dias``)."""
    return tabla[tabla["dias"].map(lambda dias: dia in dias)].reset_index(drop=True)


def resumen_semanal(tabla):
    """Cantidad de sectores y kilos programados para cada día de la semana."""
    filas = []
    for dia in config.DIAS_SEMANA:
        sel = sectores_del_dia(tabla, dia)
        filas.append({"Día": dia, "Sectores": len(sel), "Demanda (kg)": int(sel["demanda_kg"].sum())})
    return filas
