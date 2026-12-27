import http from 'node:http'
import {timingSafeEqual,createHash} from 'node:crypto'
import app from './app.mjs'
const pw=process.env.PANEL_PASSWORD
if(!pw||pw.length<16)throw Error('PANEL_PASSWORD en az 16 karakter olmalı.')
const digest=value=>createHash('sha256').update(value).digest()
const expected=digest('Basic '+Buffer.from('yorunge:'+pw).toString('base64'))
let failures=0
setInterval(()=>{failures=0},60000).unref()
http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store')
 res.setHeader('X-Frame-Options','DENY')
 res.setHeader('Strict-Transport-Security','max-age=31536000')
 const end=(status,msg)=>{res.writeHead(status);res.end(msg)}
 try{
 if(req.url==='/healthz')return end(200,'ok')
 if(!timingSafeEqual(digest(req.headers.authorization||''),expected)){
 if(++failures>30)return end(429,'Bir dakika sonra tekrar dene.')
 res.setHeader('WWW-Authenticate','Basic realm="Yorunge", charset="UTF-8"')
 return end(401,'Giris gerekli.')
 }
 if(!['GET','POST'].includes(req.method)||!['/','/api/chat'].includes(req.url))return end(404,'')
 const base='https://'+req.headers.host
 let chunks=[],size=0
 for await(const b of req){size+=b.length;if(size>2000000)return end(413,'');chunks.push(b)}
 const request=new Request(base+req.url,{method:req.method,headers:{origin:req.headers.origin||'','X-Yorunge':req.headers['x-yorunge']||''},body:size?Buffer.concat(chunks):undefined})
 const result=await app.fetch(request)
 res.writeHead(result.status,Object.fromEntries(result.headers))
 res.end(Buffer.from(await result.arrayBuffer()))
 }catch{end(400,'Gecersiz istek.')}
}).listen(Number(process.env.PORT||3000),process.env.RENDER?'0.0.0.0':'127.0.0.1')
