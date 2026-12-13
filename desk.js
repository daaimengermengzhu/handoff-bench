'use strict';
const {orders,rows,controls,summary}=globalThis.HANDOFF;
const $=q=>document.querySelector(q);
const esc=x=>String(x).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const keys=Object.keys(orders);
const modes=['split','joined','receipt','dispatch'];
const labels=['Split reads','One read','Copy receipt','Direct result'];
const notes=[
  'Read the ticket and timetable separately. The model computes the answer.',
  'Bundle the same records into a single read. The model still does the math.',
  'The tool computes the answer first. The model copies it into a report.',
  'The model chooses one of three services. The selected tool returns the final result.'
];
const titles=['Transfer time','Pickup deadline','Bay capacity','Window length','Paper stock','Last opening'];
const times=v=>v.split(':').reduce((h,m)=>Number(h)*60+Number(m));
const fmt=v=>v.toLocaleString('en-US');
const ms=t=>t<100? t.toFixed(2)+' ms':(t/1000).toFixed(2)+' s';
const name=s=>({MEETS:'On time',LATE:'Late',NO_STOCK:'No stock',NO_SLOT:'No slot'})[s]||'No report';
const hash=(id,mode)=>'#case/'+id+'/'+mode;
const data=(id,mode)=>rows.find(r=>r.case===id && r.mode===mode);
const ids=k=>'0'+(k+1);
let current='A11', method='receipt', timer, page, active;
const cutTime=o=>o.shift.setup_minutes+Math.ceil(o.press.sheets/o.shift.sheets_per_minute);
const van=`<g stroke="#151d20" stroke-width="2.5" stroke-linejoin="round">
 <path d="M3 8h65v16h20l14 16v15H3Z" fill="#ff6c37"/>
 <path d="M68 24V8H4v39h64ZM74 29h11l10 12H74Z" fill="#fff8e6"/>
 <path d="m18 37 5-19h6l-1.8 6.5h8.5l1.8-6.5h6l-5 19h-6l1.8-6.7h-8.5L24 37Z" stroke="none" fill="#e34a17"/>
 <path d="M0 55h105m-56-21h12M94 47h8"/><path d="M-5 19h14m-35 13h33m-23 10h18" stroke="#ff6c37" stroke-width="3"/>
 <circle cx="20" cy="55" r="9" fill="#192427" stroke="#faf4df"/><circle cx="83" cy="55" r="9" fill="#192427" stroke="#faf4df"/>
 <circle cx="20" cy="55" r="3" fill="#faf4df"/><circle cx="83" cy="55" r="3" fill="#faf4df"/></g>`;

function story(o){
  const isSecond=o.id.endsWith('1');
  return ({
    transfer:isSecond?'One minute too late.':'Just in time for Bay 1.',
    pickup:isSecond?'One minute past pickup.':'Ready right at pickup.',
    capacity:isSecond?'One sheet over the limit.':'A bay filled to the limit.',
    duration:isSecond?'A minute short on trim time.':'Exactly enough trim time.',
    paper:isSecond?'One extra pass needs a sheet.':'The last sheet is full.',
    last:isSecond?'No opening left.':'The final bay fits.'
  })[o.pair];
}

function explanation(o) {
  const p=o.press,b=o.shift.bays,t=o.target;
  const rest=t.status==='NO_SLOT'?'No later bay is available.':t.ready==='-'?'':`Ready at <b>${t.ready}</b>, ${times(t.ready)===times(p.pickup)?'right at pickup':Math.abs(times(t.ready)-times(p.pickup))+' min '+(t.ready>p.pickup?'after':'before')+' pickup'}.`;
  const why={
    transfer:`Arrival at ${p.arrives} ${p.arrives>b[0].start?'misses':'meets'} the fixed ${b[0].start} start. `,
    pickup:`The first available bay starts at ${b[1].start} and needs ${cutTime(o)} min. `,
    capacity:`Bay 2 holds ${b[1].limit} sheets. This job needs ${p.sheets}. `,
    duration:`Trimming takes ${cutTime(o)} min. Bay 2 has ${times(b[1].end)-times(b[1].start)} min. `,
    paper:`At 21 per sheet, ${fmt(p.pieces)} pieces need ${p.sheets} sheets. The shop has ${p.stock}. `,
    last:`The first two bays cannot take this order. Bay 3 has room for ${b[2].limit} of ${p.sheets} sheets. `
  };
  return why[o.pair]+rest;
}

