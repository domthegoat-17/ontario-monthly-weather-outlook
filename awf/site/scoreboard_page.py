"""Render the accuracy scoreboard as one self-contained HTML page.

Opens with one answer to "Can I trust it?", then one comparison chart with simple filters.
Everything else sits behind "Show more", and AWF's own model has a section of its own.

Rules this page keeps:
- the corrected average of the three models is the fair rival, so it always stands beside
  AWF, and where it is missing the page says so;
- replayed and live results are never added together, and each view names its days;
- AWF's own model never appears in the main comparison;
- every number and every "ahead" or "level" is worked out from the data in the page.
"""

from pathlib import Path

from .common import page

CSS = r"""
.filters{display:flex;flex-wrap:wrap;gap:20px 24px;align-items:end;margin-top:20px}
.filters>*{min-width:0}
.filters .grow{flex:1 1 100%}
.bars{list-style:none;margin:28px 0 0;padding:0}
.bars li{display:grid;grid-template-columns:300px 1fr 84px;align-items:center;gap:20px;min-height:56px;padding:8px 0}
.bars .name{line-height:1.25}.bars .name small{display:block;font-size:16px;color:var(--sub)}
.bars .me .name,.bars .fair .name,.bars .me .v,.bars .fair .v{font-weight:600}.bars .name small{font-weight:400}
.bars .b{height:16px;position:relative}.bars .b i{position:absolute;inset:0 auto 0 0;border-radius:0 4px 4px 0;background:var(--other);transition:width .45s ease-out}
.bars .me i{background:var(--accent)}.bars .fair i{background:var(--ink)}
.bars .v{text-align:right;white-space:nowrap}
.verdict{min-height:3em}
.steps{display:grid;grid-template-columns:1fr 1fr;gap:40px 48px;margin-top:28px}.steps>*{min-width:0}
.way{position:relative;height:16px;border-radius:8px;background:var(--line);margin:16px 0 10px}
.way i{position:absolute;inset:0 auto 0 0;border-radius:8px;background:var(--accent);min-width:16px}
.ends{display:flex;justify-content:space-between;gap:24px;color:var(--sub);line-height:1.3}.ends span:last-child{text-align:right}
@media (max-width:760px){.filters .row2{flex:1 1 100%}.bars li{grid-template-columns:1fr auto;gap:4px 16px;padding:10px 0}.bars .b{grid-column:1/-1;grid-row:2;height:12px}.steps{grid-template-columns:1fr}.filters .half{flex:1 1 40%}.filters select{width:100%}}
"""

BODY = r"""<main id="main" class="wrap">
<section aria-labelledby="h"><h1 id="h">Can I trust it?</h1><p class="lead" id="answer"></p><p id="fair"></p><p class="sub" id="basis"></p></section>
<section aria-labelledby="hc"><h2 id="hc">How far off is each forecast?</h2>
<div class="filters"><div class="grow" id="fmode"></div><div id="fvar" class="row2"></div>
<div class="half"><label for="lead">Forecast made</label><select id="lead"></select></div><div class="half"><label for="place">City</label><select id="place"></select></div></div>
<div id="livenote" class="group"></div>
<h3 id="view" style="margin-top:28px"></h3><p class="sub" id="viewnote" style="margin-top:4px"></p>
<ul class="bars" id="bars" aria-labelledby="view"></ul><div aria-live="polite"><p class="verdict" id="verdict"></p></div>
<div class="group" id="extra"></div></section>
<section aria-labelledby="ho"><h2 id="ho">How AWF’s own model is doing</h2><div id="own"></div></section>
</main>
<footer><div class="wrap" id="foot"></div></footer>"""

