# Cómo funciona

## 1. El problema

Cada día hay un conjunto de sectores que deben visitarse. Todos los camiones salen del depósito, recogen sin superar su capacidad y regresan. Es un problema de ruteo de vehículos con capacidad (CVRP). Las distancias son por calles reales y pueden ser distintas de ida y de vuelta, porque hay calles de un solo sentido.

El proyecto trabaja con **120 puntos de recolección** repartidos por Chillán, guardados en `data/sectores.csv`. Cada sector se visita 1, 2 o 3 veces por semana y el calendario reparte esas visitas entre los días.

## 2. Función objetivo

```
fitness = 1 × km + 2 × litros + 5 × horas + penalizaciones
litros  = km × 0,45 × (1 + 0,30 × carga / capacidad)     (tramo por tramo)
horas   = tiempo de viaje + 8 minutos por sector
```

Penalizaciones: 1.000 por unidad de sobrecarga relativa, por sector omitido, duplicado o inválido y por cada camión sobre la flota.

Los pesos (1, 2 y 5), el consumo con el camión vacío (0,45 L/km) y el aumento a plena carga (0,30) son parámetros de `crear_problema`: en la interfaz se cambian en el panel *Avanzado*. Con otros valores, los resultados dejan de ser comparables con los del README.

Como el consumo depende de la carga que lleva el camión, **el sentido en que se recorre una ruta cambia el resultado**: conviene dejar los sectores pesados para el final. Un método que solo minimiza kilómetros no ve esa diferencia.

**Gasto en combustible:** litros × precio por litro. El precio (1.000 $/L por defecto) es un supuesto que se cambia en el panel lateral; no modifica las rutas, solo el gasto en pesos de la pestaña *Estadísticas*.

## 3. Los tres métodos

### Algoritmo genético (`rutas/algoritmo_genetico.py`, `rutas/operadores_geneticos.py`, `rutas/busqueda_local.py`)

Es nuestro algoritmo. Cada solución es una **permutación** de los sectores (un recorrido gigante, sin separar camiones) y la evolución funciona así:

1. **Población inicial:** mitad de recorridos al azar y mitad de recorridos tipo vecino más cercano aleatorizado, para partir de soluciones razonables sin perder variedad.
2. **Selección:** torneo de 3 individuos.
3. **Cruce:** **OX** o **PMX** (los dos únicos, a elección), con probabilidad 0,90.
4. **Mutación:** por **intercambio** o por **inversión** (las dos únicas, a elección), con probabilidad 0,30.
5. **Decodificación con Split** (`rutas/split.py`): programación dinámica que corta el recorrido en a lo más K rutas, una por camión, respetando la capacidad y de la forma más barata posible.
6. **Búsqueda local:** cada hijo prueba reubicar un sector, intercambiar dos, 2-opt y 2-opt\* entre sectores cercanos, y recorrer rutas al revés. Acepta todo cambio que mejora, y las rutas mejoradas vuelven a ser el cromosoma del hijo.
7. **Control de diversidad:** se juntan padres e hijos, se eliminan clones y se conservan los mejores según un puntaje que combina calidad (fitness) y diversidad (qué tan distintas son sus rutas). Si la búsqueda se estanca, se renueva la peor mitad de la población.

Trata la **capacidad como restricción estricta**: la penalización de sobrecarga es suave, y sin esta regla la búsqueda local aprovechaba ese resquicio.

**Se detiene por generaciones, nunca por tiempo:** al llegar a 200 generaciones o tras 40 generaciones sin mejora. Por eso el resultado depende solo de la semilla.

Sin la búsqueda local sería un algoritmo genético clásico (permutación, Split, cruce y mutación), que con unos 40 sectores por día rinde peor: el espacio de órdenes posibles es enorme y cruce y mutación mueven sectores al azar. La búsqueda local encuentra de forma dirigida las mejoras que el azar tardaría muchas generaciones en hallar (ver «¿De dónde viene la mejora?» en el README).

### Vecino más cercano (`rutas/baselines.py`)

Cada camión va al sector pendiente más próximo que todavía le cabe. Es la referencia simple.

### OR-Tools (`rutas/baselines.py`)

Solución inicial `PATH_CHEAPEST_ARC` y búsqueda `GUIDED_LOCAL_SEARCH`, minimizando solo la distancia. Se detiene al encontrar 300 soluciones (no por tiempo): entrega el mismo resultado en cualquier computador. El tiempo máximo (60 s) es solo un tope de seguridad.

Los tres usan las mismas matrices de distancia y tiempo y se evalúan con la misma función (`rutas/problema.py`).

