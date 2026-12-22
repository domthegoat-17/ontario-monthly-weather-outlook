"""Render the weather web as one self-contained, offline HTML page.

A research snapshot from research/weather_graph.py, kept apart from the forecast. The page
opens with a short explanation and a few stories picked from the measured statistics, then
a searchable list of every event and pattern. The full web of dots is drawn only on request.

Stories are chosen by rule, never by hand: the strongest links whose 95% range excludes
chance, the strongest one in the other direction, and El Nino, the pattern most people ask
about, even when the data shows no clear link.
"""

import json
from pathlib import Path

from .common import page

CSS = r"""
.stamp{border-left:4px solid var(--accent);padding:2px 0 2px 16px;margin-top:24px}
.stories{list-style:none;margin:24px 0 0;padding:0}
.story{width:100%;display:flex;align-items:center;justify-content:space-between;gap:20px;min-height:72px;padding:14px 0;border:0;background:none;text-align:left;cursor:pointer;font-size:19px;font-weight:600;line-height:1.3}
.stories>li{border-top:1px solid var(--line)}.story:hover{color:var(--accent)}
.story::after{content:"";flex:none;width:10px;height:10px;margin-right:4px;border:solid currentColor;border-width:0 2px 2px 0;transform:translateY(-3px) rotate(45deg)}
.story[aria-expanded=true]::after{transform:translateY(3px) rotate(225deg)}
.tale{padding:0 0 32px}.tale>p:first-child{margin-top:0}
.pair{margin-top:22px;max-width:680px}.pair div{display:grid;grid-template-columns:170px 1fr 60px;gap:4px 20px;align-items:center;margin-bottom:12px}.pair b{text-align:right}
.pair .t{height:16px}.pair .t i{display:block;height:16px;border-radius:0 4px 4px 0;background:var(--other);min-width:2px}.pair .t.a i{background:var(--accent)}
.finds{display:flex;flex-wrap:wrap;gap:16px 24px;align-items:end;margin-top:20px}.finds>:first-child{flex:1 1 280px}.finds input{width:100%}
.results{margin-top:8px}
.results summary small{display:block;font-size:16px;font-weight:400;color:var(--sub)}
.link{border:0;background:none;padding:0;min-height:44px;color:var(--accent);text-decoration:underline;text-underline-offset:3px;cursor:pointer;text-align:left}
.plain{list-style:none;margin:8px 0 0;padding:0}
.sky{position:relative;margin-top:20px;border:1px solid var(--line);border-radius:8px;background:var(--surface);overflow:hidden}
.sky canvas{display:block;width:100%;height:min(70vh,560px);cursor:pointer}
.tools{display:flex;flex-wrap:wrap;gap:12px;margin-top:16px}
@media (max-width:760px){.pair div{grid-template-columns:1fr auto}.pair .t{grid-column:1/-1;grid-row:2}}
"""

BODY = r"""<main id="main" class="wrap">
<section aria-labelledby="h"><h1 id="h">What comes before unusual weather?</h1>
<p class="lead">Ontario’s odd weather sometimes follows shifts far away, such as winds around the Arctic. This page looks for those links in past data.</p>
<div class="stamp" id="stamp"></div></section>
<section aria-labelledby="hs"><h2 id="hs">Start with a story</h2><p class="sub">Tap one to see the numbers behind it.</p><ol class="stories" id="stories"></ol><p class="sub" id="caveat" style="margin-top:24px"></p></section>
<section aria-labelledby="hl"><h2 id="hl">Look up an event</h2><p id="howmany"></p>
<div class="finds"><div><label for="q">Search by city, year or pattern</label><input type="search" id="q" autocomplete="off"></div><div><label for="kind">Type</label><select id="kind"></select></div></div>
<p class="sub" id="found" role="status" style="margin-top:16px"></p><div class="results" id="results"></div><p><button type="button" class="btn hide" id="next">Show more</button></p></section>
<section aria-labelledby="hw"><h2 id="hw">The full web</h2><p>Every dot is one event. Triangles are the far-away patterns, and dots sit near the patterns and events they link to.</p>
<p><button type="button" class="btn" id="openweb" aria-expanded="false" aria-controls="web">Show the full web</button></p><div id="web" class="hide"></div></section>
</main>
<footer><div class="wrap" id="foot"></div></footer>"""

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
$('stamp').append(el('b',{text:'Research snapshot, built '+built+'.'}),' It is not updated daily, and it does not affect the forecast.');

