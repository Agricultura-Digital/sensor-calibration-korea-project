#!/usr/bin/env python3
"""Una ecuación por proveedor frente a CR1000X-TEROS10; conserva todo el historial.
Uso: python calibrar_sensores.py --input originales --output resultados_reproducidos
Requiere numpy, pandas, matplotlib y metodos_calibracion.py (incluido).
"""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.lines import Line2D
import metodos_calibracion as m

GROUPS={'Mirae':['Mirae_Chile3','Mirae_Chile7'],
        'KNCO':['KSS25A0004','KSS25A0007'],'Geotrace':['SGD-066136_s2']}
NAMES=dict(m.SENSORS)
MODELS=['factor','desplazamiento','lineal','cuadratica','cubica']
COMPLEXITY={'factor':1,'desplazamiento':1,'lineal':2,'cuadratica':3,'cubica':4}
LABELS={**m.LABELS,'factor':'Factor multiplicativo'}
BLACK='#17252D'; ORANGE='#D87C2A'; GREEN='#00856A'; RED='#A53235'; MUTED='#687680'

def fit(d,model):
    x,y=d.x.to_numpy(),d.y.to_numpy()
    w=1/d.groupby('equipo').equipo.transform('size').to_numpy()
    if model=='factor':c=[0,np.sum(w*x*y)/np.sum(w*x*x)]
    elif model=='desplazamiento':c=[np.average(y-x,weights=w),1]
    else:c=np.polynomial.polynomial.polyfit(x,y,{'lineal':1,'cuadratica':2,'cubica':3}[model],w=np.sqrt(w))
    return np.pad(c,(0,4-len(c)))

def score(d,p):
    e=np.asarray(p)-d.y.to_numpy()
    return float(np.sqrt(np.mean([np.mean(e[d.equipo.to_numpy()==s]**2) for s in d.equipo.unique()])))

def cv(d,model):
    phases=[];eligible=True;folds=[]
    for phase in range(3):
        start=d.fecha_ref.min().normalize()-pd.Timedelta(days=phase)
        blocks=((d.fecha_ref-start).dt.total_seconds()//(3*86400)).astype(int)
        pred=np.full(len(d),np.nan)
        for b in sorted(blocks.unique()):
            v=d[blocks==b]
            lo=v.fecha_ref.min()-pd.Timedelta('12h');hi=v.fecha_ref.max()+pd.Timedelta('12h')
            t=d[(d.fecha_ref<lo)|(d.fecha_ref>hi)]
            c=fit(t,model);pred[v.index]=m.predict(v.x,c)
            ok=m.admissible(c,t.x.min(),t.x.max());eligible &= ok
            folds.append({'fase':phase,'bloque':int(b),'inicio':str(v.fecha_ref.min()),'fin':str(v.fecha_ref.max()),
              'n':len(v),'rmse':m.metrics(v.y,pred[v.index])['rmse'],'admisible':ok,
              'fuera_rango':int((~v.x.between(t.x.min(),t.x.max())).sum())})
        assert np.isfinite(pred).all()
        phases.append(score(d,pred))
    return {'rmse':float(np.sqrt(np.mean(np.square(phases)))),'rmse_fases':phases,'admisible':bool(eligible),'bloques':folds}

def bootstrap(q,pred,seed):
    # Bloques circulares de tres días; mantiene correlación temporal de errores.
    rng=np.random.default_rng(seed)
    d=q.copy();d['dia']=d.fecha_ref.dt.normalize()
    d['e0']=(d.x-d.y)**2;d['e1']=(np.asarray(pred)-d.y)**2
    days=pd.date_range(d.dia.min(),d.dia.max(),freq='D')
    a=d.groupby('dia').agg(n=('y','size'),e0=('e0','sum'),e1=('e1','sum')).reindex(days,fill_value=0)
    starts=rng.integers(0,len(days),size=(1000,int(np.ceil(len(days)/3))))
    ix=((starts[:,:,None]+np.arange(3))%len(days)).reshape(1000,-1)[:,:len(days)]
    n=a.n.to_numpy()[ix].sum(axis=1)
    r0=np.sqrt(a.e0.to_numpy()[ix].sum(axis=1)/n);r1=np.sqrt(a.e1.to_numpy()[ix].sum(axis=1)/n)
    return {'rmse_ci95':np.quantile(r1,[.025,.975]).tolist(),
            'reduccion_rmse_pct_ci95':np.quantile(100*(1-r1/r0),[.025,.975]).tolist()}

def interrupted(time,val,maxgap):
    s=pd.Series(np.asarray(val,dtype=float),index=pd.DatetimeIndex(time)).sort_index()
    gaps=np.flatnonzero(np.diff(s.index.asi8)/1e9>maxgap)
    if len(gaps):
        add=s.index[gaps]+pd.Timedelta(seconds=1)
        s=pd.concat([s,pd.Series(np.nan,index=add)]).sort_index()
    return s.index,s.to_numpy()

def format_time(ax,zoom=False):
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5,maxticks=8))
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d %b\n%H:%M' if zoom else '%d %b'))
    ax.tick_params(axis='both',labelsize=9)
    ax.grid(True,color='#D5DDE0',alpha=.65,lw=.6)
    for edge in ['top','right']:ax.spines[edge].set_visible(False)

