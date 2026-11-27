#!/usr/bin/env python3
"""Auditoría independiente: no importa ni ejecuta funciones del paquete auditado.

Uso: python auditar_independiente.py --paquete RUTA --fuentes RUTA --salida RUTA
Fuentes: seis CSV subidos por separado, obtenidos independientemente del ZIP.
Requiere numpy, pandas y Pillow. No modifica entradas.
"""
import argparse, bisect, csv, hashlib, json, math
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd
from PIL import Image

GROUPS={'Mirae':['Mirae_Chile3','Mirae_Chile7'], 'KNCO':['KSS25A0004','KSS25A0007'], 'Geotrace':['SGD-066136_s2']}
PROVIDERS={s:g for g,ss in GROUPS.items() for s in ss}
MODELS=['factor','desplazamiento','lineal','cuadratica','cubica']
CUTOFF=datetime(2026,11,1)
TESTSTART=datetime(2026,11,2)
checks=[]

def check(name, ok, detail=''):
    checks.append({'control':name,'resultado':'OK' if bool(ok) else 'FALLO','detalle':detail})

def eqnum(a,b,tol=1e-8):
    a=np.asarray(a,dtype=float);b=np.asarray(b,dtype=float)
    return a.shape==b.shape and np.allclose(a,b,rtol=0,atol=tol,equal_nan=True)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def load(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        raw=list(csv.DictReader(f,delimiter=';'))
    data=[]
    for i,r in enumerate(raw,2):
        data.append({'t':datetime.strptime(r['datetime'],'%Y-%m-%d %H:%M:%S'),
                     'value':float(r['value']) if r['value'] else None,
                     'filtrado':float(r['filtrado']) if r['filtrado'] else None,'row':i})
    return raw,data

def pair(sensor,ref,s):
    ref=sorted(ref,key=lambda r:r['t']);rt=[r['t'] for r in ref]
    seen=set();candidates=[];counts=Counter()
    for r in sensor:
        if r['t'] in seen: counts['duplicada_identica']+=1;continue
        seen.add(r['t'])
        if r['filtrado'] is None:counts['sensor_sin_filtrado']+=1;continue
        j=bisect.bisect_left(rt,r['t'])
        opts=[k for k in [j-1,j] if 0<=k<len(rt)]
        k=min(opts,key=lambda k:(abs((rt[k]-r['t']).total_seconds()),rt[k]))
        rr=ref[k];dt=(r['t']-rr['t']).total_seconds()
        if abs(dt)>300:counts['sin_referencia_5min']+=1;continue
        if rr['filtrado'] is None:counts['referencia_sin_filtrado']+=1;continue
        candidates.append({'equipo':s,'proveedor':PROVIDERS[s],'fecha_sensor':r['t'],
          'fecha_ref':rr['t'],'fila_sensor':r['row'],'fila_ref':rr['row'],
          'original_sensor':r['value'],'original_ref':rr['value'],
          'x':r['filtrado'],'y':rr['filtrado'],'desfase_s':dt,
          'etapa':'ajuste' if rr['t']<CUTOFF else ('separacion' if rr['t']<TESTSTART else 'prueba')})
    chosen={}
    for r in sorted(candidates,key=lambda r:(abs(r['desfase_s']),r['fecha_sensor'])):
        if r['fecha_ref'] in chosen:counts['colision_referencia']+=1
        else:chosen[r['fecha_ref']]=r
    result=sorted(chosen.values(),key=lambda r:r['fecha_ref'])
    counts['parejas']=len(result)
    return pd.DataFrame(result),dict(counts)

def estimate(d,model):
    x=d.x.to_numpy();y=d.y.to_numpy()
    counts=Counter(d.equipo)
    weights=np.array([1/counts[s] for s in d.equipo])
    if model=='desplazamiento':return np.array([np.sum(weights*(y-x))/weights.sum(),1,0,0])
    if model=='factor':return np.array([0,np.sum(weights*x*y)/np.sum(weights*x*x),0,0])
    deg={'lineal':1,'cuadratica':2,'cubica':3}[model]
    # Resolver la matriz de diseño escalada directamente, sin usar polyfit.
    a=np.column_stack([(x/100)**j for j in range(deg+1)])
    beta=np.linalg.lstsq(a*np.sqrt(weights[:,None]),y*np.sqrt(weights),rcond=None)[0]
    return np.pad(beta/100.**np.arange(deg+1),(0,3-deg))

def evaluate(x,c):
    x=np.asarray(x);return c[0]+c[1]*x+c[2]*x*x+c[3]*x*x*x

def metrics(y,z):
    y=np.asarray(y);z=np.asarray(z);e=z-y;n=len(e)
    mse=float(np.dot(e,e)/n);bias=float(np.sum(e)/n)
    sy=float(np.sum((y-y.mean())**2)/n);sz=float(np.sum((z-z.mean())**2)/n)
    cov=float(np.sum((z-z.mean())*(y-y.mean()))/n)
    return {'n':n,'rmse':math.sqrt(mse),'mae':float(np.sum(np.abs(e))/n),
      'bias':bias,'ubrmse':math.sqrt(max(0,mse-bias*bias)),
      'r':cov/math.sqrt(sy*sz),'r2':1-mse/sy,
      'ccc':2*cov/(sy+sz+bias*bias),'p95_abs':float(np.percentile(np.abs(e),95))}

def balanced(d,z):
    e=np.asarray(z)-d.y.to_numpy()
    return math.sqrt(np.mean([np.mean(e[d.equipo==s]**2) for s in d.equipo.unique()]))

def admissible(c,lo,hi):
    deriv=[lo,hi]
    if c[3]!=0 and lo<(-c[2]/(3*c[3]))<hi:deriv.append(-c[2]/(3*c[3]))
    # Si la derivada es positiva, el rango de predicción se comprueba en extremos.
    return bool(min(c[1]+2*c[2]*z+3*c[3]*z*z for z in deriv)>0 and
                evaluate(lo,c)>=0 and evaluate(hi,c)<=100)

def crossvalidate(d,model):
    phases=[];folds=[];ok=True
    for phase in range(3):
        start=d.fecha_ref.min().normalize()-timedelta(days=phase)
        blocks=np.array([(dt-start).total_seconds()//259200 for dt in d.fecha_ref],int)
        predictions=np.zeros(len(d))
        for b in sorted(set(blocks)):
            mask=blocks==b;v=d.loc[mask]
            lo=v.fecha_ref.min()-timedelta(hours=12);hi=v.fecha_ref.max()+timedelta(hours=12)
            t=d[(d.fecha_ref<lo)|(d.fecha_ref>hi)]
            c=estimate(t,model);predictions[mask]=evaluate(v.x,c)
            valid=admissible(c,t.x.min(),t.x.max());ok&=valid
            folds.append({'fase':phase,'bloque':int(b),'inicio':str(v.fecha_ref.min()),
              'fin':str(v.fecha_ref.max()),'n':len(v),'rmse':metrics(v.y,predictions[mask])['rmse'],
              'admisible':valid,'fuera_rango':int(((v.x<t.x.min())|(v.x>t.x.max())).sum())})
        phases.append(balanced(d,predictions))
    return {'rmse':math.sqrt(np.mean(np.array(phases)**2)),'rmse_fases':phases,'admisible':ok,'bloques':folds}

def boot(q,pred,seed):
    first=q.fecha_ref.min().normalize();days=(q.fecha_ref.max().normalize()-first).days+1
    stats=np.zeros((days,3));pred=np.array(pred)
    for j,r in enumerate(q.itertuples()):
        k=(r.fecha_ref.normalize()-first).days
        stats[k]+=np.array([1,(r.x-r.y)**2,(pred[j]-r.y)**2])
    starts=np.random.default_rng(seed).integers(0,days,size=(1000,math.ceil(days/3)))
    rm=[];im=[]
    for row in starts:
        indices=[(int(s)+offset)%days for s in row for offset in range(3)][:days]
        n,e0,e1=stats[indices].sum(axis=0);r0=math.sqrt(e0/n);r1=math.sqrt(e1/n)
        rm.append(r1);im.append(100*(1-r1/r0))
    return {'rmse_ci95':np.quantile(rm,[.025,.975]).tolist(),
      'reduccion_rmse_pct_ci95':np.quantile(im,[.025,.975]).tolist()}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--paquete',type=Path,required=True)
    ap.add_argument('--fuentes',type=Path,required=True);ap.add_argument('--salida',type=Path,required=True)
    ap.add_argument('--reproducido',type=Path);args=ap.parse_args()
    base=args.paquete;out=args.salida;out.mkdir(parents=True,exist_ok=True)
    doc=json.loads((base/'resultados.json').read_text());params=json.loads((base/'parametros_calibracion.json').read_text())
    sources=[];allraw={};alldata={};selections=[];metricrows=[];modelrows=[];trace=[]
    for f in sorted((base/'originales').glob('*.csv')):
        external=args.fuentes/f.name
        check('Identidad CSV externo: '+f.name,external.exists() and f.read_bytes()==external.read_bytes())
        raw,data=load(f);allraw[f.name]=raw;alldata[f.name]=data
        metadata=next(a for a in doc['auditoria'] if a['archivo']==f.name)
        check('Hash declarado: '+f.name,sha(f)==metadata['sha256'])
        info={'archivo':f.name,'sha256':sha(f),'bytes':f.stat().st_size,'filas':len(data),
          'originales_validos':sum(r['value'] is not None for r in data),
          'filtrados_validos':sum(r['filtrado'] is not None for r in data),
          'rechazados_filtro':sum(r['value'] is not None and r['filtrado'] is None for r in data),
          'duplicados_fecha':len(data)-len(set(r['t'] for r in data)),
          'inicio':str(min(r['t'] for r in data)),'fin':str(max(r['t'] for r in data))}
        check('Recuentos fuente: '+f.name,all(metadata[k]==v for k,v in info.items() if k in metadata))
        check('Filtrado conserva valores aceptados: '+f.name,all(r['filtrado'] is None or r['filtrado']==r['value'] for r in data))
        groups={}
        for r in data:groups.setdefault(r['t'],set()).add((r['value'],r['filtrado']))
        check('Duplicados idénticos: '+f.name,all(len(g)==1 for g in groups.values()))
        sources.append(info)
    ref=next(v for k,v in alldata.items() if k.startswith('cr1000x'))
    pairs=[]
    combined=pd.read_csv(base/'pares_todos.csv',sep=';')
    for s in PROVIDERS:
        name=next(k for k in alldata if k.startswith(s));raw=allraw[name];data=alldata[name]
        p,counts=pair(data,ref,s);pairs.append(p);selections.append({'equipo':s,**counts})
        check('Recuento exhaustivo: '+s,sum(counts.values())==len(data),str(counts))
        expected=combined[combined.equipo==s].reset_index(drop=True)
        check('Número de pares: '+s,len(p)==len(expected))
        for col in ['fila_sensor','fila_ref','original_sensor','original_ref','x','y','desfase_s']:
            check('Pares '+s+' / '+col,eqnum(p[col],expected[col],1e-9))
        for col in ['fecha_sensor','fecha_ref','etapa','equipo','proveedor']:
            check('Pares '+s+' / '+col,p[col].astype(str).tolist()==expected[col].astype(str).tolist())
        individual=pd.read_csv(base/'pares'/f'{s}_pares.csv',sep=';')
        check('Tabla individual coincide: '+s,individual[expected.columns].equals(expected))
        pr=params['proveedores'][PROVIDERS[s]];coef=np.array(pr['coef_total']);coef_t=np.array(pr['coef_ajuste'])
        check('Predicciones de pares total: '+s,eqnum(evaluate(p.x,coef),expected.estimado_coef_total,1e-9))
        check('Predicciones de pares ajuste: '+s,eqnum(evaluate(p.x,coef_t),expected.estimado_coef_ajuste,1e-9))
        for col,z in [('residuo_antes',p.x-p.y),('residuo_prueba_modelo',evaluate(p.x,coef_t)-p.y),('residuo_total_modelo',evaluate(p.x,coef)-p.y)]:
            check('Residuos: '+s+'/'+col,eqnum(z,individual[col],1e-9))
        with (base/'csv_calibrados'/f'{s}_calibrado.csv').open(newline='') as f:output=list(csv.DictReader(f,delimiter=';'))
        check('Columnas originales literales: '+s,len(output)==len(raw) and all(all(a[k]==b[k] for k in ['datetime','value','filtrado']) for a,b in zip(raw,output)))
        lo,hi=params['equipos'][s]['rango_x'];badpred=badstate=0;maxdiff=0.;states=Counter()
        for d,r in zip(data,output):
            x=d['filtrado'];valid=x is not None and lo<=x<=hi
            status='sin_lectura_filtrada' if x is None else ('fuera_rango_calibracion' if not valid else ('ajuste_relativo' if pr['recomendado'] else 'propuesta_no_validada'))
            states[status]+=1;badstate+=r['estado_calibracion']!=status or r['proveedor_calibracion']!=PROVIDERS[s]
            for col,hasvalue in [('calibrado_propuesto',valid),('calibrado_recomendado',valid and pr['recomendado'])]:
                if hasvalue:
                    if not r[col]:badpred+=1;continue
                    err=abs(float(r[col])-float(evaluate(x,coef)));maxdiff=max(maxdiff,err);badpred+=err>5.1e-11
                else:badpred+=r[col]!=''
        check('CSV calibrado: '+s,badpred==0,f'errores={badpred}; diferencia máxima={maxdiff:.3g}')
        check('Estados CSV: '+s,badstate==0,str(dict(states)))
        trace.append({'equipo':s,'archivo':name,'filas_csv':len(raw),'pares':len(p),'max_error_redondeo_calibrado':maxdiff,**dict(states)})
    allpairs=pd.concat(pairs,ignore_index=True)
    check('Pares totales',len(allpairs)==doc['n_pares'])
    for gi,(g,ss) in enumerate(GROUPS.items()):
        p=allpairs[allpairs.proveedor==g].reset_index(drop=True);t=p[p.etapa=='ajuste'].reset_index(drop=True);v=p[p.etapa=='prueba'].reset_index(drop=True)
        for model in MODELS:
            ct=estimate(t,model);cf=estimate(p,model);cv=crossvalidate(t,model)
            stored=next(r for r in doc['modelos'] if r['proveedor']==g and r['modelo']==model)
            check('Coeficientes ajuste: '+g+'/'+model,eqnum(ct,stored['coef_ajuste']))
            check('Coeficientes totales: '+g+'/'+model,eqnum(cf,stored['coef_total']))
            check('CV total y fases: '+g+'/'+model,eqnum([cv['rmse']]+cv['rmse_fases'],[stored['cv']['rmse']]+stored['cv']['rmse_fases']))
            check('CV bloques: '+g+'/'+model,len(cv['bloques'])==len(stored['cv']['bloques']) and all(all(eqnum(a[k],b[k]) if k=='rmse' else a[k]==b[k] for k in a) for a,b in zip(cv['bloques'],stored['cv']['bloques'])))
            check('Admisibilidad: '+g+'/'+model,cv['admisible']==stored['cv']['admisible'] and (cv['admisible'] and admissible(ct,t.x.min(),t.x.max()))==stored['admisible'])
            rtest=balanced(v,evaluate(v.x,ct));rtotal=balanced(p,evaluate(p.x,cf))
            check('RMSE modelos: '+g+'/'+model,eqnum([rtest,rtotal],[stored['rmse_prueba_equilibrado'],stored['rmse_total_equilibrado']]))
            modelrows.append({'proveedor':g,'modelo':model,'coef_ajuste':ct.tolist(),'coef_total':cf.tolist(),'cv':cv['rmse'],'rmse_prueba':rtest,'rmse_total':rtotal,'admisible':stored['admisible']})
        chosen=[r for r in modelrows if r['proveedor']==g and r['admisible']]
        best=min(r['cv'] for r in chosen);complexity={'factor':1,'desplazamiento':1,'lineal':2,'cuadratica':3,'cubica':4}
        chosen=min([r for r in chosen if r['cv']<=1.05*best],key=lambda r:(complexity[r['modelo']],r['cv']))
        par=params['proveedores'][g];check('Modelo seleccionado: '+g,chosen['modelo']==par['modelo'])
        check('Parámetros de aplicación: '+g,eqnum(chosen['coef_total'],par['coef_total']) and eqnum(chosen['coef_ajuste'],par['coef_ajuste']))
        recommend=chosen['cv']<balanced(t,t.x) and admissible(chosen['coef_total'],p.x.min(),p.x.max())
        for si,s in enumerate(ss):
            q=p[p.equipo==s].reset_index(drop=True);test=q[q.etapa=='prueba'].reset_index(drop=True)
            stored=next(r for r in doc['sensores'] if r['id']==s)
            vals={}
            for label,d,c in [('total',q,chosen['coef_total']),('prueba',test,chosen['coef_ajuste'])]:
                for prefix,pred in [('antes',d.x),('despues',evaluate(d.x,c))]:
                    label2=prefix+'_'+label;vals[label2]=metrics(d.y,pred)
                    check('Métricas: '+s+'/'+label2,all(eqnum(v,stored[label2][k]) for k,v in vals[label2].items()))
            b=boot(test,evaluate(test.x,chosen['coef_ajuste']),20261127+gi*10+si)
            check('Bootstrap: '+s,all(eqnum(v,stored['bootstrap_prueba'][k]) for k,v in b.items()))
            improvement=100*(1-vals['despues_prueba']['rmse']/vals['antes_prueba']['rmse'])
            check('Reducción RMSE: '+s,eqnum(improvement,stored['mejora_rmse_pct']))
            recommend &= improvement>0 and b['reduccion_rmse_pct_ci95'][0]>0
            metricrows.append({'equipo':s,'n_total':len(q),'n_ajuste':sum(q.etapa=='ajuste'),'n_separacion':sum(q.etapa=='separacion'),'n_prueba':len(test),
               'rmse_antes_prueba':vals['antes_prueba']['rmse'],'rmse_despues_prueba':vals['despues_prueba']['rmse'],
               'reduccion_pct':improvement,'rmse_antes_total':vals['antes_total']['rmse'],'rmse_despues_total':vals['despues_total']['rmse'],
               'sesgo_total':vals['despues_total']['bias'],'inicio':str(q.fecha_ref.min()),'fin':str(q.fecha_ref.max()),
               'rango_x_min':q.x.min(),'rango_x_max':q.x.max()})
        check('Decisión recomendación: '+g,bool(recommend)==par['recomendado'])
    common=set.intersection(*[set(allpairs[(allpairs.equipo==s)&(allpairs.etapa=='prueba')].fecha_ref) for s in PROVIDERS])
    check('Fechas comunes',len(common)==doc['comparacion_horarios_comunes']['n_fechas'])
    for s in PROVIDERS:
        q=allpairs[(allpairs.equipo==s)&allpairs.fecha_ref.isin(common)]
        r=next(r for r in doc['comparacion_horarios_comunes']['sensores'] if r['equipo']==s)
        for name,z in [('antes',q.x),('despues',evaluate(q.x,params['proveedores'][PROVIDERS[s]]['coef_ajuste']))]:
            check('Métricas horarios comunes: '+s+'/'+name,all(eqnum(v,r[name][k]) for k,v in metrics(q.y,z).items()))
    sensitivity=[];examples=[]
    for s,q in allpairs.groupby('equipo',sort=False):
        g=q.proveedor.iloc[0];ct=params['proveedores'][g]['coef_ajuste'];cf=params['proveedores'][g]['coef_total']
        for tol in [60,120,300]:
            v=q[(q.etapa=='prueba')&(q.desfase_s.abs()<=tol)]
            before=metrics(v.y,v.x)['rmse'];after=metrics(v.y,evaluate(v.x,ct))['rmse']
            sensitivity.append({'equipo':s,'tolerancia_s':tol,'n':len(v),'rmse_antes':before,'rmse_despues':after,'reduccion_pct':100*(1-after/before)})
        sample=q[q.fecha_ref.between('2026-11-07 12:00','2026-11-07 12:30')].iloc[0].to_dict()
        sample.update(corregido_final=float(evaluate(sample['x'],cf)),corregido_coef_prueba=float(evaluate(sample['x'],ct)))
        examples.append(sample)
    pd.DataFrame(sensitivity).to_csv(out/'sensibilidad_horaria.csv',sep=';',index=False)
    pd.DataFrame(examples).to_csv(out/'ejemplos_trazables.csv',sep=';',index=False)
    reproduction=[]
    if args.reproducido:
        for f in sorted(args.reproducido.rglob('*')):
            if not f.is_file():continue
            rel=f.relative_to(args.reproducido);other=base/rel
            same=other.exists() and f.read_bytes()==other.read_bytes()
            check('Reproducción exacta: '+str(rel),same)
            reproduction.append({'archivo':str(rel),'identico_bytes':same,'sha256_original':sha(other),'sha256_reproducido':sha(f)})
    for name,rows in [('controles',checks),('fuentes',sources),('seleccion_pares',selections),('metricas_independientes',metricrows),('salidas_calibradas',trace),('reproduccion',reproduction)]:
        pd.DataFrame(rows).to_csv(out/(name+'.csv'),sep=';',index=False)
    allpairs.to_csv(out/'pares_reconstruidos.csv',sep=';',index=False,float_format='%.15g')
    result={'controles':len(checks),'fallos':sum(r['resultado']=='FALLO' for r in checks),'pares':len(allpairs),
      'fuentes':sources,'metricas':metricrows,'modelos':modelrows,'seleccion_pares':selections,'salidas':trace,'reproduccion':reproduction}
    (out/'auditoria.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=lambda v:v.item() if isinstance(v,np.generic) else str(v)),encoding='utf-8')
    print(json.dumps({'controles':len(checks),'fallos':result['fallos'],'pares':len(allpairs),'fallos_detalle':[c for c in checks if c['resultado']=='FALLO']},ensure_ascii=False,indent=2),flush=True)
    print(pd.DataFrame(metricrows).to_string(index=False),flush=True)
    return result['fallos']

if __name__=='__main__':raise SystemExit(bool(main()))
