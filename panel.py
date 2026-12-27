import json, secrets, webbrowser, threading, ctypes as c, re, time
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor

providers={
'OpenRouter':('https://openrouter.ai/api/v1/chat/completions','openrouter/free','https://openrouter.ai/keys'),
'Ollama':('http://127.0.0.1:11434/api/chat','qwen3:4b','https://ollama.com/download'),
'Gemini':('https://generativelanguage.googleapis.com/v1beta/openai/chat/completions','gemini-2.5-flash','https://aistudio.google.com/apikey'),
'Groq':('https://api.groq.com/openai/v1/chat/completions','llama-3.3-70b-versatile','https://console.groq.com/keys'),
'DeepSeek':('https://api.deepseek.com/chat/completions','deepseek-chat','https://platform.deepseek.com/api_keys'),
'OpenAI':('https://api.openai.com/v1/chat/completions','gpt-4o-mini','https://platform.openai.com/api-keys'),
'Claude':('https://api.anthropic.com/v1/messages','claude-sonnet-4-6','https://console.anthropic.com/settings/keys')}
class Blob(c.Structure):
    _fields_=[('size',c.c_uint32),('data',c.c_void_p)]
def protect(data,decode=False):
    buf=c.create_string_buffer(data)
    src=Blob(len(data),c.addressof(buf))
    dst=Blob()
    fn=c.windll.crypt32.CryptUnprotectData if decode else c.windll.crypt32.CryptProtectData
    if not fn(c.byref(src),None,None,None,None,1,c.byref(dst)): raise c.WinError()
    try: return c.string_at(dst.data,dst.size)
    finally: c.windll.kernel32.LocalFree(c.c_void_p(dst.data))

file=Path(__file__).with_name('kasa.dat')
state=json.loads(protect(file.read_bytes(),True)) if file.exists() else dict(config={},usage={})
lock=threading.RLock()
def save():
    with lock:
        tmp=file.with_suffix('.tmp')
        tmp.write_bytes(protect(json.dumps(state).encode()))
        tmp.replace(file)
class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def fetch(url,body=None,headers=None):
    req=Request(url,json.dumps(body).encode() if body else None,headers or {})
    with build_opener(ProxyHandler({}),Direct()).open(req,timeout=100) as res:
        return json.load(res),res.headers
def safe(p,m):
    return (p=='OpenRouter' and (m=='openrouter/free' or m.endswith(':free'))) or (p=='Ollama' and 'cloud' not in m.lower())
def info():
    with lock:
        return dict(items=[dict(name=p,model=state['config'].get(p,{}).get('model',m),link=l,on=p in state['config'],usage=state['usage'].get(p,{})) for p,(_,m,l) in providers.items()])
def call(p,cfg,msg):
    model,key=cfg['model'],cfg['key']
    h={'Content-Type':'application/json'}
    body=dict(model=model,messages=msg,stream=False)
    if p=='Claude':
        h.update({'x-api-key':key,'anthropic-version':'2023-06-01'})
        body['max_tokens']=4096
    elif p!='Ollama': h['Authorization']='Bearer '+key
    result=dict(name=p,model=model)
    try:
        if p=='Ollama':
            local,_=fetch('http://127.0.0.1:11434/api/tags')
            if not any(x['name']==model and not x.get('remote_host') and not x.get('remote_model') for x in local['models']):
                raise ValueError('Yerel model bulunamadı. ollama list çıktısındaki tam adı gir.')
        data,headers=fetch(providers[p][0],body,h)
        if p=='Claude': answer='\n'.join(x['text'] for x in data['content'] if x['type']=='text')
        elif p=='Ollama':answer=data['message']['content']
        else:answer=data['choices'][0]['message']['content']
        if not answer: raise KeyError()
        u=data.get('usage',{})
        tokens=u.get('total_tokens') or sum(u.get(k,0) for k in ['input_tokens','output_tokens']) or data.get('eval_count',0)+data.get('prompt_eval_count',0)
        result.update(text=answer,model=data.get('model',model))
        with lock:
            st=state['usage'].setdefault(p,dict(count=0,tokens=0))
            st['count']+=1
            st['tokens']+=tokens
            st['remaining']=headers.get('x-ratelimit-remaining-requests')
            st['time']=time.strftime('%d.%m %H:%M')
            save()
    except HTTPError as e:
        result['error']=str(e.code)+' · '+{401:'Anahtarı kontrol et.',402:'Bakiye yetersiz.',403:'Erişim reddedildi.',404:'Modeli kontrol et.',429:'Kota veya hız sınırı.',400:'Modeli ve mesaj uzunluğunu kontrol et.'}.get(e.code,'Servis yanıt vermedi.')
    except Exception as e:
        result['error']='Ollama ve yerel model adını kontrol et.' if p=='Ollama' else 'Bağlantı veya yanıt hatası. Modeli ve interneti kontrol et.'
    return result