def graph_device(out,r,p,raw,ref,provider):
    coef=provider['coef_total']
    fig,axes=plt.subplots(3,1,figsize=(14,11),gridspec_kw={'height_ratios':[1.2,1.05,.85]})
    fig.subplots_adjust(left=.085,right=.975,top=.84,bottom=.08,hspace=.58)
    fig.suptitle(f'{r["nombre"]}  |  Referencia, sensor y corrección',x=.085,ha='left',y=.976,
                 fontsize=18,fontweight='bold',color=BLACK)
    status='Corrección experimental: no validada para uso' if not provider['recomendado'] else 'Misma ecuación para todos los equipos ensayados de este proveedor'
    fig.text(.085,.941,status,fontsize=11,color=RED if not provider['recomendado'] else MUTED)
    fig.text(.085,.912,f'Curva final de {provider["proveedor"]}: {m.equation(coef)}',fontsize=11,color=BLACK)
    handles=[Line2D([0],[0],color=BLACK,lw=2,ls='--',label='Referencia: CR1000X–TEROS10'),
             Line2D([0],[0],color=ORANGE,lw=2,label='Sensor estudiado: filtrado, sin calibrar'),
             Line2D([0],[0],color=GREEN,lw=2.5,label='Sensor corregido con la curva del proveedor')]
    fig.legend(handles=handles,loc='upper left',bbox_to_anchor=(.078,.896),ncol=3,frameon=False,fontsize=10)
    valid=raw.filtrado.notna()&raw.filtrado.between(*r['rango_x'])
    corrected=np.where(valid,m.predict(raw.filtrado.to_numpy(),coef),np.nan)
    series=[(raw.t,raw.filtrado,ORANGE,1.05,'-',1800),
            (raw.t,corrected,GREEN,1.65,'-',1800),
            (ref.t,ref.filtrado,BLACK,1.45,'--',900)]
    for ax in axes[:2]:
        for t,v,color,lw,ls,gap in series:
            tt,vv=interrupted(t,v,gap);ax.plot(tt,vv,color=color,lw=lw,ls=ls,alpha=.92)
        ax.set_ylabel('Humedad volumétrica (% v/v)',fontsize=10)
        ax.set_ylim(bottom=min(0,float(p.x.min())-1))
    axes[0].set_xlim(p.fecha_ref.min(),p.fecha_ref.max())
    axes[0].set_title('1. Período comparable completo: se conservan las lagunas de las series',loc='left',fontsize=11,pad=12)
    axes[1].set_xlim(pd.Timestamp('2026-11-05 18:00'),pd.Timestamp('2026-11-10 18:00'))
    axes[1].set_title('2. Ampliación del riego del 6 de noviembre y del secado posterior',loc='left',fontsize=11,pad=12)
    axes[1].axvline(pd.Timestamp('2026-11-06 12:40'),c=MUTED,ls=':',lw=1)
    axes[1].text(pd.Timestamp('2026-11-06 12:40'),.98,'  Riego observado',transform=axes[1].get_xaxis_transform(),fontsize=9,color=MUTED,va='top',bbox={'facecolor':'white','edgecolor':'none','alpha':.88,'pad':2})
    err0=p.x-p.y;err1=m.predict(p.x,coef)-p.y
    axes[2].scatter(p.fecha_ref,err0,c=ORANGE,s=4,alpha=.28,rasterized=True)
    axes[2].scatter(p.fecha_ref,err1,c=GREEN,s=4,alpha=.48,rasterized=True)
    axes[2].axhline(0,c=BLACK,lw=1.2)
    axes[2].set(xlim=(p.fecha_ref.min(),p.fecha_ref.max()),ylabel='Lectura − TEROS10 (p.p.)')
    axes[2].set_title('3. Error respecto de la referencia: cero significa coincidencia con TEROS10',loc='left',fontsize=11,pad=12)
    for i,ax in enumerate(axes):format_time(ax,zoom=i==1)
    axes[2].set_xlabel('Fecha (2026; horario de los archivos)',fontsize=9,labelpad=7)
    a,b=r['antes_total'],r['despues_total']
    fig.text(.085,.025,f'Ajuste con todo el período: RMSE {a["rmse"]:.2f} → {b["rmse"]:.2f} p.p.  |  '
             'La prueba temporal se presenta por separado; estos gráficos son descriptivos.',fontsize=10,color=MUTED)
    fig.savefig(out/'graficos'/f'{r["id"]}_comparacion.png',dpi=170,facecolor='white');plt.close(fig)

