# Calibración de sensores de humedad de suelo — Proyecto Corea–Chile

El objetivo de este trabajo es corregir las lecturas de humedad de suelo de los equipos Mirae y evaluar la necesidad de calibrar los equipos KNCO y Geotrace, utilizando como referencia el sensor TEROS10 conectado al registrador CR1000X. Se busca obtener una ecuación común para los equipos ensayados de cada proveedor, que pueda aplicarse a las lecturas filtradas obtenidas desde la API.


## 1. Ecuaciones de calibración

Las ecuaciones siguientes son las obtenidas al reajustar el modelo seleccionado con todos los pares válidos del historial. En todos los casos, $x$ representa la lectura de humedad volumétrica del sensor **después del filtrado** y $\hat{y}$ representa la humedad estimada equivalente a TEROS10. Tanto la entrada como la salida se expresan en porcentaje volumétrico (% v/v).

**Mirae (Chile3 y Chile7)**

$$
\hat{y} = 4.528728058 + 0.5465481443\,x
$$

La ecuación modifica tanto la pendiente como el desplazamiento de las lecturas. Se recomienda para los dos equipos Mirae ensayados, dentro de sus respectivos rangos observados.

**KNCO (KSS25A0004 y KSS25A0007)**

$$
\hat{y} = x - 3.309554699
$$

La corrección consiste en restar un desplazamiento constante de aproximadamente 3,31 puntos porcentuales. Se recomienda para los dos equipos KNCO ensayados.

**Geotrace (SGD-066136 S2) — propuesta experimental**

$$
\hat{y} = x - 0.7744103649
$$

Aunque la ecuación reduce ligeramente el error al reajustarse con todo el historial, no mejora la prueba temporal. Por esta razón, **no se recomienda incorporarla a la corrección operativa de las lecturas Geotrace**.

Los coeficientes con su precisión completa, la identificación de los equipos y el estado de recomendación se encuentran en [parametros_calibracion.json](parametros_calibracion.json). Las ecuaciones finales todavía requieren comprobarse con nuevas mediciones independientes, porque su reajuste incluye el período de prueba.

## 2. Resultados e indicadores de ajuste

La evaluación temporal utiliza las lecturas desde el 2 de noviembre de 2026 y los coeficientes estimados únicamente con datos hasta el 31 de octubre. Los errores antes y después se calculan sobre exactamente las mismas parejas de mediciones. «Antes» significa lectura filtrada, pero aún no calibrada; «después», lectura corregida con los coeficientes de prueba.

**Cuadro 1. Errores y concordancia con TEROS10 antes y después de la calibración en la prueba temporal.**

| Equipo | RMSE (p.p.) | MAE (p.p.) | R² predictivo | CCC | Reducción RMSE |
| --- | --- | --- | --- | --- | --- |
| Mirae Chile3 | 11,86 → 4,04 | 10,13 → 3,47 | -1,709 → 0,686 | 0,557 → 0,866 | 66,0 % |
| Mirae Chile7 | 8,68 → 2,57 | 7,23 → 2,04 | -0,445 → 0,873 | 0,679 → 0,934 | 70,4 % |
| KNCO KSS25A0004 | 5,01 → 2,35 | 4,74 → 1,79 | 0,571 → 0,905 | 0,821 → 0,954 | 53,1 % |
| KNCO KSS25A0007 | 3,50 → 1,88 | 2,95 → 1,66 | 0,814 → 0,946 | 0,918 → 0,975 | 46,1 % |
| Geotrace SGD-066136 S2 | 3,78 → 3,85 | 3,27 → 3,35 | 0,721 → 0,711 | 0,843 → 0,838 | -1,9 % |

El Cuadro 1 muestra cuánto se acercan las lecturas a la referencia. RMSE y MAE expresan la magnitud del error en puntos porcentuales (p.p.); cuanto menores, mejor. El R² predictivo y el coeficiente de concordancia de Lin (CCC) evalúan la cercanía a TEROS10 desde perspectivas complementarias: valores próximos a 1 indican mejor ajuste. El R² puede ser negativo cuando el error supera el de una predicción constante igual a la media de la referencia.

