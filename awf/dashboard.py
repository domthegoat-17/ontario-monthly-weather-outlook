"""Render the offline daily dashboard as one self-contained HTML file.

No network requests, no external fonts or scripts. Every number comes from the latest
published daily forecast and the holdout evaluation evidence. Station names and other
text are inserted with textContent.
"""

import json
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AWF Ontario adaptive forecast</title>
<style>
:root{color-scheme:dark;--bg:#0f0f14;--card:#1c1c22;--border:#2a2a32;--text:#efeff4;--muted:#9a9aa8;--grid:#2e2e38;
--tmax:#e76624;--tmin:#338ced;--aqua:#00a888;--neg:#338ced;--pos:#eb6263;--mid:#4a4a52;--warn:#fbb315;--good:#0aac23}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.app{display:grid;grid-template-columns:200px 1fr;min-height:100vh}
nav{padding:18px 12px;border-right:1px solid var(--border)}
.brand{font-weight:700;font-size:18px;margin:0 8px 18px;background:linear-gradient(90deg,#a78bfa,#c084fc);-webkit-background-clip:text;background-clip:text;color:transparent}
nav button{display:block;width:100%;text-align:left;background:none;border:0;color:var(--muted);padding:9px 12px;border-radius:7px;font:inherit;cursor:pointer;margin-bottom:2px}
nav button:hover{color:var(--text);background:#17171d}
nav button[aria-selected=true]{color:#fff;background:linear-gradient(90deg,#8b5cf6,#e879a8)}
main{padding:18px 22px;max-width:1280px}
.filters{display:flex;gap:10px;align-items:center;margin-bottom:14px;flex-wrap:wrap}
select{background:var(--card);color:var(--text);border:1px solid var(--border);border-radius:7px;padding:6px 10px;font:inherit}
.banner{border:1px solid var(--border);background:#1a1720;border-radius:8px;padding:8px 12px;margin-bottom:14px;color:var(--muted)}
.banner b{color:var(--text)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:14px 16px}
.card h2{font-size:14px;margin:0 0 10px;font-weight:600}
.row{display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid #24242c}
.row:last-child{border-bottom:0}.row span:first-child{color:var(--muted)}
.badge{display:inline-block;border:1px dashed var(--muted);border-radius:3px;padding:0 6px;font-size:12px;color:var(--muted)}
.note{color:var(--muted);font-size:12.5px;margin-top:8px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:5px 8px;border-bottom:1px solid #24242c;text-align:right}
th:first-child,td:first-child{text-align:left;white-space:nowrap}th{color:var(--muted);font-weight:500}
svg text{fill:var(--muted);font-size:11px}
.tip{position:fixed;pointer-events:none;background:#24242c;border:1px solid #3a3a44;border-radius:6px;padding:6px 9px;font-size:12px;display:none;z-index:9}
.tip b{color:#fff}.key{display:inline-block;width:12px;height:2px;vertical-align:middle;margin-right:6px}
.legend{display:flex;gap:14px;font-size:12px;color:var(--muted);margin-bottom:6px;flex-wrap:wrap}
section{display:none}section.active{display:block}
footer{color:var(--muted);font-size:12px;margin-top:24px;border-top:1px solid var(--border);padding-top:10px}
a{color:#c4b5fd}
</style></head><body>
<div class="app"><nav aria-label="Sections"><div class="brand">AWF Ontario</div></nav>
<main>
<div class="filters"><label for="station">Station</label><select id="station"></select><span id="status"></span></div>
<div class="banner" id="banner"></div>
<section id="Overview"></section><section id="Temperature"></section><section id="Precipitation"></section>
<section id="Snowfall"></section><section id="Performance"></section><section id="Data and Sources"></section>
<footer id="footer"></footer>
</main></div><div class="tip" id="tip"></div>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
const P=JSON.parse(document.getElementById('payload').textContent);
const F=P.forecast, E=P.evaluation;
const tabs=["Overview","Temperature","Precipitation","Snowfall","Performance","Data and Sources"];
const el=(t,a={},...kids)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==='text')e.textContent=v;else if(k==='cls')e.className=v;else e.setAttribute(k,v)}kids.forEach(k=>k&&e.appendChild(k));return e};
const S=(t,a={})=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const[k,v]of Object.entries(a))e.setAttribute(k,v);return e};
const fmt=(v,d=1,u='')=>v==null||Number.isNaN(v)?'n/a':(+v).toFixed(d)+u;
const pct=v=>v==null?'n/a':Math.round(v*100)+'%';
const tip=document.getElementById('tip');
function showTip(ev,rows){tip.replaceChildren();rows.forEach(([c,val,lab])=>{const d=el('div');if(c){const k=el('span',{cls:'key'});k.style.background=c;d.appendChild(k)}d.appendChild(el('b',{text:val}));d.appendChild(document.createTextNode(' '+lab));tip.appendChild(d)});tip.style.display='block';tip.style.left=(ev.clientX+14)+'px';tip.style.top=(ev.clientY+10)+'px'}
function hideTip(){tip.style.display='none'}
const nav=document.querySelector('nav');
tabs.forEach((t,i)=>{const b=el('button',{text:t,'aria-selected':'false'});b.onclick=()=>{nav.querySelectorAll('button').forEach(x=>x.setAttribute('aria-selected','false'));b.setAttribute('aria-selected','true');document.querySelectorAll('section').forEach(s=>s.classList.toggle('active',s.id===t));history.replaceState(null,'','#tab='+encodeURIComponent(t))};nav.appendChild(b)});
const start=decodeURIComponent(location.hash.replace(/^#tab=/,''));nav.querySelectorAll('button')[Math.max(0,tabs.indexOf(start))].onclick();
const sel=document.getElementById('station');
F.forecasts.forEach((p,i)=>sel.appendChild(el('option',{value:i,text:p.label+' ('+p.station_name+')'})));
const banner=document.getElementById('banner');
banner.append(el('b',{text:'Experimental. '}),document.createTextNode('Forecasts from the latest well-observed day '),el('b',{text:F.anchor_date}),document.createTextNode(' (anchor). Run '+F.run_id+', checked '+F.checked_at_utc.slice(0,16).replace('T',' ')+' UTC. '+(P.offline_sample?'ARCHIVED SAMPLE, not current weather. ':'')+'Not validated against professional forecasts.'));
const health=P.health||{};document.getElementById('status').append(el('span',{cls:'badge',text:'status: '+(health.status||'unknown')+(health.error_count?(' ('+health.error_count+' source errors)'):'')}));

function card(title,...kids){const c=el('div',{cls:'card'});c.appendChild(el('h2',{text:title}));kids.forEach(k=>k&&c.appendChild(k));return c}
function rows(pairs){const d=el('div');pairs.forEach(([a,b])=>{const r=el('div',{cls:'row'});r.append(el('span',{text:a}),el('span',{text:b}));d.appendChild(r)});return d}
function note(t){return el('div',{cls:'note',text:t})}

// Line chart: observed history + forecast with 80% band. Two series, one axis.
function tempChart(p,obs){
  const W=640,H=260,m={l:40,r:16,t:10,b:28};
  const pts=[];obs.days.forEach(d=>pts.push({date:d.date,tmax:d.tmax_c,tmin:d.tmin_c,kind:'obs'}));
  p.leads.forEach(l=>pts.push({date:l.valid_date,tmax:l.tmax_c,tmin:l.tmin_c,smax:l.tmax_sd_c,smin:l.tmin_sd_c,cmax:l.tmax_climatology_c,cmin:l.tmin_climatology_c,kind:'fc'}));
  const vals=pts.flatMap(q=>[q.tmax,q.tmin,q.tmax!=null&&q.smax?q.tmax+1.28*q.smax:null,q.tmin!=null&&q.smin?q.tmin-1.28*q.smin:null]).filter(v=>v!=null);
  const lo=Math.floor(Math.min(...vals)-1),hi=Math.ceil(Math.max(...vals)+1);
  const x=i=>m.l+i*(W-m.l-m.r)/(pts.length-1),y=v=>m.t+(hi-v)*(H-m.t-m.b)/(hi-lo);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Daily maximum and minimum temperature, observed and forecast'});
  const step=Math.max(1,Math.round((hi-lo)/6));
  for(let v=Math.ceil(lo/step)*step;v<=hi;v+=step){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:y(v),y2:y(v),stroke:v===0?'#4a4a55':'#2a2a33','stroke-width':1}));const t=S('text',{x:m.l-6,y:y(v)+4,'text-anchor':'end'});t.textContent=v+'°';svg.appendChild(t)}
  const fi=pts.findIndex(q=>q.kind==='fc');
  svg.appendChild(S('rect',{x:x(fi)-6,y:m.t,width:W-m.r-x(fi)+6,height:H-m.t-m.b,fill:'#ffffff',opacity:.03}));
  const lab=S('text',{x:x(fi),y:m.t+12});lab.textContent='forecast';svg.appendChild(lab);
  for(const[key,sk,col] of [['tmax','smax','var(--tmax)'],['tmin','smin','var(--tmin)']]){
    const band=pts.map((q,i)=>[i,q]).filter(([i,q])=>q.kind==='fc'&&q[key]!=null&&q[sk]!=null);
    if(band.length){const up=band.map(([i,q])=>`${x(i)},${y(q[key]+1.2816*q[sk])}`),dn=band.slice().reverse().map(([i,q])=>`${x(i)},${y(q[key]-1.2816*q[sk])}`);svg.appendChild(S('polygon',{points:up.concat(dn).join(' '),fill:col,opacity:.16}))}
    const ck=key==='tmax'?'cmax':'cmin';const cl=pts.map((q,i)=>[i,q]).filter(([i,q])=>q[ck]!=null);
    if(cl.length)svg.appendChild(S('polyline',{points:cl.map(([i,q])=>`${x(i)},${y(q[ck])}`).join(' '),fill:'none',stroke:col,'stroke-width':1,'stroke-dasharray':'3 4',opacity:.7}));
    let seg=[];const flush=()=>{if(seg.length>1)svg.appendChild(S('polyline',{points:seg.join(' '),fill:'none',stroke:col,'stroke-width':2,'stroke-linejoin':'round'}));seg=[]};
    pts.forEach((q,i)=>{if(q[key]==null)flush();else seg.push(`${x(i)},${y(q[key])}`)});flush();
    pts.forEach((q,i)=>{if(q.kind==='fc'&&q[key]!=null)svg.appendChild(S('circle',{cx:x(i),cy:y(q[key]),r:4,fill:col,stroke:'#1c1c22','stroke-width':2}))});
  }
  pts.forEach((q,i)=>{if(i%2===0||i===pts.length-1){const t=S('text',{x:x(i),y:H-8,'text-anchor':'middle'});t.textContent=q.date.slice(5);svg.appendChild(t)}});
  const hair=S('line',{y1:m.t,y2:H-m.b,stroke:'#777',opacity:0});svg.appendChild(hair);
  const hit=S('rect',{x:m.l,y:m.t,width:W-m.l-m.r,height:H-m.t-m.b,fill:'transparent'});svg.appendChild(hit);
  hit.addEventListener('pointermove',ev=>{const r=svg.getBoundingClientRect();const px=(ev.clientX-r.left)*W/r.width;const i=Math.max(0,Math.min(pts.length-1,Math.round((px-m.l)/((W-m.l-m.r)/(pts.length-1)))));const q=pts[i];hair.setAttribute('x1',x(i));hair.setAttribute('x2',x(i));hair.setAttribute('opacity',.6);
    const rr=[[null,q.date,q.kind==='fc'?'forecast':'observed'],['var(--tmax)',fmt(q.tmax,1,'°C'),'max'+(q.smax?' ±'+fmt(1.28*q.smax,1):'')],['var(--tmin)',fmt(q.tmin,1,'°C'),'min'+(q.smin?' ±'+fmt(1.28*q.smin,1):'')]];if(q.cmax!=null)rr.push([null,fmt(q.cmax,1)+' / '+fmt(q.cmin,1),'climatology max / min']);showTip(ev,rr)});
  hit.addEventListener('pointerleave',()=>{hideTip();hair.setAttribute('opacity',0)});
  const leg=el('div',{cls:'legend'});[['var(--tmax)','Daily max'],['var(--tmin)','Daily min']].forEach(([c,t])=>{const s=el('span');const k=el('span',{cls:'key'});k.style.background=c;s.append(k,document.createTextNode(t));leg.appendChild(s)});
  leg.appendChild(el('span',{text:'shaded: 80% interval · dashed: trend-aware climatology'}));
  const w=el('div');w.append(leg,svg);return w;
}
function popChart(p){
  const W=640,H=170,m={l:40,r:16,t:10,b:28},n=p.leads.length,bw=(W-m.l-m.r)/n;
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Chance of at least 1 mm of precipitation by day'});
  const y=v=>m.t+(1-v)*(H-m.t-m.b);
  [0,.25,.5,.75,1].forEach(v=>{svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:y(v),y2:y(v),stroke:'#2a2a33'}));const t=S('text',{x:m.l-6,y:y(v)+4,'text-anchor':'end'});t.textContent=Math.round(v*100)+'%';svg.appendChild(t)});
  p.leads.forEach((l,i)=>{const x0=m.l+i*bw+bw*.22,w=bw*.56;
    if(l.pop!=null){const h=y(0)-y(l.pop);const g=S('g');g.appendChild(S('path',{d:`M${x0},${y(0)} v${-Math.max(0,h-4)} q0,-4 4,-4 h${w-8} q4,0 4,4 v${Math.max(0,h-4)} z`,fill:'var(--tmin)'}));
      if(l.pop_climatology!=null)g.appendChild(S('line',{x1:x0-3,x2:x0+w+3,y1:y(l.pop_climatology),y2:y(l.pop_climatology),stroke:'#efeff4','stroke-width':2,'stroke-dasharray':'3 2'}));
      const t=S('text',{x:x0+w/2,y:y(Math.max(l.pop,l.pop_climatology||0))-8,'text-anchor':'middle'});t.textContent=pct(l.pop);t.style.fill='#efeff4';g.appendChild(t);
      const hit=S('rect',{x:m.l+i*bw,y:m.t,width:bw,height:H-m.t-m.b,fill:'transparent'});g.appendChild(hit);
      hit.addEventListener('pointermove',ev=>showTip(ev,[[null,l.valid_date,''],['var(--tmin)',pct(l.pop),'chance of ≥1 mm'],[null,pct(l.pop_climatology),'climatology'],[null,fmt(l.precip_expected_mm,1,' mm'),'analog average amount']]));hit.addEventListener('pointerleave',hideTip);svg.appendChild(g)}
    const t=S('text',{x:x0+w/2,y:H-8,'text-anchor':'middle'});t.textContent=l.valid_date.slice(5);svg.appendChild(t)});
  const w=el('div');w.append(el('div',{cls:'legend',text:'bars: forecast chance of ≥1 mm · dashed tick: climatological chance for the date'}),svg);return w;
}
function mapChart(opt={}){
  const val=opt.value||(s=>s.tmax_anomaly_sd),lim=opt.limit||2.5,focus=opt.focus;
  const st=F.network_state.filter(s=>s.lat!=null);const H=520,pad=26;
  const lats=st.map(s=>s.lat),lons=st.map(s=>s.lon);const la0=Math.min(...lats)-1,la1=Math.max(...lats)+1,lo0=Math.min(...lons)-1,lo1=Math.max(...lons)+1;
  const k=Math.cos((la0+la1)/2*Math.PI/180);const sc=(H-2*pad)/(la1-la0);const W=Math.round(2*pad+(lo1-lo0)*k*sc);
  const x=lo=>pad+(lo-lo0)*k*sc,y=la=>pad+(la1-la)*sc;
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Network stations coloured by maximum temperature anomaly at the anchor date'});
  for(let la=Math.ceil(la0/5)*5;la<=la1;la+=5){svg.appendChild(S('line',{x1:x(lo0),x2:x(lo1),y1:y(la),y2:y(la),stroke:'#25252d'}));const t=S('text',{x:x(lo0)+2,y:y(la)-3});t.textContent=la+'°N';svg.appendChild(t)}
  for(let lo=Math.ceil(lo0/5)*5;lo<=lo1;lo+=5){svg.appendChild(S('line',{x1:x(lo),x2:x(lo),y1:y(la0),y2:y(la1),stroke:'#25252d'}));const t=S('text',{x:x(lo)+2,y:y(la0)-3});t.textContent=(-lo)+'°W';svg.appendChild(t)}
  const col=z=>{if(z==null)return'#3a3a44';const c=Math.max(-lim,Math.min(lim,z))/lim;const a=[0x4a,0x4a,0x52],b=c<0?[0x33,0x8c,0xed]:[0xeb,0x62,0x63],t=Math.abs(c);return`rgb(${a.map((v,i)=>Math.round(v+(b[i]-v)*t)).join(',')})`};
  st.forEach(s=>{const g=S('g');const v=val(s);const r=opt.size?Math.max(4,Math.min(11,4+Math.abs(v||0)/lim*7)):(s.role==='target'?7:5);g.appendChild(S('circle',{cx:x(s.lon),cy:y(s.lat),r,fill:col(v),stroke:s.id===focus?'#ffffff':(s.role==='target'?'#efeff4':'#1c1c22'),'stroke-width':s.id===focus?3:2}));
    const hit=S('circle',{cx:x(s.lon),cy:y(s.lat),r:12,fill:'transparent'});g.appendChild(hit);
    hit.addEventListener('pointermove',ev=>showTip(ev,[[null,s.label,s.role==='target'?'(target)':'(upstream)']].concat(opt.tip?opt.tip(s):[]).concat([[null,fmt(s.tmax_c,1,'°C'),'max'+(s.preliminary?' (preliminary)':'')],[null,s.tmax_anomaly_sd==null?'n/a':(s.tmax_anomaly_sd>0?'+':'')+s.tmax_anomaly_sd+' sd','anomaly'],[null,fmt(s.precip_mm,1,' mm'),'precip']])));hit.addEventListener('pointerleave',hideTip);svg.appendChild(g)});
  const off={'Toronto':[10,12],'London':[-10,14,'end'],'Windsor':[-10,10,'end'],'Barrie':[-10,-4,'end'],'Ottawa':[10,4],'North Bay':[10,-6],'Sudbury':[-10,-8,'end'],'Sault Ste. Marie':[-10,12,'end'],'Timmins':[10,4],'Thunder Bay':[10,12],'Kenora':[-10,-8,'end']};
  st.filter(s=>s.role==='target').forEach(s=>{const o=off[s.label]||[10,4];const t=S('text',{x:x(s.lon)+o[0],y:y(s.lat)+o[1],'text-anchor':o[2]||'start'});t.textContent=s.label;t.style.fill='#cfcfd8';svg.appendChild(t)});
  const w=el('div');w.append(el('div',{cls:'legend',text:opt.legend||('colour: max temperature anomaly on '+F.anchor_date+' (blue colder, grey near normal, red warmer) · ringed: Ontario targets · no boundaries drawn (no verified boundary file)')}),svg);return w;
}
function skillChart(tier){
  const W=640,H=240,m={l:44,r:16,t:12,b:28};const series=[['TMAX','var(--tmax)','Max temp','crps_skill_vs_climatology','crps_skill_ci95_year_resampled'],['TMIN','var(--tmin)','Min temp','crps_skill_vs_climatology','crps_skill_ci95_year_resampled'],['PRECIP_OCCURRENCE','var(--aqua)','Precip ≥1 mm','brier_skill_vs_climatology','brier_skill_ci95_year_resampled']];
  const leads=tier.variables.TMAX.map(l=>l.lead_days);const all=series.flatMap(([k,,, f,c])=>tier.variables[k].flatMap(l=>[l[f],...(l[c]||[])])).filter(v=>v!=null);
  const lo=Math.min(0,Math.floor(Math.min(...all)*10)/10),hi=Math.ceil(Math.max(...all)*10)/10;
  const x=i=>m.l+i*(W-m.l-m.r)/(leads.length-1),y=v=>m.t+(hi-v)*(H-m.t-m.b)/(hi-lo);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Skill versus climatology by lead day'});
  for(let v=lo;v<=hi+1e-9;v+=0.1){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:y(v),y2:y(v),stroke:Math.abs(v)<1e-9?'#55555f':'#2a2a33'}));const t=S('text',{x:m.l-6,y:y(v)+4,'text-anchor':'end'});t.textContent=v.toFixed(1);svg.appendChild(t)}
  leads.forEach((d,i)=>{const t=S('text',{x:x(i),y:H-8,'text-anchor':'middle'});t.textContent='day '+d;svg.appendChild(t)});
  series.forEach(([k,c,name,f,ci])=>{const ls=tier.variables[k];
    const up=ls.map((l,i)=>l[ci]?`${x(i)},${y(l[ci][1])}`:null).filter(Boolean),dn=ls.map((l,i)=>l[ci]?`${x(i)},${y(l[ci][0])}`:null).filter(Boolean).reverse();
    if(up.length)svg.appendChild(S('polygon',{points:up.concat(dn).join(' '),fill:c,opacity:.12}));
    svg.appendChild(S('polyline',{points:ls.map((l,i)=>`${x(i)},${y(l[f])}`).join(' '),fill:'none',stroke:c,'stroke-width':2}));
    ls.forEach((l,i)=>svg.appendChild(S('circle',{cx:x(i),cy:y(l[f]),r:4,fill:c,stroke:'#1c1c22','stroke-width':2})));
});
  const hair=S('line',{y1:m.t,y2:H-m.b,stroke:'#777',opacity:0});svg.appendChild(hair);
  const hit=S('rect',{x:m.l,y:m.t,width:W-m.l-m.r,height:H-m.t-m.b,fill:'transparent'});svg.appendChild(hit);
  hit.addEventListener('pointermove',ev=>{const r=svg.getBoundingClientRect();const px=(ev.clientX-r.left)*W/r.width;const i=Math.max(0,Math.min(leads.length-1,Math.round((px-m.l)/((W-m.l-m.r)/(leads.length-1)))));hair.setAttribute('x1',x(i));hair.setAttribute('x2',x(i));hair.setAttribute('opacity',.6);
    showTip(ev,[[null,'day '+leads[i],'lead']].concat(series.map(([k,c,name,f,ci])=>{const l=tier.variables[k][i];return[c,fmt(l[f],2),name+(l[ci]?' ['+fmt(l[ci][0],2)+', '+fmt(l[ci][1],2)+']':'')]})))});
  hit.addEventListener('pointerleave',()=>{hideTip();hair.setAttribute('opacity',0)});
  const leg=el('div',{cls:'legend'});series.forEach(([k,c,name])=>{const s=el('span');const kk=el('span',{cls:'key'});kk.style.background=c;s.append(kk,document.createTextNode(name));leg.appendChild(s)});leg.appendChild(el('span',{text:'shaded: 95% interval, whole years resampled'}));
  const w=el('div');w.append(leg,svg);return w;
}
function table(head,body){const t=el('table');const tr=el('tr');head.forEach(h=>tr.appendChild(el('th',{text:h})));t.appendChild(tr);body.forEach(r=>{const tr=el('tr');r.forEach(c=>tr.appendChild(el('td',{text:c})));t.appendChild(tr)});return t}

