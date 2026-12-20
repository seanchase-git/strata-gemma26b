"use strict";
const $ = selector => document.querySelector(selector);
const box = $("form textarea"), send = $("#send"), stopButton = $("#cancel");
const statusLine = $("#status"), scrollArea = $("#scroll");
const storageKey = "strata-gemma.history.1";
let chats = [], current, active, ready = false, capacity = 0;
const instructions = $("#system");
let defaultPrompt = "";
let saved = true, hotChat, modelKey;
async function snapshot(id, action) {
  const response = await fetch("/slots/0?action=" + action, {
    method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({filename:"chat-" + id + ".bin"})
  });
  if (!response.ok) return false;
  return response.json();
}
try {
  chats = JSON.parse(localStorage.getItem(storageKey) || "[]");
  if (!Array.isArray(chats)) throw Error();
} catch {
  chats = [];
  saved = false;
}

function persist() {
  if (saved) {
    try { localStorage.setItem(storageKey, JSON.stringify(chats)); }
    catch { saved = false; }
  }
  if (!saved) $("aside small").textContent = "Storage unavailable. Copy important replies.";
}

function node(tag, value, className = "") {
  const el = document.createElement(tag);
  el.className = className;
  el.textContent = value;
  return el;
}

function controls() {
  instructions.disabled = !ready || Boolean(active);
  $("#clearSystem").disabled = $("#resetSystem").disabled = instructions.disabled;
  send.disabled = !ready || !box.value.trim() || Boolean(active);
  send.hidden = Boolean(active);
  stopButton.hidden = !active;
  document.querySelectorAll("#new, nav button, #thread .change").forEach(b => b.disabled = Boolean(active) || !ready);
}

function sidebar() {
  $("#history").replaceChildren();
  for (const chat of chats) {
    const row = node("div", "", "entry" + (chat === current ? " active" : ""));
    const title = (chat.revision ? "Revision · " : "") + chat.messages[0].content.slice(0, 70);
    const open = node("button", title);
    open.title = title;
    open.onclick = () => select(chat);
    const del = node("button", "×");
    del.setAttribute("aria-label", "Delete conversation " + title);
    del.onclick = async () => {
      if (active || !confirm("Delete this conversation from this browser?")) return;
      if (chat.id && chat.snapshots) {
        try {
          if (!await snapshot(chat.id, "delete")) throw Error();
        } catch {
          statusLine.textContent = "Could not clear the disk cache. Start Gemma and try again.";
          return;
        }
      }
      chats = chats.filter(item => item !== chat);
      persist();
      if (chat === current) select(chats[0]);
      else sidebar();
    };
    row.append(open, del);
    $("#history").append(row);
  }
}

function bottom() { scrollArea.scrollTop = scrollArea.scrollHeight; }

const editor = $("#editor"), revision = $("#revision"), resend = $("#resend");
function editMessage(index, text) {
  if (active || !ready) return;
  revision.value = text;
  $("#editNote").textContent = hasLaterTurns(index)
    ? "This starts a new version here. The original chat and later messages stay in the sidebar."
    : "A new reply will replace the current one. Press ⌘Enter to resend.";
  revision.oninput();
  resend.onclick = () => {
    if (!revision.value.trim()) return;
    editor.close();
    return generate(false, index);
  };
  editor.showModal();
  revision.focus();
}

function hasLaterTurns(index) {
  return current.messages.slice(index + 1).some(m => m.role === "user");
}

$("#discard").onclick = () => editor.close();
revision.oninput = () => { resend.disabled = !revision.value.trim(); };
revision.onkeydown = e => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !e.isComposing) {
    e.preventDefault();
    resend.click();
  }
};

async function deleteMessage(index) {
  if (active || !ready) return;
  const messages = current.messages.slice();
  const pair = messages[index].role === "user" && messages[index+1]?.role === "assistant";
  const count = pair ? 2 : 1;
  const question = pair ? "Delete this message and Gemma’s reply?" : "Delete this message?";
  if (!confirm(question + (index + count < messages.length ? " Later messages will stay." : ""))) return;
  messages.splice(index, count);
  const updated = {...current, messages, meter:"", snapshots:undefined};
  const next = chats.flatMap(c => c !== current ? [c] : messages.length ? [updated] : []);
  try {
    if (!saved) throw Error();
    localStorage.setItem(storageKey, JSON.stringify(next));
  } catch {
    statusLine.textContent = "Could not save the change. Your message is still here.";
    return;
  }
  const old = current;
  chats = next;
  current = updated;
  hotChat = null;
  $("#meter").textContent = "";
  statusLine.textContent = "Deleted.";
  draw();
  if (old.snapshots) {
    // Prevent a new turn from writing a fresh snapshot until cleanup ends.
    active = new AbortController();
    controls();
    stopButton.hidden = true;
    if (!await snapshot(old.id, "delete").catch(() => false))
      statusLine.textContent = "Deleted from chat. Could not clear the disk cache.";
    active = null;
    controls();
  }
  box.focus();
}

