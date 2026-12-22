/* app-kit.js (v1) — أدوات مشتركة لبرامج الـ Apps hub:
   AppKit.signIn(cfg, parts)  تحميل Firebase + الدخول الموحّد (auth-gate.js)، وبيقبل إعادة المحاولة بعد انقطاع النت
   AppKit.backup.*            نسخ احتياطية في المخزن الكبير (IndexedDB) بدل المساحة الصغيرة المشتركة */
(function (G) {
  'use strict';
  var V = 'https://www.gstatic.com/firebasejs/10.12.2/', loaded = {}, dbp = null;
  function script(src) {
    return loaded[src] || (loaded[src] = new Promise(function (res, rej) {
      var s = document.createElement('script'); s.src = src; s.onload = res;
      s.onerror = function () { s.remove(); delete loaded[src]; rej(new Error('network ' + src)); };
      document.head.appendChild(s);
    }));
  }
  function signIn(cfg, parts) {
    if (!G.AppAuth) return Promise.reject(new Error('auth-gate'));
    return ['app'].concat(parts || [], 'auth').reduce(function (p, n) {
      return p.then(function () { return script(V + 'firebase-' + n + '-compat.js'); });
    }, Promise.resolve()).then(function () {
      var app = firebase.apps.length ? firebase.app() : firebase.initializeApp(cfg);
      return AppAuth.compat(firebase, app).then(function () { return app; });
    });
  }
  function idb() {
    if (dbp) return dbp;
    dbp = new Promise(function (res, rej) {
      var q = indexedDB.open('safesync', 1);
      q.onupgradeneeded = function () { q.result.createObjectStore('kv'); };
      q.onsuccess = function () { res(q.result); }; q.onerror = function () { rej(q.error); };
    });
    dbp.catch(function () { dbp = null; });
    return dbp;
  }
  function tx(mode, fn) {
    return idb().then(function (d) { return new Promise(function (res, rej) {
      var t = d.transaction('kv', mode), r = fn(t.objectStore('kv'));
      t.oncomplete = function () { res(r && r.result); }; t.onerror = t.onabort = function () { rej(t.error); };
    }); });
  }
  function get(k) { return tx('readonly', function (s) { return s.get(k); }); }
  function set(k, v) { return tx('readwrite', function (s) { return s.put(v, k); }); }
  function del(k) { return tx('readwrite', function (s) { return s.delete(k); }); }
  function pre(app) { return 'bk:' + app + ':'; }
  function range(app) { return IDBKeyRange.bound(pre(app), pre(app) + '\uffff'); }
  var backup = {
    /* data نص JSON. id زي 2026-12-22 أو 2026-12-22 قبل الاستيراد */
    put: function (app, id, data, n, at) { return set(pre(app) + id, { v: data, n: n, at: at || Date.now() }); },
    get: function (app, id) { return get(pre(app) + id); },
    list: function (app) {
      return idb().then(function (d) { return new Promise(function (res, rej) {
        var out = [], r = d.transaction('kv').objectStore('kv').openCursor(range(app));
        r.onsuccess = function () { var c = r.result; if (!c) return res(out.sort(function (a, b) { return b.at - a.at; })); out.push({ id: c.key.slice(pre(app).length), n: c.value.n, at: c.value.at }); c.continue(); };
        r.onerror = function () { rej(r.error); };
      }); });
    },
    prune: function (app, keep) {
      return backup.list(app).then(function (l) { return Promise.all(l.slice(keep).map(function (x) { return del(pre(app) + x.id); })); });
    }
  };
  G.AppKit = { signIn: signIn, get: get, set: set, del: del, backup: backup };
})(window);
