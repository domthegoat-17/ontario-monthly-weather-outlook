"""Render the offline daily dashboard as one self-contained HTML file.

No network requests, no external fonts or scripts. Every number comes from the latest
published daily forecast and the holdout evaluation evidence. Station names and other
text are inserted with textContent.

Since AWF v2 the forecast shown is the correction layer on GEM, ECMWF and GFS; its
accuracy section reads evidence/awf_v2_holdout_test.json and compares against the
three models. The statistical network model's views remain for fallback forecasts.

Design: one scrolling page in the style of a phone weather app. A hero card for the
chosen city, a 7-day list with temperature range bars, a few tiles, a temperature
chart, an interactive regional map (awf/dashboard_map.py) and a short accuracy summary. Method details, the station table
and downloads sit in a collapsed "About" section so nothing honest is removed, only
moved out of the way. Chart colours were checked with the dataviz palette validator
on the dark card surface (#0A84FF, #F76A1C, passing; lines carry direct labels).
"""

import json
from pathlib import Path

from .dashboard_map import inject as inject_map

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ontario Weather · AWF</title>
<style>
:root{color-scheme:dark;--text:#f5f5f7;--sub:rgba(235,235,245,.62);--faint:rgba(235,235,245,.32);
--card:rgba(255,255,255,.065);--line:rgba(255,255,255,.09);--hi:#F76A1C;--lo:#0A84FF;--rain:#64D2FF;--ok:#30D158;--warn:#FFD60A;
--cold:#0A84FF;--warm:#FF453A;--mid:#5b5b63}
*{box-sizing:border-box}
body{margin:0;color:var(--text);font:15px/1.4 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums;
background:#05070d;min-height:100vh}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:radial-gradient(1100px 560px at 12% -10%,rgba(10,132,255,.26),transparent 60%),radial-gradient(900px 520px at 100% 0%,rgba(191,90,242,.18),transparent 60%),#05070d}
.wrap{max-width:1100px;margin:0 auto;padding:22px 22px 48px}
header{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:16px}header>.pill{justify-self:end}
@media (max-width:700px){header{grid-template-columns:1fr auto}header .hnav{grid-column:1/-1;grid-row:2}header .hnav a{flex:1;text-align:center}}
@media (max-width:820px){header>.pill{font-size:12px}}
.brand{font-weight:700;font-size:17px;letter-spacing:-.01em}
.brand span{color:var(--sub);font-weight:500}
.hnav{display:flex;gap:4px;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:3px}
.hnav a{color:var(--sub);font-size:13.5px;font-weight:500;padding:5px 13px;border-radius:999px;text-decoration:none;transition:background .2s,color .2s}
.hnav a:hover{color:var(--text);background:rgba(255,255,255,.08);text-decoration:none}
.hnav a[aria-current=page]{background:#f5f5f7;color:#05070d}
.hnav a:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.morelink{display:inline-block;margin-top:12px;font-weight:600;font-size:14px}
.pill{display:inline-flex;align-items:center;gap:7px;font-size:13px;color:var(--sub);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px}
.dot{width:8px;height:8px;border-radius:50%}
.regions{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 10px;padding:2px 0}
.regions button{flex:none;border:0;background:transparent;color:var(--sub);font:inherit;font-size:13px;font-weight:500;padding:5px 12px;border-radius:999px;cursor:pointer;transition:background .2s,color .2s}
.regions button:hover{color:var(--text);background:rgba(255,255,255,.08)}
.regions button[aria-pressed=true]{background:#f5f5f7;color:#05070d}
.regions button:focus-visible{outline:2px solid var(--rain);outline-offset:-2px}
.regions button .n{opacity:.6;margin-left:5px;font-variant-numeric:tabular-nums}
.scroller{position:relative;margin-bottom:14px}
.cities{display:flex;gap:8px;overflow-x:auto;padding:2px 0;scrollbar-width:none;position:relative;scroll-padding-inline:56px;
-webkit-mask-image:linear-gradient(90deg,transparent 0,#000 var(--fl,0px),#000 calc(100% - var(--fr,0px)),transparent 100%);
mask-image:linear-gradient(90deg,transparent 0,#000 var(--fl,0px),#000 calc(100% - var(--fr,0px)),transparent 100%)}
.arrow{position:absolute;top:50%;transform:translateY(-50%);z-index:2;width:38px;height:38px;border-radius:50%;display:grid;place-items:center;padding:0;cursor:pointer;
color:#f5f5f7;background:rgba(32,34,42,.94);border:1px solid rgba(255,255,255,.18);box-shadow:0 6px 18px rgba(0,0,0,.55);
backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);opacity:0;pointer-events:none;transition:opacity .2s,background .2s}
.arrow.show{opacity:1;pointer-events:auto}
.arrow:hover{background:rgba(58,61,74,.96)}
.arrow:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.arrow.l{left:-8px}.arrow.r{right:-8px}
.cities::-webkit-scrollbar{display:none}
.cities button{flex:none;border:1px solid var(--line);background:var(--card);color:var(--text);font:inherit;font-size:14px;font-weight:500;padding:7px 15px;border-radius:999px;cursor:pointer;transition:background .2s}
.cities button:hover{background:rgba(255,255,255,.12)}
.cities button:focus-visible{outline:2px solid var(--rain);outline-offset:-2px}
.cities button[aria-pressed=true]{background:#f5f5f7;color:#05070d;border-color:#f5f5f7}
.sample{background:#3a2a00;border:1px solid #6b5200;color:#ffe08a;border-radius:14px;padding:10px 14px;margin-bottom:14px;font-weight:500}
.hero{position:relative;overflow:hidden;border-radius:30px;padding:30px 34px;color:#fff;display:grid;grid-template-columns:1fr auto;gap:24px;align-items:end;
box-shadow:0 20px 60px -20px rgba(0,0,0,.6),inset 0 1px 0 rgba(255,255,255,.25)}
.hero::after{content:"";position:absolute;inset:0;background:radial-gradient(600px 300px at 85% -20%,rgba(255,255,255,.28),transparent 60%);pointer-events:none}
.hero>*{position:relative;z-index:1}
.city{font-size:30px;font-weight:600;letter-spacing:-.02em}
.when{font-size:14px;opacity:.85;margin-top:2px}
.big{font-size:112px;font-weight:200;line-height:.95;letter-spacing:-.05em;margin:10px 0 6px;font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI Variable Display","Segoe UI",system-ui,sans-serif}
.hl{font-size:19px;font-weight:600}
.likely{font-size:14px;opacity:.85;margin-top:4px}
.chips{display:flex;flex-direction:column;gap:10px;min-width:180px}
.chip{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.22);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);border-radius:16px;padding:10px 14px}
.chip b{display:block;font-size:22px;font-weight:600;letter-spacing:-.02em}
.chip span{font-size:12.5px;opacity:.88}
.grid{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:16px;margin-top:16px}.grid>*,.tiles>*,.mapwrap>*{min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:24px;padding:18px 20px}
.card h3{margin:0 0 10px;font-size:12px;font-weight:600;letter-spacing:.07em;text-transform:uppercase;color:var(--sub);display:flex;align-items:center;justify-content:space-between;gap:10px}
.full{grid-column:1/-1}
.day{display:grid;grid-template-columns:64px 58px 40px 1fr 40px;align-items:center;gap:12px;padding:11px 0;border-top:1px solid var(--line)}
.day:first-of-type{border-top:0}
.dname{font-size:17px;font-weight:600}
.dpop{font-size:13px;font-weight:600;color:var(--rain);display:flex;align-items:center;gap:3px}
.dlo{text-align:right;color:var(--sub);font-size:17px;font-weight:500}
.dhi{text-align:right;font-size:17px;font-weight:600}
.track{position:relative;height:6px;border-radius:3px;background:rgba(255,255,255,.1)}
.fill{position:absolute;top:0;bottom:0;border-radius:3px}
.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.tile{min-height:150px;display:flex;flex-direction:column}
.tile .v{font-size:36px;font-weight:600;letter-spacing:-.03em;line-height:1.1}
.tile .s{margin-top:auto;color:var(--sub);font-size:13.5px}
.seg{display:inline-flex;background:rgba(255,255,255,.08);border-radius:10px;padding:2px}
.seg button{border:0;background:none;color:var(--sub);font:inherit;font-size:12.5px;font-weight:600;padding:5px 11px;border-radius:8px;cursor:pointer;text-transform:none;letter-spacing:0}
.seg button[aria-pressed=true]{background:rgba(255,255,255,.18);color:var(--text)}
.mapwrap{display:grid;grid-template-columns:1.5fr 1fr;gap:18px;align-items:start}
.inf{display:grid;grid-template-columns:1fr 90px 52px;gap:6px 10px;align-items:center;font-size:14px}
.inf .n{color:var(--text)}.inf .v{text-align:right;font-weight:600}
.ibar{position:relative;height:6px;background:rgba(255,255,255,.08);border-radius:3px}
.ibar i{position:absolute;top:0;bottom:0;border-radius:3px}
.ibar::before{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:var(--faint)}
.scale{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--sub);margin-top:6px}
.scale .g{height:6px;width:140px;border-radius:3px;background:linear-gradient(90deg,var(--cold),var(--mid),var(--warm))}
.lede{font-size:17px;font-weight:500;margin:0 0 4px}
.muted{color:var(--sub);font-size:13.5px}
.legend{display:flex;gap:16px;font-size:12.5px;color:var(--sub);margin:6px 0}
.key{display:inline-block;width:10px;height:10px;border-radius:3px;vertical-align:-1px;margin-right:6px}
svg text{fill:var(--sub);font-size:12px;font-family:inherit}
.tip{position:fixed;pointer-events:none;background:rgba(30,32,40,.94);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:8px 11px;font-size:12.5px;display:none;z-index:9;box-shadow:0 10px 30px rgba(0,0,0,.45)}
.tip b{color:#fff}.tip div{display:flex;align-items:center;gap:6px;white-space:nowrap}
details{margin-top:16px}.about details{margin-top:14px}.about details summary{padding:12px 20px;font-size:14px;color:var(--sub)}.about details table{margin:0 20px;width:calc(100% - 40px)}.about details .muted{margin:8px 20px 0}
summary{cursor:pointer;list-style:none;font-weight:600;font-size:15px;padding:16px 20px}
summary::-webkit-details-marker{display:none}
details>summary::after{content:"＋";float:right;color:var(--sub)}
details[open]>summary::after{content:"－"}
details .card{border-radius:24px}
.about{padding:0 20px 18px}
.kv{display:grid;grid-template-columns:200px 1fr;gap:8px 16px;font-size:14px}
.kv div:nth-child(odd){color:var(--sub)}
table{border-collapse:collapse;width:100%;font-size:13px;margin-top:12px}
th,td{padding:6px 8px;border-top:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left;white-space:nowrap}
th{color:var(--sub);font-weight:500}
a{color:var(--rain);text-decoration:none}a:hover{text-decoration:underline}
footer{color:var(--faint);font-size:12px;margin-top:22px;text-align:center}
footer a{color:var(--sub)}
@media (max-width:820px){.wrap{padding:16px 14px 40px}.grid,.mapwrap{grid-template-columns:minmax(0,1fr)}.pill{font-size:12px}.day{grid-template-columns:48px 54px 34px 1fr 34px;gap:8px}.tile{min-height:130px}.tile .v{font-size:30px}.hero{grid-template-columns:1fr}.chips{flex-direction:row;flex-wrap:wrap}.big{font-size:88px}.kv{grid-template-columns:1fr}}

/* QA pass: consistency with the scoreboard page */
.seg{background:rgba(255,255,255,.07);border-radius:12px;padding:3px;gap:2px}
.seg button{font-size:13px;padding:6px 10px;border-radius:9px;transition:background .2s,color .2s;white-space:nowrap}
.seg button:hover{color:var(--text)}.seg button[aria-pressed=true]{box-shadow:inset 0 1px 0 rgba(255,255,255,.12)}
.seg button:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
summary:focus-visible{outline:2px solid var(--rain);outline-offset:-2px;border-radius:24px}
details.card{padding:0}
.card h3{flex-wrap:wrap}.card h3 .seg{margin:-6px 0}
.tile .s{margin-top:8px}
.legend{flex-wrap:wrap;gap:6px 16px}.legend>span{display:inline-flex;align-items:center;white-space:nowrap}
@media (max-width:820px){.chip{flex:1 1 0;min-width:0}}

/* One tab style across the site: inactive = grey text, hover = faint fill, active = white pill */
.cities button{color:var(--sub)}.cities button:hover{color:var(--text);background:rgba(255,255,255,.08)}
.seg button[aria-pressed=true]{background:#f5f5f7;color:#05070d;box-shadow:none}
.seg button:hover:not([aria-pressed=true]):not(:disabled){color:var(--text);background:rgba(255,255,255,.08)}
</style></head><body>
<div class="wrap">
<header><div class="brand">AWF <span>Ontario</span></div><nav class="hnav" aria-label="Pages"><a href="index.html" aria-current="page">Forecast</a><a href="../scoreboard/index.html">Scoreboard</a><a href="../../graph/index.html">Weather web</a></nav><div class="pill" id="status"></div></header>
<div id="sample"></div>
<nav class="regions" id="regions" aria-label="Region"></nav>
<div class="scroller"><nav class="cities" id="cities" aria-label="City"></nav></div>
<div class="hero" id="hero"></div>
<div class="grid">
  <div class="card" id="week"></div>
  <div class="tiles" id="tiles"></div>
  <div class="card full" id="temp"></div>
  <div class="card full" id="region"></div>
  <div class="card full" id="accuracy"></div>
</div>
<details class="card" id="aboutbox"><summary>About this forecast</summary><div class="about" id="about"></div></details>
<footer id="footer"></footer>
</div><div class="tip" id="tip"></div>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
const P=JSON.parse(document.getElementById('payload').textContent);
const F=P.forecast,E=P.evaluation,V=F.forecast_source==='awf_v2'?P.evaluation_v2:null,health=P.health||{};
const el=(t,a={},...kids)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==='text')e.textContent=v;else if(k==='cls')e.className=v;else e.setAttribute(k,v)}kids.forEach(k=>k&&e.appendChild(typeof k==='string'?document.createTextNode(k):k));return e};
const S=(t,a={})=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const[k,v]of Object.entries(a))e.setAttribute(k,v);return e};
const ok=v=>v!=null&&!Number.isNaN(v);
const deg=v=>{if(!ok(v))return'–';const r=Math.round(v);return(r<0?'−':'')+Math.abs(r)+'°'};
const fmt=(v,d=1,u='')=>{if(!ok(v))return'–';const t=(+v).toFixed(d);return(/^-0?\.?0*$/.test(t)?t.slice(1):t.replace(/^-/,'−'))+u};
const pct=v=>ok(v)?Math.round(v*100)+'%':'–';
const sgn=(v,d=0)=>ok(v)?(v>=0?'+':'−')+Math.abs(v).toFixed(d):'–';
const day=d=>new Date(d+'T12:00:00');
const wk=d=>day(d).toLocaleDateString('en-CA',{weekday:'short'});
const md=d=>day(d).toLocaleDateString('en-CA',{month:'short',day:'numeric'});
const ym=d=>new Date(String(d).slice(0,7)+'-15T12:00:00').toLocaleDateString('en-CA',{month:'short',year:'numeric'});
// "Today" is the viewer's real date, not the day the forecast was made, so an old forecast
// never labels a past day as today. runDay is the local date the forecast was made.
const today=new Date().toLocaleDateString('en-CA');
const runDay=new Date(F.checked_at_utc).toLocaleDateString('en-CA');
const staleDays=Math.round((day(today)-day(runDay))/864e5);
const tip=document.getElementById('tip');
function showTip(ev,rows){tip.replaceChildren();rows.forEach(([c,val,lab])=>{const d=el('div');if(c){const k=el('span',{cls:'key'});k.style.background=c;d.appendChild(k)}d.appendChild(el('b',{text:val}));if(lab)d.appendChild(document.createTextNode(' '+lab));tip.appendChild(d)});tip.style.display='block';const x=Math.max(8,Math.min(ev.clientX+14,innerWidth-tip.offsetWidth-8));let y=ev.clientY+12;if(y+tip.offsetHeight>innerHeight-8)y=ev.clientY-tip.offsetHeight-12;tip.style.left=x+'px';tip.style.top=Math.max(8,y)+'px'}
function hideTip(){tip.style.display='none'}

// Apple-style temperature colour scale, used for range bars and the hero.
const STOPS=[[-25,[94,92,230]],[-10,[10,132,255]],[0,[100,210,255]],[8,[48,209,88]],[18,[255,214,10]],[26,[255,159,10]],[32,[255,69,58]]];
function tcol(t){if(!ok(t))return'#888';if(t<=STOPS[0][0])return`rgb(${STOPS[0][1]})`;for(let i=1;i<STOPS.length;i++){if(t<=STOPS[i][0]){const[a,ca]=STOPS[i-1],[b,cb]=STOPS[i],f=(t-a)/(b-a);return`rgb(${ca.map((v,j)=>Math.round(v+(cb[j]-v)*f)).join(',')})`}}return`rgb(${STOPS[STOPS.length-1][1]})`}
function heroBg(t){
  if(!ok(t))return'linear-gradient(150deg,#1c2a4a,#2c3e6b)';
  if(t<-8)return'linear-gradient(155deg,#1b1464 0%,#3a3fd6 55%,#7b8cff 100%)';
  if(t<2)return'linear-gradient(155deg,#062a6e 0%,#0a6cff 55%,#4fc3ff 100%)';
  if(t<12)return'linear-gradient(155deg,#063f52 0%,#0a8fa8 50%,#38d6c5 100%)';
  if(t<22)return'linear-gradient(155deg,#7a2c05 0%,#e2620a 55%,#ffa51f 100%)';
  return'linear-gradient(155deg,#6e0b2a 0%,#e0322e 55%,#ff8a1f 100%)';
}
function icon(kind){const s=S('svg',{viewBox:'0 0 12 14',width:11,height:13,'aria-hidden':'true'});
  if(kind==='snow'){['M6 1v12','M1 4l10 6','M1 10l10-6'].forEach(d=>s.appendChild(S('path',{d,stroke:'currentColor','stroke-width':1.6,'stroke-linecap':'round'})))}
  else s.appendChild(S('path',{d:'M6 1C6 1 1.5 6.5 1.5 9.2A4.5 4.5 0 0 0 10.5 9.2C10.5 6.5 6 1 6 1Z',fill:'currentColor'}));return s}
function smooth(pts){if(pts.length<2)return pts.length?`M${pts[0][0]},${pts[0][1]}`:'';let d=`M${pts[0][0]},${pts[0][1]}`;for(let i=0;i<pts.length-1;i++){const p0=pts[i-1]||pts[i],p1=pts[i],p2=pts[i+1],p3=pts[i+2]||p2;d+=` C${p1[0]+(p2[0]-p0[0])/6},${p1[1]+(p2[1]-p0[1])/6} ${p2[0]-(p3[0]-p1[0])/6},${p2[1]-(p3[1]-p1[1])/6} ${p2[0]},${p2[1]}`}return d}
// Display names only: drop station-type suffixes from official names, e.g. "Hamilton Rbg Cs" shows as "Hamilton".
const nice=n=>n.replace(/\s*\(Aut\)/i,'').replace(/\s+(Rbg Cs|A Cs|Cda On|Rcs|Cs|Ccg|Airport|A)$/,'').replace(/^Mctavish$/,'McTavish');
function h3(text,right){const h=el('h3',{},el('span',{text}));if(right)h.appendChild(right);return h}

// Header
const st=document.getElementById('status');const when=new Date(health.checked_at||F.checked_at_utc).toLocaleString('en-CA',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const STATUS={ok:['var(--ok)','Up to date'],cached:['var(--ok)','Up to date (saved data)'],degraded:['var(--warn)','Up to date, some sources unavailable'],stale:['var(--warn)','Showing last good forecast']};
const [dc,dtext]=STATUS[health.status]||['var(--faint)','Status unknown'];const dt=el('span',{cls:'dot'});dt.style.background=dc;st.append(dt,dtext);
if(!P.offline_sample&&staleDays>=1){const lastLead=F.forecasts[0].leads.slice(-1)[0].valid_date;
  dt.style.background='var(--warn)';st.lastChild.textContent='Not updated since '+md(runDay);
  document.getElementById('sample').appendChild(el('div',{cls:'sample',text:'This forecast was made on '+wk(runDay)+', '+md(runDay)+' and has not been updated since ('+staleDays+' day'+(staleDays>1?'s':'')+' ago). '+(today>lastLead?'All of its days are now in the past.':'Days before today are hidden.')}))}
if(P.offline_sample)document.getElementById('sample').appendChild(el('div',{cls:'sample',text:'Archived sample, not current weather.'}));

let cur=0;
const cities=document.getElementById('cities');
// Regions (south to north) group the city tabs; forecasts without a region show in one list.
const REG=(F.regions||[]).filter(r=>F.forecasts.some(p=>p.region===r));
const regOf=i=>REG.length?(F.forecasts[i].region||REG[0]):null;
const regBar=document.getElementById('regions');
if(REG.length<2)regBar.remove();
function showRegion(r){
  if(!REG.length)return;
  regBar.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.r===r?'true':'false'));
  [...cities.children].forEach((b,j)=>b.hidden=regOf(j)!==r);
  cities.scrollLeft=0;cities.dispatchEvent(new Event('scroll'));
}
function pick(i,focusTab){
  cur=i;const r=regOf(i);
  if(r&&regBar.querySelector('[aria-pressed=true]')?.dataset.r!==r)showRegion(r);
  cities.querySelectorAll('button').forEach((x,j)=>x.setAttribute('aria-pressed',j===i?'true':'false'));
  history.replaceState(null,'','#'+encodeURIComponent(F.forecasts[i].label));
  showTab(cities.children[i]);render();
}
REG.forEach(r=>{const n=F.forecasts.filter((p,i)=>regOf(i)===r).length;
  const b=el('button',{type:'button','data-r':r,'aria-pressed':'false'},r,el('span',{cls:'n',text:String(n)}));b.dataset.r=r;
  b.onclick=()=>{if(regOf(cur)===r)return;pick(F.forecasts.findIndex((p,i)=>regOf(i)===r))};regBar.appendChild(b)});
F.forecasts.forEach((p,i)=>{const b=el('button',{text:p.label,'aria-pressed':i===0?'true':'false'});b.onclick=()=>pick(i);cities.appendChild(b)});
function showTab(b){if(!b||b.hidden)return;const pad=56,l=b.offsetLeft,r=l+b.offsetWidth,x=cities.scrollLeft,w=cities.clientWidth;if(l-pad<x)cities.scrollTo({left:l-pad,behavior:'smooth'});else if(r+pad>x+w)cities.scrollTo({left:r+pad-w,behavior:'smooth'})}
cities.addEventListener('focusin',e=>{if(e.target.tagName==='BUTTON')showTab(e.target)});
 addEventListener('hashchange',()=>{const i=F.forecasts.findIndex(p=>p.label===decodeURIComponent(location.hash.slice(1)));if(i>=0&&i!==cur)pick(i)});
const want=decodeURIComponent(location.hash.slice(1));const wi=F.forecasts.findIndex(p=>p.label===want);if(wi>0){cur=wi;cities.querySelectorAll('button').forEach((x,j)=>x.setAttribute('aria-pressed',j===wi?'true':'false'))}
showRegion(regOf(cur));
// Carousel arrows: round buttons that appear only when there is more to scroll that way.
(function(){
  const box=cities.parentElement;
  const arrow=(cls,label,d)=>{const b=el('button',{cls:'arrow '+cls,'aria-label':label,type:'button',tabindex:'-1'});const s=S('svg',{viewBox:'0 0 16 16',width:16,height:16,'aria-hidden':'true'});s.appendChild(S('path',{d,fill:'none',stroke:'currentColor','stroke-width':2,'stroke-linecap':'round','stroke-linejoin':'round'}));b.appendChild(s);box.appendChild(b);return b};
  const L=arrow('l','Previous cities','M10 3L5 8l5 5'),R=arrow('r','More cities','M6 3l5 5-5 5');
  const update=()=>{const max=cities.scrollWidth-cities.clientWidth,x=cities.scrollLeft,canL=x>2,canR=x<max-2;
    L.classList.toggle('show',canL);R.classList.toggle('show',canR);cities.style.setProperty('--fl',canL?'56px':'0px');cities.style.setProperty('--fr',canR?'56px':'0px')};
  const bs=()=>[...cities.children];
  R.onclick=()=>{const x=cities.scrollLeft,w=cities.clientWidth,t=bs().find(b=>b.offsetLeft+b.offsetWidth>x+w-56);if(t)cities.scrollTo({left:t.offsetLeft-56,behavior:'smooth'})};
  L.onclick=()=>{const x=cities.scrollLeft,w=cities.clientWidth,t=bs().filter(b=>b.offsetLeft<x+56).pop();if(t)cities.scrollTo({left:Math.max(0,t.offsetLeft+t.offsetWidth+56-w),behavior:'smooth'})};
  cities.addEventListener('scroll',update,{passive:true});addEventListener('resize',update);
  const sel=cities.children[cur];if(sel&&cur>0)cities.scrollLeft=sel.offsetLeft-(cities.clientWidth-sel.offsetWidth)/2;
  update();
})();

const MODELS=[['gem_seamless','GEM'],['ecmwf_ifs025','ECMWF'],['gfs_seamless','GFS']];
function upcoming(p){const u=p.leads.filter(l=>l.valid_date>=today);return u.length?u:p.leads}

function hero(p){
  const h=document.getElementById('hero');h.replaceChildren();const l=upcoming(p)[0];
  h.style.background=heroBg(l.tmax_c);
  const isToday=l.valid_date===today;
  const left=el('div',{},el('div',{cls:'city',text:p.label}),el('div',{cls:'when',text:(isToday?'Today':wk(l.valid_date))+', '+md(l.valid_date)}),
    el('div',{cls:'big',text:deg(l.tmax_c)}),el('div',{cls:'hl',text:'H:'+deg(l.tmax_c)+'  L:'+deg(l.tmin_c)}));
  if(ok(l.tmax_sd_c))left.appendChild(el('div',{cls:'likely',text:'High likely between '+deg(l.tmax_c-1.2816*l.tmax_sd_c)+' and '+deg(l.tmax_c+1.2816*l.tmax_sd_c)}));
  const diff=l.tmax_c-l.tmax_climatology_c;
  const chips=el('div',{cls:'chips'});
  const chip=(v,s)=>el('div',{cls:'chip'},el('b',{text:v}),el('span',{text:s}));
  chips.append(chip(sgn(diff)+'°',Math.abs(diff)<1?'near normal':(diff>0?'warmer than normal':'colder than normal')),
    chip(pct(l.pop),'chance of rain or snow'));
  h.append(left,chips);
}

function week(p){
  const w=document.getElementById('week');w.replaceChildren(h3('7-day forecast'));
  const ls=upcoming(p);const lo=Math.min(...ls.map(l=>l.tmin_c).filter(ok)),hi=Math.max(...ls.map(l=>l.tmax_c).filter(ok));const span=Math.max(1,hi-lo);
  ls.forEach(l=>{
    const r=el('div',{cls:'day'});r.append(el('div',{cls:'dname',text:l.valid_date===today?'Today':wk(l.valid_date)}));
    const pp=el('div',{cls:'dpop'});
    if(ok(l.pop)&&l.pop>=0.2){const snow=ok(l.frozen_precip_chance_derived)&&l.frozen_precip_chance_derived>=l.pop/2;pp.append(icon(snow?'snow':'rain'),pct(l.pop))}
    r.append(pp,el('div',{cls:'dlo',text:deg(l.tmin_c)}));
    const tr=el('div',{cls:'track'});
    if(ok(l.tmin_c)&&ok(l.tmax_c)){const f=el('div',{cls:'fill'});f.style.left=((l.tmin_c-lo)/span*100)+'%';f.style.width=Math.max(4,(l.tmax_c-l.tmin_c)/span*100)+'%';f.style.background=`linear-gradient(90deg,${tcol(l.tmin_c)},${tcol(l.tmax_c)})`;tr.appendChild(f)}
    r.append(tr,el('div',{cls:'dhi',text:deg(l.tmax_c)}));
    r.addEventListener('pointermove',ev=>showTip(ev,[[null,md(l.valid_date),''],[null,fmt(l.tmax_c,1,'°'),'high'+(ok(l.tmax_sd_c)?' ±'+fmt(1.2816*l.tmax_sd_c,1):'')],[null,fmt(l.tmin_c,1,'°'),'low'+(ok(l.tmin_sd_c)?' ±'+fmt(1.2816*l.tmin_sd_c,1):'')],[null,pct(l.pop),'chance of 1 mm or more'],[null,deg(l.tmax_climatology_c)+' / '+deg(l.tmin_climatology_c),'normal high / low']].concat(MODELS.filter(([k])=>ok(l[k+'_tmax_c'])).map(([k,n])=>[null,deg(l[k+'_tmax_c']),n+' raw high'])).concat(l.source==='statistical_fallback'?[[null,'','station-network model only']]:[])));
    r.addEventListener('pointerleave',hideTip);w.appendChild(r)});
}

function tiles(p){
  const t=document.getElementById('tiles');t.replaceChildren();const l=upcoming(p)[0];
  const tile=(name,v,s)=>el('div',{cls:'card tile'},h3(name),el('div',{cls:'v',text:v}),el('div',{cls:'s',text:s}));
  t.append(tile('Normal',deg(l.tmax_climatology_c)+' / '+deg(l.tmin_climatology_c),'Typical high and low for '+md(l.valid_date)+', with the warming trend'));
  t.append(tile('Precipitation',pct(l.pop),ok(l.precip_expected_mm)?'Chance of 1 mm or more. '+(l.source==='awf_v2'?'Expected about ':'Similar past days averaged ')+fmt(l.precip_expected_mm,1)+' mm':'Chance of 1 mm or more'));
  t.append(tile('Snow',pct(l.frozen_precip_chance_derived),'Chance of snow or other frozen precipitation (estimate)'));
  const cs=P.city_scores&&P.city_scores.tmax[p.station_identifier];
  if(cs&&cs.n>=300){t.append(tile('Accuracy','±'+fmt(cs.awf,1)+'°','Typical miss in '+p.label+'\'s daily high, 1 to 3 days ahead, every day since '+ym(P.city_scores.since)));return}
  if(V){const a=V.TMAX.find(r=>r.lead_days===1);t.append(tile('Accuracy','±'+fmt(a.awf_v2_mae,1)+'°','Typical error in tomorrow\'s high on test days never used to build the model ('+ym(V.period[0])+' to '+ym(V.period[1])+')'));return}
  const a=E&&E.tiers&&E.tiers.full?E.tiers.full.variables.TMAX[0]:null;
  t.append(tile('Accuracy',a?'±'+fmt(a.mae,1)+'°':'–',a?'Typical error in tomorrow\'s high, tested on '+E.holdout[0].slice(0,4)+' to '+E.holdout[1].slice(0,4):'No test results found'));
}

function tempChart(p){
  const c=document.getElementById('temp');c.replaceChildren(h3('Temperature, past 2 weeks and next 7 days'));
  const obs=F.observed_recent[cur].days;const W=Math.max(320,Math.min(1060,c.clientWidth-40)),H=W<600?240:300,m={l:38,r:56,t:16,b:30};
  const pts=obs.map(d=>({date:d.date,hi:d.tmax_c,lo:d.tmin_c,fc:false})).concat(p.leads.map(l=>({date:l.valid_date,hi:l.tmax_c,lo:l.tmin_c,shi:l.tmax_sd_c,slo:l.tmin_sd_c,fc:true})));
  const vals=pts.flatMap(q=>[q.hi,q.lo,ok(q.shi)?q.hi+1.2816*q.shi:null,ok(q.slo)?q.lo-1.2816*q.slo:null]).filter(ok);
  const lo=Math.floor(Math.min(...vals)-1),hi=Math.ceil(Math.max(...vals)+1);
  const x=i=>m.l+i*(W-m.l-m.r)/(pts.length-1),y=v=>m.t+(hi-v)*(H-m.t-m.b)/(hi-lo);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Daily high and low temperature, observed and forecast'});
  const defs=S('defs');[['ghi','#F76A1C'],['glo','#0A84FF']].forEach(([id,col])=>{const g=S('linearGradient',{id,x1:0,x2:0,y1:0,y2:1});g.append(S('stop',{offset:'0','stop-color':col,'stop-opacity':.38}),S('stop',{offset:'1','stop-color':col,'stop-opacity':.08}));defs.appendChild(g)});svg.appendChild(defs);
  const step=Math.max(2,Math.round((hi-lo)/5/2)*2||2);
  for(let v=Math.ceil(lo/step)*step;v<=hi;v+=step){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:y(v),y2:y(v),stroke:v===0?'rgba(255,255,255,.22)':'rgba(255,255,255,.07)'}));const t=S('text',{x:m.l-8,y:y(v)+4,'text-anchor':'end'});t.textContent=v+'°';svg.appendChild(t)}
  const ti=pts.findIndex(q=>q.date===today);
  if(ti>=0){svg.appendChild(S('line',{x1:x(ti),x2:x(ti),y1:m.t,y2:H-m.b,stroke:'rgba(255,255,255,.35)','stroke-dasharray':'2 4'}));const t=S('text',{x:x(ti),y:m.t-3,'text-anchor':'middle'});t.textContent='Today';t.style.fill='#f5f5f7';svg.appendChild(t)}
  const fi=pts.findIndex(q=>q.fc);
  for(const[key,sk,col,grad,name] of [['hi','shi','#F76A1C','ghi','High'],['lo','slo','#0A84FF','glo','Low']]){
    const band=pts.map((q,i)=>[i,q]).filter(([i,q])=>q.fc&&ok(q[key])&&ok(q[sk]));
    if(band.length>1){const up=band.map(([i,q])=>[x(i),y(q[key]+1.2816*q[sk])]),dn=band.map(([i,q])=>[x(i),y(q[key]-1.2816*q[sk])]).reverse();svg.appendChild(S('path',{d:smooth(up)+' L'+smooth(dn).slice(1)+' Z',fill:`url(#${grad})`}))}
    // Observed days: faded, split at missing days. Forecast: bright, joined to the last observation.
    const draw=(seg,f)=>{if(seg.length>1)svg.appendChild(S('path',{d:smooth(seg),fill:'none',stroke:col,'stroke-width':f?3:2,opacity:f?1:.55,'stroke-linecap':'round'}))};
    // Days a station did not report are bridged with a faint dotted line, so the chart
    // stays connected without presenting those days as measured.
    const bridge=(a,b)=>svg.appendChild(S('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:col,'stroke-width':1.5,opacity:.4,'stroke-dasharray':'2 5','stroke-linecap':'round'}));
    let seg=[],prev=null;pts.slice(0,fi<0?pts.length:fi).forEach((q,i)=>{if(ok(q[key])){const pt=[x(i),y(q[key])];if(prev&&prev.i<i-1){draw(seg,false);seg=[];bridge(prev.pt,pt)}seg.push(pt);prev={i,pt}}});draw(seg,false);
    const fpts=pts.slice(fi).map((q,j)=>ok(q[key])?{i:fi+j,pt:[x(fi+j),y(q[key])]}:null).filter(Boolean);
    if(prev&&fpts.length&&prev.i<fpts[0].i-1)bridge(prev.pt,fpts[0].pt);
    draw((prev&&fpts.length&&prev.i===fpts[0].i-1?[prev.pt]:[]).concat(fpts.map(f=>f.pt)),true);
    pts.forEach((q,i)=>{if(q.fc&&ok(q[key]))svg.appendChild(S('circle',{cx:x(i),cy:y(q[key]),r:4.5,fill:col,stroke:'#141822','stroke-width':2}))});
    const last=pts.length-1;if(ok(pts[last][key])){const t=S('text',{x:x(last)+10,y:y(pts[last][key])+4});t.textContent=name;t.style.fill='#f5f5f7';t.style.fontWeight=600;svg.appendChild(t)}
  }
  const stride=Math.max(2,Math.ceil(pts.length*72/W));pts.forEach((q,i)=>{if(i%stride===(pts.length-1)%stride){const t=S('text',{x:x(i),y:H-8,'text-anchor':'middle'});t.textContent=md(q.date);svg.appendChild(t)}});
  const hair=S('line',{y1:m.t,y2:H-m.b,stroke:'rgba(255,255,255,.5)',opacity:0});svg.appendChild(hair);
  const hit=S('rect',{x:m.l,y:m.t,width:W-m.l-m.r,height:H-m.t-m.b,fill:'transparent'});svg.appendChild(hit);
  hit.addEventListener('pointermove',ev=>{const r=svg.getBoundingClientRect();const px=(ev.clientX-r.left)*W/r.width;const i=Math.max(0,Math.min(pts.length-1,Math.round((px-m.l)/((W-m.l-m.r)/(pts.length-1)))));const q=pts[i];hair.setAttribute('x1',x(i));hair.setAttribute('x2',x(i));hair.setAttribute('opacity',1);
    showTip(ev,[[null,md(q.date),q.fc?(q.date<today?'forecast (no report yet)':'forecast'):'observed'],['#F76A1C',fmt(q.hi,1,'°'),'high'+(ok(q.shi)?' ±'+fmt(1.2816*q.shi,1):'')],['#0A84FF',fmt(q.lo,1,'°'),'low'+(ok(q.slo)?' ±'+fmt(1.2816*q.slo,1):'')]])});
  hit.addEventListener('pointerleave',()=>{hideTip();hair.setAttribute('opacity',0)});
  c.append(svg,el('div',{cls:'muted',text:'Faded lines are what happened; dotted where a station sent no report. Shading shows where the forecast will land 8 times out of 10.'}));
}

__MAP_JS__
let regionMode='now';
function region(p){
  const c=document.getElementById('region');c.replaceChildren();
  const dv=F.drivers&&F.drivers.awf_v2_lead1_tmax&&F.drivers.awf_v2_lead1_tmax[p.station_identifier];
  const dr=dv?{available:true}:(F.drivers&&F.drivers.lead1_tmax&&F.drivers.lead1_tmax[cur]);const l1=p.leads[0];
  const seg=el('div',{cls:'seg'});[['now','Conditions'],['why','What\'s driving it']].forEach(([k,t])=>{const b=el('button',{text:t,'aria-pressed':regionMode===k?'true':'false'});b.onclick=()=>{regionMode=k;region(p)};seg.appendChild(b)});
  c.appendChild(h3('Across the region',dr&&dr.available?seg:null));
  const wrap=el('div',{cls:'mapwrap'});
  if(regionMode==='why'&&dv){
    wrap.appendChild(mapSvg(s=>s.tmax_anomaly_sd,2.5,p.station_identifier));
    const side=el('div');const tm=dv.terms;const grp=[['Local correction AWF learned',0]];
    const parts={};MODELS.forEach(([k,n])=>parts[n]=(tm[k]||0)+(tm[k+'_other_variable']||0));
    let adj=0;Object.entries(tm).forEach(([k,v])=>{if(!MODELS.some(([m])=>k===m||k===m+'_other_variable'))adj+=v});grp[0][1]=adj;
    const rows=MODELS.map(([k,n])=>[n+' (said '+deg(dv.raw_models_c[k])+')',parts[n]]).concat(grp);
    side.appendChild(el('p',{cls:'lede',text:'How AWF built '+(dv.valid_date<today?'the high for '+wk(dv.valid_date)+', '+md(dv.valid_date)+' (a past day)':(dv.valid_date===today?'today\'s high':wk(dv.valid_date)+'\'s high'))+' for '+p.label}));
    side.appendChild(el('div',{cls:'muted',text:'Starts from the normal high of '+deg(dv.climatology_c)+'. Each bar is the degrees that part adds or takes away, using weights AWF learned from how each model has done here lately.'}));
    const g=el('div',{cls:'inf'});g.style.marginTop='14px';const Lm=Math.max(0.5,...rows.map(r=>Math.abs(r[1])));
    rows.forEach(([n,v])=>{const b=el('div',{cls:'ibar'});const i=el('i');const w=Math.abs(v)/Lm*50;i.style.width=w+'%';i.style.left=(v>=0?50:50-w)+'%';i.style.background=v>=0?'var(--warm)':'var(--cold)';b.appendChild(i);g.append(el('div',{cls:'n',text:n}),b,el('div',{cls:'v',text:sgn(v,1)+'°'}))});
    side.appendChild(g);
    side.appendChild(el('div',{cls:'muted',text:'Normal '+deg(dv.climatology_c)+' plus these parts gives '+deg(dv.forecast_c)+'. The map shows how today\'s highs compared with normal across the region.'})).style.marginTop='14px';
    wrap.appendChild(side);
  }else if(regionMode==='why'&&dr&&dr.available){
    const by={};dr.stations.forEach(s=>by[s.id]=s);const name=id=>nice((F.network_state.find(s=>s.id===id)||{label:id}).label);
    const top=dr.stations.slice().sort((a,b)=>Math.abs(b.contribution)-Math.abs(a.contribution)).slice(0,7);const lim=Math.max(0.3,...top.map(s=>Math.abs(s.contribution)));
    wrap.appendChild(mapSvg(s=>by[s.id]?by[s.id].contribution:null,lim,p.station_identifier));
    const side=el('div');side.appendChild(el('p',{cls:'lede',text:'Why '+p.label+'\'s high is '+(dr.regression_member_anomaly>=0?'above':'below')+' normal '+(l1.valid_date===today?'today':'on '+wk(l1.valid_date)+', '+md(l1.valid_date))}));
    side.appendChild(el('div',{cls:'muted',text:'Degrees that each place\'s recent weather adds or takes away.'}));
    const g=el('div',{cls:'inf'});g.style.marginTop='14px';const all=[[p.label+'\'s own recent weather',dr.own_recent_anomaly]].concat(top.map(s=>[name(s.id),s.contribution]));const L=Math.max(lim,Math.abs(dr.own_recent_anomaly));
    all.forEach(([n,v])=>{const b=el('div',{cls:'ibar'});const i=el('i');const w=Math.abs(v)/L*50;i.style.width=w+'%';i.style.left=(v>=0?50:50-w)+'%';i.style.background=v>=0?'var(--warm)':'var(--cold)';b.appendChild(i);g.append(el('div',{cls:'n',text:n}),b,el('div',{cls:'v',text:sgn(v,1)+'°'}))});
    side.appendChild(g);
    side.appendChild(el('div',{cls:'muted',text:'All '+dr.stations.length+' stations together: '+sgn(dr.network_total,1)+'°. This shows what the model learned from past days, not proof of cause.'})).style.marginTop='14px';
    wrap.appendChild(side);
  }else{
    wrap.appendChild(mapSvg(s=>s.tmax_anomaly_sd,2.5,p.station_identifier));
    const side=el('div');const n=F.network_state.filter(s=>ok(s.tmax_anomaly_sd));const warm=n.filter(s=>s.tmax_anomaly_sd>0.5).length,cold=n.filter(s=>s.tmax_anomaly_sd<-0.5).length;
    side.append(el('p',{cls:'lede',text:'Highs on '+md(F.anchor_date)+' compared with normal'}),el('div',{cls:'muted',text:warm+' stations were warmer than normal, '+cold+' colder, across '+n.length+' stations from the Prairies to Quebec and the US Midwest. Weather here often reaches Ontario a day or two later.'}));
    const sc=el('div',{cls:'scale'},'Colder',el('span',{cls:'g'}),'Warmer');sc.style.marginTop='14px';side.appendChild(sc);
    wrap.appendChild(side);
  }
  c.appendChild(wrap);
}

function accuracyV2(c){
  const T=V.TMAX.filter(r=>r.lead_days<=6),R=V.PRECIP_OCCURRENCE.filter(r=>r.lead_days<=6);const d1=T.find(r=>r.lead_days===1);
  const vsC=Math.round((1-d1.awf_v2_mae/d1.climatology_mae)*100),vsM=Math.round((1-d1.awf_v2_mae/d1.bias_corrected_consensus_mae)*100);
  c.appendChild(el('p',{cls:'lede',text:'Tomorrow\'s high misses by '+fmt(d1.awf_v2_mae,1)+'° on average, '+vsC+'% closer than normal temperatures and '+(vsM>=0?vsM+'% closer than':Math.abs(vsM)+'% further off than')+' the three models averaged with their recent bias removed.'}));
  const r1=R.find(r=>r.lead_days===1);
  c.appendChild(el('div',{cls:'muted',text:(r1?'Rain or snow chances: '+Math.round(r1.awf_v2_brier_skill_vs_climatology*100)+'% better than normal odds on day 1, against '+Math.round(r1.model_fraction_brier_skill_vs_climatology*100)+'% for counting how many models show precipitation. ':'')+'Tested on '+ym(V.period[0])+' to '+ym(V.period[1])+', days held back and never used to build or tune the model.'+(V.stations&&V.stations.length&&!V.stations.includes(F.forecasts[cur].station_identifier)?' That test covered the '+V.stations.length+' cities forecast at the time; '+F.forecasts[cur].label+' was added later, and its own scores are on the scoreboard.':'')}));
  const W=Math.max(320,Math.min(1060,c.clientWidth-40)),H=210,m={l:38,r:10,t:22,b:28},n=T.length,bw=(W-m.l-m.r)/n;const top=Math.ceil(Math.max(...T.map(l=>l.climatology_mae))+0.5);
  const y=v=>m.t+(top-v)*(H-m.t-m.b)/top;const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Typical error in the daily high by forecast day: AWF, the three models, and normal temperatures'});
  for(let v=0;v<=top;v+=1){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:y(v),y2:y(v),stroke:v===0?'rgba(255,255,255,.22)':'rgba(255,255,255,.06)'}));const t=S('text',{x:m.l-8,y:y(v)+4,'text-anchor':'end'});t.textContent=v+'°';svg.appendChild(t)}
  const bar=(x0,w,v,fill)=>S('path',{d:`M${x0},${y(0)} V${y(v)+3} q0,-3 3,-3 h${w-6} q3,0 3,3 V${y(0)} Z`,fill});
  const cols=['#0A84FF','#F76A1C','#5b5b63'];
  T.forEach((l,i)=>{const g=S('g');const w=Math.min(26,bw*.24),x0=m.l+i*bw+bw/2-1.5*w-2;
    [l.awf_v2_mae,l.bias_corrected_consensus_mae,l.climatology_mae].forEach((v,k)=>g.appendChild(bar(x0+k*(w+2),w,v,cols[k])));
    const t=S('text',{x:x0+w/2,y:y(l.awf_v2_mae)-6,'text-anchor':'middle'});t.textContent=fmt(l.awf_v2_mae,1)+'°';t.style.fill='#f5f5f7';t.style.fontWeight=600;g.appendChild(t);
    const d=S('text',{x:m.l+i*bw+bw/2,y:H-8,'text-anchor':'middle'});d.textContent=l.lead_days===0?'Today':'Day '+l.lead_days;g.appendChild(d);
    const hit=S('rect',{x:m.l+i*bw,y:m.t,width:bw,height:H-m.t-m.b,fill:'transparent'});g.appendChild(hit);
    hit.addEventListener('pointermove',ev=>showTip(ev,[[null,l.lead_days===0?'Today':'Day '+l.lead_days,''],[cols[0],fmt(l.awf_v2_mae,2,'°'),'AWF'],[cols[1],fmt(l.bias_corrected_consensus_mae,2,'°'),'three models, bias removed'],[null,fmt(l.raw_consensus_mae,2,'°'),'three models, raw'],[cols[2],fmt(l.climatology_mae,2,'°'),'normal temperatures']]));hit.addEventListener('pointerleave',hideTip);svg.appendChild(g)});
  const leg=el('div',{cls:'legend'});[[cols[0],'AWF'],[cols[1],'GEM, ECMWF, GFS averaged (bias removed)'],[cols[2],'Normal temperatures']].forEach(([col,t])=>{const k=el('span',{cls:'key'});k.style.background=col;leg.appendChild(el('span',{},k,t))});
  c.append(leg,svg,el('div',{cls:'muted',text:'Average miss in the daily high, in degrees, '+V.TMAX[1].n.toLocaleString()+' test forecasts per day. Lower is better. Day 7 is not shown because it was not separately testable.'}));
  c.appendChild(el('a',{cls:'morelink',href:'../scoreboard/index.html',text:'Live scoreboard: AWF against GEM, ECMWF and GFS, day by day →'}));
}

