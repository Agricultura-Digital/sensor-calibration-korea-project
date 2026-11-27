# Verificación numérica de la calibración TEROS10

**Revisión: 27-11-2026.** Esta carpeta contiene el informe y los materiales de la auditoría de la versión con una ecuación por proveedor.

## Resultado y alcance

No se encontraron discrepancias entre los seis CSV filtrados y los resultados actuales: 309 controles sin fallos. Se reconstruyeron 41.799 parejas y se reprodujeron exactamente los nueve gráficos y las catorce salidas de datos. Mirae y KNCO mejoran en la prueba temporal; Geotrace empeora y permanece experimental.

El ajuste final usa todo el historial, incluido noviembre, y necesita comprobarse con datos posteriores nuevos. La revisión se refiere a la cercanía a TEROS10 y a la correspondencia de los cálculos con los CSV. Los documentos de `../antecedentes_individuales/` pertenecen a una versión anterior por equipo.

## Cómo repetir la revisión

Abra una terminal en la carpeta principal `Calibracion_TEROS10`, donde se encuentra el [README completo](../README.md). El paquete ya incluye todos los archivos necesarios; no se necesita descargar otro ZIP.

```bash
python -m pip install -r requirements.txt
python calibrar_sensores.py --input originales --output resultados_reproducidos
python verificacion/auditar_independiente.py --paquete . --fuentes verificacion/fuentes_csv --salida verificacion_reproducida --reproducido resultados_reproducidos
```

El último comando muestra el número de controles y los fallos detectados, y guarda el detalle en una nueva carpeta. No cambia los archivos de entrada ni la evidencia adjunta.

El [programa independiente](auditar_independiente.py) no importa las funciones del paquete de calibración. Reconstruye las correspondencias entre fechas, resuelve directamente los mínimos cuadrados y recalcula la selección de modelos, las métricas, la validación cruzada y los intervalos. Las fechas, los identificadores y los recuentos se comparan exactamente; para los números se usan tolerancias compatibles con el redondeo de los archivos.

Las [versiones del entorno revisado](../ENTORNO_VERIFICACION.txt) están documentadas. En otro entorno los PNG pueden cambiar byte por byte aunque los cálculos coincidan; ese control debe distinguirse de la verificación numérica.

## Evidencia incluida

| Archivo o carpeta | Contenido |
| --- | --- |
| [Informe PDF](Verificacion_calibracion_TEROS10.pdf) | Dictamen, comprobaciones, ejemplos y límites. |
| [controles.csv](evidencia/controles.csv) | Resultado de los 309 controles. |
| [fuentes.csv](evidencia/fuentes.csv) | SHA-256, tamaños y recuentos de los seis CSV. |
| [metricas_independientes.csv](evidencia/metricas_independientes.csv) | Errores recalculados por equipo. |
| [pares_reconstruidos.csv](evidencia/pares_reconstruidos.csv) | Parejas y filas de origen; la cabecera cuenta como fila 1. |
| [seleccion_pares.csv](evidencia/seleccion_pares.csv) | Recuentos de registros usados y excluidos. |
| [salidas_calibradas.csv](evidencia/salidas_calibradas.csv) | Preservación de los datos y estados de calibración. |
| [reproduccion.csv](evidencia/reproduccion.csv) | Identidad binaria de las 23 salidas generadas. |
| [sensibilidad_horaria.csv](evidencia/sensibilidad_horaria.csv) | Resultados al restringir las parejas a 1, 2 y 5 minutos. |
| [ejemplos_trazables.csv](evidencia/ejemplos_trazables.csv) | Ejemplos con fecha, fila, valor y predicción. |
| [auditoria.json](evidencia/auditoria.json) | Resultados estructurados de la auditoría. |
| [complementos.json](evidencia/complementos.json) | Metadatos del ZIP auditado y comprobaciones complementarias. |
| [fuentes_csv/](fuentes_csv/) | Los seis CSV recuperados por separado y usados para verificar identidad. |

## Identidad de la versión auditada

El informe PDF corresponde al ZIP `README_calibracion_TEROS10(1).zip`, cuya huella SHA-256 es:

`99e2c63bec634337a8cc1930792c3c806916f954ed45713740b1ad01b0ee0ee4`

El nuevo paquete completo incorpora ese informe y conserva las fuentes, los programas de calibración y los resultados originales. Su README amplía la documentación y los enlaces. El [listado de huellas de esta entrega](../SHA256SUMS.txt) permite comprobar los archivos del paquete completo; la huella del ZIP anterior no corresponde al nuevo ZIP.
