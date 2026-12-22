"""Render the daily forecast page as one self-contained HTML file.

Order of the page: today for one city, the next 48 hours, the coming days, how accurate AWF is, the
temperature chart, then the regional map. Detail sits behind "Show more" or a tapped day.

Every number comes from the latest published forecast, the scoreboard file or the holdout
evidence. A day made from a backup or an older model run says so in words, next to the
numbers it affects, and an old forecast says how old it is.
"""

import json
from pathlib import Path

from .. import hourly
from .common import page
from .map import MAP_CSS, map_js

CSS = MAP_CSS + r"""
.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:end;gap:20px 40px}
.finder{flex:0 1 340px}
.now{display:grid;grid-template-columns:repeat(3,auto);justify-content:start;gap:16px 72px;margin:32px 0 0}
.now dt{color:var(--sub)}.now dd{margin:0}
.now .n{font-size:104px;line-height:1;font-weight:600;letter-spacing:-.045em}
.now .hi .n{color:var(--accent)}
.meta{margin-top:28px}
.days{list-style:none;margin:20px 0 0;padding:0}.days>li{border-top:1px solid var(--line)}
.day{width:100%;display:grid;grid-template-columns:150px 150px 48px 1fr 48px 20px;align-items:center;gap:16px;min-height:64px;padding:8px 0;border:0;background:none;text-align:left;cursor:pointer}
.day:hover .d b{color:var(--accent)}
.day .d b{display:block;font-weight:600;line-height:1.2}.day .d span{color:var(--sub);font-size:16px}
.day .p{color:var(--sub)}.day .p.likely{color:var(--ink);font-weight:600}
.day .lo{text-align:right;color:var(--sub)}.day .hi{font-weight:600}
.day .chev{width:10px;height:10px;border:solid var(--sub);border-width:0 2px 2px 0;transform:translateY(-3px) rotate(45deg);justify-self:end;margin-right:4px}
.day[aria-expanded=true] .chev{transform:translateY(3px) rotate(225deg)}
.track{position:relative;height:8px;border-radius:4px;background:var(--line)}.track i{position:absolute;inset-block:0;border-radius:4px;background:var(--accent);min-width:8px}
.more{padding:4px 0 24px}.more .notice{margin:4px 0 8px}
.flag{grid-column:1/-1;color:var(--warn-ink);background:var(--warn-bg);border:1px solid var(--warn-edge);border-radius:6px;padding:2px 10px;justify-self:start;font-size:16px}
.go{margin-top:24px}
@media (max-width:760px){.finder{flex:1 1 100%}.now{gap:20px 36px;margin-top:24px}.now .n{font-size:80px}.now .pop{grid-column:1/-1}.now .pop .n{font-size:44px;letter-spacing:-.02em}
.day{grid-template-columns:78px 78px 34px minmax(24px,1fr) 34px 14px;gap:8px}.day .p{line-height:1.2}}
@media (max-width:374px){.now{grid-template-columns:1fr 1fr;gap:20px 16px}.now .n{font-size:64px}}
"""

BODY = r"""<main id="main" class="wrap">
<section aria-labelledby="city"><div id="alerts"></div>
<div class="top"><div><h1 id="city"></h1><p id="when" class="sub" style="margin-top:6px"></p></div><div class="finder" id="finder"></div></div>
<div aria-live="polite"><p class="lead" id="gist"></p></div><div id="cityalert" class="group"></div><dl class="now" id="now"></dl><p class="meta sub" id="meta"></p></section>
<section aria-labelledby="hhour" id="hoursec"><h2 id="hhour">Hour by hour</h2><p class="sub">The next 48 hours. Tap the chart, or use the arrow keys, to read any hour.</p><div id="hourseg" class="group"></div><div id="hours"></div><div class="group" id="hourtable"></div>
<p class="sub" id="hournote"></p><p class="go"><a class="btn" href="../farm/index.html" id="farmlink">What this means on a farm</a></p></section>
<section aria-labelledby="hdays"><h2 id="hdays">The coming days</h2><p class="sub">Tap a day for its likely range and what each weather model said.</p><ol class="days" id="days"></ol></section>
<section aria-labelledby="hacc"><h2 id="hacc">How accurate is it?</h2><p class="lead" id="acc"></p><p id="how"></p>
<p class="go"><a class="btn main" href="../scoreboard/index.html">See the Scoreboard</a></p><div class="group" id="about"></div></section>
<section aria-labelledby="htemp"><h2 id="htemp">Temperature, last two weeks and next week</h2><p class="sub" id="tempnote"></p><div id="temp"></div><div class="group" id="temptable"></div></section>
<section aria-labelledby="hmap"><h2 id="hmap">Around the region</h2><p id="maptext"></p><div class="mapbar" id="mapbar"></div><div id="map"></div><ul class="keys" id="keys" aria-label="Map symbols"></ul><p class="readout" id="mapsay" aria-live="polite" style="margin-top:16px"></p><div id="maptable"></div></section>
</main>
<footer><div class="wrap" id="foot"></div></footer>"""

