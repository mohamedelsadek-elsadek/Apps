/* data.js — طبقة البيانات المشتركة (v1)
   أربع كيانات + مكان: party (طرف) / item (صنف أو أصل) / doc (مستند أو حركة) / place (مكان).
   كل برنامج بيقرا ويكتب هنا بدل ما يخترع مخزنه الخاص، والرصيد بيتحسب من المستندات.
   التخزين دلوقتي محلي (localStorage) وبيتقدر يتربط بـSafeSync بعدين من غير تغيير الواجهة. */
(function (G) {
  'use strict';
  var KEY = 'fdata.v1';
  var ENT = ['party', 'item', 'doc', 'place'];
  var mem = null;

  function blank() { return { schema: 1, party: [], item: [], doc: [], place: [] }; }

  function readRaw() {
    try {
      var raw = (G.SafeSync && SafeSync.lsGet) ? SafeSync.lsGet(KEY) : localStorage.getItem(KEY);
      if (!raw) return null;
      var d = JSON.parse(raw);
      if (!d || typeof d !== 'object') return null;
      ENT.forEach(function (e) { if (!Array.isArray(d[e])) d[e] = []; });
      d.schema = d.schema || 1;
      return d;
    } catch (e) { return null; }
  }

  function db() {
    if (mem) return mem;
    mem = readRaw() || blank();
    return mem;
  }

  function flush() {
    var s = JSON.stringify(db());
    try {
      if (G.SafeSync && SafeSync.lsSet) SafeSync.lsSet(KEY, s);
      else localStorage.setItem(KEY, s);
      return true;
    } catch (e) { return false; }
  }

  function stamp(rec) {
    rec.u = Date.now();
    rec.by = (G.AppAuth && AppAuth.user && AppAuth.user() && AppAuth.user().uid) || 'local';
    return rec;
  }

  function uid(p) { return (p || 'x') + '_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }

  var API = {
    KEY: KEY,
    schema: function () { return db().schema; },
    list: function (ent) { return db()[ent].filter(function (r) { return !r.deleted; }); },
    all: function (ent) { return db()[ent].slice(); },
    get: function (ent, id) { return db()[ent].filter(function (r) { return r.id === id; })[0] || null; },

    add: function (ent, rec) {
      if (ENT.indexOf(ent) < 0) throw new Error('كيان غير معروف: ' + ent);
      if (!rec.id) rec.id = uid(ent.slice(0, 2));
      stamp(rec);
      db()[ent].push(rec);
      flush();
      return rec;
    },

    update: function (ent, id, patch) {
      var list = db()[ent];
      for (var i = 0; i < list.length; i++) {
        if (list[i].id === id) {
          for (var k in patch) if (Object.prototype.hasOwnProperty.call(patch, k)) list[i][k] = patch[k];
          stamp(list[i]);
          flush();
          return list[i];
        }
      }
      return null;
    },

    /* حذف ناعم: السجل بيفضل موجود عشان المزامنة ما تضيّعش بيانات جهاز تاني */
    remove: function (ent, id) {
      var r = API.update(ent, id, { deleted: true });
      return !!r;
    },

    /* الرصيد بيتحسب من المستندات، مايتكتبش كرقم ثابت */
    balance: function (partyId) {
      return db().doc.reduce(function (sum, d) {
        if (d.deleted || d.partyId !== partyId) return sum;
        return sum + (Number(d.total) || 0) - (Number(d.paid) || 0);
      }, 0);
    },

    /* كل مستندات طرف، الأحدث الأول */
    docsOf: function (partyId) {
      return db().doc.filter(function (d) { return !d.deleted && d.partyId === partyId; })
        .sort(function (a, b) { return (b.date || '').localeCompare(a.date || ''); });
    },

    /* نسخة كاملة للنسخ الاحتياطي أو للمزامنة */
    dump: function () { return JSON.parse(JSON.stringify(db())); },
    replaceAll: function (d) {
      mem = blank();
      ENT.forEach(function (e) { if (d && Array.isArray(d[e])) mem[e] = d[e]; });
      flush();
    },
    /* كتابة مقيّدة بنوع: البرنامج بيستبدل سجلاته هو بس، وسجلات البرامج التانية بتفضل مكانها */
    replaceKind: function (ent, kinds, recs) {
      if (ENT.indexOf(ent) < 0) throw new Error('كيان غير معروف: ' + ent);
      var scope = [].concat(kinds || []);
      if (!scope.length) throw new Error('replaceKind محتاج نوع');
      var keep = db()[ent].filter(function (r) { return scope.indexOf(r.kind) < 0; });
      (recs || []).forEach(function (r) {
        if (!r || typeof r !== 'object') return;
        if (!r.id) r.id = uid(ent.slice(0, 2));
        if (!r.kind) r.kind = scope[0];
        stamp(r);
        keep.push(r);
      });
      db()[ent] = keep;
      flush();
      return keep.length;
    },

    reset: function () { mem = blank(); flush(); },

    /* ترحيل بيانات صيانتي القديمة (assets/tasks/records/faults/places) للشكل المشترك */
    migrateMaintenance: function (old) {
      if (!old) return { moved: 0 };
      var n = 0, self = API;
      var placeMap = {};
      (old.places || []).forEach(function (p) {
        var rec = self.add('place', { id: p.id || uid('pl'), kind: 'site', name: p.name || 'مكان' });
        placeMap[p.id] = rec.id; n++;
      });
      var assetMap = {};
      (old.assets || []).forEach(function (a) {
        var rec = self.add('item', {
          id: a.id || uid('it'), kind: 'asset', name: a.name || 'أصل',
          placeId: placeMap[a.placeId] || a.placeId || null,
          meta: { km: a.km || null, note: a.note || '' }
        });
        assetMap[a.id] = rec.id; n++;
      });
      (old.records || []).forEach(function (r) {
        var meta = {}; for (var k in r) if (Object.prototype.hasOwnProperty.call(r, k)) meta[k] = r[k];
        self.add('doc', {
          id: r.id || uid('dc'), kind: 'maintenance', date: r.date || '',
          itemId: assetMap[r.assetId] || r.assetId || null,
          partyId: r.partyId || null, total: Number(r.cost) || 0, paid: Number(r.cost) || 0,
          meta: meta
        });
        n++;
      });
      (old.faults || []).forEach(function (f) {
        var meta = {}; for (var k in f) if (Object.prototype.hasOwnProperty.call(f, k)) meta[k] = f[k];
        self.add('doc', {
          id: f.id || uid('dc'), kind: 'fault', date: f.date || '',
          itemId: assetMap[f.assetId] || f.assetId || null,
          status: f.status || 'open', meta: meta
        });
        n++;
      });
      (old.tasks || []).forEach(function (t) {
        var meta = {}; for (var k in t) if (Object.prototype.hasOwnProperty.call(t, k)) meta[k] = t[k];
        self.add('doc', {
          id: t.id || uid('dc'), kind: 'task', date: t.lastDone || t.nextDue || '',
          itemId: assetMap[t.assetId] || t.assetId || null,
          nextDue: t.nextDue || null, meta: meta
        });
        n++;
      });
      return { moved: n };
    }
  };

  G.FData = API;
})(typeof window !== 'undefined' ? window : globalThis);
