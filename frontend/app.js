const BASE = "";
let tools = [];

const statusEl = document.getElementById("status");
const toolsEl = document.getElementById("tools");
const filterEl = document.getElementById("filter");
const refreshBtn = document.getElementById("refresh");
const callToolEl = document.getElementById("call-tool");
const callArgsEl = document.getElementById("call-args");
const callFormEl = document.getElementById("call-form");
const callOutputEl = document.getElementById("call-output");

async function fetchJson(path, init) {
  const res = await fetch(path, init);
  let body;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    body = await res.json();
  } else {
    body = await res.text();
  }
  if (!res.ok) {
    const err = new Error(body && typeof body === "object" ? body.error || res.statusText : body || res.statusText);
    err.status = res.status;
    err.body = body;
    throw err;
  }
  return body;
}

async function loadTools() {
  try {
    tools = await fetchJson("/tools");
    statusEl.textContent = `${tools.length} tool(s) registered`;
    statusEl.className = "ok";
    render();
    renderCallSelector();
  } catch (err) {
    statusEl.textContent = "Gateway unreachable — is the server running?";
    statusEl.className = "bad";
    console.error(err);
  }
}

function render() {
  const q = (filterEl.value || "").toLowerCase();
  const filtered = tools.filter((t) => t.toLowerCase().includes(q));
  toolsEl.innerHTML = "";
  if (filtered.length === 0) {
    toolsEl.innerHTML = '<li class="empty">No matching tools</li>';
    return;
  }
  filtered.forEach((t) => {
    const li = document.createElement("li");
    li.className = "tool-item";
    li.textContent = t;
    li.onclick = () => {
      callToolEl.value = t;
      callArgsEl.value = "{\n  }\n";
    };
    toolsEl.appendChild(li);
  });
}

function renderCallSelector() {
  callToolEl.innerHTML = "";
  tools.forEach((t) => {
    const o = document.createElement("option");
    o.value = t;
    o.textContent = t;
    callToolEl.appendChild(o);
  });
}

filterEl.addEventListener("input", render);
refreshBtn.addEventListener("click", loadTools);

callFormEl.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  callOutputEl.innerHTML = "";
  const tool = callToolEl.value;
  let args = {};
  try {
    args = JSON.parse(callArgsEl.value || "{}");
  } catch (err) {
    callOutputEl.innerHTML = `<div class="error">Invalid JSON: ${err.message}</div>`;
    return;
  }
  try {
    const result = await fetchJson("/call", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tool, args }),
    });
    callOutputEl.innerHTML = `
      <div class="result ${result.ok ? "ok" : "error"}">
        <pre>${JSON.stringify(result, null, 2)}</pre>
      </div>
    `;
  } catch (err) {
    let msg = err.message;
    if (err.body && typeof err.body === "object" && err.body.error) {
      msg = err.body.error;
    }
    callOutputEl.innerHTML = `<div class="error"><pre>${msg}</pre></div>`;
  }
});

loadTools();
