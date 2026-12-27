import app from './app.mjs'
import assert from 'node:assert/strict'
const origin='https://example.org'
const page=await (await app.fetch(new Request(origin))).text()
const js=page.split('<script>')[1].split('</script>')[0]
const send=(name,model,confirmed=false,paid=false)=>app.fetch(new Request(origin+'/api/chat',{method:'POST',headers:{Origin:origin,'X-Yorunge':'1'},body:JSON.stringify({name,model,confirmed,paid,key:'test',messages:[]})}))
let calls=[]
globalThis.fetch=async url=>{
 calls.push(url)
 if(url.includes('googleapis'))return new Response('',{status:429,headers:{'retry-after':'92'}})
 return Response.json({choices:[{message:{content:'ok'}}],usage:{total_tokens:11}},{headers:{'x-ratelimit-remaining-requests':'3','x-ratelimit-remaining-tokens':'200'}})
}
const gm='gemini-3.5-flash-lite',gq='openai/gpt-oss-20b'
for(let args of [['Groq',gq],['Gemini',gm],['Gemini','paid',true],['Groq','paid',true],['Claude','test',true]])assert.equal((await send(...args)).status,403)
assert.equal(calls.length,0)
assert.equal((await (await send('Gemini',gm,true)).json()).retry,92)
assert.equal((await (await send('Groq',gq,true)).json()).leftTokens,'200')
assert(!/openrouter/i.test(page))
for(const paid of [false,true])assert.equal((await send('OpenRouter','openrouter/free',true,paid)).status,400)
assert.equal(calls.length,2)
let transport=async (_,init)=>{let d=JSON.parse(init.body);return send(d.name,d.model,d.confirmed,d.paid)}
let body=js.slice(js.indexOf('const services='),js.indexOf('function update('))
const {api,ready,vault}=new Function('fetch','crypto',body+'\n save=async()=>{};return {api,ready,vault}')(transport,globalThis.crypto)
for(let [name,model] of [['Gemini',gm],['Groq',gq]])await api({action:'config',name,model,key:'test',confirmed:true})
let req={action:'ask',messages:[],paid:false,pick:'auto',mode:'chat'}
assert.deepEqual(ready(req),['Gemini','Groq'])
let res=await api(req)
assert.equal(res.results[0].name,'Gemini')
assert.equal(res.results[1].text,'ok')
assert.deepEqual(ready(req),['Groq'])
assert.equal(vault.usage.Groq.remaining,'3')
assert.equal(vault.usage.Groq.tokens,11)
await api({action:'config',name:'Groq',model:gq,key:'replaced'})
assert.deepEqual(ready(req),[])
console.log('PASS')
