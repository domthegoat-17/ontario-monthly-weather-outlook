"""Interactive regional map for the daily dashboard.

Kept in its own module so the map can evolve without touching the rest of the
dashboard template. dashboard.py injects MAP_CSS into its <style> block and MAP_JS
into its script, where mapSvg(val, lim, focus) returns the map element.

Interaction: drag with the left mouse button (or one finger) to pan, with inertia;
scroll wheel or pinch to zoom toward the pointer; double-click to zoom in; the
buttons zoom and recentre; arrow keys and +/- work when the map has focus. Clicking an
Ontario city selects it in the dashboard. The view is kept when the card re-renders.

Rendering: one SVG. Reference geography (Natural Earth outlines, see geo_outlines.py)
moves with a single group transform and non-scaling strokes. The coordinate grid,
station markers and labels are recomputed in screen space each animation frame, so
markers and text stay crisp at every zoom and the grid density adapts to the zoom.
"""

from .geo_outlines import OUTLINES_JSON

MAP_CSS = r"""
.mv{position:relative;height:480px;border-radius:20px;overflow:hidden;isolation:isolate;cursor:grab;touch-action:none;user-select:none;-webkit-user-select:none;outline:none;
background:radial-gradient(120% 90% at 50% 40%,#0b1322 0%,#070b15 55%,#04060c 100%);
border:1px solid rgba(100,210,255,.14);box-shadow:inset 0 0 0 1px rgba(255,255,255,.02),inset 0 0 80px rgba(10,132,255,.08),0 18px 50px -24px rgba(0,0,0,.8);
transition:border-color .3s,box-shadow .3s}
.mv:hover,.mv:focus-visible{border-color:rgba(100,210,255,.28)}
.mv:focus-visible{box-shadow:inset 0 0 0 1px rgba(100,210,255,.35),inset 0 0 80px rgba(10,132,255,.1)}
.mv.drag{cursor:grabbing}
.mv>svg{position:absolute;inset:0;width:100%;height:100%;display:block;opacity:0;transition:opacity .7s ease}
.mv.ready>svg{opacity:1}.mv.now>svg{transition:none}
.mv::after{content:"";position:absolute;inset:0;pointer-events:none;z-index:2;border-radius:inherit;
background:radial-gradient(120% 100% at 50% 50%,transparent 62%,rgba(3,5,10,.55) 100%),
repeating-linear-gradient(0deg,rgba(255,255,255,.012) 0 1px,transparent 1px 3px)}
.mv-br{position:absolute;width:14px;height:14px;z-index:3;pointer-events:none;border:0 solid rgba(100,210,255,.55)}
.mv-br.a{top:10px;left:10px;border-top-width:1.5px;border-left-width:1.5px;border-top-left-radius:4px}
.mv-br.b{top:10px;right:10px;border-top-width:1.5px;border-right-width:1.5px;border-top-right-radius:4px}
.mv-br.c{bottom:10px;left:10px;border-bottom-width:1.5px;border-left-width:1.5px;border-bottom-left-radius:4px}
.mv-br.d{bottom:10px;right:10px;border-bottom-width:1.5px;border-right-width:1.5px;border-bottom-right-radius:4px}
.mv-hud{position:absolute;z-index:4;font:500 10.5px/1.2 ui-monospace,"SF Mono","Cascadia Mono","Segoe UI Mono",Consolas,monospace;letter-spacing:.08em;color:rgba(160,220,255,.7);pointer-events:none;text-transform:uppercase}
.mv-coord{top:16px;left:30px;display:flex;gap:14px}
.mv-coord b{color:#dff3ff;font-weight:600}
.mv-zl{bottom:16px;right:30px}
.mv-scale{bottom:16px;left:30px;display:flex;flex-direction:column;gap:4px}
.mv-scale i{display:block;height:5px;border:1.5px solid rgba(160,220,255,.6);border-top:0;transition:width .25s ease}
.mv-ctl{position:absolute;top:14px;right:14px;z-index:4;display:flex;flex-direction:column;border-radius:12px;overflow:hidden;
background:rgba(16,22,34,.72);border:1px solid rgba(100,210,255,.18);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);box-shadow:0 8px 24px rgba(0,0,0,.45)}
.mv-ctl button{width:34px;height:34px;display:grid;place-items:center;padding:0;border:0;background:none;color:#dff3ff;cursor:pointer;transition:background .15s,color .15s}
.mv-ctl button+button{border-top:1px solid rgba(100,210,255,.12)}
.mv-ctl button:hover{background:rgba(100,210,255,.14);color:#fff}
.mv-ctl button:active{background:rgba(100,210,255,.22)}
.mv-ctl button:focus-visible{outline:2px solid var(--rain);outline-offset:-2px}
.mv-hint{position:absolute;left:50%;bottom:16px;transform:translateX(-50%);z-index:4;pointer-events:none;white-space:nowrap;
font-size:12px;color:rgba(235,235,245,.8);background:rgba(16,22,34,.72);border:1px solid rgba(100,210,255,.16);border-radius:999px;padding:6px 13px;
backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);transition:opacity .6s ease,transform .6s ease}
.mv-hint.gone{opacity:0;transform:translate(-50%,6px)}
.mv svg text{font-family:inherit}
.mv .gl{stroke:rgba(100,210,255,.055);shape-rendering:crispEdges}
.mv .gl.M{stroke:rgba(100,210,255,.11)}
.mv .gt{fill:rgba(160,220,255,.42);font:500 9.5px ui-monospace,"SF Mono","Cascadia Mono",Consolas,monospace;letter-spacing:.06em}
.mv .ld{fill:rgba(120,165,225,.11);stroke:none}
.mv .lk{fill:rgba(5,8,16,.86);stroke:none}
.mv .lke{fill:none;stroke:rgba(100,210,255,.38);stroke-width:.9;stroke-linejoin:round}
.mv .cs{fill:none;stroke:rgba(100,210,255,.38);stroke-width:.9;stroke-linejoin:round}
.mv .na{fill:none;stroke:rgba(235,235,245,.32);stroke-width:1.1;stroke-dasharray:6 4}
.mv .pv{fill:none;stroke:rgba(235,235,245,.09);stroke-width:1;stroke-dasharray:3 4}
.mv .st{cursor:pointer}
.mv .st circle{pointer-events:none}.mv .st .hit{pointer-events:all}
.mv .st .core{transform-box:fill-box;transform-origin:center;transition:transform .18s cubic-bezier(.3,1.6,.5,1)}
.mv .st.hov .core{transform:scale(1.4)}
.mv .st .halo{transform-box:fill-box;transform-origin:center;transition:opacity .2s}
.mv .st.hov .halo{opacity:.4}
.mv .pulse{fill:none;stroke:#fff;stroke-width:1.5;transform-box:fill-box;transform-origin:center;animation:mvp 2.4s cubic-bezier(.2,.6,.3,1) infinite}
.mv .pulse.p2{animation-delay:1.2s}
@keyframes mvp{0%{transform:scale(.6);opacity:.75}100%{transform:scale(3.2);opacity:0}}
.mv .lb{font-size:12px;fill:rgba(235,235,245,.78);paint-order:stroke;stroke:rgba(5,8,14,.85);stroke-width:3px;stroke-linejoin:round;pointer-events:none;transition:opacity .25s}
.mv .lb.f{fill:#fff;font-weight:600;font-size:13px}
.mv .lb.u{font-size:10.5px;fill:rgba(235,235,245,.5)}
@media (max-width:820px){.mv{height:380px}.mv-coord{display:none}.mv-hint{top:16px;bottom:auto;left:14px;transform:none}.mv-hint.gone{transform:translateY(-6px)}}
@media (prefers-reduced-motion:reduce){.mv .pulse{animation:none;opacity:0}.mv>svg{transition:none}}
"""