def run(d):
    if d['action']=='stop':
        threading.Thread(target=server.shutdown).start()
        return {}
    if d['action']=='info':return info()
    if d['action']=='config':
        p=d['name']
        if p not in providers:raise ValueError()
        with lock:
            if d.get('remove'):state['config'].pop(p,None)
            else:
                m=d['model'].strip()
                key=d['key'].strip() or state['config'].get(p,{}).get('key','')
                if not re.fullmatch(r'[\w./:-]{1,160}',m) or (p!='Ollama' and not re.fullmatch('[!-~]+',key)):raise ValueError()
                state['config'][p]=dict(model=m,key=key)
            save()
        return info()
    with lock:cfg=state['config'].copy()
    ids=[p for p in providers if p in cfg and (safe(p,cfg[p]['model']) or d.get('paid') is True)]
    if d['pick']!='auto':ids=[d['pick']] if d['pick'] in ids else []
    if not ids:return dict(error='Uygun bağlantı yok. Bağlantılar bölümünde ücretsiz bir model ekle veya seçimini değiştir.')
    msg=[dict(role=x['role'],content=x['content']) for x in d['messages'][-21:] if x['role'] in ('assistant','user')]
    mode=d['mode']
    def ask(p):return call(p,cfg[p],msg)
    if mode=='compare':
        if len(ids)<2:return dict(error='Karşılaştırma için iki uygun bağlantı ekle.')
        with ThreadPoolExecutor(7) as pool:return dict(results=list(pool.map(ask,ids)))
    out=[]
    for p in ids:
        r=ask(p)
        out.append(r)
        if 'text' in r:break
    if mode=='review' and 'text' in r:
        other=next((x for x in ids if x not in [a['name'] for a in out]),p)
        out.append(call(other,cfg[other],msg+[dict(role='assistant',content=r['text']),dict(role='user',content='Bağımsız bir editör olarak önceki yanıtın hatalarını kontrol et. Önemli düzeltmeleri belirt ve son yanıtı yaz.')]))
    return dict(results=out)
