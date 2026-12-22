"""What the three pages share: colours, type, header, navigation and small page helpers.

``page()`` assembles one self-contained HTML file: no outside scripts, fonts or requests.
Each page module supplies its own body and script and gets these helpers in JavaScript:

- ``el`` / ``S``: build HTML and SVG elements. Text is always inserted as text, never as HTML.
- ``lineChart``: a chart read by tapping, dragging or with the arrow keys. The values appear
  as text above it, so nothing depends on hovering.
- ``tableOf`` / ``more``: a table, and a "Show more" section.
- ``sheet``: a panel over the page, full screen on a phone.
- ``picker``: a button that opens a searchable list in a sheet.

Design: flat page, one accent colour (``--accent``), everything else in greys. The accent
always means AWF or the daily high. Other series differ by shade, dash and a written label,
so no meaning rests on colour alone. Amber is kept for warnings, always with an icon and words.
"""

import json

PAGES = [  # key, label, address from the site root
    ("forecast", "Forecast", "outputs/daily/dashboard/index.html"),
    ("scoreboard", "Scoreboard", "outputs/daily/scoreboard/index.html"),
    ("web", "Weather web", "outputs/graph/index.html"),
]
LINKS = {  # page -> relative links in PAGES order
    "forecast": ("index.html", "../scoreboard/index.html", "../../graph/index.html"),
    "scoreboard": ("../dashboard/index.html", "index.html", "../../graph/index.html"),
    "web": ("../daily/dashboard/index.html", "../daily/scoreboard/index.html", "index.html"),
}

LIGHT = """color-scheme:light;--bg:#F6F8FB;--surface:#FFFFFF;--ink:#142033;--sub:#4A586C;--line:#D9E0E9;--edge:#77859A;
--accent:#1450C8;--on-accent:#FFFFFF;--wash:#E6EDFB;--other:#8C99AB;--land:#E9EDF2;--water:#F9FBFD;
--warn-bg:#FFF2D1;--warn-ink:#4F3600;--warn-edge:#A87400"""
DARK = """color-scheme:dark;--bg:#0F1622;--surface:#182132;--ink:#EDF1F7;--sub:#B1BCCC;--line:#2D394D;--edge:#7C8BA3;
--accent:#8DB6FF;--on-accent:#0B1A36;--wash:#22355A;--other:#7787A0;--land:#26334A;--water:#131C2B;
--warn-bg:#3B2D0A;--warn-ink:#FFE3A3;--warn-edge:#D9A53A"""

