/* يخلي البرنامج يفتح من غير نت بعد أول مرة. ارفعه جنب distributor.html */
const C='distributor-v1.1';
self.addEventListener('install',e=>{self.skipWaiting();e.waitUntil(caches.open(C).then(c=>c.add('distributor.html')))});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith('distributor-')&&x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET')return;
  const page=u.origin===location.origin&&u.pathname.endsWith('/distributor.html'),font=/fonts\.(googleapis|gstatic)\.com$/.test(u.hostname);if(!page&&!font)return;
  e.respondWith(fetch(e.request).then(r=>{if(r.ok){const k=r.clone();caches.open(C).then(c=>c.put(page?'distributor.html':e.request,k))}return r}).catch(()=>caches.match(page?'distributor.html':e.request)))});