function render(){
  const i=+sel.value||0,p=F.forecasts[i],obs=F.observed_recent[i];const l1=p.leads[0];
  const ov=document.getElementById('Overview');ov.replaceChildren();
  const g=el('div',{cls:'grid'});
  g.append(card(p.label+': next days',table(['Date','Lead','Max °C','Min °C','Precip chance','Clim max/min'],p.leads.map(l=>[l.valid_date+(l.valid_date<F.checked_at_utc.slice(0,10)?' (passed)':''),'day '+l.lead_days,fmt(l.tmax_c),fmt(l.tmin_c),pct(l.pop),fmt(l.tmax_climatology_c)+' / '+fmt(l.tmin_climatology_c)])),note('Model label: experimental. Leads count from the anchor date '+F.anchor_date+', the latest day with enough station reports (Canadian daily reports arrive about two days late). Dates marked passed are kept so they can be verified, not re-forecast.')));
  g.append(card('Summary',rows([['Anchor (latest well-observed day)',F.anchor_date],['Targets reporting at anchor',pct(F.coverage_at_anchor.targets)],['Network reporting at anchor',pct(F.coverage_at_anchor.network)],['Status',(health.status||'unknown')],['Prospective verified cases',String(F.prospective_verification.cases)],['Run',F.run_id]])));
  ov.appendChild(g);const g2=el('div',{cls:'grid'});g2.style.marginTop='14px';g2.append(card('What the network looks like on the anchor day',mapChart()));
  const dr=F.drivers&&F.drivers.lead1_tmax&&F.drivers.lead1_tmax[i];
  if(dr&&dr.available){const by={};dr.stations.forEach(s=>by[s.id]=s);
    const top=dr.stations.slice().sort((a,b)=>Math.abs(b.contribution)-Math.abs(a.contribution)).slice(0,8);
    const lab=id=>(F.network_state.find(s=>s.id===id)||{label:id}).label;
    const lim=Math.max(0.3,...top.map(s=>Math.abs(s.contribution)));
    const sg=n=>(n>=0?'+':'')+n.toFixed(2)+' °C';
    g2.append(card('What is driving '+p.label+"'s day-1 max temperature",mapChart({value:s=>by[s.id]?by[s.id].contribution:null,limit:lim,size:true,focus:p.station_identifier,
      tip:s=>by[s.id]?[[null,sg(by[s.id].contribution),'push on '+p.label+' day-1 max']]:[],
      legend:'colour and size: degrees that the weather at each station today and yesterday adds to (red) or takes from (blue) the forecast anomaly for '+p.label}),
      table(['Contribution','°C'],[['Season and intercept',sg(dr.season_and_intercept)],[p.label+' own recent anomaly',sg(dr.own_recent_anomaly)],['Whole network',sg(dr.network_total)]].concat(top.map(s=>['  '+lab(s.id),sg(s.contribution)])).concat([['Regression forecast anomaly',sg(dr.regression_member_anomaly)]])),
      note('Exact breakdown of the regression member, which the model learned from past days. The published forecast also blends analog days, so it can differ slightly.')))}
  ov.appendChild(g2);
  const te=document.getElementById('Temperature');te.replaceChildren(card(p.label+': temperature',tempChart(p,obs),note('Solid lines up to the forecast region are observations. The interval is the model\'s recent error spread, not a guarantee.')));
  const pr=document.getElementById('Precipitation');pr.replaceChildren(card(p.label+': chance of at least 1 mm',popChart(p),note('Expected amounts are averages of what followed similar past patterns and are experimental. Missing days are never counted as dry.')));
  const sn=document.getElementById('Snowfall');sn.replaceChildren(card('Snowfall',rows(p.leads.map(l=>[l.valid_date,l.frozen_precip_chance_derived==null?'n/a':pct(l.frozen_precip_chance_derived)+' chance of frozen precipitation (derived)'])),note('Snowfall amounts are unavailable: most Ontario target stations are automated and do not report new snowfall. The value shown combines the precipitation chance with the chance that the daily mean temperature is below 0.5 °C. It is not a snowfall amount and has not been verified.')));
}
sel.onchange=render;render();

