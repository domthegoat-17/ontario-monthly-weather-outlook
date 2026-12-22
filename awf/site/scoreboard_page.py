"""Render the accuracy scoreboard as one self-contained HTML page.

Written for a data-literate reader who is not a weather person: one headline story,
plain wording ("forecast made 2 days ahead", never "lead"), and every chart answering
one question. Same look as the daily dashboard (awf/dashboard.py): dark surface, glass
cards, AWF in #0A84FF and the strongest rival in #F76A1C (pair checked with the dataviz
palette validator on the dark surface), every other source in neutral grey with a
direct label. No network requests, no external fonts or scripts; text is inserted with
textContent.
"""

import json
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Scoreboard · AWF</title>
<style>
:root{color-scheme:dark;--text:#f5f5f7;--sub:rgba(235,235,245,.62);--faint:rgba(235,235,245,.32);
--card:rgba(255,255,255,.065);--line:rgba(255,255,255,.09);--awf:#0A84FF;--rival:#F76A1C;--other:rgba(235,235,245,.34);
--ok:#30D158;--warn:#FFD60A;--rain:#64D2FF}
*{box-sizing:border-box}
body{margin:0;color:var(--text);font:15px/1.45 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums;background:#05070d;min-height:100vh}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:radial-gradient(1100px 560px at 12% -10%,rgba(10,132,255,.26),transparent 60%),radial-gradient(900px 520px at 100% 0%,rgba(191,90,242,.18),transparent 60%),#05070d}
.wrap{max-width:1100px;margin:0 auto;padding:22px 22px 48px}
header{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:16px}header>.pill{justify-self:end}
@media (max-width:700px){header{grid-template-columns:1fr auto}header .hnav{grid-column:1/-1;grid-row:2}header .hnav a{flex:1;text-align:center}}
@media (max-width:820px){header>.pill{font-size:12px}}
.brand{font-weight:700;font-size:17px;letter-spacing:-.01em}.brand span{color:var(--sub);font-weight:500}
.hnav{display:flex;gap:4px;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:3px}
.hnav a{color:var(--sub);font-size:13.5px;font-weight:500;padding:5px 13px;border-radius:999px;text-decoration:none;transition:background .2s,color .2s}
.hnav a:hover{color:var(--text);background:rgba(255,255,255,.08);text-decoration:none}
.hnav a[aria-current=page]{background:#f5f5f7;color:#05070d}
.hnav a:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.pill{display:inline-flex;align-items:center;gap:7px;font-size:13px;color:var(--sub);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px}
.dot{width:8px;height:8px;border-radius:50%}

/* Hero */
.hero{position:relative;overflow:hidden;border-radius:30px;padding:34px 36px;display:grid;grid-template-columns:1fr 200px;gap:32px;align-items:center;
background:linear-gradient(150deg,rgba(10,40,90,.85),rgba(12,18,34,.92) 55%,rgba(40,16,60,.85));border:1px solid rgba(255,255,255,.12);
box-shadow:0 20px 60px -20px rgba(0,0,0,.6),inset 0 1px 0 rgba(255,255,255,.18)}
.hero::before{content:"";position:absolute;inset:0;pointer-events:none;
background-image:linear-gradient(rgba(100,210,255,.07) 1px,transparent 1px),linear-gradient(90deg,rgba(100,210,255,.07) 1px,transparent 1px);background-size:32px 32px;
-webkit-mask-image:radial-gradient(ellipse 80% 90% at 75% 40%,#000 20%,transparent 75%);mask-image:radial-gradient(ellipse 80% 90% at 75% 40%,#000 20%,transparent 75%)}
.hero::after{content:"";position:absolute;inset:0;background:radial-gradient(600px 300px at 85% -20%,rgba(255,255,255,.16),transparent 60%);pointer-events:none}
.hero>*{position:relative;z-index:1}
.eyebrow{font-size:12px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:var(--rain)}
.headline{font-size:34px;font-weight:650;letter-spacing:-.025em;line-height:1.12;margin:10px 0 12px;max-width:680px;text-wrap:balance}
.headline em{font-style:normal;color:#64b5ff}
.subline{color:var(--sub);font-size:15.5px;max-width:640px;text-wrap:pretty}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:22px;max-width:680px}
.kpi{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.13);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);border-radius:18px;padding:14px 16px}
.kpi b{display:block;font-size:28px;font-weight:650;letter-spacing:-.03em;line-height:1.1}.kpi b small{font-size:15px;font-weight:500;color:var(--sub);letter-spacing:0}
.kpi span{display:block;font-size:13px;color:var(--sub);margin-top:4px;line-height:1.3}
.foot{font-size:13px;color:var(--faint);margin-top:14px}
.donut{text-align:center}.donut svg{display:block;margin:0 auto}
.donut .dv{font-size:40px;font-weight:650;letter-spacing:-.03em;fill:var(--text)}.donut .dl{font-size:12px;fill:var(--sub)}
.donut .cap{font-size:13px;color:var(--sub);margin-top:8px;text-wrap:balance}

/* Controls */
.controls{position:sticky;top:10px;z-index:5;display:flex;flex-wrap:wrap;align-items:center;gap:10px 18px;margin:16px 0;padding:10px 12px;border-radius:20px;
background:rgba(16,18,26,.78);border:1px solid var(--line);backdrop-filter:blur(18px) saturate(1.4);-webkit-backdrop-filter:blur(18px) saturate(1.4);box-shadow:0 10px 30px -12px rgba(0,0,0,.6)}
.ctl{display:flex;align-items:center;gap:8px;min-width:0}.ctl>label{font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--faint);white-space:nowrap}
.ctl.push{margin-left:auto}
.seg{display:inline-flex;flex-wrap:wrap;background:rgba(255,255,255,.07);border-radius:12px;padding:3px;gap:2px;max-width:100%;overflow-x:auto;scrollbar-width:none}.seg::-webkit-scrollbar{display:none}
.seg button{border:0;background:none;color:var(--sub);font:inherit;font-size:13px;font-weight:600;padding:6px 11px;border-radius:9px;cursor:pointer;transition:background .2s,color .2s;white-space:nowrap}
.seg button:hover:not([aria-pressed=true]):not(:disabled){color:var(--text);background:rgba(255,255,255,.08)}
.seg button[aria-pressed=true]{background:#f5f5f7;color:#05070d}
.seg button:disabled{opacity:.35;cursor:default}
.seg button:focus-visible{outline:2px solid var(--rain);outline-offset:-2px}

/* Cards */
.grid{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px}.grid>*{min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:24px;padding:20px 22px;animation:rise .5s ease both}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.card h2{margin:0;font-size:19px;font-weight:650;letter-spacing:-.015em;line-height:1.25;text-wrap:balance}
.card .what{color:var(--sub);font-size:14px;margin:6px 0 14px;text-wrap:pretty}
.full{grid-column:1/-1}#cities td{white-space:nowrap}
.hide{display:none!important}
.row{display:grid;grid-template-columns:minmax(120px,190px) 1fr 70px;align-items:center;gap:14px;padding:10px 8px;border-top:1px solid var(--line);border-radius:12px;transition:background .2s}
.row:first-of-type{border-top:0}.row:hover{background:rgba(255,255,255,.04)}
.row.me{background:linear-gradient(90deg,rgba(10,132,255,.16),rgba(10,132,255,0) 80%);border-top-color:transparent}
.row .nm{font-weight:600;font-size:14.5px;line-height:1.2}.row .nm small{display:block;color:var(--sub);font-weight:400;font-size:12px;margin-top:3px}
.row .v{text-align:right;font-weight:650;font-size:16px}
.track{position:relative;height:10px;border-radius:5px;background:rgba(255,255,255,.06);overflow:hidden}
.track i{position:absolute;left:0;top:0;bottom:0;border-radius:5px;width:0;transition:width .7s cubic-bezier(.2,.8,.2,1)}
.tag{display:inline-block;font-size:10.5px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:2px 7px;border-radius:6px;margin-left:6px;vertical-align:1px}
.tag.b{background:rgba(10,132,255,.22);color:#9ccbff}.tag.o{background:rgba(247,106,28,.2);color:#ffb48a}
.wl{display:flex;flex-direction:column;gap:4px}
.wr{all:unset;box-sizing:border-box;display:grid;grid-template-columns:minmax(110px,170px) 1fr 92px;align-items:center;gap:12px;padding:9px 10px;border-radius:12px;cursor:pointer;transition:background .2s}
.wr:hover{background:rgba(255,255,255,.05)}.wr[aria-pressed=true]{background:rgba(10,132,255,.13);box-shadow:inset 0 0 0 1px rgba(10,132,255,.55)}
.wr:focus-visible{outline:2px solid var(--rain);outline-offset:1px}
.wr .who{font-weight:600;font-size:14px;line-height:1.2}.wr .who small{display:block;font-weight:400;color:var(--sub);font-size:12px;margin-top:2px}
.wr .bar{height:10px;border-radius:5px;background:rgba(247,106,28,.5);overflow:hidden;position:relative}.wr .bar i{position:absolute;inset:0 auto 0 0;background:var(--awf);width:0;transition:width .8s cubic-bezier(.2,.8,.2,1)}
.wr .bar::after{content:"";position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:rgba(255,255,255,.55)}
.wr .pct{text-align:right;font-weight:650;font-size:16px}.wr .pct small{display:block;font-weight:400;font-size:11.5px;color:var(--sub)}
.cal{display:grid;grid-template-columns:64px 1fr;gap:5px 10px;align-items:center;font-size:12px;color:var(--sub)}
.cal>div:not(.days){white-space:nowrap}
.cal .days{display:grid;grid-template-columns:repeat(31,minmax(0,14px));gap:3px}
.cal .d{aspect-ratio:1;border-radius:3px;background:rgba(255,255,255,.05)}.cal .d.w{background:var(--awf)}.cal .d.l{background:var(--rival)}.cal .d.n{background:rgba(255,255,255,.12)}
.cal .d.x{background:transparent;box-shadow:inset 0 0 0 1.5px rgba(235,235,245,.28)}
.cal .d:hover{outline:2px solid #f5f5f7;outline-offset:1px}
.legend{display:flex;flex-wrap:wrap;gap:16px;font-size:12.5px;color:var(--sub);margin:12px 0 4px}
.key{display:inline-block;width:10px;height:10px;border-radius:3px;vertical-align:-1px;margin-right:6px}
svg text{fill:var(--sub);font-size:12px;font-family:inherit}
.muted{color:var(--sub);font-size:13.5px;text-wrap:pretty}
.note{margin-top:12px}
.empty{display:grid;place-items:center;text-align:center;min-height:160px;color:var(--sub);font-size:14px;border:1px dashed rgba(255,255,255,.12);border-radius:18px;padding:20px}
.empty b{display:block;color:var(--text);font-size:16px;margin-bottom:4px}
.bench{display:grid;grid-template-columns:auto 1fr;gap:18px;align-items:center}
.bench .big{font-size:44px;font-weight:650;letter-spacing:-.03em;line-height:1}.bench .big small{font-size:15px;color:var(--sub);font-weight:500;letter-spacing:0}
.tip{position:fixed;pointer-events:none;background:rgba(30,32,40,.94);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:8px 11px;font-size:12.5px;display:none;z-index:9;box-shadow:0 10px 30px rgba(0,0,0,.45);max-width:320px}
.tip div{display:flex;align-items:center;gap:6px}.tip b{color:#fff}.tip .h{color:var(--sub);margin-bottom:3px}.tip .p{color:var(--text);display:block;white-space:normal}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:8px;border-top:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left;white-space:nowrap}
th{color:var(--sub);font-weight:500;cursor:pointer;user-select:none}th:hover{color:var(--text)}th:focus-visible{outline:2px solid var(--rain);outline-offset:-2px}
tbody tr{transition:background .2s}tbody tr:hover{background:rgba(255,255,255,.04)}
.mbar{display:inline-block;position:relative;width:90px;height:6px;border-radius:3px;background:rgba(255,255,255,.07);vertical-align:middle;margin-left:8px}
.mbar i{position:absolute;top:0;bottom:0;left:0;border-radius:3px;background:var(--awf)}
details{margin-top:16px}details.card{padding:0}summary{cursor:pointer;list-style:none;font-weight:600;font-size:15px;padding:16px 22px}
summary::-webkit-details-marker{display:none}details>summary::after{content:"＋";float:right;color:var(--sub)}details[open]>summary::after{content:"－"}
summary:focus-visible{outline:2px solid var(--rain);outline-offset:-2px;border-radius:24px}
.about{padding:0 22px 18px}.about li{margin:7px 0;color:var(--sub);font-size:14px}
a{color:var(--rain);text-decoration:none}a:hover{text-decoration:underline}
footer{color:var(--faint);font-size:12px;margin-top:22px;text-align:center}footer a{color:var(--sub)}
@media (max-width:900px){.hero{grid-template-columns:1fr;padding:26px 24px}.headline{font-size:27px}.grid{grid-template-columns:minmax(0,1fr)}.ctl.push{margin-left:0}.ctl{flex-direction:column;align-items:flex-start;gap:6px}}
@media (max-width:600px){.wrap{padding:16px 14px 40px}.kpis{grid-template-columns:1fr}.kpi b{font-size:24px}.controls{position:static}.ctl{flex-wrap:wrap}
.row{grid-template-columns:minmax(100px,42%) 1fr 58px;gap:8px}.wr{grid-template-columns:minmax(96px,38%) 1fr 70px;gap:8px}
.cal{grid-template-columns:50px 1fr;gap:4px 8px;font-size:11px}.cal .days{gap:2px;grid-template-columns:repeat(31,minmax(0,16px))}
.mbar{display:none}table{font-size:12.5px}th,td{padding:7px 5px}.bench{grid-template-columns:1fr}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style></head><body>
<div class="wrap">
<header><div class="brand">AWF <span>Ontario</span></div>
<nav class="hnav" aria-label="Pages"><a href="../dashboard/index.html">Forecast</a><a href="index.html" aria-current="page">Scoreboard</a><a href="../../graph/index.html">Weather web</a></nav>
<div class="pill" id="status"></div></header>
<section class="hero" id="hero"></section>
<div class="controls" role="toolbar" aria-label="Scoreboard view">
  <div class="ctl"><label>Compare</label><div class="seg" id="var"></div></div>
  <div class="ctl"><label>Forecast made</label><div class="seg" id="lead"></div></div>
  <div class="ctl push"><label>Data</label><div class="seg" id="mode"></div></div>
</div>
<div class="grid">
  <div class="card" id="board"></div>
  <div class="card" id="wins"></div>
  <div class="card full" id="cal"></div>
  <div class="card full" id="bylead"></div>
  <div class="card full" id="time"></div>
  <div class="card full" id="own"></div>
  <div class="card full" id="published"></div>
  <div class="card" id="bench"></div>
  <div class="card" id="cities"></div>
</div>
<details class="card" id="aboutbox"><summary>How the scoring works</summary><div class="about" id="about"></div></details>
<footer id="footer"></footer>
</div><div class="tip" id="tip" role="status"></div>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
const B=JSON.parse(document.getElementById('payload').textContent);
const el=(t,a={},...kids)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==='text')e.textContent=v;else if(k==='cls')e.className=v;else e.setAttribute(k,v)}kids.forEach(k=>k!=null&&e.appendChild(typeof k==='string'?document.createTextNode(k):k));return e};
const S=(t,a={})=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const[k,v]of Object.entries(a))e.setAttribute(k,v);return e};
const ok=v=>v!=null&&!Number.isNaN(v);
const sgn=(v,d=1)=>{if(!ok(v))return'–';const r=+v.toFixed(d);return(r>0?'+':r<0?'−':'')+Math.abs(r).toFixed(d)};
const mdy=d=>new Date(String(d).slice(0,10)+'T12:00:00').toLocaleDateString('en-CA',{month:'short',day:'numeric',year:'numeric'});
const md=d=>new Date(String(d).slice(0,10)+'T12:00:00').toLocaleDateString('en-CA',{month:'short',day:'numeric'});
const monYr=(y,mo)=>new Date(y,mo-1,15).toLocaleDateString('en-CA',{month:'short'}).replace('.','')+' ’'+String(y).slice(2);
const nice=n=>String(n).replace(/\s*\(Aut\)/i,'').replace(/\s+(Rbg Cs|A Cs|Cda On|Rcs|Cs|Ccg|Airport|A)$/,'');
const tip=document.getElementById('tip');
function showTip(ev,head,rows,para){tip.replaceChildren();if(head)tip.appendChild(el('div',{cls:'h',text:head}));(rows||[]).forEach(([c,val,lab])=>{const d=el('div');const k=el('span',{cls:'key'});k.style.background=c||'transparent';d.append(k,el('b',{text:val}),' '+lab);tip.appendChild(d)});if(para)tip.appendChild(el('span',{cls:'p',text:para}));tip.style.display='block';
  const x=Math.min(ev.clientX+16,innerWidth-tip.offsetWidth-8),y=Math.min(ev.clientY+14,innerHeight-tip.offsetHeight-8);tip.style.left=x+'px';tip.style.top=y+'px'}
const hideTip=()=>{tip.style.display='none'};
function empty(c,title,text){c.appendChild(el('div',{cls:'empty'},el('div',{},el('b',{text:title}),text)))}
function head(c,title,what){c.replaceChildren(el('h2',{text:title}));if(what)c.appendChild(el('p',{cls:'what',text:what}))}

// Names a non-weather reader can follow.
const NAME={awf:'AWF',gem_seamless:'GEM',ecmwf_ifs025:'ECMWF',gfs_seamless:'GFS',consensus:'Average of the three',consensus_bias_corrected:'Corrected average',climatology:'Seasonal normal',model_fraction:'Share of models',model_fraction_calibrated:'Share of models, calibrated',statistical:'AWF own model'};
const WHO={awf:'Blend of the three models, corrected by AWF',gem_seamless:'Environment Canada',ecmwf_ifs025:'European Centre (ECMWF)',gfs_seamless:'US National Weather Service',consensus:'GEM, ECMWF and GFS averaged',consensus_bias_corrected:'Three-model average, recent bias removed',climatology:'Typical value for the date, no forecast',model_fraction:'How many of the three models show rain',model_fraction_calibrated:'The same, turned into a true probability',statistical:'Station reports only, no other forecast'};
const RIVALS=['gem_seamless','ecmwf_ifs025','gfs_seamless','consensus','consensus_bias_corrected','model_fraction_calibrated','model_fraction'];
const SHOWN=['awf','consensus_bias_corrected','consensus','ecmwf_ifs025','gem_seamless','gfs_seamless','model_fraction_calibrated','model_fraction','statistical','climatology'];
const colorHex=(k,best)=>k==='awf'?'#0A84FF':k===best?'#F76A1C':'rgba(235,235,245,.34)';

// State
const live=B.live,rec=B.record;const liveDays=live.issue_days_scored||0,recDays=rec?rec.issue_days_scored:0;
const st={mode:rec&&recDays?'record':'live',v:'tmax',lead:null};
(function(){const h=decodeURIComponent(location.hash.slice(1)).split('/');if(h[0]==='live'||(h[0]==='record'&&rec))st.mode=h[0];if(['tmax','tmin','pop'].includes(h[1]))st.v=h[1];
  if(h[2]&&h[2]!=='near'&&/^[0-7]$/.test(h[2]))st.lead=+h[2];if(st.mode==='record'&&st.lead===7)st.lead=null})();
const book=()=>st.mode==='live'?live:rec;
const metric=()=>st.v==='pop'?'brier':'mae';
const isPop=()=>st.v==='pop';
const unit=v=>isPop()?(ok(v)?v.toFixed(3):'–'):(ok(v)?v.toFixed(2)+'°C':'–');
const unitS=v=>isPop()?(ok(v)?v.toFixed(3):'–'):(ok(v)?v.toFixed(1)+'°':'–');
const whatV=()=>({tmax:'daytime high',tmin:'overnight low',pop:'chance of rain or snow'})[st.v];
const aheadShort=L=>L==null?'1 to 3 days ahead':L===0?'the same day':L+' day'+(L>1?'s':'')+' ahead';
const leadBtn=L=>L==null?'1 to 3 days ahead':L===0?'Same day':L+' day'+(L>1?'s':'');

// Scores for the current view. "1 to 3 days ahead" pools those three, weighted by cases.
function scores(){
  const b=book();if(!b)return null;const V=b.variables[st.v];if(!V)return null;
  const leads=st.lead==null?V.by_lead.filter(x=>x.lead_days>=1&&x.lead_days<=3&&x.n):V.by_lead.filter(x=>x.lead_days===st.lead&&x.n);
  if(!leads.length)return null;const acc={};let n=0;
  leads.forEach(x=>{n+=x.n;for(const[k,s]of Object.entries(x.sources)){const m=s[metric()];if(!ok(m))continue;const w=s.n||x.n;const a=acc[k]=acc[k]||{w:0,m:0,b:0,bw:0,r:0,rw:0};a.w+=w;a.m+=m*w;if(ok(s.bias)){a.b+=s.bias*w;a.bw+=w}if(ok(s.awf_win_rate)){a.r+=s.awf_win_rate*w;a.rw+=w}}});
  const src={};for(const[k,a]of Object.entries(acc))src[k]={m:a.m/a.w,bias:a.bw?a.b/a.bw:null,win:a.rw?a.r/a.rw:null,n:a.w};
  return{n,src};
}
const ranked=r=>r?Object.entries(r.src).filter(([k])=>SHOWN.includes(k)).map(([k,s])=>({k,...s})).sort((a,b)=>a.m-b.m):[];
const bestRival=list=>(list.find(x=>RIVALS.includes(x.k))||{}).k;
const bestSingle=list=>list.filter(x=>['gem_seamless','ecmwf_ifs025','gfs_seamless'].includes(x.k))[0];

// Day-by-day results for the current view (temperature only).
function dayRows(v){const b=book();if(!b)return[];const V=b.variables[v];if(st.lead==null||!V.daily_by_lead)return V.timeline||[];const D=V.daily_by_lead,X=D.by_lead[String(st.lead)];if(!X)return[];
  return D.dates.map((d,i)=>{const o={date:d,n:X.n[i]};for(const k of Object.keys(X)){if(k==='n'||k.endsWith('_n'))continue;const n=(X[k+'_n']||X.n)[i];if(n){o[k+'_sum']=X[k][i];o[k+'_n']=n}}return o}).filter(o=>o.n)}
function dayResult(d,k){const n=d.awf_n||0;if(n<B.min_cases_per_day)return null;const a=d.awf_sum/n;const m=x=>d[x+'_n']?d[x+'_sum']/d[x+'_n']:null;
  if(k==='all_three'){const v=['gem_seamless','ecmwf_ifs025','gfs_seamless'].map(m);if(v.some(x=>x==null))return null;return{a,b:Math.min(...v),win:v.every(x=>a<x)}}
  const b=m(k);if(b==null)return null;return{a,b,win:a<b,tie:a===b}}
function tally(rows,k){let days=0,wins=0;rows.forEach(d=>{const r=dayResult(d,k);if(!r)return;days++;if(r.win)wins++});return{days,wins}}
const WIN_KEYS=[['all_three','All three models at once','Beat GEM, ECMWF and GFS on the same day'],['ecmwf_ifs025','ECMWF','European Centre'],['gem_seamless','GEM','Environment Canada'],['gfs_seamless','GFS','US National Weather Service'],['consensus','Average of the three','GEM, ECMWF and GFS averaged'],['consensus_bias_corrected','Corrected average','The toughest benchmark']];
let winKey='all_three';

// Header pill
(function(){const s=document.getElementById('status');const d=el('span',{cls:'dot'});d.style.background=liveDays?'var(--ok)':'var(--warn)';s.append(d,liveDays?liveDays+' live day'+(liveDays>1?'s':'')+' scored':'Waiting for first live results')})();

// Hero: the one-sentence story, three numbers, and a donut.
function hero(){
  const c=document.getElementById('hero');c.replaceChildren();const left=el('div');
  const b=rec&&recDays?rec:live;const isRec=b===rec;
  // Always the headline view: daytime highs, forecasts 1 to 3 days ahead.
  const V=b.variables.tmax;const rows=V.timeline||[];const t3=tally(rows,'all_three'),tb=tally(rows,'consensus_bias_corrected');
  const leads=V.by_lead.filter(x=>x.lead_days>=1&&x.lead_days<=3&&x.n);
  const avg=k=>{let w=0,m=0;leads.forEach(x=>{const s=x.sources[k];if(s&&ok(s.mae)){w+=s.n;m+=s.mae*s.n}});return w?m/w:null};
  const singles=['gem_seamless','ecmwf_ifs025','gfs_seamless'].map(k=>[k,avg(k)]).filter(x=>ok(x[1])).sort((a,b)=>a[1]-b[1]);
  const a=avg('awf'),best=singles[0];const cities=(V.stations||[]).length;
  left.appendChild(el('div',{cls:'eyebrow',text:'Accuracy scoreboard'}));
  if(!t3.days){
    left.append(el('h1',{cls:'headline',text:'Scores start about two days after the first forecast.'}),el('div',{cls:'subline',text:'Every AWF forecast is saved next to the GEM, ECMWF and GFS forecasts for the same cities, then scored once the real temperatures are published.'}));
    c.appendChild(left);return;
  }
  const main=tb.days?tb:t3,pct=Math.round(main.wins/main.days*100);
  const h=el('h1',{cls:'headline'});h.append(tb.days?'AWF was closer than the corrected average of three leading models on ':'AWF beat the three leading weather models on ',el('em',{text:pct+'% of days'}),'.');
  left.append(h,el('div',{cls:'subline',text:'AWF blends the forecasts from Canada (GEM), Europe (ECMWF) and the US (GFS) and corrects them for '+cities+' Ontario cities. The fair test is a plain average of the three with recent bias removed. Every forecast is scored against the recorded daytime high, same cities, same days'+(isRec?' since '+mdy(rec.record_start||rec.first_issue):'')+'.'}));
  const k=el('div',{cls:'kpis'});const kpi=(big,small,lab)=>k.appendChild(el('div',{cls:'kpi'},el('b',{},big,small?el('small',{text:small}):null),el('span',{text:lab})));
  kpi(t3.wins.toLocaleString(),' / '+t3.days.toLocaleString(),'days AWF beat all three models before any correction');
  if(best&&ok(a))kpi(Math.round((1-a/best[1])*100)+'%','','smaller error than the best single model ('+NAME[best[0]]+')');
  const bar=avg('consensus_bias_corrected');if(ok(a)&&ok(bar))kpi(a.toFixed(2)+'°C','','AWF’s typical miss, against '+bar.toFixed(2)+'°C for the corrected average');
  left.appendChild(k);
  left.appendChild(el('div',{cls:'foot',text:'Forecasts made 1 to 3 days ahead. '+(isRec?rec.cases.toLocaleString()+' forecasts replayed day by day, using only what was known at the time. ':'')+(live.cases||0).toLocaleString()+' live forecasts checked so far, from '+liveDays+' day'+(liveDays===1?'':'s')+'.'}));
  c.appendChild(left);
  // Donut: share of days AWF beat all three.
  const R=70,C=2*Math.PI*R,f=main.wins/main.days;const d=el('div',{cls:'donut'});const svg=S('svg',{viewBox:'0 0 180 180',width:180,height:180,role:'img','aria-label':pct+'% of days won against the '+(tb.days?'corrected average':'three models')});
  svg.appendChild(S('circle',{cx:90,cy:90,r:R,fill:'none',stroke:'rgba(247,106,28,.55)','stroke-width':14}));
  const arc=S('circle',{cx:90,cy:90,r:R,fill:'none',stroke:'#0A84FF','stroke-width':14,'stroke-dasharray':C,'stroke-dashoffset':C,transform:'rotate(-90 90 90)'});arc.style.transition='stroke-dashoffset 1.3s cubic-bezier(.2,.8,.2,1)';svg.appendChild(arc);
  const t1=S('text',{x:90,y:94,'text-anchor':'middle'});t1.setAttribute('class','dv');t1.textContent=pct+'%';const t2=S('text',{x:90,y:116,'text-anchor':'middle'});t2.setAttribute('class','dl');t2.textContent='of days won';svg.append(t1,t2);
  d.append(svg,el('div',{cls:'cap',text:'Blue: AWF closer than the '+(tb.days?'corrected average':'three models')+'. 50% would be a coin flip.'}));c.appendChild(d);
  requestAnimationFrame(()=>requestAnimationFrame(()=>arc.setAttribute('stroke-dashoffset',C*(1-f))));
}

// Controls
function seg(id,items,cur,on){const c=document.getElementById(id);c.replaceChildren();items.forEach(([v,t,dis])=>{const b=el('button',{type:'button',text:t,'aria-pressed':String(v===cur)});if(dis)b.disabled=true;b.onclick=()=>on(v);c.appendChild(b)})}
function controls(){
  seg('var',[['tmax','Daytime highs'],['tmin','Overnight lows'],['pop','Rain or snow']],st.v,v=>{st.v=v;go()});
  seg('lead',[[null,leadBtn(null)],...(st.mode==='live'?[0,1,2,3,4,5,6,7]:[0,1,2,3,4,5,6]).map(L=>[L,leadBtn(L)])],st.lead,v=>{st.lead=v;go()});
  seg('mode',[['record','Since '+(rec?new Date((rec.record_start||rec.first_issue)+'T12:00:00').toLocaleDateString('en-CA',{month:'short',year:'numeric'}):'2025'),!rec],['live','Live only']],st.mode,v=>{st.mode=v;if(v==='record'&&st.lead===7)st.lead=null;go()});
}

// 1. Leaderboard: average miss.
function board(){
  const c=document.getElementById('board');
  head(c,isPop()?'Who calls rain or snow best?':'How far off is each forecast?',isPop()?'Score for the chance of at least 1 mm of rain or snow, forecasts made '+aheadShort(st.lead)+'. 0 would be perfect; lower is better.':'Average gap between the forecast and the recorded '+whatV()+', forecasts made '+aheadShort(st.lead)+'. Shorter bar is better.');
  const r=scores();const list=ranked(r);
  if(!list.length){empty(c,'No scores yet',st.mode==='live'?'Live forecasts are scored about two days after they are made.':'');return}
  const br=bestRival(list);const max=Math.max(...list.map(x=>x.m))*1.03;
  list.forEach(x=>{const row=el('div',{cls:'row'+(x.k==='awf'?' me':'')});const nm=el('div',{cls:'nm'},NAME[x.k]);
    if(x.k==='awf')nm.appendChild(el('span',{cls:'tag b',text:'AWF'}));if(x.k===br)nm.appendChild(el('span',{cls:'tag o',text:'Closest rival'}));
    nm.appendChild(el('small',{text:ok(x.win)?'AWF closer in '+Math.round(x.win*100)+'% of forecasts':WHO[x.k]||''}));
    const tr=el('div',{cls:'track'});const bar=el('i');bar.style.background=colorHex(x.k,br);if(x.k==='awf')bar.style.boxShadow='0 0 14px rgba(10,132,255,.6)';tr.appendChild(bar);
    row.append(nm,tr,el('div',{cls:'v',text:unit(x.m)}));c.appendChild(row);requestAnimationFrame(()=>requestAnimationFrame(()=>bar.style.width=(x.m/max*100)+'%'));
    row.addEventListener('pointermove',ev=>showTip(ev,NAME[x.k]+' · '+(WHO[x.k]||''),[[colorHex(x.k,br),unit(x.m),isPop()?'score':'average miss'],...(ok(x.bias)?[[null,sgn(x.bias,1)+'°C',x.bias>=0?'runs warm on average':'runs cool on average']]:[]),[null,Math.round(x.n).toLocaleString(),'forecasts scored']]));row.addEventListener('pointerleave',hideTip)});
  c.appendChild(el('p',{cls:'muted note',text:Math.round(r.n).toLocaleString()+' forecasts in this view. Hover a row for details.'}));
}

// 2. Win rates against each rival.
function wins(){
  const c=document.getElementById('wins');c.classList.toggle('hide',isPop());if(isPop())return;
  head(c,'How often does AWF win the day?','A day is won when AWF’s forecasts for that date, made '+aheadShort(st.lead)+', were closer on average across all cities. Click a rival to see its days below.');
  const rows=dayRows(st.v);const items=WIN_KEYS.map(([k,n,w])=>({k,n,w,...tally(rows,k)})).filter(x=>x.days);
  if(!items.length){empty(c,'No complete days yet','A day counts once at least '+B.min_cases_per_day+' city forecasts for it are scored.');return}
  if(!items.some(x=>x.k===winKey))winKey=items[0].k;
  const list=el('div',{cls:'wl',role:'group','aria-label':'Choose a rival'});
  items.forEach(x=>{const p=x.wins/x.days;const b=el('button',{cls:'wr',type:'button','aria-pressed':String(x.k===winKey)});const bar=el('div',{cls:'bar'});const fill=el('i');bar.appendChild(fill);
    b.append(el('div',{cls:'who'},'vs '+x.n,el('small',{text:x.w})),bar,el('div',{cls:'pct'},Math.round(p*100)+'%',el('small',{text:x.wins+' of '+x.days+' days'})));
    b.onclick=()=>{winKey=x.k;wins();cal()};list.appendChild(b);requestAnimationFrame(()=>requestAnimationFrame(()=>fill.style.width=(p*100)+'%'))});
  c.appendChild(list);
  c.appendChild(el('p',{cls:'muted note',text:'Blue is the share of days AWF won; the white tick marks 50%, a coin flip.'}));
}

// 3. Calendar: one square per day.
function gapWhy(date){
  if(st.mode==='record'&&rec){const start=rec.record_start||rec.first_issue;const made=new Date(date+'T12:00:00');made.setDate(made.getDate()-(st.lead==null?1:st.lead));
    if(made.toISOString().slice(0,10)<start)return'The record starts with forecasts made on '+mdy(start)+', so no forecast this far ahead exists for this date.';
    const leads=st.lead==null?['1','2','3']:[String(st.lead)];const miss=leads.map(l=>(rec.gaps||{})[l]&&rec.gaps[l][date]).filter(Boolean);
    if(miss.length)return miss[0]+'’s forecast for this date is missing from the public model archive. A day is only scored when all three models are there.'}
  return'Fewer than '+B.min_cases_per_day+' cities had both a forecast and a recorded temperature for this date.'}
function cal(){
  const c=document.getElementById('cal');c.classList.toggle('hide',isPop());if(isPop())return;
  const who=(WIN_KEYS.find(x=>x[0]===winKey)||WIN_KEYS[0]);
  head(c,'Every day, won or lost','Each square is one date. Blue: AWF’s forecasts made '+aheadShort(st.lead)+' were closer than '+(winKey==='all_three'?'all three models':who[1])+'. Orange: they were not.');
  const rows=dayRows(st.v);if(!rows.length){empty(c,'No days yet','');return}
  const byMonth=new Map();rows.forEach(d=>{const k=d.date.slice(0,7);if(!byMonth.has(k))byMonth.set(k,{});byMonth.get(k)[+d.date.slice(8,10)]=d});
  const lastV=book().last_valid||rows[rows.length-1].date;const firstV=rows[0].date;
  const g=el('div',{cls:'cal',role:'img','aria-label':'Calendar of days won and lost'});
  [...byMonth.keys()].sort().reverse().forEach(mk=>{const[y,mo]=mk.split('-').map(Number);const dim=new Date(y,mo,0).getDate();g.appendChild(el('div',{text:monYr(y,mo)}));const row=el('div',{cls:'days'});
    for(let dd=1;dd<=31;dd++){const date=mk+'-'+String(dd).padStart(2,'0');if(dd>dim||date>lastV||(date<firstV&&st.mode==='live')){row.appendChild(el('span'));continue}
      const d=byMonth.get(mk)[dd];const r=d&&dayResult(d,winKey);const sq=el('span',{cls:'d'+(r?(r.win?' w':r.tie?' n':' l'):' x')});
      if(r)sq.addEventListener('pointermove',ev=>showTip(ev,mdy(date)+(r.win?' · AWF won':' · AWF lost'),[['#0A84FF',r.a.toFixed(2)+'°C','AWF average miss'],['#F76A1C',r.b.toFixed(2)+'°C',winKey==='all_three'?'best of GEM, ECMWF, GFS':NAME[winKey]],[null,String(d.n),'city forecasts']]));
      else sq.addEventListener('pointermove',ev=>showTip(ev,mdy(date)+' · not scored',null,gapWhy(date)));
      sq.addEventListener('pointerleave',hideTip);row.appendChild(sq)}
    g.appendChild(row)});
  c.appendChild(g);
  const leg=el('div',{cls:'legend'});[['#0A84FF','AWF won'],['#F76A1C','Rival won'],['transparent','Not scored (hover for why)']].forEach(([col,t])=>{const k=el('span',{cls:'key'});k.style.background=col;if(col==='transparent')k.style.boxShadow='inset 0 0 0 1.5px rgba(235,235,245,.28)';leg.appendChild(el('span',{},k,t))});c.appendChild(leg);
}

// 4. Error by how far ahead the forecast was made.
function bylead(){
  const c=document.getElementById('bylead');
  head(c,'Forecasting further ahead is harder for everyone',(isPop()?'Rain or snow score':'Average miss')+' by how many days ahead the forecast was made. AWF in blue, the closest rival in orange. Click a point to focus the page on that day.');
  const b=book();const V=b&&b.variables[st.v];const L=V?V.by_lead.filter(x=>x.n):[];
  if(L.length<2){empty(c,'Needs at least two forecast days',st.mode==='live'?'Each one fills in as its temperatures are published.':'');return}
  const keys=SHOWN.filter(k=>k!=='climatology'&&L.some(x=>ok(x.sources[k]?.[metric()])));
  const br=bestRival(ranked(scores()));const order=keys.slice().sort((a,b)=>(a==='awf')-(b==='awf')||(a===br)-(b===br));
  const W=Math.max(340,Math.min(1060,c.clientWidth-44)),H=280,m={l:46,r:W<600?120:170,t:14,b:34};
  const vals=L.flatMap(x=>keys.map(k=>x.sources[k]?.[metric()]).filter(ok));const top=isPop()?Math.ceil(Math.max(...vals)*20)/20:Math.ceil(Math.max(...vals)+.2);
  const leads=L.map(x=>x.lead_days),x0=Math.min(...leads),x1=Math.max(...leads);const X=l=>m.l+(l-x0)/(x1-x0)*(W-m.l-m.r),Y=v=>m.t+(top-v)/top*(H-m.t-m.b);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Average miss by days ahead for each forecast'});
  const step=isPop()?0.05:(top>6?2:1);for(let v=0;v<=top+1e-9;v+=step){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v),stroke:v===0?'rgba(255,255,255,.22)':'rgba(255,255,255,.06)'}));const t=S('text',{x:m.l-8,y:Y(v)+4,'text-anchor':'end'});t.textContent=isPop()?v.toFixed(2):v+'°';svg.appendChild(t)}
  const compact=W<640;leads.forEach(l=>{const t=S('text',{x:X(l),y:H-10,'text-anchor':'middle'});t.textContent=l===0?(compact?'0':'Same day'):(compact?String(l):l+(l===1?' day':' days'));svg.appendChild(t)});
  if(compact){const t=S('text',{x:m.l,y:H-10,'text-anchor':'end'});t.textContent='days';t.setAttribute('x',m.l-8);svg.appendChild(t)}
  if(st.lead!=null&&leads.includes(st.lead))svg.appendChild(S('rect',{x:X(st.lead)-20,y:m.t,width:40,height:H-m.t-m.b,rx:8,fill:'rgba(255,255,255,.06)'}));
  else if(st.lead==null&&leads.includes(1)){const hi3=Math.min(3,x1),xa=Math.max(m.l,X(1)-16),xb=Math.min(W-m.r,X(hi3)+16);svg.appendChild(S('rect',{x:xa,y:m.t,width:xb-xa,height:H-m.t-m.b,rx:8,fill:'rgba(255,255,255,.05)'}))}
  const ends=[];
  order.forEach(k=>{const pts=L.filter(x=>ok(x.sources[k]?.[metric()])).map(x=>[X(x.lead_days),Y(x.sources[k][metric()])]);if(!pts.length)return;const col=colorHex(k,br);const main=k==='awf'||k===br;
    const p=S('path',{d:'M'+pts.map(q=>q.join(',')).join(' L'),fill:'none',stroke:col,'stroke-width':main?3:1.5,'stroke-linejoin':'round','stroke-linecap':'round',opacity:main?1:.8});
    p.style.strokeDasharray=2000;p.style.strokeDashoffset=2000;p.style.transition='stroke-dashoffset 1s ease';svg.appendChild(p);requestAnimationFrame(()=>requestAnimationFrame(()=>p.style.strokeDashoffset=0));
    if(main)pts.forEach(q=>svg.appendChild(S('circle',{cx:q[0],cy:q[1],r:4,fill:col,stroke:'#0c0e15','stroke-width':2})));ends.push({k,y:pts[pts.length-1][1],x:pts[pts.length-1][0],main})});
  ends.sort((a,b)=>a.y-b.y);for(let i=1;i<ends.length;i++)if(ends[i].y-ends[i-1].y<14)ends[i].y=ends[i-1].y+14;
  ends.forEach(e=>{const t=S('text',{x:e.x+10,y:e.y+4});t.textContent=W<600?(SHORTN[e.k]||NAME[e.k]):NAME[e.k];t.style.fill=e.main?'#f5f5f7':'rgba(235,235,245,.62)';if(e.main)t.style.fontWeight=600;svg.appendChild(t)});
  const cross=S('line',{y1:m.t,y2:H-m.b,stroke:'rgba(255,255,255,.3)','stroke-dasharray':'3 3',opacity:0});svg.appendChild(cross);
  const hit=S('rect',{x:m.l-20,y:m.t,width:W-m.l-m.r+40,height:H-m.t-m.b,fill:'transparent'});hit.style.cursor='pointer';svg.appendChild(hit);
  const near=ev=>{const r=svg.getBoundingClientRect(),px=(ev.clientX-r.left)*W/r.width;return L.reduce((a,b)=>Math.abs(X(b.lead_days)-px)<Math.abs(X(a.lead_days)-px)?b:a)};
  hit.addEventListener('pointermove',ev=>{const l=near(ev);cross.setAttribute('x1',X(l.lead_days));cross.setAttribute('x2',X(l.lead_days));cross.setAttribute('opacity',1);
    showTip(ev,'Forecasts made '+aheadShort(l.lead_days),keys.filter(k=>ok(l.sources[k]?.[metric()])).sort((a,b)=>l.sources[a][metric()]-l.sources[b][metric()]).map(k=>[colorHex(k,br),unit(l.sources[k][metric()]),NAME[k]]))});
  hit.addEventListener('pointerleave',()=>{cross.setAttribute('opacity',0);hideTip()});
  hit.addEventListener('click',ev=>{const l=near(ev);st.lead=st.lead===l.lead_days?null:l.lead_days;go()});
  c.appendChild(svg);
  if(!isPop()){const cl=L.find(x=>x.lead_days===1)||L[0];const n=cl.sources.climatology;if(n&&ok(n.mae))c.appendChild(el('p',{cls:'muted note',text:'For scale: just guessing the seasonal normal misses by about '+n.mae.toFixed(1)+'°C on any day.'}))}
}

