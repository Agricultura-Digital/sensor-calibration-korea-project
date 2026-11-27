# -*- coding: utf-8 -*-
"""
FILTRO DE HUMEDAD DE SUELO - HAMPEL ADAPTADO

Lee un CSV separado por punto y coma con dos columnas (datatime;value
o datetime;value) y crea un nuevo CSV con tres columnas
(datetime;value;filtrado). El encabezado de salida se normaliza a datetime.

También genera una imagen PNG con los datos originales y filtrados.

El valor original nunca se modifica. Si una lectura es rechazada,
la columna filtrado queda vacía. No se rellenan datos faltantes.

Uso: colocar el programa y el CSV en la misma carpeta y ejecutar:
    python filtrar.py chile7_mirae.csv

Si no se indica el nombre, el programa lo solicita por teclado:
    python filtrar.py

Requiere Python 3.7 o superior y Matplotlib para generar el PNG.
Instalación: python -m pip install matplotlib
"""

import csv
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median


# ====================================================================
# 1. CONFIGURACIÓN: MODIFICAR AQUÍ LOS PARÁMETROS DEL FILTRO
# ====================================================================

# Número de lecturas ACEPTADAS que se usan como referencia.
# Menos lecturas: el filtro se adapta más rápido a los cambios.
# Más lecturas: conserva durante más tiempo el comportamiento anterior.
# Las primeras 7 lecturas dentro del rango físico forman la referencia.
VENTANA = 7

# CRITERIO 1: ESTADÍSTICO
# Límite = K * FACTOR_MAD * MAD
# La MAD indica cuánto se dispersan las lecturas anteriores.
# K pequeño (ej. 2): menor tolerancia, criterio más restrictivo.
# K grande  (ej. 5): mayor tolerancia, criterio más permisivo.
K = 3.0

# CRITERIO 2: RELATIVO
# Límite = P * mediana
# P = 0.2: permite una caída relativa del 20 % según este criterio.
# P = 0.5: permite una caída relativa del 50 %.
# P = 0.7: permite una caída relativa del 70 %.
# Ejemplo: mediana = 20 y P = 0.5 -> límite = 10 puntos porcentuales.
P = 0.5

# CRITERIO 3: ABSOLUTO
# Límite = A (en puntos porcentuales de humedad).
# A = 0.5 permite siempre una caída de 20 % a 19.5 %, por ejemplo,
# si la lectura está en el rango físico permitido.
# A pequeño: más restrictivo. A grande: más permisivo.
A = 0.5

# IMPORTANTE: el filtro utiliza el MAYOR de los tres límites.
# Una caída se rechaza únicamente si supera los tres límites a la vez.
# Disminuir un parámetro solo afecta el resultado si reduce ese máximo.
# Los aumentos de humedad no son rechazados por Hampel.

# CONTROL DE RANGO FÍSICO (se aplica antes de Hampel).
# Los datos deben estar expresados en porcentaje, no en escala 0 a 1.
# Los valores fuera del intervalo, no numéricos o infinitos se rechazan.
MINIMO = 0.0
MAXIMO = 100.0

# Si pasan MÁS de 120 minutos entre dos registros consecutivos recibidos,
# se borra el historial y se vuelve a formar la referencia inicial.
# También se consideran los registros rechazados para medir este tiempo.
REINICIO_MINUTOS = 120

# Constante estadística de Hampel. Convierte la MAD en una estimación
# robusta de la desviación estándar para datos aproximadamente normales.
# Normalmente no se modifica.
FACTOR_MAD = 1.4826

# Separador de columnas de los archivos CSV de entrada y salida.
SEPARADOR = ';'


# ====================================================================
# 2. FLUJO PRINCIPAL
# ====================================================================

# main() recibe el nombre del archivo y llama a filtrar().
# filtrar() coordina las etapas del programa.
# Las funciones auxiliares aparecen abajo, en orden de primera llamada.

def main(nombre_archivo):
    """Ejecuta el filtro con el nombre de archivo recibido como entrada.

    Recibe: nombre_archivo, por ejemplo 'chile3_mirae.csv'.
    Busca el archivo en la misma carpeta donde está el programa Python.
    Devuelve: la ruta del nuevo CSV generado por filtrar().
    El nombre de entrada no está fijo en el código.
    """
    carpeta = Path(__file__).resolve().parent
    nombre_archivo = nombre_archivo.strip()

    if not nombre_archivo:
        raise ValueError('Debe indicar el nombre del archivo CSV.')

    origen = carpeta / nombre_archivo
    return filtrar(origen)