function accuracy(){
  const c=document.getElementById('accuracy');c.replaceChildren(h3('How accurate is it'));if(V){accuracyV2(c);return}const full=E&&E.tiers&&E.tiers.full;
  if(!full){c.appendChild(el('div',{cls:'muted',text:'No test results found.'}));return}
  const T=full.variables.TMAX,R=full.variables.PRECIP_OCCURRENCE;const sk=l=>1-l.mae/l.mae_climatology;
  const fade=T.find(l=>sk(l)<0.03);const rainDays=R.filter(l=>l.brier_skill_vs_climatology>=0.05).map(l=>l.lead_days);
  c.appendChild(el('p',{cls:'lede',text:'Day 1 highs are '+Math.round(sk(T[0])*100)+'% closer than just using normal temperatures'+(fade?', and by day '+fade.lead_days+' it is no better than normal.':'.')}));
  c.appendChild(el('div',{cls:'muted',text:(rainDays.length?'The chance of rain or snow beats normal odds on day'+(rainDays.length>1?'s ':' ')+rainDays.join(', ')+' only. ':'')+'Tested day by day on '+E.holdout[0].slice(0,4)+' to '+E.holdout[1].slice(0,4)+', years the model never trained its settings on.'}));
  const W=Math.max(320,Math.min(1060,c.clientWidth-40)),H=210,m={l:38,r:10,t:22,b:28},n=T.length,bw=(W-m.l-m.r)/n;const top=Math.ceil(Math.max(...T.map(l=>l.mae_climatology))+0.5);
  const y=v=>m.t+(top-v)*(H-m.t-m.b)/top;const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Typical error in the daily high by forecast day, model and normal temperatures'});
  for(let v=0;v<=top;v+=1){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:y(v),y2:y(v),stroke:v===0?'rgba(255,255,255,.22)':'rgba(255,255,255,.06)'}));const t=S('text',{x:m.l-8,y:y(v)+4,'text-anchor':'end'});t.textContent=v+'°';svg.appendChild(t)}
  const bar=(x0,w,v,fill)=>S('path',{d:`M${x0},${y(0)} V${y(v)+4} q0,-4 4,-4 h${w-8} q4,0 4,4 V${y(0)} Z`,fill});
  T.forEach((l,i)=>{const g=S('g');const w=Math.min(34,bw*.3),x0=m.l+i*bw+bw/2-w-1;
    g.append(bar(x0,w,l.mae,'#0A84FF'),bar(x0+w+2,w,l.mae_climatology,'#5b5b63'));
    const t=S('text',{x:x0+w/2,y:y(l.mae)-6,'text-anchor':'middle'});t.textContent=fmt(l.mae,1)+'°';t.style.fill='#f5f5f7';t.style.fontWeight=600;g.appendChild(t);
    const d=S('text',{x:m.l+i*bw+bw/2,y:H-8,'text-anchor':'middle'});d.textContent='Day '+l.lead_days;g.appendChild(d);
    const hit=S('rect',{x:m.l+i*bw,y:m.t,width:bw,height:H-m.t-m.b,fill:'transparent'});g.appendChild(hit);
    hit.addEventListener('pointermove',ev=>showTip(ev,[[null,'Day '+l.lead_days,''],['#0A84FF',fmt(l.mae,2,'°'),'this model'],['#5b5b63',fmt(l.mae_climatology,2,'°'),'normal temperatures'],[null,Math.round(sk(l)*100)+'%','closer']]));hit.addEventListener('pointerleave',hideTip);svg.appendChild(g)});
  const leg=el('div',{cls:'legend'});[['#0A84FF','This model'],['#5b5b63','Normal temperatures']].forEach(([col,t])=>{const k=el('span',{cls:'key'});k.style.background=col;leg.appendChild(el('span',{},k,t))});
  c.append(leg,svg,el('div',{cls:'muted',text:'Average miss in the daily high, in degrees. Lower is better.'}));
}

