"""Render the accuracy scoreboard as one self-contained HTML page.

Same look as the daily dashboard (awf/dashboard.py): dark surface, glass cards, the
blue/orange pair checked with the dataviz palette validator on the dark surface
(#0A84FF AWF, #F76A1C the strongest rival, every other source in neutral grey with a
direct label). No network requests, no external fonts or scripts; text is inserted
with textContent.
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
body{margin:0;color:var(--text);font:15px/1.4 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums;background:#05070d;min-height:100vh}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:radial-gradient(1100px 560px at 12% -10%,rgba(10,132,255,.26),transparent 60%),radial-gradient(900px 520px at 100% 0%,rgba(191,90,242,.18),transparent 60%),#05070d}
.wrap{max-width:1100px;margin:0 auto;padding:22px 22px 48px}
header{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:16px}header>.pill{justify-self:end}
@media (max-width:700px){header{grid-template-columns:1fr auto}header .hnav{grid-column:1/-1;grid-row:2}header .hnav a{flex:1;text-align:center}}
@media (max-width:820px){header>.pill{font-size:12px}}
.brand{font-weight:700;font-size:17px;letter-spacing:-.01em}.brand span{color:var(--sub);font-weight:500}
.hnav{display:flex;gap:4px;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:3px}
.hnav a{color:var(--sub);font-size:13.5px;font-weight:500;padding:5px 13px;border-radius:999px;text-decoration:none;transition:background .2s,color .2s}
.hnav a:hover{color:var(--text);background:rgba(255,255,255,.08)}
.hnav a[aria-current=page]{background:#f5f5f7;color:#05070d}
.pill{display:inline-flex;align-items:center;gap:7px;font-size:13px;color:var(--sub);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px}
.dot{width:8px;height:8px;border-radius:50%}
.hero{position:relative;overflow:hidden;border-radius:30px;padding:30px 34px;display:grid;grid-template-columns:1fr auto;gap:28px;align-items:center;
background:linear-gradient(150deg,rgba(10,40,90,.85),rgba(12,18,34,.92) 55%,rgba(40,16,60,.85));border:1px solid rgba(255,255,255,.12);
box-shadow:0 20px 60px -20px rgba(0,0,0,.6),inset 0 1px 0 rgba(255,255,255,.18)}
.hero::before{content:"";position:absolute;inset:0;pointer-events:none;
background-image:linear-gradient(rgba(100,210,255,.07) 1px,transparent 1px),linear-gradient(90deg,rgba(100,210,255,.07) 1px,transparent 1px);background-size:32px 32px;
-webkit-mask-image:radial-gradient(ellipse 80% 90% at 75% 40%,#000 20%,transparent 75%);mask-image:radial-gradient(ellipse 80% 90% at 75% 40%,#000 20%,transparent 75%)}
.hero::after{content:"";position:absolute;inset:0;background:radial-gradient(600px 300px at 85% -20%,rgba(255,255,255,.16),transparent 60%);pointer-events:none}
.hero>*{position:relative;z-index:1}
.eyebrow{font-size:12px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:var(--rain)}
.headline{font-size:30px;font-weight:600;letter-spacing:-.02em;line-height:1.18;margin:8px 0 10px;max-width:640px;text-wrap:balance}
.subline{color:var(--sub);font-size:15px;max-width:620px}
.stats{display:flex;gap:10px;margin-top:18px;flex-wrap:wrap}
.chip{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);border-radius:16px;padding:10px 14px;min-width:120px}
.chip b{display:block;font-size:22px;font-weight:600;letter-spacing:-.02em}.chip span{font-size:12.5px;color:var(--sub)}
.ring{width:168px;text-align:center}
.ring svg{display:block;margin:0 auto}
.ring .rv{font-size:34px;font-weight:600;letter-spacing:-.03em;fill:var(--text)}
.ring .rl{font-size:11.5px;fill:var(--sub)}
.ring .cap{font-size:12.5px;color:var(--sub);margin-top:6px}
.controls{position:sticky;top:10px;z-index:5;display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:16px 0;padding:8px;border-radius:20px;
background:rgba(16,18,26,.72);border:1px solid var(--line);backdrop-filter:blur(18px) saturate(1.4);-webkit-backdrop-filter:blur(18px) saturate(1.4);box-shadow:0 10px 30px -12px rgba(0,0,0,.6)}
.seg{display:inline-flex;background:rgba(255,255,255,.07);border-radius:12px;padding:3px;gap:2px}
.seg button{border:0;background:none;color:var(--sub);font:inherit;font-size:13px;font-weight:600;padding:6px 12px;border-radius:9px;cursor:pointer;transition:background .2s,color .2s;white-space:nowrap}
.seg button:hover{color:var(--text)}
.seg button[aria-pressed=true]{background:rgba(255,255,255,.18);color:var(--text);box-shadow:inset 0 1px 0 rgba(255,255,255,.12)}
.seg button:disabled{opacity:.35;cursor:default}
.seg button:focus-visible,.hnav a:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.leads{overflow-x:auto;scrollbar-width:none;max-width:100%}.leads::-webkit-scrollbar{display:none}
.grid{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:16px}.grid>*{min-width:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:24px;padding:18px 20px;animation:rise .5s ease both}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.card h3{margin:0 0 4px;font-size:12px;font-weight:600;letter-spacing:.07em;text-transform:uppercase;color:var(--sub);display:flex;justify-content:space-between;gap:10px}
.card .ask{font-size:17px;font-weight:500;margin:2px 0 12px}
.full{grid-column:1/-1}
.row{display:grid;grid-template-columns:26px minmax(110px,170px) 1fr 62px;align-items:center;gap:12px;padding:10px 6px;border-top:1px solid var(--line);border-radius:12px;transition:background .2s}
.row:first-of-type{border-top:0}.row:hover{background:rgba(255,255,255,.04)}
.row.me{background:linear-gradient(90deg,rgba(10,132,255,.16),rgba(10,132,255,0) 80%);border-top-color:transparent}
.row .rk{color:var(--faint);font-weight:600;font-size:14px;text-align:center}
.row .nm{font-weight:600;font-size:14.5px;line-height:1.2}.row .nm small{display:block;color:var(--sub);font-weight:400;font-size:12px;margin-top:2px}
.row .v{text-align:right;font-weight:600;font-size:16px}
.track{position:relative;height:8px;border-radius:4px;background:rgba(255,255,255,.07);overflow:hidden}
.track i{position:absolute;left:0;top:0;bottom:0;border-radius:4px;width:0;transition:width .7s cubic-bezier(.2,.8,.2,1)}
.tag{display:inline-block;font-size:10.5px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;padding:2px 7px;border-radius:6px;margin-left:6px;vertical-align:1px}
.tag.b{background:rgba(10,132,255,.22);color:#9ccbff}.tag.o{background:rgba(247,106,28,.2);color:#ffb48a}
.legend{display:flex;flex-wrap:wrap;gap:16px;font-size:12.5px;color:var(--sub);margin:4px 0 6px}
.key{display:inline-block;width:10px;height:10px;border-radius:3px;vertical-align:-1px;margin-right:6px}
svg text{fill:var(--sub);font-size:12px;font-family:inherit}
.muted{color:var(--sub);font-size:13.5px}
.empty{display:grid;place-items:center;text-align:center;min-height:180px;color:var(--sub);font-size:14px;border:1px dashed rgba(255,255,255,.12);border-radius:18px;padding:20px}
.empty b{display:block;color:var(--text);font-size:16px;margin-bottom:4px}
.tip{position:fixed;pointer-events:none;background:rgba(30,32,40,.94);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:8px 11px;font-size:12.5px;display:none;z-index:9;box-shadow:0 10px 30px rgba(0,0,0,.45);min-width:150px}
.tip div{display:flex;align-items:center;gap:6px;white-space:nowrap}.tip b{color:#fff}.tip .h{color:var(--sub);margin-bottom:3px}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:8px;border-top:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left;white-space:nowrap}
th{color:var(--sub);font-weight:500;cursor:pointer;user-select:none}th:hover{color:var(--text)}
tbody tr{transition:background .2s}tbody tr:hover{background:rgba(255,255,255,.04)}
.mbar{display:inline-block;position:relative;width:90px;height:6px;border-radius:3px;background:rgba(255,255,255,.07);vertical-align:middle;margin-left:8px}
.mbar::before{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:var(--faint)}
.mbar i{position:absolute;top:0;bottom:0;border-radius:3px}
.wt{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:4px 0 16px}
.wt button{all:unset;box-sizing:border-box;cursor:pointer;border:1px solid var(--line);background:rgba(255,255,255,.03);border-radius:16px;padding:12px 14px;transition:background .2s,border-color .2s}
.wt button:hover{background:rgba(255,255,255,.07)}.wt button[aria-pressed=true]{border-color:rgba(10,132,255,.7);background:rgba(10,132,255,.12)}
.wt button:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.wt .who{font-size:12.5px;color:var(--sub);font-weight:600}.wt .big{font-size:24px;font-weight:600;letter-spacing:-.02em;margin:4px 0 2px}.wt .big small{font-size:14px;color:var(--sub);font-weight:500}
.wt .bar{height:6px;border-radius:3px;background:rgba(247,106,28,.55);overflow:hidden;margin:8px 0 6px}.wt .bar i{display:block;height:100%;background:var(--awf);border-radius:3px 0 0 3px;width:0;transition:width .8s cubic-bezier(.2,.8,.2,1)}
.wt .l30{font-size:12px;color:var(--sub)}
.cal{display:grid;grid-template-columns:64px 1fr;gap:5px 10px;align-items:center;font-size:12px;color:var(--sub)}
.cal>div:not(.days){white-space:nowrap}
.cal .days{display:grid;grid-template-columns:repeat(31,minmax(0,14px));gap:3px}
.cal .d{aspect-ratio:1;border-radius:3px;background:rgba(255,255,255,.05)}.cal .d.w{background:var(--awf)}.cal .d.l{background:var(--rival)}.cal .d.n{background:rgba(255,255,255,.12)}
.cal .d.x{background:transparent;box-shadow:inset 0 0 0 1.5px rgba(235,235,245,.28)}
.cal .d:hover{outline:2px solid #f5f5f7;outline-offset:1px}
details{margin-top:16px}summary{cursor:pointer;list-style:none;font-weight:600;font-size:15px;padding:16px 20px}
summary::-webkit-details-marker{display:none}details>summary::after{content:"＋";float:right;color:var(--sub)}details[open]>summary::after{content:"－"}
.about{padding:0 20px 18px}.about li{margin:6px 0;color:var(--sub);font-size:14px}
a{color:var(--rain);text-decoration:none}a:hover{text-decoration:underline}
footer{color:var(--faint);font-size:12px;margin-top:22px;text-align:center}
@media (max-width:820px){.wrap{padding:16px 14px 40px}.grid{grid-template-columns:minmax(0,1fr)}.hero{grid-template-columns:1fr;padding:24px}.ring{margin:0 auto}.headline{font-size:24px}
.row{grid-template-columns:22px minmax(90px,130px) 1fr 54px;gap:8px}.controls{top:6px;position:static}.leads{-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 28px),transparent);mask-image:linear-gradient(90deg,#000 calc(100% - 28px),transparent);padding-right:22px}
.mbar{display:none}#cities th:nth-child(5),#cities td:nth-child(5){display:none}table{font-size:12.5px}th,td{padding:7px 5px}.hero .ring{order:-1}}
@media (max-width:820px){.wt{grid-template-columns:repeat(2,minmax(0,1fr))}.wt button:first-child{grid-column:1/-1}.cal{grid-template-columns:50px 1fr;gap:4px 8px;font-size:11px}.cal .days{gap:2px;grid-template-columns:repeat(31,minmax(0,16px))}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}

/* QA pass: consistency with the forecast page */
.hnav a:hover{text-decoration:none}
.seg button{padding:6px 10px}
summary:focus-visible{outline:2px solid var(--rain);outline-offset:-2px;border-radius:24px}
details.card{padding:0}
footer a{color:var(--sub)}
.ring .cap{text-wrap:balance}p,.muted{text-wrap:pretty}
@media (max-width:820px){.row{grid-template-columns:22px minmax(90px,40%) 1fr 54px}}

/* One tab style across the site: inactive = grey text, hover = faint fill, active = white pill */
.cities button{color:var(--sub)}.cities button:hover{color:var(--text);background:rgba(255,255,255,.08)}
.seg button[aria-pressed=true]{background:#f5f5f7;color:#05070d;box-shadow:none}
.seg button:hover:not([aria-pressed=true]):not(:disabled){color:var(--text);background:rgba(255,255,255,.08)}
</style></head><body>
<div class="wrap">
<header><div class="brand">AWF <span>Ontario</span></div>
<nav class="hnav" aria-label="Pages"><a href="../dashboard/index.html">Forecast</a><a href="index.html" aria-current="page">Scoreboard</a><a href="../../graph/index.html">Weather web</a></nav>
<div class="pill" id="status"></div></header>
<section class="hero" id="hero"></section>
<div class="controls" role="toolbar" aria-label="Scoreboard view">
  <div class="seg" id="mode"></div><div class="seg" id="var"></div><div class="seg leads" id="lead"></div>
</div>
<div class="grid">
  <div class="card full" id="wins"></div>
  <div class="card" id="board"></div>
  <div class="card" id="h2h"></div>
  <div class="card full" id="bylead"></div>
  <div class="card full" id="time"></div>
  <div class="card full" id="cities"></div>
</div>
<details class="card" id="aboutbox"><summary>How the scoreboard works</summary><div class="about" id="about"></div></details>
<footer id="footer"></footer>
</div><div class="tip" id="tip" role="status"></div>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
const B=JSON.parse(document.getElementById('payload').textContent);
const el=(t,a={},...kids)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(k==='text')e.textContent=v;else if(k==='cls')e.className=v;else e.setAttribute(k,v)}kids.forEach(k=>k!=null&&e.appendChild(typeof k==='string'?document.createTextNode(k):k));return e};
const S=(t,a={})=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const[k,v]of Object.entries(a))e.setAttribute(k,v);return e};
const ok=v=>v!=null&&!Number.isNaN(v);
const sgn=(v,d=1)=>{if(!ok(v))return'–';const r=+v.toFixed(d);return(r>0?'+':r<0?'−':'')+Math.abs(r).toFixed(d)};
const md=d=>new Date(d+'T12:00:00').toLocaleDateString('en-CA',{month:'short',day:'numeric'});const mdy=d=>new Date(String(d).slice(0,10)+'T12:00:00').toLocaleDateString('en-CA',{month:'short',day:'numeric',year:'numeric'});
const monYr=(y,mo)=>new Date(y,mo-1,15).toLocaleDateString('en-CA',{month:'short'}).replace('.','')+' ’'+String(y).slice(2);
const nice=n=>String(n).replace(/\s*\(Aut\)/i,'').replace(/\s+(Rbg Cs|A Cs|Cda On|Rcs|Cs|Ccg|Airport|A)$/,'');
const LABEL=Object.fromEntries(B.sources.map(s=>[s.key,s.label]));const lab=k=>st.v==='pop'&&k==='climatology'?'Normal odds':(LABEL[k]||k);const RIVAL=new Set(B.sources.filter(s=>s.rival).map(s=>s.key));
const SHORT={awf:'AWF',gem_seamless:'GEM',ecmwf_ifs025:'ECMWF',gfs_seamless:'GFS',consensus:'Models averaged',consensus_bias_corrected:'Averaged, bias removed',statistical:'Station network',climatology:'Normal temps',model_fraction:'Share of models'};
const leadName=L=>L==null?'All days':L===0?'Today':L===1?'Tomorrow':'Day '+L;
const tip=document.getElementById('tip');
function showTip(ev,head,rows){tip.replaceChildren();if(head)tip.appendChild(el('div',{cls:'h',text:head}));rows.forEach(([c,val,lab])=>{const d=el('div');const k=el('span',{cls:'key'});k.style.background=c||'transparent';d.append(k,el('b',{text:val}),' '+lab);tip.appendChild(d)});tip.style.display='block';
  const x=Math.min(ev.clientX+16,innerWidth-tip.offsetWidth-8),y=Math.min(ev.clientY+14,innerHeight-tip.offsetHeight-8);tip.style.left=x+'px';tip.style.top=y+'px'}
const hideTip=()=>{tip.style.display='none'};

// State
const live=B.live,rec=B.record,bt=B.backtest;const liveDays=live.issue_days_scored||0;
const book=()=>st.mode==='live'?live:(rec||bt);const isBook=()=>st.mode==='live'||!!rec;const modeName=()=>st.mode==='live'?'Live':rec?'Full record':'Back-test';
const st={mode:liveDays>=B.min_days_for_verdict||!(rec||bt)?'live':'backtest',v:'tmax',lead:null};
const h=decodeURIComponent(location.hash.slice(1)).split('/');if(['live','backtest'].includes(h[0]))st.mode=h[0];if(['tmax','tmin','pop'].includes(h[1]))st.v=h[1];if(h[2]!==undefined&&h[2]!=='all'&&!isNaN(+h[2]))st.lead=+h[2];if(st.lead!=null&&!(Number.isInteger(st.lead)&&st.lead>=0&&st.lead<=7))st.lead=null;if(st.mode==='backtest'&&!rec&&st.lead===7)st.lead=null;
const metric=()=>st.v==='pop'?'brier':'mae';
const unit=v=>st.v==='pop'?(ok(v)?v.toFixed(3):'–'):(ok(v)?v.toFixed(2)+'°':'–');
const unit1=v=>st.v==='pop'?(ok(v)?v.toFixed(3):'–'):(ok(v)?v.toFixed(1)+'°':'–');

// Unified rows for the selected mode, variable and lead.
function rowsFor(lead){
  const src=book();if(!src)return null;const V=src.variables[st.v];if(!V)return null;
  const r=lead==null?(isBook()?V.all_leads:null):V.by_lead.find(x=>x.lead_days===lead);
  if(lead==null&&!isBook()){ // pool the tested leads, weighted by cases
    const L=V.by_lead.filter(x=>x.tested!==false&&x.n);if(!L.length)return null;const acc={};let n=0;
    L.forEach(x=>{n+=x.n;for(const[k,s]of Object.entries(x.sources)){const m=s[metric()];if(ok(m)){acc[k]=acc[k]||[0,0];acc[k][0]+=m*x.n;acc[k][1]+=x.n}}});
    return{n,sources:Object.fromEntries(Object.entries(acc).map(([k,[a,b]])=>[k,{[metric()]:a/b}]))};
  }
  return r&&r.n?r:null;
}
function ranked(r){if(!r)return[];return Object.entries(r.sources).filter(([,s])=>ok(s[metric()])).map(([k,s])=>({k,...s,m:s[metric()]})).sort((a,b)=>a.m-b.m)}
function bestRival(list){return list.find(x=>RIVAL.has(x.k))}
const colorOf=(k,best)=>k==='awf'?'var(--awf)':k===best?'var(--rival)':'var(--other)';
const colorHex=(k,best)=>k==='awf'?'#0A84FF':k===best?'#F76A1C':'rgba(235,235,245,.34)';

// Header status
(function(){const s=document.getElementById('status');const d=el('span',{cls:'dot'});const g=new Date(B.generated_at_utc).toLocaleString('en-CA',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
  d.style.background=liveDays?'var(--ok)':'var(--warn)';const nd=(rec?rec.issue_days_scored:0)+liveDays;d.style.background=nd?'var(--ok)':'var(--warn)';s.append(d,nd?nd.toLocaleString()+' days scored':'Waiting for first results')})();

// Hero
function hero(){
  const c=document.getElementById('hero');c.replaceChildren();const left=el('div');
  left.appendChild(el('div',{cls:'eyebrow',text:'Accuracy scoreboard'}));
  let head,sub;const T=live.variables.tmax.all_leads;
  const dw=b=>b&&b.variables.tmax.day_wins||{};const RW=dw(rec),LW=dw(live);
  if(rec&&RW.all_three_models&&RW.all_three_models.days){
    const a3=RW.all_three_models,bc=RW.consensus_bias_corrected;
    head='AWF beat GEM, ECMWF and GFS on '+a3.wins.toLocaleString()+' of '+a3.days.toLocaleString()+' days.';
    sub='Daily highs across '+(rec.variables.tmax.stations||[]).length+' Ontario cities, forecasts 1 to 3 days ahead, every day since '+mdy(rec.record_start||rec.first_issue)+', replayed with only the data AWF had at the time. '+(bc&&bc.days?'Against the toughest rival, the three models averaged with their recent bias removed, AWF won '+bc.wins+' of '+bc.days+' days. ':'')+(LW.all_three_models&&LW.all_three_models.days?'Live forecasts so far: AWF beat all three on '+LW.all_three_models.wins+' of '+LW.all_three_models.days+' day'+(LW.all_three_models.days>1?'s':'')+'.':'Live forecasts start counting about two days after each one is issued.');
  }else if(!liveDays){
    head='The scoreboard is running. Live scores start about two days after each forecast.';
    sub='Every AWF forecast is saved with the GEM, ECMWF and GFS numbers it started from, then scored against what the station recorded once Environment Canada publishes it. '+B.archived_issues+' forecast'+(B.archived_issues===1?' is':'s are')+' saved and waiting for observations (data through '+md(B.observations_through)+'). Until then, the back-test below shows how the same comparison went on 20 months of held-back days.';
  }else{
    const list=ranked(T);const br=bestRival(list),a=T.sources.awf;const margin=br?br.mae-a.mae:0,pctv=br?Math.round(margin/br.mae*100):0;const nm=br?SHORT[br.k]:'';
    const leadsWon=live.variables.tmax.by_lead.filter(x=>x.n&&x.best_rival&&x.sources.awf.mae<x.sources[x.best_rival].mae).length,leadsN=live.variables.tmax.by_lead.filter(x=>x.n).length;
    head={beats_all:'AWF is beating every model it learns from. Daily highs are '+pctv+'% closer than '+nm+', the best of them.',
      ahead_not_sure:'AWF is ahead of every model on daily highs, by '+margin.toFixed(2)+'°. Not yet a clear margin.',
      early_lead:'Early days, but AWF is ahead: daily highs '+pctv+'% closer than '+nm+', the best model so far.',
      early_behind:'Early days: '+nm+' is ahead of AWF on daily highs by '+Math.abs(margin).toFixed(2)+'° so far.',
      behind:nm+' is beating AWF on daily highs by '+Math.abs(margin).toFixed(2)+'°.'}[T.verdict]||'';
    sub='AWF leads on '+leadsWon+' of '+leadsN+' forecast days scored so far. '+(liveDays<B.min_days_for_verdict?'A verdict needs '+B.min_days_for_verdict+' days of forecasts; '+(B.min_days_for_verdict-liveDays)+' to go. ':'')+'Scored on the same cases for every source, from '+md(live.first_issue)+' to '+md(live.last_issue)+'.';
  }
  left.append(el('h1',{cls:'headline',text:head}),el('div',{cls:'subline',text:sub}));
  const stats=el('div',{cls:'stats'});const chip=(b,s)=>stats.appendChild(el('div',{cls:'chip'},el('b',{text:b}),el('span',{text:s})));
  if(rec){chip(rec.issue_days_scored.toLocaleString(),'days in the full record');chip(((rec.cases||0)+(live.cases||0)).toLocaleString(),'forecasts checked');chip(liveDays.toLocaleString(),'live forecast day'+(liveDays===1?'':'s')+' scored')}
  else{chip(liveDays.toLocaleString(),'forecast days scored');chip((live.cases||0).toLocaleString(),'forecasts checked')}
  if(bt&&!rec){const b1=bt.variables.tmax.by_lead.find(x=>x.lead_days===1);if(b1){const raw=Math.min(...['gem_seamless','ecmwf_ifs025','gfs_seamless'].map(k=>b1.sources[k]?.mae).filter(ok));chip(Math.round((1-b1.sources.awf.mae/raw)*100)+'%','closer than the best single model, back-test day 1')}}
  left.appendChild(stats);c.appendChild(left);
  // Evidence ring: days of live forecasts toward the target.
  const R=62,C=2*Math.PI*R,f=Math.min(1,liveDays/B.evidence_target_days);const ring=el('div',{cls:'ring'});const svg=S('svg',{viewBox:'0 0 160 160',width:150,height:150,role:'img','aria-label':liveDays+' of '+B.evidence_target_days+' days of evidence'});
  const defs=S('defs');const lg=S('linearGradient',{id:'rg',x1:'0',y1:'0',x2:'1',y2:'1'});lg.append(S('stop',{offset:'0','stop-color':'#64D2FF'}),S('stop',{offset:'1','stop-color':'#0A84FF'}));defs.appendChild(lg);svg.appendChild(defs);
  svg.appendChild(S('circle',{cx:80,cy:80,r:R,fill:'none',stroke:'rgba(255,255,255,.08)','stroke-width':10}));
  for(let i=0;i<B.evidence_target_days;i++){const a=i/B.evidence_target_days*2*Math.PI-Math.PI/2;svg.appendChild(S('line',{x1:80+(R+9)*Math.cos(a),y1:80+(R+9)*Math.sin(a),x2:80+(R+12)*Math.cos(a),y2:80+(R+12)*Math.sin(a),stroke:i<liveDays?'rgba(100,210,255,.7)':'rgba(255,255,255,.12)','stroke-width':1.5}))}
  const arc=S('circle',{cx:80,cy:80,r:R,fill:'none',stroke:'url(#rg)','stroke-width':10,'stroke-linecap':'round','stroke-dasharray':C,'stroke-dashoffset':C,transform:'rotate(-90 80 80)'});arc.style.transition='stroke-dashoffset 1.2s cubic-bezier(.2,.8,.2,1)';svg.appendChild(arc);
  const t1=S('text',{x:80,y:82,'text-anchor':'middle',cls:'rv'});t1.textContent=Math.min(liveDays,999);t1.setAttribute('class','rv');const t2=S('text',{x:80,y:102,'text-anchor':'middle'});t2.setAttribute('class','rl');t2.textContent='of '+B.evidence_target_days+' days';svg.append(t1,t2);
  ring.append(svg,el('div',{cls:'cap',text:f>=1?'Four weeks of live evidence':'Live evidence toward four weeks'}));c.appendChild(ring);
  requestAnimationFrame(()=>requestAnimationFrame(()=>arc.setAttribute('stroke-dashoffset',C*(1-Math.max(f,liveDays?0.015:0)))));
}

// Controls
function seg(id,items,cur,on){const c=document.getElementById(id);c.replaceChildren();items.forEach(([v,t,dis])=>{const b=el('button',{type:'button',text:t,'aria-pressed':String(v===cur)});if(dis)b.disabled=true;b.onclick=()=>on(v);c.appendChild(b)})}
function controls(){
  seg('mode',[['live','Live'+(liveDays?'':' (soon)')],['backtest',rec?'Full record':'Back-test',!rec&&!bt]],st.mode,v=>{st.mode=v;if(!isBook()&&st.lead===7)st.lead=null;go()});
  seg('var',[['tmax','Highs'],['tmin','Lows'],['pop','Rain chance']],st.v,v=>{st.v=v;go()});
  seg('lead',[[null,'All days'],...[0,1,2,3,4,5,6,7].map(L=>[L,leadName(L),!isBook()&&L===7])],st.lead,v=>{st.lead=v;go()});
}

function empty(c,title,text){c.appendChild(el('div',{cls:'empty'},el('div',{},el('b',{text:title}),text)))}
const whatV=()=>({tmax:'daily high',tmin:'overnight low',pop:'chance of rain or snow'})[st.v];

// Leaderboard
function board(){
  const c=document.getElementById('board');c.replaceChildren(el('h3',{},el('span',{text:'Leaderboard'}),el('span',{text:modeName()})));
  const r=rowsFor(st.lead);const list=ranked(r);
  c.appendChild(el('p',{cls:'ask',text:'Who is closest on the '+whatV()+', '+leadName(st.lead).toLowerCase()+'?'}));
  if(!list.length){empty(c,'No scores yet',st.mode==='live'?'Live results appear once the first forecasts are observed.':'No back-test for this view.');return}
  const br=bestRival(list);const max=Math.max(...list.map(x=>x.m))*1.04;
  list.forEach((x,i)=>{const row=el('div',{cls:'row'+(x.k==='awf'?' me':'')});const nm=el('div',{cls:'nm'},lab(x.k));
    if(x.k==='awf')nm.appendChild(el('span',{cls:'tag b',text:'You'}));if(br&&x.k===br.k)nm.appendChild(el('span',{cls:'tag o',text:'Top rival'}));
    const subs=[];if(ok(x.bias))subs.push('bias '+sgn(x.bias,1)+'°');if(ok(x.awf_win_rate))subs.push('AWF closer '+Math.round(x.awf_win_rate*100)+'%');if(subs.length)nm.appendChild(el('small',{text:subs.join(' · ')}));
    const tr=el('div',{cls:'track'});const bar=el('i');bar.style.background=colorOf(x.k,br&&br.k);if(x.k==='awf')bar.style.boxShadow='0 0 12px rgba(10,132,255,.6)';tr.appendChild(bar);
    row.append(el('div',{cls:'rk',text:String(i+1)}),nm,tr,el('div',{cls:'v',text:unit(x.m)}));c.appendChild(row);
    requestAnimationFrame(()=>requestAnimationFrame(()=>bar.style.width=(x.m/max*100)+'%'));
    row.addEventListener('pointermove',ev=>showTip(ev,lab(x.k),[[colorHex(x.k,br&&br.k),unit(x.m),st.v==='pop'?'Brier score':'average miss'],...(ok(x.bias)?[[null,sgn(x.bias,2)+'°','bias (+ too warm)']]:[]),...(ok(x.rmse)?[[null,x.rmse.toFixed(2)+'°','RMSE']]:[]),...(ok(x.n)?[[null,x.n.toLocaleString(),'cases']]:[])]));row.addEventListener('pointerleave',hideTip)});
  c.appendChild(el('div',{cls:'muted',text:(st.v==='pop'?'Brier score of the chance of at least 1 mm. ':'Average miss in degrees. ')+'Lower is better. '+(r.n?r.n.toLocaleString()+' cases.':'')}));
}

// Head to head: AWF error minus each rival's, with 95% interval where known.
function h2h(){
  const c=document.getElementById('h2h');c.replaceChildren(el('h3',{},el('span',{text:'Head to head'})));
  const r=rowsFor(st.lead);const list=ranked(r).filter(x=>RIVAL.has(x.k));const a=r&&r.sources.awf;
  c.appendChild(el('p',{cls:'ask',text:'How much closer is AWF than each rival?'}));
  if(!a||!list.length){empty(c,'Nothing to compare yet',st.v==='pop'&&st.mode==='live'?'Raw model rain chances are not saved, so AWF is compared with the station network and normal odds in the leaderboard.':'Results appear here once forecasts are scored.');return}
  const items=list.map(x=>{let ci=x.awf_minus_mae_ci95||null;if(!isBook()&&x.k==='consensus_bias_corrected'&&st.lead!=null){const L=bt.variables[st.v].by_lead.find(y=>y.lead_days===st.lead);ci=L&&L.awf_minus_bias_corrected_consensus_ci95}return{k:x.k,d:a[metric()]-x.m,ci,win:x.awf_win_rate}}).sort((p,q)=>p.d-q.d);
  const ext=Math.max(0.05,...items.map(i=>Math.max(Math.abs(i.d),...(i.ci?i.ci.map(Math.abs):[0]))))*1.15;
  const W=Math.max(320,Math.min(1060,c.clientWidth-40)),rowH=44,m={l:W<400?120:150,r:56,t:22,b:26},H=m.t+m.b+rowH*items.length;const x=v=>m.l+(v+ext)/(2*ext)*(W-m.l-m.r);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'AWF error minus each rival error; left of centre means AWF is closer'});
  const band=S('rect',{x:m.l,y:m.t-6,width:x(0)-m.l,height:H-m.t-m.b+12,fill:'rgba(10,132,255,.06)',rx:8});svg.appendChild(band);
  svg.appendChild(S('line',{x1:x(0),x2:x(0),y1:m.t-8,y2:H-m.b+6,stroke:'rgba(255,255,255,.28)'}));
  const lt=S('text',{x:m.l+6,y:14});lt.textContent='◂ AWF closer';lt.style.fill='#9ccbff';const rt=S('text',{x:W-m.r-6,y:14,'text-anchor':'end'});rt.textContent='rival closer ▸';svg.append(lt,rt);
  items.forEach((it,i)=>{const y=m.t+rowH*i+rowH/2;const g=S('g');const nm=S('text',{x:0,y:y+4});nm.textContent=SHORT[it.k];nm.style.fill='#f5f5f7';g.appendChild(nm);
    g.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:y,y2:y,stroke:'rgba(255,255,255,.05)'}));
    if(it.ci){g.appendChild(S('line',{x1:x(it.ci[0]),x2:x(it.ci[1]),y1:y,y2:y,stroke:'rgba(235,235,245,.5)','stroke-width':2,'stroke-linecap':'round'}));[it.ci[0],it.ci[1]].forEach(v=>g.appendChild(S('line',{x1:x(v),x2:x(v),y1:y-5,y2:y+5,stroke:'rgba(235,235,245,.5)','stroke-width':2,'stroke-linecap':'round'})))}
    const better=it.d<0;g.appendChild(S('line',{x1:x(0),x2:x(it.d),y1:y,y2:y,stroke:better?'#0A84FF':'#F76A1C','stroke-width':6,'stroke-linecap':'round',opacity:.85}));
    g.appendChild(S('circle',{cx:x(it.d),cy:y,r:6,fill:better?'#0A84FF':'#F76A1C',stroke:'#11131a','stroke-width':2}));
    const v=S('text',{x:W-4,y:y+4,'text-anchor':'end'});v.textContent=st.v==='pop'?sgn(it.d,3):sgn(it.d,2)+'°';v.style.fill='#f5f5f7';v.style.fontWeight=600;g.appendChild(v);
    const hit=S('rect',{x:0,y:y-rowH/2,width:W,height:rowH,fill:'transparent'});g.appendChild(hit);
    hit.addEventListener('pointermove',ev=>showTip(ev,'AWF vs '+lab(it.k),[[better?'#0A84FF':'#F76A1C',(st.v==='pop'?sgn(it.d,3):sgn(it.d,2)+'°'),better?'AWF closer on average':'rival closer on average'],...(it.ci?[[null,(st.v==='pop'?it.ci.map(v=>sgn(v,3)):it.ci.map(v=>sgn(v,2)+'°')).join(' to '),'95% interval']]:[]),...(ok(it.win)?[[null,Math.round(it.win*100)+'%','of cases AWF was closer']]:[])]));hit.addEventListener('pointerleave',hideTip);svg.appendChild(g)});
  c.appendChild(svg);
  const sure=items.filter(i=>i.ci&&i.ci[1]<0).length;
  c.appendChild(el('div',{cls:'muted',text:'Left of the line means AWF misses by less. Whiskers show the 95% range from resampling whole days'+(isBook()?'; '+sure+' of '+items.length+' rivals are clearly beaten.':(st.v==='pop'?'.':', available against the bias-corrected average in the back-test.'))}));
}

// Error by forecast day: one line per source.
function bylead(){
  const c=document.getElementById('bylead');c.replaceChildren(el('h3',{},el('span',{text:'Error by forecast day'})));
  c.appendChild(el('p',{cls:'ask',text:'How fast does each source lose accuracy further ahead?'}));
  const src=book();const V=src&&src.variables[st.v];const L=V?V.by_lead.filter(x=>x.n&&(isBook()||(x.tested!==false&&x.lead_days<7))):[];
  if(L.length<2){empty(c,'Needs at least two forecast days',st.mode==='live'?'Each forecast day fills in as its observations arrive.':'');return}
  const keys=[...new Set(L.flatMap(x=>Object.keys(x.sources)))].filter(k=>L.some(x=>ok(x.sources[k]?.[metric()])));
  const pooled=ranked(rowsFor(null)||{sources:{}});const br=(bestRival(pooled)||{}).k;
  const order=keys.sort((a,b)=>(a==='awf')-(b==='awf')||(a===br)-(b===br));
  const W=Math.max(340,Math.min(1060,c.clientWidth-40)),H=270,m={l:40,r:150,t:16,b:30};
  const vals=L.flatMap(x=>keys.map(k=>x.sources[k]?.[metric()]).filter(ok));const top=st.v==='pop'?Math.ceil(Math.max(...vals)*20)/20:Math.ceil(Math.max(...vals)+.2);
  const leads=L.map(x=>x.lead_days),x0=Math.min(...leads),x1=Math.max(...leads);
  const X=l=>m.l+(l-x0)/(x1-x0)*(W-m.l-m.r),Y=v=>m.t+(top-v)/top*(H-m.t-m.b);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Average error by forecast day for each source'});
  const step=st.v==='pop'?0.05:(top>6?2:1);for(let v=0;v<=top+1e-9;v+=step){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v),stroke:v===0?'rgba(255,255,255,.22)':'rgba(255,255,255,.06)'}));const t=S('text',{x:m.l-8,y:Y(v)+4,'text-anchor':'end'});t.textContent=st.v==='pop'?v.toFixed(2):v+'°';svg.appendChild(t)}
  const compact=W<600;leads.forEach(l=>{const t=S('text',{x:X(l),y:H-8,'text-anchor':'middle'});t.textContent=compact?(l===0?'D0':'D'+l):(l===0?'Today':'Day '+l);svg.appendChild(t)});
  if(st.lead!=null&&leads.includes(st.lead))svg.appendChild(S('rect',{x:X(st.lead)-18,y:m.t,width:36,height:H-m.t-m.b,rx:8,fill:'rgba(255,255,255,.05)'}));
  const ends=[];
  order.forEach(k=>{const pts=L.filter(x=>ok(x.sources[k]?.[metric()])).map(x=>[X(x.lead_days),Y(x.sources[k][metric()])]);if(!pts.length)return;const col=colorHex(k,br);const main=k==='awf'||k===br;
    const p=S('path',{d:'M'+pts.map(q=>q.join(',')).join(' L'),fill:'none',stroke:col,'stroke-width':main?2.5:1.5,'stroke-linejoin':'round','stroke-linecap':'round',opacity:main?1:.8});
    const len=2000;p.style.strokeDasharray=len;p.style.strokeDashoffset=len;p.style.transition='stroke-dashoffset 1s ease';svg.appendChild(p);requestAnimationFrame(()=>requestAnimationFrame(()=>p.style.strokeDashoffset=0));
    if(main)pts.forEach(q=>svg.appendChild(S('circle',{cx:q[0],cy:q[1],r:3.5,fill:col,stroke:'#0c0e15','stroke-width':2})));
    ends.push({k,y:pts[pts.length-1][1],x:pts[pts.length-1][0],col,main})});
  ends.sort((a,b)=>a.y-b.y);for(let i=1;i<ends.length;i++)if(ends[i].y-ends[i-1].y<14)ends[i].y=ends[i-1].y+14;
  ends.forEach(e=>{const t=S('text',{x:e.x+10,y:e.y+4});t.textContent=SHORT[e.k];t.style.fill=e.main?'#f5f5f7':'rgba(235,235,245,.62)';if(e.main)t.style.fontWeight=600;svg.appendChild(t)});
  const cross=S('line',{y1:m.t,y2:H-m.b,stroke:'rgba(255,255,255,.3)','stroke-dasharray':'3 3',opacity:0});svg.appendChild(cross);
  const hit=S('rect',{x:m.l-20,y:m.t,width:W-m.l-m.r+40,height:H-m.t-m.b,fill:'transparent'});hit.style.cursor='pointer';svg.appendChild(hit);
  const near=ev=>{const r=svg.getBoundingClientRect(),px=(ev.clientX-r.left)*W/r.width;return L.reduce((a,b)=>Math.abs(X(b.lead_days)-px)<Math.abs(X(a.lead_days)-px)?b:a)};
  hit.addEventListener('pointermove',ev=>{const l=near(ev);cross.setAttribute('x1',X(l.lead_days));cross.setAttribute('x2',X(l.lead_days));cross.setAttribute('opacity',1);
    const rows=keys.filter(k=>ok(l.sources[k]?.[metric()])).sort((a,b)=>l.sources[a][metric()]-l.sources[b][metric()]).map(k=>[colorHex(k,br),unit(l.sources[k][metric()]),SHORT[k]]);showTip(ev,leadName(l.lead_days)+' · '+(l.n||0).toLocaleString()+' cases',rows)});
  hit.addEventListener('pointerleave',()=>{cross.setAttribute('opacity',0);hideTip()});
  hit.addEventListener('click',ev=>{const l=near(ev);st.lead=st.lead===l.lead_days?null:l.lead_days;go()});
  c.appendChild(svg);c.appendChild(el('div',{cls:'muted',text:'Click a day to focus the leaderboard on it. '+(!isBook()?'Back-test '+mdy(bt.period[0])+' to '+mdy(bt.period[1])+'; day 7 was not separately testable.':'')}));
}

// Live: rolling 7-day error for the next three days, over time.
function timeline(){
  const win=st.mode==='live'?7:30;const c=document.getElementById('time');c.replaceChildren(el('h3',{},el('span',{text:'Over time'}),el('span',{text:(st.lead==null?'Days 1 to 3':leadName(st.lead))+', '+win+'-day rolling'})));
  c.appendChild(el('p',{cls:'ask',text:st.mode==='live'?'Is AWF staying ahead week after week?':'Is AWF staying ahead month after month?'}));
  if(!isBook()||st.v==='pop'){empty(c,st.v==='pop'?'Shown for highs and lows':'Live view only','Switch to Live'+(st.v==='pop'?' and Highs or Lows':'')+' to see the trend as days accumulate.');return}
  const T=dayRows(st.v);if(T.length<2){empty(c,'Building up','The trend line starts after two observed days. '+T.length+' so far.');return}
  const keys=['awf','gem_seamless','ecmwf_ifs025','gfs_seamless','consensus'];const br=(bestRival(ranked(book().variables[st.v].all_leads).filter(x=>keys.includes(x.k)))||{}).k;
  const roll=T.map((d,i)=>{const w=T.slice(Math.max(0,i-win+1),i+1);const o={date:d.date};keys.forEach(k=>{const s=w.reduce((a,x)=>a+(x[k+'_sum']||0),0),n=w.reduce((a,x)=>a+(x[k+'_n']||0),0);o[k]=n?s/n:null});return o});
  const W=Math.max(340,Math.min(1060,c.clientWidth-40)),H=240,m={l:40,r:W<600?100:120,t:12,b:30};const vals=roll.flatMap(r=>keys.map(k=>r[k]).filter(ok));const lo=Math.max(0,Math.floor(Math.min(...vals)-.3)),hi=Math.ceil(Math.max(...vals)+.3);
  const X=i=>m.l+i/(roll.length-1)*(W-m.l-m.r),Y=v=>m.t+(hi-v)/(hi-lo)*(H-m.t-m.b);
  const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,width:'100%',role:'img','aria-label':'Rolling average error over time'});
  for(let v=lo;v<=hi;v+=hi-lo>4?1:.5){svg.appendChild(S('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v),stroke:'rgba(255,255,255,.06)'}));const t=S('text',{x:m.l-8,y:Y(v)+4,'text-anchor':'end'});t.textContent=v.toFixed(v%1?1:0)+'°';svg.appendChild(t)}
  const every=Math.ceil(roll.length/(W<600?4:8));roll.forEach((r,i)=>{if(i%every===0||i===roll.length-1){const t=S('text',{x:X(i),y:H-8,'text-anchor':'middle'});t.textContent=st.mode==='live'?md(r.date):monYr(+r.date.slice(0,4),+r.date.slice(5,7));svg.appendChild(t)}});
  // Area where AWF is ahead of the best rival.
  if(br){const pa=roll.map((r,i)=>[X(i),Y(r.awf)]),pb=roll.map((r,i)=>[X(i),Y(r[br])]).reverse();if(pa.every(p=>ok(p[1]))&&pb.every(p=>ok(p[1])))svg.appendChild(S('path',{d:'M'+[...pa,...pb].map(p=>p.join(',')).join(' L')+'Z',fill:'rgba(10,132,255,.08)'}))}
  const order=keys.slice().sort((a,b)=>(a==='awf')-(b==='awf')||(a===br)-(b===br));const ends=[];
  order.forEach(k=>{const pts=roll.map((r,i)=>[X(i),Y(r[k])]).filter(p=>ok(p[1]));if(pts.length<2)return;const main=k==='awf'||k===br;const col=colorHex(k,br);
    svg.appendChild(S('path',{d:'M'+pts.map(p=>p.join(',')).join(' L'),fill:'none',stroke:col,'stroke-width':main?2.5:1.5,'stroke-linejoin':'round',opacity:main?1:.75}));ends.push({k,x:pts[pts.length-1][0],y:pts[pts.length-1][1],main})});
  ends.sort((a,b)=>a.y-b.y);for(let i=1;i<ends.length;i++)if(ends[i].y-ends[i-1].y<14)ends[i].y=ends[i-1].y+14;
  ends.forEach(e=>{const t=S('text',{x:e.x+10,y:e.y+4});t.textContent=SHORT[e.k];t.style.fill=e.main?'#f5f5f7':'rgba(235,235,245,.62)';if(e.main)t.style.fontWeight=600;svg.appendChild(t)});
  const cross=S('line',{y1:m.t,y2:H-m.b,stroke:'rgba(255,255,255,.3)','stroke-dasharray':'3 3',opacity:0});svg.appendChild(cross);
  const hit=S('rect',{x:m.l,y:m.t,width:W-m.l-m.r,height:H-m.t-m.b,fill:'transparent'});svg.appendChild(hit);
  hit.addEventListener('pointermove',ev=>{const r=svg.getBoundingClientRect(),px=(ev.clientX-r.left)*W/r.width;const i=Math.max(0,Math.min(roll.length-1,Math.round((px-m.l)/(W-m.l-m.r)*(roll.length-1))));cross.setAttribute('x1',X(i));cross.setAttribute('x2',X(i));cross.setAttribute('opacity',1);
    showTip(ev,win+' days to '+mdy(roll[i].date),keys.filter(k=>ok(roll[i][k])).sort((a,b)=>roll[i][a]-roll[i][b]).map(k=>[colorHex(k,br),unit(roll[i][k]),SHORT[k]]))});
  hit.addEventListener('pointerleave',()=>{cross.setAttribute('opacity',0);hideTip()});
  c.appendChild(svg);c.appendChild(el('div',{cls:'muted',text:'Average miss over the previous '+win+' observed days, '+aheadText()+'. Shaded where AWF is ahead of '+(SHORT[br]||'the best rival')+'.'}));
}

// By city
let sortKey='margin',sortDir=1;
function cities(){
  const c=document.getElementById('cities');c.replaceChildren(el('h3',{},el('span',{text:'By city'}),el('span',{text:isBook()?'Days 1 to 3':'Back-test, tomorrow'})));
  c.appendChild(el('p',{cls:'ask',text:'Where does AWF help most?'}));
  if(st.v==='pop'){empty(c,'Shown for highs and lows','City results compare temperature errors.');return}
  let rows;
  if(isBook()){rows=(book().variables[st.v].stations||[]).map(s=>{const rv=['gem_seamless','ecmwf_ifs025','gfs_seamless','consensus'].filter(k=>ok(s[k])).sort((a,b)=>s[a]-s[b]);return{name:nice(s.label),awf:s.awf,rk:rv[0],rv:s[rv[0]],n:s.n}})}
  else{rows=(bt.variables[st.v].stations_lead1||[]).map(s=>({name:nice(B.stations[s.station]||s.station),awf:s.awf,rk:'consensus_bias_corrected',rv:s.consensus_bias_corrected,n:s.n}))}
  rows=rows.filter(r=>ok(r.awf)&&ok(r.rv)).map(r=>({...r,margin:r.awf-r.rv}));
  if(!rows.length){empty(c,'No city results yet','They fill in as forecasts are observed.');return}
  const get={name:r=>r.name,awf:r=>r.awf,rv:r=>r.rv,margin:r=>r.margin,n:r=>r.n};rows.sort((a,b)=>{const x=get[sortKey](a),y=get[sortKey](b);return(x<y?-1:x>y?1:0)*sortDir});
  const ext=Math.max(.1,...rows.map(r=>Math.abs(r.margin)));
  const t=el('table');const th=el('tr');[['name','City'],['awf','AWF'],['rv',isBook()?'Best model':'Models, bias removed'],['margin','AWF vs it'],['n','Cases']].forEach(([k,lab])=>{const e=el('th',{text:lab+(sortKey===k?(sortDir>0?' ↑':' ↓'):''),tabindex:0,'aria-sort':sortKey===k?(sortDir>0?'ascending':'descending'):'none'});const f=()=>{sortDir=sortKey===k?-sortDir:1;sortKey=k;cities();const nt=[...document.querySelectorAll('th')].find(x=>x.textContent.startsWith(lab));if(nt)nt.focus()};e.onclick=f;e.onkeydown=ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();f()}};th.appendChild(e)});
  const thead=el('thead');thead.appendChild(th);t.appendChild(thead);const tb=el('tbody');
  rows.forEach(r=>{const tr=el('tr');const mb=el('span',{cls:'mbar'});const i=el('i');const w=Math.abs(r.margin)/ext*50;i.style.width=w+'%';i.style.left=r.margin<0?(50-w)+'%':'50%';i.style.background=r.margin<0?'#0A84FF':'#F76A1C';mb.appendChild(i);
    const mt=el('td');mt.append(sgn(r.margin,2)+'°',mb);
    [r.name,r.awf.toFixed(2)+'°',(isBook()?SHORT[r.rk]+' ':'')+r.rv.toFixed(2)+'°'].forEach(v=>tr.appendChild(el('td',{text:v})));tr.appendChild(mt);tr.appendChild(el('td',{text:(r.n||0).toLocaleString()}));tb.appendChild(tr)});
  t.appendChild(tb);c.appendChild(t);
  const ahead=rows.filter(r=>r.margin<0).length;c.appendChild(el('div',{cls:'muted',text:'AWF is closer in '+ahead+' of '+rows.length+' cities. Negative means AWF misses by less. Click a column to sort.'}));c.lastChild.style.marginTop='10px';
}

// Daily wins: per valid day, AWF's average miss against each rival's (forecasts 1 to 3 days ahead).
let winKey='all_three_models';
const WIN_KEYS=[['all_three_models','All three models'],['gem_seamless','GEM'],['ecmwf_ifs025','ECMWF'],['gfs_seamless','GFS'],['consensus_bias_corrected','Averaged, bias removed']];
function dayResult(d,k){const n=d.awf_n||0;if(n<B.min_cases_per_day)return null;const a=d.awf_sum/n;const m=x=>d[x+'_n']?d[x+'_sum']/d[x+'_n']:null;
  if(k==='all_three_models'){const v=['gem_seamless','ecmwf_ifs025','gfs_seamless'].map(m);if(v.some(x=>x==null))return null;return{a,b:Math.min(...v),win:v.every(x=>a<x)}}
  const b=m(k);if(b==null)return null;return{a,b,win:a<b,tie:a===b}}
// Day rows for the chosen lead: leads 1-3 pooled for "All days", otherwise that lead alone.
function dayRows(v){const V=book().variables[v];if(st.lead==null||!V.daily_by_lead)return V.timeline||[];const D=V.daily_by_lead,X=D.by_lead[String(st.lead)];if(!X)return[];
  return D.dates.map((d,i)=>{const o={date:d,n:X.n[i]};for(const k of Object.keys(X)){if(k==='n'||k.endsWith('_n'))continue;const n=(X[k+'_n']||X.n)[i];if(n){o[k+'_sum']=X[k][i];o[k+'_n']=n}}return o}).filter(o=>o.n)}
function tally(rows,k){let days=0,wins=0,l30d=0,l30w=0;const N=rows.length;rows.forEach((d,i)=>{const r=dayResult(d,k);if(!r)return;days++;if(r.win)wins++;if(i>=N-30){l30d++;if(r.win)l30w++}});return{days,wins,last30_days:l30d,last30_wins:l30w}}
function gapWhy(date,v){const L=st.lead==null?null:st.lead;const b=book();
  if(st.mode!=='live'&&rec){const start=rec.record_start||rec.first_issue;const issued=new Date(date+'T12:00:00');issued.setDate(issued.getDate()-(L==null?1:L));
    if(issued.toISOString().slice(0,10)<start)return'The record starts with forecasts issued '+mdy(start)+', so no forecast this far ahead exists for this day.';
    const leads=L==null?['1','2','3']:[String(L)];const miss=leads.map(l=>(rec.gaps||{})[l]&&(rec.gaps||{})[l][date]).filter(Boolean);
    if(miss.length)return miss[0]+'\u2019s forecast for this day is missing from the model archive, and every day is scored only when all three models are there.';
    return'Fewer than '+B.min_cases_per_day+' cities had both a forecast and an observation that day.'}
  return'No forecast was issued or observed for this day, or fewer than '+B.min_cases_per_day+' cities could be scored.'}
const aheadText=()=>st.lead==null?'forecasts 1 to 3 days ahead':st.lead===0?'forecasts for the day they were issued':'forecasts '+st.lead+' day'+(st.lead>1?'s':'')+' ahead';
function wins(){
  const c=document.getElementById('wins');c.replaceChildren(el('h3',{},el('span',{text:'Daily wins'}),el('span',{text:modeName()+' · '+(st.v==='tmin'?'lows':'highs')+' · '+(st.lead==null?'days 1 to 3':leadName(st.lead).toLowerCase())})));
  c.appendChild(el('p',{cls:'ask',text:'On how many days did AWF beat each rival?'}));
  if(!isBook()){empty(c,'Daily results need day-by-day scores','Switch to Live'+(B.backtest&&!rec?'':' or Full record')+' to see each day.');return}
  const v=st.v==='pop'?'tmax':st.v;const T=dayRows(v);const W=Object.fromEntries(WIN_KEYS.map(([k])=>[k,tally(T,k)]));
  const keys=WIN_KEYS.filter(([k])=>W[k]&&W[k].days);if(!keys.length){empty(c,'No complete days yet','A day counts once at least '+B.min_cases_per_day+' city forecasts for it are scored.');return}
  if(!keys.some(([k])=>k===winKey))winKey=keys[0][0];
  const tiles=el('div',{cls:'wt',role:'group','aria-label':'Choose a rival'});
  keys.forEach(([k,name])=>{const w=W[k];const b=el('button',{type:'button','aria-pressed':String(k===winKey)});const pctv=Math.round(w.wins/w.days*100);
    const bar=el('div',{cls:'bar'});const fill=el('i');bar.appendChild(fill);
    b.append(el('div',{cls:'who',text:k==='all_three_models'?'vs all three at once':'vs '+name}),el('div',{cls:'big'},w.wins.toLocaleString(),el('small',{text:' of '+w.days.toLocaleString()+' days'})),bar,
      el('div',{cls:'l30',text:pctv+'% won'+(w.last30_days?' · last '+Math.min(30,w.last30_days)+': '+w.last30_wins:'')}));
    b.onclick=()=>{winKey=k;wins()};tiles.appendChild(b);requestAnimationFrame(()=>requestAnimationFrame(()=>fill.style.width=pctv+'%'))});
  c.appendChild(tiles);
  // Calendar: one row per month, one square per day.
  const byMonth=new Map();T.forEach(d=>{const k=d.date.slice(0,7);if(!byMonth.has(k))byMonth.set(k,{});byMonth.get(k)[+d.date.slice(8,10)]=d});
  const cal=el('div',{cls:'cal',role:'img','aria-label':'Each square is one day: blue when AWF won, orange when it lost'});
  [...byMonth.keys()].sort().reverse().forEach(mk=>{const [y,mo]=mk.split('-').map(Number);const dim=new Date(y,mo,0).getDate();
    cal.appendChild(el('div',{text:monYr(y,mo)}));
    const row=el('div',{cls:'days'});
    const lastV=book().last_valid||'';for(let dd=1;dd<=31;dd++){if(dd>dim||(mk+'-'+String(dd).padStart(2,'0'))>lastV){row.appendChild(el('span'));continue}const d=byMonth.get(mk)[dd];const r=d&&dayResult(d,winKey);
      const date=mk+'-'+String(dd).padStart(2,'0');const sq=el('span',{cls:'d'+(r?(r.win?' w':r.tie?' n':' l'):' x')});
      if(!r){const why=gapWhy(date,v);sq.addEventListener('pointermove',ev=>showTip(ev,mdy(date)+' · not scored',[[null,'',why]]));sq.addEventListener('pointerleave',hideTip)}
      if(r){sq.addEventListener('pointermove',ev=>showTip(ev,mdy(date)+(r.win?' · AWF won':' · AWF lost'),[['#0A84FF',r.a.toFixed(2)+'°','AWF average miss'],['#F76A1C',r.b.toFixed(2)+'°',winKey==='all_three_models'?'best of GEM, ECMWF, GFS':SHORT[winKey]],[null,String(d.n),'city forecasts']]));sq.addEventListener('pointerleave',hideTip)}
      row.appendChild(sq)}
    cal.appendChild(row)});
  c.appendChild(cal);
  const leg=el('div',{cls:'legend'});leg.style.marginTop='12px';[['#0A84FF','AWF won the day'],['#F76A1C','Rival won the day'],['transparent','Not scored (hover for why)']].forEach(([col,t])=>{const k=el('span',{cls:'key'});k.style.background=col;if(col==='transparent')k.style.boxShadow='inset 0 0 0 1.5px rgba(235,235,245,.28)';leg.appendChild(el('span',{},k,t))});c.appendChild(leg);
  c.appendChild(el('div',{cls:'muted',text:'A day is a win when AWF\'s average miss over all cities, for '+aheadText()+', is smaller than the rival\'s'+(winKey==='all_three_models'?' (here: smaller than each of GEM, ECMWF and GFS)':'')+'. '+(st.v==='pop'?'Shown for daily highs. ':'')+(st.mode==='live'?'Live days fill in about two days after each forecast.':'New days are added by every daily run.')}));
}

function about(){
  const a=document.getElementById('about');a.replaceChildren();const ul=el('ul');B.rules.forEach(r=>ul.appendChild(el('li',{text:r})));a.appendChild(ul);
  if(rec)a.appendChild(el('p',{cls:'muted',text:'Full record: '+mdy(rec.first_issue)+' to '+mdy(rec.last_issue)+' issue days, '+rec.issue_days_scored+' days. Model inputs in the full record come from the Open-Meteo Previous Runs archive and are a day older than live inputs, so live accuracy should be at least as good if the models behave the same.'}));
  if(bt&&!rec)a.appendChild(el('p',{cls:'muted',text:'Back-test: '+mdy(bt.period[0])+' to '+mdy(bt.period[1])+', '+(bt.label||'retrospective')+'. In the back-test, model inputs were a day older than live inputs, so live accuracy should be at least as good if the models behave the same.'}));
  const dl=el('p',{cls:'muted'});dl.append('Data: ',el('a',{href:'scoreboard.json',text:'scoreboard.json'}),'  ·  ',el('a',{href:'../../../evidence/awf_v2_holdout_test.json',text:'back-test evidence'}));a.appendChild(dl);
}

function go(){history.replaceState(null,'','#'+[st.mode,st.v,st.lead==null?'all':st.lead].join('/'));hideTip();controls();wins();board();h2h();bylead();timeline();cities()}
hero();go();about();
let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(()=>{bylead();timeline();h2h();},150)});
document.getElementById('footer').append('Observations: Environment and Climate Change Canada. Model forecasts (GEM, ECMWF IFS, GFS): weather data by ',el('a',{href:'https://open-meteo.com/',text:'Open-Meteo.com'}),' (',el('a',{href:'https://creativecommons.org/licenses/by/4.0/',text:'CC BY 4.0'}),'). Experimental, not an official forecast.');
</script></body></html>
"""


def render_page(root, board):
    text = json.dumps(board, allow_nan=False).replace("</", "<\\/")
    out = Path(root) / "outputs/daily/scoreboard/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(TEMPLATE.replace("__PAYLOAD__", text), encoding="utf-8")
    return out