// Stories, by rule. See the note at the top of this file.
const measured=STATS.filter(s=>ok(s.lift)&&s.ci95&&byId[s.driver]&&KIND[s.event_kind]),up=measured.filter(s=>s.ci95[0]>1).sort((a,b)=>b.lift-a.lift).slice(0,3),down=measured.filter(s=>s.ci95[1]<1).sort((a,b)=>a.lift-b.lift).slice(0,1),nino=measured.filter(s=>s.driver==='enso_el_nino'&&!clear(s)).slice(0,1);
const times=s=>num(s.lift)+' times as common';
function headline(s){const d=byId[s.driver],k=KIND[s.event_kind][1];return!clear(s)?cap(dname(d))+' and '+k+': no clear link':s.lift>1?'After '+dname(d)+', '+k+' were '+times(s):'After '+dname(d)+', '+k+' were less common'}
function tale(box,s){const d=byId[s.driver],k=KIND[s.event_kind][1],m=Math.max(s.event_rate_primed,s.event_rate_not_primed)||1,row=(t,v,a)=>{const i=el('i');i.style.width=v/m*100+'%';return el('div',{},el('span',{text:t}),el('span',{cls:'t'+(a?' a':''),'aria-hidden':'true'},i),el('b',{text:share(v)}))};
  box.append(el('p',{text:dwhy(d)}),el('div',{cls:'pair'},row('Days following it',s.event_rate_primed,true),row('Other days',s.event_rate_not_primed)),
    el('p',{text:'The bars show how often '+k+' came '+soon(d.window)+', compared with other days in the same season ('+months(d.months)+'), over '+count(s.years,'year')+'.'}),
    el('p',{text:clear(s)?'The likely range is '+num(s.ci95[0],2)+' to '+num(s.ci95[1],2)+' times as common, so chance alone is an unlikely explanation. It still does not prove that one causes the other.':'The likely range is '+num(s.ci95[0],2)+' to '+num(s.ci95[1],2)+' times as common. That includes 1, no difference, so this data shows no clear link.'}));
  const ex=d.links.filter(e=>e.rel===0&&e.b.kind===s.event_kind).map(e=>e.b).filter(n=>n.tier==='core').sort((a,b)=>b.severity-a.severity).slice(0,3);
  if(ex.length)box.append(el('h3',{text:'Biggest examples',style:'margin-top:24px'}),el('ul',{cls:'plain'},ex.map(n=>el('li',{},go(n)))))}
[...up,...down,...nino].forEach((s,i)=>{const b=el('button',{type:'button',cls:'story','aria-expanded':'false','aria-controls':'tale'+i,text:headline(s)}),x=el('div',{id:'tale'+i,cls:'tale hide'});
  b.onclick=()=>{const o=b.getAttribute('aria-expanded')!=='true';if(!x.children.length)tale(x,s);x.classList.toggle('hide',!o);b.setAttribute('aria-expanded',String(o))};$('stories').append(el('li',{},b,x))});
if(!$('stories').children.length)$('stories').replaceWith(el('p',{text:'This snapshot holds no measured links to show.'}));
$('caveat').textContent=measured.length?'The research measured '+count(measured.length,'link')+' this way, and '+measured.filter(clear).length+' stood out. When this many are tested, one or two can stand out by luck.':'';

// Searchable list: the full content of the web, in words.
const plain=s=>String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
N.forEach(n=>n.find=plain(n.type==='driver'?[dname(n),n.label,'pattern'].join(' '):[ename(n),n.start,n.label||'',(n.cities||[]).join(' '),at(n.start).toLocaleDateString('en-CA',{month:'long',year:'numeric'})].join(' ')));
const ALL=[...DRV,...EV.slice().sort((a,b)=>(b.tier==='core')-(a.tier==='core')||(a.start<b.start?1:-1))];let hits=[],shown=0;const STEP=10;
const have=[...new Set(EV.map(kindOf))];[['','Everything'],['driver','Far-away patterns'],...have.map(k=>[k,KIND[k][0]])].forEach(([v,t])=>$('kind').append(el('option',{value:v,text:t})));
$('howmany').textContent=count(EV.length,'event')+(EV.length?' since '+EV.map(n=>n.start.slice(0,4)).sort()[0]:'')+' and '+count(DRV.length,'far-away pattern')+' are in this snapshot.';
function go(n,text){const b=el('button',{type:'button',cls:'link',text:text||(n.type==='driver'?cap(dname(n)):ename(n))});b.onclick=()=>openItem(n);return b}
function openItem(n){$('q').value=n.type==='driver'?dname(n):n.start;$('kind').value=n.type==='driver'?'driver':kindOf(n);search();let i=hits.indexOf(n);if(i<0){hits.unshift(n);i=0}else{hits.splice(i,1);hits.unshift(n)}$('results').replaceChildren();shown=0;page_();const d=$('results').firstChild;d.open=true;d.firstChild.focus({preventScroll:true});$('hl').scrollIntoView()}
function search(){const w=plain($('q').value).split(/\s+/).filter(Boolean),k=$('kind').value;hits=(w.length?ALL:[...ALL.slice(DRV.length),...DRV]).filter(n=>(!k||(k==='driver'?n.type==='driver':kindOf(n)===k))&&w.every(x=>n.find.includes(x)));$('results').replaceChildren();shown=0;page_();
  $('found').textContent=hits.length?count(hits.length,'result')+'.'+(k==='driver'?'':' Widespread events come before local ones, newest first.'):'Nothing matches. Try a city, a year such as '+(EV[0]?EV[0].start.slice(0,4):'2020')+', or a month.'}
