import http from 'node:http'
import app from './app.mjs'
const limits=new Map()
setInterval(()=>limits.clear(),60000).unref()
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
 if(req.method!=='POST'||req.url!=='/api/chat')return end(404)
 if(req.headers.origin!==base||req.headers['x-yorunge']!=='1')return end(403)

 const ip=(process.env.RENDER&&req.headers['x-forwarded-for']?.split(',').at(-1)?.trim())||req.socket.remoteAddress
 const count=limits.get(ip)||0
 if(count>=60)return end(429,{error:'Bir dakika sonra tekrar dene.'})
 limits.set(ip,count+1)
 let chunks=[],size=0
 for await(const b of req){size+=b.length;if(size>2000000)return end(413);chunks.push(b)}
 const bytes=Buffer.concat(chunks)
 const result=await app.fetch(new Request(base+req.url,{method:'POST',headers:{origin:base,'X-Yorunge':'1'},body:bytes}))
 res.writeHead(result.status,Object.fromEntries(result.headers))
 res.end(Buffer.from(await result.arrayBuffer()))
 }catch{end(400)}
}).listen(Number(process.env.PORT||3000),process.env.RENDER?'0.0.0.0':'127.0.0.1')
