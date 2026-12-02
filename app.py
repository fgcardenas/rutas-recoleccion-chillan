"""Interfaz Streamlit: planificación de rutas de recolección en Chillán.

Ejecutar con:  streamlit run app.py
"""
import math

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

MAX_PLANES = 21        # tres semanas de siete días: cada plan guarda mapas HTML en memoria
ELEGIR_DIAS = "Balanceado: elegir días"
CALENDARIOS = {
    "Balanceado: lunes a sábado": config.DIAS_SEMANA[:6],
    "Balanceado: lunes a viernes": config.DIAS_SEMANA[:5],
    "Balanceado: lunes a domingo": config.DIAS_SEMANA,
    ELEGIR_DIAS: None,
}

st.set_page_config(page_title="Rutas de recolección | Chillán", layout="wide")
st.title("Rutas de recolección en Chillán")
st.caption("Escenario sintético sobre la red vial de OpenStreetMap. Consumo estimado.")


@st.cache_resource
def cargar_datos():
    G = grafo.cargar_grafo()
    sectores, deposito = datos.cargar_sectores(G)
    return G, sectores, deposito


@st.cache_resource
def sectores_generados(cantidad):
    return datos.cargar_sectores(cargar_datos()[0], cantidad)[0]


def reemplazar_sectores(tabla, del_csv=False):
    """Cambia los sectores en uso y descarta lo calculado con los anteriores."""
    st.session_state.sectores = tabla.copy()
    st.session_state.sectores_del_csv = del_csv
    st.session_state.version_sectores += 1
    st.session_state.planes.clear()
    st.session_state.semanas.clear()


def al_cambiar_cantidad():
    reemplazar_sectores(sectores_generados(st.session_state.cantidad_sectores))


def armar_plan(G, P, seleccion, nodos, resueltos, todos):
    """Guarda lo necesario para mostrar un día ya resuelto (``todos`` son los sectores en uso)."""
    factibles = {n: r["rutas"] for n, r in resueltos.items()
                 if r is not None and r["metricas"]["factible"]}
    seleccion = seleccion.assign(frecuencia=seleccion["frecuencia"].astype(int))
    otros = todos[~todos["sector"].isin(seleccion["sector"])]
    mapa = mapas.mapa_metodos(G, factibles, seleccion, nodos, otros).get_root().render()
    return dict(P=P, seleccion=seleccion, nodos=nodos, resultados=resueltos, mapa=mapa)


def guardar_plan(clave, plan):
    """Guarda un plan y descarta los más antiguos si ya hay demasiados (cada uno pesa en memoria)."""
    planes = st.session_state.planes
    planes[clave] = plan
    while len(planes) > MAX_PLANES:
        planes.pop(next(iter(planes)))               # los diccionarios conservan el orden de entrada


try:
    G, sectores_base, deposito = cargar_datos()
except (RuntimeError, OSError) as error:
    st.error(f"No se pudo cargar la red vial. {error}")
    st.stop()

estado = st.session_state
estado.setdefault("sectores", sectores_base.copy())
estado.setdefault("sectores_del_csv", False)
estado.setdefault("version_sectores", 0)
estado.setdefault("planes", {})
estado.setdefault("semanas", {})