MAP_JS = r"""
const MV_GEO=JSON.parse(__GEO__);
const MV={rel:null,fit:null,hinted:false};
function mvDecode(a){const o=[];let x=0,y=0;for(let i=0;i<a.length;i+=2){x+=a[i];y+=a[i+1];o.push([x/100,y/100])}return o}
const MV_LINES={};['land','lakes','coast','nation','prov'].forEach(k=>MV_LINES[k]=(MV_GEO[k]||[]).map(mvDecode));
function mapSvg(val,lim,focus){
  const stn=F.network_state.filter(s=>s.lat!=null&&s.lon!=null);
  const lats=stn.map(s=>s.lat),lons=stn.map(s=>s.lon);
  const la0=Math.min(...lats),la1=Math.max(...lats),lo0=Math.min(...lons),lo1=Math.max(...lons);
  const K=Math.cos((la0+la1)/2*Math.PI/180);
  // World units: degrees of latitude, longitude shrunk by cos(mid latitude).
  const wx=lo=>(lo-lo0)*K,wy=la=>(la1-la);
  const WW=(lo1-lo0)*K,WH=la1-la0;
  const box=el('div',{cls:'mv',tabindex:'0',role:'application','aria-label':'Map of network stations. Drag to pan, scroll to zoom, plus and minus keys to zoom, arrow keys to move.'});
  const svg=S('svg',{'aria-hidden':'true'});
  const defs=S('defs');const rg=S('radialGradient',{id:'mvglow'});rg.append(S('stop',{offset:'0','stop-color':'#64D2FF','stop-opacity':'.35'}),S('stop',{offset:'1','stop-color':'#64D2FF','stop-opacity':'0'}));defs.appendChild(rg);svg.appendChild(defs);
  const gGrid=S('g'),gGeo=S('g'),gTicks=S('g'),gSt=S('g'),gLab=S('g');
  svg.append(gGrid,gGeo,gTicks,gSt,gLab);
  // Geography: one path per layer in world units, moved by a single transform.
  const pathOf=(lines,close)=>lines.map(l=>'M'+l.map(([lo,la])=>wx(lo).toFixed(3)+' '+wy(la).toFixed(3)).join('L')+(close?'Z':'')).join('');
  const geoP=(cls,d)=>{const p=S('path',{d,class:cls,'vector-effect':'non-scaling-stroke'});gGeo.appendChild(p);return p};
  const lk=pathOf(MV_LINES.lakes,true);
  geoP('ld',pathOf(MV_LINES.land,true)).setAttribute('fill-rule','evenodd');geoP('lk',lk);geoP('pv',pathOf(MV_LINES.prov));geoP('na',pathOf(MV_LINES.nation));geoP('cs',pathOf(MV_LINES.coast));geoP('lke',lk);
  const col=z=>{if(!ok(z))return'#3a3a44';const c=Math.max(-lim,Math.min(lim,z))/lim,a=[0x5b,0x5b,0x63],b=c<0?[0x0a,0x84,0xff]:[0xff,0x45,0x3a],t=Math.abs(c);return`rgb(${a.map((v,i)=>Math.round(v+(b[i]-v)*t)).join(',')})`};
  const fIdx=id=>F.forecasts.findIndex(p=>p.station_identifier===id);
  // Markers: upwind stations below, Ontario cities above, the chosen city last.
  const order=stn.slice().sort((a,b)=>(a.role==='target')-(b.role==='target')||(a.id===focus)-(b.id===focus));
  const marks=order.map(s=>{const v=val(s),tgt=s.role==='target',isF=s.id===focus,r=isF?8:tgt?6.5:4.5;
    const g=S('g',{class:'st'});
    if(isF){g.append(S('circle',{r:r+2,class:'pulse'}),S('circle',{r:r+2,class:'pulse p2'}))}
    g.appendChild(S('circle',{r:r+7,fill:col(v),opacity:ok(v)?.16:0,class:'halo'}));
    g.appendChild(S('circle',{r,fill:col(v),stroke:isF?'#fff':tgt?'rgba(255,255,255,.85)':'rgba(5,8,14,.9)','stroke-width':isF?2.5:1.5,class:'core'}));
    g.appendChild(S('circle',{r:Math.max(7,r+2),fill:'transparent',class:'hit'}));
    g.addEventListener('pointermove',ev=>{if(drag||ev.isTrusted)return;showTip(ev,[[null,nice(s.label),''],[null,fmt(s.tmax_c,1,'°'),'high on '+md(F.anchor_date)+(s.preliminary?' (preliminary)':'')],[null,ok(s.tmax_anomaly_sd)?sgn(s.tmax_anomaly_sd,1):'–','vs normal, in standard deviations'],[null,fmt(s.precip_mm,1,' mm'),'precipitation']].concat(tgt&&!isF&&fIdx(s.id)>=0?[[null,'','Click to open this city']]:[]))});
    g.dataset.id=s.id;gSt.appendChild(g);
    return{s,g,X:wx(s.lon),Y:wy(s.lat),tgt,isF,hr:matchMedia('(pointer:coarse)').matches?18:14}});
  // Labels, measured once so collision boxes match the rendered text.
  const cx2=document.createElement('canvas').getContext('2d');
  const labs=order.slice().reverse().map(s=>{const tgt=s.role==='target',isF=s.id===focus;const txt=tgt?s.label:nice(s.label);
    cx2.font=(isF?'600 13px ':tgt?'12px ':'10.5px ')+getComputedStyle(document.body).fontFamily;
    const t=S('text',{class:'lb'+(isF?' f':tgt?'':' u')});t.textContent=txt;gLab.appendChild(t);
    return{s,t,w:cx2.measureText(txt).width,tgt,isF,X:wx(s.lon),Y:wy(s.lat)}});
  const prefer={'Toronto':[11,13],'London':[6,22],'Windsor':[-11,11,'end'],'Barrie':[-11,-4,'end'],'Ottawa':[11,4],'North Bay':[11,-6],'Sudbury':[-11,-8,'end'],'Sault Ste. Marie':[-11,13,'end'],'Timmins':[11,4],'Thunder Bay':[0,25,'middle'],'Kenora':[-11,-8,'end']};
  // HUD
  ['a','b','c','d'].forEach(k=>box.appendChild(el('i',{cls:'mv-br '+k})));
  const coord=el('div',{cls:'mv-hud mv-coord'});const cLat=el('b',{text:'--'}),cLon=el('b',{text:'--'});coord.append(el('span',{},'Lat ',cLat),el('span',{},'Lon ',cLon));
  const zl=el('div',{cls:'mv-hud mv-zl',text:'1.0x'});
  const scl=el('div',{cls:'mv-hud mv-scale'});const sclT=el('span'),sclB=el('i');scl.append(sclT,sclB);
  const ctl=el('div',{cls:'mv-ctl'});
  const btn=(label,d,fn)=>{const b=el('button',{type:'button','aria-label':label,title:label});const s=S('svg',{viewBox:'0 0 16 16',width:15,height:15,'aria-hidden':'true'});s.appendChild(S('path',{d,fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linecap':'round','stroke-linejoin':'round'}));b.appendChild(s);b.addEventListener('pointerdown',e=>e.stopPropagation());b.addEventListener('click',e=>{e.stopPropagation();fn()});ctl.appendChild(b)};
  const hint=el('div',{cls:'mv-hint'+(MV.hinted?' gone':''),text:matchMedia('(pointer:coarse)').matches?'Drag to pan  ·  Pinch to zoom':'Drag to pan  ·  Scroll to zoom'});
  box.append(svg,coord,zl,scl,ctl,hint);
  const dismissHint=()=>{if(!MV.hinted){MV.hinted=true;hint.classList.add('gone')}};

  // View state: screen = world * s + (tx, ty). Persisted in MV.rel across re-renders.
  let Wd=0,Hd=0,v=null,anim=null,raf=0,drag=null,vel=[0,0],hoverPt=null;
  const fitView=()=>{const pad=34,s=Math.min((Wd-2*pad)/WW,(Hd-2*pad)/WH);return{s,tx:(Wd-WW*s)/2,ty:(Hd-WH*s)/2}};
  // Outline extent (see geo_outlines.py) in world units; the view never shows past it.
  const GX0=wx(-150),GX1=wx(-30),GY0=wy(80),GY1=wy(12);
  const minS=()=>Math.max(MV.fit.s*.7,Wd/(GX1-GX0),Hd/(GY1-GY0)),maxS=()=>MV.fit.s*14;
  // Clamp zoom, and keep the world point at the centre of the view within the station area plus a margin.
  const clamp=q=>{const s=Math.max(minS(),Math.min(maxS(),q.s));
    let cx=(Wd/2-q.tx)/q.s,cy=(Hd/2-q.ty)/q.s;cx=Math.max(-.08*WW,Math.min(1.08*WW,cx));cy=Math.max(-.08*WH,Math.min(1.08*WH,cy));
    const hw=Wd/2/s,hh=Hd/2/s;cx=Math.max(GX0+hw,Math.min(GX1-hw,cx));cy=Math.max(GY0+hh,Math.min(GY1-hh,cy));
    const r={s,tx:Wd/2-cx*s,ty:Hd/2-cy*s};
    if(Math.abs(r.tx-q.tx)<1e-6)r.tx=q.tx;if(Math.abs(r.ty-q.ty)<1e-6)r.ty=q.ty;return r};
  const save=()=>{if(v&&Wd)MV.rel={z:v.s/MV.fit.s,c:[(Wd/2-v.tx)/v.s,(Hd/2-v.ty)/v.s]}};
  const toWorld=(px,py)=>[(px-v.tx)/v.s,(py-v.ty)/v.s];
  const step=()=>{raf=0;let more=false;
    if(anim){const t=Math.min(1,(performance.now()-anim.t0)/anim.dur);
      if(anim.kind==='zoom'){const k=1-Math.pow(1-.22,Math.max(1,(performance.now()-anim.last)/16.7));anim.last=performance.now();
        const s=Math.exp(Math.log(v.s)+(Math.log(anim.s)-Math.log(v.s))*k);
        v=clamp({s,tx:anim.ax-anim.wx*s,ty:anim.ay-anim.wy*s});
        if(Math.abs(Math.log(v.s/anim.s))<.002){v=clamp({s:anim.s,tx:anim.ax-anim.wx*anim.s,ty:anim.ay-anim.wy*anim.s});anim=null}else more=true}
      else if(anim.kind==='fly'){const e=t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;const a=anim.a,b=anim.b;
        // Interpolate the screen centre in world units and the scale in log space.
        const ls=Math.log(a.s)+(Math.log(b.s)-Math.log(a.s))*e,s=Math.exp(ls);
        const ca=[(Wd/2-a.tx)/a.s,(Hd/2-a.ty)/a.s],cb=[(Wd/2-b.tx)/b.s,(Hd/2-b.ty)/b.s];
        const c=[ca[0]+(cb[0]-ca[0])*e,ca[1]+(cb[1]-ca[1])*e];v={s,tx:Wd/2-c[0]*s,ty:Hd/2-c[1]*s};
        if(t>=1){v=b;anim=null}else more=true}
      else if(anim.kind==='coast'){const dt=Math.min(40,performance.now()-anim.last);anim.last=performance.now();const f=Math.pow(.92,dt/16.7);
        vel=[vel[0]*f,vel[1]*f];const ux=v.tx+vel[0]*dt,uy=v.ty+vel[1]*dt,n=clamp({s:v.s,tx:ux,ty:uy});
        if(n.tx!==ux)vel[0]=0;if(n.ty!==uy)vel[1]=0;v=n;if(Math.hypot(vel[0],vel[1])<.02)anim=null;else more=true}}
    draw();save();if(more)kick()};
  const kick=()=>{if(!raf)raf=requestAnimationFrame(step)};
  const zoomAt=(px,py,f)=>{if(!v)return;dismissHint();const base=anim&&anim.kind==='zoom'?anim.s:v.s;const [wxp,wyp]=toWorld(px,py);
    const s=Math.max(minS(),Math.min(maxS(),base*f));anim={kind:'zoom',s,ax:px,ay:py,wx:wxp,wy:wyp,t0:performance.now(),last:performance.now(),dur:1};kick()};
  const flyTo=(b,dur=650)=>{if(!v)return;anim={kind:'fly',a:{...v},b:clamp(b),t0:performance.now(),dur};kick()};
  btn('Zoom in','M8 3.5v9M3.5 8h9',()=>zoomAt(Wd/2,Hd/2,1.6));
  btn('Zoom out','M3.5 8h9',()=>zoomAt(Wd/2,Hd/2,1/1.6));
  btn('Recentre','M8 1.8v2.4M8 11.8v2.4M1.8 8h2.4M11.8 8h2.4M8 4.6a3.4 3.4 0 1 0 0 6.8a3.4 3.4 0 1 0 0-6.8',()=>{dismissHint();flyTo(MV.fit)});

  // Drawing
  const NS='http://www.w3.org/2000/svg';
  const pool=(g,tag)=>{let i=0;return{get(cls){let e=g.childNodes[i];if(!e){e=document.createElementNS(NS,tag);g.appendChild(e)}i++;if(cls!=null&&e.getAttribute('class')!==cls)e.setAttribute('class',cls);return e},end(){while(g.childNodes.length>i)g.lastChild.remove()}}};
  const STEPS=[.25,.5,1,2,5,10];
  const dg=a=>String(+Math.abs(a).toFixed(2))+'°',fmtLat=a=>dg(a)+(a>=0?'N':'S'),fmtLon=o=>dg(o)+(o<0?'W':'E');
  function draw(){
    const s=v.s;gGeo.setAttribute('transform',`matrix(${s},0,0,${s},${v.tx},${v.ty})`);
    // Adaptive grid: major lines every `maj` degrees (about 90 px or more apart), minor every fifth.
    const pxPerDeg=s;let maj=STEPS.find(d=>d*pxPerDeg>=90)||10;const mnr=maj/5;
    const lonA=lo0+(-v.tx/s)/K,lonB=lo0+((Wd-v.tx)/s)/K,latA=la1-(-v.ty/s),latB=la1-((Hd-v.ty)/s);
    const gp=pool(gGrid,'line'),tp=pool(gTicks,'text');
    for(let i=Math.ceil(lonA/mnr);i<=Math.floor(lonB/mnr);i++){const lo=i*mnr,X=Math.round(wx(lo)*s+v.tx)+.5,M=i%5===0;
      const l=gp.get(M?'gl M':'gl');l.setAttribute('x1',X);l.setAttribute('x2',X);l.setAttribute('y1',0);l.setAttribute('y2',Hd);
      if(M&&X>40&&X<Wd-64){const t=tp.get('gt');t.setAttribute('x',X+4);t.setAttribute('y',46);t.setAttribute('text-anchor','start');t.textContent=fmtLon(lo)}}
    for(let i=Math.floor(latA/mnr);i>=Math.ceil(latB/mnr);i--){const la=i*mnr,Y=Math.round(wy(la)*s+v.ty)+.5,M=i%5===0;
      const l=gp.get(M?'gl M':'gl');l.setAttribute('x1',0);l.setAttribute('x2',Wd);l.setAttribute('y1',Y);l.setAttribute('y2',Y);
      if(M&&Y>64&&Y<Hd-56){const t=tp.get('gt');t.setAttribute('x',30);t.setAttribute('y',Y-4);t.setAttribute('text-anchor','start');t.textContent=fmtLat(la)}}
    gp.end();tp.end();
    // Markers in screen space
    const pts={};marks.forEach(m=>{const x=m.X*s+v.tx,y=m.Y*s+v.ty;pts[m.s.id]=[x,y];
      const vis=x>-30&&x<Wd+30&&y>-30&&y<Hd+30;m.g.style.display=vis?'':'none';if(vis)m.g.setAttribute('transform',`translate(${x.toFixed(1)},${y.toFixed(1)})`)});
    // Labels: greedy placement. The chosen city first, then other Ontario cities, then upwind
    // stations once zoomed in far enough. Labels that would collide are hidden (hover still names them).
    const z=s/MV.fit.s,boxes=[];const dots=marks.filter(m=>m.tgt||z>1.6).map(m=>pts[m.s.id]);
    // Keep labels off the HUD: coordinates (top left), controls (top right), scale and zoom readouts.
    const hud=[[0,0,250,34],[Wd-62,0,Wd,130],[0,Hd-50,170,Hd],[Wd-80,Hd-40,Wd,Hd]];
    const ov=(b,o)=>b.x0<o[2]&&b.x1>o[0]&&b.y0<o[3]&&b.y1>o[1];
    const hits=b=>boxes.some(o=>b.x0<o.x1&&b.x1>o.x0&&b.y0<o.y1&&b.y1>o.y0)||hud.some(o=>ov(b,o))||b.x0<8||b.x1>Wd-8||b.y0<8||b.y1>Hd-8;
    const dotHit=(b,self)=>dots.some(d=>d!==self&&d[0]>b.x0-10&&d[0]<b.x1+10&&d[1]>b.y0-8&&d[1]<b.y1+8);
    labs.forEach(L=>{const show=L.tgt||z>1.6;const p=pts[L.s.id];
      if(!show||!p){L.t.style.display='none';return}
      const [cx,cy]=p,w=L.w,h=L.tgt?13:11;
      const cands=[prefer[L.s.label],[11,4],[-11,4,'end'],[0,-13,'middle'],[0,22,'middle'],[16,20],[-16,20,'end'],[16,-11],[-16,-11,'end']].filter(Boolean);
      const bx=o=>{const a=o[2]||'start',x0=a==='start'?cx+o[0]:a==='end'?cx+o[0]-w:cx+o[0]-w/2;return{x0,x1:x0+w,y0:cy+o[1]-h+2,y1:cy+o[1]+3}};
      const inb=b=>b.x0>=8&&b.x1<=Wd-8&&b.y0>=8&&b.y1<=Hd-8;
      let pick=cands.find(o=>{const b=bx(o);return!hits(b)&&!dotHit(b,p)});if(!pick&&L.isF)pick=cands.find(o=>inb(bx(o)))||cands[0];
      if(!pick){L.t.style.display='none';return}
      boxes.push(bx(pick));L.t.style.display='';L.t.setAttribute('x',(cx+pick[0]).toFixed(1));L.t.setAttribute('y',(cy+pick[1]).toFixed(1));L.t.setAttribute('text-anchor',pick[2]||'start')});
    // HUD readouts
    zl.textContent=z.toFixed(1)+'x';
    const kmPerPx=111.32/s;const target=kmPerPx*110;const mag=Math.pow(10,Math.floor(Math.log10(target)));const nice1=[1,2,5,10].map(m=>m*mag).filter(q=>q<=target).pop()||mag;
    sclB.style.width=Math.round(nice1/kmPerPx)+'px';sclT.textContent=nice1+' km';
    if(hoverPt){const [a,b]=toWorld(hoverPt[0],hoverPt[1]);const la=la1-b,lo=lo0+a/K;cLat.textContent=Math.abs(la).toFixed(2)+'°'+(la>=0?'N':'S');cLon.textContent=Math.abs(lo).toFixed(2)+'°'+(lo<0?'W':'E')}
  }

  // Input
  const local=e=>{const r=box.getBoundingClientRect();return[e.clientX-r.left,e.clientY-r.top]};
  const ptrs=new Map();let pinch=null,moved=0,hist=[],hovM=null;
  const nearest=p=>{let best=null,bd=1e9;marks.forEach(m=>{if(m.g.style.display==='none')return;const d=Math.hypot(m.X*v.s+v.tx-p[0],m.Y*v.s+v.ty-p[1]);if(d<=m.hr&&d<bd){bd=d;best=m}});return best};
  const setHov=(m,e)=>{if(hovM&&hovM!==m)hovM.g.classList.remove('hov');hovM=m;if(m){m.g.classList.add('hov');m.g.dispatchEvent(new PointerEvent('pointermove',{clientX:e.clientX,clientY:e.clientY}))}else hideTip()};
  box.addEventListener('pointerdown',e=>{if(!v||(e.button!==0&&e.pointerType==='mouse'))return;box.focus({preventScroll:true});
    ptrs.set(e.pointerId,local(e));try{box.setPointerCapture(e.pointerId)}catch(_){}
    if(anim&&anim.kind!=='fly')anim=null;
    if(ptrs.size===1){drag={start:local(e),last:local(e),target:(e.target.closest&&e.target.closest('.mv-ctl'))?null:((nearest(local(e))||{}).g||null)};moved=0;hist=[[performance.now(),...local(e)]];vel=[0,0]}
    else if(ptrs.size===2){const [a,b]=[...ptrs.values()];pinch={d:Math.hypot(a[0]-b[0],a[1]-b[1]),s:v.s,w:toWorld((a[0]+b[0])/2,(a[1]+b[1])/2)};drag=null}});
  box.addEventListener('pointermove',e=>{const p=local(e);hoverPt=p;if(v&&!drag&&!pinch&&e.pointerType==='mouse'){const ctl=e.target.closest&&e.target.closest('.mv-ctl');setHov(ctl?null:nearest(p),e)}else if(drag&&moved>4&&hovM)setHov(null,e);
    if(ptrs.has(e.pointerId))ptrs.set(e.pointerId,p);
    if(pinch&&ptrs.size===2){const [a,b]=[...ptrs.values()];const d=Math.hypot(a[0]-b[0],a[1]-b[1]),m=[(a[0]+b[0])/2,(a[1]+b[1])/2];
      const s=Math.max(minS(),Math.min(maxS(),pinch.s*d/pinch.d));v=clamp({s,tx:m[0]-pinch.w[0]*s,ty:m[1]-pinch.w[1]*s});dismissHint();kick();return}
    if(drag){const dx=p[0]-drag.last[0],dy=p[1]-drag.last[1];moved+=Math.abs(dx)+Math.abs(dy);drag.last=p;
      if(moved>4){if(!box.classList.contains('drag')){box.classList.add('drag');hideTip();dismissHint()}v=clamp({s:v.s,tx:v.tx+dx,ty:v.ty+dy});
        const now=performance.now();hist.push([now,...p]);while(hist.length>2&&now-hist[0][0]>90)hist.shift()}}
    kick()});
  const end=e=>{if(!ptrs.has(e.pointerId))return;ptrs.delete(e.pointerId);
    if(pinch){if(ptrs.size<2)pinch=null;if(ptrs.size===1){const q=[...ptrs.values()][0];drag={start:q,last:q,target:null};moved=99;hist=[[performance.now(),...q]]}return}
    if(!drag)return;box.classList.remove('drag');
    if(moved<=4){const t=drag.target;if(t&&e.pointerType!=='mouse'){const i=fIdx(t.dataset.id);if(i<0||i===cur){drag=null;t.dispatchEvent(new PointerEvent('pointermove',{clientX:e.clientX,clientY:e.clientY}));return}}else if(!t&&e.pointerType!=='mouse')hideTip();
      if(t){const i=fIdx(t.dataset.id);if(i>=0&&i!==cur){const b=document.getElementById('cities').children[i];if(b){
      // Switching city re-renders the page; keep the map where it is on screen so nothing jumps.
      hideTip();const top=box.getBoundingClientRect().top;b.click();
      const nb=document.querySelector('#region .mv');if(nb){const d=nb.getBoundingClientRect().top-top;if(Math.abs(d)>.5)scrollBy({top:d,left:0,behavior:'instant'})}}}}}
    else if(hist.length>1){const a=hist[0],b=hist[hist.length-1],dt=b[0]-a[0];if(dt>0&&performance.now()-b[0]<60){vel=[(b[1]-a[1])/dt,(b[2]-a[2])/dt];const sp=Math.hypot(...vel);if(sp>3){vel=vel.map(q=>q*3/sp)}if(sp>.15){anim={kind:'coast',last:performance.now(),t0:performance.now(),dur:1};kick()}}}
    drag=null};
  box.addEventListener('pointerup',end);box.addEventListener('pointercancel',end);
  box.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse')setHov(null,e);hoverPt=null;cLat.textContent='--';cLon.textContent='--'});
  box.addEventListener('wheel',e=>{if(!v)return;const dy=e.deltaMode===1?e.deltaY*16:e.deltaMode===2?e.deltaY*Hd:e.deltaY;const bs=anim&&anim.kind==='zoom'?anim.s:v.s;
    if(!e.ctrlKey&&((dy>0&&bs<=minS()*1.001)||(dy<0&&bs>=maxS()*.999))){setHov(null,e);return}e.preventDefault();const p=local(e);
    zoomAt(p[0],p[1],Math.exp(-Math.max(-300,Math.min(300,dy))*(e.ctrlKey?.01:.0022)))},{passive:false});
  box.addEventListener('dblclick',e=>{if(!v)return;if(e.target.closest&&e.target.closest('.mv-ctl'))return;const p=local(e);zoomAt(p[0],p[1],e.shiftKey?1/2:2)});
  box.addEventListener('keydown',e=>{if(!v)return;const k=e.key,d=60;let h=true;
    if(k==='+'||k==='=')zoomAt(Wd/2,Hd/2,1.5);else if(k==='-'||k==='_')zoomAt(Wd/2,Hd/2,1/1.5);
    else if(k==='0')flyTo(MV.fit);
    else if(k.startsWith('Arrow')){const dx=k==='ArrowLeft'?d:k==='ArrowRight'?-d:0,dy=k==='ArrowUp'?d:k==='ArrowDown'?-d:0;flyTo({s:v.s,tx:v.tx+dx,ty:v.ty+dy},260)}
    else h=false;if(h){e.preventDefault();dismissHint()}});

  // Size: wait until the element is in the page, then fit or restore the saved view.
  const layout=()=>{if(!box.isConnected&&Wd){ro.disconnect();return}const r=box.getBoundingClientRect();if(r.width<120||r.height<120)return;const ow=Wd,oh=Hd;Wd=r.width;Hd=r.height;svg.setAttribute('viewBox',`0 0 ${Wd} ${Hd}`);
    // Views are carried across resizes and re-renders as zoom relative to the fit plus the world point
    // at the centre, so they survive any change of size without drift.
    const rel=q=>({z:q.s/MV.fit.s,c:[(ow/2-q.tx)/q.s,(oh/2-q.ty)/q.s]});
    const abs=r=>{const s=r.z*MV.fit.s;return clamp({s,tx:Wd/2-r.c[0]*s,ty:Hd/2-r.c[1]*s})};
    if(v&&ow){const r=rel(v),rb=anim&&anim.kind==='fly'?rel(anim.b):null;MV.fit=fitView();v=abs(r);if(rb){anim.a={...v};anim.b=abs(rb)}}
    else{MV.fit=fitView();
      if(MV.rel){v=abs(MV.rel)}
      else{v={...MV.fit,s:MV.fit.s*.9,tx:MV.fit.tx+WW*MV.fit.s*.05,ty:MV.fit.ty+WH*MV.fit.s*.05};flyTo(MV.fit,900)}
      // Bring the chosen city into view if it is off screen.
      const fm=marks.find(m=>m.isF);if(fm&&!anim){const x=fm.X*v.s+v.tx,y=fm.Y*v.s+v.ty;if(x<40||x>Wd-40||y<40||y>Hd-40)flyTo({s:v.s,tx:Wd/2-fm.X*v.s,ty:Hd/2-fm.Y*v.s})}}
    draw();save();if(MV.shown){box.classList.add('ready','now')}else{MV.shown=true;requestAnimationFrame(()=>box.classList.add('ready'))}};
  const ro=new ResizeObserver(()=>layout());ro.observe(box);
  return box;
}
"""


def inject(template):
    """Insert the map's CSS and JS into the dashboard template."""
    return (template.replace("</style>", MAP_CSS + "</style>", 1)
                    .replace("__MAP_JS__", MAP_JS.replace("__GEO__", _geo_literal())))


def _geo_literal():
    import json
    return json.dumps(OUTLINES_JSON).replace("</", "<\\/")
