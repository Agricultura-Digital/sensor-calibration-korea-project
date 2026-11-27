#!/usr/bin/env python3
"""Calibración relativa reproducible frente a CR1000X-TEROS10.

Uso: python calibrar_sensores.py --input originales --output resultados
Requiere numpy, pandas y matplotlib. No modifica los CSV de entrada.
Las unidades se conservan: escala porcentual de los archivos suministrados.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

MODELS=['desplazamiento','lineal','cuadratica','cubica']
LABELS={'desplazamiento':'Desplazamiento','lineal':'Lineal','cuadratica':'Cuadrática','cubica':'Cúbica'}
SENSORS=[('Mirae_Chile3','Mirae Chile3'),('Mirae_Chile7','Mirae Chile7'),
         ('KSS25A0004','KNCO KSS25A0004'),('KSS25A0007','KNCO KSS25A0007'),
         ('SGD-066136_s2','Geotrace SGD-066136 S2')]
CUTOFF=pd.Timestamp('2026-11-01')
TEST_START=pd.Timestamp('2026-11-02')
SEED=26112026
BOOTSTRAPS=500

def fit(x,y,model):
    if model=='desplazamiento': c=np.array([np.mean(y-x),1.0])
    else: c=np.polynomial.polynomial.polyfit(x,y,{'lineal':1,'cuadratica':2,'cubica':3}[model])
    return np.pad(c,(0,4-len(c)))

def predict(x,c):
    return np.polynomial.polynomial.polyval(x,c)

def metrics(y,p):
    y=np.asarray(y,dtype=float);p=np.asarray(p,dtype=float);e=p-y
    vy=np.var(y);vp=np.var(p);cov=np.mean((y-y.mean())*(p-p.mean()))
    return {'n':len(y),'rmse':float(np.sqrt(np.mean(e*e))),
      'mae':float(np.mean(np.abs(e))),'bias':float(e.mean()),
      'ubrmse':float(np.sqrt(np.mean((e-e.mean())**2))),
      'r':float(cov/np.sqrt(vy*vp)) if vy*vp>0 else None,
      'r2':float(1-np.sum(e*e)/np.sum((y-y.mean())**2)) if vy>0 else None,
      'ccc':float(2*cov/(vy+vp+(p.mean()-y.mean())**2)),
      'p95_abs':float(np.quantile(np.abs(e),.95))}

def equation(c):
    text=f'{c[0]:.9g}'
    for k in range(1,4):
        if abs(c[k])>1e-14:text+=f' {"+" if c[k]>=0 else "-"} {abs(c[k]):.9g} x'+(f'^{k}' if k>1 else '')
    return 'y = '+text

def admissible(c,lo,hi):
    # Comprobar exactamente los extremos de la derivada cuadrática.
    z=[lo,hi]
    if abs(c[3])>1e-16:
        v=-c[2]/(3*c[3])
        if lo<v<hi:z.append(v)
    der=c[1]+2*c[2]*np.array(z)+3*c[3]*np.array(z)**2
    vals=predict(np.linspace(lo,hi,500),c)
    return bool(der.min()>0 and vals.min()>=0 and vals.max()<=100)

def load_csv(f):
    raw=pd.read_csv(f,sep=';',dtype=str,keep_default_na=False)
    if list(raw.columns)!=['datetime','value','filtrado']:raise ValueError(f'Cabecera inesperada: {f}')
    d=raw.copy();d['t']=pd.to_datetime(d.datetime,format='%Y-%m-%d %H:%M:%S',errors='raise')
    for col in ['value','filtrado']:d[col]=pd.to_numeric(d[col].replace('',np.nan),errors='raise')
    d['row_source']=np.arange(2,len(d)+2)
    assert not np.isinf(d[['value','filtrado']].to_numpy()).any()
    repeated=d[d.t.duplicated(False)]
    if (repeated.groupby('t')[['value','filtrado']].nunique(dropna=False)>1).any().any():
        raise ValueError(f'Duplicados discrepantes: {f}')
    audit={'archivo':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),
        'filas':len(d),'inicio':str(d.t.min()),'fin':str(d.t.max()),
        'originales_validos':int(d.value.notna().sum()),'filtrados_validos':int(d.filtrado.notna().sum()),
        'rechazados_filtro':int((d.value.notna()&d.filtrado.isna()).sum()),
        'duplicados_fecha':int(d.t.duplicated().sum())}
    return raw,d,audit

def align(d,ref):
    # Emparejar con el registro de referencia real más próximo, incluidos sus vacíos.
    # No saltar un dato filtrado inválido para encontrar otro vecino válido.
    d=d.drop_duplicates('t').rename(columns={'t':'fecha_sensor','value':'original_sensor','filtrado':'x','row_source':'fila_sensor'})
    r=ref.rename(columns={'t':'fecha_ref','value':'original_ref','filtrado':'y','row_source':'fila_ref'})
    p=pd.merge_asof(d.sort_values('fecha_sensor'),r[['fecha_ref','original_ref','y','fila_ref']].sort_values('fecha_ref'),
          left_on='fecha_sensor',right_on='fecha_ref',direction='nearest',tolerance=pd.Timedelta('5min'))
    p['desfase_s']=(p.fecha_sensor-p.fecha_ref).dt.total_seconds()
    p=p.dropna(subset=['x','y']).copy(); npre=len(p)
    # Una sola pareja por registro de referencia y por sensor. En empates, hora anterior.
    p['absdt']=p.desfase_s.abs()
    p=p.sort_values(['absdt','fecha_sensor']).drop_duplicates('fecha_ref').sort_values('fecha_ref').reset_index(drop=True)
    p=p.drop(columns=['datetime','absdt'])
    assert p.fecha_ref.is_unique and p.fecha_sensor.is_unique and p.desfase_s.abs().max()<=300
    p['etapa']=np.where(p.fecha_ref<CUTOFF,'ajuste',np.where(p.fecha_ref<TEST_START,'separacion','prueba'))
    return p,npre-len(p)

def cv_scores(t,model):
    start=t.fecha_ref.min().normalize()
    blocks=((t.fecha_ref-start).dt.total_seconds()//(3*86400)).astype(int)
    pred=np.full(len(t),np.nan);folds=[]
    for b in sorted(blocks.unique()):
        mask=(blocks==b).to_numpy();v=t.loc[mask]
        lo=v.fecha_ref.min()-pd.Timedelta('12h');hi=v.fecha_ref.max()+pd.Timedelta('12h')
        fitpart=t[(t.fecha_ref<lo)|(t.fecha_ref>hi)]
        c=fit(fitpart.x.to_numpy(),fitpart.y.to_numpy(),model)
        pp=predict(v.x.to_numpy(),c);pred[mask]=pp
        folds.append({'bloque':int(b),'inicio':str(v.fecha_ref.min()),'fin':str(v.fecha_ref.max()),
          'n':len(v),'rmse':metrics(v.y,pp)['rmse'],'admisible':admissible(c,fitpart.x.min(),fitpart.x.max()),
          'fraccion_fuera_rango':float(((v.x<fitpart.x.min())|(v.x>fitpart.x.max())).mean())})
    return metrics(t.y,pred),folds

def block_indices(p,rng):
    # Bootstrap de bloques consecutivos de 3 días de calendario, con reposición.
    day=((p.fecha_ref-p.fecha_ref.min().normalize()).dt.total_seconds()//86400).to_numpy(dtype=int)
    days=int(day.max())+1
    sampled=[]
    for _ in range(int(np.ceil(days/3))):
        s=int(rng.integers(0,max(1,days-2)))
        sampled.extend(np.flatnonzero((day>=s)&(day<s+3)).tolist())
    return np.array(sampled,dtype=int)

def bootstrap_coef(p,model,rng):
    arr=[]
    for _ in range(BOOTSTRAPS):
        ii=block_indices(p,rng)
        if len(ii)>20:arr.append(fit(p.x.to_numpy()[ii],p.y.to_numpy()[ii],model))
    arr=np.array(arr)
    return {'low':np.quantile(arr,.025,axis=0).tolist(),'high':np.quantile(arr,.975,axis=0).tolist(),
            'se':np.std(arr,axis=0,ddof=1).tolist()}

def bootstrap_improvement(test,pred,rng):
    imp=[]; rmses=[]
    y=test.y.to_numpy();x=test.x.to_numpy()
    for _ in range(BOOTSTRAPS):
        ii=block_indices(test,rng)
        if len(ii)<10:continue
        r0=np.sqrt(np.mean((x[ii]-y[ii])**2));r1=np.sqrt(np.mean((pred[ii]-y[ii])**2))
        imp.append(100*(1-r1/r0));rmses.append(r1)
    return {'improvement_low':float(np.quantile(imp,.025)),
            'improvement_high':float(np.quantile(imp,.975)),
            'rmse_low':float(np.quantile(rmses,.025)),'rmse_high':float(np.quantile(rmses,.975))}

def serial(v):
    if isinstance(v,(np.integer,)):return int(v)
    if isinstance(v,(np.floating,)):return float(v)
    if isinstance(v,pd.Timestamp):return str(v)
    raise TypeError(type(v))