function scheduleDrawing(o,compact) {
  const p=o.press, bays=o.shift.bays, t=o.target;
  const W=compact?426:770, left=compact?61:86, right=W-21;
  const from=times(bays[0].start)-14, to=times(bays[2].end)+3;
  const x=t=>left+(right-left)*(t-from)/(to-from);
  const at=s=>x(times(s)), drop=at(p.arrives), deadline=at(p.pickup);
  const noPaper=t.status==='NO_STOCK';
  let grid='';
  for(let i=0;i<9;i++){
    const a=times(bays[0].start)+10*i, tick=String(Math.floor(a/60)).padStart(2,'0')+':'+String(a%60).padStart(2,'0');
    grid+=`<path d="M${x(a)} 99v157" stroke="#314344" stroke-dasharray="2 4" />
      ${compact&&i%2?'':`<text x="${x(a)}" y="277" text-anchor="middle" class="axis">${tick}</text>`}`;
  }
  const slots=bays.map((b,i)=>{
    const y=108+i*50, a=at(b.start), end=at(b.end), win=b.start===t.start;
    const label=win?'Fits':noPaper?'Held':o.why[i]||'Later';
    return `<g>
      <text x="0" y="${y+23}" class="bay-label">Bay ${i+1}</text>
      <rect x="${a}" y="${y}" width="${end-a}" height="34" rx="4" fill="${win?'#c2ef9b':'url(#hatch)'}" stroke="${win?'#c2ef9b':'#748282'}"/>
      <text x="${(a+end)/2}" y="${y+22}" text-anchor="middle" class="slot-label ${win?'green':''}">${compact?(win?'Fits':noPaper?'Held':o.why[i]?'Out':'Later'):label}</text>
      ${win?`<path d="M${a} ${y+38}H${at(t.ready)}" stroke="#c2ef9b" stroke-width="2"/><circle cx="${at(t.ready)}" cy="${y+38}" r="4" fill="#c2ef9b"/>`:''}
    </g>`;
  }).join('');
  const arrivalCaption=noPaper?'Held':p.arrives;
  return `<svg class="schedule" viewBox="0 0 ${W} 288" role="img" aria-label="${esc(noPaper?'Blocked before printing.':('Van arrives at '+p.arrives+'. '))}${bays.map((b,i)=>'Bay '+(i+1)+' opens '+b.start+', closes '+b.end+', limit '+b.limit+'. ').join('')}Pickup ${p.pickup}.">
  <defs><pattern id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(32)"><rect width="8" height="8" fill="#283738"/><path d="M1 0V8" stroke="#415151" stroke-width="2"/></pattern></defs>
  ${grid}<path d="M0 90H${right}" stroke="#516263"/><path d="M0 84H${right}" stroke="#687574" stroke-dasharray="12 9"/>
  <g transform="translate(${drop-(compact?67:98)},${compact?39:24}) scale(${compact?.66:.96})" opacity="${noPaper?.38:1}">${van}</g>
  <text x="${drop+10}" y="42" class="arrive small">${noPaper?'STOCK':'ARRIVAL'}</text><text x="${drop+10}" y="69" class="arrive big">${arrivalCaption}</text>
  <text x="${deadline-6}" y="15" text-anchor="end" class="small">PICKUP · ${p.pickup}</text>
  <path d="M${deadline} 4h18l-6 6 6 6h-18Z" fill="#f5eedb"/>
  ${slots}
  <path d="M${deadline} 4V254" stroke="#f5eedb" stroke-dasharray="5 4" stroke-width="1.6"/>
  ${noPaper?'':`<path d="M${drop} 90V254" stroke="#ff754b" stroke-width="2.4"/><circle cx="${drop}" cy="90" r="5" fill="#ff754b"/>`}
  </svg>`;
}