CSS = (":root{" + LIGHT + "}\n:root[data-theme=dark]{" + DARK + "}\n@media (prefers-color-scheme:dark){:root:not([data-theme=light]){"
       + DARK + "}}\n") + r"""
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-padding-top:16px}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 "Avenir Next","Segoe UI Variable Text","Segoe UI",Roboto,system-ui,sans-serif;font-variant-numeric:tabular-nums}
.wrap{max-width:960px;margin:0 auto;padding:0 32px}
main.wrap{padding-top:40px;padding-bottom:24px}
section{padding:40px 0;border-top:1px solid var(--line)}
section:first-of-type{border-top:0;padding-top:0}
h1,h2,h3{margin:0;line-height:1.15;letter-spacing:-.015em;text-wrap:balance}
h1{font-size:44px;font-weight:700}h2{font-size:28px;font-weight:700}h3{font-size:19px;font-weight:600;letter-spacing:0}
p{margin:12px 0 0;max-width:68ch;text-wrap:pretty}
.lead{font-size:22px;line-height:1.4;max-width:44ch}
.sub{color:var(--sub)}
.hide{display:none!important}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
a{color:var(--accent);text-underline-offset:3px}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px;border-radius:4px}
.skip{position:absolute;left:16px;top:-80px;background:var(--surface);color:var(--ink);padding:12px 16px;z-index:9}.skip:focus{top:8px}
header.site{background:var(--surface);border-bottom:1px solid var(--line)}
.bar{display:flex;flex-wrap:wrap;align-items:center;column-gap:32px;min-height:68px}
.brand{font-weight:700;font-size:20px;color:var(--ink)}.brand span{font-weight:400;color:var(--sub);font-size:17px;margin-left:6px}
.hnav{display:flex;gap:28px;align-self:stretch}
.hnav a{display:flex;align-items:center;min-height:48px;color:var(--sub);text-decoration:none;border-block:3px solid transparent;white-space:nowrap}
.hnav a:hover{color:var(--ink)}
.hnav a[aria-current=page]{color:var(--ink);font-weight:600;border-bottom-color:var(--accent)}
button,select,input{font:inherit;color:inherit}
.btn,select,input[type=search]{min-height:48px;border:1px solid var(--edge);background:var(--surface);border-radius:8px;padding:8px 16px}
.btn{cursor:pointer;display:inline-flex;align-items:center;gap:8px;text-decoration:none;color:var(--ink)}
.btn:hover{border-color:var(--accent);color:var(--accent)}
.btn.main{background:var(--accent);border-color:var(--accent);color:var(--on-accent);font-weight:600}.btn.main:hover{text-decoration:underline}
.theme{margin-left:auto}
label,.lab{display:block;font-size:16px;color:var(--sub);margin-bottom:6px}
select{padding-right:8px;max-width:100%}
.seg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--edge);border-radius:8px;background:var(--surface);overflow:hidden}
.seg button:focus-visible{outline-offset:-5px}.seg button[aria-pressed=true]:focus-visible{outline-color:var(--on-accent)}
.seg button{border:0;border-left:1px solid var(--line);background:none;min-height:48px;padding:8px 16px;cursor:pointer}
.seg button:first-child{border-left:0}
.seg button:hover{color:var(--accent)}
.seg button[aria-pressed=true]{background:var(--accent);color:var(--on-accent);font-weight:600}
.notice{display:grid;grid-template-columns:24px 1fr;gap:12px;background:var(--warn-bg);color:var(--warn-ink);border:1px solid var(--warn-edge);border-radius:8px;padding:14px 16px;margin:0 0 24px;max-width:none}
.notice svg{width:24px;height:24px}.notice b{display:block}.notice p{margin:0}
details{border-top:1px solid var(--line)}
summary{cursor:pointer;list-style:none;min-height:56px;padding:14px 0;font-weight:600;display:flex;align-items:center;justify-content:space-between;gap:16px}
summary::-webkit-details-marker{display:none}
summary:hover{color:var(--accent)}
summary::after{content:"";flex:none;width:10px;height:10px;margin-right:4px;border:solid currentColor;border-width:0 2px 2px 0;transform:translateY(-3px) rotate(45deg)}
details[open]>summary::after{transform:translateY(3px) rotate(225deg)}
.inside{padding:0 0 28px}.inside>:first-child{margin-top:0}
.group{margin-top:28px}
.tap{display:inline-flex;align-items:center;min-height:44px;margin-right:16px}
.scroll{overflow-x:auto;margin-top:16px;max-width:100%}
table{border-collapse:collapse;width:100%}
caption{text-align:left;color:var(--sub);padding-bottom:8px}
th,td{padding:10px 12px 10px 0;border-top:1px solid var(--line);text-align:right;vertical-align:top}
th:first-child,td:first-child{text-align:left}th:last-child,td:last-child{padding-right:0}
thead th{font-weight:600;border-top:0;vertical-align:bottom}tbody th{font-weight:400}
.sort{min-width:44px;border:0;background:none;padding:0;min-height:44px;font-weight:600;cursor:pointer;text-align:inherit;text-decoration:underline;text-decoration-color:var(--edge);text-underline-offset:4px}
dl.kv{display:grid;grid-template-columns:minmax(120px,auto) 1fr;gap:8px 24px;margin:16px 0 0}
dl.kv dt{color:var(--sub)}dl.kv dd{margin:0}
.chart{margin-top:20px}
.readout{min-height:3.2em;margin:0 0 8px;max-width:none}.readout b{font-weight:600}
.plot{position:relative;touch-action:pan-y;cursor:crosshair;border-radius:4px}
.plot svg{display:block;width:100%;height:auto;overflow:visible}
svg text{fill:var(--sub);font-size:14px;font-family:inherit}svg text.strong{fill:var(--ink);font-weight:600}
.field{width:100%;min-height:52px;display:flex;align-items:center;gap:12px;border:1px solid var(--edge);background:var(--surface);border-radius:8px;padding:8px 16px;cursor:pointer;text-align:left}
.field:hover{border-color:var(--accent)}.field svg{width:20px;height:20px;flex:none}
html:has(dialog[open]){overflow:hidden}
dialog.sheet{position:fixed;inset:0 0 auto;margin:32px auto 0;width:min(520px,100%);height:min(720px,calc(100% - 64px));max-width:none;max-height:none;padding:0;border:1px solid var(--edge);border-radius:12px;background:var(--bg);color:var(--ink);overflow:hidden}
dialog.sheet::backdrop{background:rgba(6,12,24,.6)}
.sheetin{height:100%;display:flex;flex-direction:column}
.sheettop{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 12px 12px 20px;border-bottom:1px solid var(--line)}
.sheettop h2{font-size:21px}.sheettop h2:focus{outline:0}
.sheetbody{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;-webkit-overflow-scrolling:touch;padding:16px 20px 32px}
.sheetbody>:first-child{margin-top:0}
.choices{list-style:none;margin:12px 0 0;padding:0}
.choices button{width:100%;min-height:52px;padding:10px 4px;border:0;border-bottom:1px solid var(--line);background:none;text-align:left;cursor:pointer}
.choices button:hover{color:var(--accent)}.choices button[aria-current]{font-weight:600;color:var(--accent)}
.sheetbody input[type=search]{width:100%;-webkit-appearance:none;appearance:none}
footer{border-top:1px solid var(--line);padding:24px 0 48px;color:var(--sub);font-size:16px}footer p{max-width:80ch}
@media (max-width:760px){dialog.sheet{margin:0;width:100%;height:100%;border:0;border-radius:0}.wrap{padding:0 16px}main.wrap{padding-top:24px}section{padding:32px 0}h1{font-size:36px}h2{font-size:25px}.lead{font-size:20px}
.bar{column-gap:12px;padding-top:8px}.hnav{order:3;flex-basis:100%;justify-content:space-between;gap:12px}
.seg.wide{display:flex}.seg.wide button{flex:1 1 auto;padding-inline:6px}dl.kv{column-gap:16px}}
@media (max-width:420px){dl.kv{grid-template-columns:1fr;gap:0}dl.kv dd{margin-bottom:10px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
@media (forced-colors:active){.seg button[aria-pressed=true],.hnav a[aria-current=page]{forced-color-adjust:none;background:Highlight;color:HighlightText}}
"""

