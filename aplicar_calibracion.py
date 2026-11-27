"""Aplicar una sola ecuación por proveedor a una lectura ya filtrada, en % v/v."""
import json
import math
from pathlib import Path


def calibrar(valor_filtrado, equipo, parametros, permitir_experimental=False):
    """Devuelve (valor, estado); no filtra, convierte unidades ni rellena ausencias."""
    if equipo not in parametros['equipos']:
        raise ValueError(f'Equipo sin calibración registrada: {equipo}')
    info=parametros['equipos'][equipo]
    if valor_filtrado is None:
        return None,'sin_lectura_filtrada'
    x=float(valor_filtrado)
    if not math.isfinite(x):
        return None,'sin_lectura_filtrada'
    lo,hi=info['rango_x']
    if not lo<=x<=hi:
        return None,'fuera_rango_calibracion'
    curva=parametros['proveedores'][info['proveedor']]
    if not curva['recomendado'] and not permitir_experimental:
        return None,'propuesta_no_validada'
    a,b,c,d=curva['coef_total']
    y=a+x*(b+x*(c+x*d))
    return y,'ajuste_relativo' if curva['recomendado'] else 'propuesta_no_validada'


if __name__=='__main__':
    params=json.loads(Path(__file__).with_name('parametros_calibracion.json').read_text(encoding='utf-8'))
    for equipo in params['equipos']:
        print(equipo,calibrar(20,equipo,params))