const SHORTN={consensus:'Avg of 3',consensus_bias_corrected:'Corrected avg'};
// 5. Trend over time.
function timeline(){
  const c=document.getElementById('time');c.classList.toggle('hide',isPop());if(isPop())return;
  const win=st.mode==='live'?7:30;
  head(c,'Does the lead hold up over time?','Average miss over the previous '+win+' days, forecasts made '+aheadShort(st.lead)+'. Shaded where AWF is ahead of its closest rival.');
  const T=dayRows(st.v);if(T.length<2){empty(c,'Building up','The trend line starts after two scored days. '+T.length+' so far.');return}
  const keys=['awf','gem_seamless','ecmwf_ifs025','gfs_seamless','consensus','consensus_bias_corrected'].filter(k=>T.some(d=>d[k+'_n']));
  const br=(ranked(scores()).find(x=>keys.includes(x.k)&&x.k!=='awf')||{}).k;
  const roll=T.map((d,i)=>{const w=T.slice(Math.max(0,i-win+1),i+1);const o={date:d.date};keys.forEach(k=>{const s=w.reduce((a,x)=>a+(x[k+'_sum']||0),0),n=w.reduce((a,x)=>a+(x[k+'_n']||0),0);o[k]=n?s/n:null});return o});
  const W=Math.max(340,Math.min(1060,c.clientWidth-44)),H=250,m={l:46,r:W<600?120:160,t:12,b:30};const vals=roll.flatMap(r=>keys.map(k=>r[k]).filter(ok));const lo=Math.max(0,Math.floor(Math.min(...vals)-.3)),hi=Math.ceil(Math.max(...vals)+.3);
  const X=i=>m.l+i/(roll.length-1)*(W-m.l-m.r),Y=v=>m.t+(hi-v)/(hi-lo)*(H-m.t-m.b);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Rolling average miss over time'});
  for(let v=lo;v<=hi;v+=hi-lo>4?1:.5){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v),stroke:'rgba(255,255,255,.06)'}));const t=S('text',{x:m.l-8,y:Y(v)+4,'text-anchor':'end'});t.textContent=v.toFixed(v%1?1:0)+'°';svg.appendChild(t)}
  const every=Math.ceil(roll.length/(W<600?4:8));roll.forEach((r,i)=>{if((i%every===0&&X(roll.length-1)-X(i)>(W<600?60:70))||i===roll.length-1){const t=S('text',{x:X(i),y:H-8,'text-anchor':i===roll.length-1?'end':'middle'});t.textContent=st.mode==='live'?md(r.date):monYr(+r.date.slice(0,4),+r.date.slice(5,7));svg.appendChild(t)}});
  if(br){const pa=roll.map((r,i)=>[X(i),Y(r.awf)]),pb=roll.map((r,i)=>[X(i),Y(r[br])]).reverse();if(pa.every(p=>ok(p[1]))&&pb.every(p=>ok(p[1])))svg.appendChild(S('path',{d:'M'+[...pa,...pb].map(p=>p.join(',')).join(' L')+'Z',fill:'rgba(10,132,255,.10)'}))}
  const order=keys.slice().sort((a,b)=>(a==='awf')-(b==='awf')||(a===br)-(b===br));const ends=[];
  order.forEach(k=>{const pts=roll.map((r,i)=>[X(i),Y(r[k])]).filter(p=>ok(p[1]));if(pts.length<2)return;const main=k==='awf'||k===br;
    svg.appendChild(S('path',{d:'M'+pts.map(p=>p.join(',')).join(' L'),fill:'none',stroke:colorHex(k,br),'stroke-width':main?2.5:1.2,'stroke-linejoin':'round',opacity:main?1:.6}));ends.push({k,x:pts[pts.length-1][0],y:pts[pts.length-1][1],main})});
  ends.sort((a,b)=>a.y-b.y);for(let i=1;i<ends.length;i++)if(ends[i].y-ends[i-1].y<14)ends[i].y=ends[i-1].y+14;
  ends.forEach(e=>{const t=S('text',{x:e.x+10,y:e.y+4});t.textContent=W<600?(SHORTN[e.k]||NAME[e.k]):NAME[e.k];t.style.fill=e.main?'#f5f5f7':'rgba(235,235,245,.62)';if(e.main)t.style.fontWeight=600;svg.appendChild(t)});
  const cross=S('line',{y1:m.t,y2:H-m.b,stroke:'rgba(255,255,255,.3)','stroke-dasharray':'3 3',opacity:0});svg.appendChild(cross);
  const hit=S('rect',{x:m.l,y:m.t,width:W-m.l-m.r,height:H-m.t-m.b,fill:'transparent'});svg.appendChild(hit);
  hit.addEventListener('pointermove',ev=>{const r=svg.getBoundingClientRect(),px=(ev.clientX-r.left)*W/r.width;const i=Math.max(0,Math.min(roll.length-1,Math.round((px-m.l)/(W-m.l-m.r)*(roll.length-1))));cross.setAttribute('x1',X(i));cross.setAttribute('x2',X(i));cross.setAttribute('opacity',1);
    showTip(ev,win+' days to '+mdy(roll[i].date),keys.filter(k=>ok(roll[i][k])).sort((a,b)=>roll[i][a]-roll[i][b]).map(k=>[colorHex(k,br),unit(roll[i][k]),NAME[k]]))});
  hit.addEventListener('pointerleave',()=>{cross.setAttribute('opacity',0);hideTip()});
  c.appendChild(svg);
}

