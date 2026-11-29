"""Interfaz Streamlit: planificación de rutas de recolección en Chillán.

Ejecutar con:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from rutas import calendario, config, datos, grafo, mapas
from rutas import planificador as pl

st.set_page_config(page_title="Rutas de recolección en Chillán", layout="wide")


@st.cache_resource(show_spinner="Cargando la red vial de Chillán…")
def cargar_datos():
    G = grafo.cargar_grafo()
    sectores, deposito = datos.generar_sectores(G)
    return G, sectores, deposito


def mostrar_mapa(mapa):
    st.iframe(mapa.get_root().render(), height=600)


def miles(numero):
    """Número entero con punto como separador de miles."""
    return f"{int(numero):,}".replace(",", ".")


def redondear(tabla):
    return tabla.round(2)


try:
    G, sectores_base, deposito = cargar_datos()
except (RuntimeError, OSError) as error:
    st.error(f"No fue posible cargar la red vial. {error}")
    st.stop()

if "sectores" not in st.session_state:
    st.session_state.sectores = sectores_base.copy()

st.title("Rutas de recolección de residuos en Chillán")
st.write(
    "Planifica qué camión visita cada sector y en qué orden. Compara el algoritmo genético "
    "con dos referencias: vecino más cercano y OR-Tools. La red vial proviene de "
    "OpenStreetMap; los sectores, las demandas y el depósito son datos simulados y el "
    "consumo de combustible es una estimación."
)

# ---------------------------------------------------------------- Panel lateral
with st.sidebar:
    st.header("1. Calendario")
    tipo = st.radio(
        "Cómo se reparten las visitas en la semana",
        [calendario.BALANCEADO, calendario.AVANCE],
        format_func=calendario.NOMBRES.get,
    )
    dias_laborales = list(config.DIAS_LABORALES)
    if tipo == calendario.BALANCEADO:
        dias_laborales = st.multiselect(
            "Días laborales", config.DIAS_SEMANA, default=list(config.DIAS_LABORALES))
    dia = st.selectbox("Día que quieres planificar", config.DIAS_SEMANA)

    st.header("2. Flota")
    flota = st.number_input("Camiones disponibles", 3, 10, config.N_CAMIONES)
    capacidad = st.number_input("Capacidad por camión (kg)", 1000, 30000,
                                config.CAPACIDAD_KG, step=500)

    st.header("3. Métodos")
    metodos = st.multiselect("Métodos que quieres comparar", pl.METODOS, default=list(pl.METODOS))
    limite = st.slider("Tiempo máximo por método (segundos)", 1, 60, 10,
                       help="Se aplica al AG híbrido y a las dos variantes de OR-Tools.")
    semilla = st.number_input("Semilla aleatoria", 0, 99999, 0)

    with st.expander("Parámetros de los algoritmos genéticos"):
        cruce = st.selectbox("Operador de cruce", ["OX", "PMX"])
        mutacion = st.selectbox(
            "Operador de mutación del AG híbrido", ["inversion", "swap"],
            format_func={"inversion": "Inversión", "swap": "Intercambio"}.get)
        mutacion_base = st.selectbox(
            "Operador de mutación del AG base", ["swap", "inversion"],
            format_func={"inversion": "Inversión", "swap": "Intercambio"}.get)
        pop_h = st.slider("Población del AG híbrido", 10, 80, config.HP_HIBRIDO["pop"], step=5)
        mut_h = st.slider("Probabilidad de mutación del AG híbrido", 0.0, 1.0,
                          config.HP_HIBRIDO["mutpb"], step=0.05)
        pop_b = st.slider("Población del AG base", 30, 300, config.HP_BASE["pop"], step=10)
        gens_b = st.slider("Generaciones del AG base", 20, 400, config.HP_BASE["gens"], step=20)

config_ag = {
    **{m: dict(pop=pop_h, cruce=cruce, mutacion=mutacion, mutpb=mut_h, limite_s=float(limite))
       for m in (pl.HIBRIDO, pl.HIBRIDO_D)},
    pl.AG_BASE: dict(pop=pop_b, gens=gens_b, cruce=cruce, mutacion=mutacion_base),
}

try:
    tabla_sectores = calendario.asignar_dias(st.session_state.sectores, tipo, dias_laborales)
except ValueError as error:
    st.error(str(error))
    st.stop()

(tab_dia, tab_semana, tab_sectores, tab_exp) = st.tabs(
    ["Plan del día", "Semana completa", "Sectores y calendario", "Resultados experimentales"])

# ---------------------------------------------------------------- Plan del día
with tab_dia:
    seleccion = calendario.sectores_del_dia(tabla_sectores, dia)
    st.header(f"Plan del {dia.lower()}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Sectores por visitar", len(seleccion), border=True)
    c2.metric("Demanda del día", f"{miles(seleccion['demanda_kg'].sum())} kg", border=True)
    c3.metric("Capacidad de la flota", f"{miles(flota * capacidad)} kg", border=True)

    if seleccion.empty:
        st.info("Este día no tiene recolección programada. Elige otro día o cambia el calendario.")
    elif not metodos:
        st.warning("Elige al menos un método en el panel lateral.")
    elif st.button("Generar rutas del día", type="primary"):
        st.session_state.pop("plan", None)
        try:
            with st.spinner("Calculando rutas…"):
                P, nodos = pl.crear_problema(G, seleccion, deposito, flota, capacidad)
                resultados = {m: pl.resolver(P, m, semilla, config_ag.get(m), limite)
                              for m in metodos}
            st.session_state.plan = dict(dia=dia, P=P, nodos=nodos, seleccion=seleccion,
                                         resultados=resultados)
        except ValueError as error:
            st.error(str(error))

    plan = st.session_state.get("plan")
    if plan:
        P, resultados = plan["P"], plan["resultados"]
        st.divider()
        st.header(f"Resultados del {plan['dia'].lower()}")
        st.caption("Corresponden a la última ejecución. Si cambias parámetros, vuelve a generar.")
        factibles = {m: r for m, r in resultados.items() if r and r["metricas"]["factible"]}

        st.subheader("Comparación entre métodos")
        st.write("Menor es mejor en distancia, combustible y fitness. El fitness suma "
                 "1 × km + 2 × litros + 5 × horas, más penalizaciones si no se cumple alguna "
                 "restricción.")
        st.dataframe(redondear(pl.filas_comparacion(resultados)), hide_index=True, width="stretch")
        for m, r in resultados.items():
            if r is None:
                st.warning(f"{m} no devolvió una solución.")
            elif not r["metricas"]["factible"]:
                st.warning(f"{m} no encontró una solución factible con estos parámetros.")

        if factibles:
            referencia = st.selectbox("Método que quieres examinar", list(factibles))
            mejora = pl.mejoras(resultados, referencia)
            if not mejora.empty:
                st.subheader(f"Reducción de {referencia} frente a los demás")
                st.write("Un porcentaje positivo significa que el método elegido es mejor.")
                st.dataframe(redondear(mejora), hide_index=True, width="stretch")

            st.subheader("Mapa de las rutas")
            st.write("Cada color es un camión y el número indica el orden de visita.")
            rutas = factibles[referencia]["rutas"]
            mapa = mapas.mapa_rutas(G, rutas, plan["seleccion"], plan["nodos"])
            mostrar_mapa(mapa)
            with st.expander("Comparar las rutas de todos los métodos en un solo mapa"):
                mostrar_mapa(mapas.mapa_metodos(
                    G, {m: r["rutas"] for m, r in factibles.items()},
                    plan["seleccion"], plan["nodos"]))

            st.subheader("Hoja de ruta por camión")
            hoja = pl.detalle_rutas(P, plan["seleccion"], rutas)
            for camion, grupo in hoja.groupby("Camión"):
                st.markdown(f"**Camión {camion}**")
                st.dataframe(grupo.drop(columns="Camión"), hide_index=True, width="stretch")
            d1, d2 = st.columns(2)
            d1.download_button("Descargar hoja de ruta (CSV)", hoja.to_csv(index=False),
                               f"hoja_de_ruta_{plan['dia']}.csv", "text/csv", width="stretch")
            d2.download_button("Descargar mapa (HTML)", mapa.get_root().render(),
                               f"mapa_{plan['dia']}.html", "text/html", width="stretch")

        curvas = {m: r["logbook"] for m, r in resultados.items() if r and "logbook" in r}
        if curvas:
            st.subheader("Convergencia de los algoritmos genéticos")
            st.write("Mejor fitness encontrado según los segundos transcurridos.")
            for m, log in curvas.items():
                st.markdown(f"**{m}**")
                datos_curva = pd.DataFrame({"Segundos": log.select("t"),
                                            "Mejor fitness": log.select("min"),
                                            "Fitness medio": log.select("avg")})
                st.line_chart(datos_curva, x="Segundos", y=["Mejor fitness", "Fitness medio"],
                              y_label="Fitness")

# ---------------------------------------------------------------- Semana completa
with tab_semana:
    st.header("Planificación semanal")
    st.write("Resuelve los siete días con los métodos y parámetros del panel lateral. "
             "Los días sin sectores quedan sin recolección.")
    resumen = pd.DataFrame(calendario.resumen_semanal(tabla_sectores))
    st.subheader("Carga programada por día")
    st.bar_chart(resumen, x="Día", y="Demanda (kg)", sort=False)
    st.dataframe(resumen, hide_index=True, width="stretch")

    activos = int((resumen["Sectores"] > 0).sum())
    st.write(f"Duración estimada: hasta {miles(activos * len(metodos) * limite)} segundos.")
    if st.button("Generar la semana completa", type="primary", disabled=not metodos):
        st.session_state.pop("semana", None)
        barra = st.progress(0.0, "Comenzando…")
        try:
            tabla, detalle = pl.planificar_semana(
                G, st.session_state.sectores, deposito, tipo, dias_laborales, tuple(metodos),
                semilla, flota, capacidad, config_ag, limite,
                progreso=lambda f, d: barra.progress(f, f"Planificando: {d}"))
            st.session_state.semana = (tabla, detalle)
        except ValueError as error:
            st.error(str(error))
        barra.empty()

    if "semana" in st.session_state:
        tabla, detalle = st.session_state.semana
        st.divider()
        st.subheader("Totales de la semana por método")
        st.dataframe(redondear(pl.totales_semana(tabla)), hide_index=True, width="stretch")
        st.subheader("Distancia por día")
        con_ruta = tabla[tabla["Sectores"] > 0]
        st.bar_chart(con_ruta, x="Día", y="Distancia (km)", color="Método", stack=False,
                     sort=False)
        st.subheader("Detalle por día y método")
        st.dataframe(redondear(tabla), hide_index=True, width="stretch")
        st.download_button("Descargar semana (CSV)", tabla.to_csv(index=False),
                           "semana.csv", "text/csv")
        if detalle:
            st.subheader("Mapa y hoja de ruta de un día")
            elegido = st.selectbox("Día", list(detalle), key="dia_semana")
            info = detalle[elegido]
            validos = {m: r for m, r in info["resultados"].items()
                       if r and r["metricas"]["factible"]}
            if validos:
                met = st.selectbox("Método", list(validos), key="metodo_semana")
                mostrar_mapa(mapas.mapa_rutas(G, validos[met]["rutas"], info["seleccion"],
                                              info["nodos"]))
                st.dataframe(pl.detalle_rutas(info["problema"], info["seleccion"],
                                              validos[met]["rutas"]),
                             hide_index=True, width="stretch")
            else:
                st.warning("Ningún método encontró una solución factible para este día.")

# ---------------------------------------------------------------- Sectores
with tab_sectores:
    st.header("Sectores de recolección")
    st.write("Puedes cambiar la demanda por visita y la frecuencia semanal de cada sector. "
             "Los cambios se usan en la próxima ejecución.")
    editada = st.data_editor(
        st.session_state.sectores.drop(columns="nodo"),
        hide_index=True, width="stretch", disabled=["sector", "lat", "lon"],
        column_config={
            "sector": "Sector",
            "lat": st.column_config.NumberColumn("Latitud", format="%.5f"),
            "lon": st.column_config.NumberColumn("Longitud", format="%.5f"),
            "demanda_kg": st.column_config.NumberColumn(
                "Demanda por visita (kg)", min_value=10, max_value=30000, step=10,
                required=True),
            "frecuencia": st.column_config.NumberColumn(
                "Visitas por semana", min_value=1, max_value=3, step=1, required=True),
        },
        key=f"editor_{st.session_state.get('version_editor', 0)}",
    )
    nueva = st.session_state.sectores.copy()
    nueva[["demanda_kg", "frecuencia"]] = editada[["demanda_kg", "frecuencia"]].astype(int).values
    b1, b2 = st.columns(2)
    if b1.button("Aplicar cambios", width="stretch"):
        st.session_state.sectores = nueva
        for clave in ("plan", "semana"):
            st.session_state.pop(clave, None)
        st.session_state.version_editor = st.session_state.get("version_editor", 0) + 1
        st.rerun()
    if b2.button("Restaurar datos originales", width="stretch"):
        st.session_state.sectores = sectores_base.copy()
        for clave in ("plan", "semana"):
            st.session_state.pop(clave, None)
        st.session_state.version_editor = st.session_state.get("version_editor", 0) + 1
        st.rerun()

    st.subheader("Calendario resultante")
    vista = pd.DataFrame({"Sector": tabla_sectores["sector"]})
    for d in config.DIAS_SEMANA:
        vista[d] = ["Visita" if d in dias else "" for dias in tabla_sectores["dias"]]
    st.dataframe(vista, hide_index=True, width="stretch")

# ---------------------------------------------------------------- Experimentos
with tab_exp:
    st.header("Resultados experimentales guardados")
    st.write("Se generan con `python scripts/experimentos.py` y quedan en la carpeta "
             "`resultados/`.")
    secciones = [
        ("Comparación en el escenario del lunes", "lunes_resumen.csv", "lunes_convergencia.png"),
        ("Semana completa", "semana_totales.csv", "semana.png"),
        ("Efecto de cruce y mutación en el AG base", "operadores_resumen.csv", "operadores.png"),
        ("Efecto de los parámetros del AG híbrido", "parametros_resumen.csv", "parametros.png"),
        ("Aporte de cada componente", "componentes_resumen.csv", None),
        ("Escalado con más sectores", "escalado_resumen.csv", "escalado.png"),
        ("Instancias clásicas con óptimo conocido", "cvrplib_resumen.csv", "cvrplib.png"),
        ("Óptimo exacto de cada día", "optimos.csv", None),
    ]
    hay = False
    for titulo, csv, figura in secciones:
        ruta = config.RESULTADOS / csv
        if ruta.is_file():
            hay = True
            st.subheader(titulo)
            st.dataframe(redondear(pd.read_csv(ruta)), hide_index=True, width="stretch")
            if figura and (config.RESULTADOS / figura).is_file():
                st.image(str(config.RESULTADOS / figura))
    if not hay:
        st.info("Todavía no hay resultados guardados.")