# ---------------------------------------------------------------- Panel lateral
with st.sidebar.container(border=True):
    st.header("Planificación")
    st.number_input("Cantidad de sectores", config.MIN_SECTORES, config.MAX_SECTORES,
                    config.N_SECTORES, step=5, key="cantidad_sectores",
                    on_change=al_cambiar_cantidad,
                    help="Son los puntos de recolección del proyecto, siempre los mismos: al "
                         "bajar la cantidad se usan los primeros de data/sectores.csv.")
    if estado.sectores_del_csv:
        st.caption(f"En uso: {len(estado.sectores)} sectores del CSV. Cambia la cantidad para "
                   "volver a los del proyecto.")
    dia = st.selectbox("Día", config.DIAS_SEMANA)
    nombre_calendario = st.selectbox("Calendario", list(CALENDARIOS))
    dias_laborales = CALENDARIOS[nombre_calendario]
    if nombre_calendario == ELEGIR_DIAS:
        dias_laborales = st.multiselect("Días laborales", config.DIAS_SEMANA,
                                        default=list(config.DIAS_LABORALES))
    flota = st.number_input("Camiones disponibles", config.MIN_CAMIONES, config.MAX_CAMIONES,
                            config.N_CAMIONES,
                            help="Cada camión se dibuja de otro color; con más de 10 camiones "
                                 "los colores se repiten con otro tipo de línea.")
    capacidad = st.number_input("Capacidad por camión (kg)", 500, 30000, config.CAPACIDAD_KG,
                                step=500)
    precio_litro = st.number_input("Precio del combustible ($ por litro)", 0, 5000,
                                   config.PRECIO_LITRO_CLP, step=10,
                                   help="Supuesto editable: solo cambia el gasto en pesos de las "
                                        "estadísticas, no las rutas.")
    poblacion = st.slider("Población", 10, 80, config.HP_GENETICO["pop"], step=5,
                          help="Individuos del algoritmo genético.")
    generaciones = st.slider("Generaciones", 20, 400, config.HP_GENETICO["gens"], step=20,
                             help="Máximo de generaciones. Se detiene antes si no mejora en "
                                  f"{config.HP_GENETICO['paciencia']} seguidas. No hay límite de "
                                  "tiempo: el resultado solo depende de la semilla.")
    cruce = st.selectbox("Cruce", ["OX", "PMX"])
    mutacion = st.selectbox("Mutación", ["Intercambio", "Inversión"], index=1)
    semilla = st.number_input("Semilla del AG", 0, 99999, 0,
                              help="La misma semilla da siempre el mismo resultado.")
    metodos = st.multiselect("Métodos a comparar", pl.METODOS, default=list(pl.METODOS))
    mutacion_prob = config.HP_GENETICO["mutpb"]
    with st.expander("Parámetros del algoritmo genético"):
        mutacion_prob = st.slider("Probabilidad de mutación", 0.0, 1.0, mutacion_prob, step=0.05)
    with st.expander("Avanzado: fitness y consumo"):
        peso_km = st.number_input("Peso de cada km", 0.0, 100.0, float(config.PESOS[0]), step=0.5)
        peso_litros = st.number_input("Peso de cada litro", 0.0, 100.0, float(config.PESOS[1]),
                                      step=0.5)
        peso_horas = st.number_input("Peso de cada hora", 0.0, 100.0, float(config.PESOS[2]),
                                     step=0.5)
        consumo_vacio = st.number_input("Consumo con el camión vacío (L/km)", 0.0, 5.0,
                                        config.C0, step=0.05)
        aumento_carga = st.number_input("Aumento de consumo a plena carga", 0.0, 2.0,
                                        config.ALPHA, step=0.05, help="0,30 equivale a +30 %.")
        pesos = (peso_km, peso_litros, peso_horas)
        st.caption(f"fitness = {corto(peso_km)} × km + {corto(peso_litros)} × litros + "
                   f"{corto(peso_horas)} × horas + penalizaciones. "
                   f"litros = km × {corto(consumo_vacio)} × "
                   f"(1 + {corto(aumento_carga)} × carga / capacidad).")
        if (pesos, consumo_vacio, aumento_carga) != (tuple(map(float, config.PESOS)),
                                                      config.C0, config.ALPHA):
            st.warning("Con valores distintos de los del proyecto (1, 2 y 5; 0,45 y 0,30) los "
                       "resultados no son comparables con los publicados en el README.")
    ejecutar = st.button("Generar rutas", type="primary")

try:
    tabla_sectores = calendario.asignar_dias(estado.sectores, dias_laborales)
except ValueError as error:
    st.error(str(error))
    st.stop()

operadores = {"cruce": cruce, "mutacion": "swap" if mutacion == "Intercambio" else "inversion"}
config_ag = {pl.AG: {**operadores, "pop": poblacion, "gens": generaciones,
                     "mutpb": mutacion_prob}}
# Identifica una combinación de parámetros: así nunca se muestran resultados de otra.
parametros = (nombre_calendario, tuple(dias_laborales), flota, capacidad, poblacion, generaciones,
              cruce, mutacion, semilla, tuple(metodos), mutacion_prob,
              pesos, consumo_vacio, aumento_carga, estado.version_sectores)
clave_dia = (dia, *parametros)
seleccion = calendario.sectores_del_dia(tabla_sectores, dia)