// 6. The toughest benchmark, stated plainly.
function bench(){
  const c=document.getElementById('bench');c.classList.remove('hide');
  const r=scores();const a=r&&r.src.awf,bc=r&&r.src.consensus_bias_corrected;
  const rows=isPop()?[]:dayRows(st.v);const t=tally(rows,'consensus_bias_corrected');
  head(c,'The toughest benchmark','Averaging the three models and removing each one’s recent bias is a simple trick that already beats every single model. It is the bar a new forecast has to clear.');
  c.classList.toggle('hide',!a||!bc);if(!a||!bc)return;
  const d=a.m-bc.m;const w=el('div',{cls:'bench'});
  w.append(el('div',{cls:'big'},t.days?Math.round(t.wins/t.days*100)+'%':(d<0?'Ahead':'Behind'),el('small',{text:t.days?' of days won':''})),
    el('div',{cls:'muted',text:'AWF misses by '+unit(a.m)+' on average against '+unit(bc.m)+' for the corrected average'+(t.days?', and wins '+t.wins+' of '+t.days+' days':'')+'. '+(Math.abs(d)<0.03?'That is close to a tie, so the edge here is small.':d<0?'AWF is ahead, by a smaller margin than against any single model.':'The corrected average is ahead in this view.')}));
  c.appendChild(w);
}

