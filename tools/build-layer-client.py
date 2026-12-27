#!/usr/bin/env python3
"""بيولّد layer-client-app.html (نسخة العملاء) من layer.html:
   من غير أي بيانات مزارع محمد، وعلى قاعدة layer-clients، وكل عميل في مساره farm/<uid>.
   شغّله بعد أي تعديل في layer.html:  python3 tools/build-layer-client.py"""
import re, sys, pathlib
R = pathlib.Path(__file__).resolve().parent.parent
s = (R/'layer.html').read_text(encoding='utf-8')
CFG = '{"apiKey":"AIzaSyCkHFswzw1lMfuYlvAgFr5YBXMNmsoEJYA","authDomain":"layer-clients.firebaseapp.com","databaseURL":"https://layer-clients-default-rtdb.europe-west1.firebasedatabase.app","projectId":"layer-clients","storageBucket":"layer-clients.firebasestorage.app","messagingSenderId":"778421379463","appId":"1:778421379463:web:a7479b92979d7658547322"}'

def sub(pat, rep, n=1, flags=0):
    global s
    s, c = re.subn(pat, lambda m: rep, s, flags=flags)
    if c < 1 or (n and c != n): sys.exit(f'التعديل ماتطبقش ({c}): {pat[:70]}')
def rep(a, b, n=1):
    global s
    c = s.count(a)
    if c < 1 or (n and c != n): sys.exit(f'التعديل ماتطبقش ({c}): {a[:70]}')
    s = s.replace(a, b)

# 1) البيانات المكتوبة جوه الملف
sub(r'^window\.FARM_SEED=.*$', '/* نسخة العملاء: من غير بيانات */', flags=re.M)
for f in ['updateOmdaJul3', 'importNovoSep26', 'fixSamehNovoRecon', 'seedOmdaFarm']:
    sub(r'(?:^/\*(?:(?!\*/).)*\*/\n)?^function '+f+r'\(\)\{\n.*?^\}', 'function '+f+'(){ return false; }', flags=re.M|re.S)

# 2) السحابة والدخول
sub(r'^const DEFAULT_FB = .*$', 'const DEFAULT_FB = '+CFG+';', flags=re.M)
sub(r"^  if \(window\.AppAuth && /my-app-sync-11ad9/.*$", '  await LC.check(FB.app);', flags=re.M)
rep("const root = cfg.workspace || 'main';", "const root = LC.ws;")
sub(r"  if\(\$\('#authOut'\)\).*", "  if($('#authOut')) $('#authOut').onclick=()=>LC.exit();")
rep('خروج من كل البرامج على الجهاز ده', 'خروج')
rep('<script src="shared/storage-clean.js"></script>', '')

# 3) أول تشغيل: اسم المزرعة من حساب العميل
rep("const farm={ id:orgUid('f'), name:'المزرعة الرئيسية', db:migratedDB };", "const farm={ id:orgUid('f'), name:LC.name||'المزرعة', db:migratedDB };")
rep("const comp={ id:orgUid('c'), name:'الشركة', farms:[farm] };", "const comp={ id:orgUid('c'), name:LC.name||'الشركة', farms:[farm] };")

# 4) الأسماء الخاصة
for a, b in [('كل النقدية بتتسلّم لهاني، ومنها', 'كل النقدية بتدخل الخزنة، ومنها'), ('خزنة هاني', 'خزنة المزرعة'),
             ('فلو هاني', 'فلو الخزنة'), ('د سامح (المورد)', 'المورد الرئيسي'), ('لـ د سامح', 'للمورد الرئيسي'),
             ('<b>د سامح</b> هو مورّد', '<b>المورد الرئيسي</b> هو مورّد'), ('د سامح', 'المورد الرئيسي'),
             ('مثال: محمد الصادق', 'اسمك'), ('omda-backup-', 'layer-backup-'), ('omda_', 'lc_')]:
    rep(a, b, 0)

# 5) طبقة العميل: لازم تتحمّل قبل أي سكربت
PRE = r'''<script>/* طبقة العميل: كل عميل ليه تخزين لوحده على الجهاز، ومن غير دخول مايفتحش */
(function(){
  var S=Storage.prototype, g=S.getItem, p=S.setItem, d=S.removeItem, L=window.localStorage;
  var ws=null,name='',admin=false;
  try{ ws=g.call(L,'lc.ws'); name=g.call(L,'lc.name')||''; admin=g.call(L,'lc.admin')==='1'; }catch(e){}
  if(!ws){ location.replace('layer-client.html'); }
  var P='lc.'+(ws||'none')+'.', k=function(t,x){ x=String(x); return t===L&&!/^firebase/.test(x)?P+x:x; };
  S.getItem=function(x){ return g.call(this,k(this,x)); };
  S.setItem=function(x,v){ return p.call(this,k(this,x),v); };
  S.removeItem=function(x){ return d.call(this,k(this,x)); };
  var F=IDBFactory.prototype, o=F.open;
  F.open=function(n,v){ if(n==='safesync') n='safesync.lc.'+(ws||'none'); return v===undefined?o.call(this,n):o.call(this,n,v); };
  function leave(){ try{ d.call(L,'lc.ws'); d.call(L,'lc.name'); }catch(e){} location.replace('layer-client.html'); }
  window.LC={ ws:ws||'none', name:name, admin:admin, auth:null, A:null,
    check:async function(app){
      var A=await import('https://www.gstatic.com/firebasejs/10.12.0/firebase-auth.js'), auth=A.getAuth(app);
      LC.A=A; LC.auth=auth;
      var u=await new Promise(function(r){ var un=A.onAuthStateChanged(auth,function(x){ setTimeout(function(){ un(); },0); r(x); }); });
      if(!ws||!u||(u.uid!==ws&&!admin)){ leave(); return new Promise(function(){}); }
      if(window.AppAuth) await AppAuth.modular(app,'10.12.0');
    },
    exit:async function(){
      if(admin){ leave(); return; }
      var dirty=null; try{ dirty=localStorage.getItem('layer_dirty'); }catch(e){}
      if(!confirm(dirty?'فيه تسجيل لسه ماترفعش للسحابة. لو خرجت هيفضل على الجهاز ده لحد ما تدخل تاني. تخرج؟':'هتخرج من الحساب على الجهاز ده. متأكد؟')) return;
      try{ if(LC.auth) await LC.A.signOut(LC.auth); }catch(e){}
      leave();
    } };
})();
</script>
'''
rep('<script src="shared/data.js"></script>', PRE+'<script src="shared/data.js"></script>')
sub(r'<title>نظام إدارة مزرعة الدجاج البياض [^<]*</title>', '<title>مزرعة البياض</title>\n<meta name="robots" content="noindex">')
rep('<a class="nav-item" id="btnBackup">', '<a class="nav-item" onclick="LC.exit()"><span class="ico">🚪</span> خروج / تبديل المزرعة</a>\n    <a class="nav-item" id="btnBackup">')

# 6) فحص: مفيش أي أثر لبيانات محمد
bad = [w for w in ['سامح', 'هاني', 'العمدة', 'نوفو', 'my-app-sync', '141200', 'PAYLOAD', 'OMDA'] if w in s]
if bad: sys.exit('لسه فيه بيانات خاصة: '+', '.join(bad)+'\n'+'\n'.join(l[:160] for l in s.split('\n') if any(b in l for b in bad)))
(R/'layer-client-app.html').write_text(s, encoding='utf-8')
print('OK', len(s))