def filtrar(origen):
    """Ejecuta el proceso completo para un archivo CSV.

    Recibe: ruta del CSV original.
    Devuelve: ruta del CSV generado.
    Esta función coordina la lectura, el filtrado y la escritura.
    No contiene cálculos matemáticos del filtro.
    """
    # Paso 1: leer y ordenar el archivo original.
    filas = leer_csv(origen)

    # Paso 2: aplicar el filtro a cada lectura.
    resultados, aceptadas = aplicar_filtro(filas)

    # Paso 3: construir el nombre del archivo nuevo.
    destino = generar_nombre_salida(origen)

    # Paso 4: guardar los resultados sin modificar el original.
    escribir_csv(destino, resultados)

    # Paso 5: mostrar un resumen en la terminal.
    total = len(filas)
    descartadas = total - aceptadas
    print(f'Archivo generado: {destino.name}')
    print(f'Registros: {total} | Aceptados: {aceptadas} | Descartados: {descartadas}')

    # Paso 6: generar una imagen con los dos gráficos.
    imagen = generar_grafico(destino, resultados)
    print(f'Imagen generada: {imagen.name}')

    return destino


# ====================================================================
# 3. FUNCIONES AUXILIARES EN ORDEN DE LLAMADA
# ====================================================================

# El orden sigue el recorrido del flujo principal y de sus funciones.
# Cada función aparece antes de las funciones auxiliares que utiliza.

def leer_csv(origen):
    """Lee el CSV y devuelve una lista de registros ordenados por fecha.

    Recibe: origen, la ruta del archivo de entrada (Path).
    Devuelve: una lista de registros con tres elementos cada uno:
        (fecha convertida, fecha original, valor original).

    La fecha convertida sirve para ordenar y medir intervalos de tiempo.
    Los dos textos originales se guardan para escribirlos sin cambios.
    Si una fecha es inválida o faltan las columnas esperadas, se detiene
    el programa con un mensaje de error.
    """
    filas = []

    with origen.open('r', encoding='utf-8-sig', newline='') as archivo:
        lector = csv.DictReader(archivo, delimiter=SEPARADOR)

        # Se aceptan las dos variantes del encabezado de fecha.
        if lector.fieldnames not in (['datetime', 'value'], ['datatime', 'value']):
            raise ValueError(
                f'Se esperan las columnas datetime;value o datatime;value. '
                f'Encabezados encontrados: {lector.fieldnames}'
            )

        # Obtener el nombre real de la primera columna del archivo.
        columna_fecha = lector.fieldnames[0]

        # La fila 1 contiene los encabezados; los datos comienzan en la 2.
        for numero_fila, fila in enumerate(lector, start=2):
            fecha_original = fila[columna_fecha]
            valor_original = fila['value']

            # Ignorar filas completamente vacías.
            if not (fecha_original or "").strip() and not (valor_original or "").strip():
                continue

            # Convertir el texto de fecha a un objeto datetime de Python.
            try:
                fecha = datetime.fromisoformat(fecha_original.strip())
            except (ValueError, AttributeError, TypeError) as error:
                raise ValueError(f'Fecha inválida en fila {numero_fila}') from error

            filas.append((fecha, fecha_original, valor_original))

    # Ordenar por el primer elemento de cada registro: la fecha convertida.
    filas.sort(key=lambda fila: fila[0])
    return filas


def aplicar_filtro(filas):
    """Procesa los registros cronológicamente, uno por uno.

    Recibe: la lista ordenada devuelta por leer_csv().
    Devuelve: la lista de resultados y el número de lecturas aceptadas.
    Cada resultado contiene (datetime original, value original, filtrado).

    Esta función administra el historial; la función aceptar_lectura()
    contiene el modelo matemático y toma la decisión de aceptación.
    Las lecturas rechazadas quedan vacías y no modifican el historial.
    """
    historial = []          # Últimas VENTANA lecturas aceptadas.
    fecha_anterior = None   # Fecha del último registro recibido.
    resultados = []        # Filas que serán escritas en el CSV final.
    aceptadas = 0          # Contador para el resumen final.

    for fecha, fecha_original, valor_original in filas:
        # 1. Reiniciar la referencia si hubo una interrupción prolongada.
        if hay_interrupcion(fecha, fecha_anterior):
            historial.clear()

        # Guardar la fecha incluso cuando el valor termine rechazado.
        fecha_anterior = fecha

        # 2. Convertir la lectura para poder calcular con ella.
        x = convertir_valor(valor_original)

        # 3. Evaluar la lectura con el modelo matemático.
        if aceptar_lectura(x, historial):
            filtrado = valor_original
            actualizar_historial(historial, x)
            aceptadas += 1
        else:
            filtrado = ''  # Dejar la celda vacía, no reemplazar por cero.

        # 4. Conservar siempre ambas columnas originales.
        resultados.append((fecha_original, valor_original, filtrado))

    return resultados, aceptadas


