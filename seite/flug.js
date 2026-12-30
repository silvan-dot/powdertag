// Modus Gleitschirm der Web-App. webapp.py bindet die Datei ein und setzt den Umschalter Powder/Gleitschirm.
{const $=i=>document.getElementById(i),esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const TAG=(t,o)=>new Date(t+'T12:00:00').toLocaleDateString('de-CH',o),std=36e5;
const RI=['N','NNO','NO','ONO','O','OSO','SO','SSO','S','SSW','SW','WSW','W','WNW','NW','NNW'],ri=g=>RI[Math.round(g/22.5)%16];
const GRUND={wind:x=>`Wind auf Starthöhe ${x.v} km/h`,boe:x=>`Böen bis ${x.b} km/h`,hoehe:x=>`Höhenwind ${x.o} km/h auf 3000 m`,tal:x=>`Böen im Tal bis ${x.k} km/h`,
 richtung:(x,s)=>s>1?`Rückenwind aus ${ri(x.r)}, Startplatz im Lee`:`Wind schräg aus ${ri(x.r)}`,lee:(x,s)=>s>1?'Lee: Berge auf der Windseite, Rotoren':'Lee möglich: Berge auf der Windseite',
 scher:()=>'Wind nimmt nach oben stark zu oder dreht (Scherung)',labil:(x,s)=>`Temperaturgradient ${x.g.toFixed(2)} °C pro 100 m, ${s>1?'turbulente':'kräftige'} Thermik`,sperr:()=>'Labile Luft unter einer Sperrschicht, ruppig',
 foehn:(x,s)=>s>1?`Föhn: Druck Süd-Nord ${x.p} hPa`:`Föhntendenz: Druck Süd-Nord ${x.p} hPa`,nord:()=>'Nordlage mit Höhenwind, Bise oder Nordföhn',regen:()=>'Niederschlag, jetzt oder in den nächsten 2 Stunden',front:()=>'Böen über 50 km/h innert 3 Stunden',
 gewitter:(x,s)=>s>1?'Gewittergefahr':'Gewitter möglich',wolke:(x,s)=>s>1?'Startplatz in Wolken':'Wolken nahe am Startplatz',decke:()=>'Hochnebel oder Wolkendecke unter dem Startplatz',talwind:()=>'Talwindzeit April bis Oktober: Landung am Nachmittag prüfen',
 uneinig:()=>'Wettermodelle sind uneinig',tendenz:()=>'Nur Tendenz, am Vortag neu prüfen',einmodell:()=>'Nur ein Höhenmodell verfügbar',messung:()=>'Gemessener Wind liegt über der Prognose',winter:()=>'Startplatz nur im Sommer',daten:()=>'Daten unvollständig',
 live:()=>'Messung jetzt: zu viel Wind in der Höhe',livef:()=>'Messung jetzt: Föhndruck'};
let G=[],S=[],D=[],M=null,L=null,tag=null,wahl=false,offen=null,geladen=0;
const lauf=k=>Object.entries(M.laeufe).find(([n])=>n.startsWith(k))?.[1],alter=()=>{const a=['ICON-D2','AROME'].map(lauf).filter(Boolean).map(t=>(Date.now()-new Date(t))/std);return a.length?Math.min(...a):(Date.now()-new Date(M.stand))/std+6};
const zeit=m=>m<60?m+' Min.':`${Math.floor(m/60)} Std.${m%60?' '+m%60:''}`;
function live(){// Messwerte MeteoSchweiz, höchstens 45 Minuten alt
  if(!L)return{};const o={};for(const[k,x]of Object.entries(L))if(Date.now()-x.z<27e5)o[k]=x;return o}
function stunden(s,t){const g=S[s].g,l=live(),n=Date.now(),p=l.LUG&&l.KLO?l.LUG.p-l.KLO.p:null,w=(M.nah[g.id]||[]).some(k=>l[k]&&M.stationen[k][1]>1000&&(l[k].b>50||l[k].w>30));
  return D.filter(x=>x.s===s&&x.t===t&&new Date(`${x.t}T${String(x.h).padStart(2,'0')}:59:00`)>n).map(x=>{const nah=new Date(`${x.t}T${String(x.h).padStart(2,'0')}:00:00`)-n<3*std;if(!nah)return x;
    if(p>=4&&g.l!=='DE')return{...x,a:Math.max(x.a,2),c:[...x.c,'livef2']};if(w)return{...x,a:Math.max(x.a,1),c:[...x.c,'live1']};return x})}
function fenster(H){let b=null,i=0;while(i<H.length){if(H[i].a>1){i++;continue}let j=i;while(j<H.length&&H[j].a<2&&H[j].h===H[i].h+j-i)j++;
    const f=H.slice(i,j),w=f.reduce((a,x)=>a+(x.a?.4:1),0);if(f.length>=2&&(!b||w>b.w))b={f,w,von:f[0].h,bis:f.at(-1).h+1};i=j}return b}
function wert(s,t){const H=stunden(s,t),f=fenster(H),m=(a,k)=>a.reduce((q,x)=>q+(x[k]??50),0)/a.length;let x=0;
  if(f)x=Math.round(55*Math.min(1,f.w/5)+25*Math.max(0,1-m(f.f,'b')/35)+20*(1-m(f.f,'w')/100));return{s,H,f,x,gruen:f?f.f.filter(y=>!y.a).length:0}}
function warum(H,ab=1){const n={};for(const x of H)for(const c of x.c){const s=+c.slice(-1),k=c.replace(/\d$/,'');if(!GRUND[k]||s<ab)continue;const e=n[k]??={n:0,s:0,x};e.n++;if(s>e.s||(s===e.s&&(k==='foehn'?x.p>e.x.p:x.b>e.x.b))){e.s=s;e.x=x}}
  return Object.entries(n).sort((a,b)=>b[1].s-a[1].s||b[1].n-a[1].n).map(([k,e])=>GRUND[k](e.x,e.s))}
const rang=t=>G.filter(g=>g.min<=+$('fr').value).map(g=>{const a=S.map((x,i)=>x.g===g?i:-1).filter(i=>i>=0).map(i=>wert(i,t)).filter(o=>o.H.length).sort((a,b)=>b.x-a.x||b.gruen-a.gruen);return{g,a,o:a[0]}}).filter(x=>x.o).sort((a,b)=>b.o.x-a.o.x||a.g.min-b.g.min);
const urteil=o=>!o.f?'nicht fliegen':o.gruen>=2?'fliegbar':'heikel';
function zeichne(){if(!M)return;$('frt').textContent=zeit(+$('fr').value);
  const alt=alter(),n=new Date(),heute=`${n.getFullYear()}-${String(n.getMonth()+1).padStart(2,'0')}-${String(n.getDate()).padStart(2,'0')}`,tot=alt>16;
  $('fstand').innerHTML=`<b class="${alt>10?'warn':''}">Wetterdaten vom ${new Date(M.stand).toLocaleString('de-CH',{day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'})}${alt>10?', nicht mehr frisch':''}.</b> Modellstart: ${Object.entries(M.laeufe).map(([k,v])=>`${esc(k)} ${new Date(v).toLocaleString('de-CH',{weekday:'short',hour:'2-digit',minute:'2-digit'})}`).join(', ')}.${M.fehlt.length?` Es fehlt: ${esc(M.fehlt.join(', '))}.`:''}`;
  const T=[...new Set(D.map(x=>x.t))].filter(t=>t>=heute).sort().map(t=>({t,r:rang(t)})).filter(x=>x.r.length||x.t>heute);
  if(tot||!T.length){$('fvor').textContent='Gleitschirm';$('ftitel').textContent='Keine Bewertung';$('fgrund').textContent='Die Winddaten sind zu alt. Nicht danach fliegen, zuerst neu laden.';$('ftage').innerHTML=$('fliste').innerHTML=$('fkz').innerHTML=$('fw').innerHTML=$('flt').textContent='';return}
  const best=T.filter(x=>x.r[0]?.o.f).sort((a,b)=>b.r[0].o.x-a.r[0].o.x)[0];if(!wahl||!T.some(x=>x.t===tag))tag=best?.t||T[0].t;
  const A=T.find(x=>x.t===tag),b=A.r[0],o=b?.o,wt=TAG(tag,{weekday:'long'}),gut=o?.f;
  $('fvor').textContent=!best?`Kein Flugfenster bis ${TAG(T.at(-1).t,{weekday:'long'})}`:best.t===tag?`Bester Flugtag bis ${TAG(T.at(-1).t,{weekday:'long'})}`:'Bestes Gebiet an diesem Tag';
  $('ftitel').textContent=!b?'Kein Gebiet im Umkreis':gut?`${wt}: ${b.g.n}`:`${wt}: nicht fliegen`;
  $('fgrund').textContent=!b?'Fahrzeit erhöhen.':gut?(o.gruen>=2?'':'Heikel. ')+(warum(o.f.f).slice(0,3).join('. ')||'Keine Warnung in diesem Fenster')+'.':warum(A.r.flatMap(x=>x.a.flatMap(y=>y.H)),2).slice(0,3).join('. ')+'.';
  $('fw').innerHTML=gut?`<b>Start:</b> ${esc(S[o.s].n)}, ${S[o.s].h} m<br><b>Wann:</b> ${o.f.von} bis ${o.f.bis} Uhr${tag>T[0].t&&o.f.f.some(x=>x.c.includes('tendenz1'))?', nur Tendenz':''}`:'';
  const mx=(k)=>Math.max(...o.f.f.map(x=>x[k]));$('fkz').innerHTML=gut?`<span><b>${mx('v')}</b>km/h Wind</span><span><b>${mx('b')}</b>km/h Böen</span><span><b>${mx('g').toFixed(2)}</b>°C pro 100 m</span><span><b>${zeit(b.g.min)}</b>Fahrt</span>`:'';
  $('ftage').innerHTML=T.map(x=>{const q=x.r[0]?.o;return`<button data-t="${x.t}" aria-pressed="${x.t===tag}"><b class="z${!q?.f?2:q.gruen>=2?0:1}">${!q?.f?'✕':q.gruen>=2?'●':'▲'}</b><span>${TAG(x.t,{weekday:'short',day:'numeric'})}</span><small>${q?urteil(q):'keine Daten'}</small></button>`}).join('');
  const l=live(),p=l.LUG&&l.KLO?l.LUG.p-l.KLO.p:null;$('flive').innerHTML=p!==null?`<b>Jetzt gemessen:</b> Druck Lugano minus Zürich ${p.toFixed(1)} hPa${p>=4?', <span class="warn">Föhngefahr</span>':''}${l.SAE?`, Säntis ${l.SAE.w} km/h aus ${ri(l.SAE.r)}, Böen ${l.SAE.b}`:''}.`:'Messwerte von MeteoSchweiz sind gerade nicht erreichbar.';
  $('flt').textContent=`${A.r.length} Gebiete, ${wt}`;
  window.karte?.zeige('flug',A.r.map(({g,o})=>{const u=!o.f?2:o.gruen>=2?0:1;return{id:g.id,n:g.n,lat:S[o.s].lat,lon:S[o.s].lon,k:'z'+u,z:'●▲✕'[u],x:o.x,t:o.f?`${urteil(o)}, ${o.f.von} bis ${o.f.bis} Uhr`:warum(o.H,2)[0]||'nicht fliegen',f:zeit(g.min)}}),tag);
  $('fliste').innerHTML=A.r.map(({g,a,o})=>{const w=o.f?warum(o.f.f):warum(o.H,2),st=(M.nah[g.id]||[]).map(k=>{const x=l[k];return x?`${esc(M.stationen[k][0])} (${M.stationen[k][1]} m) ${x.w} km/h aus ${ri(x.r)}, Böen ${x.b}`:''}).filter(Boolean),u=!o.f?2:o.gruen>=2?0:1;
    return`<li><details data-g="${g.id}"${offen===g.id?' open':''}><summary><span class="pt z${u}">${o.f?o.x:'✕'}</span><span class="nm">${esc(g.n)}${g.l!=='CH'?' '+g.l:''}</span><span class="zeit">${zeit(g.min)}</span><span class="gr">${o.f?`${urteil(o)[0].toUpperCase()+urteil(o).slice(1)}, ${o.f.von} bis ${o.f.bis} Uhr. `:''}${esc(w.slice(0,2).join('. '))}</span></summary><div class="fdet">
    ${a.map(q=>`<h3>${esc(S[q.s].n)}, ${S[q.s].h} m, Start nach ${S[q.s].r.join(' ')}</h3><div class="std">${q.H.map(x=>`<span class="a${x.a}" title="${esc(x.c.map(c=>{const k=c.replace(/\d$/,'');return GRUND[k]&&x.v!==undefined?GRUND[k](x,+c.slice(-1)):k}).join(', '))}"><b>${x.h}</b><i>${'●▲✕?'[x.a]}</i>${x.v===undefined?'':`<em>${x.v}</em><em>${x.b}</em><em>${ri(x.r)}</em>`}</span>`).join('')}</div>${warum(q.H).length?`<p>${esc(warum(q.H).slice(0,5).join('. '))}.</p>`:''}`).join('')}
    <p class="leg">Pro Stunde: Urteil, Wind auf Starthöhe, Böen in km/h, Richtung.</p>${st.length?`<p><b>Jetzt gemessen:</b> ${st.join('. ')}.</p>`:''}${g.w?`<p><b>Gelände:</b> ${esc(g.w)}</p>`:''}
    <a href="https://www.google.com/maps/dir/?api=1&destination=${g.tal.lat},${g.tal.lon}">Route</a><a href="https://www.google.com/maps/search/?api=1&query=${S[o.s].lat},${S[o.s].lon}">Startplatz</a><a href="${esc(g.q)}">Geländeinfo</a></div></details></li>`}).join('')}
async function messen(){try{const r=await fetch('https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/VQHA80.csv',{cache:'no-store'});if(!r.ok)throw 0;const[k,...z]=(await r.text()).trim().split(/\r?\n/).map(x=>x.split(';')),i=n=>k.indexOf(n),o={};
  for(const x of z){const d=x[i('Date')],n=a=>{const v=parseFloat(x[i(a)]);return Number.isFinite(v)?v:null};o[x[0]]={z:Date.UTC(d.slice(0,4),d.slice(4,6)-1,d.slice(6,8),d.slice(8,10),d.slice(10,12)),w:n('fu3010z0'),b:n('fu3010z1'),r:n('dkl010z0'),p:n('pp0qffs0')}}
  for(const s in o)if(s!=='LUG'&&s!=='KLO'&&(o[s].w===null||o[s].b===null||o[s].r===null))delete o[s];else if((s==='LUG'||s==='KLO')&&o[s].p===null)delete o[s];
  for(const s in o)for(const a of['w','b'])if(o[s][a]!==null)o[s][a]=Math.round(o[s][a]);L=o}catch{L=null}zeichne()}
async function lade(){messen();try{const[g,f]=await Promise.all(['startplaetze.json','flug.json'].map(async u=>{const r=await fetch(u,{cache:'no-cache'});if(!r.ok)throw 0;return r.json()}));
  G=g;S=g.flatMap(x=>x.sp.map(s=>({...s,g:x})));M=f.m;D=f.d;geladen=Date.now();zeichne()}catch{if(!M){$('ftitel').textContent='Keine Winddaten';$('fgrund').textContent='Empfang prüfen und die App neu öffnen. Ohne Daten keine Bewertung.'}}}
function modus(m){document.body.dataset.m=m;for(const b of $('modus').children)b.ariaPressed=b.dataset.m===m;document.querySelector('meta[name=theme-color]')?.setAttribute('content',m==='flug'?'#0a6878':'#1557d0');window.karte?.modus();try{localStorage.setItem('modus',m)}catch{}if(m==='flug'&&Date.now()-geladen>6e5)lade()}
let m0='ski';try{m0=localStorage.getItem('modus')||'ski';$('fr').value=localStorage.getItem('fradius')||90}catch{}
$('modus').onclick=e=>{const m=e.target.closest('button')?.dataset.m;if(m){modus(m);scrollTo(0,0)}};
$('fr').oninput=()=>{try{localStorage.setItem('fradius',$('fr').value)}catch{}zeichne()};
$('ftage').onclick=e=>{const b=e.target.closest('button');if(b){tag=b.dataset.t;wahl=true;offen=null;zeichne()}};
$('fliste').addEventListener('toggle',e=>{const g=e.target.dataset?.g;if(e.target.open)offen=g;else if(offen===g)offen=null},true);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&document.body.dataset.m==='flug'){if(Date.now()-geladen>6e5)lade();else zeichne()}});
setInterval(()=>{if(!document.hidden&&document.body.dataset.m==='flug')lade()},6e5);modus(m0==='flug'?'flug':'ski')}