## 4. Reproducibilidad

* **Datos:** los 120 sectores están en `data/sectores.csv` y la red vial en `data/chillan_drive.graphml`. No se sortea nada al ejecutar.
* **Algoritmo genético:** usa un generador aleatorio propio de la semilla (`azar_propio` en `rutas/operadores_geneticos.py`). DEAP usa el generador global de Python; sin este aislamiento, un hilo del servidor de la interfaz podía consumir números en medio de una corrida y cambiar el resultado. Una prueba automática lo comprueba.
* **OR-Tools:** se detiene por cantidad de soluciones, no por segundos.
* **Vecino más cercano:** no tiene azar.
* Lo único que cambia de un computador a otro son los segundos de ejecución.

## 5. Calendario semanal (`rutas/calendario.py`)

Con los días de recolección que se elijan (por defecto lunes a sábado), cada sector recibe un patrón de días espaciados y se escoge el que deja la **carga diaria más pareja**, empezando por los sectores más pesados.

Qué significa para la carga de cada día:

* **Entre los días de una misma jornada casi no hay variación.** Con lunes a sábado, cada día tiene entre 37 y 39 sectores y entre 38,3 y 38,6 toneladas (menos de 1 % de diferencia). El calendario los equilibra a propósito.
* **Lo que sí cambia la carga es cuántos días se trabaja.** La carga de la semana es fija (230,38 toneladas por semana); repartida en 5 días son unas 46 toneladas y 44 a 48 sectores por día, en 6 días unas 38,4 y 37 a 39 sectores, y en 7 días unas 33 y 31 a 34 sectores. Menos días de recolección significan más sectores y más camiones cada día; más días, menos.
* Un sector con 3 visitas por semana necesita al menos 3 días de recolección.

## 6. Memoria y tope de sectores del método exacto (`rutas/exacto.py`)

El método exacto calcula el óptimo demostrado de un día pequeño. No forma parte del algoritmo genético; sirve para saber cuánto falta para lo mejor posible.

1. Para cada grupo de sectores que cabe en un camión calcula el mejor orden (programación dinámica de Held-Karp).
2. Elige a lo más K grupos que cubran cada sector una vez: primero una relajación lineal con generación de columnas y después programación entera (HiGHS).

La memoria **no depende de la cantidad de sectores sino de cuántos grupos caben en un camión**. Un día de 25 sectores con camiones de 9.000 kg tiene millones de grupos (2,4 millones usan unos 0,9 GB), mientras que 60 sectores con camiones que solo cargan uno a la vez tienen 60. Por eso hay dos barreras:

* **Tope de sectores: `MAX_SECTORES = 60`.** Es el máximo que cabe en una máscara de 64 bits. Antes era 26 porque el método usaba tablas de tamaño 2^n; ahora se indexa con búsquedas ordenadas y esas tablas ya no existen.
* **Protección real de memoria.** Antes de reservar nada se cuentan los grupos factibles y se comparan con un presupuesto de **2 GB** (`MEMORIA_MAX_GB`). Cada grupo ocupa unos `40 + 4 × n` bytes (140 con 25 sectores y 280 con 60), así que con 25 sectores caben unos 14 millones de grupos y con 60 unos 7 millones. Si se supera, lanza un `ValueError` que dice cuántos GB harían falta.

Los costos del DP se guardan en **precisión simple (`float32`)**: ocupan la mitad de memoria que en `float64`. El error es del orden de 1e-5 y `TOLERANCIA = 1e-3` lo cubre; las pruebas comparan el resultado con fuerza bruta.

Un día completo de los 120 sectores (39 sectores y camiones de 9.000 kg) tiene demasiados grupos para el exacto, así que los óptimos demostrados se calculan con los primeros 25 sectores.

## 7. Mapa y colores

Cada camión se dibuja de un color (10 colores). Si hay más camiones que colores, estos se repiten con otro tipo de línea (continua, segmentada, punteada, trazo y punto): 10 × 4 = 40 combinaciones, que es el máximo de camiones de la interfaz. Los sectores que ese día no se visitan quedan en gris, para ver los 120 puntos.

## 8. Preguntas frecuentes

**¿Los resultados son iguales en cualquier computador?** Sí, salvo los segundos de ejecución (ver sección 4).

**¿El algoritmo genético usa OR-Tools por dentro?** No. OR-Tools solo se usa como referencia.

**¿Por qué el algoritmo genético puede ganarle a OR-Tools?** OR-Tools minimiza solo la distancia y no modela que el consumo depende de la carga; el algoritmo genético optimiza el fitness completo, incluido el orden en que se recorre cada ruta.