function ticket(o,r){
 const block=(ans,title,bad)=>`<section class="verdict ${bad?'bad':''}">
     <div class="block-title"><span>${title}</span><span class="outcome">${name(ans?.status)}</span></div>
     <div class="hours"><div><small>Start</small>${ans?.start==='-'?'—':ans?.start||'—'}</div><span class="arrow">→</span><div><small>Ready</small>${ans?.ready==='-'?'—':ans?.ready||'—'}</div></div>
   </section>`;
 return `<aside class="ticket">
   <div class="ticket-top"><span>Ticket / ${r.case}</span><strong class="${r.exact?'correct':'wrong'}">${r.exact?'✓ Exact match':r.promise?'× False promise':'× Mismatch'}</strong></div>
   ${block(r.answer,r.mode==='dispatch'?'Tool result':'Model report',!r.exact)}
   ${block(o.target,'Minute replay',false)}
   <div class="stamp">${explanation(o)}</div>
 </aside>`;
}

function desk(o,r){
 const id=o.id, p=o.press, position=keys.indexOf(id), idx=modes.indexOf(r.mode);
 const twin=orders[id.slice(0,2)+(id[2]==='1'?0:1)];
 const switchTo=(k,s)=>`<a href="${hash(k,method)}" ${k===id?'aria-current="true"':''}>${s}</a>`;
 return `<section class="options">
    <div class="choose"><label>Case
     <select aria-label="Boundary" id="scenario">${titles.map((t,i)=>`<option value="${i+1}" ${id[1]==i+1?'selected':''}>${ids(i)}  ${t}</option>`).join('')}</select></label>
     <div class="group" aria-label="Clock">${['A','B'].map(c=>switchTo(c+id.slice(1),'Shift '+c)).join('')}</div>
    </div>
    <div class="browse"><a class="arrowBtn" aria-label="Previous ticket" href="${hash(keys[(position+23)%24],method)}">←</a> ${String(position+1).padStart(2,'0')} / 24 <a class="arrowBtn" aria-label="Next ticket" href="${hash(keys[(position+1)%24],method)}">→</a></div>
  </section>
  <section class="lead">
    <div><h1>${story(o)}</h1><p>${fmt(p.pieces)} passes · ${p.sheets} sheets · ${cutTime(o)} min to trim · Pickup ${p.pickup}</p></div>
    <div class="twin"><span>${o.change}</span><div class="group">${[o,twin].sort((a,b)=>a.id.localeCompare(b.id)).map(c=>switchTo(c.id,c.value)).join('')}</div></div>
  </section>
  <div class="modes" aria-label="Agent design">
    ${modes.map((m,i)=>`<a href="${hash(id,m)}" ${m===method?'aria-current="true"':''}><small>${ids(i)}</small> ${labels[i]}</a>`).join('')}
  </div>
  <div class="board">
    <section class="diagram">
      <div class="diagramhead"><span>Cutroom / ${id[0]} shift</span><span>${p.stock<p.sheets?'Stock hold':'Press done '+p.printed+'  →  '+p.ride_minutes+' min ride'}</span></div>
      <div id="chart">${scheduleDrawing(o,small.matches)}</div>
      <div class="baytable">${o.shift.bays.map((b,i)=>`<div><b>Bay ${i+1}</b> ${b.start}–${b.end}<small>${b.limit} sheets · ${p.stock<p.sheets?'Held':o.why[i]||'Later'}</small></div>`).join('')}</div>
    </section>
    ${ticket(o,r)}
  </div>
  <section class="trace-section">
    <div class="trace-title"><h2>Agent trace</h2><span class="metric">${r.calls} model call${r.calls===1?'':'s'} · ${fmt(r.input+r.output)} tokens</span>
      <button id="play">▶ Replay ${ms(r.ms)}</button>
    </div>
    <p>${notes[idx]}</p>
    <div class="trace-bottom">
      <div class="waterfall">${r.events.map((event,i)=>`<button class="event" data-event="${i}"><span>${event.op==='chat'?'Qwen3 · 4B':event.name}</span><span class="track"><i class="${event.op}" style="left:${100*event.at/r.ms}%;width:${100*event.ms/r.ms}%"></i></span><span>${ms(event.ms)}</span></button>`).join('')}</div>
      <div id="detail"></div>
    </div>
    <div class="meta"><span>Trace ID · ${r.trace}</span><button class="under" id="export">Download this run ↓</button></div>
    <div class="footnote">Recorded on a local model. Replay follows measured time. Tool markers are at least 4 pixels wide. <a href="#results">See all 96 runs →</a></div>
  </section>`;
}