(function perf(){const pe=document.getElementById('Performance');const full=E&&E.tiers&&E.tiers.full;
  if(!full){pe.appendChild(card('Performance',note('No holdout evaluation file found.')));return}
  pe.appendChild(card('Holdout skill vs trend-aware climatology ('+E.holdout[0]+' to '+E.holdout[1]+')',skillChart(full),note('CRPS skill for temperature, Brier skill for precipitation occurrence. 0 means no better than climatology, 1 means perfect. Retrospective walk-forward with settings frozen on 2010-2014.')));
  const g=el('div',{cls:'grid'});g.style.marginTop='14px';
  const lead=(t,k)=>E.tiers[t].variables[k];
  g.append(card('Mean absolute error, max temperature (°C)',table(['Lead','Model','Climatology','Persistence','No upstream'],lead('full','TMAX').map((l,i)=>['day '+l.lead_days,fmt(l.mae,2),fmt(l.mae_climatology,2),fmt(l.mae_persistence,2),fmt(lead('no_upstream_patterns','TMAX')[i].mae,2)]))));
  g.append(card('Mean absolute error, min temperature (°C)',table(['Lead','Model','Climatology','Persistence','No upstream'],lead('full','TMIN').map((l,i)=>['day '+l.lead_days,fmt(l.mae,2),fmt(l.mae_climatology,2),fmt(l.mae_persistence,2),fmt(lead('no_upstream_patterns','TMIN')[i].mae,2)]))));
  g.append(card('Precipitation ≥1 mm (Brier score, lower is better)',table(['Lead','Model','Climatology','Skill','No upstream'],lead('full','PRECIP_OCCURRENCE').map((l,i)=>['day '+l.lead_days,fmt(l.brier,3),fmt(l.brier_climatology,3),fmt(l.brier_skill_vs_climatology,2),fmt(lead('no_upstream_patterns','PRECIP_OCCURRENCE')[i].brier,3)]))));
  const tr=F.trailing_365_day_walk_forward;if(tr)g.append(card('Trailing 365 days (walk-forward)',table(['Lead','Max MAE','Clim','Min MAE','Clim'],tr.variables.TMAX.map((l,i)=>['day '+l.lead_days,fmt(l.mae,2),fmt(l.mae_climatology,2),fmt(tr.variables.TMIN[i].mae,2),fmt(tr.variables.TMIN[i].mae_climatology,2)]))));
  const pv=F.prospective_verification;g.append(card('Prospective (genuinely issued) forecasts',pv.by_lead&&pv.by_lead.length?table(['Lead','n','Max MAE','Clim'],pv.by_lead.map(l=>['day '+l.lead_days,String(l.n),fmt(l.tmax_mae,2),fmt(l.tmax_mae_climatology,2)])):note('No archived forecast has a verified outcome yet. This tier grows by one issue per day.')));
  pe.appendChild(g)})();
