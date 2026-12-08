"""Render the weather web as one self-contained, offline HTML page.

Canvas drawing of the precomputed layout from weather_graph.py: pan, zoom, hover,
click for details (every edge's stored data), filters by event type and year, search,
and "trace chain" to light up everything upstream of an event.
"""

import json
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AWF weather web</title>
<style>
:root{--bg:#07080c;--card:#14161d;--line:rgba(255,255,255,.08);--text:#f5f5f7;--sub:rgba(235,235,245,.62)}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--text);font:14px/1.45 -apple-system,"Segoe UI",system-ui,sans-serif;overflow:hidden}
canvas{display:block;width:100vw;height:100vh;cursor:grab}canvas.drag{cursor:grabbing}
.bar{position:fixed;top:14px;left:14px;right:14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;pointer-events:none}
.bar>*{pointer-events:auto}
.title{font-weight:700;font-size:16px;margin-right:6px}
.chip{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:6px 12px;display:flex;gap:6px;align-items:center;cursor:pointer;user-select:none;font-size:13px}
.chip[aria-pressed=false]{opacity:.38}.dot{width:10px;height:10px;border-radius:50%}
input[type=search],input[type=range]{background:var(--card);border:1px solid var(--line);color:var(--text);border-radius:999px;padding:6px 12px;font:inherit}
#panel{position:fixed;top:64px;right:14px;bottom:14px;width:380px;max-width:calc(100vw - 28px);background:rgba(20,22,29,.96);border:1px solid var(--line);border-radius:18px;padding:18px;overflow:auto;display:none}
#panel h2{margin:0 0 4px;font-size:18px}#panel .sub{color:var(--sub);font-size:13px}
.edge{border-top:1px solid var(--line);padding:10px 0;font-size:13px}.edge b{font-weight:600}
.btn{background:#0A84FF;color:#fff;border:0;border-radius:999px;padding:7px 14px;font:inherit;cursor:pointer;margin:10px 6px 0 0}
.btn.ghost{background:transparent;border:1px solid var(--line);color:var(--text)}
#tip{position:fixed;pointer-events:none;background:rgba(20,22,29,.96);border:1px solid var(--line);border-radius:10px;padding:6px 10px;font-size:12px;display:none;max-width:280px}
.note{position:fixed;left:14px;bottom:14px;color:var(--sub);font-size:12px;max-width:560px}
svg.spark{display:block;margin-top:4px}
table{border-collapse:collapse;width:100%;font-size:12px;margin-top:6px}td,th{padding:3px 4px;border-bottom:1px solid var(--line);text-align:left}
</style></head><body>
<canvas id="c"></canvas>
<div class="bar" id="bar"><span class="title">AWF weather web</span></div>
<div id="panel"></div><div id="tip"></div>
<div class="note" id="note"></div>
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
const cv=document.getElementById('c'),ctx=cv.getContext('2d');let W,H,dpr;
function size(){dpr=devicePixelRatio||1;W=innerWidth;H=innerHeight;cv.width=W*dpr;cv.height=H*dpr;draw()}
let scale=Math.min(innerWidth,innerHeight)*.45,ox=innerWidth/2,oy=innerHeight/2;
const show={heat:true,cold:true,heavy_precip:true,swing:true,model_miss:true,reported:true};let yearMin=2000,sel=null,hi=null,query='';
const visible=n=>n.type==='driver'||(n.type==='reported'?show.reported&&n.year>=yearMin:show[n.kind]&&n.year>=yearMin);
const sx=n=>ox+n.x*scale,sy=n=>oy+n.y*scale;
function draw(){
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
  ctx.lineWidth=.6;
  for(const e of E){if(!visible(e.s)||!visible(e.t))continue;const lit=hi&&hi.edges.has(e);if(hi&&!lit)continue;
    ctx.strokeStyle=lit?'rgba(255,255,255,.55)':(e.relation==='followed_by'?'rgba(255,255,255,.035)':'rgba(255,255,255,.06)');
    ctx.beginPath();ctx.moveTo(sx(e.s),sy(e.s));ctx.lineTo(sx(e.t),sy(e.t));ctx.stroke()}
  const order=N.filter(n=>n.type!=='driver').concat(N.filter(n=>n.type==='driver'));
  for(const n of order){if(!visible(n))continue;const dim=(hi&&!hi.nodes.has(n))||(query&&!match(n));
    const x=sx(n),y=sy(n),r=n.r*Math.max(.6,Math.min(2.2,scale/400));if(x<-20||y<-20||x>W+20||y>H+20)continue;
    ctx.globalAlpha=dim?.08:1;
    if(n.type==='driver'){ctx.fillStyle=n.from_articles?'#5e5ce6':(n.has_data?'#f5f5f7':'#3a3d48');ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill();ctx.strokeStyle='#07080c';ctx.lineWidth=2;ctx.stroke();
      ctx.font='600 12px system-ui';ctx.lineWidth=4;ctx.strokeStyle='rgba(7,8,12,.85)';ctx.strokeText(n.label,x+r+5,y+4);ctx.fillStyle=n.has_data?'#fff':'rgba(235,235,245,.5)';ctx.fillText(n.label,x+r+5,y+4)}
    else{ctx.fillStyle=n.type==='reported'?COL.reported:COL[n.kind];ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill();if(n.tier==='core'){ctx.strokeStyle='rgba(255,255,255,.35)';ctx.lineWidth=1;ctx.stroke()}}
    if(sel===n){ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.beginPath();ctx.arc(x,y,r+4,0,7);ctx.stroke()}}
  ctx.globalAlpha=1;
}
const match=n=>(n.label||'').toLowerCase().includes(query)||(n.cities||[]).join(' ').toLowerCase().includes(query)||(n.start||'').includes(query);
function pick(mx,my){let best=null,bd=1e9;for(const n of N){if(!visible(n))continue;const d=Math.hypot(sx(n)-mx,sy(n)-my);if(d<Math.max(8,n.r*1.5)&&d<bd){bd=d;best=n}}return best}
let drag=null;
cv.onmousedown=e=>{drag={x:e.clientX,y:e.clientY,ox,oy,moved:false};cv.classList.add('drag')};
addEventListener('mouseup',e=>{if(drag&&!drag.moved){const n=pick(e.clientX,e.clientY);select(n)}drag=null;cv.classList.remove('drag')});
addEventListener('mousemove',e=>{if(drag){const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>3)drag.moved=true;ox=drag.ox+dx;oy=drag.oy+dy;draw();return}
  const n=pick(e.clientX,e.clientY),t=document.getElementById('tip');if(!n){t.style.display='none';return}
  t.style.display='block';t.style.left=(e.clientX+14)+'px';t.style.top=(e.clientY+14)+'px';
  t.textContent=n.type==='driver'?n.label+(n.from_articles?' (cause named in articles)':n.has_data?'':' (no data source yet)'):n.type==='reported'?'Reported: '+n.label+' ('+n.start.slice(0,7)+')':NAME[n.kind]+', '+n.start+(n.days>1?' ('+n.days+' days)':'')+': '+n.cities.slice(0,5).join(', ')+(n.cities.length>5?' +'+(n.cities.length-5):'')});
cv.addEventListener('wheel',e=>{e.preventDefault();const f=Math.exp(-e.deltaY*.0015);ox=e.clientX-(e.clientX-ox)*f;oy=e.clientY-(e.clientY-oy)*f;scale*=f;draw()},{passive:false});
function upstream(n,depth=4){const nodes=new Set([n]),edges=new Set();let fr=[n];for(let d=0;d<depth;d++){const nx=[];for(const m of fr)for(const e of adj[m.i])if(e.t===m&&!edges.has(e)){edges.add(e);if(!nodes.has(e.s)){nodes.add(e.s);nx.push(e.s)}}fr=nx}return{nodes,edges}}
function neighbours(n){const nodes=new Set([n]),edges=new Set();for(const e of adj[n.i]){edges.add(e);nodes.add(e.s);nodes.add(e.t)}return{nodes,edges}}
function spark(vals){const v=vals.map(p=>typeof p[1]==='object'?p[1].amplitude:p[1]).filter(x=>x!=null);if(v.length<2)return el('span');const w=300,h=40,lo=Math.min(0,...v),hi2=Math.max(0,...v);
  const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('class','spark');s.setAttribute('width',w);s.setAttribute('height',h);
  const X=i=>w-i*(w-4)/(v.length-1)-2,Y=x=>h-3-(x-lo)/(hi2-lo||1)*(h-6);
  const z=document.createElementNS(s.namespaceURI,'line');z.setAttribute('x1',0);z.setAttribute('x2',w);z.setAttribute('y1',Y(0));z.setAttribute('y2',Y(0));z.setAttribute('stroke','rgba(255,255,255,.2)');s.appendChild(z);
  const p=document.createElementNS(s.namespaceURI,'polyline');p.setAttribute('points',v.map((x,i)=>X(i)+','+Y(x)).join(' '));p.setAttribute('fill','none');p.setAttribute('stroke','#0A84FF');p.setAttribute('stroke-width',2);s.appendChild(p);return s}
function liftText(L){if(!L||L.lift==null)return 'lift not measurable';return 'lift '+L.lift+(L.ci95?' ['+L.ci95[0]+', '+L.ci95[1]+']'+(L.ci95[0]>1?' (supported)':' (not distinguishable from chance)'):' (preliminary, '+L.years+' years)')}
function select(n){sel=n;const p=document.getElementById('panel');if(!n){p.style.display='none';hi=null;draw();return}
  hi=neighbours(n);p.replaceChildren();p.style.display='block';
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
    box.append(el('b',{text:e.relation==='followed_by'?(e.s===n?'Followed by ':'Came after '):(e.relation==='active_during_model_miss'?'Active during model miss: ':'Driver: ')}),a);
    if(e.relation==='article_claim'){box.firstChild.textContent='Article says: ';box.append(el('div',{cls:'sub',text:'"'+e.claim.quote+'" ('+e.claim.relation+', NOAA '+e.claim.period+')'+(e.data_check?'. Data check: '+e.data_check:'')}));const l=el('a',{href:e.claim.url,text:'source',target:'_blank'});box.append(l)}
    else if(e.index_window&&e.index_window.length&&typeof e.index_window[0][1]==='object'&&e.index_window[0][1].amplitude===undefined){box.append(el('div',{cls:'sub',text:'Criterion met '+e.lag_days+' days before: '+e.index_window.map(v=>v[0]+' '+(v[1].storm||v[1].name||v[1].event||(v[1].heavy_cities?'heavy smoke over '+v[1].heavy_cities.join(', '):'')||(v[1].september_extent_million_km2?'September ice '+v[1].september_extent_million_km2+' million km2':''))).join('; ')+'. '+liftText(e.driver_event_type_lift)}))}
    else if(e.relation==='followed_by')box.append(el('div',{cls:'sub',text:e.gap_days+' day gap, shared: '+e.shared_cities.join(', ')}));
    else{box.append(el('div',{cls:'sub',text:'Criterion met '+e.lag_days+' days before. '+liftText(e.driver_event_type_lift)}),spark(e.index_window))}
    p.appendChild(box)}
  draw()}
// Controls
const bar=document.getElementById('bar');
Object.keys(COL).forEach(k=>{const c=el('div',{cls:'chip','aria-pressed':'true'});const d=el('span',{cls:'dot'});d.style.background=COL[k];c.append(d,NAME[k]);c.onclick=()=>{show[k]=!show[k];c.setAttribute('aria-pressed',show[k]);draw()};bar.appendChild(c)});
const yr=el('input',{type:'range',min:2000,max:2026,value:2000,'aria-label':'From year'});const yl=el('span',{cls:'chip',text:'from 2000'});yr.oninput=()=>{yearMin=+yr.value;yl.textContent='from '+yearMin;draw()};bar.append(yr,yl);
const q=el('input',{type:'search',placeholder:'Search city, date or driver'});q.oninput=()=>{query=q.value.trim().toLowerCase();draw()};bar.appendChild(q);
document.getElementById('note').textContent=G.nodes.length+' nodes, '+G.edges.length+' links. Links are co-occurrences in measured data, not proof of cause; each driver\'s lift says whether that kind of link beats chance. White circles are global drivers with data, purple ones are causes named in NOAA articles, grey ones still have no data source. Built '+G.generated+'.';
addEventListener('resize',size);size();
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
