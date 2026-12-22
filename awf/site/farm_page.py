"""Render the farm page: what the coming week's weather means for animals and field work.

Pick a city and a day. Each measure gives a plain verdict, the number behind it and the
rule it uses. Anything that needs attention comes first. The measures are worked out in
awf/farm.py from the hourly forecast; this page only shows them.
"""

import json
from pathlib import Path

from .. import farm, hourly
from .common import page
from .dashboard import NEARBY

CSS = r"""
.top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:end;gap:20px 40px}
.finder{flex:0 1 340px}
#dayseg .seg{display:flex}#dayseg .seg button{flex:1 1 auto;padding-inline:10px}
.facts{display:grid;grid-template-columns:1fr 1fr;gap:0 48px;margin:12px 0 0}
.fact{border-top:1px solid var(--line);padding:20px 0 24px}
.facts .fact:nth-child(-n+2){border-top:0}
.fact .state{font-size:24px;line-height:1.25;font-weight:600;margin:6px 0 0}
.fact .state.act{display:flex;gap:10px;align-items:start}.fact .state svg{flex:none;width:24px;height:24px;margin-top:3px;color:var(--warn-edge)}
.fact p{margin-top:8px}
@media (max-width:760px){.finder{flex:1 1 100%}.facts{grid-template-columns:1fr}.facts .fact:nth-child(2){border-top:1px solid var(--line)}#dayseg .seg button{flex:1 1 24%;border-top:1px solid var(--line)}}
"""

BODY = r"""<main id="main" class="wrap">
<section aria-labelledby="city"><div id="alerts"></div>
<div class="top"><div><h1 id="city">Farm weather</h1><p class="sub" id="where" style="margin-top:6px"></p></div><div class="finder" id="finder"></div></div>
<div aria-live="polite"><p class="lead" id="gist"></p></div><p class="sub" id="meta"></p></section>
<section aria-labelledby="hday" id="daysec"><h2 id="hday">Pick a day</h2><div id="dayseg" class="group"></div><div aria-live="polite"><div class="facts" id="facts"></div></div>
<div class="group" id="tables"></div></section>
<section aria-labelledby="hrule"><h2 id="hrule">How to read this</h2><p>These are published rules of thumb applied to outdoor air at the city’s weather station. Barns, hutches and fields differ, so check conditions on your farm. For feeding or animal health, ask your vet or nutritionist. For spraying, the product label decides.</p><div class="group" id="rules"></div></section>
</main>
<footer><div class="wrap" id="foot"></div></footer>"""