def graph_provider(out,pr,p):
    fig,axes=plt.subplots(1,2,figsize=(14,6.5))
    fig.subplots_adjust(left=.075,right=.975,top=.76,bottom=.17,wspace=.24)
    fig.suptitle(f'{pr["proveedor"]}: una ecuación de calibración',x=.075,y=.98,ha='left',fontsize=19,fontweight='bold',color=BLACK)
    fig.text(.075,.918,m.equation(pr['coef_total']),fontsize=14,color=GREEN)
    fig.text(.075,.867,'Reajuste con todo el historial de 2026. ' + ('Propuesta experimental: no mejoró la prueba temporal.' if not pr['recomendado'] else 'La misma función se aplica a los equipos de este proveedor.'),
        fontsize=11,color=RED if not pr['recomendado'] else MUTED)
    marks=['o','^'];colors=['#5B6872','#B4BEC3']
    for i,(s,q) in enumerate(p.groupby('equipo',sort=False)):
        axes[0].scatter(q.x,q.y,s=7,alpha=.3,c=colors[i],marker=marks[i],label=NAMES[s],rasterized=True)
        axes[1].scatter(q.y,q.x,s=7,alpha=.22,c=ORANGE,marker=marks[i],rasterized=True)
        axes[1].scatter(q.y,m.predict(q.x,pr['coef_total']),s=7,alpha=.26,c=GREEN,marker=marks[i],rasterized=True)
    lo,hi=float(p.x.min()),float(p.x.max());xx=np.linspace(lo,hi,400)
    axes[0].plot(xx,m.predict(xx,pr['coef_total']),c=GREEN,lw=2.5,label='Curva común: y = f(x)')
    axes[0].plot(xx,xx,c=BLACK,lw=1,ls='--',label='Sin corrección: y = x')
    axes[0].set(xlabel='x: sensor filtrado sin calibrar (% v/v)',ylabel='TEROS10 de referencia (% v/v)',title='A. Relación usada para calcular la curva')
    axes[0].legend(loc='upper left',fontsize=8,framealpha=.95)
    lower=min(0,lo);upper=max(hi,float(p.y.max()))+2
    axes[1].plot([lower,upper],[lower,upper],c=BLACK,lw=1.3,ls='--')
    axes[1].set(xlabel='TEROS10 de referencia (% v/v)',ylabel='Lectura evaluada (% v/v)',title='B. Cercanía a la referencia antes y después',xlim=(lower,upper),ylim=(lower,upper))
    axes[1].legend(handles=[Line2D([0],[0],marker='o',ls='',color=ORANGE,label='Sensor sin calibrar'),
      Line2D([0],[0],marker='o',ls='',color=GREEN,label='Sensor corregido'),
      Line2D([0],[0],ls='--',color=BLACK,label='Coincidencia perfecta con TEROS10')],loc='upper left',fontsize=8,framealpha=.95)
    for ax in axes:
        ax.grid(True,alpha=.2);ax.spines['top'].set_visible(False);ax.spines['right'].set_visible(False)
    fig.text(.075,.065,'En A, los puntos son mediciones y la línea verde es la ecuación. En B, cuanto más cerca de la diagonal, menor error.',fontsize=10,color=MUTED)
    fig.savefig(out/'graficos'/f'{pr["proveedor"]}_curva.png',dpi=170,facecolor='white');plt.close(fig)