function draw() {
  $("#thread").replaceChildren();
  $("main").classList.toggle("empty", !current.messages.length);
  for (const [index, m] of current.messages.entries()) {
    const article = node("article", "", m.role);
    article.setAttribute("aria-label", m.role === "user" ? "You" : "Gemma");
    const body = node("div", m.content, "body");
    article.append(body);
    const actions = node("div", "", "actions");
    if (m.role === "user") {
      const edit = node("button", "Edit & Resend", "change");
      edit.onclick = () => editMessage(index, m.content);
      actions.append(edit);
    } else {
      const copy = node("button", "Copy");
      copy.onclick = async () => {
        try { await navigator.clipboard.writeText(m.content); copy.textContent = "Copied"; }
        catch { copy.textContent = "Select the text to copy"; }
      };
      actions.append(copy);
      if (m === current.messages.at(-1) && current.messages[index-1]?.role === "user") {
        const retry = node("button", "Try again", "change");
        retry.onclick = () => generate(true);
        actions.append(retry);
      }
    }
    const remove = node("button", "Delete", "change");
    remove.onclick = () => deleteMessage(index);
    actions.append(remove);
    article.append(actions);
    $("#thread").append(article);
  }
  sidebar();
  controls();
}

function resize() {
  box.style.height = "auto";
  box.style.height = Math.min(box.scrollHeight, innerHeight * .32) + "px";
  controls();
}

function select(chat) {
  if (active) return;
  current = chat || {messages: [], system: defaultPrompt};
  $("#instructions").open = false;
  showSystem();
  current.id ||= crypto.randomUUID().replaceAll("-", "");
  box.value = "";
  statusLine.textContent = ready ? "On this Mac" : "Connecting…";
  $("#meter").textContent = current.meter || "";
  if (matchMedia("(max-width:760px)").matches) document.body.classList.remove("hide");
  draw();
  resize();
  bottom();
  box.focus();
}

async function stream(messages, signal, piece) {
  const response = await fetch("/v1/chat/completions", {
    method: "POST", headers: {"Content-Type": "application/json"}, signal,
    body: JSON.stringify({messages, stream:true, stream_options:{include_usage:true},
                          reasoning_effort:"none", temperature:1.0, top_p:0.95, top_k:64,
                          min_p:0.05, repetition_penalty:1.05, max_tokens:0})
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw Error(data.error?.message || "Gemma could not answer. Check the server window.");
  }
  const reader = response.body.getReader(), decoder = new TextDecoder();
  let buffer = "", stats = {};
  while (true) {
    const {value, done} = await reader.read();
    if (done) throw Error("The connection closed before Gemma finished.");
    buffer += decoder.decode(value, {stream:true});
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      if (!line.startsWith("data:")) continue;
      const raw = line.slice(5).trim();
      if (raw === "[DONE]") return stats;
      const event = JSON.parse(raw);
      if (event.error) throw Error(event.error.message);
      const choice = event.choices?.[0];
      if (choice?.delta?.content) piece(choice.delta.content);
      if (choice?.finish_reason) stats.reason = choice.finish_reason;
      if (event.usage) stats.tokens = event.usage.total_tokens;
      if (event.timings) {
        stats.speed = event.timings.predicted_per_second;
        stats.reused = event.timings.cache_n;
      }
    }
  }
}

// Prefill can take minutes on long documents. The engine reports equivalent
// token progress as layers complete. The completion stream owns the answer.
async function readingProgress(signal, answer) {
  try {
    const response = await fetch("/v1/status", {signal, cache:"no-store"});
    const slot = (await response.json()).slots?.[0];
    if (active?.signal === signal && !answer.content && slot?.phase === "prefilling" && slot.prefill_total) {
      statusLine.textContent = "Reading " + slot.prefill_done.toLocaleString() + " / " +
        slot.prefill_total.toLocaleString() + " tokens…";
    }
  } catch { /* The completion stream reports connection failures. */ }
}

