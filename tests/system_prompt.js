// No browser dependencies or real localStorage. Run with node tests/system_prompt.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const elements = new Map();
function element() {
  return {style:{}, classList:{toggle(){}, remove(){}}, value:"",
          append(){}, replaceChildren(){}, setAttribute(){}, focus(){}};
}
function select(key) {
  if (!elements.has(key)) elements.set(key, element());
  return elements.get(key);
}
let saved = JSON.stringify([{id:"old", messages:[{role:"user",content:"original"}]}]);
let copied, sent;
const context = vm.createContext({
  document:{querySelector:select, querySelectorAll:()=>[], body:element(),
            createElement:element, createTextNode:String},
  navigator:{clipboard:{writeText:async s => { copied = s; }}},
  matchMedia:()=>({matches:false}), crypto:require("node:crypto"), innerHeight:900,
  localStorage:{getItem:()=>saved, setItem:(_, value)=>{saved = value;}},
  AbortController, TextDecoder, setInterval, clearInterval,
  fetch:async (url, options) => {
    if (url === "/health") return {json:async()=>({loaded:true, model:"q8", max_context:65536})};
    if (url === "/gemma/system") return {ok:true, json:async()=>({prompt:"default"})};
    assert.equal(url, "/v1/chat/completions");
    sent = JSON.parse(options.body);
    return new Response('data: {"choices":[{"delta":{"content":"reply"}}]}\n\ndata: [DONE]\n\n');
  }
});
vm.runInContext(fs.readFileSync("web/gemma.js","utf8"), context);
setImmediate(async () => {
  const prompt = select("#system");
  assert.equal(prompt.value, "");
  select("#new").onclick();
  assert.equal(prompt.value, "default");
  prompt.value = "custom\n🩷";
  prompt.oninput();
  await select("#copySystem").onclick();
  assert.equal(copied, prompt.value);
  select("form textarea").value = "story";
  await vm.runInContext("generate(false)", context);
  assert.deepEqual(sent.messages, [{role:"system",content:copied},{role:"user",content:"story"}]);
  assert.equal(sent.temperature, .9);
  assert.equal(sent.top_k, 64);
  assert.equal(sent.top_p, .95);
  assert.equal(sent.reasoning_effort, "none");
  assert.equal(JSON.parse(saved)[0].messages[0].role, "user");
  vm.runInContext("select(chats[1])", context);
  assert.equal(prompt.value, "");
  vm.runInContext("select(chats[0])", context);
  assert.equal(prompt.value, copied);
  select("#clearSystem").onclick();
  assert.equal(JSON.parse(saved)[0].system, "");
  select("#resetSystem").onclick();
  assert.equal(prompt.value, "default");
  assert.equal(JSON.parse(saved)[1].messages[0].content, "original");
});
