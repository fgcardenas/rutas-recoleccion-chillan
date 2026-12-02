"""Interfaz Streamlit: planificación de rutas de recolección en Chillán.

Ejecutar con:  streamlit run app.py
"""

import math
from dataclasses import dataclass

import pandas as pd
import streamlit as st

from rutas import calendario, config, datos, grafo, mapas
from rutas import planificador as pl
from rutas.interfaz import (
    corto,
    curvas_convergencia,
    formato_chileno,
    grafico_gasto,
    graficos_comparacion,
    mapa_y_hoja,
    numero,
    tabla_combustible,
    tabla_comparacion,
    tarjetas_resumen,
)

MAX_PLANES = 21  # tres semanas de siete días; cada plan guarda mapas HTML en memoria
ELEGIR_DIAS = "Balanceado: elegir días"
CALENDARIOS = {
    "Balanceado: lunes a sábado": config.DIAS_SEMANA[:6],
    "Balanceado: lunes a viernes": config.DIAS_SEMANA[:5],
    "Balanceado: lunes a domingo": config.DIAS_SEMANA,
    ELEGIR_DIAS: None,
}
PESOS_DEL_PROYECTO = (tuple(map(float, config.PESOS)), config.C0, config.ALPHA)


# ----------------------------------------------------------------------------------------
# Datos y estado de la sesión
# ----------------------------------------------------------------------------------------
@st.cache_resource
def cargar_datos():
    G = grafo.cargar_grafo()
    sectores, deposito = datos.cargar_sectores(G)
    return G, sectores, deposito


@st.cache_resource
def sectores_del_proyecto(cantidad):
    return datos.cargar_sectores(cargar_datos()[0], cantidad)[0]


def iniciar_estado(sectores_base):
    estado = st.session_state
    estado.setdefault("sectores", sectores_base.copy())
    estado.setdefault("sectores_del_csv", False)
    estado.setdefault("version_sectores", 0)
    estado.setdefault("planes", {})  # un plan por día y combinación de parámetros
    estado.setdefault("semanas", {})
    return estado


def reemplazar_sectores(tabla, del_csv=False):
    """Cambia los sectores en uso y descarta lo calculado con los anteriores."""
    st.session_state.sectores = tabla.copy()
    st.session_state.sectores_del_csv = del_csv
    st.session_state.version_sectores += 1
    st.session_state.planes.clear()
    st.session_state.semanas.clear()


def al_cambiar_cantidad():
    reemplazar_sectores(sectores_del_proyecto(st.session_state.cantidad_sectores))


def armar_plan(G, P, seleccion, nodos, resueltos, todos):
    """Guarda lo necesario para mostrar un día ya resuelto (``todos`` son los sectores en uso)."""
    factibles = {
        n: r["rutas"] for n, r in resueltos.items() if r is not None and r["metricas"]["factible"]
    }
    seleccion = seleccion.assign(frecuencia=seleccion["frecuencia"].astype(int))
    otros = todos[~todos["sector"].isin(seleccion["sector"])]
    mapa = mapas.mapa_metodos(G, factibles, seleccion, nodos, otros).get_root().render()
    return dict(P=P, seleccion=seleccion, nodos=nodos, resultados=resueltos, mapa=mapa)


def guardar_plan(clave, plan):
    """Guarda un plan y descarta los más antiguos si hay demasiados (cada uno pesa en memoria)."""
    planes = st.session_state.planes
    planes[clave] = plan
    while len(planes) > MAX_PLANES:
        planes.pop(next(iter(planes)))  # los diccionarios conservan el orden de entrada


# ----------------------------------------------------------------------------------------
# Panel lateral
# ----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Parametros:
    """Todo lo que se elige en el panel lateral."""

    dia: str
    nombre_calendario: str
    dias_laborales: tuple
    flota: int
    capacidad: int
    precio_litro: int
    poblacion: int
    generaciones: int
    cruce: str
    mutacion: str
    semilla: int
    metodos: tuple
    prob_mutacion: float
    pesos: tuple
    consumo_vacio: float
    aumento_carga: float
    ejecutar: bool

    @property
    def config_ag(self):
        mutacion = "swap" if self.mutacion == "Intercambio" else "inversion"
        return {
            pl.AG: {
                "cruce": self.cruce,
                "mutacion": mutacion,
                "pop": self.poblacion,
                "gens": self.generaciones,
                "mutpb": self.prob_mutacion,
            }
        }

    def clave(self, version_sectores):
        """Identifica una combinación de parámetros, para no mostrar resultados de otra."""
        return (
            self.nombre_calendario,
            tuple(self.dias_laborales),
            self.flota,
            self.capacidad,
            self.poblacion,
            self.generaciones,
            self.cruce,
            self.mutacion,
            self.semilla,
            self.metodos,
            self.prob_mutacion,
            self.pesos,
            self.consumo_vacio,
            self.aumento_carga,
            version_sectores,
        )