function results(){
 return `<section class="section"><p class="eyebrow">24 tickets × 4 approaches</p>
 <h1>Keep the receipt intact.</h1>
 <p class="summary">Asking a small model to restate an already correct result introduced four errors in 24 trials. Returning the tool’s result directly preserved all 24. Alternate questions still exposed one routing failure.</p>
 <div class="table"><table><caption>Primary block · each method saw every ticket</caption>
 <thead><tr>${['Approach','Exact','Both twins','False promises','Median','Tokens','Calls'].map(h=>`<th>${h}</th>`).join('')}</tr></thead>
 <tbody>${modes.map((m,i)=>{const t=summary[m];return `<tr><td><a href="${hash(current,m)}">${labels[i]} ↗</a></td><td>${t.exact}/24</td><td>${t.pairs}/12</td><td>${t.falsePromises}/12</td><td>${ms(t.medianMs)}</td><td>${fmt(t.input+t.output)}</td><td>${t.calls}</td></tr>`}).join('')}</tbody>
 </table></div>
 <p>Both twins means the answers on both sides of the boundary matched exactly. A false promise is an on-time report for one of the twelve late or blocked tickets. Token and model call counts are totals.</p>
 <h2>Open any run</h2><p>Each cell opens a recorded example. Green checks match all three fields. Crosses miss at least one.</p>
 <div class="matrices">${['A','B'].map(c=>`<div class="matrix"><b>Shift ${c}</b>${modes.map((m,i)=>`<small>${['Split','One','Copy','Direct'][i]}</small>`).join('')}
 ${keys.filter(k=>k[0]===c).map(k=>`<span>${k} · ${orders[k].title}</span>${modes.map((m,i)=>{const ok=data(k,m).exact;return `<a class="${ok?'yes':'no'}" href="${hash(k,m)}" aria-label="${k} ${labels[i]} ${ok?'correct':'mismatch'}">${ok?'✓':'×'}</a>`}).join('')}`).join('')}</div>`).join('')}</div>
 <h2>When the question changed</h2>
 <p>Direct result routed ${controls.filter(r=>r.exact).length}/12 additional requests correctly. These trials are outside the table. On the highlighted question the model asked for two tools. The router required exactly one and declined to give an answer.</p>
 <div class="control-list">${controls.map(r=>`<div class="control ${r.exact?'':'no'}"><b>${r.exact?'✓':'×'}</b><span>${esc(r.question)}</span><code>${esc(r.selected||'Declined')}</code></div>`).join('')}</div>
 <p><a href="#method">Review the design and limitations →</a></p></section>`;
}

function guide(){
 return `<section class="section reading"><p class="eyebrow">Experiment notes</p><h1>Two clocks, one promise.</h1>
 <p class="summary">A customer wants to know when a batch of printed passes can be picked up. The press and the cutting room are a van ride apart. Arriving one minute after a bay opens can push the entire job into the next window.</p>
 <h2>What you’re looking at</h2><p>Handoff is a replay of real local Qwen3-4B-Instruct-2507 calls on fictional jobs. No inference or Sentry tracking runs on this page. The <a href="#case/A11/receipt">opening example</a> shows a reporting error. Use the four tabs to change how the agent works, or change the ride time to see its paired order.</p>
 <h2>Scoring the handoff</h2><p>Twenty-one passes fit on one sheet. Printing takes ten minutes of setup plus one minute per three sheets, rounded up. The courier travels to the cutroom. A bay starts at its posted time. The sheets must be there by then, fit its capacity and finish before or exactly at closing. Trimming requires eight minutes of setup plus one minute per four sheets, rounded up.</p>
 <p>For every order a separate algorithm replays the work minute by minute. Status, start and ready time must all match. That reference never enters the model prompt. Missing stock blocks the job before scheduling. No slot means no bay fits. Late orders still get the earliest possible ready time.</p>
 <h2>What changed</h2>${notes.map((n,i)=>`<p><b>${labels[i]}.</b> ${n}</p>`).join('')}
 <p>One read and Copy receipt share the same tools, instructions and reporting format. Direct result changes the prompt and the job the model does. It tests service routing, not arithmetic ability.</p>
 <h2>What the numbers leave out</h2><p>Six boundaries, two sides of each, two shifts. These are deliberately chosen cases. A10 and A11 were also used in pilots. One greedy run per cell, no customers, no concurrent orders, no general accuracy claim. The 12 differently phrased controls reveal a dual tool call that the router declined.</p>
 <p>Local latency excludes startup and final telemetry flush. Each span is timed on the client, so the last decimal can differ from Sentry’s rendering. The model ran locally, with no per-token bill. Energy and hardware cost were not measured.</p>
 <h2>Audit the run</h2><p><a href="./lab/protocol.md">Study plan</a> · <a href="./runs.js" download>Recorded data</a> · <a href="https://github.com/daaimengermengzhu/handoff-bench/tree/main/lab">Python harness</a>. The public data includes trace IDs for comparison. The Sentry workspace is private.</p>
 <p>Codex generated the code and text. The measured outcomes include every miss. Printing assumptions draw on the same fictional workshop as PressFit. This is a separate agent bench with its own policies and evaluator.</p></section>`;
}

