"""Interfaz Streamlit: planificación de rutas de recolección en Chillán.

Ejecutar con:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from rutas import calendario, config, datos, grafo, mapas
from rutas import planificador as pl

# Nombre con que se muestra cada método en la interfaz.
METODOS = {
    pl.HIBRIDO: "AG híbrido",
    pl.HIBRIDO_D: "AG híbrido (solo distancia)",
    pl.AG_BASE: "Algoritmo genético",
    pl.VECINO: "Vecino más cercano",
    pl.ORTOOLS: "OR-Tools",
    pl.ORTOOLS_P: "OR-Tools (ponderado)",
}
GENETICOS = (METODOS[pl.HIBRIDO], METODOS[pl.HIBRIDO_D], METODOS[pl.AG_BASE])
ELEGIR_DIAS = "Balanceado: elegir días"
CALENDARIOS = {
    "Balanceado: lunes a sábado": (calendario.BALANCEADO, config.DIAS_SEMANA[:6]),
    "Balanceado: lunes a viernes": (calendario.BALANCEADO, config.DIAS_SEMANA[:5]),
    "Balanceado: lunes a domingo": (calendario.BALANCEADO, config.DIAS_SEMANA),
    ELEGIR_DIAS: (calendario.BALANCEADO, None),
    "Avance 2 (lunes pico)": (calendario.AVANCE, config.DIAS_LABORALES),
}

st.set_page_config(page_title="Rutas de recolección | Chillán", layout="wide")
st.title("Rutas de recolección en Chillán")
st.caption("Escenario sintético sobre la red vial de OpenStreetMap. Consumo estimado.")


@st.cache_resource
def cargar_datos():
    G = grafo.cargar_grafo()
    sectores, deposito = datos.generar_sectores(G)
    return G, sectores, deposito


def armar_plan(G, P, seleccion, nodos, resueltos):
    """Guarda lo necesario para mostrar un día ya resuelto."""
    resultados = {METODOS[m]: r for m, r in resueltos.items()}
    factibles = {n: r["rutas"] for n, r in resultados.items()
                 if r is not None and r["metricas"]["factible"]}
    seleccion = seleccion.assign(frecuencia=seleccion["frecuencia"].astype(int))
    mapa = mapas.mapa_metodos(G, factibles, seleccion, nodos).get_root().render()
    return dict(P=P, seleccion=seleccion, nodos=nodos, resultados=resultados, mapa=mapa)


def mapa_y_hoja(G, plan, clave):
    """Mapa por camión y hoja de ruta del método que se elija."""
    factibles = {n: r for n, r in plan["resultados"].items()
                 if r is not None and r["metricas"]["factible"]}
    if not factibles:
        st.warning("Ningún método encontró una solución factible para este día.")
        return
    metodo = st.selectbox("Método", list(factibles), key=f"metodo_{clave}")
    rutas = factibles[metodo]["rutas"]
    st.caption("Cada color es un camión y el número indica el orden de visita.")
    mapa = mapas.mapa_rutas(G, rutas, plan["seleccion"], plan["nodos"]).get_root().render()
    st.iframe(mapa, height=560)
    hoja = pl.detalle_rutas(plan["P"], plan["seleccion"], rutas)
    for camion, grupo in hoja.groupby("Camión"):
        st.markdown(f"**Camión {camion}**")
        st.dataframe(grupo.drop(columns="Camión"), hide_index=True)
    st.download_button("Descargar hoja de ruta (CSV)", hoja.to_csv(index=False),
                       "hoja_de_ruta.csv", "text/csv", key=f"csv_{clave}")
    st.download_button("Descargar mapa (HTML)", mapa, "mapa.html", "text/html",
                       key=f"html_{clave}")


try:
    G, sectores_base, deposito = cargar_datos()
except (RuntimeError, OSError) as error:
    st.error(f"No se pudo cargar la red vial. {error}")
    st.stop()

estado = st.session_state
estado.setdefault("sectores", sectores_base.copy())
estado.setdefault("version_sectores", 0)
estado.setdefault("planes", {})
estado.setdefault("semanas", {})

# ---------------------------------------------------------------- Panel lateral
with st.sidebar.container(border=True):
    st.header("Planificación")
    dia = st.selectbox("Día", config.DIAS_SEMANA)
    nombre_calendario = st.selectbox("Calendario", list(CALENDARIOS))
    tipo, dias_laborales = CALENDARIOS[nombre_calendario]
    if nombre_calendario == ELEGIR_DIAS:
        dias_laborales = st.multiselect("Días laborales", config.DIAS_SEMANA,
                                        default=list(config.DIAS_LABORALES))
    flota = st.number_input("Camiones disponibles", 3, 10, config.N_CAMIONES)
    capacidad = st.number_input("Capacidad por camión (kg)", 500, 30000, config.CAPACIDAD_KG,
                                step=500)
    poblacion = st.slider("Población", 30, 300, config.HP_BASE["pop"], step=10,
                          help="Se aplica al algoritmo genético, no al híbrido.")
    generaciones = st.slider("Generaciones", 20, 400, config.HP_BASE["gens"], step=20,
                             help="Se aplica al algoritmo genético, no al híbrido.")
    cruce = st.selectbox("Cruce", ["OX", "PMX"])
    mutacion = st.selectbox("Mutación", ["Intercambio", "Inversión"])
    semilla = st.number_input("Semilla del AG", 0, 99999, 0)
    metodos = st.multiselect("Métodos a comparar", list(METODOS), default=list(METODOS),
                             format_func=METODOS.get)
    limite = st.slider("Tiempo máximo por método (s)", 1, 60, config.LIMITE_ORTOOLS_S,
                       help="Se aplica al AG híbrido y a OR-Tools.")
    with st.expander("Parámetros del AG híbrido"):
        poblacion_h = st.slider("Población del híbrido", 10, 80, config.HP_HIBRIDO["pop"], step=5)
        mutacion_h = st.slider("Probabilidad de mutación del híbrido", 0.0, 1.0,
                               config.HP_HIBRIDO["mutpb"], step=0.05)
    ejecutar = st.button("Generar rutas", type="primary")

try:
    tabla_sectores = calendario.asignar_dias(estado.sectores, tipo, dias_laborales)
except ValueError as error:
    st.error(str(error))
    st.stop()

operadores = {"cruce": cruce, "mutacion": "swap" if mutacion == "Intercambio" else "inversion"}
config_ag = {
    pl.AG_BASE: {**operadores, "pop": poblacion, "gens": generaciones},
    **{m: {**operadores, "pop": poblacion_h, "mutpb": mutacion_h, "limite_s": float(limite)}
       for m in (pl.HIBRIDO, pl.HIBRIDO_D)},
}
# Identifica una combinación de parámetros: así nunca se muestran resultados de otra.
parametros = (nombre_calendario, tuple(dias_laborales), flota, capacidad, poblacion, generaciones,
              cruce, mutacion, semilla, tuple(metodos), limite, poblacion_h, mutacion_h,
              estado.version_sectores)
clave_dia = (dia, *parametros)
seleccion = calendario.sectores_del_dia(tabla_sectores, dia)

if ejecutar:
    if not metodos:
        st.error("Elige al menos un método.")
    elif not seleccion.empty:
        with st.spinner("Calculando rutas y comparando métodos…"):
            try:
                P, nodos = pl.crear_problema(G, seleccion, deposito, flota, capacidad)
                resueltos = {m: pl.resolver(P, m, semilla, config_ag.get(m), limite)
                             for m in metodos}
                estado.planes[clave_dia] = armar_plan(G, P, seleccion, nodos, resueltos)
            except ValueError as error:
                st.error(str(error))

# ---------------------------------------------------------------- Contenido
st.subheader(f"{dia} · {len(seleccion)} sectores")
st.caption(f"{flota} camiones disponibles · {capacidad:,} kg por camión · Semilla {semilla}")
plan = estado.planes.get(clave_dia)


def sin_resultados():
    if seleccion.empty:
        st.info("Este día no tiene recolección en el calendario elegido. "
                "Elige otro día o cambia el calendario.")
    else:
        st.info(f"Pulsa Generar rutas para planificar el {dia.lower()}.")


(tab_mapa, tab_resultados, tab_curva, tab_hoja, tab_semana, tab_sectores,
 tab_experimentos) = st.tabs(
    ["Mapa", "Comparación", "Convergencia", "Hoja de ruta", "Semana", "Sectores",
     "Experimentos"], key="pestana", on_change="rerun")

with tab_mapa:
    if plan:
        st.caption("Activa las capas por método. El mapa muestra las rutas factibles.")
        st.iframe(plan["mapa"], height=560)
    else:
        sin_resultados()

with tab_resultados:
    if plan:
        resultados = plan["resultados"]
        st.dataframe(pl.filas_comparacion(resultados, completo=True).round(2), hide_index=True)
        for nombre, r in resultados.items():
            if r is None:
                st.warning(f"{nombre} no devolvió una solución.")
            elif not r["metricas"]["factible"]:
                st.warning(f"{nombre} no encontró una ruta factible con estos parámetros.")
        referencia = st.selectbox("Calcular la mejora de", list(resultados))
        mejoras = pl.mejoras(resultados, referencia)
        if not mejoras.empty:
            st.caption(f"Mejora de {referencia} frente a cada método factible. "
                       "Un porcentaje positivo indica una reducción.")
            st.dataframe(mejoras.rename(columns={"Frente a": "Referencia"}).round(2),
                         hide_index=True)
        st.caption("OR-Tools minimiza distancia. Los algoritmos genéticos minimizan un fitness "
                   "ponderado, salvo la variante de solo distancia.")
    else:
        sin_resultados()

with tab_curva:
    if plan:
        for nombre in GENETICOS:
            log = (plan["resultados"].get(nombre) or {}).get("logbook")
            if log is None:                   # método no elegido o un solo sector
                continue
            st.caption(nombre)
            curva = pd.DataFrame({"Generación": log.select("gen"),
                                  "Mejor fitness": log.select("min"),
                                  "Fitness medio": log.select("avg")}).set_index("Generación")
            st.line_chart(curva)
        if METODOS[pl.HIBRIDO_D] in plan["resultados"]:
            st.caption("En la variante de solo distancia, el fitness de la curva son kilómetros.")
    else:
        sin_resultados()

with tab_hoja:
    if not plan:
        sin_resultados()
    elif tab_hoja.open:        # el mapa se dibuja solo con la pestaña visible
        mapa_y_hoja(G, plan, "dia")

with tab_semana:
    resumen = pd.DataFrame(calendario.resumen_semanal(tabla_sectores))
    st.caption("Carga programada por día")
    st.bar_chart(resumen, x="Día", y="Demanda (kg)", sort=False)
    st.dataframe(resumen, hide_index=True)
    st.caption("Planifica los siete días con los mismos parámetros. Puede tardar varios minutos.")
    if st.button("Generar semana", disabled=not metodos):
        barra = st.progress(0.0, "Calculando…")
        try:
            tabla, detalle = pl.planificar_semana(
                G, estado.sectores, deposito, tipo, dias_laborales, tuple(metodos), semilla,
                flota, capacidad, config_ag, limite,
                progreso=lambda avance, d: barra.progress(avance, f"Calculando: {d}"))
            tabla["Método"] = tabla["Método"].map(METODOS)
            estado.semanas[parametros] = tabla
            # Cada día queda disponible al cambiarlo en el panel, sin volver a calcular.
            for d, info in detalle.items():
                estado.planes[(d, *parametros)] = armar_plan(
                    G, info["problema"], info["seleccion"], info["nodos"], info["resultados"])
            st.rerun()
        except ValueError as error:
            st.error(str(error))
        barra.empty()

    tabla = estado.semanas.get(parametros)
    if tabla is not None:
        st.caption("Totales de la semana por método")
        st.dataframe(pl.totales_semana(tabla).round(2), hide_index=True)
        st.caption("Distancia por día")
        st.bar_chart(tabla[tabla["Sectores"] > 0], x="Día", y="Distancia (km)", color="Método",
                     stack=False, sort=False)
        st.caption("Detalle por día y método")
        st.dataframe(tabla.round(2), hide_index=True)
        st.download_button("Descargar semana (CSV)", tabla.to_csv(index=False), "semana.csv",
                           "text/csv")
        disponibles = [d for d in config.DIAS_SEMANA if (d, *parametros) in estado.planes]
        if disponibles:
            st.subheader("Mapa y hoja de ruta por día")
            elegido = st.selectbox("Día de la semana", disponibles)
            if tab_semana.open:
                mapa_y_hoja(G, estado.planes[(elegido, *parametros)], "semana")

with tab_sectores:
    st.caption("Cambia la demanda por visita o la frecuencia semanal y pulsa Aplicar cambios.")
    editada = st.data_editor(
        estado.sectores.drop(columns="nodo"), hide_index=True,
        disabled=["sector", "lat", "lon"], key=f"editor_{estado.version_sectores}",
        column_config={
            "sector": "Sector",
            "lat": st.column_config.NumberColumn("Latitud", format="%.5f"),
            "lon": st.column_config.NumberColumn("Longitud", format="%.5f"),
            "demanda_kg": st.column_config.NumberColumn(
                "Demanda por visita (kg)", min_value=10, max_value=30000, step=10, required=True),
            "frecuencia": st.column_config.NumberColumn(
                "Visitas por semana", min_value=1, max_value=3, step=1, required=True),
        })
    nuevos = None
    if st.button("Aplicar cambios"):
        nuevos = estado.sectores.copy()
        nuevos[["demanda_kg", "frecuencia"]] = editada[["demanda_kg", "frecuencia"]].astype(
            int).values
    if st.button("Restaurar datos originales"):
        nuevos = sectores_base.copy()
    if nuevos is not None:
        estado.sectores = nuevos
        estado.version_sectores += 1
        estado.planes.clear()
        estado.semanas.clear()
        st.rerun()
    st.caption("Calendario resultante")
    vista = pd.DataFrame({"Sector": tabla_sectores["sector"]})
    for d in config.DIAS_SEMANA:
        vista[d] = ["Visita" if d in dias else "" for dias in tabla_sectores["dias"]]
    st.dataframe(vista, hide_index=True)

with tab_experimentos:
    st.caption("Resultados guardados en la carpeta resultados/. Se regeneran con "
               "python scripts/experimentos.py.")
    secciones = [
        ("Escenario del lunes", "lunes_resumen.csv", "lunes_convergencia.png"),
        ("Semana completa", "semana_totales.csv", "semana.png"),
        ("Cruce y mutación", "operadores_resumen.csv", "operadores.png"),
        ("Población y mutación", "parametros_resumen.csv", "parametros.png"),
        ("Aporte de cada componente", "componentes_resumen.csv", None),
        ("Escalado con más sectores", "escalado_resumen.csv", "escalado.png"),
        ("Instancias con óptimo conocido", "cvrplib_resumen.csv", "cvrplib.png"),
        ("Óptimo exacto por día", "optimos.csv", None),
    ]
    for titulo, csv, figura in secciones:
        ruta = config.RESULTADOS / csv
        if ruta.is_file():
            st.subheader(titulo)
            st.dataframe(pd.read_csv(ruta).round(2), hide_index=True)
            if figura and (config.RESULTADOS / figura).is_file():
                st.image(str(config.RESULTADOS / figura))
