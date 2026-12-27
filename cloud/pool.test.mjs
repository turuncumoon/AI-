import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
const keys=['test-key-000001','test-key-000002','test-key-000003']
const script="let calls=0;globalThis.fetch=async (url,opt)=>{const id=opt.headers.Authorization.slice(-1);if(id!=='3'||++calls>2)return new Response('',{status:429,headers:{'retry-after':'90'}});return Response.json({choices:[{message:{content:'ok'}}]})};await import('./server.mjs');setTimeout(()=>console.log('ready'),300)"
const proc=spawn(process.execPath,['--input-type=module','-e',script],{env:{...process.env,RENDER:'',PORT:'58396',SHARED_OPENROUTER_KEY:keys[0],SHARED_OPENROUTER_KEY_2:keys[1],SHARED_OPENROUTER_KEY_3:keys[2]}})
try{
await once(proc.stdout,'data')
const url='http://127.0.0.1:58396'
const routes=await (await fetch(url+'/api/shared')).json()
assert(!JSON.stringify(routes).includes('test-key'))
const router=routes.find(r=>r.name==='OpenRouter')
assert.equal(router.slots,3)
const ask=async()=> (await fetch(url+'/api/chat',{method:'POST',headers:{Origin:'https://127.0.0.1:58396','X-Yorunge':'1'},body:JSON.stringify({...router,shared:true,messages:[]})})).json()
assert.equal((await ask()).slot,3)
assert.equal((await ask()).slot,3)
assert((await ask()).retry>0)
assert((await ask()).retry>0)
}finally{proc.kill()}
console.log('PASS')
