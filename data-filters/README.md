file:///c%3A/Users/RubenR/OneDrive/Escritorio/calibration-filtering-Korea-project/data-filters/README.md {"mtime":1795702751864,"ctime":1795699514059,"size":18541,"etag":"3h2piio41j93","orphaned":false,"typeId":""}
# Desarrollo y evaluación de un método de filtrado de datos de humedad de suelo basado en Hampel

El objetivo de este trabajo es desarrollar y evaluar un método de filtrado orientado principalmente a los equipos Mirae, los cuales presentan lecturas anómalas de humedad de suelo caracterizadas por caídas bruscas y momentáneas. No obstante, el método también puede aplicarse a equipos Geotrace y a otros sensores que presenten comportamientos similares.

El método busca descartar estas lecturas erráticas sin alterar el comportamiento natural de la humedad del suelo, preservando especialmente los incrementos bruscos asociados a eventos de riego o precipitación.

Para evaluar el método propuesto, se utilizaron datos reales de las estaciones Mirae Chile3 y Chile7 y de un equipo Geotrace SGD-066136. Se desarrolló el script filtrar_v01.py, que permite aplicar los criterios de filtrado y comparar los resultados obtenidos con los datos originales.

Este documento está dirigido al equipo encargado de implementar el método en el procesamiento de los datos recibidos en tiempo real a través de la API. Su alcance se centra en explicar los criterios de filtrado, su funcionamiento y los resultados obtenidos, sin abordar los mecanismos de acceso a los datos.

## 1. Problemática y método propuesto

Los datos de humedad de suelo de las estaciones Mirae presentan ruido en forma de caídas bruscas y aleatorias. Por ejemplo, una serie que se mantiene alrededor del 20 % puede registrar repentinamente un valor de 2 % y luego volver a su nivel anterior. Estas lecturas dificultan la implemetación del modelo que se esta desarrolando.

Para abordar este problema se propone una **adaptación del filtro de Hampel**, orientada específicamente a detectar caídas anómalas. El método compara cada nueva medición con las últimas siete lecturas aceptadas, calculando una referencia y una tolerancia a partir de ellas. Si la caída supera la tolerancia establecida, la lectura se descarta. Los aumentos de humedad dentro del rango permitido se conservan, ya que pueden corresponder a eventos de riego o lluvia.

El filtro utiliza únicamente información anterior a la lectura que se está evaluando, lo que permite su aplicación en tiempo real. Sin embargo, para inicializar el método, se requiere contar con al menos siete lecturas consecutivas válidas, que servirán como referencia para evaluar las lecturas posteriores.

Los valores rechazados no se incorporan al historial, evitando que varias lecturas erróneas consecutivas modifiquen la referencia. Las lecturas aceptadas mantienen su valor original y las rechazadas se consideran datos no válidos, sin reemplazarlas por cero ni interpolarlas.

El método se ha evaluado utilizando datos de humedad de suelo expresados en porcentaje, en una escala de 0 a 100, por lo que no deben existir valores fuera de este rango. Las tolerancias absolutas se expresan en puntos porcentuales; por ejemplo, una caída de 20 % a 19,5 % equivale a 0,5 puntos porcentuales. Si los datos de humedad de suelo se expresan en otra escala o unidad de medida, deberán convertirse previamente a porcentaje antes de aplicar el filtro.

## 2. Criterios de filtrado

La referencia se construye a partir de las últimas siete lecturas aceptadas (`VENTANA = 7`). Al comenzar, el método acepta las primeras siete mediciones que cumplen el control de rango para formar el historial. Una vez completada la ventana, cada nueva lectura aceptada reemplaza a la más antigua, mientras que las rechazadas no modifican el historial.

El nivel de referencia corresponde a la **mediana** (`m`) de las siete lecturas. Para estimar su variabilidad se utiliza la **desviación absoluta mediana (MAD)**, que corresponde a la mediana de las diferencias absolutas entre cada lectura del historial y su mediana:

$$
\mathrm{MAD}=\mathrm{mediana}\left(|h_i-m|\right)
$$

Donde $h_i$ representa cada lectura del historial. Una MAD pequeña indica que las mediciones están concentradas cerca de la mediana.

A partir de la mediana y la MAD se calculan tres límites de caída, expresados en puntos porcentuales, que se presentan en el Cuadro 1.