function about(){
  const a=document.getElementById('about');const s=F.settings,pv=F.prospective_verification;
  const kv=el('div',{cls:'kv'});const add=(k,v)=>kv.append(el('div',{text:k}),el('div',{text:v}));
  if(V){add('Status','Experimental. Corrects the GEM, ECMWF and GFS forecasts; tested on held-back days, not an official forecast.');
    add('How it works','Every day AWF compares what GEM (Environment Canada), ECMWF and GFS predicted for each city with what the station recorded, and learns how much to trust each model and how to correct its bias there. That correction is applied to the newest model runs. A separate station-network model is kept as a backup.');
    add('Issued',md(F.issue_date)+', from the 00 UTC model runs or newer. Model forecasts via Open-Meteo (CC BY 4.0).');
    add('Correction settings','forgetting '+F.awf_v2.settings.forgetting+', ridge '+F.awf_v2.settings.ridge+(F.awf_v2.settings.cross_terms?', uses both max and min':'')+(F.awf_v2.settings.awf_member?', includes the station-network model':''));
    add('Live forecasts checked',String((F.prospective_verification_v2||{}).cases||0));
    const mc=((F.awf_v2.model_change_check||{}).status||[]).filter(e=>e.level!=='none');
    add('Model change check',mc.length?mc.map(e=>({gem_seamless:'GEM',ecmwf_ifs025:'ECMWF',gfs_seamless:'GFS'}[e.model])+' '+(e.variable==='tmax'?'highs':'lows')+': '+(e.level==='watch'?'watching an unusual shift':'likely model change, re-tuning suggested')+' ('+sgn(e.relative_bias_shift_c,1)+'°)').join('; '):'No model is behaving differently from its usual pattern');}
  else add('Status','Experimental. Not checked against official forecasts, which are likely better for days 1 to 5.');
  add('Data through',md(F.anchor_date)+'. Canadian daily reports arrive about two days late, so forecasts start from the latest well-reported day.');
  add('Stations reporting',pct(F.coverage_at_anchor.targets)+' of Ontario cities, '+pct(F.coverage_at_anchor.network)+' of the network');
  if(!V)add('How it works','Learns every day from '+F.network_state.length+' stations how weather upwind leads to Ontario weather, blends that with similar past days, and compares against normals refit each January with the warming trend.');
  add(V?'Backup model':'Settings',s.n_components+' regional patterns, forgetting '+s.forgetting+', ridge '+s.ridge+', '+s.analogs+' similar days');
  if(!V)add('Live forecasts checked',String(pv.cases||0));
  add('Run',F.run_id+(F.source_errors.length?' ('+F.source_errors.length+' source errors, archived copies used)':''));
  const dl=el('div');[['Forecast JSON',P.links.json],['Forecast CSV',P.links.csv],['Test results',V?'../../../evidence/awf_v2_holdout_test.json':'../../../evidence/daily_holdout_evaluation.json']].forEach(([t,h],i)=>{if(i)dl.append('  ·  ');dl.appendChild(el('a',{href:h,text:t}))});add('Downloads','');kv.lastChild.appendChild(dl);
  a.appendChild(kv);
  const t=el('table');const tr=el('tr');['Station','Role','High on '+md(F.anchor_date),'Vs normal (sd)'].forEach(h=>tr.appendChild(el('th',{text:h})));t.appendChild(tr);
  F.network_state.forEach(s=>{const r=el('tr');[nice(s.label)+(s.preliminary?' *':''),s.role==='target'?'Ontario city':'upwind',fmt(s.tmax_c,1,'°'),ok(s.tmax_anomaly_sd)?sgn(s.tmax_anomaly_sd,1):'–'].forEach(v=>r.appendChild(el('td',{text:v})));t.appendChild(r)});
  const more=el('details',{},el('summary',{text:'All '+F.network_state.length+' stations'}));more.style.margin='14px -20px 0';more.append(t,el('div',{cls:'muted',text:'* Preliminary US airport report, replaced when the quality-controlled value is published.'}));a.appendChild(more);
}