SCRIPT = r"""
const F=DATA.forecast,H=DATA.health||{},ACC=DATA.accuracy||{},CITIES=F.forecasts;
const MODELS=[['gem_seamless','Canadian model (GEM)'],['ecmwf_ifs025','European model (ECMWF)'],['gfs_seamless','US model (GFS)']];
const Z80=1.2816; // Eight times in ten, from the forecast's own spread.
// "Today" is Ontario's date, whatever the visitor's clock says, and never the day the forecast was made.
const ont=d=>new Date(d).toLocaleDateString('en-CA',{timeZone:'America/Toronto',year:'numeric',month:'2-digit',day:'2-digit'});
const today=ont(Date.now()),made=ont(F.checked_at_utc),age=Math.round((at(today)-at(made))/864e5);
const lastDay=CITIES.flatMap(p=>p.leads.map(l=>l.valid_date)).sort().pop(),over=today>lastDay;
const ago=age<=0?'today':age===1?'yesterday':count(age,'day')+' ago';
const isBackup=l=>l.source==='statistical_fallback',isOlder=l=>l.source==='awf_v2_previous_run';
const range=(v,sd)=>ok(v)&&ok(sd)?deg(v-Z80*sd)+' to '+deg(v+Z80*sd):null;
const kind=l=>ok(l.frozen_precip_chance_derived)&&ok(l.pop)?(l.frozen_precip_chance_derived>=l.pop*.75?'snow':l.frozen_precip_chance_derived<=l.pop*.25?'rain':'rain or snow'):'rain or snow';
let cur=0;
const named=()=>CITIES.findIndex(p=>{try{return p.label===decodeURIComponent(location.hash.slice(1))}catch(e){return false}});
const days=p=>{const u=p.leads.filter(l=>l.valid_date>=today);return u.length?u:p.leads};

// Page-wide warnings come before anything else.
(function(){const a=$('alerts');
  if(DATA.offline_sample)a.append(notice('Archived sample','This is not current weather.'));
  else if(over)a.append(notice('This forecast has run out','It was made on '+md(made)+', '+ago+', and all of its days are in the past. The numbers below are not a forecast for today.'));
  else if(age>=2)a.append(notice('This forecast is '+count(age,'day')+' old','It was made on '+wk(made,true)+', '+md(made)+' and has not been updated since. Older forecasts are less accurate.'));
  else if(age===1)a.append(notice('Made yesterday','Today’s update has not arrived yet.'));
  if(H.status==='stale'&&!over)a.append(notice('Last good forecast','The newest update could not be completed, so this is the last one that was.'))})();

function sourceNote(l){
  if(isBackup(l))return['Backup forecast','The weather models could not be downloaded for this city. This uses AWF’s own model, built from station reports only, and is clearly less accurate.'+(ok(ACC.own)&&ok(ACC.awf)?' Its typical miss for tomorrow’s high is '+num(ACC.own)+'°C, against '+num(ACC.awf)+'°C for the normal forecast.':'')];
  if(isOlder(l))return['Older model run','Today’s weather models could not be downloaded for this city, so this uses a run from '+(ok(l.model_run_age_days)&&l.model_run_age_days>0?count(l.model_run_age_days,'day')+' ago':'an earlier day')+'. It is a little less accurate than usual.'];
  return null}

function gist(l){const d=ok(l.tmax_c)&&ok(l.tmax_climatology_c)?l.tmax_c-l.tmax_climatology_c:null,w=kind(l),x=[];
  if(d!=null)x.push(Math.abs(d)<1.5?'Close to normal for the date':(Math.abs(d)<4?'A little ':Math.abs(d)<8?'Much ':'Far ')+(d>0?'warmer':'colder')+' than normal');
  if(ok(l.pop))x.push((l.pop<.2?'rain or snow unlikely':l.pop<.4?'a small chance of '+w:l.pop<.6?w+' possible':l.pop<.8?w+' likely':w+' very likely'));
  return x.length?cap(x.join(', '))+'.':''}

function top_(p){const l=days(p)[0],isToday=l.valid_date===today;$('city').textContent=p.label;
  $('when').textContent=(isToday?'Today, ':over?'Was forecast for ':'')+wk(l.valid_date,true)+', '+md(l.valid_date);$('gist').textContent=over?'':gist(l);
  const c=$('cityalert'),n=sourceNote(l);c.replaceChildren(...(n?[notice(...n)]:[]));c.classList.toggle('hide',!n);
  const item=(cls,name,v,sub)=>el('div',{cls},el('dt',{text:name}),el('dd',{},el('div',{cls:'n',text:v}),sub?el('div',{cls:'sub',text:sub}):null));
  const rh=range(l.tmax_c,l.tmax_sd_c),rl=range(l.tmin_c,l.tmin_sd_c);
  $('now').replaceChildren(item('hi','High',deg(l.tmax_c),rh?'likely '+rh:ok(l.tmax_c)?null:'not available'),item('lo','Low',deg(l.tmin_c),rl?'likely '+rl:ok(l.tmin_c)?null:'not available'),item('pop','Chance of rain or snow',pct(l.pop),ok(l.pop)?null:'not available'));
  $('meta').textContent='Updated '+clock(F.checked_at_utc)+(age>0?', '+ago:'')+'. '+(rh||rl?'The real temperature should land in the likely range about 8 times in 10. ':'')}

let openDay=null;
function week(p){const ls=days(p),v=ls.flatMap(l=>[l.tmin_c,l.tmax_c]).filter(ok),lo=Math.min(...v),hi=Math.max(...v),span=Math.max(1,hi-lo),ol=$('days');ol.replaceChildren();
  $('hdays').textContent=over?'What was forecast':'The coming days';
  const mixed=new Set(ls.map(l=>l.source)).size>1;
  ls.forEach((l,i)=>{const id='day'+i,w=kind(l),open=openDay===l.valid_date;
    const tr=el('span',{cls:'track','aria-hidden':'true'});if(ok(l.tmin_c)&&ok(l.tmax_c)){const f=el('i');f.style.left=(Math.min(l.tmin_c,l.tmax_c)-lo)/span*100+'%';f.style.width=Math.abs(l.tmax_c-l.tmin_c)/span*100+'%';tr.append(f)}
    const name=l.valid_date===today?'Today':wk(l.valid_date,innerWidth>760);
    const b=el('button',{type:'button',cls:'day','aria-expanded':String(open),'aria-controls':id},el('span',{cls:'d'},el('b',{text:name}),' ',el('span',{text:md(l.valid_date)})),' ',
      el('span',{cls:'p'+(ok(l.pop)&&l.pop>=.5?' likely':'')},el('span',{text:pct(l.pop)+' '}),ok(l.pop)?el('span',{text:l.pop>=.2?w:'rain or snow',cls:l.pop>=.2?'':'vh'}):el('span',{cls:'vh',text:'chance not available'})),' ',
      el('span',{cls:'lo'},el('span',{cls:'vh',text:'low '}),deg(l.tmin_c)),' ',tr,el('span',{cls:'hi'},el('span',{cls:'vh',text:'high '}),deg(l.tmax_c)),el('span',{cls:'chev','aria-hidden':'true'}),
      mixed&&sourceNote(l)?el('span',{cls:'flag',text:sourceNote(l)[0]}):null);
    const box=el('div',{id,cls:'more'+(open?'':' hide')});if(open)detail(box,l);
    b.onclick=()=>{const was=b.getAttribute('aria-expanded')==='true';ol.querySelectorAll('.day').forEach(x=>{x.setAttribute('aria-expanded','false');$(x.getAttribute('aria-controls')).classList.add('hide')});openDay=was?null:l.valid_date;if(!was){b.setAttribute('aria-expanded','true');detail(box,l);box.classList.remove('hide')}};
    ol.append(el('li',{},b,box))})}

// Hour by hour, from the visitor's current hour. Values are averages of the weather models.
const HR=DATA.hourly||{cities:{}},T0=HR.start?Date.parse(HR.start):0;let measure='temp';
const MEASURES={temp:['Temperature',v=>num(v,0)+'°','°C'],rain:['Rain or snow',v=>num(v,1),' mm'],rh:['Humidity',v=>num(v,0)+'%','%'],wind:['Wind',v=>num(v,0),' km/h']};
const htime=(t,o)=>new Date(t).toLocaleString('en-US',{timeZone:'America/Toronto',...o});
function hourly(p){const c=HR.cities[p.station_identifier],from=c?Math.max(0,Math.floor((Date.now()-T0)/36e5)):0,ix=c?[...Array(48).keys()].map(i=>i+from).filter(i=>i<c.temp.length&&ok(c.temp[i])):[];
  $('hoursec').classList.toggle('hide',ix.length<6);if(ix.length<6)return;
  const has=k=>ix.some(i=>ok(c[k][i])),keys=Object.keys(MEASURES).filter(has);if(!keys.includes(measure))measure='temp';
  const time=i=>htime(T0+i*36e5,{hour:'numeric'}).toLowerCase(),dayOf=i=>htime(T0+i*36e5,{weekday:'short'}),host=$('hours');host.replaceChildren();
  seg($('hourseg'),'What to show',keys.map(k=>[k,MEASURES[k][0]]),measure,k=>{measure=k;hourly(p)});
  const [name,unit,u]=MEASURES[measure],v=ix.map(i=>c[measure][i]);
  const say=n=>{const i=ix[n];return[el('b',{text:dayOf(i)+' '+time(i)+': '}),[num(c.temp[i],0)+'°C',ok(c.rh[i])?'humidity '+c.rh[i]+'%':null,ok(c.rain[i])?(c.models_wet[i]?num(c.rain[i])+' mm of rain or melted snow, shown by '+c.models_wet[i]+' of '+c.model_count+' models':'dry'):null,ok(c.snow[i])&&c.snow[i]>=.1?num(c.snow[i])+' cm of snow':null,ok(c.wind[i])?'wind '+num(c.wind[i],0)+' km/h'+(ok(c.gust[i])?', gusts '+num(c.gust[i],0):''):null].filter(Boolean).join(', ')+'.']};
  const series=[{name,short:measure==='temp'?'Temp':name,kind:'accent',values:v}];if(measure==='wind'&&has('gust'))series.push({name:'Gusts',kind:'ink',values:ix.map(i=>c.gust[i])});
  const top=Math.max(...series.flatMap(s=>s.values).filter(ok));
  lineChart(host,{label:name+' hour by hour for '+p.label,n:ix.length,x:n=>time(ix[n]),ticks:ix.map((_,n)=>n).filter(n=>n%6===0),unit,say,start:0,series,...(measure==='temp'?{}:{lo:0,hi:measure==='rh'?100:Math.max(measure==='rain'?2:20,Math.ceil(top*1.1))})});
  $('hourtable').replaceChildren(more('Show the hours as a table',x=>x.append(tableOf('Next 48 hours for '+p.label,['Hour','°C','Humidity %','Rain, mm','Snow, cm','Wind, km/h','Gusts, km/h'],ix.map(i=>[dayOf(i)+' '+time(i),num(c.temp[i],0),num(c.rh[i],0),num(c.rain[i]),num(c.snow[i]),num(c.wind[i],0),num(c.gust[i],0)])))));
  $('hournote').textContent='Temperatures are shaped to follow AWF’s daily high and low. '+(keys.includes('rh')?'Humidity, wind and rain are':'Rain is')+' a plain average of the weather models.'+(keys.includes('rh')?'':' Humidity and wind did not arrive with this update.')+' Hourly values are new and have not been checked against what happened yet.';
  $('farmlink').href='../farm/index.html#'+encodeURIComponent(p.label)}

function detail(box,l){box.replaceChildren();const n=sourceNote(l),mixed=new Set(days(CITIES[cur]).map(x=>x.source)).size>1;if(n&&mixed)box.append(notice(...n));const kv=el('dl',{cls:'kv'}),add=(k,v)=>{if(v)kv.append(el('dt',{text:k}),el('dd',{text:v}))};
  if(n&&!mixed)add('Source',n[0]);
  add('High',ok(l.tmax_c)?num(l.tmax_c)+'°C'+(range(l.tmax_c,l.tmax_sd_c)?', likely '+range(l.tmax_c,l.tmax_sd_c):''):'not available');add('Low',ok(l.tmin_c)?num(l.tmin_c)+'°C'+(range(l.tmin_c,l.tmin_sd_c)?', likely '+range(l.tmin_c,l.tmin_sd_c):''):'not available');
  add('Rain or snow',ok(l.pop)?pct(l.pop)+' chance of 1 mm or more'+(ok(l.precip_expected_mm)?', about '+num(l.precip_expected_mm)+' mm on average':''):'not available');
  const fd=((HR.cities[CITIES[cur].station_identifier]||{}).days||{})[l.valid_date];if(fd&&ok(fd[1]))add('Humidity',fd[0]+'% to '+fd[1]+'%');if(fd&&ok(fd[2]))add('Wind','up to '+num(fd[2],0)+' km/h'+(ok(fd[3])?', gusts up to '+num(fd[3],0)+' km/h':''));
  add('Snow or ice',ok(l.frozen_precip_chance_derived)?pct(l.frozen_precip_chance_derived)+' chance, a rough estimate':null);
  add('Normal for the date',ok(l.tmax_climatology_c)&&ok(l.tmin_climatology_c)?'high '+deg(l.tmax_climatology_c)+', low '+deg(l.tmin_climatology_c):null);
  const ms=MODELS.filter(([k])=>ok(l[k+'_tmax_c']));ms.forEach(([k,name])=>add(name,'high '+num(l[k+'_tmax_c'])+'°C, low '+num(l[k+'_tmin_c'])+'°C, before AWF’s correction'));
  box.append(kv);if(l.tested_lead===false)box.append(el('p',{cls:'sub',text:'This far ahead has not been tested separately, so treat it as a rough guide.'}))}

function accuracy(p){const l=days(p)[0],a=$('acc');
  a.textContent=isBackup(l)&&ok(ACC.own)?'Today’s forecast for '+p.label+' is a backup. Backups typically miss tomorrow’s high by '+num(ACC.own)+'°C.'
    :ok(ACC.awf)?'AWF typically misses tomorrow’s high by '+num(ACC.awf)+'°C.':'No accuracy results are available yet.';
  $('how').textContent=(ok(ACC.awf)&&ACC.from?'Measured by replaying every day since '+mdy(ACC.from)+', using only what was known at the time. ':'')+
    'AWF’s main forecast blends three weather models, the Canadian (GEM), the European (ECMWF) and the American (GFS), and corrects them for each city’s recent errors.'}

function chart(p){const i0=CITIES.indexOf(p),obs=((F.observed_recent||[]).find(o=>o.station_identifier===p.station_identifier)||(F.observed_recent||[])[i0]||{days:[]}).days;
  const seen=new Set(p.leads.map(l=>l.valid_date)),pts=obs.filter(d=>!seen.has(d.date)).map(d=>({date:d.date,hi:d.tmax_c,lo:d.tmin_c})).concat(p.leads.map(l=>({date:l.valid_date,hi:l.tmax_c,lo:l.tmin_c,sh:l.tmax_sd_c,sl:l.tmin_sd_c,fc:true}))).sort((a,b)=>a.date<b.date?-1:1);
  $('tempnote').textContent='Tap the chart, or use the arrow keys, to read any day. The shaded part is the forecast’s likely range.';
  const say=i=>{const q=pts[i];return[el('b',{text:(q.date===today?'Today, ':'')+wk(q.date)+' '+md(q.date)+(q.fc?(q.date<today?', forecast (no report yet)':', forecast'):', measured')+': '}),'high '+(ok(q.hi)?num(q.hi)+'°C':'not reported')+(range(q.hi,q.sh)?' (likely '+range(q.hi,q.sh)+')':'')+', low '+(ok(q.lo)?num(q.lo)+'°C':'not reported')+(range(q.lo,q.sl)?' (likely '+range(q.lo,q.sl)+')':'')+'.']};
  const b=(k,s,g)=>pts.map(q=>q.fc&&ok(q[k])&&ok(q[s])?q[k]+g*Z80*q[s]:null),ti=pts.findIndex(q=>q.date===today),host=$('temp');host.replaceChildren();
  if(pts.some(q=>ok(q.hi)||ok(q.lo)))lineChart(host,{label:'Daily high and low temperature for '+p.label,n:pts.length,x:i=>md(pts[i].date),ticks:pts.map((_,i)=>i).filter(i=>(pts.length-1-i)%3===0),unit:v=>num(v,0)+'°',say,start:ti>=0?ti:pts.length-1,mark:{i:ti,text:'Today'},
    series:[{name:'High',kind:'accent',values:pts.map(q=>q.hi),band:[b('hi','sh',-1),b('hi','sh',1)]},{name:'Low',kind:'ink',values:pts.map(q=>q.lo),band:[b('lo','sl',-1),b('lo','sl',1)]}]});
  else host.append(el('p',{text:'No temperatures are available for this city.'}));
  $('temptable').replaceChildren(more('Show the temperatures as a table',x=>x.append(tableOf('Daily temperatures for '+p.label,['Day','Kind','High °C','Low °C'],pts.map(q=>[wk(q.date)+' '+md(q.date),q.fc?'forecast':'measured',num(q.hi),num(q.lo)])))))}

// Map: the latest measured highs against normal.
const NET=(F.network_state||[]).map(s=>({...s,label:s.role==='target'?s.label:s.label.replace(/\s*\(Aut\)/i,'').replace(/\s+(Rbg Cs|A Cs|Cda On|Rcs|Cs|Ccg|Airport|A)$/,'').replace(/^Mctavish$/,'McTavish')}));
let view=null,station=null,drawMap=null,sel=null;
function mapSay(){const s=NET.find(x=>x.id===station),c=CITIES.findIndex(p=>p.station_identifier===station),o=$('mapsay');if(!s){o.textContent='';return}sel.value=s.id;
  o.replaceChildren(el('b',{text:s.label+': '}),'high of '+(ok(s.tmax_c)?num(s.tmax_c)+'°C':'not reported')+' on '+md(F.anchor_date)+', '+FEEL[feel(s)]+(s.preliminary?' (early report)':'')+(ok(s.precip_mm)?'. Rain or snow: '+num(s.precip_mm)+' mm.':'.'));
  if(c>=0&&c!==cur){const b=el('button',{type:'button',cls:'btn',text:'Show the forecast for '+s.label});b.style.marginTop='12px';b.onclick=()=>{setCity(c);$('city').scrollIntoView();$('city').tabIndex=-1;$('city').focus({preventScroll:true})};o.append(el('br'),b)}}
function mapSetup(){if(!NET.length){$('maptext').textContent='No station reports are available.';return}
  const n=k=>NET.filter(s=>feel(s)===k).length,sum='On '+md(F.anchor_date)+', the latest day with full reports, '+n('warm')+' of '+NET.length+' weather stations were warmer than normal and '+n('cold')+' were colder.';
  $('maptext').textContent=sum+' Weather to the west often reaches Ontario a day or two later.';
  const left=el('div',{},el('span',{cls:'lab',text:'Area','aria-hidden':'true'})),right=el('div',{},el('label',{for:'station',text:'Station'}));sel=el('select',{id:'station'});
  [['Ontario cities','target'],['Other stations','x']].forEach(([t,r])=>sel.append(el('optgroup',{label:t},NET.filter(s=>(s.role==='target')===(r==='target')).sort((a,b)=>a.label<b.label?-1:1).map(s=>el('option',{value:s.id,text:s.label})))));
  const pick=id=>{station=id;mapSay();drawMap(view,station)};sel.onchange=()=>{const s=NET.find(x=>x.id===sel.value);if(s.role!=='target')view='wide';else if(view==='south'&&s.lat>46.7)view='all';areas();pick(sel.value)};
  right.append(sel);$('mapbar').append(left,right);const areas=()=>seg(left,'Map area',Object.entries(VIEWS).map(([k,v])=>[k,v[0]]),view,v=>{view=v;areas();drawMap(view,station)});
  drawMap=regionMap($('map'),NET,{label:'Map. '+sum+' Every value is in the table below.',on:pick});
  ['warm','near','cold'].forEach(k=>{const s=S('svg',{viewBox:'-11 -11 22 22',width:22,height:22,'aria-hidden':'true'});s.append(marker(k,8));$('keys').append(el('li',{},s,cap(FEEL[k])))});
  $('maptable').append(more('Show all stations as a table',x=>x.append(tableOf('Highs on '+md(F.anchor_date)+' compared with normal',['Station','High °C','Compared with normal','Rain or snow, mm'],NET.map(s=>[s.label+(s.preliminary?' (early report)':''),num(s.tmax_c),FEEL[feel(s)],num(s.precip_mm)])))));
  mapSetup.city=p=>{const s=NET.find(x=>x.id===p.station_identifier);station=s?s.id:null;view=s&&s.lat>46.7?'all':'south';areas();mapSay();drawMap(view,station)};
  let w=0;new ResizeObserver(()=>{const c=$('map').clientWidth;if(c!==w){w=c;drawMap(view,station)}}).observe($('map'))}

function about(p){const host=$('about');host.replaceChildren();
  const d=((F.drivers||{}).awf_v2_lead1_tmax||{})[p.station_identifier];
  if(d&&ok(d.forecast_c))host.append(more('How the high for '+wk(d.valid_date,true)+', '+md(d.valid_date)+' was built',x=>{const raw=MODELS.map(([k,n])=>[n,(d.raw_models_c||{})[k]]).filter(r=>ok(r[1])),avg=raw.reduce((s,r)=>s+r[1],0)/(raw.length||1);
    x.append(tableOf('High for '+p.label+', '+md(d.valid_date),['Step','°C'],[...raw.map(r=>[r[0],num(r[1])]),['Average of the models',num(avg)],['AWF’s correction for this city and season',(d.forecast_c>=avg?'+':'')+num(d.forecast_c-avg)],[el('b',{text:'AWF forecast'}),el('b',{text:num(d.forecast_c)})]]),
      el('p',{cls:'sub',text:'The normal high for this date is '+num(d.climatology_c)+'°C. The correction comes from how each model has done here lately.'}))}));
  host.append(more('About this forecast',x=>{const kv=el('dl',{cls:'kv'}),add=(k,v)=>kv.append(el('dt',{text:k}),el('dd',{},v));const cov=F.coverage_at_anchor||{},v2=F.awf_v2||{};
    add('Status','Experimental research, not an official forecast.');
    const back=CITIES.filter(c=>isBackup(days(c)[0])).map(c=>c.label),old=CITIES.filter(c=>isOlder(days(c)[0])).map(c=>c.label);
    add('Backup forecasts',back.length?list(back):'None in this update');if(old.length)add('Older model runs',list(old));
    add('AWF’s own model','A separate model that uses station reports only. It fills in as the backup and is being improved to one day take over. The Scoreboard shows its progress.');
    add('Measured through',md(F.anchor_date)+(ok(cov.targets)?', with reports from '+pct(cov.targets)+' of the cities':'')+'. Daily reports arrive about two days late.');
    const mc=((v2.model_change_check||{}).status||[]).filter(e=>e.level&&e.level!=='none');
    add('Model check',!v2.model_change_check?'Not run':mc.length?mc.map(e=>(MODELS.find(m=>m[0]===e.model)||[0,e.model])[1]+' '+(e.variable==='tmax'?'highs':'lows')+' have shifted by '+num(e.relative_bias_shift_c)+'°C'+(e.level==='watch'?' (watching)':' (likely changed)')).join('; '):'No weather model is behaving unusually');
    const dl=el('span');[['Forecast (JSON)',DATA.links.json],['Forecast (CSV)',DATA.links.csv],['Test results (JSON)',DATA.links.tests]].filter(r=>r[1]).forEach(([t,h],i)=>{if(i)dl.append(' ');dl.append(el('a',{href:h,text:t,cls:'tap'}))});add('Downloads',dl);x.append(kv)}))}

const pick=picker($('finder'),{id:'cityfind',label:'Search '+count(CITIES.length,'city','cities'),none:q=>'No forecast for “'+q+'”. AWF covers '+count(CITIES.length,'city','cities')+'.',
  items:CITIES.map((p,i)=>({v:i,label:p.label,find:DATA.nearby[p.label]||'',note:isBackup(days(p)[0])?'(backup forecast)':''})),on:i=>setCity(i)});
function setCity(i,keep){if(i!==cur)openDay=null;cur=i;pick.set(i);if(!keep){history.replaceState(null,'','#'+encodeURIComponent(CITIES[i].label));try{localStorage.setItem('awf-city',CITIES[i].label)}catch(e){}}render()}
function render(){const p=CITIES[cur];document.title=p.label+' forecast, AWF';top_(p);hourly(p);week(p);accuracy(p);about(p);chart(p);if(mapSetup.city)mapSetup.city(p)}
mapSetup();addEventListener('hashchange',()=>{const i=named();if(i>=0&&i!==cur)setCity(i,true)});
let kept=-1;try{const n=localStorage.getItem('awf-city');kept=CITIES.findIndex(p=>p.label===n)}catch(e){}
const first=named()>=0?named():kept,toronto=CITIES.findIndex(p=>p.label==='Toronto');setCity(first>=0?first:Math.max(0,toronto),true);
matchMedia('(max-width:760px)').addEventListener('change',()=>week(CITIES[cur]));
$('foot').append(el('p',{},'Measured weather: Environment and Climate Change Canada (',el('a',{href:'https://eccc-msc.github.io/open-data/licence/readme_en/',text:'licence'}),'), NOAA NCEI and the US National Weather Service. Model forecasts by ',el('a',{href:'https://open-meteo.com/',text:'Open-Meteo.com'}),' (',el('a',{href:'https://creativecommons.org/licenses/by/4.0/',text:'CC BY 4.0'}),'). Not affiliated with or endorsed by any of them. Experimental, not an official forecast.'));
"""