(function data(){const d=document.getElementById('Data and Sources');
  d.appendChild(card('Downloads',(()=>{const x=el('div');[['Forecast JSON',P.links.json],['Forecast CSV',P.links.csv],['Holdout evaluation JSON','../../evidence/daily_holdout_evaluation.json']].forEach(([t,h])=>{const a=el('a',{href:h,text:t});x.append(a,document.createTextNode('  '))});return x})()));
  const g=el('div',{cls:'grid'});g.style.marginTop='14px';
  g.append(card('Network',table(['Station','Role','Max °C at anchor','Anomaly (sd)'],F.network_state.map(s=>[s.label+(s.preliminary?' *':''),s.role,fmt(s.tmax_c),s.tmax_anomaly_sd==null?'n/a':String(s.tmax_anomaly_sd)])),note('* preliminary NWS daily climate report, replaced when GHCN-Daily publishes the quality-controlled value.')));
  g.append(card('Method',rows([['Climatology','harmonic seasonal cycle + linear trend, refit each 1 January on earlier data only'],['Patterns',F.settings.n_components+' network components (fitted '+F.settings.basis_start+' to '+F.settings.basis_end+')'],['Learning','exponentially weighted ridge, forgetting '+F.settings.forgetting+', ridge '+F.settings.ridge],['Analogs',F.settings.analogs+' most similar past days within ±'+F.settings.analog_window_days+' days of season'],['Source errors this run',String(F.source_errors.length)]])));
  d.appendChild(g)})();
