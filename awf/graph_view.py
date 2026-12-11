"""Render the weather web as one self-contained, offline HTML page.

Canvas drawing of the precomputed layout from weather_graph.py: pan, zoom, hover,
click for details (every edge's stored data), filters by event type and year, search,
and "trace chain" to light up everything upstream of an event.

The page is part of the AWF website: it carries the same header, page navigation
(Forecast / Scoreboard / Weather web), colours and type as dashboard.py and
scoreboard_page.py, and the graph sits in a framed stage styled like the dashboard's
regional map (grid, corner brackets, zoom buttons, drag with inertia, smooth wheel zoom).
"""

import json
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weather web · AWF</title>
<style>
:root{color-scheme:dark;--text:#f5f5f7;--sub:rgba(235,235,245,.62);--faint:rgba(235,235,245,.32);
--card:rgba(255,255,255,.065);--line:rgba(255,255,255,.09);--hi:#F76A1C;--lo:#0A84FF;--rain:#64D2FF;--ok:#30D158;--warn:#FFD60A}
*{box-sizing:border-box}
body{margin:0;color:var(--text);font:15px/1.4 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums;background:#05070d;min-height:100vh}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:radial-gradient(1100px 560px at 12% -10%,rgba(10,132,255,.26),transparent 60%),radial-gradient(900px 520px at 100% 0%,rgba(191,90,242,.18),transparent 60%),#05070d}
.wrap{max-width:1100px;margin:0 auto;padding:22px 22px 28px;min-height:100vh;min-height:100dvh;display:flex;flex-direction:column}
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
.pill{display:inline-flex;align-items:center;gap:7px;font-size:13px;color:var(--sub);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px}
.dot{width:8px;height:8px;border-radius:50%;flex:none}
.intro{margin:0 0 14px}
.lede{font-size:17px;font-weight:500;margin:0 0 4px}
.muted{color:var(--sub);font-size:13.5px;max-width:860px}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:14px}
.chip{border:1px solid var(--line);background:var(--card);color:var(--text);font:inherit;font-size:14px;font-weight:500;padding:7px 15px;border-radius:999px;cursor:pointer;display:inline-flex;gap:8px;align-items:center;user-select:none;-webkit-user-select:none;transition:background .2s,opacity .2s}
.chip:hover{background:rgba(255,255,255,.12)}
.chip[aria-pressed=false]{opacity:.42}
.chip:focus-visible,.btn:focus-visible,.x:focus-visible,input:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.chip .dot{width:10px;height:10px}
.yr{display:inline-flex;align-items:center;gap:10px;border:1px solid var(--line);background:var(--card);border-radius:999px;padding:7px 15px;font-size:14px;font-weight:500}
.yr span{min-width:74px}
input[type=range]{width:120px;accent-color:#64D2FF;margin:0}
input[type=search]{flex:1 1 160px;min-width:160px;max-width:300px;background:var(--card);border:1px solid var(--line);color:var(--text);border-radius:999px;padding:7px 15px;font:inherit;font-size:14px}
input[type=search]::placeholder{color:var(--faint)}
.stage{position:relative;flex:1 1 auto;min-height:460px;border-radius:24px;overflow:hidden;isolation:isolate;outline:none;
background:radial-gradient(120% 90% at 50% 40%,#0b1322 0%,#070b15 55%,#04060c 100%);
border:1px solid rgba(100,210,255,.14);box-shadow:inset 0 0 0 1px rgba(255,255,255,.02),inset 0 0 80px rgba(10,132,255,.08),0 18px 50px -24px rgba(0,0,0,.8);transition:border-color .3s}
.stage:hover,.stage:focus-visible{border-color:rgba(100,210,255,.28)}
.stage::after{content:"";position:absolute;inset:0;pointer-events:none;z-index:1;border-radius:inherit;
background:radial-gradient(120% 100% at 50% 50%,transparent 62%,rgba(3,5,10,.55) 100%),repeating-linear-gradient(0deg,rgba(255,255,255,.012) 0 1px,transparent 1px 3px)}
canvas{position:absolute;inset:0;width:100%;height:100%;display:block;cursor:grab;touch-action:none}canvas.drag{cursor:grabbing}
.br{position:absolute;width:14px;height:14px;z-index:2;pointer-events:none;border:0 solid rgba(100,210,255,.55)}
.br.a{top:10px;left:10px;border-top-width:1.5px;border-left-width:1.5px;border-top-left-radius:4px}
.br.b{top:10px;right:10px;border-top-width:1.5px;border-right-width:1.5px;border-top-right-radius:4px}
.br.c{bottom:10px;left:10px;border-bottom-width:1.5px;border-left-width:1.5px;border-bottom-left-radius:4px}
.br.d{bottom:10px;right:10px;border-bottom-width:1.5px;border-right-width:1.5px;border-bottom-right-radius:4px}
.hud{position:absolute;z-index:3;font:500 10.5px/1.2 ui-monospace,"SF Mono","Cascadia Mono","Segoe UI Mono",Consolas,monospace;letter-spacing:.08em;color:rgba(160,220,255,.7);pointer-events:none;text-transform:uppercase}
.hud.zl{bottom:16px;right:30px}.hud.ct{top:16px;left:30px}
.ctl{position:absolute;top:14px;right:14px;z-index:3;display:flex;flex-direction:column;border-radius:12px;overflow:hidden;
background:rgba(16,22,34,.72);border:1px solid rgba(100,210,255,.18);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);box-shadow:0 8px 24px rgba(0,0,0,.45)}
.ctl button{width:34px;height:34px;display:grid;place-items:center;padding:0;border:0;background:none;color:#dff3ff;cursor:pointer;transition:background .15s,color .15s}
.ctl button+button{border-top:1px solid rgba(100,210,255,.12)}
.ctl button:hover{background:rgba(100,210,255,.14);color:#fff}
.ctl button:active{background:rgba(100,210,255,.22)}
.ctl button:focus-visible{outline:2px solid var(--rain);outline-offset:-2px}
.hint{position:absolute;left:50%;bottom:16px;transform:translateX(-50%);z-index:3;pointer-events:none;white-space:nowrap;
font-size:12px;color:rgba(235,235,245,.8);background:rgba(16,22,34,.72);border:1px solid rgba(100,210,255,.16);border-radius:999px;padding:6px 13px;
backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);transition:opacity .6s ease,transform .6s ease}
.hint.gone{opacity:0;transform:translate(-50%,6px)}
#panel{position:absolute;z-index:4;top:14px;right:60px;bottom:14px;width:380px;max-width:calc(100% - 74px);background:rgba(20,22,30,.94);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);
border:1px solid rgba(255,255,255,.12);border-radius:18px;padding:18px 20px;overflow:auto;display:none;box-shadow:0 18px 50px rgba(0,0,0,.55);overscroll-behavior:contain;font-size:14px}
#panel h2{margin:0 34px 4px 0;font-size:18px;font-weight:600;letter-spacing:-.01em}#panel .sub{color:var(--sub);font-size:13.5px}
#panel p{margin:10px 0}
#panel a{color:var(--rain);text-decoration:none}#panel a:hover{text-decoration:underline}
.x{position:absolute;top:12px;right:12px;width:30px;height:30px;border-radius:50%;border:1px solid var(--line);background:var(--card);color:var(--text);display:grid;place-items:center;cursor:pointer;padding:0;font-size:18px;line-height:1}
.x:hover{background:rgba(255,255,255,.12)}
.edge{border-top:1px solid var(--line);padding:10px 0;font-size:13.5px}.edge b{font-weight:600}
.btn{background:#f5f5f7;color:#05070d;border:1px solid #f5f5f7;border-radius:999px;padding:7px 15px;font:inherit;font-size:14px;font-weight:500;cursor:pointer;margin:12px 6px 4px 0;transition:background .2s}
.btn:hover{background:#fff}
.btn.ghost{background:var(--card);border-color:var(--line);color:var(--text)}.btn.ghost:hover{background:rgba(255,255,255,.12)}
#tip{position:fixed;pointer-events:none;background:rgba(30,32,40,.92);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:8px 11px;font-size:12.5px;display:none;z-index:9;max-width:280px;box-shadow:0 10px 30px rgba(0,0,0,.45)}
footer{color:var(--faint);font-size:12px;margin-top:16px;text-align:center}
svg.spark{display:block;margin-top:6px;max-width:100%;height:auto}
table{border-collapse:collapse;width:100%;font-size:13px;margin-top:8px}td,th{padding:5px 6px;border-top:1px solid var(--line);text-align:left}th{color:var(--sub);font-weight:500}
@media (max-width:820px){.wrap{padding:16px 14px 20px}.pill{font-size:12px}.stage{min-height:480px}
#panel{top:auto;left:8px;right:8px;bottom:8px;width:auto;max-width:none;max-height:64%}.hud.ct{display:none}
input[type=search]{max-width:none}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head><body>
<div class="wrap">
<header><div class="brand">AWF <span>Ontario</span></div><nav class="hnav" aria-label="Pages"><a href="../daily/dashboard/index.html">Forecast</a><a href="../daily/scoreboard/index.html">Scoreboard</a><a href="index.html" aria-current="page">Weather web</a></nav><div class="pill" id="status"></div></header>
<div class="intro"><p class="lede">How Ontario's weather events connect</p><div class="muted" id="note"></div></div>
<div class="bar" id="bar"></div>
<div class="stage" id="stage" tabindex="0" role="application" aria-label="Weather web graph. Drag to pan, scroll to zoom, plus and minus keys to zoom, arrow keys to move, Escape closes details.">
<canvas id="c"></canvas><i class="br a"></i><i class="br b"></i><i class="br c"></i><i class="br d"></i>
<div class="hud ct" id="ct"></div><div class="hud zl" id="zl">1.0x</div>
<div class="ctl" id="ctl"></div><div class="hint" id="hint">Drag to pan  ·  Scroll to zoom  ·  Click a dot for details</div>
<div id="panel"></div>
</div>
<footer id="footer"></footer>
</div><div id="tip"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const G=JSON.parse(document.getElementById('data').textContent);
const COL={heat:'#F76A1C',cold:'#0A84FF',heavy_precip:'#30D158',swing:'#BF5AF2',model_miss:'#FFD60A'};
const NAME={heat:'Heat',cold:'Cold',heavy_precip:'Heavy rain/snow',swing:'Big swing',model_miss:'Models missed',reported:'Reported elsewhere (articles)'};COL.reported='#8E8E93';
const el=(t,a={},...k)=>{const e=document.createElement(t);for(const[x,v]of Object.entries(a)){if(x==='text')e.textContent=v;else if(x==='cls')e.className=v;else e.setAttribute(x,v)}k.forEach(c=>e.append(c));return e};
const N=G.nodes,E=G.edges,byId={};N.forEach((n,i)=>{n.i=i;byId[n.id]=n;n.deg=0});
E.forEach(e=>{e.s=byId[e.source];e.t=byId[e.target];e.s.deg++;e.t.deg++});
const adj=N.map(()=>[]);E.forEach(e=>{adj[e.s.i].push(e);adj[e.t.i].push(e)});
N.forEach(n=>{n.r=n.type==='driver'?(n.has_data?9+Math.min(9,Math.sqrt(n.deg)*.45):7):(n.tier==='core'?3+Math.min(6,n.severity):2.2);n.year=n.start?+n.start.slice(0,4):null});
const stage=document.getElementById('stage'),cv=document.getElementById('c'),ctx=cv.getContext('2d');let W=0,H=0,dpr=1;
// View: screen = node * scale + (ox, oy), in stage pixels. fitScale shows the whole web.
let scale=1,ox=0,oy=0,fitScale=1;
const EXT=N.reduce((m,n)=>Math.max(m,Math.abs(n.x),Math.abs(n.y)),0)||1;
const fitOf=()=>Math.max(40,Math.min(W,H)-70)/(2*EXT);
function size(){const r=stage.getBoundingClientRect();if(r.width<80||r.height<80)return;const first=!W,cx=first?0:(W/2-ox)/scale,cy=first?0:(H/2-oy)/scale,z=first?1:scale/fitScale;
  dpr=devicePixelRatio||1;W=r.width;H=r.height;cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);fitScale=fitOf();scale=z*fitScale;ox=W/2-cx*scale;oy=H/2-cy*scale;
  if(first){scale=fitScale*.9;fly({scale:fitScale,ox:W/2,oy:H/2},900)}draw()}
const show={heat:true,cold:true,heavy_precip:true,swing:true,model_miss:true,reported:true};let yearMin=2000,sel=null,hi=null,query='';
const visible=n=>n.type==='driver'||(n.type==='reported'?show.reported&&n.year>=yearMin:show[n.kind]&&n.year>=yearMin);
const sx=n=>ox+n.x*scale,sy=n=>oy+n.y*scale,rad=n=>n.r*Math.max(.6,Math.min(2.2,scale/fitScale*.9));
function draw(){
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
  // Background grid that pans and zooms with the web: minor lines, every fifth one stronger.
  {let g=EXT/8;while(g*scale<22)g*=5;while(g*scale>=110)g/=5;ctx.lineWidth=1;
    for(const[step,col]of[[g,'rgba(100,210,255,.045)'],[g*5,'rgba(100,210,255,.09)']]){ctx.strokeStyle=col;ctx.beginPath();
      for(let i=Math.ceil(-ox/scale/step);i*step*scale+ox<=W;i++){const x=Math.round(i*step*scale+ox)+.5;ctx.moveTo(x,0);ctx.lineTo(x,H)}
      for(let i=Math.ceil(-oy/scale/step);i*step*scale+oy<=H;i++){const y=Math.round(i*step*scale+oy)+.5;ctx.moveTo(0,y);ctx.lineTo(W,y)}ctx.stroke()}}
  zl.textContent=(scale/fitScale).toFixed(1)+'x';
  ctx.lineWidth=.6;
  for(const e of E){if(!visible(e.s)||!visible(e.t))continue;const lit=hi&&hi.edges.has(e);if(hi&&!lit)continue;
    ctx.strokeStyle=lit?'rgba(255,255,255,.55)':(e.relation==='followed_by'?'rgba(255,255,255,.035)':'rgba(255,255,255,.06)');
    ctx.beginPath();ctx.moveTo(sx(e.s),sy(e.s));ctx.lineTo(sx(e.t),sy(e.t));ctx.stroke()}
  const order=N.filter(n=>n.type!=='driver').concat(N.filter(n=>n.type==='driver'));const labels=[];
  for(const n of order){if(!visible(n))continue;const dim=(hi&&!hi.nodes.has(n))||(query&&!match(n));
    const x=sx(n),y=sy(n),r=rad(n);if(x<-20||y<-20||x>W+20||y>H+20)continue;
    ctx.globalAlpha=dim?.08:1;
    if(n.type==='driver'){ctx.fillStyle=n.from_articles?'#5e5ce6':(n.has_data?'#f5f5f7':'#3a3d48');ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill();ctx.strokeStyle='#070b15';ctx.lineWidth=2;ctx.stroke();
      labels.push({n,x,y,r,dim})}
    else{ctx.fillStyle=n.type==='reported'?COL.reported:COL[n.kind];ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill();if(n.tier==='core'){ctx.strokeStyle='rgba(255,255,255,.35)';ctx.lineWidth=1;ctx.stroke()}}
    if(sel===n){ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.beginPath();ctx.arc(x,y,r+4,0,7);ctx.stroke()}}
  // Driver labels: the selected or lit ones first, then by number of links. A label that would
  // overlap one already placed is tried on the left, then skipped (hover still names it).
  ctx.font='600 12px '+FONT;ctx.lineWidth=4;ctx.lineJoin='round';const boxes=[];
  const rank=L=>(L.n===sel?1e6:0)+(hi&&hi.nodes.has(L.n)?1e5:0)+L.n.deg;
  labels.sort((a,b)=>rank(b)-rank(a)).forEach(L=>{const w=ctx.measureText(L.n.label).width;
    const cands=[[L.x+L.r+5,'left'],[L.x-L.r-5-w,'left']];
    const fit=cands.find(([x0])=>{const b={x0:x0-2,x1:x0+w+2,y0:L.y-9,y1:L.y+7};return b.x0>=6&&b.x1<=W-6&&!boxes.some(o=>b.x0<o.x1&&b.x1>o.x0&&b.y0<o.y1&&b.y1>o.y0)});
    if(!fit)return;boxes.push({x0:fit[0]-2,x1:fit[0]+w+2,y0:L.y-9,y1:L.y+7});
    ctx.globalAlpha=L.dim?.15:1;ctx.textAlign='left';ctx.strokeStyle='rgba(5,8,14,.85)';ctx.strokeText(L.n.label,fit[0],L.y+4);ctx.fillStyle=L.n.has_data?'#fff':'rgba(235,235,245,.5)';ctx.fillText(L.n.label,fit[0],L.y+4)});
  ctx.globalAlpha=1;
}
const match=n=>(n.label||'').toLowerCase().includes(query)||(n.type==='event'&&(NAME[n.kind]||'').toLowerCase().includes(query))||(n.cities||[]).join(' ').toLowerCase().includes(query)||(n.start||'').includes(query);
function pick(mx,my){let best=null,bd=1e9;for(const n of N){if(!visible(n))continue;const d=Math.hypot(sx(n)-mx,sy(n)-my);if(d<Math.max(8,rad(n)+4)&&d<bd){bd=d;best=n}}return best}
const FONT=getComputedStyle(document.body).fontFamily,zl=document.getElementById('zl'),ct=document.getElementById('ct'),tipEl=document.getElementById('tip'),hint=document.getElementById('hint');
const local=e=>{const r=cv.getBoundingClientRect();return[e.clientX-r.left,e.clientY-r.top]};
const hideTip=()=>{tipEl.style.display='none'};
let hinted=false;const dismissHint=()=>{if(!hinted){hinted=true;hint.classList.add('gone')}};
// Animation: smooth wheel zoom toward the pointer, eased flights, and inertia after a drag.
let anim=null,raf=0,vel=[0,0];
const clampS=s=>Math.max(fitScale*.5,Math.min(fitScale*60,s));
// Keep the centre of the view within the web's extent so it cannot be lost off screen.
function clampView(){const m=EXT*1.15,cx=(W/2-ox)/scale,cy=(H/2-oy)/scale,nx=Math.max(-m,Math.min(m,cx)),ny=Math.max(-m,Math.min(m,cy));
  if(nx!==cx)ox=W/2-nx*scale;if(ny!==cy)oy=H/2-ny*scale;return nx!==cx||ny!==cy}
function step(){raf=0;let more=false;const now=performance.now();
  if(anim){if(anim.kind==='zoom'){const a=anim,k=1-Math.pow(1-.22,Math.max(1,(now-a.last)/16.7));a.last=now;
      scale=Math.exp(Math.log(scale)+(Math.log(a.s)-Math.log(scale))*k);if(Math.abs(Math.log(scale/a.s))<.002){scale=a.s;anim=null}else more=true;
      ox=a.ax-a.wx*scale;oy=a.ay-a.wy*scale;clampView()}
    else if(anim.kind==='fly'){const t=Math.min(1,(now-anim.t0)/anim.dur),e=t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2,a=anim.a,b=anim.b;
      scale=Math.exp(Math.log(a.scale)+(Math.log(b.scale)-Math.log(a.scale))*e);
      const ca=[(W/2-a.ox)/a.scale,(H/2-a.oy)/a.scale],cb=[(W/2-b.ox)/b.scale,(H/2-b.oy)/b.scale];
      ox=W/2-(ca[0]+(cb[0]-ca[0])*e)*scale;oy=H/2-(ca[1]+(cb[1]-ca[1])*e)*scale;if(t>=1)anim=null;else more=true}
    else if(anim.kind==='coast'){const dt=Math.min(40,now-anim.last);anim.last=now;const f=Math.pow(.92,dt/16.7);vel=[vel[0]*f,vel[1]*f];ox+=vel[0]*dt;oy+=vel[1]*dt;
      if(clampView()||Math.hypot(vel[0],vel[1])<.02)anim=null;else more=true}}
  draw();if(more)kick()}
const kick=()=>{if(!raf)raf=requestAnimationFrame(step)};
function zoomAt(px,py,f){dismissHint();const base=anim&&anim.kind==='zoom'?anim.s:scale;anim={kind:'zoom',s:clampS(base*f),ax:px,ay:py,wx:(px-ox)/scale,wy:(py-oy)/scale,last:performance.now()};kick()}
function fly(b,dur=650){anim={kind:'fly',a:{scale,ox,oy},b:{scale:clampS(b.scale),ox:b.ox,oy:b.oy},t0:performance.now(),dur};kick()}
const ptrs=new Map();let drag=null,pinch=null,hist=[];
cv.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse'&&e.button!==0)return;stage.focus({preventScroll:true});const p=local(e);ptrs.set(e.pointerId,p);try{cv.setPointerCapture(e.pointerId)}catch(_){}
  if(anim&&anim.kind!=='fly')anim=null;
  if(ptrs.size===1){drag={last:p,moved:0};hist=[[performance.now(),...p]];vel=[0,0]}
  else if(ptrs.size===2){const[a,b]=[...ptrs.values()];pinch={d:Math.hypot(a[0]-b[0],a[1]-b[1])||1,s:scale,wx:((a[0]+b[0])/2-ox)/scale,wy:((a[1]+b[1])/2-oy)/scale};drag=null}});
cv.addEventListener('pointermove',e=>{const p=local(e);if(ptrs.has(e.pointerId))ptrs.set(e.pointerId,p);
  if(pinch&&ptrs.size===2){const[a,b]=[...ptrs.values()],d=Math.hypot(a[0]-b[0],a[1]-b[1]),m=[(a[0]+b[0])/2,(a[1]+b[1])/2];scale=clampS(pinch.s*d/pinch.d);ox=m[0]-pinch.wx*scale;oy=m[1]-pinch.wy*scale;clampView();dismissHint();kick();return}
  if(drag){const dx=p[0]-drag.last[0],dy=p[1]-drag.last[1];drag.moved+=Math.abs(dx)+Math.abs(dy);drag.last=p;
    if(drag.moved>4){if(!cv.classList.contains('drag')){cv.classList.add('drag');hideTip();dismissHint()}ox+=dx;oy+=dy;clampView();const now=performance.now();hist.push([now,...p]);while(hist.length>2&&now-hist[0][0]>90)hist.shift();kick()}
    return}
  if(e.pointerType!=='mouse')return;
  const n=pick(p[0],p[1]);cv.style.cursor=n?'pointer':'';if(!n){hideTip();return}
  tipEl.textContent=n.type==='driver'?n.label+(n.from_articles?' (cause named in articles)':n.has_data?'':' (no data source yet)'):n.type==='reported'?'Reported: '+n.label+' ('+n.start.slice(0,7)+')':NAME[n.kind]+', '+n.start+(n.days>1?' ('+n.days+' days)':'')+': '+n.cities.slice(0,5).join(', ')+(n.cities.length>5?' +'+(n.cities.length-5):'');
  tipEl.style.display='block';tipEl.style.left=Math.max(8,Math.min(e.clientX+14,innerWidth-tipEl.offsetWidth-8))+'px';
  tipEl.style.top=(e.clientY+14+tipEl.offsetHeight>innerHeight-8?e.clientY-tipEl.offsetHeight-10:e.clientY+14)+'px'});
const endPtr=e=>{if(!ptrs.has(e.pointerId))return;const p=ptrs.get(e.pointerId);ptrs.delete(e.pointerId);
  if(pinch){if(ptrs.size<2)pinch=null;if(ptrs.size===1){const q=[...ptrs.values()][0];drag={last:q,moved:99};hist=[[performance.now(),...q]]}return}
  if(!drag)return;cv.classList.remove('drag');
  if(drag.moved<=4){if(e.type==='pointerup'){dismissHint();hideTip();select(pick(p[0],p[1]))}}
  else if(hist.length>1){const a=hist[0],b=hist[hist.length-1],dt=b[0]-a[0];if(dt>0&&performance.now()-b[0]<60){vel=[(b[1]-a[1])/dt,(b[2]-a[2])/dt];const sp=Math.hypot(...vel);if(sp>3)vel=vel.map(q=>q*3/sp);if(sp>.15){anim={kind:'coast',last:performance.now()};kick()}}}
  drag=null};
cv.addEventListener('pointerup',endPtr);cv.addEventListener('pointercancel',endPtr);cv.addEventListener('pointerleave',hideTip);
cv.addEventListener('wheel',e=>{e.preventDefault();const p=local(e),dy=e.deltaMode===1?e.deltaY*16:e.deltaMode===2?e.deltaY*H:e.deltaY;zoomAt(p[0],p[1],Math.exp(-Math.max(-300,Math.min(300,dy))*(e.ctrlKey?.01:.0022)))},{passive:false});
cv.addEventListener('dblclick',e=>{const p=local(e);if(!pick(p[0],p[1]))zoomAt(p[0],p[1],e.shiftKey?.5:2)});
stage.addEventListener('keydown',e=>{if(e.target!==stage)return;const k=e.key,d=60;let h=true;
  if(k==='+'||k==='=')zoomAt(W/2,H/2,1.5);else if(k==='-'||k==='_')zoomAt(W/2,H/2,1/1.5);else if(k==='0')fly({scale:fitScale,ox:W/2,oy:H/2});
  else if(k==='Escape')select(null);
  else if(k.startsWith('Arrow'))fly({scale,ox:ox+(k==='ArrowLeft'?d:k==='ArrowRight'?-d:0),oy:oy+(k==='ArrowUp'?d:k==='ArrowDown'?-d:0)},260);
  else h=false;if(h){e.preventDefault();dismissHint()}});
{const ctl=document.getElementById('ctl'),NS='http://www.w3.org/2000/svg';
  const btn=(label,d,fn)=>{const b=el('button',{type:'button','aria-label':label,title:label});const s=document.createElementNS(NS,'svg');s.setAttribute('viewBox','0 0 16 16');s.setAttribute('width',15);s.setAttribute('height',15);s.setAttribute('aria-hidden','true');
    const p=document.createElementNS(NS,'path');p.setAttribute('d',d);p.setAttribute('fill','none');p.setAttribute('stroke','currentColor');p.setAttribute('stroke-width',1.8);p.setAttribute('stroke-linecap','round');p.setAttribute('stroke-linejoin','round');s.appendChild(p);b.appendChild(s);b.onclick=fn;ctl.appendChild(b)};
  btn('Zoom in','M8 3.5v9M3.5 8h9',()=>zoomAt(W/2,H/2,1.6));btn('Zoom out','M3.5 8h9',()=>zoomAt(W/2,H/2,1/1.6));
  btn('Recentre','M8 1.8v2.4M8 11.8v2.4M1.8 8h2.4M11.8 8h2.4M8 4.6a3.4 3.4 0 1 0 0 6.8a3.4 3.4 0 1 0 0-6.8',()=>{dismissHint();fly({scale:fitScale,ox:W/2,oy:H/2})})}
function upstream(n,depth=4){const nodes=new Set([n]),edges=new Set();let fr=[n];for(let d=0;d<depth;d++){const nx=[];for(const m of fr)for(const e of adj[m.i])if(e.t===m&&!edges.has(e)){edges.add(e);if(!nodes.has(e.s)){nodes.add(e.s);nx.push(e.s)}}fr=nx}return{nodes,edges}}
function neighbours(n){const nodes=new Set([n]),edges=new Set();for(const e of adj[n.i]){edges.add(e);nodes.add(e.s);nodes.add(e.t)}return{nodes,edges}}
function spark(vals){const v=vals.map(p=>typeof p[1]==='object'?p[1].amplitude:p[1]).filter(x=>x!=null);if(v.length<2)return el('span');const w=300,h=40,lo=Math.min(0,...v),hi2=Math.max(0,...v);
  const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('class','spark');s.setAttribute('width',w);s.setAttribute('height',h);s.setAttribute('viewBox','0 0 '+w+' '+h);
  const X=i=>w-i*(w-4)/(v.length-1)-2,Y=x=>h-3-(x-lo)/(hi2-lo||1)*(h-6);
  const z=document.createElementNS(s.namespaceURI,'line');z.setAttribute('x1',0);z.setAttribute('x2',w);z.setAttribute('y1',Y(0));z.setAttribute('y2',Y(0));z.setAttribute('stroke','rgba(255,255,255,.2)');s.appendChild(z);
  const p=document.createElementNS(s.namespaceURI,'polyline');p.setAttribute('points',v.map((x,i)=>X(i)+','+Y(x)).join(' '));p.setAttribute('fill','none');p.setAttribute('stroke','#0A84FF');p.setAttribute('stroke-width',2);s.appendChild(p);return s}
function liftText(L){if(!L||L.lift==null)return 'lift not measurable';return 'lift '+L.lift+(L.ci95?' ['+L.ci95[0]+', '+L.ci95[1]+']'+(L.ci95[0]>1?' (supported)':' (not distinguishable from chance)'):' (preliminary, '+L.years+' years)')}
function select(n){sel=n;const p=document.getElementById('panel');if(!n){p.style.display='none';hi=null;draw();return}
  hi=neighbours(n);p.replaceChildren();p.style.display='block';p.scrollTop=0;
  {const x=el('button',{cls:'x',type:'button','aria-label':'Close details',title:'Close'});x.textContent='\u00d7';x.onclick=()=>select(null);p.appendChild(x)}
  if(n.type==='driver'){p.append(el('h2',{text:n.label}),el('div',{cls:'sub',text:n.index==='DATES'?('Data: '+n.source+'. Linked when an event date falls '+n.window[0]+' to '+n.window[1]+' days before.'):n.has_data?('Index '+n.index+(n.test==='phase'?' phases '+n.phases.join(', ')+', amplitude at least '+n.threshold:' '+n.test+' '+n.threshold)+', '+n.window[0]+' to '+n.window[1]+' days before'):('No data source yet. Criterion: '+n.criteria)}),el('p',{text:n.basis}));
    const st=G.driver_stats.filter(s=>s.driver===n.id);if(st.length){const t=el('table');t.append(el('tr',{},el('th',{text:'Event type'}),el('th',{text:'Lift [95% CI]'}),el('th',{text:'Primed days'})));st.forEach(s=>t.append(el('tr',{},el('td',{text:NAME[s.event_kind]}),el('td',{text:liftText(s).replace('lift ','')}),el('td',{text:s.primed_days??'–'}))));p.append(el('div',{cls:'sub',text:'How much more often each event type follows this driver than it happens otherwise (1 = no difference), over the whole record:'}),t)}
    p.append(el('div',{cls:'sub',text:adj[n.i].length+' linked events'}))}
  else if(n.type==='reported'){p.append(el('h2',{text:n.label}),el('div',{cls:'sub',text:'Reported in a NOAA synoptic discussion, '+n.start.slice(0,7)+'. Regions: '+n.regions.join(', ')+'. Outside the Ontario event list, so it hangs off its cause.'}))}
  else{p.append(el('h2',{text:NAME[n.kind]+', '+n.start+(n.end!==n.start?' to '+n.end:'')}),el('div',{cls:'sub',text:(n.tier==='core'?'Meets the event criteria':'Below the criteria; included because it connects to the web')+'. Cities: '+n.cities.join(', ')}));
    const b=el('button',{cls:'btn',text:'Trace chain upstream'});b.onclick=()=>{hi=upstream(n);draw()};const c=el('button',{cls:'btn ghost',text:'Close'});c.onclick=()=>select(null);p.append(b,c);
    const t=el('table');t.append(el('tr',{},...['City','High °C','High vs normal','Rain mm','Model miss °C'].map(h=>el('th',{text:h}))));
    Object.entries(n.data).slice(0,12).forEach(([city,d])=>{const pk=d.tmax_anomaly_sd.reduce((a,v,i)=>v!=null&&(a<0||Math.abs(v)>Math.abs(d.tmax_anomaly_sd[a]))?i:a,-1);const i=pk<0?0:pk;
      t.append(el('tr',{},el('td',{text:city}),el('td',{text:d.tmax_c[i]??'–'}),el('td',{text:d.tmax_anomaly_sd[i]!=null?(d.tmax_anomaly_sd[i]>0?'+':'')+d.tmax_anomaly_sd[i]+' sd':'–'}),el('td',{text:d.precip_mm[i]??'–'}),el('td',{text:d.model_error_c[i]??'–'})))});
    p.append(t)}
  for(const e of adj[n.i]){const other=e.s===n?e.t:e.s;const box=el('div',{cls:'edge'});
    const a=el('a',{href:'#',text:other.type==='driver'?other.label:NAME[other.kind]+' '+other.start});a.onclick=ev=>{ev.preventDefault();select(other)};
    box.append(el('b',{text:e.relation==='followed_by'?(e.s===n?'Followed by ':'Came after '):(e.relation==='active_during_model_miss'?'Active during model miss: ':(e.s===n?'Linked event: ':'Driver: '))}),a);
    if(e.relation==='article_claim'){box.firstChild.textContent='Article says: ';box.append(el('div',{cls:'sub',text:'"'+e.claim.quote+'" ('+e.claim.relation+', NOAA '+e.claim.period+')'+(e.data_check?'. Data check: '+e.data_check:'')}));const l=el('a',{href:e.claim.url,text:'source',target:'_blank'});box.append(l)}
    else if(e.index_window&&e.index_window.length&&typeof e.index_window[0][1]==='object'&&e.index_window[0][1].amplitude===undefined){box.append(el('div',{cls:'sub',text:'Criterion met '+e.lag_days+' days before: '+e.index_window.map(v=>v[0]+' '+(v[1].storm||v[1].name||v[1].event||(v[1].heavy_cities?'heavy smoke over '+v[1].heavy_cities.join(', '):'')||(v[1].september_extent_million_km2?'September ice '+v[1].september_extent_million_km2+' million km2':''))).join('; ')+'. '+liftText(e.driver_event_type_lift)}))}
    else if(e.relation==='followed_by')box.append(el('div',{cls:'sub',text:(e.gap_days<0?'Overlaps by '+(-e.gap_days)+' day'+(e.gap_days<-1?'s':''):e.gap_days+' day gap')+', shared: '+e.shared_cities.join(', ')}));
    else{box.append(el('div',{cls:'sub',text:'Criterion met '+e.lag_days+' days before. '+liftText(e.driver_event_type_lift)}),spark(e.index_window))}
    p.appendChild(box)}
  draw()}
// Controls
const bar=document.getElementById('bar');
const present=new Set(N.map(n=>n.type==='reported'?'reported':n.kind).filter(Boolean));
const unsel=()=>{if(sel&&!visible(sel))select(null)};
Object.keys(COL).filter(k=>present.has(k)).forEach(k=>{const c=el('button',{cls:'chip',type:'button','aria-pressed':'true'});const d=el('span',{cls:'dot'});d.style.background=COL[k];c.append(d,NAME[k]);c.onclick=()=>{show[k]=!show[k];c.setAttribute('aria-pressed',show[k]);unsel();draw()};bar.appendChild(c)});
const years=N.map(n=>n.year).filter(Boolean),y0=Math.min(2000,...years),y1=Math.max(y0,...years);yearMin=y0;
const yr=el('input',{type:'range',min:y0,max:y1,value:y0,'aria-label':'Show events from this year on'});const yl=el('span',{text:'From '+y0});yr.oninput=()=>{yearMin=+yr.value;yl.textContent='From '+yearMin;unsel();draw()};bar.append(el('label',{cls:'yr'},yl,yr));
const q=el('input',{type:'search',placeholder:'City, date or driver','aria-label':'Search the web'});const qc=el('span',{cls:'muted'});qc.style.fontSize='13px';
const hits=()=>N.filter(n=>visible(n)&&match(n));
q.oninput=()=>{query=q.value.trim().toLowerCase();qc.textContent=query?hits().length.toLocaleString('en-CA')+' match'+(hits().length===1?'':'es')+(hits().length?', Enter to jump':''):'';draw()};
// Enter jumps to the best match (drivers first, then the most connected event) and opens it.
q.addEventListener('keydown',e=>{if(e.key!=='Enter'||!query)return;const h=hits().sort((a,b)=>(b.type==='driver')-(a.type==='driver')||b.deg-a.deg)[0];if(!h)return;
  const s=Math.max(scale,fitScale*3);fly({scale:s,ox:W/2-h.x*s,oy:H/2-h.y*s});select(h)});
bar.append(q,qc);
document.getElementById('note').textContent='Each dot is a heat, cold, heavy rain or snow, big swing or model-miss event; '+'white circles are global drivers with data'+(N.some(n=>n.from_articles)?', purple ones are causes named in NOAA articles':'')+', grey ones still have no data source. Links are co-occurrences in measured data, not proof of cause. Each driver\'s lift says whether that kind of link beats chance. This is a research view and does not change the forecast.';
{const st=document.getElementById('status'),d=el('span',{cls:'dot'});d.style.background='var(--ok)';const b=new Date(G.generated+'T12:00:00');
  st.append(d,'Built '+(isNaN(b)?G.generated:b.toLocaleDateString('en-CA',{month:'short',day:'numeric'})));
  ct.textContent=N.length.toLocaleString('en-CA')+' nodes  ·  '+E.length.toLocaleString('en-CA')+' links';
  document.getElementById('footer').textContent='Data: Environment and Climate Change Canada, NOAA NCEI, NOAA CPC, NOAA CSL, NOAA/NSIDC, the Australian Bureau of Meteorology and NOAA NESDIS. See DATA_ATTRIBUTION.md for details.'}
new ResizeObserver(()=>size()).observe(stage);size();
</script></body></html>
"""


def render(root):
    root = Path(root)
    graph = json.loads((root / "outputs/graph/weather_graph.json").read_text(encoding="utf-8"))
    text = json.dumps(graph, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    out = root / "outputs/graph/index.html"
    out.write_text(TEMPLATE.replace("__DATA__", text), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(render(Path(__file__).resolve().parents[1]))