**Cuadro 1. Criterios utilizados para determinar la tolerancia de caída.**

| Criterio | Cálculo | Valor configurado | Descripción |
| --- | --- | --- | --- |
| Estadístico | `K × 1.4826 × MAD` | `K = 3.0` | Considera la variabilidad de las lecturas anteriores. |
| Relativo | `P × m` | `P = 0.5` | Considera una caída equivalente al 50 % de la mediana. |
| Absoluto | `A` | `A = 0.5` | Establece una tolerancia mínima de 0,5 puntos porcentuales. |

El límite efectivo `L` corresponde al mayor de los tres valores. Si `x` representa la nueva medición, la lectura se rechaza cuando se cumple la siguiente condición:

$$
L=\max\left(K\times1{,}4826\times\mathrm{MAD},\;P\times m,\;A\right)
$$

$$
m-x>L
$$

El factor 1,4826 permite obtener una estimación robusta de la desviación estándar bajo una referencia aproximadamente normal, sin asumir que las series analizadas hayan sido verificadas como normales.

Esto significa que **la caída debe superar los tres límites simultáneamente**. Si la caída es igual al límite, la lectura se acepta. 

Cuando la nueva medición es superior a la mediana, la diferencia es negativa y el filtro no la rechaza, siempre que cumpla con el control de rango. Este comportamiento es especialmente importante durante los eventos de riego o precipitación, en los que la humedad del suelo puede aumentar de forma brusca. De esta manera, el método permite conservar estos incrementos reales de humedad, evitando que sean interpretados erróneamente como ruido o lecturas anómalas.

Antes de aplicar Hampel, el método verifica que la medición sea numérica, finita y se encuentre entre 0 y 100 %, incluidos ambos extremos. Además, si transcurren más de 120 minutos entre dos registros consecutivos recibidos, se elimina el historial y se forma una nueva referencia con siete valores válidos. Este intervalo se mide entre registros recibidos, aunque hayan sido rechazados, y no entre lecturas aceptadas.

**Ejemplo 1. Evaluación de una nueva lectura.** Supongamos que las últimas siete mediciones aceptadas son `18, 19, 20, 20, 21, 22, 23`. La mediana es 20 y la MAD es 1, obtenida a partir de las diferencias absolutas `2, 1, 0, 0, 1, 2, 3`. Los límites estadístico, relativo y absoluto son 4,4478, 10 y 0,5, respectivamente. Por lo tanto, la caída máxima tolerada es de 10 puntos porcentuales.

**Cuadro 2. Ejemplos de evaluación independiente con mediana 20 y límite 10.**

| Nueva lectura (%) | Caída respecto de la mediana | Decisión | Motivo |
| ---: | ---: | --- | --- |
| 2 | 18 | Rechazar | Supera el límite. |
| 10 | 10 | Aceptar | Iguala el límite, pero no lo supera. |
| 15 | 5 | Aceptar | No supera los tres criterios. |
| 35 | −15 | Aceptar | Es un aumento dentro del rango. |
| 655,35 | — | Rechazar | Está fuera del rango permitido. |

**Ejemplo 2. Rechazos consecutivos y aumento de humedad.** Si el historial contiene siete lecturas iguales a 20 %, y luego llegan los valores `2, 1, 35, 35, 35, 35`, los dos primeros se rechazan sin modificar la referencia. El aumento a 35 % se acepta desde la primera lectura. Al incorporar el cuarto valor de 35 %, el historial queda como `20, 20, 20, 35, 35, 35, 35` y su mediana pasa a ser 35 %. Esto permite que el filtro se adapte a un nuevo nivel de humedad sin eliminar los aumentos bruscos dentro del rango permitido.

## 3. Evaluación del método con datos reales

Para evaluar el método propuesto se utilizó el script de prueba con cuatro series de humedad de suelo, correspondientes a las estaciones Mirae Chile3 y Chile7 (entre el 17 de agosto y el 24 de noviembre de 2026) y a los dos sensores Geotrace SGD-066136 (entre el 4 de agosto y el 25 de noviembre de 2026). Los resultados documentados coinciden fila por fila con los CSV filtrados originales. Las fechas se mantienen sin conversiones de zona horaria.

**Cuadro 3. Resumen de los resultados del filtrado.**

