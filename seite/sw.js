// Zuerst das Netz, ohne Empfang der letzte Stand.
const C='powdertag-3',D=['./','manifest.webmanifest','icon-180.png','gebiete.json','wetter.json','flug.js','karte.js','leaflet.js','karte.webp','startplaetze.json','flug.json','neuschnee.json','barlow-500.woff2','barlow-600.woff2','barlow-700.woff2'];
self.addEventListener('install',e=>{self.skipWaiting();e.waitUntil(caches.open(C).then(c=>c.addAll(D)))});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>clients.claim())));
self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||new URL(e.request.url).origin!==location.origin)return;
  e.respondWith(fetch(e.request).then(r=>{if(r.ok){const k=r.clone();e.waitUntil(caches.open(C).then(c=>c.put(e.request,k)))}return r}).catch(()=>caches.match(e.request,{ignoreSearch:true}).then(r=>r||Response.error())))});
