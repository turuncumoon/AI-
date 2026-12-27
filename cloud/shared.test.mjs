import assert from 'node:assert/strict'
import {randomBytes} from 'node:crypto'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
const key=randomBytes(24).toString('hex')
const script="globalThis.fetch=async (url,opt)=>{if(!url.startsWith('https://api.groq.com/')||opt.headers.Authorization!=='Bearer '+process.env.SHARED_GROQ_KEY||JSON.parse(opt.body).model!=='openai/gpt-oss-20b')throw Error();return Response.json({choices:[{message:{content:'ok'}}]})};await import('./server.mjs');setTimeout(()=>console.log('ready'),300)"
for(let i=0;i<2;i++){
const proc=spawn(process.execPath,['--input-type=module','-e',script],{env:{...process.env,RENDER:'',SHARED_OPENROUTER_KEY:'',SHARED_GEMINI_KEY:'',PORT:'58395',SHARED_GROQ_KEY:key}})
try{
await once(proc.stdout,'data')
const url='http://127.0.0.1:58395'
const info=await (await fetch(url+'/api/shared')).json()
assert.deepEqual(info,[{name:'Groq',model:'openai/gpt-oss-20b'}])
const ask=async (d)=>fetch(url+'/api/chat',{method:'POST',headers:{Origin:'https://127.0.0.1:58395','X-Yorunge':'1'},body:JSON.stringify({...info[0],messages:[{role:'user',content:'test'}],shared:true,...d})})
assert.equal((await ask({model:'expensive',paid:true})).status,403)
assert.equal((await ask({name:'Claude'})).status,403)
const a=await (await ask({})).json()
assert.equal(a.text,'ok')
assert(!JSON.stringify(a).includes(key))
}finally{proc.kill();await once(proc,'exit')}
}
console.log('PASS')

