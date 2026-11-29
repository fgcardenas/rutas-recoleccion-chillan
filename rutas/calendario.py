"""Calendario semanal: qué sectores se visitan cada día según su frecuencia.

Dos calendarios:

* ``avance``: el de los avances 1 y 2 (lunes con todos los sectores; martes, sábado y
  domingo sin recolección).
* ``balanceado``: reparte las visitas entre los días laborales elegidos para que la carga
  diaria sea lo más pareja posible, manteniendo visitas espaciadas dentro de la semana.
"""
from . import config

AVANCE = "avance"
BALANCEADO = "balanceado"
NOMBRES = {AVANCE: "Original de los avances (lunes pico)", BALANCEADO: "Balanceado"}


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


def asignar_dias(sectores, tipo=BALANCEADO, dias_laborales=config.DIAS_LABORALES):
    """Devuelve una copia de ``sectores`` con la columna ``dias`` (tupla de días de visita)."""
    tabla = sectores.copy()
    if tipo == AVANCE:
        tabla["dias"] = [config.CALENDARIO_AVANCE[int(f)] for f in tabla["frecuencia"]]
        return tabla
    if tipo != BALANCEADO:
        raise ValueError(f"Calendario desconocido: {tipo}")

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