def panel_lateral(estado):
    with st.sidebar.container(border=True):
        st.header("Planificación")

        # Sectores y calendario
        st.number_input(
            "Cantidad de sectores",
            config.MIN_SECTORES,
            config.MAX_SECTORES,
            config.N_SECTORES,
            step=5,
            key="cantidad_sectores",
            on_change=al_cambiar_cantidad,
            help="Se usan los primeros sectores de data/sectores.csv.",
        )
        if estado.sectores_del_csv:
            st.write(
                f"Se usan {len(estado.sectores)} sectores de un CSV. "
                "Cambia la cantidad para volver a los del proyecto."
            )
        dia = st.selectbox("Día", config.DIAS_SEMANA)
        nombre_calendario = st.selectbox("Calendario", list(CALENDARIOS))
        dias_laborales = CALENDARIOS[nombre_calendario]
        if nombre_calendario == ELEGIR_DIAS:
            dias_laborales = st.multiselect(
                "Días laborales", config.DIAS_SEMANA, default=list(config.DIAS_LABORALES)
            )

        # Flota y combustible
        flota = st.number_input(
            "Camiones disponibles",
            config.MIN_CAMIONES,
            config.MAX_CAMIONES,
            config.N_CAMIONES,
            help="Con más de 10 camiones, los colores se repiten con otro tipo de línea.",
        )
        capacidad = st.number_input(
            "Capacidad por camión (kg)", 500, 30000, config.CAPACIDAD_KG, step=500
        )
        precio_litro = st.number_input(
            "Precio del combustible ($ por litro)",
            0,
            5000,
            config.PRECIO_LITRO_CLP,
            step=10,
            help="Solo cambia el gasto en pesos, no las rutas.",
        )

        # Algoritmo genético
        poblacion = st.slider("Población", 10, 80, config.HP_GENETICO["pop"], step=5)
        generaciones = st.slider(
            "Generaciones",
            20,
            400,
            config.HP_GENETICO["gens"],
            step=20,
            help="Es un máximo: se detiene antes si no mejora en "
            f"{config.HP_GENETICO['paciencia']} generaciones seguidas.",
        )
        cruce = st.selectbox("Cruce", ["OX", "PMX"])
        mutacion = st.selectbox("Mutación", ["Intercambio", "Inversión"], index=1)
        semilla = st.number_input(
            "Semilla del AG", 0, 99999, 0, help="La misma semilla da siempre el mismo resultado."
        )
        metodos = st.multiselect("Métodos a comparar", pl.METODOS, default=list(pl.METODOS))
        with st.expander("Parámetros del algoritmo genético"):
            prob_mutacion = st.slider(
                "Probabilidad de mutación", 0.0, 1.0, config.HP_GENETICO["mutpb"], step=0.05
            )

        # Modelo de costos
        pesos, consumo_vacio, aumento_carga = panel_avanzado()

        ejecutar = st.button("Generar rutas", type="primary")

    return Parametros(
        dia=dia,
        nombre_calendario=nombre_calendario,
        dias_laborales=tuple(dias_laborales),
        flota=flota,
        capacidad=capacidad,
        precio_litro=precio_litro,
        poblacion=poblacion,
        generaciones=generaciones,
        cruce=cruce,
        mutacion=mutacion,
        semilla=semilla,
        metodos=tuple(metodos),
        prob_mutacion=prob_mutacion,
        pesos=pesos,
        consumo_vacio=consumo_vacio,
        aumento_carga=aumento_carga,
        ejecutar=ejecutar,
    )