// AWF's own model and the pass mark it has to clear to become the main forecast.
function own(){
  const c=document.getElementById('own'),g=B.own_model_gate;c.classList.toggle('hide',isPop()||!g);if(isPop()||!g)return;
  head(c,'AWF’s own model','This one uses station reports only, with no other forecast as input. It can become the main forecast once it clearly beats the corrected average, for both highs and lows, on at least '+g.min_live_days+' days of live forecasts.');
  const v=g.variables[st.v],s=(v.live_days>=g.min_live_days?v.live:v.record).sources||{};
  const p=ok(v.progress)?Math.max(0,Math.min(1,v.progress)):null;
  if(p!=null){const t=el('div',{cls:'track',role:'img','aria-label':Math.round(p*100)+'% of the way from seasonal normals to the corrected average'});t.style.height='12px';const i=el('i');i.style.background='#0A84FF';i.style.width=(p*100)+'%';t.appendChild(i);c.appendChild(t)}
  c.appendChild(el('p',{cls:'what',text:v.passed?'Passed.':(p!=null?Math.round(p*100)+'% of the way from guessing the seasonal normal to matching the corrected average. ':'')+(s.statistical?'Typical miss '+unit(s.statistical.mae)+', against '+unit(s.consensus_bias_corrected.mae)+' to beat. ':'')+'Live days counted so far: '+v.live_days+'.'}));
}
// Live forecasts exactly as shown to visitors, backup forecasts included.
function published(){
  const c=document.getElementById('published'),x=(live.published||{})[st.v];const show=st.mode==='live'&&!isPop()&&x;c.classList.toggle('hide',!show);if(!show)return;
  const fb=x.by_source.statistical_fallback;head(c,'As published','The comparison above needs all three models. This counts every live forecast visitors saw, 1 to 3 days ahead.');
  c.appendChild(el('p',{cls:'what',text:'All '+x.n.toLocaleString()+' forecasts missed by '+unit(x.mae)+' on average.'+(fb?' '+fb.n+' were backup forecasts, shown when a download failed. Those missed by '+unit(fb.mae)+'.':'')}));
}

