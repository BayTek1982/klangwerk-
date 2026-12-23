/* Einfacher Zwischenspeicher: zuerst Internet, ohne Internet die letzte gespeicherte Fassung.
   Adressen werden ohne „?…“ gespeichert, damit nichts doppelt liegt. Vorschaubilder kommen zuerst aus dem Speicher. */
const CACHE="klangwerk-v2";
const GRUND=["./","daten.json","kompass-start.js","kompass-farben.js","schrift/inter.woff2","schrift/inter-ext.woff2","schrift/jetbrains-mono.woff2","datenschutz.html"];
self.addEventListener("install",e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(GRUND)).catch(()=>{}))});
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith("klangwerk-v")&&x!==CACHE).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
  const r=e.request,u=new URL(r.url);
  if(r.method!=="GET"||u.origin!==location.origin||r.headers.has("range"))return;
  const key=u.origin+u.pathname;
  const netz=()=>fetch(r).then(a=>{if(a.ok&&a.status===200){const c=a.clone();e.waitUntil(caches.open(CACHE).then(x=>x.put(key,c)).catch(()=>{}))}return a});
  const lager=()=>caches.open(CACHE).then(c=>c.match(key));
  if(u.pathname.includes("/bilder/")){e.respondWith(lager().then(a=>a||netz()));return}
  e.respondWith(netz().catch(()=>lager().then(a=>a||(r.mode==="navigate"?caches.open(CACHE).then(c=>c.match("./")):null)).then(a=>a||Response.error())));
});