En Mirae, la reducción del RMSE es de 66,0 % y 70,4 %; en KNCO, de 53,1 % y 46,1 %. Los cuatro equipos también mejoran su MAE y concordancia. Geotrace, en cambio, aumenta su RMSE en aproximadamente 1,9 %. La correlación de Pearson permanece igual antes y después de estas correcciones lineales de pendiente positiva, por lo que no es suficiente para determinar si las lecturas coinciden con la referencia. Los indicadores adicionales, los intervalos de incertidumbre y la comparación de modelos se desarrollan en la [metodología](METODOLOGIA.md#indicadores).

<a id="comparaciones"></a>

## 3. Curvas de calibración y comparación de las mediciones

Las figuras de esta sección utilizan las ecuaciones finales del apartado 1, reajustadas con todo el historial, y tienen un propósito descriptivo. En las comparaciones temporales, la línea negra discontinua representa TEROS10, la naranja representa la lectura filtrada sin calibrar y la verde representa la lectura corregida. Cada gráfico temporal conserva las lagunas, incluye una ampliación del riego del 6 de noviembre y muestra los errores respecto de TEROS10 en su panel inferior. La línea de error cero indica coincidencia con la referencia. Los gráficos de curva muestran los pares de medición y la ecuación común; la diagonal discontinua representa igualdad entre ambas lecturas.

### Mirae

![Figura 1. Curva común de Mirae y dispersión de las lecturas antes y después de la corrección frente a TEROS10.](graficos/Mirae_curva.png)

*Figura 1. Curva común de Mirae y dispersión de las lecturas antes y después de la corrección frente a TEROS10.*


![Figura 2. Mirae Chile3: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.](graficos/Mirae_Chile3_comparacion.png)

*Figura 2. Mirae Chile3: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.*

En la Figura 2, el RMSE descriptivo del historial completo pasa de 7,58 a 1,87 p.p. con la ecuación final. El sesgo residual es de 0,63 p.p. Estas cifras describen el reajuste final y no sustituyen la evaluación temporal del Cuadro 1.

![Figura 3. Mirae Chile7: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.](graficos/Mirae_Chile7_comparacion.png)

*Figura 3. Mirae Chile7: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.*

En la Figura 3, el RMSE descriptivo del historial completo pasa de 6,02 a 1,93 p.p. con la ecuación final. El sesgo residual es de -0,63 p.p. Estas cifras describen el reajuste final y no sustituyen la evaluación temporal del Cuadro 1.

### KNCO

![Figura 4. Curva común de KNCO y dispersión de las lecturas antes y después de la corrección frente a TEROS10.](graficos/KNCO_curva.png)

*Figura 4. Curva común de KNCO y dispersión de las lecturas antes y después de la corrección frente a TEROS10.*


![Figura 5. KNCO KSS25A0004: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.](graficos/KSS25A0004_comparacion.png)

*Figura 5. KNCO KSS25A0004: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.*

En la Figura 5, el RMSE descriptivo del historial completo pasa de 4,74 a 1,85 p.p. con la ecuación final. El sesgo residual es de 1,22 p.p. Estas cifras describen el reajuste final y no sustituyen la evaluación temporal del Cuadro 1.

![Figura 6. KNCO KSS25A0007: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.](graficos/KSS25A0007_comparacion.png)

*Figura 6. KNCO KSS25A0007: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.*

En la Figura 6, el RMSE descriptivo del historial completo pasa de 2,73 a 2,14 p.p. con la ecuación final. El sesgo residual es de -1,22 p.p. Estas cifras describen el reajuste final y no sustituyen la evaluación temporal del Cuadro 1.

### Geotrace

![Figura 7. Curva común de Geotrace y dispersión de las lecturas antes y después de la corrección frente a TEROS10.](graficos/Geotrace_curva.png)

*Figura 7. Curva común de Geotrace y dispersión de las lecturas antes y después de la corrección frente a TEROS10.*


![Figura 8. Geotrace SGD-066136 S2: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.](graficos/SGD-066136_s2_comparacion.png)

*Figura 8. Geotrace SGD-066136 S2: comparación temporal de la referencia, la lectura filtrada y la lectura corregida; ampliación del riego y panel de errores.*

En la Figura 8, el RMSE descriptivo del historial completo pasa de 2,22 a 2,08 p.p. con la ecuación final. Esta mejora descriptiva no se reproduce en la prueba temporal; la corrección se mantiene como experimental.

## 4. Implementación de las ecuaciones en la API

La calibración se aplica a cada lectura válida después de ejecutar el [método de filtrado de anomalías](data-filters/README.md). Antes del filtrado y la calibración se debe comprobar la escala de los datos: si la API entrega una fracción en m³/m³, se convierte una sola vez a porcentaje multiplicando por 100. Si la lectura ya está en % v/v, se utiliza directamente. No debe repetirse un filtrado equivalente ya realizado.

Una vez filtrada la lectura, se identifica el equipo, se consulta su proveedor y se verifica el rango de entrada indicado en el Cuadro 2. Aunque la ecuación sea común, los límites son específicos de cada equipo y corresponden a sus pares válidos observados. No se recomienda extrapolar fuera de ellos.

**Cuadro 2. Identificación de los equipos, rangos de entrada observados y estado de la calibración.**

| Equipo (ID) | Rango de x (% v/v) | Estado |
| --- | --- | --- |
| `Mirae_Chile3` | 0,8000 a 60,7000 | Recomendada |
| `Mirae_Chile7` | 0,0000 a 56,7000 | Recomendada |
| `KSS25A0004` | 9,5716 a 44,0559 | Recomendada |
| `KSS25A0007` | 7,7873 a 44,3274 | Recomendada |
| `SGD-066136_s2` | 4,7400 a 40,5000 | Experimental |

La función de ejemplo [aplicar_calibracion.py](aplicar_calibracion.py) implementa esta lógica con los parámetros del archivo JSON. No filtra ni convierte unidades por sí misma; recibe directamente un número filtrado en % v/v o un valor ausente (`None`). En la implementación se utilizan los límites exactos del JSON, no los redondeados del Cuadro 2.

```python
import json
from aplicar_calibracion import calibrar

with open("parametros_calibracion.json", encoding="utf-8") as archivo:
    parametros = json.load(archivo)

valor, estado = calibrar(20.0, "Mirae_Chile3", parametros)
# valor ≈ 15.4597; estado = "ajuste_relativo"
```

Por ejemplo, una lectura filtrada de 20 % v/v produce 15,4597 % v/v para Mirae y 16,6904 % v/v para KNCO, siempre que el equipo esté identificado y la lectura se encuentre dentro de su rango. Geotrace devuelve una corrección ausente y el estado `propuesta_no_validada` por defecto. Las lecturas ausentes o descartadas permanecen vacías (`sin_lectura_filtrada`), y las que estén fuera del rango observado no se extrapolan (`fuera_rango_calibracion`). Un cero válido no debe confundirse con una lectura faltante.

Se recomienda conservar por separado la lectura original, la filtrada y la calibrada, junto con la fecha, el identificador del equipo y el estado de la corrección. Los archivos de [csv_calibrados/](csv_calibrados/) muestran esta estructura sin alterar las tres columnas originales. La columna `calibrado_propuesto` contiene incluso la propuesta experimental de Geotrace, mientras que `calibrado_recomendado` queda vacía para ese proveedor.

<a id="montaje"></a>

## 5. Montaje experimental y documentación del proyecto

El sensor TEROS10 conectado al CR1000X se utilizó como referencia en el montaje experimental. Los equipos fueron ensayados bajo condiciones comparables de suelo, profundidad y riego. Las siguientes fotografías documentan la disposición de las sondas, el sistema de adquisición y la cámara del ensayo.

![Figura 9. Vista general del montaje con suelo, sondas y equipos de medición.](fotos/montaje_general.png)

*Figura 9. Vista general del montaje con suelo, sondas y equipos de medición.*


![Figura 10. Sistema de adquisición de datos, registrador y conexiones del ensayo.](fotos/adquisicion_datos.png)

*Figura 10. Sistema de adquisición de datos, registrador y conexiones del ensayo.*


![Figura 11. Disposición de las sondas y el recipiente de suelo dentro de la cámara experimental.](fotos/ensayo_camara.png)

*Figura 11. Disposición de las sondas y el recipiente de suelo dentro de la cámara experimental.*

La [metodología de calibración y validación](METODOLOGIA.md) contiene el procedimiento detallado, el análisis de errores y la interpretación de las métricas. Los [resultados completos](resultados.json), el [resumen de la prueba temporal](resumen_calibracion.csv) y la [verificación independiente](verificacion/INSTRUCCIONES.md) permiten consultar y contrastar las cifras presentadas. Los documentos de [antecedentes_individuales/](antecedentes_individuales/) corresponden a una versión anterior con ecuaciones individuales por equipo; no son los parámetros vigentes.

El alcance de estas correcciones se limita a los cinco equipos ensayados y a las condiciones y rangos del estudio. No debe asumirse que una ecuación común es válida automáticamente para todos los modelos de un fabricante.