# Places people may search for, listed under the nearby city AWF does forecast.
NEARBY = {
    "Toronto": "Mississauga|Brampton|Markham|Vaughan", "Kitchener-Waterloo": "Cambridge|Breslau",
    "Elora (near Guelph)": "Fergus", "Hamilton": "Burlington|Ancaster", "Vineland (Niagara)": "St. Catharines|Lincoln",
    "Oshawa": "Whitby|Ajax", "Muskoka": "Gravenhurst|Bracebridge", "Brantford": "Paris",
}


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def accuracy(root):
    """Typical miss for tomorrow's high: the main forecast and AWF's own model.

    From the scoreboard's replayed record; the holdout test stands in if there is none.
    """
    board = _read(root / "outputs/daily/scoreboard/scoreboard.json") or {}
    record = board.get("record") or {}
    try:
        rows = record["variables"]["tmax"]["by_lead"]
        sources = next(r for r in rows if r["lead_days"] == 1)["sources"]
        return {"awf": sources["awf"]["mae"], "own": sources.get("statistical", {}).get("mae"),
                "from": record.get("record_start") or record.get("first_issue")}
    except (KeyError, StopIteration, TypeError):
        pass
    test = _read(root / "evidence/awf_v2_holdout_test.json") or {}
    try:
        row = next(r for r in test["test"]["TMAX"] if r["lead_days"] == 1)
        return {"awf": row["awf_v2_mae"], "own": None, "from": test["test_period"][0]}
    except (KeyError, StopIteration, TypeError, IndexError):
        return {}