SCRIPT = r"""
const B=DATA,LIVE=B.live||{},REC=B.record&&(B.record.issue_days_scored||0)>0?B.record:null,liveDays=LIVE.issue_days_scored||0;
const NAME={awf:['AWF','the main forecast on this site'],consensus_bias_corrected:['All three models, averaged and corrected','the fairest comparison'],consensus:['All three models, averaged',''],
  gem_seamless:['Canadian model','GEM'],ecmwf_ifs025:['European model','ECMWF'],gfs_seamless:['US model','GFS'],climatology:['The usual temperature for the date','no forecast at all'],
  model_fraction_calibrated:['Share of the models showing rain, corrected','the fairest comparison'],model_fraction:['Share of the models showing rain','']};
const SINGLES=['gem_seamless','ecmwf_ifs025','gfs_seamless'],ORDER={t:['awf','consensus_bias_corrected','consensus',...SINGLES,'climatology'],p:['awf','model_fraction_calibrated','model_fraction','climatology']};
const WHAT={tmax:'daily high',tmin:'nightly low',pop:'chance of rain or snow'};
const st={mode:REC?'record':'live',v:'tmax',lead:'1',city:''};
(function(){let h=[];try{h=decodeURIComponent(location.hash.slice(1)).split('/')}catch(e){}if(h[0]==='live'||(h[0]==='record'&&REC))st.mode=h[0];if(WHAT[h[1]])st.v=h[1];if(/^[0-7]$/.test(h[2]||'')||h[2]==='near')st.lead=h[2];if(st.mode==='record'&&st.lead==='7')st.lead='1'})();
const book=()=>st.mode==='live'?LIVE:REC,vars=(b,v)=>((b||{}).variables||{})[v]||{},isPop=()=>st.v==='pop',key=v=>v==='pop'?'brier':'mae',fairKey=v=>v==='pop'?'model_fraction_calibrated':'consensus_bias_corrected';
const val=(x,v=st.v)=>v==='pop'?num(x,3):num(x,2)+'°C';
const ahead=L=>L==='near'?'1 to 3 days ahead':+L===0?'on the day itself':count(+L,'day')+' ahead';

// Average miss for one view. "1 to 3 days ahead" pools those days, weighted by the number of forecasts.
function scores(b,v,lead,city){const V=vars(b,v),m=key(v);
  if(city){const s=(V.stations||[]).find(x=>x.station===city);if(!s||!s.n)return null;const src={};ORDER.t.forEach(k=>{if(ok(s[k]))src[k]=s[k]});return ok(src.awf)?{n:s.n,src,ci:null}:null}
  const rows=(V.by_lead||[]).filter(r=>r.n&&(lead==='near'?r.lead_days>=1&&r.lead_days<=3:r.lead_days===+lead));if(!rows.length)return null;
  const sum={};let n=0;rows.forEach(r=>{n+=r.n;Object.entries(r.sources||{}).forEach(([k,s])=>{if(!ok(s[m]))return;const w=s.n||r.n,a=sum[k]=sum[k]||[0,0];a[0]+=s[m]*w;a[1]+=w})});
  const src={};Object.entries(sum).forEach(([k,a])=>src[k]=a[0]/a[1]);if(!ok(src.awf))return null;
  const f=rows.length===1?(rows[0].sources||{})[fairKey(v)]:null;return{n,src,ci:f&&f.awf_minus_mae_ci95||null}}
// How AWF compares with a rival, in words. With a 95% range that includes zero, or a gap under 2% when no range is stored, it is level.
function versus(a,r,ci){const d=(r-a)/r,level=ci?ci[0]<=0&&ci[1]>=0:Math.abs(d)<.02;return level?'level':d>0?(d<.06?'slightly ahead':'ahead'):(d>-.06?'slightly behind':'behind')}
const phrase={level:'about level with','slightly ahead':'only slightly ahead of',ahead:'ahead of','slightly behind':'slightly behind',behind:'behind'};

(function answer(){const b=REC||LIVE,s=scores(b,'tmax','1'),A=$('answer');
  if(!s){A.textContent='It is too early to say.';$('fair').textContent='Every forecast is saved when it is made and scored once the real temperatures arrive, about two days later. No results are in yet.';return}
  const far=(vars(b,'tmax').by_lead||[]).filter(r=>r.n&&r.lead_days>3&&ok(((r.sources||{}).awf||{}).mae)).pop(),use=s.src.climatology,two=scores(b,'tmax','2'),good=ok(use)&&s.src.awf<use/2&&two&&two.src.awf<two.src.climatology/2;
  A.textContent=(!REC?'So far, from a very short record: ':good?'For the next day or two, yes. ':'With care. ')+'AWF typically misses tomorrow’s high by '+num(s.src.awf)+'°C.'+(far?' '+count(far.lead_days,'day')+' ahead, that grows to '+num(far.sources.awf.mae)+'°C.':'');
  const bar=s.src.consensus_bias_corrected,sg=SINGLES.filter(k=>ok(s.src[k])),beat=sg.length&&sg.every(k=>s.src.awf<s.src[k]);
  $('fair').textContent='AWF blends the Canadian, European and US weather models and corrects them for each city. '+(ok(bar)?(beat?'It beats each model on its own, but the fairer test is a corrected average of all three. ':'The fair test is a corrected average of all three. ')+'AWF is '+phrase[versus(s.src.awf,bar,s.ci)]+' that: '+num(s.src.awf,2)+'°C against '+num(bar,2)+'°C.':'The fair test, a corrected average of all three, needs more days before it can be scored.');
  $('basis').textContent=(REC?'These figures come from replaying '+count(REC.issue_days_scored,'past day')+' with only the data known at the time. ':'')+'Live forecasts scored so far: '+count(liveDays,'day')+'.'})();

function options(sel,items,cur){sel.replaceChildren(...items.map(([v,t])=>{const o=el('option',{value:v,text:t});if(String(v)===String(cur))o.selected=true;return o}))}
function filters(){
  seg($('fmode'),'Which results',[...(REC?[['record','Replayed ('+count(REC.issue_days_scored,'day')+')']]:[]),['live','Live ('+count(liveDays,'day')+')']],st.mode,v=>{st.mode=v;go()});
  seg($('fvar'),'What is being forecast',[['tmax','High'],['tmin','Low'],['pop','Rain or snow']],st.v,v=>{st.v=v;if(v==='pop')st.city='';go()});
  const L=(vars(book(),st.v).by_lead||[]).filter(r=>r.n).map(r=>r.lead_days),rows=[...L.map(l=>[String(l),cap(ahead(l))])];if(L.some(l=>l>=1&&l<=3))rows.splice(L.filter(l=>l<1).length,0,['near',cap(ahead('near'))]);
  if(rows.length&&!rows.some(r=>r[0]===st.lead))st.lead=rows.some(r=>r[0]==='1')?'1':rows[0][0];
  options($('lead'),rows.length?rows:[['1','No results yet']],st.lead);
  const c=(vars(book(),st.v).stations||[]).map(s=>[s.station,s.label]).sort((a,b)=>a[1]<b[1]?-1:1);options($('place'),[['','All cities'],...c],st.city);$('place').disabled=!c.length}
// City results are stored for 1 to 3 days ahead only, so choosing a city moves to that range, and choosing another range moves back to all cities.
$('lead').onchange=e=>{st.lead=e.target.value;if(st.lead!=='near')st.city='';go()};
$('place').onchange=e=>{st.city=e.target.value;if(st.city)st.lead='near';go()};

function bars(){const s=scores(book(),st.v,st.lead,st.city),host=$('bars'),n=$('livenote'),place=st.city?((vars(book(),st.v).stations||[]).find(x=>x.station===st.city)||{}).label:'';
  $('hc').textContent=isPop()?'How good are the rain and snow chances?':'How far off is each forecast?';
  const fk=fairKey(st.v),noFair=s&&!ok(s.src[fk]);n.replaceChildren();
  if(st.mode==='live'&&(noFair||liveDays<(B.min_days_for_verdict||0)||!s))n.append(notice(s?'Too early to judge':'No live results yet',s?'This covers only '+count(liveDays,'live day')+'.'+(noFair?(isPop()?' The fairest comparison for rain and snow is not stored for live forecasts.':' The fairest comparison, the corrected average, needs more days before it can be shown here.'):''):'Live forecasts are scored about two days after they are made.'));n.classList.toggle('hide',!n.children.length);
  $('view').textContent=(isPop()?'Error score':'Typical miss')+' for the '+WHAT[st.v]+', '+ahead(st.lead)+(place?', '+place:'');
  $('viewnote').textContent=s?(isPop()?'0 is perfect, 1 is always wrong. ':'')+'Shorter is better. '+count(s.n,'forecast')+', '+(st.mode==='live'?'live':'replayed')+'.'+(st.city?' City results cover 1 to 3 days ahead.':''):'';
  const keys=s?ORDER[isPop()?'p':'t'].filter(k=>ok(s.src[k])):[],max=Math.max(...keys.map(k=>s.src[k]),0)||1,have=new Map([...host.children].map(li=>[li.dataset.k,li]));
  keys.forEach(k=>{let li=have.get(k);if(!li){li=el('li',{cls:k==='awf'?'me':k===fk?'fair':''},el('span',{cls:'name'},el('span'),NAME[k][1]?el('small',{text:NAME[k][1]}):null),el('span',{cls:'b','aria-hidden':'true'},el('i')),el('span',{cls:'v'}));li.dataset.k=k;li.querySelector('i').style.width='0'}
    have.delete(k);host.append(li);li.querySelector('.name span').textContent=k==='climatology'&&isPop()?'The usual odds for the date':NAME[k][0];li.querySelector('.v').textContent=val(s.src[k]);const i=li.querySelector('i');i.offsetWidth;i.style.width=s.src[k]/max*100+'%'});have.forEach(li=>li.remove());
  const V=$('verdict');if(!s){V.textContent='No results for this view yet.';return}
  const f=s.src[fk],w=ok(f)?versus(s.src.awf,f,s.ci):null;
  V.textContent=(!ok(f)?'Without the fairest comparison, this view cannot show whether AWF is really ahead.':'AWF is '+phrase[w]+' the fairest comparison here: '+val(s.src.awf)+' against '+val(f)+'.'+(w==='level'?' A gap this small could be chance.':''))
    +(st.mode==='live'&&!st.city?published():'')}
// Every live forecast visitors saw, backups included.
function published(){const x=(LIVE.published||{})[st.v];if(!x||!x.n||!ok(x.mae))return'';const f=(x.by_source||{}).statistical_fallback,o=(x.by_source||{}).awf_v2_previous_run;
  return' The chart needs all three models. Counting every forecast this site showed, 1 to 3 days ahead, the typical miss was '+val(x.mae)+' over '+count(x.n,'forecast')+(f&&f.n?', including '+count(f.n,'backup')+' that missed by '+val(f.mae):'')+(o&&o.n?', and '+o.n+' from an older model run that missed by '+val(o.mae):'')+'.'}

// Behind "Show more".
const SHORT={awf:'AWF',consensus_bias_corrected:'Corrected',model_fraction_calibrated:'Corrected',consensus:'Average',climatology:'Usual'},LONG={awf:'AWF',consensus_bias_corrected:'Corrected average',model_fraction_calibrated:'Share, corrected',consensus:'Average of three',climatology:'Usual for the date'};
const drawn=()=>{const f=fairKey(st.v),V=vars(book(),st.v).by_lead||[];return['awf',V.some(r=>r.n&&ok(((r.sources||{})[f]||{})[key(st.v)]))?f:'consensus','climatology']};
const kindOf=k=>k==='awf'?'accent':k==='climatology'?'other':'ink',scope=()=>st.mode==='live'?count(liveDays,'live day'):'replayed days';
const X=[more('How much harder is it further ahead?',x=>{const L=(vars(book(),st.v).by_lead||[]).filter(r=>r.n);if(L.length<2){x.append(el('p',{text:'This needs results for at least two ranges.'}));return}
    const ks=drawn().filter(k=>L.some(r=>ok(((r.sources||{})[k]||{})[key(st.v)]))),g=(r,k)=>((r.sources||{})[k]||{})[key(st.v)];
    x.append(el('p',{text:(isPop()?'Error score':'Typical miss')+' for the '+WHAT[st.v]+' by how far ahead the forecast was made, all cities, '+scope()+'.'}));
    lineChart(x,{label:'Accuracy by days ahead',n:L.length,x:i=>L[i].lead_days===0?'Same day':count(L[i].lead_days,'day'),ticks:L.map((_,i)=>i),lo:0,unit:(v,s)=>isPop()?num(v,2):num(v,s<1?1:0)+'°',start:Math.max(0,L.findIndex(r=>String(r.lead_days)===st.lead)),
      series:ks.map(k=>({name:LONG[k],short:SHORT[k],kind:kindOf(k),values:L.map(r=>g(r,k))})),say:i=>[el('b',{text:cap(ahead(L[i].lead_days))+': '}),ks.filter(k=>ok(g(L[i],k))).map(k=>LONG[k]+' '+val(g(L[i],k))).join(', ')+'.']});
    x.append(tableOf('By days ahead',['Forecast made',...ks.map(k=>LONG[k])],L.map(r=>[cap(ahead(r.lead_days)),...ks.map(k=>val(g(r,k)))])))}),
  more('Has it been steady over time?',x=>{const T=(vars(book(),st.v).timeline||[]).filter(d=>d.awf_n);if(T.length<2){x.append(el('p',{text:isPop()?'Day by day results are kept for highs and lows only.':'This starts after two scored days.'}));return}
    const win=st.mode==='live'?7:30,ks=drawn().filter(k=>k!=='climatology'&&T.some(d=>d[k+'_n'])),avg=(rows,k)=>{let s=0,n=0;rows.forEach(d=>{if(d[k+'_n']){s+=d[k+'_sum'];n+=d[k+'_n']}});return n?s/n:null},full=T.length>=2*win?win-1:0,roll=ks.map(k=>T.map((_,i)=>i<full?null:avg(T.slice(Math.max(0,i-win+1),i+1),k)));
    x.append(el('p',{text:'Typical miss for the '+WHAT[st.v]+' over the previous '+win+' days, forecasts made 1 to 3 days ahead, all cities, '+scope()+'.'}));
    const firsts=T.map((d,i)=>i).filter(i=>st.mode==='live'||(i&&T[i].date.slice(0,7)!==T[i-1].date.slice(0,7)));
    lineChart(x,{label:'Accuracy over time',n:T.length,x:i=>st.mode==='live'?md(T[i].date):my(T[i].date),ticks:firsts,lo:0,unit:(v,s)=>num(v,s<1?1:0)+'°',series:ks.map((k,j)=>({name:LONG[k],short:SHORT[k],kind:kindOf(k),values:roll[j]})),
      say:i=>[el('b',{text:win+' days to '+mdy(T[i].date)+': '}),i<full?'not enough days yet.':ks.map((k,j)=>LONG[k]+' '+val(roll[j][i])).join(', ')+'.']});
    const months=[...new Set(T.map(d=>d.date.slice(0,7)))].reverse();x.append(tableOf('By month',['Month',...ks.map(k=>LONG[k])],months.map(m=>{const r=T.filter(d=>d.date.startsWith(m));return[my(m),...ks.map(k=>val(avg(r,k)))]})))}),
  more('How often is AWF closer?',x=>{const T=vars(book(),st.v).timeline||[],min=B.min_cases_per_day||1;const rows=['consensus_bias_corrected','consensus',...SINGLES].map(k=>{let d=0,w=0;T.forEach(r=>{if((r.awf_n||0)<min||!r[k+'_n'])return;d++;if(r.awf_sum/r.awf_n<r[k+'_sum']/r[k+'_n'])w++});return[k,w,d]}).filter(r=>r[2]);
    if(!rows.length){x.append(el('p',{text:isPop()?'Days are counted for highs and lows only.':'No complete days yet.'}));return}
    x.append(el('p',{text:'Days on which AWF’s '+WHAT[st.v]+' forecasts, made 1 to 3 days ahead, were closer on average across all cities, '+scope()+'. Half would be a coin flip.'}),tableOf('Days AWF was closer',['Compared with','Days closer','Share'],rows.map(([k,w,d])=>[NAME[k][0]+(NAME[k][1]?' ('+NAME[k][1]+')':''),w.toLocaleString('en-CA')+' of '+d.toLocaleString('en-CA'),pct(w/d)])))}),
  more('City by city',x=>cities(x)),
  more('How the scoring works',x=>{x.append(el('ul',{},[REC?'Replayed results rerun AWF day by day from '+mdy(REC.record_start||REC.first_issue)+', using only the data available on each day and settings fixed beforehand.':null,
    'Live results use forecasts this site really published'+(LIVE.first_issue?', from '+mdy(LIVE.first_issue):'')+'. They are saved when made and never edited. The two are never added together.',
    'Every forecast is scored on the same cities and days. The typical miss is the average gap between the forecast and what the station measured.',
    'The corrected average takes the three models, averages them and removes each one’s recent error. Anyone could do this, so a better forecast has to beat it.',
    'A gap counts as level when its 95% range includes zero. Where no range is stored, it counts as level under 2%.',
    'Replays stop at 6 days ahead, because no older model runs are archived to test day 7 fairly.','Rain or snow means 1 mm or more. Its error score is the Brier score.'].filter(Boolean).map(t=>el('li',{text:t}))),el('p',{},el('a',{href:'scoreboard.json',text:'Download all results (JSON)'})))})];
$('extra').append(...X);
let sk=1,sd=1;
function cities(x,focus){const S0=isPop()?[]:vars(book(),st.v).stations||[],f=S0.some(s=>ok(s.consensus_bias_corrected))?'consensus_bias_corrected':'consensus';
  const rows=S0.filter(s=>ok(s.awf)&&ok(s[f])).map(s=>[s.label,s.awf,s[f],s[f]-s.awf]);if(!rows.length){x.append(el('p',{text:isPop()?'City results are kept for highs and lows only.':'No city results yet.'}));return}
  rows.sort((a,b)=>(a[sk]<b[sk]?-1:a[sk]>b[sk]?1:0)*sd);const up=rows.filter(r=>r[3]>0).length;
  const heads=['City','AWF',LONG[f],'AWF closer by'].map((t,i)=>{const b=el('button',{type:'button',cls:'sort',text:t+(sk===i?(sd>0?' ▲':' ▼'):'')});b.onclick=()=>{sd=sk===i?-sd:i===3?-1:1;sk=i;x.replaceChildren();cities(x,i)};return el('th',{scope:'col','aria-sort':sk===i?(sd>0?'ascending':'descending'):'none'},b)});
  x.append(el('p',{text:'Typical miss for the '+WHAT[st.v]+', 1 to 3 days ahead, '+scope()+'. AWF’s figure is lower in '+up+' of '+rows.length+' cities, though many gaps are small. Choose a heading to sort.'}),tableOf('City by city',heads,rows.map(r=>[r[0],val(r[1]),val(r[2]),(r[3]>0?'+':'')+num(r[3],2)+'°C'])));
  if(focus!=null)x.querySelectorAll('.sort')[focus].focus()}

// AWF's own model: always apart from the forecast above.
(function own(){const h=$('own'),g=B.own_model_gate;if(!g||!g.variables){h.append(el('p',{text:'No progress report is available yet.'}));return}
  const need=g.min_live_days,vs=['tmax','tmin'].filter(v=>g.variables[v]),live=vs.length?Math.min(...vs.map(v=>g.variables[v].live_days||0)):0;
  h.append(el('p',{cls:'lead',text:g.passed?'It has passed its test.':'It is not ready yet.'}),el('p',{text:'This is a second, separate model. It learns from weather station reports alone and uses no other forecast. The goal is for it to take over as the main forecast one day. For now it only fills in as the backup.'}));
  const grid=el('div',{cls:'steps'});vs.forEach(v=>{const G=g.variables[v],isLive=(G.live_days||0)>=need,s=((isLive?G.live:G.record)||{}).sources||{},m=k=>(s[k]||{}).mae,p=ok(G.progress)?Math.max(0,Math.min(1,G.progress)):null,box=el('div',{},el('h3',{text:v==='tmax'?'Daily highs':'Nightly lows'}));
    if(p==null||!ok(m('statistical'))){box.append(el('p',{text:'Not enough results yet.'}));grid.append(box);return}
    const i=el('i');i.style.width=p*100+'%';box.append(el('p',{text:'Typical miss: '+val(m('statistical'),v)+'. That is '+pct(p)+' of the way from a simple guess to its target.'}),el('div',{cls:'way','aria-hidden':'true'},i),el('div',{cls:'ends'},el('span',{},'Simple guess',el('br'),val(m('climatology'),v)),el('span',{},'Target',el('br'),val(m('consensus_bias_corrected'),v))),
      el('p',{cls:'sub',text:'1 to 3 days ahead, '+(isLive?'live':'replayed over '+count((G.record||{}).days||0,'past day'))+'.'}));grid.append(box)});
  const i=el('i');i.style.width=Math.min(1,live/need)*100+'%';if(!live)i.style.display='none';
  h.append(grid,el('h3',{text:'Live test',style:'margin-top:36px'}),el('p',{text:count(live,'live day')+' counted of the '+need+' it needs.'}),el('div',{cls:'way','aria-hidden':'true'},i),el('p',{cls:'sub',text:'To take over, it must clearly beat its target for both highs and lows over at least '+need+' live days. The simple guess is the usual temperature for the date. The target is the corrected average of the three weather models.'}))})();

function go(){filters();history.replaceState(null,'','#'+[st.mode,st.v,st.lead].join('/'));bars();X.forEach(d=>d.redraw())}
filters();bars();
$('foot').append(el('p',{},'Results through '+(B.observations_through?mdy(B.observations_through):'an unknown date')+'. Measured temperatures: Environment and Climate Change Canada. Model forecasts by ',el('a',{href:'https://open-meteo.com/',text:'Open-Meteo.com'}),' (',el('a',{href:'https://creativecommons.org/licenses/by/4.0/',text:'CC BY 4.0'}),'). Experimental, not an official forecast.'));
"""


def render_page(root, board):
    # The page carries only what it shows. The full results stay available as scoreboard.json.
    data = {k: board[k] for k in ("live", "record", "own_model_gate", "observations_through", "min_cases_per_day",
                                  "min_days_for_verdict") if k in board}
    for book in ("live", "record"):
        if data.get(book):
            data[book] = {k: v for k, v in data[book].items() if k not in ("gaps", "own_vs_bar")}
            data[book]["variables"] = {name: {k: v for k, v in var.items() if k in ("by_lead", "stations", "timeline")}
                                       for name, var in (data[book].get("variables") or {}).items()}
    out = Path(root) / "outputs/daily/scoreboard/index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page("scoreboard", "Scoreboard, AWF", "How accurate the AWF forecast has been, against the models it has to beat.",
                        BODY, SCRIPT, data, CSS), encoding="utf-8")
    return out
