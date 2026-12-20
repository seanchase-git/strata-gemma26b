// No browser dependencies or real localStorage. Run with node tests/system_prompt.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const elements = new Map();
function element() {
  return {style:{}, classList:{toggle(){}, remove(){}}, value:"",
          children:[], append(...items){this.children.push(...items);}, replaceChildren(){this.children=[];},
          showModal(){this.open=true;}, close(){this.open=false;}, setAttribute(){}, focus(){}};
}
function select(key) {
  if (!elements.has(key)) elements.set(key, element());
  return elements.get(key);
}
let saved = JSON.stringify([{id:"old", messages:[{role:"user",content:"original"}]}]);
let copied, sent, fail = false, allow = true;
const slots = [];
const context = vm.createContext({
  confirm:()=>allow,
  document:{querySelector:select, querySelectorAll:()=>[], body:element(),
            createElement:element, createTextNode:String},
  navigator:{clipboard:{writeText:async s => { copied = s; }}},
  matchMedia:()=>({matches:false}), crypto:require("node:crypto"), innerHeight:900,
  localStorage:{getItem:()=>saved, setItem:(_, value)=>{saved = value;}},
  AbortController, TextDecoder, setInterval, clearInterval,
  fetch:async (url, options) => {
    if (url === "/health") return {json:async()=>({loaded:true, model:"q8", max_context:65536})};
    if (url === "/gemma/system") return {ok:true, json:async()=>({prompt:"default"})};
    if (url.startsWith("/slots/")) {
      slots.push(url);
      return {ok:true, json:async()=>({n_saved:1200})};
    }
    assert.equal(url, "/v1/chat/completions");
    if (fail) return new Response('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n');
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
  assert.equal(sent.temperature, 1);
  assert.equal(sent.min_p, .05);
  assert.equal(sent.repetition_penalty, 1.05);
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

  const action = (i, label) => select("#thread").children[i].children[1].children
    .find(b=>b.textContent===label).onclick();
  const box = select("form textarea");
  box.value = "second";
  await vm.runInContext("generate(false)", context);
  box.value = "unsent draft";
  action(2, "Edit & Resend");
  assert.equal(select("#revision").value, "second");
  select("#discard").onclick();
  assert.equal(JSON.parse(saved)[0].messages[2].content, "second");
  action(2, "Edit & Resend");
  select("#revision").value = "corrected";
  fail = true;
  const before = saved;
  await select("#resend").onclick();
  assert.equal(saved, before);
  assert.equal(select("#editor").open, true);
  fail = false;
  await select("#resend").onclick();
  assert.deepEqual(sent.messages.map(m=>m.content), ["default","story","reply","corrected"]);
  assert.equal(box.value, "unsent draft");
  const original = JSON.parse(saved)[0];
  assert.equal(original.messages.length, 4);
  action(0, "Edit & Resend");
  select("#revision").value = "another start";
  await select("#resend").onclick();
  assert.deepEqual(sent.messages.map(m=>m.content), ["default","another start"]);
  assert.deepEqual(JSON.parse(saved)[1], original);
  assert.notEqual(JSON.parse(saved)[0].id, original.id);
  allow = false;
  await action(1, "Delete");
  assert.equal(JSON.parse(saved)[0].messages.length, 2);
  allow = true;
  await action(1, "Delete");
  assert.equal(JSON.parse(saved)[0].messages.length, 1);
  await action(0, "Delete");
  assert.deepEqual(JSON.parse(saved)[0], original);
  vm.runInContext("select(chats[0]); current.snapshots = {old:1200}", context);
  await action(0, "Delete");
  assert.deepEqual(JSON.parse(saved)[0].messages, original.messages.slice(2));
  assert.deepEqual(slots, ["/slots/0?action=delete"]);
  box.value = "new";
  await vm.runInContext("generate(false)", context);
  assert.deepEqual(sent.messages.map(m=>m.content), ["default","corrected","reply","new"]);
});