def panel_avanzado():
    """Pesos del fitness y modelo de consumo. Devuelve (pesos, consumo vacío, aumento)."""
    with st.expander("Avanzado: fitness y consumo"):
        peso_km = st.number_input("Peso de cada km", 0.0, 100.0, float(config.PESOS[0]), step=0.5)
        peso_litros = st.number_input(
            "Peso de cada litro", 0.0, 100.0, float(config.PESOS[1]), step=0.5
        )
        peso_horas = st.number_input(
            "Peso de cada hora", 0.0, 100.0, float(config.PESOS[2]), step=0.5
        )
        consumo_vacio = st.number_input(
            "Consumo con el camión vacío (L/km)", 0.0, 5.0, config.C0, step=0.05
        )
        aumento_carga = st.number_input(
            "Aumento de consumo a plena carga",
            0.0,
            2.0,
            config.ALPHA,
            step=0.05,
            help="0,30 equivale a un 30 % más.",
        )
        pesos = (peso_km, peso_litros, peso_horas)

        st.markdown(
            f"fitness = {corto(peso_km)} × km + {corto(peso_litros)} × litros + "
            f"{corto(peso_horas)} × horas + penalizaciones  \n"
            f"litros = km × {corto(consumo_vacio)} × "
            f"(1 + {corto(aumento_carga)} × carga / capacidad)"
        )
        if (pesos, consumo_vacio, aumento_carga) != PESOS_DEL_PROYECTO:
            st.warning(
                "Con valores distintos de los del proyecto (1, 2 y 5; 0,45 y 0,30), los "
                "resultados no son comparables con los del README."
            )
    return pesos, consumo_vacio, aumento_carga


# ----------------------------------------------------------------------------------------
# Cálculo de un día
# ----------------------------------------------------------------------------------------
def generar_rutas(G, deposito, seleccion, p, clave_dia, estado):
    if not p.metodos:
        st.error("Elige al menos un método.")
        return
    if seleccion.empty:
        return

    with st.status("Preparando el problema…", expanded=True) as avance:
        try:
            P, nodos = pl.crear_problema(
                G,
                seleccion,
                deposito,
                p.flota,
                p.capacidad,
                p.pesos,
                p.consumo_vacio,
                p.aumento_carga,
            )

            resueltos = {}
            for i, metodo in enumerate(p.metodos, 1):
                avance.update(label=f"Calculando {i} de {len(p.metodos)}: {metodo}")
                resueltos[metodo] = pl.resolver(P, metodo, p.semilla, p.config_ag.get(metodo))
                segundos = resueltos[metodo]["cpu_s"] if resueltos[metodo] else 0.0
                st.write(f"{metodo}: listo en {numero(segundos, 1)} s")

            avance.update(label="Dibujando los mapas…")
            plan = armar_plan(G, P, seleccion, nodos, resueltos, estado.sectores)
            guardar_plan(clave_dia, plan)
            avance.update(label="Rutas generadas", state="complete", expanded=False)

        except ValueError as error:
            avance.update(label="No se pudieron generar las rutas", state="error")
            st.error(str(error))


def sin_resultados(seleccion, dia):
    if seleccion.empty:
        st.info(
            "Este día no hay recolección con los días elegidos. "
            "Elige otro día o cambia el calendario."
        )
    else:
        st.info(f"Pulsa Generar rutas para planificar el {dia.lower()}.")


# ----------------------------------------------------------------------------------------
# Pestañas
# ----------------------------------------------------------------------------------------
def pestana_mapa(G, deposito, plan, seleccion, p, estado):
    if plan:
        st.write(
            "Elige el método en el cuadro de arriba a la derecha. Cada color es un camión y "
            "los puntos grises son sectores que este día no se visitan."
        )
        st.iframe(plan["mapa"], height=560)
        return

    sin_resultados(seleccion, p.dia)
    if not seleccion.empty:
        st.write("Los sectores de este día van en negro, los demás en gris.")
        otros = estado.sectores[~estado.sectores["sector"].isin(seleccion["sector"])]
        mapa = mapas.mapa_sectores(G, seleccion, deposito, otros).get_root().render()
        st.iframe(mapa, height=560)


def pestana_hoja(G, plan, seleccion, p, abierta):
    if not plan:
        sin_resultados(seleccion, p.dia)
    elif abierta:  # el mapa se dibuja solo con la pestaña visible
        mapa_y_hoja(G, plan, "dia", p.precio_litro)


