"""Regional map for the forecast page: how each station's latest high compared with normal.

Three fixed views replace dragging and zooming, so the map never traps a scrolling finger
and needs no gestures. Tapping picks the nearest station. The station list beside it does
the same from the keyboard, and a table holds every value.

Warmer, colder and near normal differ by shape (up, down, round), not only by shade.
Outlines are Natural Earth, stored in outlines.py.
"""

import json

from .outlines import OUTLINES_JSON

MAP_CSS = r"""
.map{margin-top:16px;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--water);cursor:pointer}
.map svg{display:block;width:100%}
.map .land{fill:var(--land)}.map .lake{fill:var(--water)}
.map .edge{fill:none;stroke:var(--edge);stroke-width:1;opacity:.7}.map .prov{fill:none;stroke:var(--edge);stroke-width:1;opacity:.35}
.map text{paint-order:stroke;stroke:var(--land);stroke-width:4px;stroke-linejoin:round;fill:var(--ink)}
.mapbar{display:flex;flex-wrap:wrap;gap:16px 24px;align-items:end;margin-top:20px}
.keys{display:flex;flex-wrap:wrap;gap:6px 24px;margin:14px 0 0;padding:0;list-style:none}.keys li{display:flex;align-items:center;gap:8px}
"""

MAP_JS = r"""
const GEO=JSON.parse(__GEO__),LINES={};
['land','lakes','coast','nation','prov'].forEach(k=>LINES[k]=(GEO[k]||[]).map(a=>{const o=[];let x=0,y=0;for(let i=0;i<a.length;i+=2){x+=a[i];y+=a[i+1];o.push([x/100,y/100])}return o}));
const WARMER=.5,feel=s=>!ok(s.tmax_anomaly_sd)?'none':s.tmax_anomaly_sd>WARMER?'warm':s.tmax_anomaly_sd<-WARMER?'cold':'near';
const FEEL={warm:'warmer than normal',cold:'colder than normal',near:'near normal',none:'no report compared with normal'};
function marker(kind,r){return kind==='warm'?S('path',{d:`M0,${-r*1.15}L${r*1.1},${r*.8}H${-r*1.1}Z`,fill:'var(--accent)',stroke:'var(--surface)','stroke-width':1.5}):kind==='cold'?S('path',{d:`M0,${r*1.15}L${r*1.1},${-r*.8}H${-r*1.1}Z`,fill:'var(--ink)',stroke:'var(--surface)','stroke-width':1.5}):
  kind==='near'?S('circle',{r:r*.8,fill:'var(--surface)',stroke:'var(--ink)','stroke-width':2}):S('circle',{r:3,fill:'var(--edge)'})}
const VIEWS={south:['Southern Ontario',[-83.6,41.6,-74.2,46.7]],all:['All Ontario',[-95.6,41.6,-74.2,50.6]],wide:['Whole region',null]};
function regionMap(host,stations,o){
  const box=el('div',{cls:'map'});host.append(box);let pts=[],draw;
  box.addEventListener('click',e=>{const r=box.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;let best=null,d=44;pts.forEach(p=>{const q=Math.hypot(p.x-x,p.y-y);if(q<d){d=q;best=p}});if(best)o.on(best.s.id)});
  draw=(view,sel)=>{const W=Math.round(box.clientWidth);if(W<80)return;const st=stations.filter(s=>ok(s.lat)&&ok(s.lon));if(!st.length)return;
    const b=VIEWS[view][1]||[Math.min(...st.map(s=>s.lon))-2,Math.min(...st.map(s=>s.lat))-1.5,Math.max(...st.map(s=>s.lon))+2,Math.max(...st.map(s=>s.lat))+1.5];
    const k=Math.cos((b[1]+b[3])/2*Math.PI/180),want=W*(b[3]-b[1])/((b[2]-b[0])*k),H=Math.round(Math.max(260,Math.min(520,want))),s=Math.min(W/((b[2]-b[0])*k),H/(b[3]-b[1])),cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2;
    const X=lo=>W/2+(lo-cx)*k*s,Y=la=>H/2-(la-cy)*s;const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':o.label});
    const path=(ls,z)=>ls.map(l=>'M'+l.map(([a,c])=>X(a).toFixed(1)+','+Y(c).toFixed(1)).join('L')+(z?'Z':'')).join('');
    svg.append(S('path',{d:path(LINES.land,true),class:'land','fill-rule':'evenodd'}),S('path',{d:path(LINES.lakes,true),class:'lake'}),S('path',{d:path(LINES.prov),class:'prov'}),S('path',{d:path(LINES.coast)+path(LINES.nation)+path(LINES.lakes,true),class:'edge'}));
    pts=st.map(q=>({s:q,x:X(q.lon),y:Y(q.lat)})).filter(p=>p.x>-6&&p.x<W+6&&p.y>-6&&p.y<H+6);
    pts.sort((a,c)=>(a.s.id===sel)-(c.s.id===sel)||(a.s.role==='target')-(c.s.role==='target'));
    pts.forEach(p=>{const g=S('g',{transform:`translate(${p.x.toFixed(1)},${p.y.toFixed(1)})`});if(p.s.id===sel)g.append(S('circle',{r:17,fill:'none',stroke:'var(--accent)','stroke-width':3}));g.append(marker(feel(p.s),p.s.role==='target'?8:6));svg.append(g)});
    // Names: the chosen station first, then Ontario cities. Any that would overlap are left out.
    const used=[];pts.slice().reverse().forEach(p=>{const me=p.s.id===sel;if(!me&&p.s.role!=='target')return;const t=p.s.label.replace(/ \(.*/,''),w=t.length*(me?8.2:7.4);
      const spots=[[me?22:13,5,'start'],[me?-22:-13,5,'end'],[0,me?-24:-14,'middle'],[0,me?34:24,'middle']];
      for(const[dx,dy,a]of spots){const x0=p.x+dx-(a==='end'?w:a==='middle'?w/2:0),r=[x0,p.y+dy-13,x0+w,p.y+dy+4];if(r[0]<4||r[2]>W-4||r[1]<4||r[3]>H-4)continue;
        if(used.some(u=>r[0]<u[2]+4&&r[2]>u[0]-4&&r[1]<u[3]&&r[3]>u[1])||pts.some(q=>q!==p&&q.x>r[0]-8&&q.x<r[2]+8&&q.y>r[1]-7&&q.y<r[3]+7))continue;
        used.push(r);svg.append(S('text',{x:p.x+dx,y:p.y+dy,'text-anchor':a,class:me?'strong':''},t));break}});
    box.replaceChildren(svg)};
  return draw}
"""


def map_js():
    geo = json.dumps(OUTLINES_JSON).replace("</", "<\\/")
    return MAP_JS.replace("__GEO__", geo)
