# Optimización de rutas de recolección de residuos en Chillán

[![Pruebas](https://github.com/fgcardenas/rutas-recoleccion-chillan/actions/workflows/pruebas.yml/badge.svg)](https://github.com/fgcardenas/rutas-recoleccion-chillan/actions/workflows/pruebas.yml)

Proyecto semestral de Inteligencia Artificial 2026-2, Ingeniería Civil en Informática, Universidad del Bío-Bío.

**Integrantes:** Fares Cárdenas Acuña, Felipe Fuentes Cáceres, Alejandro Jara Contreras y Fabián Sepúlveda De La Fuente.
**Docente:** Danelys Brito González.

El programa decide qué camión visita cada sector y en qué orden, para recorrer menos y gastar menos combustible sin exceder la capacidad. Es un problema de ruteo de vehículos con capacidad (CVRP) resuelto con un **algoritmo genético** sobre la **red vial real** de Chillán.

![Mapa de rutas en la interfaz](docs/img/interfaz_mapa.png)

## Contenido

1. [Instalación](#instalación)
2. [Uso](#uso)
3. [Qué incluye](#qué-incluye)
4. [Resultados](#resultados)
5. [Limitaciones](#limitaciones)
6. [Estructura del proyecto](#estructura-del-proyecto)
7. [Datos, licencias y referencias](#datos-licencias-y-referencias)

## Instalación

Necesitas **Python 3.11 o superior** (probado con 3.11, 3.12, 3.13 y 3.14) y Git. La red vial ya viene incluida en el repositorio.

### Linux y macOS

```bash
git clone https://github.com/fgcardenas/rutas-recoleccion-chillan.git
cd rutas-recoleccion-chillan
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Windows (PowerShell)

```powershell
git clone https://github.com/fgcardenas/rutas-recoleccion-chillan.git
cd rutas-recoleccion-chillan
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si PowerShell bloquea la activación, ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Google Colab, sin instalar nada

[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/fgcardenas/rutas-recoleccion-chillan/blob/main/notebooks/colab.ipynb)

Para obtener exactamente las mismas versiones usadas en los resultados (Python 3.13), instala `requirements-lock.txt`.

## Uso

### Interfaz gráfica

```bash
streamlit run app.py
```

Se abre en `http://localhost:8501`. En el panel **Planificación** se eligen día, calendario, flota, métodos y parámetros, y se pulsa **Generar rutas**. Mientras calcula, un indicador muestra qué método va y cuánto tardó cada uno. Cada día generado queda guardado (hasta 21 planes): al cambiar de día se vuelve a mostrar sin calcular otra vez.

| Pestaña | Qué permite |
| --- | --- |
| Mapa | Ver cuatro tarjetas (distancia, combustible, camiones y fitness) del AG híbrido frente a la ruta base, el vecino más cercano, y comparar las rutas sobre las calles con una capa por método. Cada color es un método y el trazo distingue a sus camiones |
| Comparación | Ver gráficos de barras por método (distancia, combustible y fitness), la tabla con el mejor valor resaltado, las restricciones incumplidas y la mejora de un método frente a los demás |
| Convergencia | Seguir el mejor fitness de los algoritmos genéticos en el tiempo (o por generación), con el fitness medio opcional. La variante de solo distancia va en otro gráfico porque mide kilómetros |
| Hoja de ruta | Ver el mapa con cada camión del color de su ruta, el resumen por camión (sectores, carga, ocupación, distancia, combustible y tiempo), el orden de visita y descargar CSV y mapa |
| Semana | Planificar los siete días, ver totales y revisar el mapa de cada día |
| Sectores | Cambiar demanda y frecuencia, ver el calendario resultante y cargar sectores propios desde un CSV |
| Experimentos | Revisar las tablas y gráficos guardados |

Para reproducir el escenario de 25 sectores de los avances, elige el calendario **Avance 2 (lunes pico)**. Con ese calendario todos los sectores se visitan el lunes, por eso la pestaña Semana muestra la carga concentrada ahí; los calendarios balanceados la reparten entre los días.

![Comparación de métodos en la interfaz](docs/img/interfaz_comparacion.png)

![Convergencia de los algoritmos genéticos en la interfaz](docs/img/interfaz_convergencia.png)

![Hoja de ruta por camión en la interfaz](docs/img/interfaz_hoja.png)

#### Pesos y consumo

El panel **Avanzado: fitness y consumo** permite cambiar los pesos del fitness (por km, por litro y por hora), el consumo con el camión vacío y el aumento de consumo a plena carga. Muestra la fórmula resultante y avisa que, con valores distintos de los del proyecto (1, 2 y 5; 0,45 y 0,30), los resultados no son comparables con los de este README.

#### Sectores propios desde un CSV

En la pestaña **Sectores**, la sección *Cargar sectores desde un CSV* reemplaza los sectores sintéticos por los de un archivo:

* Columnas: `sector` (opcional), `lat`, `lon`, `demanda_kg` y `frecuencia` (1 a 3). Sirve la coma o el punto y coma como separador, y la coma decimal.
* Máximo 100 sectores y 1 MB. Cada punto se ubica en el nodo más cercano de la red vial y debe quedar a menos de 1.500 m de ella.
* Los datos inválidos se rechazan indicando la fila y el motivo (por ejemplo, *«frecuencia» vale 4 y debe estar entre 1 y 3*). Los nombres solo admiten letras, números y puntuación simple, y no pueden empezar por `=`, `+`, `-` ni `@`.
* La plantilla descargable contiene los sectores actuales.

### Línea de comandos

```bash
python -m rutas dia Martes                      # un día
python -m rutas dia Lunes --calendario avance   # el escenario de 25 sectores de los avances
python -m rutas semana                          # la semana completa
python -m rutas semana --dias-laborales Lunes Martes Miércoles Jueves Viernes
python -m rutas dia Viernes --camiones 3 --capacidad 10000 --metodos hibrido ortools --tiempo 5
python -m rutas dia --help
```

Las tablas, hojas de ruta y mapas quedan en la carpeta `salidas/`.

### Experimentos y pruebas

```bash
python scripts/experimentos.py --rapido    # comprueba que todo funcione (unos 3 minutos)
python scripts/experimentos.py             # regenera resultados/ (unos 25 minutos en 4 núcleos)
python scripts/experimentos.py lunes semana

python -m pip install -r requirements-dev.txt
python -m ruff check .    # estilo y errores lógicos; la CI también lo ejecuta
python -m pytest
```

## Qué incluye

### Métodos

| Método | Descripción |
| --- | --- |
| **AG híbrido** | Algoritmo genético con búsqueda local y control de diversidad. Es el método propuesto |
| AG híbrido (solo distancia) | El mismo algoritmo minimizando solo kilómetros |
| AG base | El algoritmo genético del Avance 2, sin cambios |
| Vecino más cercano | Referencia simple |
| OR-Tools (distancia) | Referencia de los avances: Guided Local Search, 10 s |
| OR-Tools (ponderado) | Referencia más exigente: su costo de arco incluye distancia, consumo base y tiempo |

Todos usan las mismas matrices y se evalúan con la misma función:

```
fitness = 1 × km + 2 × litros + 5 × horas + penalizaciones
litros  = km × 0,45 × (1 + 0,30 × carga / capacidad)
```

Los pesos y el consumo se pueden cambiar en la interfaz (panel *Avanzado*); los resultados de este README usan los valores de arriba.

El AG usa representación por permutación con decodificador Split, cruce **OX o PMX**, mutación por **intercambio o inversión**, selección por torneo y elitismo (DEAP). La explicación completa está en [docs/como_funciona.md](docs/como_funciona.md).

### Calendario semanal

Cada sector se visita 1, 2 o 3 veces por semana. Hay dos calendarios:

* **Balanceado:** reparte las visitas entre los días laborales que elijas (de 3 a 7 días), con visitas espaciadas y carga diaria pareja.
* **De los avances:** el lunes concentra los 25 sectores; martes, sábado y domingo no tienen recolección.

## Resultados

Medidos el 29 de noviembre de 2026 en un Intel Core i3-1125G4 (4 núcleos), Python 3.13, con 10 s por método. En las tablas, **menor es mejor**. Las versiones y condiciones están en [resultados/entorno.json](resultados/entorno.json).

### Lunes: 25 sectores y 4 camiones (10 semillas)

| Método | Fitness | Distancia (km) | Combustible (L) | Camiones |
| --- | ---: | ---: | ---: | ---: |
| **Óptimo demostrado** | **111,90** | **44,71** (mínimo posible) | | |
| **AG híbrido** | **111,90 ± 0,00** | 44,78 | 22,87 | 3 |
| AG híbrido (solo distancia) | 112,34 ± 0,00 | **44,71** | 23,11 | 3 |
| OR-Tools (ponderado) | **111,90** | 44,78 | 22,87 | 3 |
| OR-Tools (distancia) | 112,34 | **44,71** | 23,11 | 3 |
| AG base | 120,57 ± 3,40 | 49,15 | 24,77 | 4 |
| Vecino más cercano | 149,73 | 62,03 | 32,22 | 4 |

* El AG híbrido alcanzó el **óptimo en las 10 semillas**, en 0,29 s de media.
* Frente a vecino más cercano reduce **27,8 %** la distancia y **29,0 %** el combustible.
* Frente a OR-Tools (distancia) gasta **1,03 % menos** combustible y recorre 0,16 % más (70 m). Es el intercambio que corresponde al objetivo ponderado.
* En distancia pura **empata en el mínimo posible**. Nadie puede bajar de 44,71 km en este escenario.
* La diferencia entre el AG híbrido y el AG base es significativa (Wilcoxon pareado, p = 0,002).
* El AG base llegó al óptimo en 1 de sus 40 corridas de la prueba de operadores (PMX + inversión, semilla 0).

![Convergencia del lunes](resultados/lunes_convergencia.png)

### Semana completa (5 semillas, lunes a sábado)

| Método | Fitness semanal | Distancia (km) | Combustible (L) | Corridas o días en el óptimo |
| --- | ---: | ---: | ---: | ---: |
| **Óptimo demostrado** | **298,70** | | | |
| **AG híbrido** | **298,70** | 125,21 | 63,40 | 30 de 30 corridas |
| OR-Tools (ponderado) | 298,84 | 124,95 | 63,62 | 5 de 6 días |
| OR-Tools (distancia) | 298,88 | 124,61 | 63,80 | 3 de 6 días |
| AG híbrido (solo distancia) | 298,88 | 124,61 | 63,80 | 15 de 30 corridas |
| AG base | 301,69 | 126,70 | 64,08 | 21 de 30 corridas |
| Vecino más cercano | 353,37 | 148,50 | 77,94 | 0 de 6 días |

Con 7 a 9 sectores por día los problemas son pequeños: el AG híbrido y OR-Tools quedan, en cada día, a menos de 0,4 % entre sí. En el calendario de los avances el híbrido también logra el óptimo en sus 20 corridas. Detalle por día en [resultados/semana_por_dia.csv](resultados/semana_por_dia.csv) y óptimos en [resultados/optimos.csv](resultados/optimos.csv).

### Jornadas de 5, 6 y 7 días (calendario balanceado, AG híbrido)

| Jornada | Distancia semanal (km) | Combustible (L) | Fitness | Máximo de camiones en un día | Día más cargado (kg) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lunes a viernes | 121,02 | 60,61 | 288,56 | 2 | 10.820 |
| Lunes a sábado | 125,21 | 63,40 | 298,70 | 2 | 9.080 |
| Lunes a domingo | 134,29 | 67,41 | 316,62 | 1 | 7.840 |

Concentrar la semana en menos días ahorra kilómetros; repartirla permite operar con un camión por día. Ningún escenario balanceado necesita los cuatro camiones.

### Escalado: más sectores en Chillán (5 semillas, fitness)

| Método | 25 sectores | 50 sectores | 100 sectores |
| --- | ---: | ---: | ---: |
| **AG híbrido (10 s)** | **111,90** | **233,29** | **388,41** |
| OR-Tools ponderado (10 s) | **111,90** | 234,10 | 400,67 |
| OR-Tools ponderado (60 s) | **111,90** | 234,10 | 395,92 |
| OR-Tools distancia (10 s) | 112,34 | 234,15 | 405,39 |
| OR-Tools distancia (60 s) | 112,34 | 234,23 | 400,46 |
| AG base (200 generaciones) | 120,09 | 277,66 | 612,67 |
| Vecino más cercano | 149,73 | 263,43 | 499,18 |

Con 100 sectores el AG híbrido queda **3,06 % por debajo** del mejor OR-Tools con el mismo tiempo y **1,90 % por debajo** aun cuando OR-Tools dispone de seis veces más. El AG base queda peor que el vecino más cercano desde los 50 sectores.

![Escalado](resultados/escalado.png)

### Instancias clásicas con óptimo conocido (solo distancia, brecha media)

| Instancia | Óptimo | **AG híbrido (10 s)** | OR-Tools (10 s) | OR-Tools (60 s) | AG base |
| --- | ---: | ---: | ---: | ---: | ---: |
| A-n32-k5 | 784 | **0,00 %** | **0,00 %** | **0,00 %** | 11,02 % |
| A-n45-k6 | 944 | **2,84 %** (mejor 0,53 %) | 8,05 % | 2,97 % | 50,85 % (2 de 5 factibles) |
| A-n60-k9 | 1354 | **0,34 %** (mejor 0,00 %) | 3,84 % | 1,18 % | 51,67 % |
| A-n80-k10 | 1763 | **1,83 %** (mejor 1,42 %) | 3,91 % | 1,93 % | 72,48 % |

![Instancias clásicas](resultados/cvrplib.png)

### Efecto de los operadores (lunes, 10 semillas)

| Configuración | AG base: fitness | AG híbrido: fitness |
| --- | ---: | ---: |
| PMX + inversión | **116,24 ± 3,52** | 111,90 ± 0,00 |
| OX + inversión | 117,60 ± 4,31 | 111,90 ± 0,00 |
| OX + intercambio | 120,57 ± 3,40 | 111,90 ± 0,00 |
| PMX + intercambio | 124,94 ± 4,67 | 111,90 ± 0,00 |

En el AG base la inversión supera al intercambio con ambos cruces. En el híbrido, la búsqueda local hace que el operador deje de importar en un problema de este tamaño.

### Efecto de la población y la mutación (5 semillas)

| Algoritmo y escenario | Parámetro | Valores y fitness medio |
| --- | --- | --- |
| AG base, lunes | Población | 50: 125,78 · 150: 120,09 · 300: 116,58 |
| AG base, lunes | Mutación | 0,05: 123,43 · 0,20: 120,09 · 0,40: 117,24 |
| AG híbrido, 50 sectores | Población | 10: 233,01 · 20: 233,29 · 40: 233,97 |
| AG híbrido, 50 sectores | Mutación | 0,10: 233,09 · 0,30: 233,29 · 0,60: 233,67 |

El AG base mejora con más población y más mutación, es decir, con más exploración. Aun con población 300 (unos 10 s) no alcanza al híbrido. En el híbrido las diferencias son menores a 0,5 % y comparables a la variación entre semillas.

### ¿De dónde viene la mejora? (5 semillas, fitness)

| Variante | Lunes (25) | 50 sectores |
| --- | ---: | ---: |
| AG base (200 generaciones) | 120,09 ± 4,02 | 277,66 ± 4,04 |
| Híbrido sin búsqueda local (10 s) | 113,89 ± 1,85 | 248,77 ± 0,81 |
| **Híbrido completo (10 s)** | **111,90 ± 0,00** | **233,29 ± 0,59** |

La población inicial heurística y el control de diversidad ayudan; la búsqueda local aporta el salto final.

### Cambios frente al Avance 2

| Aspecto | Avance 2 | Ahora |
| --- | --- | --- |
| Código | Un cuaderno de Colab | Paquete Python, interfaz, línea de comandos y pruebas |
| Lunes, fitness medio del AG | 120,09 (5 semillas) | 111,90 (10 semillas) |
| Días planificables | Lunes, miércoles, jueves y viernes | Los siete, con jornadas configurables |
| Referencia para el óptimo | Solo OR-Tools | Óptimo demostrado en los 10 escenarios diarios |
| Instancias de prueba | A-n32-k5 (mejor 785) | Cuatro instancias (A-n32-k5: 784 en las 5 semillas) |
| Interfaz | Mapa y tablas comparativas | Además: tarjetas frente a la ruta base, gráficos de comparación y de convergencia, resumen por camión, pesos y consumo editables, y carga de sectores desde CSV |
| Calidad del código | Sin revisión automática | Pruebas automáticas y linter (ruff) en cada cambio, con integración continua |

Las 20 corridas del AG base del Avance 2 se reproducen sin diferencias con este código.

## Limitaciones

* **Datos simulados.** Sectores, demandas, frecuencias y depósito son sintéticos. Los resultados no son un plan operativo municipal.
* **Supuestos sin calibrar.** El modelo de combustible y los pesos 1, 2 y 5 no están justificados con mediciones. Como el combustible depende de la distancia, esta pesa más de una vez. En la interfaz se pueden cambiar (panel *Avanzado*) para explorar su efecto.
* **La ventaja depende del tamaño.** En los días pequeños OR-Tools empata o queda muy cerca. La mejora clara aparece con 100 sectores y en las instancias clásicas.
* **OR-Tools con una sola configuración** (`PATH_CHEAPEST_ARC` y `GUIDED_LOCAL_SEARCH`). Otras estrategias podrían rendir mejor. Tampoco modela el consumo que depende de la carga.
* **Presupuestos distintos para el AG base**, que se detiene a las 200 generaciones (unos 5 s en el lunes y 34 s con 100 sectores).
* **Límite por tiempo.** El híbrido y OR-Tools pueden dar valores algo distintos en otro computador, sobre todo en problemas grandes. En el Avance 2, OR-Tools obtuvo 46,41 km en una ejecución y 44,71 km en otra.
* **Reproducibilidad en la interfaz.** DEAP usa el generador aleatorio global de Python. En la línea de comandos y en las pruebas, la misma semilla da el mismo resultado del AG base (se comprobó con 5 corridas del lunes, todas idénticas). Dentro del servidor de Streamlit, otro hilo que use ese generador durante una corrida puede alterarla, y el AG base puede dar un resultado levemente distinto entre ejecuciones. Los números de este README salen de los experimentos, que se ejecutan en procesos de trabajo separados (`ProcessPoolExecutor`), no de la interfaz.
* **Pocas semillas** en los barridos (5) y un solo conjunto de sectores sintéticos.
* El modelo no controla la duración de la jornada ni equilibra la carga entre cuadrillas.

## Estructura del proyecto

```
app.py                    Interfaz Streamlit: panel lateral, pestañas y flujo de la planificación
pyproject.toml            Configuración del linter (ruff)
rutas/
  config.py               Parámetros y supuestos
  grafo.py                Red vial y matrices de distancia y tiempo
  datos.py                Sectores sintéticos (semilla 42) y carga desde CSV
  calendario.py           Calendario semanal
  problema.py             Problema y función de evaluación común
  split.py                Decodificador Split
  ag.py                   AG base (DEAP)
  hibrido.py              AG híbrido
  busqueda_local.py       Movimientos de mejora
  baselines.py            Vecino más cercano y OR-Tools
  exacto.py               Óptimo exacto
  instancias.py           Instancias CVRPLIB
  planificador.py         Planificación diaria y semanal
  mapas.py                Mapas Folium
  interfaz.py             Componentes de la interfaz: tarjetas, gráficos, tablas y hoja de ruta
  __main__.py             Línea de comandos
scripts/experimentos.py   Batería de experimentos
resultados/               Tablas, gráficos y detalle de cada corrida
tests/                    Pruebas automáticas
data/                     Red vial e instancias
notebooks/                Cuaderno para Colab y cuaderno original del Avance 2
docs/                     Explicación del funcionamiento
```

## Datos, licencias y referencias

La red vial proviene de [OpenStreetMap](https://www.openstreetmap.org/copyright), © colaboradores de OpenStreetMap, licencia ODbL. Más detalle en [data/README.md](data/README.md).

* Augerat, P. et al. (1995). *Computational results with a branch and cut code for the capacitated vehicle routing problem*. Research Report 949-M, Université Joseph Fourier.
* Boeing, G. (2017). OSMnx: New methods for acquiring, constructing, analyzing, and visualizing complex street networks. *Computers, Environment and Urban Systems*, 65, 126-139.
* Dantzig, G. B. y Ramser, J. H. (1959). The truck dispatching problem. *Management Science*, 6(1), 80-91.
* Fortin, F.-A. et al. (2012). DEAP: Evolutionary algorithms made easy. *Journal of Machine Learning Research*, 13, 2171-2175.
* Google. [OR-Tools: Vehicle Routing](https://developers.google.com/optimization/routing).
* Held, M. y Karp, R. M. (1962). A dynamic programming approach to sequencing problems. *Journal of SIAM*, 10(1), 196-210.
* Prins, C. (2004). A simple and effective evolutionary algorithm for the vehicle routing problem. *Computers & Operations Research*, 31(12), 1985-2002.
* Vidal, T. et al. (2012). A hybrid genetic algorithm for multidepot and periodic vehicle routing problems. *Operations Research*, 60(3), 611-624.