| Serie | Registros | Aceptados | Fuera de rango o inválidos | Rechazados por Hampel | Total rechazado | Rechazo (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mirae Chile3 | 11.586 | 11.237 | 0 | 349 | 349 | 3,01 |
| Mirae Chile7 | 12.846 | 12.472 | 0 | 374 | 374 | 2,91 |
| Geotrace, sensor 1 | 7.379 | 646 | 6.733 | 0 | 6.733 | 91,25 |
| Geotrace, sensor 2 | 7.379 | 6.794 | 566 | 19 | 585 | 7,93 |

Las siguientes figuras muestran los datos originales en el panel superior y los filtrados en el inferior. Los paneles comparten el eje temporal, pero utilizan escalas verticales independientes, especialmente relevantes en Geotrace debido a los valores de 655,35 %.

**Mirae Chile3.** Se descartaron 349 lecturas (3,01 %), todas mediante el criterio de Hampel. Se observa la eliminación de numerosas caídas hacia valores cercanos a cero, manteniendo la evolución general de la humedad. El 19 de octubre se rechazaron 35 lecturas consecutivas y se conservó el aumento a 60,10 % registrado a las 16:10:52.

![Mirae Chile3: datos originales arriba y filtrados abajo](chile3_mirae_filt1795656826.png)

*Figura 1. Comparación de los datos originales y filtrados de Mirae Chile3.*

Datos: [original](chile3_mirae.csv) · [filtrado](chile3_mirae_filt1795656826.csv).

**Mirae Chile7.** Se descartaron 374 lecturas (2,91 %), todas por Hampel. El 19 de octubre se rechazaron 39 lecturas consecutivas y se conservó el aumento a 52,80 % de las 16:17:42. Algunos valores muy bajos, incluido el cero, permanecen en la serie porque no superan los límites de caída establecidos.

![Mirae Chile7: datos originales arriba y filtrados abajo](chile7_mirae_filt1795655984.png)

*Figura 2. Comparación de los datos originales y filtrados de Mirae Chile7.*

Datos: [original](chile7_mirae.csv) · [filtrado](chile7_mirae_filt1795655984.csv).

**Geotrace SGD-066136, sensor 1.** Se descartaron 6.733 lecturas (91,25 %), todas correspondientes al valor 655,35, fuera del rango de humedad permitido. Desde el 19 de agosto a las 09:20:42 hasta el final del archivo se registraron 6.389 rechazos consecutivos. El filtro conserva las 646 mediciones aceptadas, pero no recupera los datos perdidos ni determina la causa del valor erróneo.

![Geotrace SGD-066136, sensor 1: datos originales y filtrados](SGD066136_s1_geotrace_filt1795656631.png)

*Figura 3. Comparación de los datos originales y filtrados del sensor 1 de Geotrace.*

Datos: [original](SGD066136_s1_geotrace.csv) · [filtrado](SGD066136_s1_geotrace_filt1795656631.csv).

**Geotrace SGD-066136, sensor 2.** Se descartaron 585 lecturas (7,93 %), de las cuales 566 corresponden al valor 655,35 y 19 a caídas detectadas por Hampel. El aumento del 19 de octubre se conserva, incluyendo las mediciones de 34,21 % a las 16:03:20 y 39,65 % a las 16:30:00.

![Geotrace SGD-066136, sensor 2: datos originales y filtrados](SGD066136_s2_geotrace_filt1795656682.png)

*Figura 4. Comparación de los datos originales y filtrados del sensor 2 de Geotrace.*

Datos: [original](SGD066136_s2_geotrace.csv) · [filtrado](SGD066136_s2_geotrace_filt1795656682.csv).


## 4. Parámetros y sensibilidad del filtro

La sensibilidad del método depende de los parámetros que controlan la tolerancia de caída, la construcción de la referencia y el rango admisible. El Cuadro 4 presenta los valores utilizados en la evaluación con datos reales.

**Cuadro 4. Parámetros de configuración del filtro.**

| Parámetro | Valor actual | Función |
| --- | ---: | --- |
| `VENTANA` | 7 | Cantidad de lecturas aceptadas utilizadas como referencia. |
| `K` | 3.0 | Multiplicador de la dispersión robusta. |
| `P` | 0.5 | Proporción de la mediana utilizada como límite relativo. |
| `A` | 0.5 | Tolerancia absoluta mínima, en puntos porcentuales. |
| `FACTOR_MAD` | 1.4826 | Factor de escala estadística de la MAD. |
| `REINICIO_MINUTOS` | 120 | Intervalo que debe superarse para reiniciar el historial. |
| `MINIMO` | 0.0 | Valor mínimo permitido. |
| `MAXIMO` | 100.0 | Valor máximo permitido. |

Reducir `K`, `P` o `A` disminuye la tolerancia correspondiente, pero solo cambia la decisión cuando se reduce el mayor de los tres límites. Por ejemplo, con una mediana de 20 y una MAD de 1, bajar `K` de 3 a 2 no modifica el límite efectivo de 10 puntos. En cambio, reducir `P` de 0,5 a 0,2 disminuye ese límite a 4,4478 puntos, mientras que aumentarlo a 0,7 eleva el límite a 14 puntos. Estos ejemplos ilustran el efecto de los parámetros, no representan configuraciones validadas para las series analizadas.

Una ventana más pequeña puede permitir una adaptación más rápida a cambios de humedad, mientras que una mayor conserva más historia. Su efecto depende de los datos, ya que cambia tanto la mediana como la MAD. Reducir el tiempo de reinicio permite borrar el historial ante pausas más cortas y aumenta las oportunidades de volver a la etapa inicial sin Hampel. Los límites `MINIMO` y `MAXIMO` controlan el rango admisible. La ventana debe ser un entero positivo, las tolerancias no negativas, el tiempo de reinicio positivo y el mínimo no superior al máximo.

## 5. Script de prueba y reproducción de resultados

El script `filtrar_v01.py` se desarrolló como herramienta de prueba para aplicar el método a series históricas, comparar los datos originales y filtrados y reproducir los resultados de esta evaluación. Está escrito en Python y utiliza las bibliotecas estándar para el procesamiento de datos. La única dependencia externa necesaria para generar los gráficos es Matplotlib. El código declara compatibilidad con Python 3.7 o superior; la combinación utilizada en la comprobación documentada fue Python 3.12.14 y Matplotlib 3.10.8. Para instalar Matplotlib, ejecutar:

```bash
python -m pip install matplotlib
```

Si se desea reproducir la misma versión de Matplotlib utilizada en la comprobación, se puede instalar con `python -m pip install matplotlib==3.10.8` en lugar del comando anterior.

Los parámetros del Cuadro 4 pueden modificarse al comienzo del script, en el bloque `CONFIGURACIÓN`. La versión actual no recibe estos ajustes como argumentos de ejecución ni valida sus combinaciones. El script tampoco convierte automáticamente valores de humedad expresados en una escala de 0 a 1.

El archivo CSV de entrada debe contener exactamente dos columnas separadas por punto y coma (`;`): `datetime` y `value`, en ese orden. También se admite el encabezado alternativo `datatime;value`. Las fechas deben estar en un formato ISO compatible, como `AAAA-MM-DD HH:MM:SS`, y los valores pueden utilizar punto o coma decimal. No se admiten columnas adicionales. El archivo se lee en UTF-8, con o sin BOM inicial.

```csv
datetime;value
2026-11-20 10:00:00;20.5
2026-11-20 10:10:00;20.4
2026-11-20 10:20:00;2.0
```

Este ejemplo muestra el formato de entrada. Como solo contiene tres registros, no alcanza a completar la ventana de siete lecturas para aplicar Hampel.

Para reproducir los resultados de la evaluación, abrir una terminal en la carpeta del programa e indicar el archivo que se desea procesar:

```bash
python filtrar_v01.py chile3_mirae.csv
```

El programa procesa un archivo por ejecución. Si se ejecuta sin argumentos, solicita el nombre del CSV. Admite rutas absolutas y busca las rutas relativas desde la carpeta del script. En sistemas que utilizan `python3`, debe emplearse ese comando tanto para instalar Matplotlib como para ejecutar el programa.

Cada ejecución genera un nuevo CSV y una imagen PNG en la carpeta del archivo de entrada. Los nombres incorporan el sufijo `_filt` seguido de un timestamp Unix correspondiente al momento de ejecución, por ejemplo `chile3_mirae_filt1795656826.csv` y `chile3_mirae_filt1795656826.png`.

El CSV de salida contiene las columnas `datetime`, `value` y `filtrado`. La primera conserva el texto original de la fecha, la segunda conserva todas las mediciones originales y la tercera contiene únicamente las lecturas aceptadas. Las mediciones descartadas mantienen su fila, con el campo `filtrado` vacío. Por ejemplo, después de completar el historial:

```csv
datetime;value;filtrado
2026-11-20 11:10:00;2;
2026-11-20 11:20:00;1;
2026-11-20 11:30:00;35;35
```

El programa ordena los registros cronológicamente, sin agregar filas en los períodos sin mediciones ni corregir las zonas horarias. En el gráfico, los valores rechazados interrumpen la curva filtrada y las pausas mayores de 120 minutos cortan ambas curvas; las pausas menores o iguales pueden quedar unidas visualmente. La terminal informa la cantidad de registros, aceptados y descartados. Los archivos no se sobrescriben si ya existe el mismo nombre de salida.

El siguiente diagrama resume la secuencia general del script de prueba, desde la lectura del CSV hasta la generación de los resultados. El historial comienza vacío en cada ejecución y solo se actualiza cuando se acepta una lectura.

```mermaid
flowchart TD
    A[Leer y ordenar el archivo CSV] --> B[Evaluar cada lectura]
    B --> C{¿Cumple los criterios del filtro?}
    C -->|Sí| D[Aceptar y actualizar el historial]
    C -->|No| E[Descartar la lectura]
    D --> F{¿Quedan lecturas?}
    E --> F
    F -->|Sí| B
    F -->|No| G[Generar CSV y gráfico comparativo]
```

*Figura 6. Secuencia general del script de prueba del método de filtrado.*

Si el encabezado o una fecha son inválidos, el programa detiene el procesamiento. En cambio, una medición no numérica se conserva en `value` y se rechaza en `filtrado`. El CSV se escribe antes de generar el gráfico, por lo que puede existir un resultado válido aunque falle la creación del PNG por falta de Matplotlib. Los enlaces a las figuras son relativos a este README: las imágenes deben mantenerse en el mismo directorio para que se visualicen en GitHub.

## 6. Posibles limitaciones del método y consideraciones futuras

Durante el desarrollo del método se identificaron algunas situaciones que podrían afectar el funcionamiento del filtro. Si bien estos problemas no se han observado como fallas del método en los datos analizados en el laboratorio, es importante tenerlos presentes para identificar posibles dificultades durante su aplicación en tiempo real.

**1. Inicialización con lecturas erróneas**

Las primeras siete lecturas dentro del rango permitido se aceptan sin aplicar Hampel. Si varias de estas lecturas son erróneas, podrían generar una referencia inicial incorrecta. Una posible solución sería utilizar datos históricos confiables o incorporar un criterio adicional de validación durante la inicialización.

**2. Rechazo indefinido ante una disminución real de humedad**

Si se produce una disminución brusca y permanente de la humedad del suelo, el filtro podría continuar rechazando las nuevas lecturas sin actualizar su referencia. Una posible solución sería incorporar un mecanismo que permita identificar cambios persistentes en las mediciones y restablecer la referencia cuando se compruebe que corresponden a un cambio real.

**3. Aceptación de aumentos erróneos de humedad**

El método conserva los aumentos de humedad para no eliminar eventos de riego o precipitación. Sin embargo, también podría aceptar incrementos erróneos generados por el sensor. Si este problema se presenta, se podría incorporar un criterio adicional que permita identificar estos errores sin afectar los aumentos reales de humedad.

**4. Referencia desactualizada por rechazos consecutivos**

Cuando se producen rechazos durante períodos prolongados, las últimas siete lecturas aceptadas podrían dejar de representar las condiciones actuales del suelo. Una posible solución sería controlar el tiempo transcurrido desde la última lectura aceptada y establecer un mecanismo de revisión de la referencia, evitando reinicios automáticos que puedan incorporar lecturas erróneas.

**5. Vulnerabilidad después de una interrupción**

Después de una interrupción superior a 120 minutos, el filtro elimina su historial y vuelve a aceptar las primeras siete lecturas dentro del rango permitido. Durante este período podrían incorporarse mediciones erróneas. Una posible solución sería aplicar un criterio adicional de validación durante la reconstrucción de la referencia.

Las soluciones planteadas no han sido implementadas en el programa de Python ni evaluadas experimentalmente. Se presentan como consideraciones para futuras mejoras del método, en caso de que durante su aplicación en tiempo real se detecten problemas asociados a alguna de estas situaciones.
