"""Render the weather web as one self-contained, offline HTML page.

A research snapshot from research/weather_graph.py, kept apart from the forecast. The page
is the web itself, filling the window: drag, pinch and tap to travel from one light to the
next. Words are kept to a small card, with the numbers behind a "Details" button.

Each far-away pattern is a named hub. Every event sits around one pattern it is linked to,
the rarest if there are several, and lines run to all of them. Events with no linked
pattern form a cluster of their own. Type of event shows as shape as well as colour.
The "List" button holds the same content in words, for keyboards and screen readers.

Motion is short: the web opens out once, and sparks run along the links of a light that
was just tapped. Both are off when the system asks for reduced motion.
"""

import json
from pathlib import Path

from .common import page

CSS = r"""
:root{--warm:#D9480F;--cold:#1450C8;--wet:#00806F;--swing:#9333EA;--miss:#142033}
:root[data-theme=dark]{--warm:#FF8A4C;--cold:#6B9DFF;--wet:#27BFA6;--swing:#D07BFF;--miss:#EDF1F7}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--warm:#FF8A4C;--cold:#6B9DFF;--wet:#27BFA6;--swing:#D07BFF;--miss:#EDF1F7}}
body{height:100vh;height:100dvh;display:flex;flex-direction:column;overflow:hidden}
main{flex:1;position:relative;min-height:0;overflow:hidden}
#stage{position:absolute;inset:0;touch-action:none;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;cursor:grab}
#stage:focus-visible{outline-offset:-4px}#stage.drag{cursor:grabbing}#stage.hit{cursor:pointer}
#stage canvas{display:block;width:100%;height:100%}
.over{position:absolute;left:0;right:0;pointer-events:none;padding:12px 16px}.over>*{pointer-events:auto}
#head{top:0;pointer-events:none}#head h1,#head p{pointer-events:none}
#head p{margin:0;font-size:16px;line-height:1.35}
.kinds{display:flex;gap:6px;margin-top:8px;max-width:460px}
.kinds button{flex:1 1 0;min-width:0;min-height:52px;padding:5px 2px 3px;border:1px solid var(--edge);border-radius:8px;background:var(--surface);cursor:pointer;display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:16px;line-height:1.2}
.kinds svg{width:16px;height:16px}.kinds button[aria-pressed=false]{background:none;border-style:dashed;color:var(--sub);text-decoration:line-through}.kinds button[aria-pressed=false] svg{opacity:.35}
#foot{bottom:0;display:flex;flex-direction:column;gap:10px;padding-bottom:max(12px,env(safe-area-inset-bottom))}
.tools{display:flex;gap:8px;justify-content:space-between}.tools div{display:flex;gap:8px}.tools .btn{min-width:48px;justify-content:center;padding-inline:14px}
.card{background:var(--surface);border:1px solid var(--edge);border-radius:12px;padding:12px 12px 12px 16px;max-width:460px;width:100%}
.card .t{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}.card h2{font-size:20px;padding-top:9px}.card h2:focus{outline:0}
.card p{margin:4px 0 0}.card .hop{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.card .hop .btn{padding-inline:12px}
.link{border:0;background:none;padding:0;min-height:44px;color:var(--accent);text-decoration:underline;text-underline-offset:3px;cursor:pointer;text-align:left}
.plain{list-style:none;margin:8px 0 0;padding:0}
.choices small{display:block;font-size:16px;font-weight:400;color:var(--sub)}
.two{display:grid;gap:12px}.two select{width:100%}
@media (max-width:900px){#head{background:var(--bg);border-bottom:1px solid var(--line);padding:8px 16px 10px}}
@media (max-width:760px){header.site .bar{padding-top:4px}#foot .card{max-width:none}}
@media (max-width:370px){.tools,.tools div{gap:6px}.tools .btn{min-width:44px;padding-inline:8px}.kinds{gap:4px}.kinds button{font-size:15px}}
@media (max-width:760px) and (max-height:720px){.card:not(.hide){margin-bottom:0}#foot:has(.card:not(.hide)) .tools{display:none}}
@media (max-height:520px){body{height:auto;overflow:auto}main{flex:none;height:520px}}
"""

BODY = r"""<main id="main" aria-label="Weather web">
<div id="stage" tabindex="0" role="group" aria-label="Weather web. Arrow keys move, plus and minus zoom. The List button holds the same content in words."><canvas id="cv" aria-hidden="true"></canvas></div>
<div class="over" id="head"><h1 class="vh">Weather web</h1><p class="sub" id="stamp"></p><div class="kinds" id="kinds" role="group" aria-label="Show or hide types of event"></div></div>
<div class="over" id="foot"><div aria-live="polite"><div class="card hide" id="card"></div></div><div class="tools" id="tools"></div></div>
</main>"""

