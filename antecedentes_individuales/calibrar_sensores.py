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

def main():
    a=argparse.ArgumentParser();a.add_argument('--input',type=Path,default=Path('originales'));a.add_argument('--output',type=Path,default=Path('resultados'));args=a.parse_args()
    out=args.output;out.mkdir(parents=True,exist_ok=True)
    for name in ['graficos','csv_calibrados','pares']:(out/name).mkdir(exist_ok=True)
    files=sorted(args.input.glob('*.csv'))
    ref_file=next(f for f in files if f.name.startswith('cr1000x_teros10'))
    _,ref,raudit=load_csv(ref_file)
    results={'fecha_informe':'2026-11-26','referencia':'CR1000X-TEROS10','columna':'filtrado',
     'unidad':'escala porcentual de humedad volumétrica (% v/v), según antecedentes de conversión; sin cambio adicional de escala',
     'condiciones':'Usuario confirma mismo suelo, profundidad similar y mismos riegos; otros modelos y proveedores distintos de TEROS',
     'ajuste_hasta_exclusivo':str(CUTOFF),'prueba_desde_inclusivo':str(TEST_START),
     'tolerancia_s':300,'bootstrap_replicas':BOOTSTRAPS,'bootstrap_bloque_dias':3,
     'auditoria':[raudit],'sensores':[],'modelos':[],'cv_bloques':[]}
    plots=[];allpairs=[]
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.alpha':.18,'figure.dpi':130})
    for index,(prefix,label) in enumerate(SENSORS):
        f=next(f for f in files if f.name.startswith(prefix))
        raw,d,audit=load_csv(f);p,collisions=align(d,ref)
        train=p[p.etapa=='ajuste'].reset_index(drop=True);test=p[p.etapa=='prueba'].reset_index(drop=True)
        audit['pares']=len(p);audit['colisiones_descartadas']=collisions;results['auditoria'].append(audit)
        choices=[]
        for model in MODELS:
            ct=fit(train.x.to_numpy(),train.y.to_numpy(),model);cf=fit(p.x.to_numpy(),p.y.to_numpy(),model)
            cv,folds=cv_scores(train,model)
            eligible=admissible(ct,train.x.min(),train.x.max()) and all(z['admisible'] for z in folds)
            row={'sensor':label,'modelo':model,'admisible_cv':eligible,'coef_ajuste':ct.tolist(),
                 'coef_total':cf.tolist(),'ecuacion_total':equation(cf),'cv':cv,
                 'prueba':metrics(test.y,predict(test.x,ct)),
                 'total':metrics(p.y,predict(p.x,cf))}
            choices.append(row);results['modelos'].append(row)
            results['cv_bloques'] += [dict(sensor=label,modelo=model,**z) for z in folds]
        # Regla fijada: mejor CV, prefiriendo un modelo más simple dentro del 5% del mínimo.
        valid=[z for z in choices if z['admisible_cv']]
        best=min(z['cv']['rmse'] for z in valid)
        chosen=next(z for z in valid if z['cv']['rmse']<=1.05*best)
        model=chosen['modelo'];ct=np.array(chosen['coef_ajuste']);cf=np.array(chosen['coef_total'])
        rng=np.random.default_rng(SEED+index)
        before=metrics(test.y,test.x);after=chosen['prueba'];improve=100*(1-after['rmse']/before['rmse'])
        boot=bootstrap_improvement(test,predict(test.x,ct),rng)
        training_raw=metrics(train.y,train.x)
        recommended=bool(chosen['cv']['rmse']<training_raw['rmse'] and improve>0 and boot['improvement_low']>0 and admissible(cf,p.x.min(),p.x.max()))
        ci=bootstrap_coef(p,model,rng)
        r={'id':prefix,'nombre':label,'archivo':f.name,'modelo':model,'coef_ajuste':ct.tolist(),
           'coef_total':cf.tolist(),'ecuacion_ajuste':equation(ct),'ecuacion_total':equation(cf),
           'recomendado':recommended,'n_total':len(p),'n_ajuste':len(train),'n_prueba':len(test),
           'n_separacion':int((p.etapa=='separacion').sum()),'inicio':str(p.fecha_ref.min()),'fin':str(p.fecha_ref.max()),
           'rango_x':[float(p.x.min()),float(p.x.max())],'rango_y':[float(p.y.min()),float(p.y.max())],
           'rango_x_ajuste':[float(train.x.min()),float(train.x.max())],
           'rango_y_prueba':[float(test.y.min()),float(test.y.max())],
           'prueba_fuera_rango_x':int(((test.x<train.x.min())|(test.x>train.x.max())).sum()),
           'desfase_mediana_abs_s':float(p.desfase_s.abs().median()),'desfase_p95_abs_s':float(p.desfase_s.abs().quantile(.95)),
           'antes_prueba':before,'despues_prueba':after,'mejora_rmse_pct':improve,'cv_rmse':chosen['cv']['rmse'],
           'cv_rmse_sin_ajuste':training_raw['rmse'],'antes_total':metrics(p.y,p.x),'despues_total':chosen['total'],
           'ic_coef_total':ci,'ic_prueba':boot,'dias_total':int(p.fecha_ref.dt.normalize().nunique()),
           'dias_prueba':int(test.fecha_ref.dt.normalize().nunique())}
        # Sensibilidad temporal, mismos coeficientes y pares; sin escoger el desfase por correlación.
        r['sensibilidad_tolerancia']=[]
        for tol in [60,120,300]:
            q=test[test.desfase_s.abs()<=tol]
            r['sensibilidad_tolerancia'].append({'segundos':tol,'antes':metrics(q.y,q.x),'despues':metrics(q.y,predict(q.x,ct))})
        p['estimado_coef_ajuste']=predict(p.x,ct);p['estimado_coef_total']=predict(p.x,cf)
        p['residuo_antes']=p.x-p.y;p['residuo_prueba_modelo']=p.estimado_coef_ajuste-p.y
        p['residuo_total_modelo']=p.estimado_coef_total-p.y
        p['sensor']=label
        p.to_csv(out/'pares'/f'{prefix}_pares.csv',sep=';',index=False,float_format='%.12g',date_format='%Y-%m-%d %H:%M:%S')
        allpairs.append(p)
        r['residuo_semanal']=[]
        for start,q in p[p.etapa=='prueba'].groupby(pd.Grouper(key='fecha_ref',freq='7D')):
            if len(q):r['residuo_semanal'].append({'inicio':str(start),'n':len(q),'sesgo_antes':float((q.x-q.y).mean()),'sesgo_despues':float((q.estimado_coef_ajuste-q.y).mean())})
        # Preservar literalmente todas las columnas recibidas, incluso los vacíos y duplicados.
        xc=d.filtrado.to_numpy();validx=np.isfinite(xc);inrange=validx&(xc>=r['rango_x'][0])&(xc<=r['rango_x'][1])
        vals=np.full(len(d),np.nan);vals[inrange]=predict(xc[inrange],cf)
        raw['calibrado_propuesto']=np.where(inrange,[f'{v:.10f}' for v in vals],'')
        raw['calibrado_recomendado']=raw.calibrado_propuesto if recommended else ''
        raw['estado_calibracion']=np.where(~validx,'sin_lectura_filtrada',np.where(~inrange,'fuera_rango_calibracion','ajuste_relativo' if recommended else 'propuesta_no_validada'))
        raw.to_csv(out/'csv_calibrados'/f'{prefix}_calibrado.csv',sep=';',index=False)
        results['sensores'].append(r)
        # Gráfico por sensor: curva descriptiva final y comprobación temporal independiente.
        fig=plt.figure(figsize=(11.5,8.1),layout='constrained');gs=fig.add_gridspec(2,2,height_ratios=[1,1.05])
        ax=fig.add_subplot(gs[0,0]);bx=fig.add_subplot(gs[0,1]);cx=fig.add_subplot(gs[1,:])
        for stage,color,name in [('ajuste','#777777','Ajuste hasta 31 oct.'),('prueba','#177e89','Prueba desde 2 nov.')]:
            q=p[p.etapa==stage];ax.scatter(q.x,q.y,s=4,alpha=.22,color=color,label=name,rasterized=True)
        xx=np.linspace(p.x.min(),p.x.max(),400)
        ax.plot(xx,predict(xx,cf),c='#161616',lw=2,label=f'{LABELS[model]}: reajuste total')
        ax.plot(xx,xx,c='#a9a9a9',ls='--',lw=1,label='Igualdad y = x')
        ax.set(xlabel='Sensor: lectura filtrada (% v/v)',ylabel='Referencia TEROS10 (% v/v)',title='Curva con todos los pares')
        ax.legend(fontsize=7,loc='upper left')
        bx.scatter(test.y,test.x-test.y,s=5,alpha=.25,c='#989898',label='Antes')
        bx.scatter(test.y,predict(test.x,ct)-test.y,s=5,alpha=.25,c='#177e89',label='Después: coef. previos a noviembre')
        bx.axhline(0,color='black',lw=1);bx.set(xlabel='Referencia TEROS10 (% v/v)',ylabel='Lectura - referencia (p.p.)',title='Residuos en prueba temporal');bx.legend(fontsize=7)
        # Referencia en su malla real; conservar los huecos de filtrado y grandes interrupciones.
        rr=ref.set_index('t').filtrado.reindex(pd.date_range(ref.t.min(),ref.t.max(),freq='10min'))
        cx.plot(rr.index,rr.values,c='black',lw=.95,label='TEROS10 de referencia')
        cx.scatter(p.fecha_ref,p.x,s=2,c='#aaa',alpha=.35,label='Sensor antes')
        # Coeficientes de prueba a ambos lados: no presentar refit total como pronóstico validado.
        cx.scatter(p.fecha_ref,p.estimado_coef_ajuste,s=2,c='#177e89',alpha=.5,label='Curva ajustada antes de noviembre')
        cx.axvspan(CUTOFF,TEST_START,color='#e0e0e0',alpha=.7)
        cx.axvline(TEST_START,color='black',ls='--',lw=1)
        cx.set(xlim=(p.fecha_ref.min(),p.fecha_ref.max()),ylabel='Humedad (% v/v)',title='Serie temporal; prueba a la derecha de la línea vertical')
        cx.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5,maxticks=8));cx.xaxis.set_major_formatter(mdates.DateFormatter('%d-%m'))
        cx.legend(fontsize=7,ncol=3,loc='upper left')
        fig.suptitle(f'{label} frente a CR1000X-TEROS10\nRMSE de prueba: {before["rmse"]:.2f} a {after["rmse"]:.2f} p.p. | mejora {improve:.1f}%'+(' | ajuste no recomendado' if not recommended else ''),fontsize=13)
        path=out/'graficos'/f'{prefix}_calibracion.png';fig.savefig(path,dpi=180);plt.close(fig);plots.append(path)
        print(f'{label}: {model}, n={len(p)}, RMSE prueba {before["rmse"]:.4f} -> {after["rmse"]:.4f}, mejora {improve:.2f}%, recomendado={recommended}',flush=True)
    pairs=pd.concat(allpairs,ignore_index=True)
    pairs.to_csv(out/'pares_todos.csv',sep=';',index=False,float_format='%.12g',date_format='%Y-%m-%d %H:%M:%S')
    # Comparación equitativa adicional sobre tiempos comunes a los cinco sensores.
    sets=[set(p.loc[p.etapa=='prueba','fecha_ref']) for p in allpairs];common=sorted(set.intersection(*sets))
    results['comparacion_comun']={'n':len(common),'inicio':str(min(common)) if common else '', 'fin':str(max(common)) if common else '', 'sensores':[]}
    for p,r in zip(allpairs,results['sensores']):
        q=p[p.fecha_ref.isin(common)]
        results['comparacion_comun']['sensores'].append({'nombre':r['nombre'],'antes':metrics(q.y,q.x),'despues':metrics(q.y,q.estimado_coef_ajuste)})
    (out/'resultados.json').write_text(json.dumps(results,ensure_ascii=False,indent=2,default=serial,allow_nan=False),encoding='utf-8')
    summary=[]
    for r in results['sensores']:
        summary.append({'sensor':r['nombre'],'modelo':r['modelo'],'recomendado':r['recomendado'],'n_total':r['n_total'],'n_prueba':r['n_prueba'],'ecuacion_total':r['ecuacion_total'],'ecuacion_ajuste_prueba':r['ecuacion_ajuste'],**{'antes_'+k:v for k,v in r['antes_prueba'].items()},**{'despues_'+k:v for k,v in r['despues_prueba'].items()},'mejora_rmse_pct':r['mejora_rmse_pct']})
    pd.DataFrame(summary).to_csv(out/'resumen_calibracion.csv',sep=';',index=False,float_format='%.12g')
    fig,axes=plt.subplots(1,2,figsize=(11.5,4.3),layout='constrained')
    names=['Mirae Chile3','Mirae Chile7','KNCO 4','KNCO 7','Geotrace S2'];idx=np.arange(5)
    for ax,metric,title in zip(axes,['rmse','r'],['Error en prueba temporal','Correlación en prueba temporal']):
        aa=[r['antes_prueba'][metric] for r in results['sensores']];bb=[r['despues_prueba'][metric] for r in results['sensores']]
        if metric=='rmse':
            ax.barh(idx+.16,aa,.30,color='#b4b4b4',label='Antes');ax.barh(idx-.16,bb,.30,color='#177e89',label='Después (propuesta)')
        else:
            for j,(a0,a1) in enumerate(zip(aa,bb)):ax.plot([a0,a1],[j,j],c='#999',lw=1.5)
            ax.scatter(aa,idx,s=48,facecolors='white',edgecolors='#777',label='Antes',zorder=3)
            ax.scatter(bb,idx,s=22,color='#177e89',label='Después (propuesta)',zorder=4)
        ax.set_yticks(idx,names);ax.invert_yaxis();ax.set_title(title);ax.set_xlabel('RMSE (p.p.)' if metric=='rmse' else 'Pearson r');ax.legend(fontsize=8,loc='lower right')
        if metric=='r':ax.set_xlim(.9,1)
    fig.suptitle('Validación desde el 2 de noviembre de 2026',fontsize=14)
    fig.savefig(out/'graficos'/'resumen_validacion.png',dpi=190);plt.close(fig)

if __name__=='__main__':main()
