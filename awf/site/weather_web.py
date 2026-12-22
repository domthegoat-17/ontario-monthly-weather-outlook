"""Render the weather web as one self-contained, offline HTML page.

Canvas drawing of the precomputed layout from research/weather_graph.py: pan, zoom, hover,
click for details (every edge's stored data), filters by event type and year, search,
and "trace chain" to light up everything upstream of an event.

The page is part of the AWF website: it carries the same header, page navigation
(Forecast / Scoreboard / Weather web), colours and type as dashboard.py and
scoreboard_page.py. The web fills the window as a night sky: events are soft glowing
lights blended additively so busy regions bloom, drivers are named lights that glow in
the colour of the events they link to most, and names appear zoom by zoom (drivers
first, events from 3x) without overlapping. Click a name to fly in on it.

Ambient motion keeps the sky alive (twinkling stars, lights drifting a pixel or two,
breathing drivers, sparks running along links) and is switched off when the system asks
for reduced motion. For smooth panning the glow layer is cached offscreen and only
repainted when movement settles; links and cores are drawn in one path per colour and
names are cached sprites.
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
/* Keep a scrollbar track like the other pages so the header lines up exactly. */
html{overflow-y:scroll;height:100%}body{height:100%;overflow:hidden}
body{margin:0;color:var(--text);font:15px/1.4 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;
-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums;background:#04050b}
/* The sky: one full-window canvas under a floating header, like the rest of the site's pages but edge to edge. */
.sky{position:fixed;inset:0;outline:none;background:radial-gradient(1200px 800px at 50% 55%,#151a33 0%,#0a0c1c 45%,#04050b 100%)}
.sky::after{content:"";position:absolute;inset:0;pointer-events:none;background:radial-gradient(1100px 560px at 12% -10%,rgba(10,132,255,.16),transparent 60%),radial-gradient(900px 520px at 100% 0%,rgba(191,90,242,.12),transparent 60%),radial-gradient(130% 100% at 50% 50%,transparent 60%,rgba(2,3,8,.6) 100%)}
canvas{position:absolute;inset:0;width:100%;height:100%;display:block;cursor:grab;touch-action:none}canvas.drag{cursor:grabbing}
.top{position:fixed;left:0;right:0;top:0;z-index:5;pointer-events:none;background:linear-gradient(180deg,rgba(4,5,11,.78) 0%,rgba(4,5,11,.4) 70%,transparent 100%)}
.wrap{max-width:1100px;margin:0 auto;padding:22px 22px 14px}
.top header>*,.top .bar{pointer-events:auto}
header{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:16px}header>.pill{justify-self:end}
@media (max-width:700px){header{grid-template-columns:1fr auto}header .hnav{grid-column:1/-1;grid-row:2}header .hnav a{flex:1;text-align:center}}
@media (max-width:820px){header>.pill{font-size:12px}}
.brand{font-weight:700;font-size:17px;letter-spacing:-.01em}
.brand span{color:var(--sub);font-weight:500}
.hnav{display:flex;gap:4px;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:3px;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px)}
.hnav a{color:var(--sub);font-size:13.5px;font-weight:500;padding:5px 13px;border-radius:999px;text-decoration:none;transition:background .2s,color .2s}
.hnav a:hover{color:var(--text);background:rgba(255,255,255,.08);text-decoration:none}
.hnav a[aria-current=page]{background:#f5f5f7;color:#05070d}
.hnav a:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.pill{display:inline-flex;align-items:center;gap:7px;font-size:13px;color:var(--sub);background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px)}
.dot{width:8px;height:8px;border-radius:50%;flex:none}
/* One row of controls: search first, then the event filters. Scrolls sideways on small screens. */
.bar{display:flex;gap:8px;align-items:center;overflow-x:auto;scrollbar-width:none;padding:2px;margin:-2px;
-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 40px),transparent);mask-image:linear-gradient(90deg,#000 calc(100% - 40px),transparent)}
.bar::-webkit-scrollbar{display:none}
.bar>*{flex:none}
.glass{background:rgba(18,20,34,.62);border:1px solid rgba(255,255,255,.11);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px)}
input[type=search]{width:210px;color:var(--text);border-radius:999px;padding:8px 16px;font:inherit;font-size:14px}
input[type=search]::placeholder{color:var(--faint)}
/* One tab style across the site: off = grey text, hover = faint fill, on = white pill. The dot stays as the colour key. */
.chip{color:var(--sub);font:inherit;font-size:13.5px;font-weight:500;padding:7px 14px;border-radius:999px;cursor:pointer;display:inline-flex;gap:8px;align-items:center;user-select:none;-webkit-user-select:none;transition:background .2s,color .2s,border-color .2s}
.chip:hover{color:var(--text);background:rgba(255,255,255,.08)}
.chip[aria-pressed=true]{background:#f5f5f7;color:#05070d;border-color:#f5f5f7;box-shadow:none}
.chip .dot{width:9px;height:9px;box-shadow:0 0 8px currentColor}
.chip[aria-pressed=true] .dot{box-shadow:none}
.yr{display:inline-flex;align-items:center;gap:10px;border-radius:999px;padding:7px 14px;font-size:13.5px;font-weight:500;color:var(--sub)}
.yr span{min-width:70px}
input[type=range]{width:92px;accent-color:#64D2FF;margin:0}
.chip:focus-visible,.btn:focus-visible,.x:focus-visible,input:focus-visible,.ctl button:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
.qc{font-size:12.5px;color:var(--sub);white-space:nowrap}
/* Bottom edge: credits left, hint centre, view buttons right. */
.foot{position:fixed;left:16px;bottom:12px;z-index:4;color:var(--faint);font-size:11.5px;max-width:min(560px,calc(100% - 90px));pointer-events:none}
.hint{position:fixed;left:50%;bottom:44px;transform:translateX(-50%);z-index:4;pointer-events:none;white-space:nowrap;color:rgba(235,235,245,.8);font-size:12px;letter-spacing:.01em;background:rgba(16,22,34,.72);border:1px solid rgba(100,210,255,.16);border-radius:999px;padding:6px 13px;backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);transition:opacity .8s ease}
.hint.gone{opacity:0}
.ctl{position:fixed;right:16px;bottom:16px;z-index:4;display:flex;flex-direction:column;gap:8px}
.ctl button{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;padding:0;color:#e9ecff;cursor:pointer;transition:background .15s,transform .15s}
.ctl button:hover{background:rgba(40,44,66,.85)}
.ctl button:active{transform:scale(.94)}
#panel{position:fixed;z-index:6;right:16px;width:380px;max-width:calc(100% - 32px);background:rgba(16,18,32,.86);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);
border:1px solid rgba(255,255,255,.12);border-radius:20px;padding:18px 20px;overflow:auto;display:none;box-shadow:0 24px 60px rgba(0,0,0,.6);overscroll-behavior:contain;font-size:14px}
#panel h2{margin:0 34px 4px 0;font-size:18px;font-weight:600;letter-spacing:-.01em}#panel .sub{color:var(--sub);font-size:13.5px}
#panel p{margin:10px 0}
#panel a{color:var(--rain);text-decoration:none}#panel a:hover{text-decoration:underline}
.x{position:absolute;top:12px;right:12px;width:30px;height:30px;border-radius:50%;border:1px solid var(--line);background:var(--card);color:var(--text);display:grid;place-items:center;cursor:pointer;padding:0;font-size:18px;line-height:1}
.x:hover{background:rgba(255,255,255,.12)}
.edge{border-top:1px solid var(--line);padding:10px 0;font-size:13.5px}.edge b{font-weight:600}
.btn{background:#f5f5f7;color:#05070d;border:1px solid #f5f5f7;border-radius:999px;padding:7px 15px;font:inherit;font-size:14px;font-weight:500;cursor:pointer;margin:12px 6px 4px 0;transition:background .2s}
.btn:hover{background:#fff}
.btn.ghost{background:var(--card);border-color:var(--line);color:var(--text)}.btn.ghost:hover{background:rgba(255,255,255,.08)}
.key{display:flex;flex-wrap:wrap;gap:6px 14px;margin:12px 0 4px;font-size:13px;color:var(--sub)}.key span{display:inline-flex;align-items:center;gap:6px}
#tip{position:fixed;pointer-events:none;background:rgba(22,24,40,.92);backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:8px 11px;font-size:12.5px;display:none;z-index:9;max-width:280px;box-shadow:0 10px 30px rgba(0,0,0,.45)}
svg.spark{display:block;margin-top:6px;max-width:100%;height:auto}
table{border-collapse:collapse;width:100%;font-size:13px;margin-top:8px}td,th{padding:5px 6px;border-top:1px solid var(--line);text-align:left}th{color:var(--sub);font-weight:500}
@media (max-width:820px){.wrap{padding:16px 14px 10px}.pill{font-size:12px}input[type=search]{width:200px}
#panel{left:8px;right:8px;bottom:8px;top:auto!important;width:auto;max-width:none;max-height:62%}.foot{display:none}.hint{left:14px;transform:none;bottom:18px;white-space:normal;max-width:calc(100% - 84px);border-radius:14px}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head><body>
<div class="sky" id="stage" tabindex="0" role="application" aria-label="Weather web. Drag to move, scroll to zoom, plus and minus keys to zoom, arrow keys to move, Escape closes details."><canvas id="c"></canvas></div>
<div class="top" id="top"><div class="wrap">
<header><div class="brand">AWF <span>Ontario</span></div><nav class="hnav" aria-label="Pages"><a href="../daily/dashboard/index.html">Forecast</a><a href="../daily/scoreboard/index.html">Scoreboard</a><a href="index.html" aria-current="page">Weather web</a></nav><div class="pill" id="status"></div></header>
<div class="bar" id="bar"></div>
</div></div>
<div class="hint" id="hint">scroll or pinch to zoom  ·  drag to move  ·  click a name to go deeper</div>
<div class="ctl" id="ctl"></div>
<div class="foot" id="footer"></div>
<div id="panel"></div><div id="tip"></div>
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
const stage=document.getElementById('stage'),cv=document.getElementById('c'),ctx=cv.getContext('2d'),topEl=document.getElementById('top');let W=0,H=0,dpr=1,TOP=0;
// View: screen = node * scale + (ox, oy), in window pixels. fitScale shows the whole web in the
// space below the floating header.
let scale=1,ox=0,oy=0,fitScale=1;
const EXT=N.reduce((m,n)=>Math.max(m,Math.abs(n.x),Math.abs(n.y)),0)||1;
const fitOf=()=>Math.max(40,Math.min(W-40,H-TOP-56))/(2*EXT);
const home=()=>({scale:fitScale,ox:W/2,oy:TOP+(H-TOP-40)/2});
function size(){const r=stage.getBoundingClientRect();if(r.width<80||r.height<80)return;const first=!W,cx=first?0:(W/2-ox)/scale,cy=first?0:(H/2-oy)/scale,z=first?1:scale/fitScale;
  dpr=devicePixelRatio||1;W=r.width;H=r.height;TOP=topEl.getBoundingClientRect().bottom;cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);fitScale=fitOf();
  const pnl=document.getElementById('panel');pnl.style.top=(TOP+4)+'px';pnl.style.bottom='16px';
  if(first){const h=home();scale=fitScale*.55;ox=h.ox;oy=h.oy;fly(h,1400)}else{scale=z*fitScale;ox=W/2-cx*scale;oy=H/2-cy*scale}draw()}
const show={heat:true,cold:true,heavy_precip:true,swing:true,model_miss:true,reported:true};let yearMin=2000,sel=null,hi=null,query='';
const visible=n=>n.type==='driver'||(n.type==='reported'?show.reported&&n.year>=yearMin:show[n.kind]&&n.year>=yearMin);
const sx=n=>ox+n.x*scale,sy=n=>oy+n.y*scale,zoom=()=>scale/fitScale;
// Dots grow a little as you zoom in, never as fast as the map, so the web opens up.
const rad=n=>n.type==='driver'?Math.min(8,n.r*.45*Math.max(.8,Math.min(1.6,Math.sqrt(zoom())))):n.r*.5*Math.max(.7,Math.min(2.6,Math.sqrt(zoom())));
// Colours: each event uses its type's colour; a driver takes the colour of the event type it
// links to most, so its label glows like the part of the sky it pulls on.
const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16));
const tint=(h,k)=>'rgb('+rgb(h).map(v=>Math.round(v+(255-v)*k)).join(',')+')';
N.forEach(n=>{if(n.type==='driver'){const c={};adj[n.i].forEach(e=>{const o=e.s===n?e.t:e.s;if(o.kind)c[o.kind]=(c[o.kind]||0)+1});
  const top=Object.entries(c).sort((a,b)=>b[1]-a[1])[0];n.col=n.has_data?(top?COL[top[0]]:'#c7d2ff'):'#6b6f82'}else n.col=n.type==='reported'?COL.reported:COL[n.kind]});
const MAXDEG=Math.max(1,...N.filter(n=>n.type==='driver').map(n=>n.deg));
// Soft glow sprites, one per colour, drawn with additive blending so dense areas bloom.
const SPR={};const sprite=c=>{if(SPR[c])return SPR[c];const s=document.createElement('canvas');s.width=s.height=64;const g=s.getContext('2d'),gr=g.createRadialGradient(32,32,0,32,32,32);
  const [r,gg,b]=rgb(c);gr.addColorStop(0,`rgba(${r},${gg},${b},.9)`);gr.addColorStop(.18,`rgba(${r},${gg},${b},.42)`);gr.addColorStop(.5,`rgba(${r},${gg},${b},.09)`);gr.addColorStop(1,`rgba(${r},${gg},${b},0)`);
  g.fillStyle=gr;g.fillRect(0,0,64,64);return SPR[c]=s};
// Stars: fixed pseudo-random field that drifts slowly as you move, for depth.
const STARS=(()=>{let s=7;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;return Array.from({length:340},()=>({x:rnd(),y:rnd(),r:rnd()<.08?1.3:.6+rnd()*.5,a:.15+rnd()*.55}))})();
let LBOX=[];
// Ambient motion: the sky twinkles, every light drifts a pixel or two, drivers breathe and small
// signals run along links. Off for people who ask their system for reduced motion.
const AMB=!matchMedia('(prefers-reduced-motion: reduce)').matches;
const PH=N.map((n,i)=>{const a=Math.sin(i*12.9898)*43758.5453;return[(a-Math.floor(a))*6.283,.25+((a*7)%1+1)%1*.35]});
let T=0;const drift=(n,k)=>AMB?[Math.sin(T*PH[n.i][1]+PH[n.i][0])*k,Math.cos(T*PH[n.i][1]*.83+PH[n.i][0]*1.7)*k]:[0,0];
// Glow layer: the expensive part (thousands of soft sprites) is painted into an offscreen canvas
// and reused while you pan and zoom; it is repainted once movement settles or the view outgrows it.
const GL=document.createElement('canvas'),gctx=GL.getContext('2d');let gl=null,glKey='',lastMove=0;
const stateKey=()=>JSON.stringify(show)+yearMin+'|'+query+'|'+(hi?hi.nodes.size+':'+(sel&&sel.id):'')+'|'+W+'x'+H;
function paintGlow(){const M=Math.round(Math.max(W,H)*.35),cw=W+2*M,ch=H+2*M;GL.width=cw;GL.height=ch;gctx.clearRect(0,0,cw,ch);gctx.globalCompositeOperation='lighter';
  const z=zoom();for(const n of N){if(!visible(n))continue;const x=ox+n.x*scale+M,y=oy+n.y*scale+M;if(x<-40||y<-40||x>cw+40||y>ch+40)continue;
    const dim=(hi&&!hi.nodes.has(n))||(query&&!match(n)),r=rad(n),g=n.type==='driver'?r*6:r*5+5/Math.sqrt(z);
    gctx.globalAlpha=dim?.04:(n.type==='driver'?.7:Math.min(.5,.28+.06*z));gctx.drawImage(sprite(n.col),x-g,y-g,2*g,2*g)}
  gl={s:scale,ox,oy,M,cw,ch};glKey=stateKey()}
// Signals: short-lived sparks that travel from a driver to an event along a visible link.
const SIG=[];let sigNext=0;
function spawnSignals(now){if(!AMB||now<sigNext)return;sigNext=now+140;if(SIG.length>(hi?40:26))return;
  const pool=hi?[...hi.edges]:E;for(let k=0;k<6;k++){const e=pool[(Math.random()*pool.length)|0];if(!e||!visible(e.s)||!visible(e.t))continue;
    const a=e.s.type==='driver'?e.s:e.t,b=a===e.s?e.t:e.s,ax=sx(a),ay=sy(a),bx=sx(b),by=sy(b);
    if(Math.max(ax,bx)<0||Math.min(ax,bx)>W||Math.max(ay,by)<TOP||Math.min(ay,by)>H)continue;
    SIG.push({a,b,t0:now,dur:1400+Math.random()*1600,col:b.col});break}}
// Batched drawing: one path per colour for links and for cores.
const COLS=[...new Set(N.map(n=>n.col))];
function render(now=performance.now()){
  T=now/1000;ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);const z=zoom();
  // Stars twinkle and drift slowly with time and a little with the view.
  ctx.fillStyle='#dfe6ff';
  for(let i=0;i<STARS.length;i++){const s=STARS[i],x=((s.x*W*1.4+ox*.04+T*1.5)%(W*1.4)+W*1.4)%(W*1.4)-W*.2,y=((s.y*H*1.4+oy*.04)%(H*1.4)+H*1.4)%(H*1.4)-H*.2;
    ctx.globalAlpha=AMB?s.a*(.55+.45*Math.sin(T*(.6+i%7*.23)+i)):s.a;ctx.fillRect(x,y,s.r,s.r)}
  ctx.globalAlpha=1;
  // Glow layer from cache, scaled and moved to the current view.
  const key=stateKey(),f=gl?scale/gl.s:0,idle=now-lastMove>140;
  const out=gl&&(ox-(gl.M+gl.ox)*f>0||oy-(gl.M+gl.oy)*f>0||ox-(gl.M+gl.ox)*f+gl.cw*f<W||oy-(gl.M+gl.oy)*f+gl.ch*f<H);
  if(!gl||key!==glKey||f<.7||f>1.45||out||(idle&&Math.abs(f-1)>.002))paintGlow();
  {const g=gl,ff=scale/g.s;ctx.globalCompositeOperation='lighter';ctx.globalAlpha=AMB?.92+.08*Math.sin(T*.7):1;
    ctx.drawImage(GL,ox-(g.M+g.ox)*ff,oy-(g.M+g.oy)*ff,g.cw*ff,g.ch*ff);ctx.globalAlpha=1}
  // Links, batched by colour (lit chains drawn bright on top).
  ctx.lineWidth=.6;const la=Math.min(.14,.035*Math.sqrt(z));const paths={};let lit=null;
  for(const e of E){if(!visible(e.s)||!visible(e.t))continue;if(hi&&!hi.edges.has(e))continue;
    const ax=sx(e.s),ay=sy(e.s),bx=sx(e.t),by=sy(e.t);if((ax<0&&bx<0)||(ax>W&&bx>W)||(ay<0&&by<0)||(ay>H&&by>H))continue;
    const o=e.s.type==='driver'?e.t:e.s,k=hi?'lit':o.col;(paths[k]||(paths[k]=new Path2D())).moveTo(ax,ay);paths[k].lineTo(bx,by)}
  for(const [k,pth] of Object.entries(paths)){ctx.strokeStyle=k==='lit'?'rgba(255,255,255,.5)':k;ctx.globalAlpha=k==='lit'?1:la;ctx.stroke(pth)}
  // Signals along links.
  if(AMB){spawnSignals(now);for(let i=SIG.length-1;i>=0;i--){const s=SIG[i],t=(now-s.t0)/s.dur;if(t>=1||!visible(s.b)){SIG.splice(i,1);continue}
    const e=t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2,ax=sx(s.a),ay=sy(s.a),bx=sx(s.b),by=sy(s.b),x=ax+(bx-ax)*e,y=ay+(by-ay)*e,tx=ax+(bx-ax)*Math.max(0,e-.08),ty=ay+(by-ay)*Math.max(0,e-.08);
    const fade=Math.sin(Math.PI*t);const gr=ctx.createLinearGradient(tx,ty,x,y);gr.addColorStop(0,'rgba(255,255,255,0)');gr.addColorStop(1,s.col);
    ctx.globalAlpha=.85*fade;ctx.strokeStyle=gr;ctx.lineWidth=1.6;ctx.beginPath();ctx.moveTo(tx,ty);ctx.lineTo(x,y);ctx.stroke();
    const g=7;ctx.drawImage(sprite(s.col),x-g,y-g,2*g,2*g)}}
  ctx.globalCompositeOperation='source-over';
  // Cores: one path per colour, dim ones separately. Each light drifts a little.
  const vis=[],core={},dimP=new Path2D(),dk=Math.min(1.6,.9*Math.sqrt(z));
  for(const n of N){if(!visible(n))continue;const [dx,dy]=drift(n,n.type==='driver'?.6:dk),x=sx(n)+dx,y=sy(n)+dy,r=rad(n);if(x<-20||y<-20||x>W+20||y>H+20)continue;
    const dim=(hi&&!hi.nodes.has(n))||(query&&!match(n));vis.push([n,x,y,r,dim]);
    if(n.type==='driver')continue;const p=dim?dimP:(core[n.col]||(core[n.col]=new Path2D()));p.moveTo(x+r,y);p.arc(x,y,r,0,6.2832)}
  ctx.globalAlpha=.12;ctx.fillStyle='#8890a8';ctx.fill(dimP);ctx.globalAlpha=1;
  for(const c of COLS)if(core[c]){ctx.fillStyle=tint(c,.35);ctx.fill(core[c])}
  // Drivers: breathing halo and bright core.
  for(const [n,x,y,r,dim] of vis){if(n.type!=='driver')continue;const br=AMB?1+.12*Math.sin(T*1.1+PH[n.i][0]):1;
    if(!dim){ctx.globalCompositeOperation='lighter';ctx.globalAlpha=.35;const g=r*4.5*br;ctx.drawImage(sprite(n.col),x-g,y-g,2*g,2*g);ctx.globalCompositeOperation='source-over'}
    ctx.globalAlpha=dim?.12:1;ctx.fillStyle=tint(n.col,.75);ctx.beginPath();ctx.arc(x,y,r,0,6.2832);ctx.fill()}
  for(const [n,x,y,r] of vis)if(sel===n){ctx.globalAlpha=1;ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.beginPath();ctx.arc(x,y,r+5+(AMB?Math.sin(T*3)*1.2:0),0,6.2832);ctx.stroke()}
  // Names, zoom by zoom: drivers are always candidates (bigger for more links); events earn
  // labels from 3x, at most one per 16,000 square pixels. Each name is a cached glowing sprite.
  LBOX=[];const boxes=[];
  const cand=vis.filter(([n])=>n.type==='driver'||(z>=3&&n.tier==='core')||sel===n||(hi&&hi.nodes.has(n)&&z>=1.6));let evl=0;const EVMAX=Math.round(W*H/16000);
  const rank=([n])=>(n===sel?1e7:0)+(hi&&hi.nodes.has(n)?1e6:0)+(n.type==='driver'?1e5+n.deg:(n.severity||0)*10+(n.days||0));
  cand.sort((a,b)=>rank(b)-rank(a));
  for(const [n,x,y,r,dim] of cand){const drv=n.type==='driver';if(!drv&&n!==sel&&++evl>EVMAX)continue;
    const fs=drv?Math.round((11.5+6.5*Math.sqrt(n.deg/MAXDEG))*Math.min(1.3,.9+.12*Math.sqrt(z))):11;
    const L=label(n,fs),w=L.w,h=fs;
    // Try above the light, then below; skip the name if both would overlap a placed one.
    // Boxes carry a margin so neighbouring names keep clear air between them, glow included.
    const pad=drv?12:7,vm=drv?Math.round(fs*.45):4,spots=drv?[y-r-7,y+r+fs+3]:[y+r+fs+2,y-r-5];let yy=null,b=null;
    for(const t of spots){const c={x0:x-w/2-pad,x1:x+w/2+pad,y0:t-h-1-vm,y1:t+4+vm};if(c.x0<6||c.x1>W-6||c.y0<TOP||c.y1>H-74)continue;if(boxes.some(o=>c.x0<o.x1&&c.x1>o.x0&&c.y0<o.y1&&c.y1>o.y0))continue;yy=t;b=c;break}
    if(!b)continue;boxes.push(b);
    const fade=drv?1:Math.min(1,(z-3)/1.5+.35);ctx.globalAlpha=(dim?.18:1)*(n===sel||(hi&&hi.nodes.has(n))?1:fade);
    ctx.drawImage(L.c,Math.round(x-L.cw/2/LDPR),Math.round(yy-L.base/LDPR),L.cw/LDPR,L.ch/LDPR);LBOX.push([b,n])}
  ctx.globalAlpha=1;
}
// Label sprites: text with a dark halo and a coloured glow, rendered once per name and size.
const LDPR=Math.min(2,devicePixelRatio||1),LC=new Map();
function label(n,fs){const drv=n.type==='driver',text=drv?n.label:(n.type==='reported'?n.label:NAME[n.kind].toLowerCase()+' · '+n.start.slice(0,7));
  const key=n.id+'|'+fs;let L=LC.get(key);if(L)return L;
  const font=(drv?'600 ':'500 ')+fs+'px '+FONT;const m=document.createElement('canvas').getContext('2d');m.font=font;const w=m.measureText(text).width,padX=18,padY=14;
  const c=document.createElement('canvas');c.width=Math.ceil((w+2*padX)*LDPR);c.height=Math.ceil((fs+2*padY)*LDPR);const g=c.getContext('2d');g.scale(LDPR,LDPR);g.font=font;g.textAlign='center';
  const cx=(w+2*padX)/2,base=padY+fs*.82;
  g.shadowColor='rgba(2,3,10,.95)';g.shadowBlur=drv?10:6;g.fillStyle='rgba(2,3,10,.55)';g.fillText(text,cx,base);
  g.shadowColor=n.col;g.shadowBlur=drv?14:6;g.fillStyle=drv?(n.has_data?tint(n.col,.72):'rgba(235,235,245,.5)'):tint(n.col,.55);g.fillText(text,cx,base);
  L={c,w,cw:c.width,ch:c.height,base:base*LDPR};if(LC.size>1500)LC.clear();LC.set(key,L);return L}
// Requests from the rest of the page: with ambient motion the frame loop is already running.
function draw(){if(AMB)kick();else render()}
const match=n=>(n.label||'').toLowerCase().includes(query)||(n.type==='event'&&(NAME[n.kind]||'').toLowerCase().includes(query))||(n.cities||[]).join(' ').toLowerCase().includes(query)||(n.start||'').includes(query);
function pick(mx,my){const L=LBOX.find(([b])=>mx>=b.x0&&mx<=b.x1&&my>=b.y0&&my<=b.y1);if(L)return L[1];
  let best=null,bd=1e9;for(const n of N){if(!visible(n))continue;const d=Math.hypot(sx(n)-mx,sy(n)-my);if(d<Math.max(8,rad(n)+5)&&d<bd){bd=d;best=n}}return best}
const FONT=getComputedStyle(document.body).fontFamily,tipEl=document.getElementById('tip'),hint=document.getElementById('hint');
const local=e=>{const r=cv.getBoundingClientRect();return[e.clientX-r.left,e.clientY-r.top]};
const hideTip=()=>{tipEl.style.display='none'};
let hinted=false;const dismissHint=()=>{if(!hinted){hinted=true;hint.classList.add('gone')}};
// Animation: smooth wheel zoom toward the pointer, eased flights, and inertia after a drag.
let anim=null,raf=0,vel=[0,0];
const clampS=s=>Math.max(fitScale*.6,Math.min(fitScale*12,s));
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
  if(anim||drag||pinch)lastMove=now;render(now);if(more||(AMB&&!document.hidden))kick()}
const kick=()=>{if(!raf)raf=requestAnimationFrame(step)};
function zoomAt(px,py,f){dismissHint();const base=anim&&anim.kind==='zoom'?anim.s:scale;anim={kind:'zoom',s:clampS(base*f),ax:px,ay:py,wx:(px-ox)/scale,wy:(py-oy)/scale,last:performance.now()};kick()}
function fly(b,dur=650){anim={kind:'fly',a:{scale,ox,oy},b:{scale:clampS(b.scale),ox:b.ox,oy:b.oy},t0:performance.now(),dur};kick()}
// Click a name (or a light) to go deeper: fly in on it, leaving room for the details panel.
function goTo(n){const s=Math.max(scale,fitScale*(n.type==='driver'?2.6:4.5)),px=W>820?(W-400)/2:W/2,py=W>820?TOP+(H-TOP)/2:TOP+(H-TOP)*.22;fly({scale:s,ox:px-n.x*s,oy:py-n.y*s},800);select(n)}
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
  if(drag.moved<=4){if(e.type==='pointerup'){dismissHint();hideTip();const n=pick(p[0],p[1]);if(n)goTo(n);else select(null)}}
  else if(hist.length>1){const a=hist[0],b=hist[hist.length-1],dt=b[0]-a[0];if(dt>0&&performance.now()-b[0]<60){vel=[(b[1]-a[1])/dt,(b[2]-a[2])/dt];const sp=Math.hypot(...vel);if(sp>3)vel=vel.map(q=>q*3/sp);if(sp>.15){anim={kind:'coast',last:performance.now()};kick()}}}
  drag=null};
cv.addEventListener('pointerup',endPtr);cv.addEventListener('pointercancel',endPtr);cv.addEventListener('pointerleave',hideTip);
cv.addEventListener('wheel',e=>{e.preventDefault();const p=local(e),dy=e.deltaMode===1?e.deltaY*16:e.deltaMode===2?e.deltaY*H:e.deltaY;zoomAt(p[0],p[1],Math.exp(-Math.max(-300,Math.min(300,dy))*(e.ctrlKey?.01:.0022)))},{passive:false});
cv.addEventListener('dblclick',e=>{const p=local(e);if(!pick(p[0],p[1]))zoomAt(p[0],p[1],e.shiftKey?.5:2)});
stage.addEventListener('keydown',e=>{if(e.target!==stage)return;const k=e.key,d=60;let h=true;
  if(k==='+'||k==='=')zoomAt(W/2,H/2,1.5);else if(k==='-'||k==='_')zoomAt(W/2,H/2,1/1.5);else if(k==='0')fly(home());
  else if(k==='Escape')select(null);
  else if(k.startsWith('Arrow'))fly({scale,ox:ox+(k==='ArrowLeft'?d:k==='ArrowRight'?-d:0),oy:oy+(k==='ArrowUp'?d:k==='ArrowDown'?-d:0)},260);
  else h=false;if(h){e.preventDefault();dismissHint()}});
{const ctl=document.getElementById('ctl'),NS='http://www.w3.org/2000/svg';
  const btn=(label,d,fn)=>{const b=el('button',{type:'button',cls:'glass','aria-label':label,title:label});const s=document.createElementNS(NS,'svg');s.setAttribute('viewBox','0 0 16 16');s.setAttribute('width',15);s.setAttribute('height',15);s.setAttribute('aria-hidden','true');
    const p=document.createElementNS(NS,'path');p.setAttribute('d',d);p.setAttribute('fill','none');p.setAttribute('stroke','currentColor');p.setAttribute('stroke-width',1.8);p.setAttribute('stroke-linecap','round');p.setAttribute('stroke-linejoin','round');s.appendChild(p);b.appendChild(s);b.onclick=fn;ctl.appendChild(b)};
  btn('About this view','M8 7.2v4.6M8 4.6v.1M8 1.6a6.4 6.4 0 1 0 0 12.8a6.4 6.4 0 1 0 0-12.8',()=>showAbout());btn('Zoom in','M8 3.5v9M3.5 8h9',()=>zoomAt(W/2,H/2,1.6));btn('Zoom out','M3.5 8h9',()=>zoomAt(W/2,H/2,1/1.6));
  btn('Back to the whole web','M8 1.8v2.4M8 11.8v2.4M1.8 8h2.4M11.8 8h2.4M8 4.6a3.4 3.4 0 1 0 0 6.8a3.4 3.4 0 1 0 0-6.8',()=>{dismissHint();select(null);fly(home(),900)})}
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
const q=el('input',{type:'search',cls:'glass',placeholder:'Search names or dates','aria-label':'Search the web'});
const qc=el('span',{cls:'qc'});
const hits=()=>N.filter(n=>visible(n)&&match(n));
q.oninput=()=>{query=q.value.trim().toLowerCase();const h=query?hits().length:0;qc.textContent=query?h.toLocaleString('en-CA')+' match'+(h===1?'':'es')+(h?', Enter to jump':''):'';draw()};
// Enter jumps to the best match (drivers first, then the most connected event) and opens it.
q.addEventListener('keydown',e=>{if(e.key!=='Enter'||!query)return;const h=hits().sort((a,b)=>(b.type==='driver')-(a.type==='driver')||b.deg-a.deg)[0];if(h)goTo(h)});
bar.append(q,qc);
const present=new Set(N.map(n=>n.type==='reported'?'reported':n.kind).filter(Boolean));
const unsel=()=>{if(sel&&!visible(sel))select(null)};
Object.keys(COL).filter(k=>present.has(k)).forEach(k=>{const c=el('button',{cls:'chip glass',type:'button','aria-pressed':'true'});const d=el('span',{cls:'dot'});d.style.background=COL[k];d.style.color=COL[k];c.append(d,NAME[k]);
  c.onclick=()=>{show[k]=!show[k];c.setAttribute('aria-pressed',show[k]);unsel();draw()};bar.appendChild(c)});
const years=N.map(n=>n.year).filter(Boolean),y0=Math.min(2000,...years),y1=Math.max(y0,...years);yearMin=y0;
const yr=el('input',{type:'range',min:y0,max:y1,value:y0,'aria-label':'Show events from this year on'});const yl=el('span',{text:'From '+y0});
yr.oninput=()=>{yearMin=+yr.value;yl.textContent='From '+yearMin;unsel();draw()};bar.append(el('label',{cls:'yr glass'},yl,yr));
function showAbout(){sel=null;hi=null;const p=document.getElementById('panel');p.replaceChildren();p.style.display='block';p.scrollTop=0;
  const x=el('button',{cls:'x',type:'button','aria-label':'Close',title:'Close'});x.textContent='×';x.onclick=()=>select(null);
  const key=el('div',{cls:'key'});Object.keys(COL).filter(k=>present.has(k)).forEach(k=>{const d=el('span',{cls:'dot'});d.style.background=COL[k];key.appendChild(el('span',{},d,NAME[k]))});
  p.append(x,el('h2',{text:'How Ontario’s weather events connect'}),
    el('p',{text:'Every small light is a heat, cold, heavy rain or snow, big swing or model-miss event in Ontario. The named lights are global drivers, such as the Arctic Oscillation or El Niño, and each glows in the colour of the events it links to most.'}),key,
    el('p',{cls:'sub',text:'Links are co-occurrences in measured data, not proof of cause. Each driver’s lift says whether that kind of link beats chance. Grey names still have no data source'+(N.some(n=>n.from_articles)?'; purple ones are causes named in NOAA articles':'')+'. This is a research view and does not change the forecast.'}),
    el('p',{cls:'sub',text:N.length.toLocaleString('en-CA')+' events and drivers, '+E.length.toLocaleString('en-CA')+' links.'}));draw()}
{const st=document.getElementById('status'),d=el('span',{cls:'dot'});d.style.background='var(--ok)';
  st.append(d,N.filter(n=>n.type!=='driver').length.toLocaleString('en-CA')+' events');
  document.getElementById('footer').textContent='Data: Environment and Climate Change Canada, NOAA NCEI, CPC, CSL and NESDIS, NOAA/NSIDC and the Australian Bureau of Meteorology. Links are co-occurrences, not proof of cause.'}
new ResizeObserver(()=>size()).observe(stage);size();
document.addEventListener('visibilitychange',()=>{if(!document.hidden)kick()});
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
    print(render(Path(__file__).resolve().parents[2]))