// 7. City by city.
let sortKey='edge',sortDir=-1;
function cities(){
  const c=document.getElementById('cities');c.classList.toggle('hide',isPop());if(isPop())return;
  head(c,'City by city','Average miss for each city, forecasts made 1 to 3 days ahead, against the best of GEM, ECMWF and GFS there. Last column: how much closer AWF was, in °C.');
  const S0=(book().variables[st.v].stations||[]);
  let rows=S0.map(s=>{const rv=['gem_seamless','ecmwf_ifs025','gfs_seamless'].filter(k=>ok(s[k])).sort((a,b)=>s[a]-s[b]);return{name:nice(s.label),awf:s.awf,rk:rv[0],rv:s[rv[0]]}}).filter(r=>ok(r.awf)&&ok(r.rv)).map(r=>({...r,edge:r.rv-r.awf}));
  if(!rows.length){empty(c,'No city results yet','They fill in as forecasts are scored.');return}
  const get={name:r=>r.name,awf:r=>r.awf,rv:r=>r.rv,edge:r=>r.edge};rows.sort((a,b)=>{const x=get[sortKey](a),y=get[sortKey](b);return(x<y?-1:x>y?1:0)*sortDir});
  const ext=Math.max(.2,...rows.map(r=>Math.abs(r.edge)));
  const t=el('table');const th=el('tr');[['name','City'],['awf','AWF'],['rv','Best model'],['edge','AWF closer by']].forEach(([k,lab])=>{const e=el('th',{text:lab+(sortKey===k?(sortDir>0?' ↑':' ↓'):''),tabindex:0,'aria-sort':sortKey===k?(sortDir>0?'ascending':'descending'):'none'});
    const f=()=>{sortDir=sortKey===k?-sortDir:(k==='name'?1:-1);sortKey=k;cities();const nt=[...c.querySelectorAll('th')].find(x=>x.textContent.startsWith(lab));if(nt)nt.focus()};e.onclick=f;e.onkeydown=ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();f()}};th.appendChild(e)});
  const thead=el('thead');thead.appendChild(th);t.appendChild(thead);const tb=el('tbody');
  rows.forEach(r=>{const tr=el('tr');[r.name,unitS(r.awf),NAME[r.rk]+' '+unitS(r.rv)].forEach(v=>tr.appendChild(el('td',{text:v})));
    const mt=el('td');const mb=el('span',{cls:'mbar'});const i=el('i');i.style.width=Math.max(0,r.edge)/ext*100+'%';if(r.edge<0)i.style.background='#F76A1C',i.style.width=Math.abs(r.edge)/ext*100+'%';mb.appendChild(i);const es=Math.abs(r.edge).toFixed(1);mt.append((r.edge<0&&es!=='0.0'?'-':'')+es+'°',mb);tr.appendChild(mt);tb.appendChild(tr)});
  t.appendChild(tb);c.appendChild(t);
  const ahead=rows.filter(r=>r.edge>0).length;c.appendChild(el('p',{cls:'muted note',text:'AWF is more accurate in '+ahead+' of '+rows.length+' cities. Click a column to sort.'}));
}

