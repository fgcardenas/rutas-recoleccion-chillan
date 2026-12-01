# Cómo funciona

## 1. El problema

Cada día hay un conjunto de sectores que deben visitarse. Todos los camiones salen del depósito, recogen sin superar su capacidad y regresan. Es un problema de ruteo de vehículos con capacidad (CVRP). Las distancias son por calles reales y pueden ser distintas de ida y de vuelta, porque hay calles de un solo sentido.

## 2. Función objetivo

```
fitness = 1 × km + 2 × litros + 5 × horas + penalizaciones
litros  = km × 0,45 × (1 + 0,30 × carga / capacidad)     (tramo por tramo)
horas   = tiempo de viaje + 8 minutos por sector
```

Penalizaciones: 1.000 por unidad de sobrecarga relativa, por sector omitido, duplicado o inválido y por cada camión sobre la flota.

Los pesos (1, 2 y 5), el consumo con el camión vacío (0,45 L/km) y el aumento a plena carga (0,30) son parámetros de `crear_problema`: en la interfaz se cambian en el panel *Avanzado*. Con otros valores, los resultados dejan de ser comparables con los publicados.

Como el consumo depende de la carga que lleva el camión, **el sentido en que se recorre una ruta cambia el resultado**: conviene dejar los sectores pesados para el final. Un método que solo minimiza kilómetros no ve esa diferencia.

## 3. AG base (`rutas/ag.py`)

1. **Cromosoma:** permutación de los sectores (un recorrido gigante, sin separar camiones).
2. **Split** (`rutas/split.py`): programación dinámica que corta ese recorrido en a lo más K rutas de la forma más barata posible.
3. **Evolución:** torneo de 3, cruce OX o PMX (0,85), mutación por intercambio o inversión (0,20) y elitismo.
4. Población 150, 200 generaciones.

Su límite: cruce y mutación mueven sectores al azar. Encontrar la mejora exacta entre miles de órdenes posibles toma muchas generaciones y a menudo no ocurre.

## 4. AG híbrido (`rutas/hibrido.py` y `rutas/busqueda_local.py`)

Sigue siendo un algoritmo genético con la misma representación, el mismo Split y los mismos operadores. Agrega cuatro cosas:

| Pieza | Qué hace | Por qué ayuda |
| --- | --- | --- |
| Población inicial mixta | Mitad al azar, mitad vecino más cercano aleatorizado | Parte de soluciones razonables sin perder variedad |
| Búsqueda local | Cada hijo prueba reubicar, intercambiar, 2-opt y 2-opt* entre sectores cercanos, y recorrer rutas al revés. Acepta todo cambio que mejore | Encuentra de forma dirigida las mejoras que el azar tarda en hallar |
| Reescritura del cromosoma | Las rutas mejoradas vuelven a ser una permutación | Los hijos heredan lo aprendido |
| Control de diversidad | Elimina clones y premia soluciones distintas; si se estanca, renueva la peor mitad | Evita que toda la población quede igual |

Además trata la **capacidad como restricción estricta**. La penalización del enunciado es suave: en pruebas con instancias clásicas, pasarse unas pocas unidades "convenía" y la búsqueda local aprovechaba ese resquicio. Para una solución factible, el costo interno es idéntico al fitness oficial.

Se detiene tras 40 generaciones sin mejora, 200 generaciones o 10 segundos.

La variante **solo distancia** usa el mismo algoritmo con pesos (1, 0, 0). Sirve para compararse con OR-Tools en su propio objetivo.

## 5. Referencias

* **Vecino más cercano:** cada camión va al sector pendiente más próximo que todavía le cabe.
* **OR-Tools (distancia):** solución inicial `PATH_CHEAPEST_ARC` y `GUIDED_LOCAL_SEARCH`, 10 s. Es la referencia de los avances.
* **OR-Tools (ponderado):** referencia más exigente. Minimiza `(1 + 2 × 0,45) × km + 5 × horas` y elige el mejor sentido de cada ruta. No modela el consumo que depende de la carga.

## 6. Óptimo exacto (`rutas/exacto.py`)

Sirve para saber cuánto falta para la mejor solución posible; no forma parte del algoritmo genético.

1. Para cada grupo de sectores que cabe en un camión calcula el mejor orden (programación dinámica de Held-Karp). El lunes son 2,37 millones de grupos.
2. Elige a lo más K grupos que cubran cada sector una vez: primero una relajación lineal con generación de columnas y después programación entera (HiGHS) sobre las rutas que todavía podrían mejorar la solución.

Si el solver termina, el valor es el **óptimo demostrado**. La memoria crece exponencialmente, así que solo se usa hasta 26 sectores.

La memoria depende de cuántos grupos caben en un camión, que crece con la capacidad: con 9.000 kg el lunes tiene 2,37 millones de grupos (unos 0,9 GB de RAM pico medidos); con 12.000 kg, 11 millones (unos 2,1 GB). Por eso `resolver_exacto` cuenta los grupos antes de reservar memoria y lanza un `ValueError` si superan `max_grupos` (12 millones por defecto, ajustable).

## 7. Calendario semanal (`rutas/calendario.py`)

Cada sector se visita 1, 2 o 3 veces por semana.

* **Calendario de los avances:** 1 visita = lunes; 2 = lunes y jueves; 3 = lunes, miércoles y viernes. Martes, sábado y domingo quedan sin recolección.
* **Calendario balanceado:** con los días laborales que se elijan (por defecto lunes a sábado), cada sector recibe un patrón de días espaciados y se escoge el que deja la carga diaria más pareja, empezando por los sectores más pesados.

## 8. Preguntas frecuentes

**¿Por qué el híbrido usa menos población?** Cada individuo se mejora con búsqueda local, que cuesta mucho más que evaluar. Pocos individuos bien trabajados y distintos entre sí rinden más.

**¿El AG usa OR-Tools por dentro?** No. OR-Tools solo se usa como referencia.

**¿Qué pasa si sube la mutación?** Ver `resultados/parametros_resumen.csv`.

**¿Por qué no se le puede "ganar" a OR-Tools en distancia el lunes?** Porque OR-Tools ya encuentra la distancia mínima demostrada (44,707 km). Solo se puede empatar.

**¿Los resultados son iguales en cualquier computador?** El AG base sí (depende de la semilla). El híbrido y OR-Tools tienen límite de tiempo: en problemas pequeños convergen mucho antes, pero en los grandes un computador más lento puede obtener valores algo distintos.