if ejecutar:
    if not metodos:
        st.error("Elige al menos un método.")
    elif not seleccion.empty:
        with st.status("Preparando el problema…", expanded=True) as avance:
            try:
                P, nodos = pl.crear_problema(G, seleccion, deposito, flota, capacidad, pesos,
                                             consumo_vacio, aumento_carga)
                resueltos = {}
                for i, m in enumerate(metodos, 1):
                    avance.update(label=f"Calculando {i} de {len(metodos)}: {m}")
                    resueltos[m] = pl.resolver(P, m, semilla, config_ag.get(m))
                    segundos = resueltos[m]["cpu_s"] if resueltos[m] else 0.0
                    st.write(f"{m}: listo en {numero(segundos, 1)} s")
                avance.update(label="Dibujando los mapas…")
                guardar_plan(clave_dia, armar_plan(G, P, seleccion, nodos, resueltos,
                                                   estado.sectores))
                avance.update(label="Rutas generadas", state="complete", expanded=False)
            except ValueError as error:
                avance.update(label="No se pudieron generar las rutas", state="error")
                st.error(str(error))

# ---------------------------------------------------------------- Contenido
st.subheader(f"{dia} · {len(seleccion)} sectores")
demanda_dia = int(seleccion["demanda_kg"].sum())
st.caption(f"{len(estado.sectores)} sectores en total · {numero(demanda_dia)} kg este día · "
           f"{flota} camiones disponibles · {numero(capacidad)} kg por camión · Semilla {semilla}")
if demanda_dia > flota * capacidad:
    st.warning(f"La flota no alcanza para este día: con {numero(capacidad)} kg por camión se "
               f"necesitan al menos {math.ceil(demanda_dia / capacidad)} camiones. Sube la "
               "cantidad de camiones o la capacidad.")
plan = estado.planes.get(clave_dia)


def sin_resultados():
    if seleccion.empty:
        st.info("Este día no tiene recolección en el calendario elegido. "
                "Elige otro día o cambia el calendario.")
    else:
        st.info(f"Pulsa Generar rutas para planificar el {dia.lower()}.")

(tab_mapa, tab_hoja, tab_semana, tab_sectores, tab_estadisticas) = st.tabs(
    ["Mapa", "Hoja de ruta", "Semana", "Sectores", "Estadísticas"], key="pestana",
    on_change="rerun")
with tab_estadisticas:
    est_combustible, est_comparacion, est_convergencia, est_experimentos = st.tabs(
        ["Combustible y gasto", "Comparación de métodos", "Convergencia", "Experimentos"])

with tab_mapa:
    if plan:
        st.caption("Elige el método en el cuadro superior del mapa. Cada color es un camión, "
                   "según el cuadro «Camiones»; solo si hay más camiones que colores cambia "
                   "también el tipo de línea. Los puntos grises son sectores que ese día no "
                   "se visitan. Solo se dibujan las rutas factibles. El gasto en combustible "
                   "está en Estadísticas.")
        st.iframe(plan["mapa"], height=560)
    else:
        sin_resultados()
        if not seleccion.empty:
            st.caption("Sectores a visitar este día (en negro), el resto en gris, y el depósito.")
            otros = estado.sectores[~estado.sectores["sector"].isin(seleccion["sector"])]
            st.iframe(mapas.mapa_sectores(G, seleccion, deposito, otros).get_root().render(),
                      height=560)