async function generate(retry, editIndex = null) {
  if (active || !ready) return;
  const editing = editIndex !== null;
  const original = current;
  const fork = editing && hasLaterTurns(editIndex);
  const input = editing ? revision.value.trim() : retry ? current.messages.at(-2).content : box.value.trim();
  if (!input) return;
  const previous = current.messages.slice();
  const prefix = editing ? previous.slice(0, editIndex) : previous;
  const turn = retry ? previous.slice(0, -1) : [...prefix, {role:"user", content:input}];
  // Keep the saved transcript untouched while the replacement streams.
  if (editing) {
    current = {...original, meter:"", snapshots:original.snapshots && !fork ? {} : undefined};
    if (fork) {
      current.id = crypto.randomUUID().replaceAll("-", "");
      current.revision = true;
    }
  }
  const id = current.id;
  const answer = {role:"assistant", content:""};
  active = new AbortController();
  current.messages = [...turn, answer];
  if (!retry && !editing) box.value = "";
  resize();
  draw();
  bottom();
  const body = $("#thread article:last-child .body");
  let timer;
  statusLine.textContent = "Reading…";
  $("#meter").textContent = "";
  try {
    if (hotChat !== original.id && original.snapshots?.[modelKey]) {
      statusLine.textContent = "Restoring conversation…";
      const restored = await snapshot(original.id, "restore").catch(() => false);
      // A quota eviction is harmless. Rebuild the snapshot on this turn.
      if (!restored && !editing) delete current.snapshots[modelKey];
      if (active.signal.aborted) throw Error();
      statusLine.textContent = "Reading…";
    }
    hotChat = null;
    timer = setInterval(readingProgress, 2000, active.signal, answer);
    const messages = current.system?.trim() ? [{role:"system", content:current.system}, ...turn] : turn;
    const stats = await stream(messages, active.signal, piece => {
      clearInterval(timer);
      const follow = scrollArea.scrollHeight-scrollArea.scrollTop-scrollArea.clientHeight < 90;
      answer.content += piece;
      body.append(document.createTextNode(piece));
      statusLine.textContent = "Writing…";
      if (follow) bottom();
    });
    if (!answer.content) throw Error("No reply came through. Try again.");
    current.meter = stats.tokens ? stats.tokens.toLocaleString() + " / " + capacity.toLocaleString() + " tokens" : "";
    hotChat = id;
    const cached = stats.reused ? " · " + stats.reused.toLocaleString() + " tokens reused" : "";
    statusLine.textContent = stats.reason === "length" ? "Reply limit reached." :
      stats.speed ? stats.speed + " tokens/s" + cached : "On this Mac";
    // Keep the live prefix in the engine. Checkpoint long chats periodically
    // so reopening one does not require rereading the entire transcript.
    const last = retry ? 0 : current.snapshots?.[modelKey] || 0;
    if (saved && stats.tokens >= 1024 && (!last || stats.tokens - last >= 4096)) {
      const message = statusLine.textContent;
      statusLine.textContent = "Saving prompt cache…";
      stopButton.hidden = true;
      const result = await snapshot(id, "save").catch(() => false);
      statusLine.textContent = message;
      if (result) {
        current.snapshots ||= {};
        current.snapshots[modelKey] = result.n_saved;
      } else {
        statusLine.textContent += " · Disk cache unavailable";
      }
    }
  } catch (e) {
    current.meter = "";
    statusLine.textContent = active.signal.aborted ? "Stopped." : e.message;
    if (editing) {
      current = original;
      hotChat = null;
    } else if (!answer.content) {
      current.messages = previous;
      if (!retry) box.value = input;
    }
  } finally {
    clearInterval(timer);
    if (answer.content && (!editing || current !== original)) {
      chats = [current, ...chats.filter(c => fork || c !== original)];
      persist();
    }
    active = null;
    $("#meter").textContent = current.meter || "";
    draw();
    resize();
    box.focus();
    if (editing && current === original) editMessage(editIndex, input);
  }
}

function showSystem() {
  instructions.value = current.system || "";
  $("#promptState").textContent = instructions.value.trim() ? "· On" : "· Off";
  $("#copySystem").textContent = "Copy";
}

function setSystem(value) {
  if (active || !ready || value === current.system) return;
  current.system = value;
  current.meter = "";
  $("#meter").textContent = "";
  // Keep the files for explicit deletion and quota management. A changed
  // prefix needs a fresh checkpoint on the next successful response.
  if (current.snapshots) current.snapshots = {};
  hotChat = null;
  showSystem();
  if (current.messages.length) persist();
}

instructions.oninput = () => setSystem(instructions.value);
$("#copySystem").onclick = async () => {
  try {
    await navigator.clipboard.writeText(instructions.value);
    $("#copySystem").textContent = "Copied";
  } catch {
    instructions.select();
    $("#copySystem").textContent = "Press ⌘C";
  }
};
$("#resetSystem").onclick = () => setSystem(defaultPrompt);
$("#clearSystem").onclick = () => setSystem("");
$("#new").onclick = () => select();
$("#toggle").onclick = () => document.body.classList.toggle("hide");
stopButton.onclick = () => active?.abort();
$("form").onsubmit = e => { e.preventDefault(); generate(false); };
box.oninput = resize;
box.onkeydown = e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    generate(false);
  }
};
select(chats[0]);
if (!saved) persist();
fetch("/health").then(r => r.json()).then(async info => {
  if (!info.loaded) throw Error();
  const response = await fetch("/gemma/system", {
    method:"POST", headers:{"Content-Type":"application/json"}, body:"{}", cache:"no-store"
  });
  if (!response.ok) throw Error("Could not load the default system prompt");
  defaultPrompt = (await response.json()).prompt;
  if (!current.messages.length) {
    current.system = defaultPrompt;
    showSystem();
  }
  capacity = info.max_context;
  modelKey = info.model + "/" + capacity;
  $("#model").textContent = "26B · " + info.model.split("-").pop().toUpperCase() + " · " + capacity/1024 + "K";
  ready = true;
  statusLine.textContent = "On this Mac";
  controls();
}).catch(() => {
  $("#model").textContent = "Offline";
  statusLine.textContent = "Start Gemma.command, then reload this page.";
});