def graph_summary(out,results):
    rs=results['sensores'];idx=np.arange(len(rs));fig,ax=plt.subplots(figsize=(13,6.7))
    fig.subplots_adjust(left=.09,right=.97,top=.77,bottom=.24)
    fig.suptitle('¿Mejora la ecuación común en datos posteriores?',x=.09,y=.98,ha='left',fontsize=19,fontweight='bold',color=BLACK)
    fig.text(.09,.915,'Coeficientes ajustados hasta octubre. Evaluación desde el 2 de noviembre, sobre los mismos pares antes y después.',fontsize=10.5,color=MUTED)
    a=[r['antes_prueba']['rmse'] for r in rs];b=[r['despues_prueba']['rmse'] for r in rs]
    bars0=ax.bar(idx-.19,a,.36,color=ORANGE,label='Sensor filtrado, sin calibrar')
    bars1=ax.bar(idx+.19,b,.36,color=GREEN,label='Corregido con la ecuación del proveedor')
    ax.bar_label(bars0,fmt='%.2f',padding=4,fontsize=11);ax.bar_label(bars1,fmt='%.2f',padding=4,fontsize=11)
    ax.set_xticks(idx,['Mirae\nChile3','Mirae\nChile7','KNCO\nKSS25A0004','KNCO\nKSS25A0007','Geotrace\nSGD-066136 S2'])
    ax.set_ylabel('RMSE frente a TEROS10 (p.p.) — menor es mejor')
    ax.set_ylim(0,max(a)*1.18);ax.spines['top'].set_visible(False);ax.spines['right'].set_visible(False);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
    fig.legend(handles=[bars0,bars1],loc='upper left',bbox_to_anchor=(.085,.875),frameon=False,ncol=2,fontsize=11)
    fig.text(.09,.085,'Geotrace: el ajuste seleccionado aumenta el error; su curva se conserva solamente como propuesta experimental.',color=RED,fontsize=11)
    fig.text(.09,.04,'Estos errores no corresponden al reajuste con todo el historial mostrado en los gráficos de series y curvas.',color=MUTED,fontsize=10)
    fig.savefig(out/'graficos'/'resumen_validacion.png',dpi=170,facecolor='white');plt.close(fig)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--input',type=Path,default=Path('originales'));ap.add_argument('--output',type=Path,default=Path('resultados_reproducidos'));args=ap.parse_args()
    out=args.output;out.mkdir(parents=True,exist_ok=True)
    for name in ['graficos','pares','csv_calibrados']:(out/name).mkdir(exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.titleweight':'bold','axes.labelcolor':BLACK,'text.color':BLACK,'axes.edgecolor':'#9EADB4'})
    files=sorted(args.input.glob('*.csv'))
    _,ref,ra=m.load_csv(next(f for f in files if f.name.startswith('cr1000x_teros10')))
    allpairs=[];raws={};audits=[ra]
    for provider,ids in GROUPS.items():
        for s in ids:
            f=next(f for f in files if f.name.startswith(s));raw,d,audit=m.load_csv(f);p,collisions=m.align(d,ref)
            p['equipo']=s;p['proveedor']=provider;p['sensor']=NAMES[s]
            audit.update(pares=len(p),colisiones_descartadas=collisions);audits.append(audit)
            allpairs.append(p);raws[s]=(raw,d)
    data=pd.concat(allpairs,ignore_index=True)
    result={'fecha_analisis':'2026-11-27','referencia':'CR1000X-TEROS10','unidad':'% v/v',
      'alcance':'Una ecuación compartida por proveedor, solo para los equipos ensayados; todo el historial disponible.',
      'ajuste_hasta_exclusivo':str(m.CUTOFF),'prueba_desde_inclusivo':str(m.TEST_START),
      'auditoria':audits,'n_pares':len(data),'proveedores':[],'sensores':[],'modelos':[]}
    params={'referencia':'CR1000X-TEROS10','unidad_entrada_salida':'% v/v','entrada':'filtrado',
        'orden_coeficientes':['a','b','c','d'],'expresion':'a + b*x + c*x**2 + d*x**3','proveedores':{},'equipos':{}}
    for gi,(provider,ids) in enumerate(GROUPS.items()):
        p=data[data.proveedor==provider].reset_index(drop=True);t=p[p.etapa=='ajuste'].reset_index(drop=True);v=p[p.etapa=='prueba'].reset_index(drop=True)
        choices=[]
        for model in MODELS:
            ct=fit(t,model);cf=fit(p,model);cross=cv(t,model)
            eligible=cross['admisible'] and m.admissible(ct,t.x.min(),t.x.max())
            row={'proveedor':provider,'modelo':model,'coef_ajuste':ct.tolist(),'coef_total':cf.tolist(),
                'cv':cross,'admisible':eligible,'rmse_prueba_equilibrado':score(v,m.predict(v.x,ct)),
                'rmse_total_equilibrado':score(p,m.predict(p.x,cf))}
            choices.append(row);result['modelos'].append(row)
        best=min(r['cv']['rmse'] for r in choices if r['admisible'])
        chosen=min([r for r in choices if r['admisible'] and r['cv']['rmse']<=1.05*best],key=lambda r:(COMPLEXITY[r['modelo']],r['cv']['rmse']))
        ct=np.asarray(chosen['coef_ajuste']);cf=np.asarray(chosen['coef_total'])
        pr={'proveedor':provider,'equipos':ids,'modelo':chosen['modelo'],'coef_ajuste':ct.tolist(),'coef_total':cf.tolist(),
            'ecuacion_ajuste':m.equation(ct),'ecuacion_total':m.equation(cf),'cv_rmse':chosen['cv']['rmse'],
            'cv_sin_calibrar':score(t,t.x),'n_total':len(p),'rango_x_conjunto':[float(p.x.min()),float(p.x.max())],
            'recomendado':True}
        for si,s in enumerate(ids):
            q=p[p.equipo==s].reset_index(drop=True);qt=q[q.etapa=='prueba'].reset_index(drop=True)
            before=m.metrics(qt.y,qt.x);after=m.metrics(qt.y,m.predict(qt.x,ct));boot=bootstrap(qt,m.predict(qt.x,ct),20261127+gi*10+si)
            r={'id':s,'nombre':NAMES[s],'proveedor':provider,'modelo':chosen['modelo'],
                'n_total':len(q),'n_ajuste':int((q.etapa=='ajuste').sum()),'n_separacion':int((q.etapa=='separacion').sum()),'n_prueba':len(qt),
                'inicio':str(q.fecha_ref.min()),'fin':str(q.fecha_ref.max()),'rango_x':[float(q.x.min()),float(q.x.max())],
                'rango_y':[float(q.y.min()),float(q.y.max())],'antes_prueba':before,'despues_prueba':after,
                'antes_total':m.metrics(q.y,q.x),'despues_total':m.metrics(q.y,m.predict(q.x,cf)),
                'mejora_rmse_pct':100*(1-after['rmse']/before['rmse']),'bootstrap_prueba':boot}
            good=after['rmse']<before['rmse'] and boot['reduccion_rmse_pct_ci95'][0]>0
            pr['recomendado'] &= good
            result['sensores'].append(r)
            data.loc[data.equipo==s,'estimado_coef_ajuste']=m.predict(q.x.to_numpy(),ct)
            data.loc[data.equipo==s,'estimado_coef_total']=m.predict(q.x.to_numpy(),cf)
        pr['recomendado']=bool(pr['recomendado'] and chosen['cv']['rmse']<pr['cv_sin_calibrar'] and m.admissible(cf,p.x.min(),p.x.max()))
        result['proveedores'].append(pr)
        params['proveedores'][provider]={k:pr[k] for k in ['modelo','coef_ajuste','coef_total','ecuacion_total','recomendado']}
        for s in ids:
            r=next(z for z in result['sensores'] if z['id']==s);r['recomendado']=pr['recomendado']
            params['equipos'][s]={'proveedor':provider,'rango_x':r['rango_x'],'recomendado':pr['recomendado']}
            raw,d=raws[s];raw=raw.copy();valid=d.filtrado.notna();inside=valid&d.filtrado.between(*r['rango_x'])
            pred=m.predict(d.filtrado.to_numpy(),cf)
            raw['calibrado_propuesto']=[f'{x:.10f}' if ok else '' for x,ok in zip(pred,inside)]
            raw['calibrado_recomendado']=raw.calibrado_propuesto if pr['recomendado'] else ''
            raw['proveedor_calibracion']=provider
            raw['estado_calibracion']=np.where(~valid,'sin_lectura_filtrada',np.where(~inside,'fuera_rango_calibracion','ajuste_relativo' if pr['recomendado'] else 'propuesta_no_validada'))
            raw.to_csv(out/'csv_calibrados'/f'{s}_calibrado.csv',sep=';',index=False)
            q=data[data.equipo==s].copy()
            q['residuo_antes']=q.x-q.y;q['residuo_prueba_modelo']=q.estimado_coef_ajuste-q.y;q['residuo_total_modelo']=q.estimado_coef_total-q.y
            q.to_csv(out/'pares'/f'{s}_pares.csv',sep=';',index=False,float_format='%.12g')
            graph_device(out,r,q,d,ref,pr)
        graph_provider(out,pr,p)
        print(provider,pr['modelo'],pr['ecuacion_total'],'recomendado',pr['recomendado'],flush=True)
    assert data[['estimado_coef_ajuste','estimado_coef_total']].notna().all().all()
    for pr in result['proveedores']:
        q=data[data.proveedor==pr['proveedor']]
        assert np.allclose(q.estimado_coef_total,m.predict(q.x.to_numpy(),pr['coef_total']))
    data.to_csv(out/'pares_todos.csv',sep=';',index=False,float_format='%.12g')
    common=set.intersection(*[set(data[(data.equipo==s)&(data.etapa=='prueba')].fecha_ref) for s in NAMES])
    result['comparacion_horarios_comunes']={'n_fechas':len(common),'sensores':[]}
    for s in NAMES:
        q=data[(data.equipo==s)&data.fecha_ref.isin(common)]
        result['comparacion_horarios_comunes']['sensores'].append({'equipo':s,'antes':m.metrics(q.y,q.x),'despues':m.metrics(q.y,q.estimado_coef_ajuste)})
    (out/'resultados.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=m.serial,allow_nan=False))
    (out/'parametros_calibracion.json').write_text(json.dumps(params,ensure_ascii=False,indent=2,allow_nan=False))
    rows=[]
    for r in result['sensores']:
        rows.append({k:r[k] for k in ['id','nombre','proveedor','modelo','recomendado','n_total','n_prueba','mejora_rmse_pct']}|{f'antes_{k}':v for k,v in r['antes_prueba'].items()}|{f'despues_{k}':v for k,v in r['despues_prueba'].items()})
    pd.DataFrame(rows).to_csv(out/'resumen_calibracion.csv',sep=';',index=False,float_format='%.12g')
    graph_summary(out,result)
    print('Pares:',len(data),'Gráficos:',len(list((out/'graficos').glob('*.png'))),flush=True)

if __name__=='__main__':main()