def hourly_view(root):
    """The hourly lists as published, plus each day's humidity and wind range."""
    data = hourly.load(root)
    if not data:
        return None
    cities = {}
    for sid, c in data["cities"].items():
        cities[sid] = {k: c[k] for k in (*hourly.FIELDS, "model_count")}
        cities[sid]["days"] = {d["date"]: [d["rh_min"], d["rh_max"], d["wind_max"], d["gust_max"]]
                               for d in c["farm"] if d["hours_covered"] == 24}
    return {"start": data["start_utc"], "cities": cities}


def render(root, offline_sample=False):
    root = Path(root)
    latest = json.loads((root / "outputs/daily/latest.json").read_text(encoding="utf-8"))
    forecast = json.loads((root / latest["json"]).read_text(encoding="utf-8"))
    # The page carries only what it shows. The full forecast stays available as a download.
    keep = ("anchor_date", "checked_at_utc", "coverage_at_anchor", "forecasts", "observed_recent", "network_state")
    shown = {k: forecast[k] for k in keep if k in forecast}
    shown["drivers"] = {"awf_v2_lead1_tmax": (forecast.get("drivers") or {}).get("awf_v2_lead1_tmax")}
    shown["awf_v2"] = {"model_change_check": (forecast.get("awf_v2") or {}).get("model_change_check")}
    health = _read(root / "outputs/daily/health.json") or {}
    tests = "evidence/awf_v2_holdout_test.json"
    data = {"forecast": shown, "health": {"status": health.get("status")}, "accuracy": accuracy(root), "offline_sample": offline_sample,
            "nearby": NEARBY, "hourly": hourly_view(root),
            "links": {"json": "../../../" + latest["json"], "csv": "../../../" + latest["csv"],
                      "tests": "../../../" + tests if (root / tests).exists() else None}}
    out = root / "outputs/daily/dashboard/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page("forecast", "Ontario forecast, AWF", "Daily highs, lows and chance of rain or snow for Ontario cities.",
                        BODY, map_js() + SCRIPT, data, CSS), encoding="utf-8")
    return out