document.getElementById('footer').append(document.createTextNode('Data Source: Environment and Climate Change Canada ('),el('a',{href:'https://eccc-msc.github.io/open-data/licence/readme_en/',text:'ECCC Data Services End-use Licence'}),document.createTextNode('). NOAA NCEI GHCN-Daily and NOAA National Weather Service daily climate reports. Not affiliated with or endorsed by ECCC or NOAA. Code: MIT.'));
</script></body></html>
"""


def render(root, offline_sample=False):
    root = Path(root)
    latest = json.loads((root / "outputs/daily/latest.json").read_text(encoding="utf-8"))
    forecast = json.loads((root / latest["json"]).read_text(encoding="utf-8"))
    evaluation_path = root / "evidence/daily_holdout_evaluation.json"
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8")) if evaluation_path.exists() else None
    health_path = root / "outputs/daily/health.json"
    health = json.loads(health_path.read_text(encoding="utf-8")) if health_path.exists() else None
    if evaluation:
        evaluation = {"holdout": evaluation["holdout"], "tiers": evaluation["tiers"]}
    payload = {"forecast": forecast, "evaluation": evaluation, "health": health, "offline_sample": offline_sample,
               "links": {"json": "../../" + latest["json"], "csv": "../../" + latest["csv"]}}
    text = json.dumps(payload, allow_nan=False).replace("</", "<\\/")
    out = root / "outputs/daily/dashboard/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TEMPLATE.replace("__PAYLOAD__", text), encoding="utf-8")
    return out