def pestana_semana(G, deposito, tabla_sectores, p, estado, abierta):
    st.subheader("Carga por día")
    resumen = pd.DataFrame(calendario.resumen_semanal(tabla_sectores))
    st.bar_chart(resumen, x="Día", y="Demanda (kg)", sort=False)
    st.dataframe(resumen, hide_index=True)

    st.subheader("Planificar la semana")
    st.write("Calcula los siete días con los mismos parámetros. Puede tardar varios minutos.")
    if st.button("Generar semana", disabled=not p.metodos):
        generar_semana(G, deposito, p, estado)

    clave = p.clave(estado.version_sectores)
    tabla = estado.semanas.get(clave)
    if tabla is None:
        return

    st.subheader("Totales de la semana")
    st.dataframe(pl.totales_semana(tabla).round(2), hide_index=True)

    st.subheader("Distancia por día")
    st.bar_chart(
        tabla[tabla["Sectores"] > 0],
        x="Día",
        y="Distancia (km)",
        color="Método",
        stack=False,
        sort=False,
    )

    st.subheader("Detalle por día y método")
    st.dataframe(tabla.round(2), hide_index=True)
    st.download_button(
        "Descargar semana (CSV)", tabla.to_csv(index=False), "semana.csv", "text/csv"
    )

    disponibles = [d for d in config.DIAS_SEMANA if (d, *clave) in estado.planes]
    if disponibles:
        st.subheader("Mapa y hoja de ruta por día")
        elegido = st.selectbox("Día de la semana", disponibles)
        if abierta:
            mapa_y_hoja(G, estado.planes[(elegido, *clave)], "semana", p.precio_litro)


def generar_semana(G, deposito, p, estado):
    barra = st.progress(0.0, "Calculando…")
    try:
        tabla, detalle = pl.planificar_semana(
            G,
            estado.sectores,
            deposito,
            p.dias_laborales,
            p.metodos,
            p.semilla,
            p.flota,
            p.capacidad,
            p.config_ag,
            progreso=lambda avance, d: barra.progress(avance, f"Calculando: {d}"),
            pesos=p.pesos,
            c0=p.consumo_vacio,
            alpha=p.aumento_carga,
        )
        clave = p.clave(estado.version_sectores)
        estado.semanas[clave] = tabla

        # Cada día queda disponible al cambiarlo en el panel, sin volver a calcular.
        for d, info in detalle.items():
            plan = armar_plan(
                G,
                info["problema"],
                info["seleccion"],
                info["nodos"],
                info["resultados"],
                estado.sectores,
            )
            guardar_plan((d, *clave), plan)
        st.rerun()
    except ValueError as error:
        st.error(str(error))
    barra.empty()


def pestana_sectores(G, tabla_sectores, estado):
    st.write(
        "Puedes cambiar la demanda por visita y las visitas por semana. "
        "Después pulsa Aplicar cambios."
    )
    editada = st.data_editor(
        estado.sectores.drop(columns="nodo"),
        hide_index=True,
        disabled=["sector", "lat", "lon"],
        key=f"editor_{estado.version_sectores}",
        column_config={
            "sector": "Sector",
            "lat": st.column_config.NumberColumn("Latitud", format="%.5f"),
            "lon": st.column_config.NumberColumn("Longitud", format="%.5f"),
            "demanda_kg": st.column_config.NumberColumn(
                "Demanda por visita (kg)", min_value=10, max_value=30000, step=10, required=True
            ),
            "frecuencia": st.column_config.NumberColumn(
                "Visitas por semana", min_value=1, max_value=3, step=1, required=True
            ),
        },
    )

    nuevos = None
    if st.button("Aplicar cambios"):
        nuevos = estado.sectores.copy()
        columnas = ["demanda_kg", "frecuencia"]
        nuevos[columnas] = editada[columnas].astype(int).values
        del_csv = estado.sectores_del_csv
    if st.button("Restaurar datos originales"):
        nuevos = sectores_del_proyecto(estado.cantidad_sectores)
        del_csv = False
    if nuevos is not None:
        reemplazar_sectores(nuevos, del_csv)
        st.rerun()

    cargar_csv(G, estado)

    st.subheader("Calendario resultante")
    vista = pd.DataFrame({"Sector": tabla_sectores["sector"]})
    for d in config.DIAS_SEMANA:
        vista[d] = ["Visita" if d in dias else "" for dias in tabla_sectores["dias"]]
    st.dataframe(vista, hide_index=True)


