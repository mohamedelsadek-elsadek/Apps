/* storage-clean.js (v1) — بينقل نسخ «pre-migration» القديمة من localStorage (مساحة صغيرة مشتركة بين كل البرامج)
   لـ IndexedDB (مخزن كبير) على نفس الجهاز. مابيلمسش غير المفاتيح اللي آخرها .pre-migration
   ومابيشيلش أي نسخة غير بعد ما يقرا المنقول ويتأكد إنه مطابق حرف بحرف.
   أول نسخة لكل برنامج بتفضل محفوظة دايماً (premig:<key>)، وأي نسخة أحدث بتتحفظ جنبها (premig:<key>:last). */
(function (G) {
  'use strict';
  var RE = /\.pre-migration$/, dbp = null;
  function idb() {
    if (dbp) return dbp;
    dbp = new Promise(function (res, rej) {
      var q = indexedDB.open('safesync', 1);
      q.onupgradeneeded = function () { q.result.createObjectStore('kv'); };
      q.onsuccess = function () { res(q.result); };
      q.onerror = function () { rej(q.error); };
    });
    dbp.catch(function () { dbp = null; });
    return dbp;
  }
  function get(k) {
    return idb().then(function (d) { return new Promise(function (res, rej) {
      var r = d.transaction('kv').objectStore('kv').get(k);
      r.onsuccess = function () { res(r.result); }; r.onerror = function () { rej(r.error); };
    }); });
  }
  function put(k, v) {
    return idb().then(function (d) { return new Promise(function (res, rej) {
      var t = d.transaction('kv', 'readwrite'); t.objectStore('kv').put(v, k);
      t.oncomplete = function () { res(); }; t.onerror = t.onabort = function () { rej(t.error); };
    }); });
  }
  function list() {
    return idb().then(function (d) { return new Promise(function (res, rej) {
      var out = [], r = d.transaction('kv').objectStore('kv').openCursor(IDBKeyRange.bound('premig:', 'premig:\uffff'));
      r.onsuccess = function () { var c = r.result; if (!c) return res(out); out.push({ key: c.key, at: c.value.at, v: c.value.v }); c.continue(); };
      r.onerror = function () { rej(r.error); };
    }); });
  }
  function moveOne(k) {
    var v = localStorage.getItem(k);
    if (v === null) return Promise.resolve(0);
    return get('premig:' + k).then(function (first) {
      var dst = !first || first.v === v ? 'premig:' + k : 'premig:' + k + ':last';
      return (first && first.v === v ? Promise.resolve() : put(dst, { v: v, at: Date.now() }))
        .then(function () { return get(dst); })
        .then(function (chk) {
          if (!chk || chk.v !== v || localStorage.getItem(k) !== v) return 0;   /* مش مطابق → سيبها مكانها */
          localStorage.removeItem(k); return v.length + k.length;
        });
    }).catch(function () { return 0; });
  }
  var running = null;
  function run() {
    if (running) return running;
    var ks = [];
    try { for (var i = 0; i < localStorage.length; i++) { var k = localStorage.key(i); if (RE.test(k)) ks.push(k); } } catch (e) {}
    running = ks.reduce(function (p, k) { return p.then(function (n) { return moveOne(k).then(function (m) { return n + m; }); }); }, Promise.resolve(0))
      .then(function (n) { running = null; return n; });
    return running;
  }
  G.StorageClean = { run: run, list: list };
  run();
  /* البرامج بتعمل النسخة تاني بعد الفتح بثواني — نعدّي مرة كمان */
  setTimeout(run, 9000);
})(window);