def hay_interrupcion(fecha, fecha_anterior):
    """Determina si pasó demasiado tiempo entre dos registros recibidos.

    Recibe: fecha actual y fecha del registro inmediatamente anterior.
    Devuelve: True si transcurrieron más de REINICIO_MINUTOS; si no, False.
    Ejemplo: de 10:00 a 12:01 -> True; de 10:00 a 12:00 -> False.
    En el primer registro no existe una fecha anterior, por lo que se
    devuelve False.
    """
    if fecha_anterior is None:
        return False

    tiempo_transcurrido = fecha - fecha_anterior
    tiempo_maximo = timedelta(minutes=REINICIO_MINUTOS)

    return tiempo_transcurrido > tiempo_maximo


def convertir_valor(texto):
    """Convierte el texto de humedad en un número decimal (float).

    Recibe: el texto de la columna value, por ejemplo '20,5' o '20.5'.
    Devuelve: 20.5 en ambos casos. Si no se puede convertir, devuelve NaN
    (un valor que representa un número inválido).

    El texto original permanece intacto en la lista de registros.
    """
    try:
        texto_decimal = texto.strip().replace(',', '.')
        return float(texto_decimal)
    except (ValueError, AttributeError, TypeError):
        return math.nan


def aceptar_lectura(x, historial):
    """Decide si una nueva lectura debe conservarse o descartarse.

    Recibe: x (nueva lectura) e historial (lecturas anteriores aceptadas).
    Devuelve: True si se acepta; False si se rechaza.
    No agrega ni elimina elementos del historial: solo toma la decisión.

    Orden de evaluación:
        1. Revisar el rango físico.
        2. Si aún no hay 7 valores de referencia, aceptar.
        3. Calcular mediana, MAD y el mayor de los tres límites.
        4. Rechazar solo cuando la caída supera ese límite.

    Ejemplo con mediana = 20 y límite = 10:
        x =  2 -> caída = 18  -> rechazar.
        x = 10 -> caída = 10  -> aceptar (igualar el límite no basta).
        x = 35 -> caída = -15 -> aceptar (posible riego).
    """
    # Etapa 1: control de rango físico, independiente de Hampel.
    if not rango_valido(x):
        return False

    # Etapa 2: formar la ventana inicial sin aplicar Hampel.
    if len(historial) < VENTANA:
        return True

    # Etapa 3: calcular las tolerancias usando solo datos anteriores.
    m, mad = calcular_mediana_mad(historial)
    limite = calcular_limite(m, mad)

    # Etapa 4: evaluar la caída. NO usar abs(m - x), porque queremos
    # conservar los aumentos de humedad producidos por riegos o lluvias.
    caida = m - x

    if caida > limite:
        return False

    return True


def rango_valido(x):
    """Comprueba si la lectura x está dentro del rango físico permitido.

    Recibe: un número de humedad ya convertido.
    Devuelve: True si es válido; False si no lo es.
    Ejemplo: 25 -> True; -2, 655.35 o NaN -> False.
    """
    if not math.isfinite(x):
        return False

    if x < MINIMO or x > MAXIMO:
        return False

    return True


def calcular_mediana_mad(historial):
    """Calcula la mediana (m) y la MAD de las últimas lecturas aceptadas.

    Recibe: una lista con las lecturas anteriores aceptadas.
    Devuelve: dos números, m y mad.

    Ejemplo:
        Historial:   18, 19, 20, 20, 21, 22, 23
        Mediana:     20
        Diferencias: 2,  1,  0,  0,  1,  2,  3
        MAD:         1 (mediana de las diferencias absolutas)

    La MAD se calcula nuevamente para cada ventana de referencia.
    La lectura nueva todavía NO forma parte del historial.
    """
    # Paso 1: calcular la mediana de las lecturas anteriores.
    m = median(historial)

    # Paso 2: calcular la distancia de cada lectura respecto de m.
    # abs() elimina el signo: abs(18 - 20) = 2.
    diferencias = []
    for valor in historial:
        diferencia = abs(valor - m)
        diferencias.append(diferencia)

    # Paso 3: calcular la mediana de las distancias.
    mad = median(diferencias)

    return m, mad


def calcular_limite(m, mad):
    """Calcula los tres criterios y devuelve el mayor de ellos.

    Recibe: la mediana m y la MAD de la ventana.
    Devuelve: la caída máxima permitida, en puntos porcentuales.

    Ejemplo con m = 20 y MAD = 1, usando los parámetros originales:
        Estadístico = 3 * 1.4826 * 1 = 4.4478
        Relativo    = 0.5 * 20       = 10
        Absoluto    = 0.5
        Resultado   = 10 (el mayor de los tres).
    """
    limite_estadistico = K * FACTOR_MAD * mad
    limite_relativo = P * m
    limite_absoluto = A

    limite = max(limite_estadistico, limite_relativo, limite_absoluto)
    return limite


