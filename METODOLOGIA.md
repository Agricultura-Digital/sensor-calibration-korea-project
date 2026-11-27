# Metodología de calibración y validación de sensores de humedad de suelo

Este documento complementa el [README principal](README.md), donde se presentan las ecuaciones finales, sus resultados, las figuras comparativas de cada equipo y el procedimiento de aplicación en la API. Aquí se desarrolla el procesamiento de las mediciones, la elección de los modelos, los indicadores de error y concordancia, la evaluación temporal y la verificación numérica.

## 1. Datos de origen y preparación de las mediciones

El ensayo utiliza TEROS10 conectado al CR1000X como referencia relativa de humedad de suelo. Se analizaron dos equipos Mirae (Chile3 y Chile7), dos KNCO (KSS25A0004 y KSS25A0007) y una serie Geotrace (SGD-066136 S2). Las mediciones se realizaron en condiciones comparables de suelo, profundidad y riego, según los antecedentes del montaje; las fotografías están en el [README](README.md#montaje). Los identificadores no permiten confirmar el modelo físico de las sondas de los otros proveedores. No se incluyó TEROS11 ni Geotrace S1 en este ajuste.

Se utilizaron los seis CSV de [originales/](originales/), que contienen `datetime`, `value` y `filtrado`. El método de calibración trabaja únicamente con la columna `filtrado` de cada serie, incluida la referencia. El [procedimiento de filtrado](data-filters/README.md) es independiente de la calibración: esta etapa no vuelve a ejecutar el filtro ni multiplica por 100 las lecturas ya expresadas en porcentaje volumétrico (% v/v). Se conservan los vacíos, las fechas y las columnas originales.

**Cuadro 1. Recuento de registros originales, lecturas filtradas válidas, rechazos del filtro y fechas duplicadas por serie.**

| Serie | Filas originales | Filtradas válidas | Rechazadas | Duplicados de fecha |
| --- | --- | --- | --- | --- |
| CR1000X–TEROS10 | 13.261 | 13.217 | 44 | 0 |
| Mirae Chile3 | 11.586 | 11.237 | 349 | 0 |
| Mirae Chile7 | 12.846 | 12.472 | 374 | 0 |
| KNCO KSS25A0004 | 6.444 | 6.400 | 44 | 0 |
| KNCO KSS25A0007 | 8.004 | 7.899 | 2 | 0 |
| Geotrace SGD-066136 S2 | 7.379 | 6.794 | 585 | 30 |

Como muestra el Cuadro 1, KSS25A0007 tiene además 103 registros sin valor original. Los 30 duplicados de Geotrace son idénticos y se conservan en las salidas, pero se cuentan una sola vez al formar las parejas. Los archivos originales permanecen sin cambios y sus huellas SHA-256 están registradas en [resultados.json](resultados.json).

### Emparejamiento temporal

Para comparar las mediciones, cada lectura del equipo estudiado se asocia con el registro real del TEROS10 más cercano en el tiempo, con una tolerancia de ±5 minutos. Si la lectura de referencia más cercana no tiene un valor filtrado válido, se descarta esa pareja; no se busca una referencia más lejana para sustituirla. Se conserva una sola pareja por equipo y fecha de referencia, seleccionando la de menor desfase absoluto (en empate, la fecha del sensor anterior). No se interpolan valores, no se rellenan lagunas y no se modifican los horarios. Las fechas se interpretan tal como figuran en los CSV, sin incorporar una zona horaria adicional.

El resultado es un conjunto de 41.799 pares válidos. El Cuadro 2 resume cuántos corresponden a cada equipo y cómo se distribuyen entre los períodos del análisis.

**Cuadro 2. Parejas válidas por equipo y etapa temporal.**

| Equipo | Ajuste | Separación | Prueba | Total |
| --- | --- | --- | --- | --- |
| Mirae Chile3 | 7.736 | 115 | 2.575 | 10.426 |
| Mirae Chile7 | 8.589 | 127 | 2.842 | 11.558 |
| KNCO KSS25A0004 | 3.610 | 144 | 2.602 | 6.356 |
| KNCO KSS25A0007 | 5.227 | 143 | 2.416 | 7.786 |
| Geotrace SGD-066136 S2 | 4.198 | 62 | 1.413 | 5.673 |


## 2. Obtención y selección de una ecuación por proveedor

Se define $x$ como la lectura filtrada del equipo y $y$ como la lectura de referencia de TEROS10 en la pareja temporal correspondiente. La ecuación de calibración estima $\hat{y}=f(x)$. El objetivo no es reconstruir la humedad absoluta por gravimetría, sino reducir las diferencias respecto de TEROS10.

Las series de cada proveedor se ajustan conjuntamente. Como no todos los equipos tienen el mismo número de parejas, se asigna el mismo peso total a cada equipo, evitando que la serie más larga domine la ecuación. Para un proveedor con $S$ equipos y $n_s$ pares por equipo, el criterio de mínimos cuadrados ponderados es:

$$
L=\frac{1}{S}\sum_{s=1}^{S}\frac{1}{n_s}\sum_{i=1}^{n_s}[f(x_{s,i})-y_{s,i}]^2
$$

La raíz cuadrada de esta pérdida representa el RMSE conjunto con el mismo peso por equipo. Se compararon cinco formas: factor multiplicativo ($bx$), desplazamiento ($a+x$), recta ($a+bx$), cuadrática ($a+bx+cx^2$) y cúbica ($a+bx+cx^2+dx^3$). Las funciones de mayor grado pueden representar relaciones más complejas, pero también adaptarse excesivamente a las condiciones particulares del ensayo.

### Separación temporal y validación cruzada

Los datos hasta el 31 de octubre de 2026 se utilizan para el ajuste inicial y la selección del modelo. El 1 de noviembre se deja como período de separación; no se utiliza para seleccionar ni evaluar la ecuación. Desde el 2 de noviembre hasta el fin de cada serie se realiza la prueba temporal. Solo después se reajusta el modelo elegido utilizando todos los pares válidos, incluido el día de separación y el período de prueba, para generar las ecuaciones finales y las figuras descriptivas.

La validación cruzada (CV) del período inicial retira simultáneamente para todos los equipos del proveedor bloques de tres días, con una exclusión de 12 horas a ambos lados del intervalo de fechas observado en el bloque de validación. Se repite el procedimiento con tres desplazamientos de inicio (0, 1 y 2 días). Así se reduce la dependencia de una sola división temporal y se limita la influencia de lecturas muy próximas a las retiradas. El RMSE de CV combina los errores cuadrados de las tres fases, con igual peso por equipo.

Se consideran admisibles las curvas estrictamente crecientes y con estimaciones entre 0 y 100 % v/v dentro del rango de ajuste de cada división. Entre los modelos admisibles que estén a no más del 5 % del menor RMSE de CV, se selecciona el de menor número de parámetros; en igualdad de complejidad, el de menor RMSE. Se registran los valores de validación fuera del rango de su ajuste y se incluyen en las métricas de validación, en vez de descartarlos para mejorar artificialmente el resultado. En la aplicación operativa no se extrapola.

Para recomendar una curva, se exige que mejore el RMSE conjunto de CV respecto de las lecturas sin calibrar, que reduzca el RMSE de prueba de cada equipo y que el límite inferior del intervalo aproximado de reducción sea positivo. También debe ser admisible el reajuste final. De este modo, elegir la mejor forma candidata no significa necesariamente que la corrección deba utilizarse.

**Cuadro 3. Comparación de los cinco modelos candidatos por proveedor, con RMSE conjunto en p.p. para cada etapa.**

| Proveedor | Modelo | Elegido | RMSE CV | RMSE prueba | RMSE reajuste total |
| --- | --- | --- | --- | --- | --- |
| Mirae | factor | No | 4,309 | 4,372 | 3,742 |
| Mirae | desplazamiento | No | 5,423 | 10,896 | 6,620 |
| Mirae | lineal | Sí | 1,752 | 3,384 | 1,899 |
| Mirae | cuadratica | No | 2,632 | 3,387 | 1,859 |
| Mirae | cubica | No | 2,443 | 2,942 | 1,701 |
| KNCO | factor | No | 2,748 | 2,120 | 2,295 |
| KNCO | desplazamiento | Sí | 2,012 | 2,131 | 2,002 |
| KNCO | lineal | No | 2,189 | 2,063 | 1,955 |
| KNCO | cuadratica | No | 3,520 | 2,088 | 1,952 |
| KNCO | cubica | No | 3,247 | 1,843 | 1,787 |
| Geotrace | factor | No | 1,318 | 3,508 | 1,920 |
| Geotrace | desplazamiento | Sí | 1,292 | 3,850 | 2,080 |
| Geotrace | lineal | No | 1,346 | 3,482 | 1,900 |
| Geotrace | cuadratica | No | 1,842 | 3,037 | 1,589 |
| Geotrace | cubica | No | 1,806 | 3,160 | 1,583 |

El Cuadro 3 muestra que la forma cúbica puede presentar un RMSE menor en noviembre o en el reajuste total, pero la elección se realiza con la CV inicial, no con la prueba temporal. Por eso se seleccionó una recta para Mirae y un desplazamiento para KNCO y Geotrace. En Geotrace, aun cuando el desplazamiento es el modelo elegido, su RMSE de CV (1,292 p.p.) supera al de la lectura filtrada sin calibrar (1,232 p.p.), y tampoco mejora la prueba temporal. Para Mirae, el RMSE de CV disminuye de 5,199 a 1,752 p.p.; para KNCO, de 3,612 a 2,012 p.p.

Para la prueba temporal se utilizaron las siguientes ecuaciones, estimadas con datos hasta octubre: Mirae, $\hat y=4.56133677518+0.591962555319x$; KNCO, $\hat y=x-3.04594220923$; y Geotrace, $\hat y=x+0.0836040971891$.

Estos son los coeficientes que generan los indicadores de prueba del README; son distintos de las ecuaciones finales. Los valores exactos de ambos ajustes están en [parametros_calibracion.json](parametros_calibracion.json).

<a id="indicadores"></a>

## 3. Indicadores de error, ajuste y concordancia

Para cada pareja se define $z_i$ como la lectura que se evalúa: $z_i=x_i$ antes de calibrar y $z_i=f(x_i)$ después de calibrar. El error o residuo es $e_i=z_i-y_i$, donde $y_i$ corresponde a TEROS10. Se calculan los indicadores sobre las mismas $n$ parejas antes y después. Una diferencia de 20 % a 22 % representa 2 puntos porcentuales (p.p.), no un error de 2 % relativo.

### RMSE y MAE

La raíz del error cuadrático medio (RMSE) y el error absoluto medio (MAE) describen la magnitud de las diferencias respecto de la referencia:

$$
RMSE=\sqrt{\frac{1}{n}\sum_{i=1}^{n}e_i^2},\qquad MAE=\frac{1}{n}\sum_{i=1}^{n}|e_i|
$$

Ambos se expresan en p.p.; el valor ideal es cero. El RMSE penaliza más los errores grandes y el MAE expresa la diferencia absoluta media, por lo que conviene interpretarlos juntos. La reducción porcentual del RMSE cuantifica la mejora respecto de la lectura filtrada sin calibrar:

$$
\text{Reducción RMSE}=100\left(1-\frac{RMSE_{después}}{RMSE_{antes}}\right)
$$

Una reducción positiva indica mejora; una negativa indica empeoramiento. Esta razón solo está definida si el RMSE inicial es mayor que cero.

### Sesgo, ubRMSE y percentil 95

El sesgo medio indica si el sensor tiende a sobreestimar (positivo) o subestimar (negativo) a TEROS10. Un sesgo cercano a cero no garantiza errores individuales pequeños, ya que las diferencias positivas y negativas pueden compensarse. El RMSE sin sesgo (ubRMSE) separa la dispersión residual del desplazamiento promedio:

$$
\bar e=\frac{1}{n}\sum_{i=1}^{n} e_i,\qquad ubRMSE=\sqrt{\frac{1}{n}\sum_{i=1}^{n}(e_i-\bar e)^2}
$$

Se cumple $RMSE^2=ubRMSE^2+\bar e^2$. Una corrección de desplazamiento constante cambia el sesgo, pero no cambia el ubRMSE. El percentil 95 del error absoluto (P95) indica la magnitud por debajo de la cual se sitúa aproximadamente el 95 % de los errores absolutos; permite estudiar las discrepancias grandes sin depender exclusivamente del error máximo.

### Correlación de Pearson, R² predictivo y concordancia de Lin

La correlación de Pearson ($r$) mide la asociación lineal entre las mediciones, con valores entre −1 y 1. Una correlación positiva alta indica que las lecturas varían en el mismo sentido, pero no garantiza que tengan los mismos valores.

$$
r=\frac{\sum_{i=1}^{n}(y_i-\bar y)(z_i-\bar z)}{\sqrt{\sum_{i=1}^{n}(y_i-\bar y)^2\sum_{i=1}^{n}(z_i-\bar z)^2}}
$$

El coeficiente R² predictivo utilizado en el programa compara la suma de errores cuadrados con la variabilidad de TEROS10 respecto de su media:

$$
R^2=1-\frac{\sum_{i=1}^{n}(z_i-y_i)^2}{\sum_{i=1}^{n}(y_i-\bar y)^2}
$$

Un R² de 1 corresponde a coincidencia perfecta; 0 indica que el error cuadrático equivale al de usar la media de la referencia como predicción constante. Puede ser negativo cuando el error es mayor. No equivale necesariamente a $r^2$, y no está definido cuando la referencia es constante.

El coeficiente de concordancia de Lin (CCC) combina la asociación con la cercanía a la línea de igualdad, penalizando diferencias de medias y variabilidad. En la expresión siguiente, $\sigma_y^2$ y $\sigma_z^2$ son las varianzas calculadas con divisor $n$ y $\sigma_{yz}$ es la covarianza con el mismo divisor:

$$
CCC=\frac{2\sigma_{yz}}{\sigma_y^2+\sigma_z^2+(\bar y-\bar z)^2}
$$

Su valor ideal es 1. Para este estudio, el CCC y el R² predictivo complementan a RMSE y MAE, porque las correcciones afines de pendiente positiva preservan Pearson aun cuando cambian los errores. En consecuencia, no debe usarse únicamente la correlación para concluir que una calibración funciona.

## 4. Evaluación de los resultados y análisis de errores

Los Cuadros 4 y 5 presentan los indicadores de la prueba temporal antes y después de aplicar la ecuación estimada hasta octubre. Los resultados completos, con mayor precisión, se encuentran en [resumen_calibracion.csv](resumen_calibracion.csv) y [resultados.json](resultados.json).

**Cuadro 4. Magnitud, sesgo, dispersión y percentil 95 de los errores en prueba temporal (antes → después; p.p.).**

| Equipo | N | RMSE | MAE | Sesgo | ubRMSE | P95 |
| --- | --- | --- | --- | --- | --- | --- |
| Mirae Chile3 | 2.575 | 11,86 → 4,04 | 10,13 → 3,47 | 10,13 → 3,47 | 6,17 → 2,07 | 20,20 → 7,23 |
| Mirae Chile7 | 2.842 | 8,68 → 2,57 | 7,23 → 2,04 | 7,21 → 1,73 | 4,83 → 1,90 | 15,10 → 4,44 |
| KNCO KSS25A0004 | 2.602 | 5,01 → 2,35 | 4,74 → 1,79 | 4,74 → 1,69 | 1,63 → 1,63 | 6,98 → 3,94 |
| KNCO KSS25A0007 | 2.416 | 3,50 → 1,88 | 2,95 → 1,66 | 2,95 → -0,10 | 1,88 → 1,88 | 6,05 → 3,00 |
| Geotrace SGD-066136 S2 | 1.413 | 3,78 → 3,85 | 3,27 → 3,35 | 3,15 → 3,23 | 2,09 → 2,09 | 7,54 → 7,62 |


**Cuadro 5. Indicadores de asociación y concordancia en prueba temporal (antes → después) y reducción relativa del RMSE.**

| Equipo | Pearson r | R² predictivo | CCC | Reducción RMSE |
| --- | --- | --- | --- | --- |
| Mirae Chile3 | 0,9621 → 0,9621 | -1,709 → 0,686 | 0,557 → 0,866 | 66,0 % |
| Mirae Chile7 | 0,9653 → 0,9653 | -0,445 → 0,873 | 0,679 → 0,934 | 70,4 % |
| KNCO KSS25A0004 | 0,9774 → 0,9774 | 0,571 → 0,905 | 0,821 → 0,954 | 53,1 % |
| KNCO KSS25A0007 | 0,9771 → 0,9771 | 0,814 → 0,946 | 0,918 → 0,975 | 46,1 % |
| Geotrace SGD-066136 S2 | 0,9813 → 0,9813 | 0,721 → 0,711 | 0,843 → 0,838 | -1,9 % |

En Mirae, la corrección reduce tanto la dispersión residual como el sesgo. Chile3 conserva una sobreestimación media de 3,47 p.p. y Chile7 de 1,73 p.p. en la prueba temporal. En KNCO, el desplazamiento reduce principalmente el sesgo, manteniendo el ubRMSE; el sesgo de KSS25A0007 queda cerca de cero. En Geotrace, el desplazamiento ensayado incrementa ligeramente el error medio y reduce la concordancia, aunque su correlación con TEROS10 es alta.

![Figura 1. RMSE antes y después de la corrección por equipo en la prueba temporal, usando los coeficientes estimados hasta octubre.](graficos/resumen_validacion.png)

*Figura 1. RMSE antes y después de la corrección por equipo en la prueba temporal, usando los coeficientes estimados hasta octubre.*

La Figura 1 sintetiza la reducción del error en Mirae y KNCO y el pequeño empeoramiento en Geotrace. Las cinco figuras comparativas del [README, sección 3](README.md#comparaciones) contienen un panel inferior de residuos a lo largo del tiempo: los puntos naranjas corresponden al error de la lectura filtrada sin calibrar y los verdes al error de la lectura corregida. Los residuos positivos indican sobreestimación y los negativos subestimación; su concentración alrededor de cero refleja mayor cercanía a TEROS10. Esos paneles utilizan el reajuste final de todo el historial, por lo que no son una evaluación independiente. Se mantienen integrados en sus figuras originales para preservar la comparación temporal completa.

### Incertidumbre de los errores y comparación en horarios comunes

Para considerar la dependencia temporal de los datos, se utiliza un bootstrap de bloques circulares de tres días de calendario, con 1.000 réplicas por equipo. En cada réplica se recalculan el RMSE corregido y su reducción relativa usando las mismas parejas para ambas lecturas. Los percentiles 2,5 y 97,5 de las réplicas proporcionan intervalos aproximados del 95 %. Estos intervalos están condicionados al modelo y a los coeficientes fijados; no incorporan la incertidumbre absoluta de TEROS10 ni la de la selección del modelo.

**Cuadro 6. Intervalos aproximados del 95 % para el RMSE corregido y su reducción relativa en la prueba temporal.**

| Equipo | RMSE (p.p.) | IC RMSE (p.p.) | IC reducción (%) |
| --- | --- | --- | --- |
| Mirae Chile3 | 4,04 | 3,11 a 4,77 | 57,7 a 71,5 |
| Mirae Chile7 | 2,57 | 1,88 a 3,06 | 59,0 a 76,2 |
| KNCO KSS25A0004 | 2,35 | 1,75 a 2,82 | 49,7 a 58,9 |
| KNCO KSS25A0007 | 1,88 | 1,53 a 2,16 | 17,7 a 59,3 |
| Geotrace SGD-066136 S2 | 3,85 | 2,57 a 5,11 | -3,2 a -1,4 |

Los intervalos de reducción son positivos para los cuatro equipos Mirae y KNCO, mientras que el de Geotrace es negativo. La comparación adicional de los cinco equipos sobre las 701 fechas de referencia comunes permite comprobar si la conclusión cambia al utilizar exactamente los mismos horarios.

En esos horarios comunes, el RMSE (antes → después, en p.p.) pasa de 11,59 a 3,93 para Mirae Chile3; de 8,46 a 2,55 para Chile7; de 4,84 a 2,16 para KNCO KSS25A0004; de 3,45 a 1,86 para KSS25A0007; y de 4,07 a 4,14 para Geotrace.

La conclusión de esta comparación coincide con la evaluación por equipo. Según la evidencia de auditoría, también se mantiene al restringir los desfases de las parejas de prueba a uno o dos minutos, sin recalibrar. Los detalles están en [sensibilidad_horaria.csv](verificacion/evidencia/sensibilidad_horaria.csv).

### Ecuaciones individuales frente a una ecuación común

Compartir una ecuación simplifica la aplicación, pero supone un compromiso entre los equipos. En las mismas parejas y fechas de prueba, el RMSE de la curva individual anterior frente a la común actual pasa de 2,52 a 4,04 p.p. en Chile3, de 3,39 a 2,57 p.p. en Chile7, de 1,56 a 2,35 p.p. en KNCO KSS25A0004 y de 2,26 a 1,88 p.p. en KNCO KSS25A0007. Geotrace conserva 3,85 p.p. en ambos análisis.

Chile3 y KNCO KSS25A0004 presentan un mayor error con la ecuación compartida que con la individual anterior; Chile7 y KNCO KSS25A0007 mejoran. Por tanto, la simplificación no representa una mejora uniforme frente a las curvas individuales. El análisis anterior se conserva como antecedente en [antecedentes_individuales/](antecedentes_individuales/).

## 5. Reajuste final, reproducibilidad y alcance

Tras seleccionar y evaluar los modelos, se recalcularon sus coeficientes con todos los pares válidos, sin recortar el historial a partir del segundo riego. Las ecuaciones resultantes se emplean en las figuras comparativas y los CSV calibrados. El Cuadro 7 describe el ajuste con el historial completo, no una prueba independiente.

**Cuadro 7. Indicadores descriptivos del historial completo antes y después de aplicar la ecuación final.**

| Equipo | N total | RMSE (p.p.) | MAE (p.p.) | Sesgo (p.p.) | R² | CCC |
| --- | --- | --- | --- | --- | --- | --- |
| Mirae Chile3 | 10.426 | 7,58 → 1,87 | 4,97 → 1,29 | 2,85 → 0,63 | 0,076 → 0,944 | 0,795 → 0,972 |
| Mirae Chile7 | 11.558 | 6,02 → 1,93 | 4,88 → 1,26 | 0,59 → -0,63 | 0,416 → 0,940 | 0,850 → 0,968 |
| KNCO KSS25A0004 | 6.356 | 4,74 → 1,85 | 4,53 → 1,47 | 4,53 → 1,22 | 0,759 → 0,963 | 0,891 → 0,982 |
| KNCO KSS25A0007 | 7.786 | 2,73 → 2,14 | 2,33 → 1,69 | 2,09 → -1,22 | 0,908 → 0,943 | 0,956 → 0,972 |
| Geotrace SGD-066136 S2 | 5.673 | 2,22 → 2,08 | 1,50 → 1,71 | 0,77 → 0,00 | 0,920 → 0,930 | 0,963 → 0,968 |

La curva final de Geotrace mejora ligeramente el RMSE descriptivo, pero esto no invalida el resultado de la prueba temporal. No se recomienda aplicar su corrección. Para los demás equipos, las ecuaciones finales deben evaluarse con mediciones posteriores que no hayan participado en el reajuste.

### Reproducción y verificación independiente

Los programas [calibrar_sensores.py](calibrar_sensores.py) y [metodos_calibracion.py](metodos_calibracion.py) contienen el procesamiento y el cálculo de las métricas. Los [pares por equipo](pares/) y [pares_todos.csv](pares_todos.csv) conservan las fechas, valores, filas de origen, etapas y estimaciones; los CSV calibrados mantienen las filas originales y agregan las columnas de corrección. Las salidas gráficas están en [graficos/](graficos/). Desde la raíz del proyecto se puede repetir el ajuste con:

```bash
python -m pip install -r requirements.txt
python calibrar_sensores.py --input originales --output resultados_reproducidos
```

La [auditoría independiente del 27-11-2026](verificacion/Verificacion_calibracion_TEROS10.pdf), incluida en el proyecto, documenta 309 controles sin discrepancias en la versión revisada. Se reconstruyeron las 41.799 parejas, se verificó la conservación literal de las columnas originales de las 46.259 filas de salida y se reprodujeron nueve PNG y catorce salidas de datos. La auditoría recalculó las métricas, los quince modelos, la selección y los intervalos sin importar las funciones del programa de calibración. Estos son resultados de la auditoría adjunta, no de una nueva ejecución para redactar este documento.

```bash
python verificacion/auditar_independiente.py --paquete . --fuentes verificacion/fuentes_csv --salida verificacion_reproducida --reproducido resultados_reproducidos
```

La evidencia puede consultarse en [verificacion/evidencia/](verificacion/evidencia/), incluyendo los [controles](verificacion/evidencia/controles.csv), las [métricas independientes](verificacion/evidencia/metricas_independientes.csv), los [pares reconstruidos](verificacion/evidencia/pares_reconstruidos.csv) y los [ejemplos trazables](verificacion/evidencia/ejemplos_trazables.csv). Las [instrucciones de verificación](verificacion/INSTRUCCIONES.md) y el [entorno Python](ENTORNO_python.txt) registran los antecedentes de reproducción. Los PNG pueden diferir byte por byte en otros entornos aunque los resultados numéricos coincidan. El informe PDF identifica el paquete anterior que fue auditado; no certifica los nuevos documentos Markdown.

### Limitaciones e interpretación

La calibración mide cercanía relativa a TEROS10, cuya incertidumbre absoluta no fue cuantificada mediante gravimetría. Las mediciones sucesivas tienen dependencia temporal; el número de pares no equivale al número de ensayos independientes. Además, el suelo, la profundidad, el montaje, el filtrado y los rangos de humedad del ensayo limitan la transferencia a otros equipos o condiciones. Una ecuación por proveedor facilita el procesamiento de los equipos evaluados, pero no constituye una calibración universal de la marca. La ausencia de mejora de Geotrace no permite atribuir por sí sola una falla a dicho equipo.

[Volver al README principal: ecuaciones, resultados y aplicación](README.md).