# Runs before the page is drawn, so a remembered choice never flashes the wrong colours.
THEME_JS = ("try{const t=localStorage.getItem('awf-theme');if(t==='dark'||t==='light')"
            "document.documentElement.dataset.theme=t}catch(e){}")

JS = r"""
const el=(t,a={},...kids)=>{const e=document.createElement(t);for(const[k,v]of Object.entries(a)){if(v==null)continue;if(k==='text')e.textContent=v;else if(k==='cls')e.className=v;else e.setAttribute(k,v)}kids.flat().forEach(k=>{if(k!=null)e.append(k)});return e};
const S=(t,a={},text)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const[k,v]of Object.entries(a))e.setAttribute(k,v);if(text!=null)e.textContent=text;return e};
const $=id=>document.getElementById(id);
const ok=v=>v!=null&&Number.isFinite(+v);
const num=(v,d=1)=>{if(!ok(v))return'not available';const t=(+v).toFixed(d);return/^-0\.?0*$/.test(t)?t.slice(1):t.replace('-','−')};
const deg=v=>ok(v)?num(v,0)+'°':'–';
const pct=v=>ok(v)?Math.round(v*100)+'%':'–';
const count=(n,one,many)=>(+n).toLocaleString('en-CA')+' '+(n===1?one:many||one+'s');
const at=d=>new Date(String(d).slice(0,10)+'T12:00:00');
const wk=(d,long)=>at(d).toLocaleDateString('en-CA',{weekday:long?'long':'short'});
const md=d=>at(d).toLocaleDateString('en-CA',{month:'short',day:'numeric'}).replace('.','');
const mdy=d=>at(d).toLocaleDateString('en-CA',{month:'short',day:'numeric',year:'numeric'}).replace('.','');
const my=d=>at(String(d).slice(0,7)+'-15').toLocaleDateString('en-CA',{month:'short',year:'numeric'}).replace('.','');
const clock=d=>md(new Date(d).toLocaleDateString('en-CA',{timeZone:'America/Toronto',year:'numeric',month:'2-digit',day:'2-digit'}))+', '+new Date(d).toLocaleTimeString('en-US',{timeZone:'America/Toronto',hour:'numeric',minute:'2-digit'}).toLowerCase()+' Toronto time';
const cap=s=>s.charAt(0).toUpperCase()+s.slice(1);
const list=a=>a.length<2?a.join(''):a.slice(0,-1).join(', ')+' and '+a[a.length-1];
function notice(title,text){const s=S('svg',{viewBox:'0 0 24 24','aria-hidden':'true'});s.append(S('path',{d:'M12 3.5 22 20.5H2Z',fill:'none',stroke:'currentColor','stroke-width':2,'stroke-linejoin':'round'}),S('path',{d:'M12 10v4.5M12 17.2v.6',stroke:'currentColor','stroke-width':2,'stroke-linecap':'round'}));
  return el('div',{cls:'notice',role:'note'},s,el('p',{},el('b',{text:title}),text))}
// rows: arrays of text or nodes. The first cell of each row is its header.
function tableOf(caption,heads,rows){return el('div',{cls:'scroll',tabindex:'0',role:'group','aria-label':caption},el('table',{},el('caption',{text:caption}),el('thead',{},el('tr',{},heads.map(h=>h instanceof Node?h:el('th',{scope:'col',text:h})))),
  el('tbody',{},rows.map(r=>el('tr',{},r.map((c,i)=>el(i?'td':'th',i?{}:{scope:'row'},c)))))))}
// A "Show more" section. Its content is built when first opened, so charts know their width.
function more(title,build){const box=el('div',{cls:'inside'}),d=el('details',{},el('summary',{text:title}),box);let done=false;
  d.redraw=()=>{done=false;if(d.open){box.replaceChildren();build(box);done=true}};d.addEventListener('toggle',()=>{if(d.open&&!done){box.replaceChildren();build(box);done=true}});return d}
function seg(host,label,items,current,on){let g=host.querySelector('.seg');
  if(!g){g=el('div',{cls:'seg wide',role:'group','aria-label':label});items.forEach(([v,t])=>{const b=el('button',{type:'button'});b.dataset.v=v;b.onclick=()=>on(v);g.append(b)});host.append(g)}
  [...g.children].forEach((b,i)=>{b.textContent=items[i][1];b.setAttribute('aria-pressed',String(items[i][0]===current))})}

/* Line chart. o: {label, n, x:i=>text, ticks:[i], unit:v=>text, series:[{name,short,values,kind,band}],
   lo, hi, say:i=>[nodes], start, mark:{i,text}}. kind: accent, ink or other. */
function lineChart(host,o){
  const box=el('div',{cls:'chart'}),out=el('p',{cls:'readout'}),plot=el('div',{cls:'plot',tabindex:'0',role:'slider','aria-label':o.label,'aria-valuemin':0,'aria-valuemax':o.n-1});
  box.append(out,plot);host.append(box);let at=o.start??o.n-1,cross,dots,X;
  const show=i=>{at=Math.max(0,Math.min(o.n-1,i));out.replaceChildren(...o.say(at).filter(x=>x!=null));plot.setAttribute('aria-valuenow',at);plot.setAttribute('aria-valuetext',out.textContent);
    if(cross){cross.setAttribute('x1',X(at));cross.setAttribute('x2',X(at));dots()}};
  const draw=()=>{const W=Math.round(plot.clientWidth);if(W<80)return;const small=W<560,H=small?240:300,named=o.series.filter(s=>s.values.some(ok)),R=small?84:Math.max(...named.map(s=>s.name.length))*7.6+16,m={l:44,r:R,t:28,b:34};
    const all=named.flatMap(s=>s.values.concat(...(s.band||[]))).filter(ok);if(!all.length)return;const lo=o.lo??Math.floor(Math.min(...all)-1),hi=o.hi??Math.ceil(Math.max(...all)+.2);
    X=i=>m.l+(o.n<2?0:i*(W-m.l-m.r)/(o.n-1));const Y=v=>m.t+(hi-v)*(H-m.t-m.b)/(hi-lo||1);
    const svg=S('svg',{viewBox:`0 0 ${W} ${H}`,'aria-hidden':'true'});
    const raw=(hi-lo)/4,mag=Math.pow(10,Math.floor(Math.log10(raw))),step=[1,2,5,10].map(k=>k*mag).find(k=>k>=raw);
    for(let k=Math.ceil(lo/step-1e-9);k*step<=hi+1e-9;k++){const v=k*step;svg.append(S('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v),stroke:v===0&&lo<0?'var(--edge)':'var(--line)'}),S('text',{x:m.l-10,y:Y(v)+5,'text-anchor':'end'},o.unit(v,step)))}
    let last=1e9;[...o.ticks].reverse().forEach(i=>{const t=o.x(i),w=t.length*7.4+10;if(X(i)+w/2>last)return;last=X(i)-w/2;svg.append(S('text',{x:X(i),y:H-8,'text-anchor':'middle'},t))});
    if(o.mark&&o.mark.i>=0){svg.append(S('line',{x1:X(o.mark.i),x2:X(o.mark.i),y1:m.t-4,y2:H-m.b,stroke:'var(--edge)'}),S('text',{x:X(o.mark.i),y:m.t-12,'text-anchor':'middle',class:'strong'},o.mark.text))}
    const ink={accent:'var(--accent)',ink:'var(--ink)',other:'var(--other)'},ends=[];
    named.forEach(s=>{if(s.band){const[a,b]=s.band,ix=a.map((v,i)=>ok(v)&&ok(b[i])?i:-1).filter(i=>i>=0);if(ix.length>1)svg.append(S('path',{d:'M'+ix.map(i=>X(i)+','+Y(b[i])).concat(ix.slice().reverse().map(i=>X(i)+','+Y(a[i]))).join('L')+'Z',fill:ink[s.kind],opacity:.13}))}});
    named.slice().reverse().forEach(s=>{let d='',pen=false,li=-1;s.values.forEach((v,i)=>{if(!ok(v)){pen=false;return}d+=(pen?'L':'M')+X(i).toFixed(1)+','+Y(v).toFixed(1);if(!pen&&!ok(s.values[i+1]))d+='h.1';pen=true;li=i});
      svg.append(S('path',{d,fill:'none',stroke:ink[s.kind],'stroke-width':s.kind==='accent'?3:2,'stroke-linejoin':'round','stroke-linecap':'round',...(s.kind==='ink'?{'stroke-dasharray':'7 5'}:{})}));ends.push({s,x:X(li),y:Y(s.values[li])})});
    ends.sort((a,b)=>a.y-b.y);for(let i=1;i<ends.length;i++)ends[i].y=Math.max(ends[i].y,ends[i-1].y+18);
    const over=ends.length?ends[ends.length-1].y-(H-m.b+4):0;if(over>0)ends.forEach(e=>e.y-=over);
    ends.forEach(e=>svg.append(S('text',{x:W-m.r+10,y:e.y+5,class:e.s.kind==='other'?'':'strong'},small?(e.s.short||e.s.name):e.s.name)));
    cross=S('line',{y1:m.t,y2:H-m.b,stroke:'var(--ink)','stroke-width':1.5});const g=S('g');svg.append(cross,g);
    dots=()=>g.replaceChildren(...named.filter(s=>ok(s.values[at])).map(s=>S('circle',{cx:X(at),cy:Y(s.values[at]),r:5,fill:ink[s.kind],stroke:'var(--bg)','stroke-width':2})));
    plot.replaceChildren(svg);show(at);plot.near=e=>Math.round((e.clientX-plot.getBoundingClientRect().left-m.l)/((W-m.l-m.r)/(Math.max(1,o.n-1))))};
  let down=false;plot.addEventListener('pointerdown',e=>{down=true;if(plot.near)show(plot.near(e))});addEventListener('pointerup',()=>down=false);
  plot.addEventListener('pointermove',e=>{if((down||e.pointerType==='mouse')&&plot.near)show(plot.near(e))});
  plot.addEventListener('keydown',e=>{const k={ArrowLeft:at-1,ArrowDown:at-1,ArrowRight:at+1,ArrowUp:at+1,PageDown:at-7,PageUp:at+7,Home:0,End:o.n-1}[e.key];if(k!=null){e.preventDefault();show(k)}});
  let w=0;new ResizeObserver(()=>{if(plot.clientWidth!==w){w=plot.clientWidth;draw()}}).observe(plot);show(at);draw();return box}

/* A panel over the page: full screen on a phone. The browser keeps focus inside and gives it back on closing.
   No text box is focused on touch screens, so the keyboard never opens over the content unasked. */
const touch=matchMedia('(pointer:coarse)').matches;
function sheet(title,build){
  const h=el('h2',{text:title,tabindex:'-1',id:'sheet-title'}),x=el('button',{type:'button',cls:'btn',text:'Close'}),body=el('div',{cls:'sheetbody'}),d=el('dialog',{cls:'sheet','aria-labelledby':'sheet-title'},el('div',{cls:'sheetin'},el('div',{cls:'sheettop'},h,x),body));
  const vv=window.visualViewport,fit=()=>{const cover=innerHeight-vv.height;d.style.height=vv.scale<1.05&&cover>80?vv.height+'px':''};if(vv)vv.addEventListener('resize',fit);
  x.onclick=()=>d.close();d.addEventListener('click',e=>{if(e.target===d)d.close()});d.addEventListener('close',()=>{if(vv)vv.removeEventListener('resize',fit);d.remove()});
  document.body.append(d);build(body,d);d.showModal();const q=body.querySelector('input[type=search]');(q&&!touch?q:h).focus({preventScroll:true});return d}
const plain=s=>String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim();

/* A button that opens a searchable list. items: [{v,label,note,find}], on(v) when one is chosen. */
function picker(host,o){
  const icon=S('svg',{viewBox:'0 0 20 20','aria-hidden':'true'});icon.append(S('circle',{cx:8.5,cy:8.5,r:5.5,fill:'none',stroke:'currentColor','stroke-width':2}),S('path',{d:'M12.8 12.8 18 18',stroke:'currentColor','stroke-width':2,'stroke-linecap':'round'}));
  const b=el('button',{type:'button',cls:'field',id:o.id,'aria-haspopup':'dialog'},icon,o.label);host.append(b);let cur=null;
  b.onclick=()=>sheet(o.title,(body,d)=>{const q=el('input',{type:'search',id:o.id+'-q',autocomplete:'off',autocorrect:'off',spellcheck:'false',enterkeyhint:'go'}),ul=el('ul',{cls:'choices'}),say=el('p',{cls:'sub',role:'status'});let shown=[];
    const choose=x=>{d.close();o.on(x.v)};
    const draw=()=>{const p=plain(q.value),near=x=>(x.find||'').split('|').find(n=>n&&(' '+plain(n)).includes(' '+p)),rank=x=>{const a=plain(x.label);return a.startsWith(p)?0:(' '+a).includes(' '+p)?1:near(x)?2:a.includes(p)?3:9};
      shown=p?o.items.map((x,i)=>[rank(x),i,x]).filter(r=>r[0]<9).sort((a,c)=>a[0]-c[0]||a[1]-c[1]).map(r=>r[2]):o.items.slice().sort((a,c)=>a.label<c.label?-1:1);
      ul.replaceChildren(...shown.map(x=>{const e=el('button',{type:'button','aria-current':x.v===cur?'true':null},x.label+(p&&rank(x)===2?' (near '+near(x)+')':''),x.note?el('span',{cls:'sub',text:' '+x.note}):null);e.onclick=()=>choose(x);return el('li',{},e)}));
      say.textContent=!shown.length?o.none(q.value):p?count(shown.length,'match','matches'):''};
    q.addEventListener('input',draw);q.addEventListener('keydown',e=>{if(e.key==='Enter'&&shown.length){e.preventDefault();choose(shown[0])}else if(e.key==='ArrowDown'&&shown.length){e.preventDefault();ul.querySelector('button').focus()}});
    ul.addEventListener('keydown',e=>{if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;e.preventDefault();const all=[...ul.querySelectorAll('button')],n=all.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1);(all[n]||(n<0?q:all[all.length-1])).focus()});
    body.append(el('label',{for:o.id+'-q',text:'Type a name, or choose from the list'}),q,say,ul);draw()});
  return{set:v=>cur=v}}

// Light or dark: follows the device until the switch is used, and again once both agree.
{const b=$('theme'),dev=matchMedia('(prefers-color-scheme: dark)'),root=document.documentElement,now=()=>root.dataset.theme||(dev.matches?'dark':'light');
  const paint=()=>b.textContent=now()==='dark'?'Light mode':'Dark mode';
  b.onclick=()=>{const t=now()==='dark'?'light':'dark',same=t===(dev.matches?'dark':'light');if(same)delete root.dataset.theme;else root.dataset.theme=t;try{same?localStorage.removeItem('awf-theme'):localStorage.setItem('awf-theme',t)}catch(e){}paint();dispatchEvent(new Event('themechange'))};
  dev.addEventListener('change',()=>{paint();dispatchEvent(new Event('themechange'))});paint()}
"""


def header(key):
    links = "".join(f'<a href="{href}"{" aria-current=" + chr(34) + "page" + chr(34) if name == key else ""}>{label}</a>'
                    for (name, label, _), href in zip(PAGES, LINKS[key]))
    return ('<a class="skip" href="#main">Skip to content</a>\n<header class="site"><div class="wrap bar"><div class="brand">AWF<span>Ontario weather</span></div>'
            f'<nav class="hnav" aria-label="Pages">{links}</nav>'
            '<button type="button" class="btn theme" id="theme">Dark mode</button></div></header>')


def page(key, title, description, body, script, data, css=""):
    """One finished page. ``data`` is embedded as JSON and read by the script as ``DATA``."""
    text = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><meta name="description" content="{description}">
<script>{THEME_JS}</script>
<style>{CSS}{css}</style></head><body>
{header(key)}
{body}
<script id="data" type="application/json">{text}</script>
<script>
const DATA=JSON.parse(document.getElementById('data').textContent);
{JS}
{script}
</script></body></html>
"""