with tab_hoja:
    if not plan:
        sin_resultados()
    elif tab_hoja.open:        # el mapa se dibuja solo con la pestaña visible
        mapa_y_hoja(G, plan, "dia", precio_litro)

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
                G, estado.sectores, deposito, dias_laborales, tuple(metodos), semilla,
                flota, capacidad, config_ag,
                progreso=lambda avance, d: barra.progress(avance, f"Calculando: {d}"),
                pesos=pesos, c0=consumo_vacio, alpha=aumento_carga)
            estado.semanas[parametros] = tabla
            # Cada día queda disponible al cambiarlo en el panel, sin volver a calcular.
            for d, info in detalle.items():
                guardar_plan((d, *parametros), armar_plan(
                    G, info["problema"], info["seleccion"], info["nodos"], info["resultados"],
                    estado.sectores))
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
                mapa_y_hoja(G, estado.planes[(elegido, *parametros)], "semana", precio_litro)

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
        del_csv = estado.sectores_del_csv
    if st.button("Restaurar datos originales"):
        nuevos = sectores_generados(estado.cantidad_sectores)
        del_csv = False
    if nuevos is not None:
        reemplazar_sectores(nuevos, del_csv)
        st.rerun()
    with st.expander("Cargar sectores desde un CSV"):
        st.caption("Columnas: sector (opcional), lat, lon, demanda_kg y frecuencia (1 a 3). "
                   "Sirve coma o punto y coma como separador, y coma decimal. Cada punto se "
                   f"ubica en el nodo más cercano de la red vial de Chillán. Máximo "
                   f"{datos.MAX_SECTORES_CSV} sectores.")
        st.download_button("Descargar plantilla (con los sectores actuales)",
                           estado.sectores.drop(columns="nodo").to_csv(index=False),
                           "sectores.csv", "text/csv")
        archivo = st.file_uploader("Archivo CSV", type="csv",
                                   key=f"csv_sectores_{estado.version_sectores}")
        if archivo is not None:
            try:
                leidos, avisos = datos.leer_sectores_csv(archivo.getvalue(), G)
            except ValueError as error:
                st.error(str(error))
            else:
                for aviso in avisos:
                    st.warning(aviso)
                st.caption(f"{len(leidos)} sectores leídos.")
                st.dataframe(leidos.drop(columns="nodo"), hide_index=True)
                if st.button("Usar estos sectores"):
                    reemplazar_sectores(leidos, del_csv=True)
                    st.rerun()
    st.caption("Calendario resultante")
    vista = pd.DataFrame({"Sector": tabla_sectores["sector"]})
    for d in config.DIAS_SEMANA:
        vista[d] = ["Visita" if d in dias else "" for dias in tabla_sectores["dias"]]
    st.dataframe(vista, hide_index=True)

with est_combustible:
    if plan:
        st.caption(f"Gasto del {dia.lower()} con el combustible a ${numero(precio_litro)} por "
                   "litro (se cambia en el panel lateral). El consumo es una estimación: "
                   f"{corto(consumo_vacio)} L/km con el camión vacío y hasta "
                   f"{corto(aumento_carga * 100)} % más a plena carga.")
        tarjetas_resumen(plan["resultados"], precio_litro)
        grafico_gasto(plan["resultados"], precio_litro)
        st.dataframe(formato_chileno(tabla_combustible(plan["resultados"], precio_litro)),
                     hide_index=True)
    else:
        sin_resultados()
    st.subheader("Gasto semanal")
    semana_calculada = estado.semanas.get(parametros)
    if semana_calculada is None:
        st.info("Pulsa Generar semana, en la pestaña Semana, para ver el gasto de los siete días.")
    else:
        semanal = pl.totales_semana(semana_calculada)[["Método", "Semana factible",
                                                       "Distancia (km)", "Combustible (L)"]]
        semanal["Gasto semanal ($)"] = pl.gasto_combustible(semanal["Combustible (L)"],
                                                           precio_litro)
        semanal["Gasto anual estimado ($)"] = semanal["Gasto semanal ($)"] * 52
        st.dataframe(formato_chileno(semanal), hide_index=True)
        st.caption("El gasto anual supone 52 semanas iguales a esta.")

with est_comparacion:
    if plan:
        resultados = plan["resultados"]
        graficos_comparacion(resultados)
        st.dataframe(tabla_comparacion(resultados), hide_index=True)
        st.caption("En verde, el mejor valor de cada columna entre los métodos factibles "
                   "(menos es mejor).")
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
            st.dataframe(formato_chileno(mejoras.rename(columns={"Frente a": "Referencia"})),
                         hide_index=True)
        st.caption("OR-Tools minimiza solo la distancia. El algoritmo genético minimiza el "
                   "fitness ponderado (distancia, combustible y tiempo).")
    else:
        sin_resultados()

with est_convergencia:
    if plan:
        curvas_convergencia(plan["resultados"])
    else:
        sin_resultados()

with est_experimentos:
    st.caption("Resultados guardados en la carpeta resultados/. Se regeneran con "
               "python scripts/experimentos.py.")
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
        if ruta.is_file():
            st.subheader(titulo)
            st.dataframe(pd.read_csv(ruta).round(2), hide_index=True)
            if figura and (config.RESULTADOS / figura).is_file():
                st.image(str(config.RESULTADOS / figura))
