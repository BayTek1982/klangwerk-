/* Einfacher Zwischenspeicher: zuerst Internet, ohne Internet die letzte gespeicherte Fassung */
const CACHE="klangwerk-v1";
self.addEventListener("install",e=>self.skipWaiting());
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith("klangwerk-v")&&x!==CACHE).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{const r=e.request;if(r.method!=="GET"||new URL(r.url).origin!==location.origin||r.headers.has("range"))return;
  e.respondWith(fetch(r).then(a=>{if(a.ok&&a.status===200){const c=a.clone();caches.open(CACHE).then(x=>x.put(r,c)).catch(()=>{})}return a}).catch(()=>caches.match(r).then(a=>a||(r.mode==="navigate"?caches.match("./"):undefined)).then(a=>a||Response.error())))});