function about(){
  const a=document.getElementById('about');a.replaceChildren();const ul=el('ul');
  ['Every source is scored on exactly the same cities and dates. A forecast only counts when AWF and all three models (GEM, ECMWF, GFS) have one for it.',
   rec?'The record since '+mdy(rec.record_start||rec.first_issue)+' replays AWF day by day using only the data it had on each day, with settings fixed before that date. It covers forecasts up to six days ahead, because no model run old enough to test day 7 fairly is archived.':null,
   'Live only shows forecasts AWF actually published, each saved the moment it was made and never edited afterwards.',
   '"Forecast made 2 days ahead" means a forecast issued two days before the date it predicts. "Same day" is issued during that date, sometimes late in it, so it is the easiest one.',
   'AWF’s own model is given station reports up to the day before, as it usually has live.',
   'A day is won when AWF’s average miss across all cities for that date is smaller than the rival’s.',
   'Recorded temperatures come from Environment and Climate Change Canada stations. Preliminary values are skipped.',
   'Rain or snow is scored on the chance of at least 1 mm (a Brier score: 0 is perfect).'].filter(Boolean).forEach(r=>ul.appendChild(el('li',{text:r})));
  a.appendChild(ul);
  const dl=el('p',{cls:'muted'});dl.append('Data: ',el('a',{href:'scoreboard.json',text:'scoreboard.json'}));a.appendChild(dl);
}

function go(){history.replaceState(null,'','#'+[st.mode,st.v,st.lead==null?'near':st.lead].join('/'));hideTip();controls();board();wins();cal();bylead();timeline();own();published();bench();cities();[['board','wins'],['bench','cities']].forEach(([a,b])=>{const A=document.getElementById(a),Bc=document.getElementById(b);A.classList.toggle('full',Bc.classList.contains('hide'));Bc.classList.toggle('full',A.classList.contains('hide'))})}
hero();go();about();
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(()=>{bylead();timeline()},150)});
document.getElementById('footer').append('Recorded temperatures: Environment and Climate Change Canada. Model forecasts (GEM, ECMWF IFS, GFS): weather data by ',el('a',{href:'https://open-meteo.com/',text:'Open-Meteo.com'}),' (',el('a',{href:'https://creativecommons.org/licenses/by/4.0/',text:'CC BY 4.0'}),'). Experimental, not an official forecast.');
</script></body></html>
"""


def render_page(root, board):
    text = json.dumps(board, allow_nan=False).replace("</", "<\\/")
    out = Path(root) / "outputs/daily/scoreboard/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TEMPLATE.replace("__PAYLOAD__", text), encoding="utf-8")
    return out