SCRIPT = r"""
const G=DATA,KIND={heat:['Unusual warmth','unusually warm days'],cold:['Unusual cold','unusually cold days'],heavy_precip:['Heavy rain or snow','days of heavy rain or snow'],swing:['Sudden temperature swing','sudden temperature swings'],model_miss:['Forecast models missed','days the weather models missed badly'],reported:['Reported elsewhere','reported events']};
// Plain words for each pattern. Anything new falls back to its own label and description.
const PLAIN={enso_el_nino:['El Niño','The tropical Pacific Ocean is warmer than usual.'],enso_la_nina:['La Niña','The tropical Pacific Ocean is cooler than usual.'],
  ao_negative:['weak Arctic winds','The winds that circle the Arctic are weak, so cold air can spill south. Scientists call this a negative Arctic Oscillation.'],
  ao_positive:['strong Arctic winds','The winds that circle the Arctic are strong and keep cold air locked in the north. Scientists call this a positive Arctic Oscillation.'],
  nao_negative:['slow Atlantic winds','High pressure near Greenland slows the usual west-to-east winds. Scientists call this a negative North Atlantic Oscillation.'],
  nao_positive:['fast Atlantic winds','Winds blow strongly from west to east across eastern North America and the Atlantic, bringing mild air. Scientists call this a positive North Atlantic Oscillation.'],
  pna_positive:['northwest winds aloft','High pressure over western North America steers air into Ontario from the northwest. Scientists call this a positive Pacific-North American pattern.'],
  pna_negative:['southwest winds aloft','Low pressure over western North America steers air into Ontario from the southwest. Scientists call this a negative Pacific-North American pattern.'],
  mjo_phase_8_1_2:['tropical storminess near the Americas and Africa','A slow-moving band of tropical storms, the Madden-Julian Oscillation, sits over the Americas and Africa.'],
  mjo_phase_4_5_6:['tropical storminess near Indonesia','A slow-moving band of tropical storms, the Madden-Julian Oscillation, sits near Indonesia.'],
  ssw:['a sudden warming high above the Arctic','Air some 30 km above the Arctic warms within days and disturbs the winds below.'],wildfire_smoke:['western wildfire smoke','Thick smoke from western Canada blocks sunshine.'],volcanic:['a major volcanic eruption','Fine particles high in the air dim the sun for a year or two.'],
  typhoon_recurvature:['a Pacific typhoon turning north','A typhoon that curves north can bend the high winds over North America days later.'],atmospheric_river:['a stream of Pacific moisture','Moist air carried inland from the Pacific.'],
  gulf_moisture:['the remains of a tropical storm','What is left of an Atlantic or Gulf of Mexico storm passes near southern Ontario.'],lake_effect:['lake-effect snow conditions','Cold air crosses open lake water and drops narrow bands of snow.'],arctic_sea_ice_low:['low Arctic sea ice','Autumn sea ice in the Arctic was among the lowest seen to that date.']};
const N=G.nodes,byId={};N.forEach((n,i)=>{n.i=i;byId[n.id]=n;n.links=[]});
const E=G.edges.map(([a,b,rel,gap])=>({a:N[a],b:N[b],rel,gap}));E.forEach(e=>{e.a.links.push(e);e.b.links.push(e)});
const DRV=N.filter(n=>n.type==='driver'),EV=N.filter(n=>n.type!=='driver'),STATS=G.driver_stats||[];
const dname=n=>(PLAIN[n.id]||[n.label])[0],dwhy=n=>(PLAIN[n.id]||[0,n.basis||''])[1],kindOf=n=>n.type==='reported'?'reported':n.kind;
const when=n=>n.end&&n.end!==n.start?mdy(n.start)+' to '+mdy(n.end):mdy(n.start),ename=n=>n.type==='reported'?n.label:KIND[n.kind][0]+', '+when(n);
const share=v=>num(v*100,v<.1?1:0)+'%',clear=s=>s.ci95&&(s.ci95[0]>1||s.ci95[1]<1);
const months=m=>{if(!m||m.length>11)return'all year';const nm=x=>new Date(2024,x-1,15).toLocaleDateString('en-CA',{month:'long'}),s=m.find(x=>!m.includes(x===1?12:x-1)),e=m.find(x=>!m.includes(x===12?1:x+1));return nm(s)+' to '+nm(e)};
const soon=w=>!w?'soon after':w[1]===0?'in the same month':w[0]===0?'within '+count(w[1],'day'):w[0]+' to '+w[1]+' days later';
const built=mdy(G.generated);
$('stamp').textContent='Research snapshot built '+built;
const few=a=>a.length>4?a.slice(0,4).join(', ')+' and '+(a.length-4)+' more':list(a);
const NOTE='Links show what happened close together, not what caused what.';
const measured=STATS.filter(s=>ok(s.lift)&&s.ci95&&byId[s.driver]&&KIND[s.event_kind]);
const go=(n,text)=>{const b=el('button',{type:'button',cls:'link',text:text||(n.type==='driver'?cap(dname(n)):ename(n))});b.onclick=()=>{document.querySelectorAll('dialog').forEach(d=>d.close());select(n,true)};return b};
function driver(x,n){x.append(el('p',{text:dwhy(n)}),el('p',{cls:'sub',text:'Scientific name: '+n.label+'. Season checked: '+months(n.months)+'.'+(n.has_data?'':' No data source yet, so it has no links.')}));
  const seen=measured.filter(clear).length;
  const st=STATS.filter(s=>s.driver===n.id&&ok(s.lift)&&KIND[s.event_kind]);if(st.length)x.append(tableOf('How often each kind of event followed',['Event','Days following it','Other days','Verdict'],st.map(s=>[KIND[s.event_kind][0],share(s.event_rate_primed),share(s.event_rate_not_primed),clear(s)?(s.lift>1?'more common':'less common'):s.ci95?'no clear link':'too few years'])));
  if(st.length)x.append(el('p',{cls:'sub',text:''+seen+' of the '+measured.length+' links tested stood out, and one or two can do so by luck. '+NOTE}));
  const ev=n.links.map(e=>e.a===n?e.b:e.a).filter(m=>m.type!=='driver').sort((a,b)=>(b.severity||0)-(a.severity||0));if(ev.length)x.append(el('p',{text:count(ev.length,'linked event')+'. The biggest:'}),el('ul',{cls:'plain'},ev.slice(0,5).map(m=>el('li',{},go(m)))))}
function event_(x,n){if(n.type==='reported'){x.append(el('p',{text:'Reported in a NOAA discussion. Regions: '+list(n.regions||[])+'.'}));return}
  x.append(el('p',{text:(n.tier==='core'?'A widespread event':'A smaller or more local event')+' in '+list(n.cities)+'.'}));
  const P=Object.entries(n.peak||{});if(P.length)x.append(tableOf('Readings on the most unusual day',['City','High °C','Rain or snow, mm',...(P.some(r=>ok(r[1][3]))?['Models missed by °C']:[])],P.map(([c,r])=>[c,num(r[0]),num(r[2]),...(P.some(q=>ok(q[1][3]))?[num(r[3])]:[])])));
  const D=n.links.filter(e=>e.rel!==1),B=n.links.filter(e=>e.rel===1);
  if(D.length)x.append(el('h3',{text:'Patterns before or during it',style:'margin-top:24px'}),el('ul',{cls:'plain'},D.map(e=>el('li',{},go(e.a),ok(e.gap)&&e.gap>0?', '+count(e.gap,'day')+' earlier':', at the same time'))));
  if(B.length)x.append(el('h3',{text:'Events just before or after',style:'margin-top:24px'}),el('ul',{cls:'plain'},B.map(e=>el('li',{},go(e.a===n?e.b:e.a),e.a===n?', after':', before'))));
  if(n.links.length)x.append(el('p',{cls:'sub',text:NOTE}))}

// Layout. Hubs are packed to suit the shape of the window, and each hub's events spiral out around it.
const LOOK={heat:['Warm','--warm'],cold:['Cold','--cold'],heavy_precip:['Wet','--wet'],swing:['Swing','--swing'],model_miss:['Missed','--miss'],reported:['Other','--other']};
const kinds=Object.keys(LOOK).filter(k=>EV.some(n=>kindOf(n)===k)),on=Object.fromEntries(kinds.map(k=>[k,true]));
const NONE={name:'No pattern found',own:[],x:0,y:0},HUBS=[...DRV.filter(d=>d.links.length),NONE];HUBS.forEach(h=>h.own=[]);
let local=false;const seen=n=>n.type==='driver'?n.links.length>0:on[kindOf(n)]&&(local||n.tier!=='candidate'||n===sel);
function layout(aspect){HUBS.forEach(h=>h.own=[]);
  EV.filter(n=>local||n.tier!=='candidate').concat(sel&&!local&&sel.tier==='candidate'?[sel]:[]).forEach(n=>{const d=n.links.filter(e=>e.rel!==1&&e.a.type==='driver').map(e=>e.a).sort((a,b)=>a.links.length-b.links.length)[0];(d||NONE).own.push(n)});
  HUBS.forEach((h,i)=>{h.own.sort((a,b)=>(b.severity||0)-(a.severity||0));h.gap=h===NONE?.72:1.05;h.r=h.gap*Math.sqrt(h.own.length+7)+(h===NONE?1.2:2.2);const t=i*2.39996,q=9*Math.sqrt(i);h.x=Math.cos(t)*q*Math.sqrt(aspect);h.y=Math.sin(t)*q/Math.sqrt(aspect)});
  for(let k=0;k<500;k++){HUBS.forEach(h=>{h.x*=1-.012/aspect;h.y*=1-.012*aspect});for(let i=0;i<HUBS.length;i++)for(let j=i+1;j<HUBS.length;j++){const a=HUBS[i],b=HUBS[j],dx=b.x-a.x||.01,dy=b.y-a.y||.01,d=Math.hypot(dx,dy),o=a.r+b.r-d;if(o>0){const m=o/d/2;a.x-=dx*m;a.y-=dy*m;b.x+=dx*m;b.y+=dy*m}}}
  HUBS.forEach(h=>h.own.forEach((n,i)=>{const q=h.gap*Math.sqrt(i+7),t=i*2.39996;n.x=h.x+Math.cos(t)*q;n.y=h.y+Math.sin(t)*q;n.hub=h}));
  const xs=HUBS.flatMap(h=>[h.x-h.r,h.x+h.r]),ys=HUBS.flatMap(h=>[h.y-h.r,h.y+h.r]);world=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]}

// Drawing and movement.
let sel=null,hov=null,world,W=0,H=0,cam={x:0,y:0,s:1},home=1,tween=null,bloom=1,spark=0,frame=0,trail=[];
const stage=$('stage'),cv=$('cv'),ctx=cv.getContext('2d'),calm=matchMedia('(prefers-reduced-motion: reduce)');
const X=n=>W/2+(n.x-cam.x)*cam.s,Y=n=>H/2+(n.y-cam.y)*cam.s,room=()=>{const t=$('head').offsetHeight,b=$('foot').offsetHeight,wide=W>900;return{t,b:wide?70:b,l:wide&&sel?490:0}};
function shape(c,k,x,y,r){if(k==='heat'){c.moveTo(x,y-r*1.2);c.lineTo(x+r*1.1,y+r*.8);c.lineTo(x-r*1.1,y+r*.8);c.closePath()}else if(k==='cold'){c.moveTo(x,y+r*1.2);c.lineTo(x+r*1.1,y-r*.8);c.lineTo(x-r*1.1,y-r*.8);c.closePath()}
  else if(k==='swing'){c.moveTo(x,y-r*1.25);c.lineTo(x+r*1.25,y);c.lineTo(x,y+r*1.25);c.lineTo(x-r*1.25,y);c.closePath()}else if(k==='model_miss')c.rect(x-r*.85,y-r*.85,r*1.7,r*1.7);else{c.moveTo(x+r,y);c.arc(x,y,r,0,7)}}
const size=n=>Math.max(1.8,Math.min(13,cam.s*(.24+.05*Math.min(3,n.severity||0))))*(n.tier==='candidate'?.7:1);
const other=e=>e.a===sel?e.b:e.a;let C={};const paint=()=>{const c=getComputedStyle(document.documentElement);C={};['--ink','--sub','--accent','--bg','--edge','--surface','--other',...kinds.map(k=>LOOK[k][1])].forEach(v=>C[v]=c.getPropertyValue(v).trim());C.font=getComputedStyle(document.body).fontFamily};
function draw(){if(!W)return;const near=new Set(sel?[sel,...sel.links.map(other)]:[]),e1=1-Math.pow(1-bloom,3),px=n=>n.hub?W/2+(n.hub.x+(n.x-n.hub.x)*e1-cam.x)*cam.s:X(n),py=n=>n.hub?H/2+(n.hub.y+(n.y-n.hub.y)*e1-cam.y)*cam.s:Y(n);
  ctx.clearRect(0,0,W,H);ctx.lineCap='round';
  // Every link, faint; then the chosen light's own links.
  ctx.strokeStyle=C['--edge'];ctx.lineWidth=1;ctx.globalAlpha=(sel?.07:.2)*e1;ctx.beginPath();E.forEach(e=>{if(e.rel===1||!seen(e.a)||!seen(e.b)||!e.b.hub)return;ctx.moveTo(px(e.a),py(e.a));ctx.lineTo(px(e.b),py(e.b))});ctx.stroke();
  const mine=sel?sel.links.filter(e=>seen(other(e))&&(other(e).hub||other(e).type==='driver')):[];
  if(sel){ctx.globalAlpha=mine.length>60?.45:.85;ctx.strokeStyle=C['--accent'];ctx.lineWidth=mine.length>60?1:2;ctx.beginPath();mine.forEach(e=>{ctx.moveTo(px(e.a),py(e.a));ctx.lineTo(px(e.b),py(e.b))});ctx.stroke()}
  kinds.forEach(k=>{if(!on[k])return;ctx.fillStyle=C[LOOK[k][1]];for(const lit of[false,true]){ctx.globalAlpha=lit?1:.13;ctx.beginPath();let any=false;EV.forEach(n=>{if(kindOf(n)!==k||!n.hub||!seen(n)||(sel?near.has(n):true)!==lit)return;const x=px(n),y=py(n);if(x<-20||y<-20||x>W+20||y>H+20)return;any=true;shape(ctx,k,x,y,size(n)*(n===sel?1.7:1))});if(any)ctx.fill()}});ctx.globalAlpha=1;
  if(sel&&sel.type!=='driver'){ctx.strokeStyle=C['--ink'];ctx.lineWidth=2.5;ctx.beginPath();ctx.arc(px(sel),py(sel),size(sel)*1.7+8,0,7);ctx.stroke()}
  if(spark>0&&mine.length){ctx.fillStyle=C['--ink'];mine.slice(0,80).forEach((e,i)=>{const t=(spark*2+i*.137)%1,o=other(e),x=px(sel)+(px(o)-px(sel))*t,y=py(sel)+(py(o)-py(sel))*t;ctx.beginPath();ctx.arc(x,y,2.4,0,7);ctx.fill()})}
  const used=[],label=(t,x,y,strong,alpha,must)=>{ctx.font=(strong?'600 16px ':'500 15px ')+C.font;const w=ctx.measureText(t).width/2;if(x>0&&x<W)x=Math.max(w+6,Math.min(W-w-6,x));const b=[x-w-5,y-13,x+w+5,y+7];if(b[2]<0||b[0]>W||b[3]<0||b[1]>H||(!must&&used.some(u=>b[0]<u[2]&&b[2]>u[0]&&b[1]<u[3]&&b[3]>u[1])))return;used.push(b);ctx.globalAlpha=alpha;ctx.lineJoin='round';ctx.lineWidth=5;ctx.strokeStyle=C['--bg'];ctx.strokeText(t,x,y);ctx.fillStyle=C['--ink'];ctx.fillText(t,x,y);ctx.globalAlpha=1};
  ctx.textAlign='center';
  const hubs=HUBS.slice().sort((a,b)=>(b===sel)-(a===sel)||near.has(b)-near.has(a)||b.own.length-a.own.length);
  hubs.forEach(h=>{if(h===NONE)return;const x=X(h),y=Y(h),lit=!sel||near.has(h),r=Math.max(7,Math.min(24,cam.s*1.35));ctx.globalAlpha=lit?1:.25;ctx.fillStyle=h===sel?C['--accent']:C['--bg'];ctx.strokeStyle=lit?C['--accent']:C['--edge'];ctx.lineWidth=3;ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill();ctx.stroke();ctx.globalAlpha=1});
  if(hov&&hov!==sel)label(hov.type==='driver'?cap(dname(hov)):ename(hov),X(hov),Y(hov)-Math.max(20,size(hov)+12),true,1,true);
  hubs.forEach(h=>{const lit=!sel||near.has(h)||h===NONE&&!sel;if(!lit&&cam.s<home*2)return;const words=(h===NONE?h.name:HUBNAME[h.id]||cap(dname(h))),r=Math.max(7,Math.min(24,cam.s*1.35));label(words,X(h),h===NONE?Y(h)+5:Y(h)+r+17,true,lit?1:.45)});
  if(sel)mine.map(other).filter(n=>n.type!=='driver').slice(0,40).forEach(n=>label(md(n.start)+', '+n.start.slice(0,4),X(n),Y(n)+size(n)+17,false,1));
  else if(cam.s>26)EV.forEach(n=>{if(n.hub&&seen(n)&&X(n)>0&&X(n)<W&&Y(n)>0&&Y(n)<H)label(md(n.start)+', '+n.start.slice(0,4),X(n),Y(n)+size(n)+17,false,.9)})}
// Short names for the hubs; the card gives the full one.
const HUBNAME={mjo_phase_8_1_2:'Tropics, west',mjo_phase_4_5_6:'Tropics, Indonesia',ssw:'Polar warming',volcanic:'Volcano',typhoon_recurvature:'Pacific typhoon',gulf_moisture:'Tropical storm',wildfire_smoke:'Wildfire smoke',arctic_sea_ice_low:'Low sea ice',pna_positive:'Northwest winds',pna_negative:'Southwest winds'};
let last=0;const kick=()=>{if(!frame){last=0;frame=requestAnimationFrame(step)}};
function step(t){frame=0;const dt=last?Math.min(.05,(t-last)/1000):.016;last=t;let more=false;
  if(tween){tween.t=Math.min(1,tween.t+dt/.65);const k=tween.t<.5?4*tween.t**3:1-Math.pow(-2*tween.t+2,3)/2,a=tween.a,b=tween.b;cam={x:a.x+(b.x-a.x)*k,y:a.y+(b.y-a.y)*k,s:a.s*Math.pow(b.s/a.s,k)};if(tween.t>=1)tween=null;else more=true}
  if(bloom<1){bloom=Math.min(1,bloom+dt/1.4);more=true}if(spark>0){spark=Math.max(0,spark-dt/2.6);more=true}draw();if(more){const l=last;frame=requestAnimationFrame(step);last=l}}
const clamp=s=>Math.max(home*.7,Math.min(70,s));
function fly(b,instant){b.s=clamp(b.s);if(instant||calm.matches){cam=b;tween=null}else tween={a:{...cam},b,t:0};kick()}
// Fit a box of the web into the space the title, card and buttons leave free.
function fit(b,instant,most=70){const m=room(),w=W-m.l-28,h=H-m.t-m.b-28,s=Math.min(most,w/Math.max(1,b[2]-b[0]),h/Math.max(1,b[3]-b[1])),k=clamp(s);fly({x:(b[0]+b[2])/2-m.l/2/k,y:(b[1]+b[3])/2-(m.t-m.b)/2/k,s:k},instant)}
function reset(instant){const m=room();home=1e-6;home=Math.min((W-m.l-28)/(world[2]-world[0]),(H-m.t-m.b-28)/(world[3]-world[1]));fit(world,instant)}
function zoom(f,x=W/2,y=H/2,smooth){const s=clamp(cam.s*f),wx=cam.x+(x-W/2)/cam.s,wy=cam.y+(y-H/2)/cam.s,b={x:wx-(x-W/2)/s,y:wy-(y-H/2)/s,s};if(smooth)fly(b);else{tween=null;cam=b;kick()}}
function relay(instant){layout(Math.max(.55,Math.min(2,(W-28)/Math.max(200,H-room().t-room().b))));reset(instant)}

function select(n,focus,back){if(sel&&n&&!back&&sel!==n)trail.push(sel);if(!n)trail=[];const wasLocal=n&&n.tier==='candidate'&&!local;sel=n;hov=null;if(n&&n.type!=='driver'&&!on[kindOf(n)]){on[kindOf(n)]=true;kindBar()}
  if(wasLocal||(n&&n.type!=='driver'&&!n.hub))layout(Math.max(.55,Math.min(2,W/H)));card();if(!n){reset();return}
  if(n.type==='driver'&&!n.links.length){fit(world);if(focus)$('card').querySelector('h2').focus();return}
  const pts=[n,...n.links.map(other).filter(o=>seen(o)&&(o.hub||o.type==='driver'))];
  const xs=pts.map(p=>p.x),ys=pts.map(p=>p.y);fit([Math.min(...xs)-2,Math.min(...ys)-2,Math.max(...xs)+2,Math.max(...ys)+3],false,34);if(!calm.matches)spark=1;kick();if(focus)$('card').querySelector('h2').focus({preventScroll:true})}

function card(){const c=$('card');c.classList.toggle('hide',!sel);if(!sel){c.replaceChildren();return}const n=sel,drv=n.type==='driver',btn=(t,f,l)=>{const b=el('button',{type:'button',cls:'btn',text:t,'aria-label':l||null});b.onclick=f;return b};
  const x=btn('Close',()=>{select(null);stage.focus({preventScroll:true})}),hop=el('div',{cls:'hop'});let line;
  if(drv){const s=measured.filter(q=>q.driver===n.id&&clear(q)).sort((a,b)=>Math.abs(Math.log(b.lift))-Math.abs(Math.log(a.lift)))[0];line=!n.links.length?'No data yet.':s?KIND[s.event_kind][0]+' was '+num(s.lift)+' times as common '+soon(n.window)+'.':'No clear link to Ontario’s weather.'}
  else line=when(n)+'. '+few(n.cities||n.regions||[])+'.';
  if(trail.length)hop.append(btn('Back',()=>select(trail.pop(),true,true)));
  if(!drv){const E1=n.links.filter(e=>e.rel===1&&e.b===n).map(e=>e.a),E2=n.links.filter(e=>e.rel===1&&e.a===n).map(e=>e.b);if(E1[0])hop.append(btn('Before',()=>select(E1[0],true),'Go to the event before'));if(E2[0])hop.append(btn('After',()=>select(E2[0],true),'Go to the event after'))}
  hop.append(btn('Details',()=>sheet(drv?cap(dname(n)):ename(n),b=>drv?driver(b,n):event_(b,n))));
  c.replaceChildren(el('div',{cls:'t'},el('h2',{tabindex:'-1',text:drv?cap(dname(n)):KIND[kindOf(n)][0]}),x),el('p',{text:line}),hop)}

// Touch, mouse and keyboard.
const P=new Map();let moved=0,pinch=0,tap=0,tapAt=[0,0];const at_=e=>{const r=stage.getBoundingClientRect();return[e.clientX-r.left,e.clientY-r.top]};
function hit(x,y,reach){let best=null,d=reach;HUBS.forEach(h=>{if(h===NONE)return;const q=Math.hypot(X(h)-x,Y(h)-y)-Math.max(7,Math.min(24,cam.s*1.35));if(q<d){d=q;best=h}});EV.forEach(n=>{if(!n.hub||!seen(n))return;const q=Math.hypot(X(n)-x,Y(n)-y)-(sel&&sel.links.some(e=>other(e)===n)?6:0);if(q<d){d=q;best=n}});return best}
stage.addEventListener('pointerdown',e=>{stage.setPointerCapture(e.pointerId);P.set(e.pointerId,at_(e));if(P.size===1)moved=0;else moved=99;pinch=0;tween=null});
stage.addEventListener('pointermove',e=>{const p=at_(e);if(!P.has(e.pointerId)){if(e.pointerType==='mouse'){const h=hit(...p,14);if(h!==hov){hov=h;stage.classList.toggle('hit',!!h);kick()}}return}
  const o=P.get(e.pointerId);P.set(e.pointerId,p);if(P.size===1){moved+=Math.hypot(p[0]-o[0],p[1]-o[1]);if(moved>8){stage.classList.add('drag');cam.x-=(p[0]-o[0])/cam.s;cam.y-=(p[1]-o[1])/cam.s;kick()}}
  else{const[a,b]=[...P.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]),m=[(a[0]+b[0])/2,(a[1]+b[1])/2];if(pinch){cam.x-=(m[0]-pinch[1][0])/cam.s;cam.y-=(m[1]-pinch[1][1])/cam.s;zoom(d/pinch[0],...m)}pinch=[d,m]}});
const up=e=>{if(!P.has(e.pointerId))return;const p=P.get(e.pointerId);P.delete(e.pointerId);pinch=0;stage.classList.remove('drag');if(e.type==='pointercancel'||P.size||moved>8)return;
  const now=performance.now(),n=hit(...p,e.pointerType==='mouse'?14:26);if(!n&&now-tap<320&&Math.hypot(p[0]-tapAt[0],p[1]-tapAt[1])<30){tap=0;zoom(2.2,...p,true);return}tap=now;tapAt=p;if(n)select(n);else if(sel){select(null)}};
stage.addEventListener('pointerup',up);stage.addEventListener('pointercancel',up);stage.addEventListener('pointerleave',()=>{if(hov){hov=null;kick()}});
stage.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-e.deltaY*(e.ctrlKey?.01:.0016)),...at_(e))},{passive:false});
stage.addEventListener('keydown',e=>{const d=60/cam.s,k={ArrowLeft:[-d,0],ArrowRight:[d,0],ArrowUp:[0,-d],ArrowDown:[0,d]}[e.key];if(k){e.preventDefault();tween=null;cam.x+=k[0];cam.y+=k[1];kick()}else if(e.key==='+'||e.key==='=')zoom(1.5,W/2,H/2,true);else if(e.key==='-')zoom(1/1.5,W/2,H/2,true);else if(e.key==='0')reset();else if(e.key==='Escape'&&sel)select(null)});

// Filters and buttons.
function kindBar(){$('kinds').replaceChildren(...kinds.map(k=>{const s=S('svg',{viewBox:'-8 -8 16 16','aria-hidden':'true'}),r=6,f=`var(${LOOK[k][1]})`;s.append(k==='heat'?S('path',{d:'M0-7 7 5H-7Z',fill:f}):k==='cold'?S('path',{d:'M0 7 7-5H-7Z',fill:f}):k==='swing'?S('path',{d:'M0-7 7 0 0 7-7 0Z',fill:f}):k==='model_miss'?S('rect',{x:-5,y:-5,width:10,height:10,fill:f}):S('circle',{r,fill:f}));
  const b=el('button',{type:'button','aria-pressed':String(on[k]),'aria-label':LOOK[k][0]+': '+KIND[k][0].toLowerCase()},s,LOOK[k][0]);b.onclick=()=>{on[k]=!on[k];if(sel&&sel.type!=='driver'&&!seen(sel))select(null);kindBar();$('kinds').children[kinds.indexOf(k)].focus();kick()};return b}))}
function listing(){sheet('Everything in the web',(x,d)=>{const q=el('input',{type:'search',id:'q',autocomplete:'off',autocorrect:'off'}),k=el('select',{id:'kind'}),ul=el('ul',{cls:'choices'}),say=el('p',{cls:'sub',role:'status'}),next=el('button',{type:'button',cls:'btn',text:'Show more'});
  [['','Everything'],['driver','Far-away patterns'],...kinds.map(v=>[v,KIND[v][0]])].forEach(([v,t])=>k.append(el('option',{value:v,text:t})));let hits=[],shown=0;
  const add=()=>{const from=shown;hits.slice(shown,shown+30).forEach(n=>{const b=el('button',{type:'button'},n.type==='driver'?cap(dname(n)):ename(n),el('small',{text:n.type==='driver'?'Far-away pattern':few(n.cities||n.regions||[])}));b.onclick=()=>{d.close();select(n,true)};ul.append(el('li',{},b))});shown=Math.min(hits.length,shown+30);next.classList.toggle('hide',shown>=hits.length);return from};
  const run=()=>{const w=plain(q.value).split(' ').filter(Boolean);hits=ALL.filter(n=>(!k.value||(k.value==='driver'?n.type==='driver':kindOf(n)===k.value))&&w.every(t=>n.find.includes(t)));ul.replaceChildren();shown=0;add();say.textContent=hits.length?count(hits.length,'result'):'Nothing matches.'};
  next.onclick=()=>{const f=add();ul.children[f].firstChild.focus()};let tm;q.oninput=()=>{clearTimeout(tm);tm=setTimeout(run,120)};k.onchange=run;
  x.append(el('div',{cls:'two'},el('div',{},el('label',{for:'q',text:'City, year or pattern'}),q),el('div',{},el('label',{for:'kind',text:'Type'}),k)),say,ul,next);run()})}
function about(){sheet('About this web',x=>{const small=el('button',{type:'button',cls:'btn',text:local?'Hide small, local events':'Show small, local events too'});small.onclick=()=>{local=!local;document.querySelector('dialog').close();select(null);EV.forEach(n=>{if(n.tier==='candidate')n.hub=null});relay()};
  x.append(el('p',{text:'Rings are far-away weather patterns. The shapes around them are unusual weather in Ontario since '+EV.map(n=>n.start.slice(0,4)).sort()[0]+'. A line joins two that happened close together.'}),el('p',{text:NOTE+' Of the '+measured.length+' links tested, '+measured.filter(clear).length+' stood out from chance, and one or two of those could be luck.'}),el('p',{text:'This is a research snapshot built '+built+'. It is not updated daily and does not affect the forecast.'}),el('p',{},small),
    el('p',{cls:'sub',text:'Data: Environment and Climate Change Canada, NOAA, NSIDC and the Australian Bureau of Meteorology.'}))})}
{const b=(t,f,l)=>{const x=el('button',{type:'button',cls:'btn',text:t,'aria-label':l||null});x.onclick=f;return x},pool=()=>EV.filter(n=>n.hub&&seen(n)&&n!==sel&&n.links.length>2);
  $('tools').append(el('div',{},b('Random',()=>{const p=pool();if(p.length)select(p[Math.floor(Math.random()*p.length)])},'Random event'),b('List',listing),b('?',about,'About this web')),el('div',{},b('−',()=>zoom(1/1.7,W/2,H/2,true),'Zoom out'),b('+',()=>zoom(1.7,W/2,H/2,true),'Zoom in')))}
N.forEach(n=>n.find=plain(n.type==='driver'?[dname(n),n.label,'pattern'].join(' '):[ename(n),n.start,n.label||'',(n.cities||[]).join(' '),at(n.start).toLocaleDateString('en-CA',{month:'long',year:'numeric'})].join(' ')));
const ALL=[...DRV,...EV.slice().sort((a,b)=>(b.tier==='core')-(a.tier==='core')||(a.start<b.start?1:-1))];
kindBar();paint();addEventListener('themechange',()=>{paint();kick()});if(!calm.matches)bloom=0;
new ResizeObserver(()=>{const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h||(w===W&&h===H))return;const turn=!W||w!==W;W=w;H=h;const dp=Math.min(3,devicePixelRatio||1);cv.width=W*dp;cv.height=H*dp;ctx.setTransform(dp,0,0,dp,0,0);if(turn)relay(true);kick();draw()}).observe(stage);
"""

