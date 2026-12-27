import http from 'node:http'
import {timingSafeEqual,createHash,randomBytes} from 'node:crypto'
import app from './app.mjs'
const pw=process.env.PANEL_PASSWORD
if(!pw||pw.length<16)throw Error('PANEL_PASSWORD en az 16 karakter olmalı.')
const digest=value=>createHash('sha256').update(value).digest()
const expected=digest(pw)
const sessions=new Map(), failures=new Map()
const ttl=12*3600*1000
setInterval(()=>{
 for(const [id,end] of sessions)if(end<=Date.now())sessions.delete(id)
 for(const [ip,v] of failures)if(v.end<=Date.now())failures.delete(ip)
},60000).unref()
http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store')
 res.setHeader('X-Frame-Options','DENY')
 res.setHeader('Strict-Transport-Security','max-age=31536000')
 const end=(status,obj={})=>{res.writeHead(status,{'Content-Type':'application/json'});res.end(JSON.stringify(obj))}
 try{
 if(req.url==='/healthz'){res.end('ok');return}
 const base='https://'+req.headers.host
 if(req.method==='GET'&&req.url==='/'){
  const result=await app.fetch(new Request(base+'/'))
  res.writeHead(result.status,Object.fromEntries(result.headers))
  res.end(await result.text());return
 }
 if(req.method!=='POST'||!['/api/login','/api/logout','/api/chat'].includes(req.url))return end(404)
 if(req.headers.origin!==base||req.headers['x-yorunge']!=='1')return end(403)
 const id=req.headers['x-panel-session']
 const login=req.url==='/api/login'
 if(!login&&!(sessions.get(id)>Date.now()))return end(401,{error:'Oturum süresi doldu. Sayfayı yenileyip tekrar giriş yap.'})
 if(req.url==='/api/logout'){sessions.delete(id);return end(200)}
 let chunks=[],size=0
 for await(const b of req){size+=b.length;if(size>(login?4096:2000000))return end(413);chunks.push(b)}
 const bytes=Buffer.concat(chunks)
 if(login){
  const ip=(process.env.RENDER&&req.headers['x-forwarded-for']?.split(',').at(-1)?.trim())||req.socket.remoteAddress
  let v=failures.get(ip)
  if(!v||v.end<=Date.now())v={count:0,end:Date.now()+60000}
  if(v.count>=10)return end(429)
  const value=JSON.parse(bytes.toString()).password
  if(typeof value!=='string'||!timingSafeEqual(digest(value),expected)){
   v.count++;failures.set(ip,v);return end(401)
  }
  failures.delete(ip)
  const session=randomBytes(32).toString('hex')
  if(sessions.size>=5000)sessions.delete(sessions.keys().next().value)
  sessions.set(session,Date.now()+ttl)
  return end(200,{session})
 }
 const result=await app.fetch(new Request(base+req.url,{method:'POST',headers:{origin:base,'X-Yorunge':'1'},body:bytes}))
 res.writeHead(result.status,Object.fromEntries(result.headers))
 res.end(Buffer.from(await result.arrayBuffer()))
 }catch{end(400)}
}).listen(Number(process.env.PORT||3000),process.env.RENDER?'0.0.0.0':'127.0.0.1')
