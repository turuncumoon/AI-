import http from 'node:http'
import app from './app.mjs'
// Only explicit, dedicated free-tier credentials can back a public route.
const shared=new Map()
for(const [name,model,variable] of [
 ['OpenRouter','openrouter/free','SHARED_OPENROUTER_KEY'],
 ['Gemini','gemini-3.5-flash-lite','SHARED_GEMINI_KEY'],
 ['Groq','openai/gpt-oss-20b','SHARED_GROQ_KEY']
]){
 const key=process.env[variable]?.trim()
 if(key&&/^[!-~]{12,1024}$/.test(key))shared.set(name,{name,model,key})
}
const routerPool=[]
for(const [i,suffix] of ['', '_2','_3'].entries()){
 const key=process.env['SHARED_OPENROUTER_KEY'+suffix]?.trim()
 if(key&&/^[!-~]{12,1024}$/.test(key)&&!routerPool.some(x=>x.key===key)){
  routerPool.push({key,slot:i+1,until:0})
 }
}
if(routerPool.length)shared.set('OpenRouter',{name:'OpenRouter',model:'openrouter/free'})
async function usePool(call,body){
 let blocked
 for(const entry of routerPool){
  if(entry.until>Date.now())continue
  const result=await call({...body,key:entry.key})
  const reply=await result.json()
  if(!reply.error)return {...reply,slot:entry.slot}
  if(!reply.retry&& !/^(401|402) /.test(reply.error))return reply
  entry.until=Date.now()+(reply.retry||300)*1000
  blocked=reply
 }
 const retry=Math.max(1,Math.ceil((Math.min(...routerPool.map(x=>x.until))-Date.now())/1000))
 return {error:blocked?.error||'Ortak anahtarlar beklemede.',retry}
}
const limits=new Map()
setInterval(()=>limits.clear(),60000).unref()
http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store')
 res.setHeader('X-Frame-Options','DENY')
 res.setHeader('Strict-Transport-Security','max-age=31536000')
 const end=(status,obj={})=>{res.writeHead(status,{'Content-Type':'application/json'});res.end(JSON.stringify(obj))}
 try{
 if(req.url==='/healthz'){res.end('ok');return}
 if(req.method==='GET'&&req.url==='/api/shared')return end(200,[...shared.values()].map(({name,model})=>({name,model,...(name==='OpenRouter'?{slots:routerPool.length}:{})})))
 const base='https://'+req.headers.host
 if(req.method==='GET'&&req.url==='/'){
  const result=await app.fetch(new Request(base+'/'))
  res.writeHead(result.status,Object.fromEntries(result.headers))
  res.end(await result.text());return
 }
 if(req.method!=='POST'||req.url!=='/api/chat')return end(404)
 if(req.headers.origin!==base||req.headers['x-yorunge']!=='1')return end(403)

 const ip=(process.env.RENDER&&req.headers['x-forwarded-for']?.split(',').at(-1)?.trim())||req.socket.remoteAddress
 const count=limits.get(ip)||0
 if(count>=60)return end(429,{error:'Bir dakika sonra tekrar dene.'})
 limits.set(ip,count+1)
 let chunks=[],size=0
 for await(const b of req){size+=b.length;if(size>2000000)return end(413);chunks.push(b)}
 const data=JSON.parse(Buffer.concat(chunks).toString('utf8'))
 let upstream=data
 if(data.shared===true){
  const route=shared.get(data.name)
  if(!route||data.model!==route.model)return end(403,{error:'Ortak model kullanılamıyor. Sayfayı yenile.'})
  if(!Array.isArray(data.messages)||JSON.stringify(data.messages).length>36000)return end(413,{error:'Ortak kullanım için mesaj çok uzun. Yeni sohbet aç.'})
  for(const [id,max] of [['shared:'+ip,10],['shared:global',30]]){
   const num=limits.get(id)||0
   if(num>=max)return end(429,{error:'Ortak istek sınırı doldu. Bir dakika sonra tekrar dene.'})
   limits.set(id,num+1)
  }
  upstream={...route,messages:data.messages,confirmed:true,paid:false,shared:true}
 }
 const call=payload=>app.fetch(new Request(base+req.url,{method:'POST',headers:{origin:base,'X-Yorunge':'1'},body:JSON.stringify(payload)}))
 if(upstream.shared===true&&upstream.name==='OpenRouter')return end(200,await usePool(call,upstream))
 const result=await call(upstream)
 res.writeHead(result.status,Object.fromEntries(result.headers))
 res.end(Buffer.from(await result.arrayBuffer()))
 }catch{end(400)}
}).listen(Number(process.env.PORT||3000),process.env.RENDER?'0.0.0.0':'127.0.0.1')