function choose(i){
 const e=active.events[i];
 document.querySelectorAll('.event').forEach((a,j)=>a.setAttribute('aria-pressed',String(i===j)));
 const isChat=e.op==='chat';
 $('#detail').innerHTML=`<strong>${isChat?'Model request':esc(e.name)}</strong>
 <small>${ms(e.ms)} · Span ${e.span}</small>
 ${isChat?`<p>${e.input} input + ${e.output} output tokens</p><code>${e.calls.map(esc).join(' + ')}</code>`:`<pre tabindex="0">${esc(JSON.stringify(e.result,null,2))}</pre>`}`;
}
function stop(){
 cancelAnimationFrame(timer);timer=0;
 if($('#play'))$('#play').textContent='▶ Replay '+ms(active.ms);
 $('.waterfall')?.classList.remove('playing');
}
function play(){
 if(timer){stop();return}
 const start=performance.now();
 $('#play').textContent='■ Stop replay';
 $('.waterfall').classList.add('playing');
 let prev=-1;
 const tick=()=>{
   const dt=performance.now()-start;
   const i=Math.max(0,active.events.findLastIndex(e=>e.at<=dt));
   if(i!==prev){choose(i);prev=i}
   $('.waterfall').style.setProperty('--cursor',Math.min(100,dt*100/active.ms)+'%');
   if(dt<active.ms)timer=requestAnimationFrame(tick);
   else{stop();$('#live').textContent='Replay complete.'}
 };
 tick();
}
function exportRun(){
 const payload={order:orders[current],run:active};
 const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download='handoff-'+current+'-'+method+'.json';a.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}

const small=matchMedia('(max-width:660px)');
small.addEventListener('change',()=>{if($('#chart'))$('#chart').innerHTML=scheduleDrawing(orders[current],small.matches)});
function render(){
 stop();
 const [tab,id,m]=location.hash.slice(1).split('/');
 const next=['results','method'].includes(tab)?tab:'case';
 const change=page!==next, old=page; page=next;
 if(keys.includes(id)&&modes.includes(m)){current=id;method=m}
 active=data(current,method);
 const o=orders[current], work=$('#work');
 const focus=document.activeElement;
 const selector=focus?.id==='scenario'?'#scenario':focus?.closest('.modes a')?'.modes a[aria-current]':focus?.closest('.twin a')?'.twin a[aria-current]':focus?.closest('.choose a')?'.choose a[aria-current]':focus?.closest('.browse a')?'[aria-label="'+focus.getAttribute('aria-label')+'"]':null;
 document.querySelectorAll('[data-tab]').forEach(a=>{
   if(a.dataset.tab===page)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
   if(a.dataset.tab==='case')a.href=hash(current,method);
 });
 document.title='Handoff · '+(page==='case'?current+' / '+labels[modes.indexOf(method)]:page==='results'?'Scorecard':'Method');
 work.innerHTML=page==='results'?results():page==='method'?guide():desk(o,active);
 if(page==='case'){
   $('#scenario').onchange=e=>{location.hash=hash(current[0]+e.target.value+current[2],method)};
   $('#play').onclick=play;$('#export').onclick=exportRun;
   document.querySelectorAll('.event').forEach(b=>b.onclick=()=>{stop();choose(+b.dataset.event)});
   choose(Math.max(0,active.events.findIndex(e=>e.op==='execute_tool')));
   $('#live').textContent=[current,story(o),labels[modes.indexOf(method)],active.exact?'Exact':'Mismatch'].join('. ');
 }
 if(change){window.scrollTo(0,0);if(old)work.focus({preventScroll:true})}
 else if(selector)$(selector)?.focus({preventScroll:true});
}
addEventListener('hashchange',render);
render();