token=secrets.token_hex(32)
class App(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def respond(self,b,typ):
        self.send_response(200)
        self.send_header('Content-Type',typ+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(b.encode())
    def do_GET(self):
        if self.headers.get('Host')!=host or self.path!='/':return self.send_error(404)
        self.respond(page.replace('SESSION_KEY',token),'text/html')
    def do_POST(self):
        if self.headers.get('Host')!=host or self.headers.get('Origin')!='http://'+host or self.headers.get('X-Panel')!=token:return self.send_error(403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=2000000: raise ValueError()
            result=run(json.loads(self.rfile.read(n)))
        except Exception:result=dict(error='Anahtarı, model adını ve veri boyutunu kontrol et.')
        self.respond(json.dumps(result),'application/json')
page=r"""
<!doctype html><html lang=tr><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>Yörünge · AI</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101217;color:#eff1f6;font:15px 'Segoe UI',sans-serif;display:flex;height:100dvh;color-scheme:dark}aside{width:240px;background:#16191f;border-right:1px solid #282b33;padding:23px 15px;display:flex;flex-direction:column;gap:12px}b{font-size:20px;letter-spacing:-.7px}i{font-style:normal;color:#86e5c4}aside b{padding:0 10px 17px}button,select,input,textarea{font:inherit;color:inherit;border:1px solid #343842;background:#20242c;border-radius:11px;padding:11px 14px;max-width:100%}button,select{cursor:pointer}button:hover,select:hover{background:#303642}button:disabled{opacity:.45;cursor:wait}.primary{background:#95edce;color:#0b2b21;font-weight:600;border:0}.primary:hover{background:#bcffe5}main{min-width:0;flex:1;display:flex;flex-direction:column}header,footer,.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}header{border-bottom:1px solid #252930;padding:16px 4%}header select{font-size:14px}label{margin-left:auto;font-size:13px;color:#93e2c6}input{accent-color:#85ddbf}small,p,.muted{color:#a1aaba;line-height:1.65}small{font-size:12px}#history{flex:1;overflow:auto}#history button{display:block;text-align:left;width:100%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;border:none;background:transparent}#history .active,#history button:hover{background:#282d36}#feed{flex:1;overflow:auto;padding:22px 5%}section,footer{max-width:800px;width:100%;margin:auto}#intro{text-align:center;padding-top:clamp(10px,11vh,130px)}h1{font-size:clamp(25px,4vw,39px);letter-spacing:-1.6px;margin:22px 0 0}svg{filter:drop-shadow(0 0 22px #76efc550)}#intro button{margin:6px}footer{padding:14px 20px 20px}form{background:#1b1f27;border:1px solid #393e49;border-radius:19px;padding:12px;width:100%}textarea{resize:vertical;width:100%;border:0;background:none;outline:none;min-height:69px}form button{margin-left:auto}article{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.65;margin:15px 0 25px}article.user{width:fit-content;max-width:87%;background:#26322f;padding:13px 18px;margin-left:auto;border-radius:17px 17px 2px 17px}dialog{background:#171b22;color:inherit;width:650px;border:1px solid #373c46;border-radius:20px;padding:24px}dialog::backdrop{background:#06080bbd}a{color:#92e6cc;text-decoration:none;font-size:13px}.card{padding:18px 0;border-top:1px solid #303641}.card input{flex:1;min-width:130px;width:32%}.card .row{margin:8px 0}.card button{font-size:13px}.bad{color:#ffb599}#menu{display:none}@media(max-width:760px){aside{display:none;position:absolute;height:100%;z-index:2;box-shadow:0 0 70px black}aside.show{display:flex}#menu{display:block}header{padding:10px;gap:5px}header select{max-width:39%;padding:9px}label{margin:auto}#intro{padding-top:15px}}
</style>
<aside><b><i>◎</i> &nbsp;Yörünge</b><button class=primary onclick="fresh()">＋ Yeni sohbet</button><small>SON SOHBETLER</small><div id=history></div><button onclick="erase()">Sohbeti sil</button><button onclick="settings()" id=links>Bağlantılar</button><button onclick="stopPanel()">Paneli kapat</button></aside>
<main><header><button id=menu onclick="side.classList.toggle('show')">☰</button><select id=pick></select><select id=mode><option value=chat>Sohbet</option><option value=compare>Karşılaştır</option><option value=review>Yaz ve denetle</option></select><label><input type=checkbox checked id=free> Sadece ücretsiz</label></header>
<div id=feed><section id=messages></section></div>
<footer><form><textarea id=q placeholder="Mesajını yaz…" required></textarea><div class=row><small id=status></small><button id=send class=primary>Gönder ↑</button></div></form><small id=hint></small></footer></main>
<dialog><div class=row><b>Bağlantılar ve kullanım</b><button style="margin-left:auto" onclick="dlg.close()">Kapat</button></div>
<p>Anahtarlar bu Windows hesabıyla şifrelenir. Boş bırakırsan mevcut anahtar korunur. Sayaçlar bu paneldeki başarılı yanıtları ve bildirilen toplam token sayısını gösterir.</p>
<p>Ücretsiz mod OpenRouter ücretsiz modelleri ve yerel Ollama ile sınırlı. Diğer hesaplarda ücretsiz kota olsa bile ücret oluşabilir. Model adını sağlayıcının güncel listesine göre değiştirebilirsin.</p><div id=cards></div></dialog>
<script>
const $=s=>document.querySelector(s),side=$('aside'),dlg=$('dialog'),pick=$('#pick'),mode=$('#mode'),free=$('#free'),q=$('#q'),feed=$('#feed'),box=$('#messages')
let items=[],chats=JSON.parse(localStorage.yorunge||'[]'),current=chats[0]||{rows:[]},busy=false
function add(parent,tag,txt,cls=''){let x=document.createElement(tag);x.textContent=txt;x.className=cls;parent.append(x);return x}
async function api(d){let r=await fetch('/',{method:'POST',headers:{'X-Panel':'SESSION_KEY','Content-Type':'application/json'},body:JSON.stringify(d)});if(!r.ok)throw Error('Paneli yenile.');let a=await r.json();if(a.error)throw Error(a.error);return a}
function update(a){
 items=a.items;let old=pick.value;pick.replaceChildren(new Option('Otomatik','auto'))
 for(let x of items.filter(x=>x.on))pick.add(new Option(x.name,x.name))
 if(items.some(x=>x.on&&x.name===old))pick.value=old
 $('#links').textContent='Bağlantılar  ·  '+items.filter(x=>x.on).length
 tips()
}
async function stopPanel(){
 if(busy)return alert('Önce yanıtın tamamlanmasını bekle.')
 if(confirm('Yerel sunucu kapatılsın mı?')){await api({action:'stop'});document.body.textContent='Yörünge kapandı. Bu sekmeyi kapatabilirsin.'}
}
function tips(){
 pick.disabled=mode.value!=='chat'
 $('#status').textContent=busy?'Yanıt bekleniyor…':free.checked?'Ücretsiz mod':'Ücret oluşabilir'
 $('#hint').textContent=(mode.value==='compare'?'Tüm uygun servislere gönderilir.':mode.value==='review'?'İkinci servis yanıtı denetler. Tek bağlantıda aynı servis kullanılır.':pick.value==='auto'?'Hata olursa sıradaki uygun servise geçilir.':'Yalnızca seçilen servise gönderilir.')+' Son 20 mesaj paylaşılır. Geçmiş bu tarayıcıda saklanır.'
}
mode.onchange=pick.onchange=tips
free.onchange=()=>{if(!free.checked&&!confirm('Tüm kayıtlı sağlayıcılar kullanılabilir ve API ücreti doğabilir. Devam edilsin mi?'))free.checked=true;tips()}
function settings(){
 side.classList.remove('show');let root=$('#cards');root.replaceChildren()
 for(let x of items){
 let card=add(root,'div','','card'),r=add(card,'div','','row')
 add(r,'strong',x.name);add(r,'i',x.on?'Kayıtlı':'')
 let a=add(r,'a',x.name==='Ollama'?'Kurulum ↗':'Anahtar al ↗');a.href=x.link;a.target='_blank';a.rel='noopener noreferrer'
 let row=add(card,'div','','row'),m=add(row,'input','');m.value=x.model;m.title='Model kimliği'
 let k=add(row,'input','');k.type='password';k.autocomplete='off';k.placeholder=x.on?'••••••••':'API anahtarı';k.hidden=x.name==='Ollama'
 async function change(remove){try{update(await api({action:'config',name:x.name,model:m.value,key:k.value,remove}));settings();render()}catch(e){alert(e.message)}}
 add(row,'button','Kaydet','primary').onclick=()=>change(false)
 if(x.on)add(row,'button','Kaldır').onclick=()=>change(true)
 let u=x.usage;add(card,'small',(u.count||0)+' yanıt · '+(u.tokens||0)+' token'+(u.remaining!=null?' · Kalan istek '+u.remaining+' ('+u.time+')':''))
 }
 if(!dlg.open)dlg.showModal()
}
function save(){try{localStorage.yorunge=JSON.stringify(chats)}catch{alert('Tarayıcı depolama alanı dolu. Geçmiş kaydedilemedi.')}}
function fresh(){current={rows:[]};q.value='';side.classList.remove('show');render()}
function erase(){if(confirm('Bu sohbet silinsin mi?')){chats=chats.filter(c=>c!==current);save();fresh()}}
function render(){
 let hist=$('#history');hist.replaceChildren()
 for(let c of chats)add(hist,'button',c.rows[0].content.slice(0,38),c===current?'active':'').onclick=()=>{current=c;side.classList.remove('show');render()}
 box.replaceChildren()
 if(!current.rows.length){
 box.innerHTML='<div id="intro"></div>'
 let el=box.firstChild
 el.innerHTML='<svg width="86" height="76" viewBox="0 0 86 76" fill="none" stroke="#91eacb" stroke-width="2"><ellipse cx="43" cy="38" rx="40" ry="16" transform="rotate(-38 43 38)"/><ellipse cx="43" cy="38" rx="40" ry="16" transform="rotate(38 43 38)"/><circle cx="43" cy="38" r="6" fill="#91eacb"/></svg><h1>Bugün ne yapalım?</h1>'
 add(el,'p',items.some(x=>x.on)?'Bir model seç veya yönlendirmeyi Yörünge’ye bırak.':'İlk sohbetin için OpenRouter anahtarını ekle veya Ollama bağla.')
 add(el,'button','Bağlantıları yönet','primary').onclick=settings
 }else for(let x of current.rows){
 if(x.role!=='user')add(box,'i',x.name+'  ·  '+x.model)
 add(box,'article',x.content,x.role==='error'?'bad':x.role)
 }
 feed.scrollTop=feed.scrollHeight
}
q.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('form').requestSubmit()}}
$('form').onsubmit=async e=>{
 e.preventDefault();let text=q.value.trim();if(busy||!text)return
 if(!items.some(x=>x.on)){settings();return}
 if(!free.checked&&!confirm('Bu istekte ücretli API kullanımı mümkün. Gönderilsin mi?'))return
 let c=current,rows=c.rows,request={role:'user',content:text}
 let payload={action:'ask',mode:mode.value,pick:pick.disabled?'auto':pick.value,paid:!free.checked,messages:[...rows.filter(x=>x.role!=='error'&&!x.skip),request].slice(-21)}
 busy=true;$('#send').disabled=true;tips();q.value='';rows.push(request);chats=[c,...chats.filter(x=>x!==c)];save();render()
 try{
 let a=await api(payload),ok=a.results.filter(r=>r.text)
 if(!ok.length)request.skip=true
 for(let r of a.results)rows.push({role:r.error?'error':'assistant',name:r.name,model:r.model,content:r.text||r.error,skip:r!==ok.at(-1)})
 if(!ok.length&&current===c)q.value=text
 update(await api({action:'info'}))
 }catch(err){request.skip=true;alert(err.message);if(current===c)q.value=text}
 finally{busy=false;$('#send').disabled=false;tips();save();render()}
}
api({action:'info'}).then(a=>{update(a);render()}).catch(e=>alert(e.message))
</script></html>
"""

if __name__=='__main__':
    for port in (58371,58372,58373,58374,0):
        try:
            server=ThreadingHTTPServer(('127.0.0.1',port),App)
            break
        except OSError:
            if not port:raise
            continue
    host='127.0.0.1:'+str(server.server_port)
    print('Yörünge http://'+host)
    threading.Thread(target=webbrowser.open,args=('http://'+host,),daemon=True).start()
    try:server.serve_forever()
    finally:server.server_close()