RELATIONS = {"followed_by": 1, "active_during_model_miss": 2}  # anything else is a pattern before an event: 0


def _peak(readings):
    """One city's readings on its most unusual day: high, departure from normal, rain or snow, model miss."""
    unusual = [abs(v) if v is not None else -1 for v in readings.get("tmax_anomaly_sd") or []]
    i = unusual.index(max(unusual)) if unusual else 0
    return [(readings.get(k) or [None] * (i + 1))[i] for k in ("tmax_c", "tmax_anomaly_sd", "precip_mm", "model_error_c")]


def compact(graph):
    """The parts of the graph the page shows. The full graph is several times larger."""
    index = {n["id"]: i for i, n in enumerate(graph["nodes"])}
    nodes = []
    for n in graph["nodes"]:
        slim = {k: n[k] for k in ("id", "type", "kind", "label", "x", "y", "start", "end", "cities", "regions", "tier", "severity",
                                  "has_data", "basis", "months", "window") if k in n}
        if n.get("data"):
            slim["peak"] = {city: _peak(r) for city, r in n["data"].items()}
        nodes.append(slim)
    edges = [[index[e["source"]], index[e["target"]], RELATIONS.get(e.get("relation"), 0), e.get("lag_days", e.get("gap_days"))]
             for e in graph["edges"]]
    return {"generated": graph["generated"], "nodes": nodes, "edges": edges, "driver_stats": graph.get("driver_stats") or []}


def render(root):
    root = Path(root)
    graph = json.loads((root / "outputs/graph/weather_graph.json").read_text(encoding="utf-8"))
    out = root / "outputs/graph/index.html"
    out.write_text(page("web", "Weather web, AWF", "A research snapshot of what tends to come before unusual Ontario weather.",
                        BODY, SCRIPT, compact(graph), CSS), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(render(Path(__file__).resolve().parents[2]))