def actualizar_historial(historial, x):
    """Agrega una lectura aceptada y conserva las últimas VENTANA lecturas.

    Recibe: la lista historial y una lectura x que ya fue aceptada.
    Modifica directamente la lista; no devuelve ningún valor.
    Ejemplo con ventana de 3: [20, 21, 22] + 23 -> [21, 22, 23].

    Esta función nunca debe llamarse con una lectura rechazada.
    """
    historial.append(x)

    if len(historial) > VENTANA:
        # pop(0) elimina el primer valor, que es el más antiguo.
        historial.pop(0)


def generar_nombre_salida(origen):
    """Agrega _filt seguido del timestamp Unix en segundos al nombre."""
    return origen.with_name(f'{origen.stem}_filt{int(datetime.now().timestamp())}.csv')


def escribir_csv(destino, filas):
    """Crea el CSV de salida con las tres columnas solicitadas.

    Recibe: ruta de destino y lista de resultados del filtrado.
    No devuelve ningún valor; su resultado es el archivo creado.
    Usa SEPARADOR (punto y coma) y el encabezado estándar datetime.
    El modo 'x' crea un archivo nuevo e impide sobrescribir uno existente.
    """
    with destino.open('x', encoding='utf-8', newline='') as archivo:
        escritor = csv.writer(archivo, delimiter=SEPARADOR)
        escritor.writerow(['datetime', 'value', 'filtrado'])
        escritor.writerows(filas)


def generar_grafico(destino, resultados):
    """Guarda un PNG con dos gráficos: original (arriba) y filtrado (abajo).

    Recibe: ruta del CSV generado y resultados de aplicar_filtro().
    Devuelve: ruta de la imagen PNG, con el mismo nombre base del CSV.
    Los valores rechazados y las interrupciones largas se muestran como
    huecos; no se interpolan ni se reemplazan por cero.
    """
    try:
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
    except ImportError as error:
        raise ValueError(
            'Para generar el PNG instale Matplotlib: '
            'python -m pip install matplotlib'
        ) from error

    fechas = []
    originales = []
    filtrados = []
    fecha_anterior = None

    for fecha_texto, original, filtrado in resultados:
        fecha = datetime.fromisoformat(fecha_texto.strip())

        # Cortar ambas curvas si existe una interrupción prolongada.
        if hay_interrupcion(fecha, fecha_anterior):
            fechas.append(fecha)
            originales.append(math.nan)
            filtrados.append(math.nan)

        fechas.append(fecha)
        valor_original = convertir_valor(original)
        valor_filtrado = convertir_valor(filtrado)
        originales.append(valor_original if math.isfinite(valor_original) else math.nan)
        filtrados.append(valor_filtrado if math.isfinite(valor_filtrado) else math.nan)
        fecha_anterior = fecha

    # Usar el mismo eje temporal y escalas verticales independientes.
    figura = Figure(figsize=(14, 8), constrained_layout=True)
    FigureCanvasAgg(figura)
    arriba, abajo = figura.subplots(2, 1, sharex=True)
    figura.suptitle(destino.stem, fontsize=13)

    arriba.plot(fechas, originales, color='#555555', linewidth=0.9,
                marker='.', markersize=2)
    arriba.set_title('Datos originales (sin filtro)')

    abajo.plot(fechas, filtrados, color='#1967A3', linewidth=0.9,
               marker='.', markersize=2)
    abajo.set_title('Datos filtrados (Hampel adaptado)')
    abajo.set_xlabel('Fecha y hora')

    for eje in (arriba, abajo):
        eje.set_ylabel('Humedad de suelo (%)')
        eje.grid(True, alpha=0.25)

    localizador = AutoDateLocator()
    abajo.xaxis.set_major_locator(localizador)
    abajo.xaxis.set_major_formatter(ConciseDateFormatter(localizador))

    imagen = destino.with_suffix('.png')
    # Evitar sobrescribir una imagen existente.
    with imagen.open('xb') as archivo:
        figura.savefig(archivo, format='png', dpi=150)

    return imagen


# ====================================================================
# 4. INICIO DE LA EJECUCIÓN
# ====================================================================

# Python comienza aquí al ejecutar directamente el archivo.
# Si se importa desde otro programa, se puede llamar a main(nombre_archivo).
if __name__ == '__main__':
    try:
        # sys.argv[1] contiene el primer argumento de la línea de comandos.
        # Si no se entrega ningún argumento, solicitar el nombre por teclado.
        if len(sys.argv) > 2:
            raise ValueError('Indique un solo archivo CSV por ejecución.')

        if len(sys.argv) == 2:
            nombre_archivo = sys.argv[1]
        else:
            nombre_archivo = input('Ingrese el nombre del archivo CSV: ')

        # Entregar el nombre del archivo como parámetro de entrada.
        main(nombre_archivo)

    except (OSError, ValueError, EOFError) as error:
        sys.exit(f'Error: {error}')