def cargar_csv(G, estado):
    with st.expander("Cargar sectores desde un CSV"):
        st.write(
            "Columnas: sector (opcional), lat, lon, demanda_kg y frecuencia (1 a 3). "
            "Acepta coma o punto y coma, y coma decimal. "
            f"Máximo {datos.MAX_SECTORES_CSV} sectores."
        )
        st.download_button(
            "Descargar plantilla (con los sectores actuales)",
            estado.sectores.drop(columns="nodo").to_csv(index=False),
            "sectores.csv",
            "text/csv",
        )
        archivo = st.file_uploader(
            "Archivo CSV", type="csv", key=f"csv_sectores_{estado.version_sectores}"
        )
        if archivo is None:
            return

        try:
            leidos, avisos = datos.leer_sectores_csv(archivo.getvalue(), G)
        except ValueError as error:
            st.error(str(error))
            return

        for aviso in avisos:
            st.warning(aviso)
        st.write(f"Se leyeron {len(leidos)} sectores.")
        st.dataframe(leidos.drop(columns="nodo"), hide_index=True)
        if st.button("Usar estos sectores"):
            reemplazar_sectores(leidos, del_csv=True)
            st.rerun()


def pestana_combustible(plan, seleccion, p, estado):
    if plan:
        st.write(
            f"Gasto del {p.dia.lower()} con el litro a ${numero(p.precio_litro)}. Es una "
            f"estimación: {corto(p.consumo_vacio)} L/km con el camión vacío y hasta "
            f"{corto(p.aumento_carga * 100)} % más con carga completa."
        )
        tarjetas_resumen(plan["resultados"], p.precio_litro)
        grafico_gasto(plan["resultados"], p.precio_litro)
        tabla = tabla_combustible(plan["resultados"], p.precio_litro)
        st.dataframe(formato_chileno(tabla), hide_index=True)
    else:
        sin_resultados(seleccion, p.dia)

    st.subheader("Gasto semanal")
    semana = estado.semanas.get(p.clave(estado.version_sectores))
    if semana is None:
        st.info("Pulsa Generar semana, en la pestaña Semana, para ver el gasto de los siete días.")
        return

    columnas = ["Método", "Semana factible", "Distancia (km)", "Combustible (L)"]
    semanal = pl.totales_semana(semana)[columnas]
    semanal["Gasto semanal ($)"] = pl.gasto_combustible(semanal["Combustible (L)"], p.precio_litro)
    semanal["Gasto anual estimado ($)"] = semanal["Gasto semanal ($)"] * 52
    st.dataframe(formato_chileno(semanal), hide_index=True)
    st.write("El gasto anual supone 52 semanas iguales a esta.")


def pestana_comparacion(plan, seleccion, p):
    if not plan:
        sin_resultados(seleccion, p.dia)
        return

    resultados = plan["resultados"]
    graficos_comparacion(resultados)
    st.dataframe(tabla_comparacion(resultados), hide_index=True)
    st.write("En verde, el mejor valor de cada columna entre los métodos factibles.")

    for nombre, r in resultados.items():
        if r is None:
            st.warning(f"{nombre} no devolvió una solución.")
        elif not r["metricas"]["factible"]:
            st.warning(f"{nombre} no encontró una ruta factible con estos parámetros.")

    st.subheader("Mejora frente a los otros métodos")
    referencia = st.selectbox("Calcular la mejora de", list(resultados))
    mejoras = pl.mejoras(resultados, referencia)
    if not mejoras.empty:
        st.write(f"Mejora de {referencia}: un porcentaje positivo es una reducción.")
        tabla = mejoras.rename(columns={"Frente a": "Referencia"})
        st.dataframe(formato_chileno(tabla), hide_index=True)
    st.write(
        "OR-Tools minimiza solo la distancia. El algoritmo genético minimiza el fitness "
        "(distancia, combustible y tiempo)."
    )