SCRIPT = r"""
const C=DATA.cities,ont=d=>new Date(d).toLocaleDateString('en-CA',{timeZone:'America/Toronto',year:'numeric',month:'2-digit',day:'2-digit'}),today=ont(Date.now());
const days=c=>(c.farm||[]).filter(d=>d.date>=today&&(d.hours_covered>=20||d.date===today));
const hour=h=>h===0||h===24?'midnight':h===12?'noon':(h%12)+(h<12?' am':' pm');
const spans=r=>list(r.map(([a,b])=>hour(a)+' to '+hour(b+1)));
const hrs=(n,d)=>n>=d.hours_covered?(d.hours_covered<24?'the rest of the day':'all day'):count(n,'hour');
let cur=0,day=null;
// Each measure: name, needs attention, verdict, explanation.
function facts(d){const out=[],na='Not available: humidity and wind did not arrive with this update.';
  const c=d.cold,deep=c.older_hours>0,low='Low of '+num(c.low,0)+'°C'+(d.hours_covered<20?' for the rest of today. ':'. ');
  out.push({t:'Calves and cold',act:c.young_hours>0,s:c.older_hours?'Cold stress for all calves':c.young_hours?'Cold stress for young calves':'No cold stress',
    x:low+(c.young_hours?'Below 10°C, where calves under three weeks burn extra energy: '+hrs(c.young_hours,d)+'. '+(deep?'Below 0°C, where older calves do too: '+hrs(c.older_hours,d)+'. ':'')+'Rule of thumb for young calves outdoors: about '+num(c.milk_l)+' L more whole milk a day each.':'It stays above 10°C.')});
  const h=d.heat;out.push({t:'Cows and heat',act:!!h&&h.level!=='none',s:!h?'Not available':h.level==='none'?'No heat stress':cap(h.level)+' heat stress',
    x:!h?na:(h.level==='none'?'The heat and humidity index peaks at '+h.thi_max+'. Dairy cows start to be affected at about 68.':'The heat and humidity index reaches '+h.thi_max+'. Hours at 68 or more: '+hrs(h.hours,d)+'.')+(d.pig_hours?' Warm enough to affect pigs (over 23°C): '+hrs(d.pig_hours,d)+'.':'')});
  const s=d.spray;out.push({t:'Spraying',act:false,s:!s.in_season?'Out of season':!s.known?'Not available':s.good.length?'Good '+spans(s.good):s.caution.length?'With caution '+spans(s.caution):'No good window',
    x:!s.in_season?'Spray windows appear from April to October.':!s.known?na:(s.good.length&&s.caution.length?'With caution, as wind picks up: '+spans(s.caution)+'. ':'')+'Looks for light wind at the boom, dry leaves and two dry hours after.'});
  out.push({t:'Freezing',act:d.freezing_hours>0,s:d.freezing_hours?'Below freezing '+(d.freezing_hours>=d.hours_covered?hrs(d.freezing_hours,d):'for '+hrs(d.freezing_hours,d)):'Stays above freezing',
    x:d.freezing_hours?low+'Check water lines, waterers and anything left outside.':low});
  const p=d.plan,wind=ok(d.gust_max);out.push({t:'Wind, snow and deliveries',act:p.wind||p.snow,s:p.wind&&p.snow?'Strong gusts and heavy snow':p.wind?'Strong gusts':p.snow?'Heavy snow':wind?'Nothing unusual':'Not available',
    x:(wind?'Gusts up to '+num(d.gust_max,0)+' km/h. ':'Wind did not arrive with this update. ')+(ok(d.snow_cm)&&d.snow_cm>0?'Snow: about '+num(d.snow_cm)+' cm. ':'')+(ok(d.rain_mm)?(d.rain_mm<.1?'No rain or snow expected.':'Rain and melted snow: about '+num(d.rain_mm)+' mm.'):'')});
  out.push({t:'Humidity',act:false,s:ok(d.rh_max)?d.rh_min+'% to '+d.rh_max+'%':'Not available',x:ok(d.rh_max)?'Outdoor humidity through the day. Useful when setting barn ventilation.':na});
  return out.filter(f=>f.act).concat(out.filter(f=>!f.act))}
function show(d){const g=$('facts');g.replaceChildren(...facts(d).map(f=>{const st=el('p',{cls:'state'+(f.act?' act':'')});
    if(f.act){const s=S('svg',{viewBox:'0 0 24 24',role:'img','aria-label':'Needs attention'});s.append(S('path',{d:'M12 3.5 22 20.5H2Z',fill:'none',stroke:'currentColor','stroke-width':2,'stroke-linejoin':'round'}),S('path',{d:'M12 10v4.5M12 17.2v.6',stroke:'currentColor','stroke-width':2,'stroke-linecap':'round'}));st.append(s)}
    st.append(el('span',{text:f.s}));return el('div',{cls:'fact'},el('h3',{text:f.t}),st,el('p',{cls:'sub',text:f.x}))}))}
function gist(ds){const x=[],names=f=>{const a=ds.filter(f);return a.length===ds.length?'every day':list(a.map(d=>d.date===today?'today':wk(d.date,true)))};
  if(ds.some(d=>d.heat&&d.heat.level!=='none'))x.push('heat stress for dairy cows '+names(d=>d.heat&&d.heat.level!=='none'));
  if(ds.some(d=>d.cold.older_hours))x.push('cold stress for calves '+names(d=>d.cold.older_hours));else if(ds.some(d=>d.cold.young_hours))x.push('cold stress for young calves '+names(d=>d.cold.young_hours));
  if(ds.some(d=>d.plan.wind))x.push('strong gusts '+names(d=>d.plan.wind));if(ds.some(d=>d.plan.snow))x.push('heavy snow '+names(d=>d.plan.snow));
  const sp=d=>d.spray.in_season&&d.spray.good.length>0;if(ds.some(sp))x.push('good spraying hours '+names(sp));
  return x.length?'In the coming days: '+x.join('; ')+'.':'Nothing on this list needs attention in the coming days.'}
function render(){const c=C[cur];document.title='Farm weather, '+c.label+', AWF';$('city').textContent='Farm weather';$('where').textContent=c.label;const ds=days(c);$('daysec').classList.toggle('hide',!ds.length);
  if(!ds.length){$('gist').textContent=c.farm?'This forecast has run out.':'There is no hourly forecast for this city in this update.';return}
  if(!ds.some(d=>d.date===day))day=ds[0].date;$('gist').textContent=gist(ds);const at_=ds.find(d=>d.date===day);
  $('dayseg').replaceChildren();seg($('dayseg'),'Day',ds.map(d=>[d.date,d.date===today?'Today':wk(d.date)+' '+md(d.date).split(' ')[1]]),day,v=>{day=v;[...$('dayseg').querySelectorAll('button')].forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.v===v)));$('hday').textContent=title(v);show(ds.find(d=>d.date===v))});
  const title=v=>(v===today?'Today, ':'')+wk(v,true)+', '+md(v);$('hday').textContent=title(day);show(at_);
  $('tables').replaceChildren(more('Show the week as a table',x=>x.append(tableOf('Farm measures for '+c.label,['Day','Low °C','Heat index, peak','Humidity %','Gusts, km/h','Rain, mm','Snow, cm','Hours below 0°C'],
    ds.map(d=>[wk(d.date)+' '+md(d.date),num(d.cold.low),d.heat?String(d.heat.thi_max):'not available',ok(d.rh_max)?d.rh_min+' to '+d.rh_max:'not available',num(d.gust_max,0),num(d.rain_mm),num(d.snow_cm),String(d.freezing_hours)])))))}
if(!C.length)$('gist').textContent='No farm forecast is available yet. It appears after the next daily update.',$('daysec').classList.add('hide');
else{const age=Math.round((at(today)-at(ont(DATA.issued)))/864e5);if(age>=2)$('alerts').append(notice('This forecast is '+count(age,'day')+' old','It has not been updated since '+md(ont(DATA.issued))+'.'));
  $('meta').textContent='Updated '+clock(DATA.issued)+'. New, and not yet checked against what happened. Daily highs and lows are the tested part of AWF.';
  const pick=picker($('finder'),{id:'cityfind',label:'Search '+count(C.length,'city','cities'),none:q=>'No forecast for “'+q+'”.',items:C.map((c,i)=>({v:i,label:c.label,find:DATA.nearby[c.label]||'',note:c.farm?'':'(not available)'})),on:i=>go(i)});
  const go=(i,keep)=>{cur=i;pick.set(i);if(!keep){history.replaceState(null,'','#'+encodeURIComponent(C[i].label));try{localStorage.setItem('awf-city',C[i].label)}catch(e){}}render()};
  const find=n=>C.findIndex(c=>c.label===n);let n='';try{n=decodeURIComponent(location.hash.slice(1))||localStorage.getItem('awf-city')||''}catch(e){}
  go([find(n),find('Toronto'),0].find(i=>i>=0),true)}
$('rules').append(more('The rules and where they come from',x=>{const ul=el('ul');DATA.sources.forEach(([what,who,url])=>ul.append(el('li',{},what+': ',el('a',{href:url,text:who,cls:'tap'}))));
  x.append(el('p',{text:'The heat and humidity index is (1.8 T + 32) − (0.55 − 0.0055 RH) × (1.8 T − 26), with T in °C and RH in %. Mild from 68, moderate from 72, severe from 80. Extra milk for calves under three weeks is 0.33 L a day for each 5°C below 15°C, using the day’s average temperature. Spraying needs 2 to 15 km/h of wind at the boom, taken as two thirds of the forecast wind at 10 m, and 9.6 km/h or less to count as good.'}),
    el('p',{text:'“Strong gusts” means 70 km/h or more and “heavy snow” means 10 cm or more in a day. Those two limits, and the two dry hours after spraying, are AWF’s own choice.'}),ul)}));
$('foot').append(el('p',{},'Humidity, wind and snow are plain averages of the Canadian, European and US models. Model forecasts by ',el('a',{href:'https://open-meteo.com/',text:'Open-Meteo.com'}),' (',el('a',{href:'https://creativecommons.org/licenses/by/4.0/',text:'CC BY 4.0'}),'). Experimental, not an official forecast or professional advice.'));
"""


def render(root):
    root = Path(root)
    data = hourly.load(root) or {"cities": {}, "issued_at_utc": None}
    latest = json.loads((root / "outputs/daily/latest.json").read_text(encoding="utf-8"))
    forecast = json.loads((root / latest["json"]).read_text(encoding="utf-8"))
    cities = [{"label": p["label"], "farm": data["cities"].get(p["station_identifier"], {}).get("farm")} for p in forecast["forecasts"]]
    if not data["cities"]:
        cities = []
    out = root / "outputs/daily/farm/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page("farm", "Farm weather, AWF", "Cold and heat stress, spraying, freezing and wind for Ontario farms, day by day.", BODY, SCRIPT,
                        {"cities": cities, "issued": data["issued_at_utc"], "sources": farm.SOURCES, "nearby": NEARBY}, CSS), encoding="utf-8")
    return out