function page_(){const from=shown;hits.slice(shown,shown+STEP).forEach(n=>$('results').append(item(n)));shown=Math.min(hits.length,shown+STEP);$('next').classList.toggle('hide',shown>=hits.length);return from}
$('next').onclick=()=>{const f=page_(),d=$('results').children[f];if(d)d.firstChild.focus()};let tm;$('q').oninput=()=>{clearTimeout(tm);tm=setTimeout(search,120)};$('kind').onchange=search;
const few=a=>a.length>4?a.slice(0,4).join(', ')+' and '+(a.length-4)+' more':list(a);
function item(n){const box=el('div',{cls:'inside'}),drv=n.type==='driver',d=el('details',{},el('summary',{},el('span',{},drv?cap(dname(n)):ename(n),el('small',{text:drv?'Far-away pattern':few(n.cities||n.regions||[])}))),box);
  d.addEventListener('toggle',()=>{if(!d.open||box.children.length)return;drv?driver(box,n):event_(box,n)});return d}
function driver(x,n){x.append(el('p',{text:dwhy(n)}),el('p',{cls:'sub',text:'Scientific name: '+n.label+'. Season checked: '+months(n.months)+'.'+(n.has_data?'':' No data source yet, so it has no links.')}));
  const st=STATS.filter(s=>s.driver===n.id&&ok(s.lift)&&KIND[s.event_kind]);if(st.length)x.append(tableOf('How often each kind of event followed',['Event','Days following it','Other days','Verdict'],st.map(s=>[KIND[s.event_kind][0],share(s.event_rate_primed),share(s.event_rate_not_primed),clear(s)?(s.lift>1?'more common':'less common'):s.ci95?'no clear link':'too few years'])));
  const ev=n.links.map(e=>e.a===n?e.b:e.a).filter(m=>m.type!=='driver').sort((a,b)=>(b.severity||0)-(a.severity||0));if(ev.length)x.append(el('p',{text:count(ev.length,'linked event')+'. The biggest:'}),el('ul',{cls:'plain'},ev.slice(0,5).map(m=>el('li',{},go(m)))))}
function event_(x,n){if(n.type==='reported'){x.append(el('p',{text:'Reported in a NOAA discussion. Regions: '+list(n.regions||[])+'.'}));return}
  x.append(el('p',{text:(n.tier==='core'?'A widespread event':'A smaller or more local event')+' in '+list(n.cities)+'.'}));
  const P=Object.entries(n.peak||{});if(P.length)x.append(tableOf('Readings on the most unusual day',['City','High °C','Rain or snow, mm',...(P.some(r=>ok(r[1][3]))?['Models missed by °C']:[])],P.map(([c,r])=>[c,num(r[0]),num(r[2]),...(P.some(q=>ok(q[1][3]))?[num(r[3])]:[])])));
  const D=n.links.filter(e=>e.rel!==1),B=n.links.filter(e=>e.rel===1);
  if(D.length)x.append(el('h3',{text:'Patterns before or during it',style:'margin-top:24px'}),el('ul',{cls:'plain'},D.map(e=>el('li',{},go(e.a),ok(e.gap)&&e.gap>0?', '+count(e.gap,'day')+' earlier':', at the same time'))));
  if(B.length)x.append(el('h3',{text:'Events just before or after',style:'margin-top:24px'}),el('ul',{cls:'plain'},B.map(e=>el('li',{},go(e.a===n?e.b:e.a),e.a===n?', after':', before'))));
  if(n.links.length)x.append(el('p',{cls:'sub',text:'These happened close together. That does not show that one caused the other.'}))}
search();