function render(){const p=F.forecasts[cur];hero(p);week(p);tiles(p);tempChart(p);region(p);accuracy()}
render();about();
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(()=>{tempChart(F.forecasts[cur]);accuracy()},150)});
document.getElementById('footer').append('Data: Environment and Climate Change Canada (',el('a',{href:'https://eccc-msc.github.io/open-data/licence/readme_en/',text:'ECCC Data Services End-use Licence'}),'), NOAA NCEI GHCN-Daily and NOAA National Weather Service. Model forecasts (GEM, ECMWF IFS, GFS): weather data by ',el('a',{href:'https://open-meteo.com/',text:'Open-Meteo.com'}),' (',el('a',{href:'https://creativecommons.org/licenses/by/4.0/',text:'CC BY 4.0'}),'). Not affiliated with or endorsed by ECCC, NOAA, ECMWF or Open-Meteo.');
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
    v2_path = root / "evidence/awf_v2_holdout_test.json"
    evaluation_v2 = None
    if v2_path.exists():
        v2 = json.loads(v2_path.read_text(encoding="utf-8"))
        keep = ("lead_days", "n", "awf_v2_mae", "bias_corrected_consensus_mae", "raw_consensus_mae", "climatology_mae",
                "model_fraction_brier_skill_vs_climatology", "awf_v2_brier_skill_vs_climatology")
        evaluation_v2 = {"period": v2["test_period"], "stations": sorted(v2["test"]["TMAX"][1].get("by_station", {})),
                         **{k: [{f: r[f] for f in keep if f in r} for r in v2["test"][k]] for k in ("TMAX", "TMIN", "PRECIP_OCCURRENCE")}}
    # Per-city accuracy from the scoreboard's full record (walk-forward with frozen settings).
    city_scores = None
    sb_path = root / "outputs/daily/scoreboard/scoreboard.json"
    if sb_path.exists():
        rec = (json.loads(sb_path.read_text(encoding="utf-8")).get("record") or {})
        tmax = ((rec.get("variables") or {}).get("tmax") or {}).get("stations") or []
        if tmax and rec.get("record_start"):
            city_scores = {"since": rec["record_start"],
                           "tmax": {r["station"]: {"awf": r["awf"], "n": r["n"]} for r in tmax if r.get("awf") is not None}}
    payload = {"forecast": forecast, "evaluation": evaluation, "evaluation_v2": evaluation_v2, "city_scores": city_scores,
               "health": health, "offline_sample": offline_sample,
               "links": {"json": "../../../" + latest["json"], "csv": "../../../" + latest["csv"]}}
    text = json.dumps(payload, allow_nan=False).replace("</", "<\\/")
    out = root / "outputs/daily/dashboard/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(inject_map(TEMPLATE).replace("__PAYLOAD__", text), encoding="utf-8")
    return out