def pestana_convergencia(plan, seleccion, p):
    if plan:
        curvas_convergencia(plan["resultados"])
    else:
        sin_resultados(seleccion, p.dia)


def pestana_experimentos():
    st.write(
        "Resultados guardados en la carpeta resultados/. "
        "Se regeneran con python scripts/experimentos.py."
    )
    secciones = [
        ("Escenario del lunes", "lunes_resumen.csv", "lunes_convergencia.png"),
        ("Semana completa", "semana_totales.csv", "semana.png"),
        ("Cruce y mutación", "operadores_resumen.csv", "operadores.png"),
        ("Población y mutación", "parametros_resumen.csv", "parametros.png"),
        ("Aporte de la búsqueda local", "componentes_resumen.csv", None),
        ("Escalado con más sectores", "escalado_resumen.csv", "escalado.png"),
        ("Instancias con óptimo conocido", "cvrplib_resumen.csv", "cvrplib.png"),
        ("Óptimo exacto por día", "optimos.csv", None),
    ]
    for titulo, csv, figura in secciones:
        ruta = config.RESULTADOS / csv
        if not ruta.is_file():
            continue
        st.subheader(titulo)
        st.dataframe(pd.read_csv(ruta).round(2), hide_index=True)
        if figura and (config.RESULTADOS / figura).is_file():
            st.image(str(config.RESULTADOS / figura))


# ----------------------------------------------------------------------------------------
# Página
# ----------------------------------------------------------------------------------------
st.set_page_config(page_title="Rutas de recolección | Chillán", layout="wide")
st.title("Rutas de recolección en Chillán")
st.write(
    "Escenario con datos simulados sobre las calles reales de Chillán (OpenStreetMap). "
    "El consumo de combustible es una estimación."
)

try:
    G, sectores_base, deposito = cargar_datos()
except (RuntimeError, OSError, ValueError) as error:
    st.error(f"No se pudieron cargar los datos. {error}")
    st.stop()

estado = iniciar_estado(sectores_base)
p = panel_lateral(estado)

try:
    tabla_sectores = calendario.asignar_dias(estado.sectores, p.dias_laborales)
except ValueError as error:
    st.error(str(error))
    st.stop()

seleccion = calendario.sectores_del_dia(tabla_sectores, p.dia)
clave_dia = (p.dia, *p.clave(estado.version_sectores))

if p.ejecutar:
    generar_rutas(G, deposito, seleccion, p, clave_dia, estado)
plan = estado.planes.get(clave_dia)

st.subheader(f"{p.dia}: {len(seleccion)} sectores")
demanda_dia = int(seleccion["demanda_kg"].sum())
st.write(
    f"En total hay {len(estado.sectores)} sectores. Este día se recogen {numero(demanda_dia)} kg "
    f"con {p.flota} camiones de {numero(p.capacidad)} kg cada uno."
)
if demanda_dia > p.flota * p.capacidad:
    st.warning(
        f"La flota no alcanza para este día: con camiones de {numero(p.capacidad)} kg se "
        f"necesitan al menos {math.ceil(demanda_dia / p.capacidad)}. "
        "Sube la cantidad de camiones o la capacidad."
    )

tab_mapa, tab_hoja, tab_semana, tab_sectores, tab_estadisticas = st.tabs(
    ["Mapa", "Hoja de ruta", "Semana", "Sectores", "Estadísticas"], key="pestana", on_change="rerun"
)
with tab_estadisticas:
    est_combustible, est_comparacion, est_convergencia, est_experimentos = st.tabs(
        ["Combustible y gasto", "Comparación de métodos", "Convergencia", "Experimentos"]
    )

with tab_mapa:
    pestana_mapa(G, deposito, plan, seleccion, p, estado)
with tab_hoja:
    pestana_hoja(G, plan, seleccion, p, tab_hoja.open)
with tab_semana:
    pestana_semana(G, deposito, tabla_sectores, p, estado, tab_semana.open)
with tab_sectores:
    pestana_sectores(G, tabla_sectores, estado)
with est_combustible:
    pestana_combustible(plan, seleccion, p, estado)
with est_comparacion:
    pestana_comparacion(plan, seleccion, p)
with est_convergencia:
    pestana_convergencia(plan, seleccion, p)
with est_experimentos:
    pestana_experimentos()