// The full web: drawn only when asked for. The list above holds the same content in words.
$('openweb').onclick=()=>{const w=$('web'),o=w.classList.contains('hide');w.classList.toggle('hide',!o);$('openweb').setAttribute('aria-expanded',String(o));$('openweb').textContent=o?'Hide the full web':'Show the full web';if(o&&!w.children.length)web(w)};
function web(host){const cv=el('canvas',{role:'img','aria-label':'Web of '+N.length+' dots. The same content is in the searchable list above.'}),say=el('p',{cls:'readout','aria-live':'polite',text:'Tap a triangle or a dot to see what it is.',style:'margin-top:16px'}),tools=el('div',{cls:'tools'}),sky=el('div',{cls:'sky'},cv);host.append(sky,tools,say);
  const ctx=cv.getContext('2d'),R=N.reduce((m,n)=>Math.max(m,Math.abs(n.x),Math.abs(n.y)),0)||1;let W=0,H=0,z=1,cx=0,cy=0,sel=null;const k=()=>Math.min(W-30,H-30)/(2*R)*z,X=n=>W/2+(n.x-cx)*k(),Y=n=>H/2+(n.y-cy)*k();
  const draw=()=>{const c=getComputedStyle(document.documentElement),C=v=>c.getPropertyValue(v).trim(),dp=devicePixelRatio||1;W=cv.clientWidth;H=cv.clientHeight;if(!W)return;cv.width=W*dp;cv.height=H*dp;ctx.setTransform(dp,0,0,dp,0,0);
    const near=new Set(sel?[sel,...sel.links.map(e=>e.a===sel?e.b:e.a)]:[]);ctx.strokeStyle=C('--accent');ctx.lineWidth=1;ctx.globalAlpha=.45;if(sel){ctx.beginPath();sel.links.forEach(e=>{ctx.moveTo(X(e.a),Y(e.a));ctx.lineTo(X(e.b),Y(e.b))});ctx.stroke()}
    EV.forEach(n=>{ctx.globalAlpha=sel&&!near.has(n)?.25:.8;ctx.fillStyle=near.has(n)?C('--accent'):C('--other');ctx.beginPath();ctx.arc(X(n),Y(n),(n.tier==='core'?3.2:2)*Math.min(2,Math.sqrt(z))+(n===sel?4:0),0,7);ctx.fill()});ctx.globalAlpha=1;
    ctx.font='600 14px '+getComputedStyle(document.body).fontFamily;ctx.textAlign='center';const used=DRV.map(n=>[X(n)-9,Y(n)-9,X(n)+9,Y(n)+8,n]);
    DRV.slice().sort((a,b)=>(b===sel)-(a===sel)||b.links.length-a.links.length).forEach(n=>{const x=X(n),y=Y(n),r=8;ctx.fillStyle=n===sel?C('--accent'):C('--ink');ctx.beginPath();ctx.moveTo(x,y-r);ctx.lineTo(x+r,y+r*.8);ctx.lineTo(x-r,y+r*.8);ctx.fill();
      const t=cap(dname(n)),w=ctx.measureText(t).width/2+4,b=[x-w,y-30,x+w,y-10];if(b[0]<2||b[2]>W-2||b[1]<2||used.some(u=>u[4]!==n&&b[0]<u[2]&&b[2]>u[0]&&b[1]<u[3]&&b[3]>u[1]))return;used.push(b);ctx.lineWidth=5;ctx.lineJoin='round';ctx.strokeStyle=C('--surface');ctx.strokeText(t,x,y-14);ctx.fillStyle=C('--ink');ctx.fillText(t,x,y-14)})};
  const pick=n=>{sel=n;say.replaceChildren(el('b',{text:(n.type==='driver'?cap(dname(n)):ename(n))+'. '}),count(n.links.length,'link')+' shown. ',el('br'),go(n,'Open the details in the list'));draw()};
  cv.addEventListener('click',e=>{const r=cv.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;let best=null,d=24;N.forEach(n=>{const q=Math.hypot(X(n)-x,Y(n)-y)-(n.type==='driver'?8:0);if(q<d){d=q;best=n}});if(best)pick(best)});
  const move=(dx,dy)=>{cx=Math.max(-R,Math.min(R,cx+dx*R*.5/z));cy=Math.max(-R,Math.min(R,cy+dy*R*.5/z));draw()};
  [['Zoom in',()=>{if(sel){cx=sel.x;cy=sel.y}z=Math.min(12,z*1.7);draw()}],['Zoom out',()=>{z=Math.max(1,z/1.7);if(z===1)cx=cy=0;draw()}],['Left',()=>move(-1,0)],['Right',()=>move(1,0)],['Up',()=>move(0,-1)],['Down',()=>move(0,1)],['Reset',()=>{z=1;cx=cy=0;sel=null;say.textContent='Tap a triangle or a dot to see what it is.';draw()}]].forEach(([t,f])=>{const b=el('button',{type:'button',cls:'btn',text:t});b.onclick=f;tools.append(b)});
  new ResizeObserver(draw).observe(sky);addEventListener('themechange',draw);draw()}
$('foot').append(el('p',{text:'Data: Environment and Climate Change Canada, NOAA, NSIDC and the Australian Bureau of Meteorology. Links show what happened together, not cause.'}));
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
