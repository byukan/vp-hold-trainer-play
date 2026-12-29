/* The trainer is a single self-contained HTML document. */
const VERSION = "1.8.29";
const SCOPE = new URL(self.registration.scope);
const TRAINER_URL = SCOPE.href;
const SHELL_DATABASE = "vp-hold-trainer-offline-shell";
const SHELL_STORE = "documents";
const POLICY_HEADERS = [
  "content-security-policy", "cross-origin-embedder-policy", "cross-origin-opener-policy",
  "cross-origin-resource-policy", "permissions-policy", "referrer-policy",
  "x-content-type-options", "x-frame-options"
];

function isTrainerURL(address) {
  if (typeof address !== "string") return false;
  const url = new URL(address);
  return url.origin === SCOPE.origin &&
    (url.pathname === SCOPE.pathname || url.pathname === SCOPE.pathname + "index.html");
}

function compareVersions(left, right) {
  const parts = left.split(".").map(Number);
  const other = right.split(".").map(Number);
  for (let i = 0; i < parts.length; i++) {
    if (parts[i] !== other[i]) return parts[i] - other[i];
  }
  return 0;
}

function trainerVersion(html) {
  const version = html.match(/<meta name="vp-trainer-version" content="(\d+\.\d+\.\d+)"\s*\/?>/);
  if (!version || !html.startsWith("<!DOCTYPE html>") || !html.trimEnd().endsWith("</html>") ||
      !html.includes("<title>VP Hold Trainer</title>") || !html.includes('id="cardsGrid"') ||
      !html.includes('id="checkBtn"') || !html.includes("vp_hold_trainer_state_v1")) {
    throw new Error("The response did not contain a complete trainer.");
  }
  return version[1];
}

async function fetchTrainer(timeout) {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), timeout);
  try {
    const response = await fetch(TRAINER_URL, {
      cache: "no-store",
      credentials: "omit",
      mode: "same-origin",
      redirect: "error",
      signal: abort.signal
    });
    if (response.status !== 200 || response.url !== TRAINER_URL ||
        !/^text\/html(?:\s*;|$)/i.test(response.headers.get("Content-Type") || "")) {
      throw new Error("Could not download the trainer.");
    }
    const body = await response.clone().arrayBuffer();
    const version = trainerVersion(new TextDecoder("utf-8", { fatal: true }).decode(body));
    const headers = [["Content-Type", "text/html; charset=utf-8"]];
    for (const name of POLICY_HEADERS) {
      if (response.headers.has(name)) headers.push([name, response.headers.get(name)]);
    }
    return { response, shell: { body, version, headers } };
  } finally {
    clearTimeout(timer);
  }
}

function openShellDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(SHELL_DATABASE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(SHELL_STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function storedTrainer(replacement) {
  const database = await openShellDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(SHELL_STORE, replacement ? "readwrite" : "readonly");
      const store = transaction.objectStore(SHELL_STORE);
      const read = store.get(TRAINER_URL);
      let selected;
      read.onsuccess = () => {
        selected = read.result;
        // The read and replacement share one transaction, including across workers.
        if (replacement && (!selected || compareVersions(replacement.version, selected.version) >= 0)) {
          store.put(replacement, TRAINER_URL);
          selected = replacement;
        }
      };
      transaction.oncomplete = () => resolve(selected);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    database.close();
  }
}

function offlineResponse(shell) {
  return new Response(shell.body, { headers: shell.headers });
}

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const { shell } = await fetchTrainer(25000);
    // The two files of a release can arrive at different times during a deploy.
    if (shell.version !== VERSION) throw new Error("The trainer release is still publishing.");
    await storedTrainer(shell);
    if (!await storedTrainer()) throw new Error("Could not verify the offline trainer.");
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil(self.clients.claim());
});

async function refreshTrainer() {
  const { response, shell } = await fetchTrainer(6000);
  if (compareVersions(shell.version, VERSION) < 0) throw new Error("The network returned an older release.");
  try {
    const stored = await storedTrainer(shell);
    // An older CDN response cannot displace a newer verified shell.
    if (stored && compareVersions(shell.version, stored.version) < 0) {
      return { response: offlineResponse(stored), saved: true };
    }
    return { response, saved: Boolean(stored) };
  } catch (_) {
    // The online trainer still works when the browser cannot save the shell.
  }
  return { response, saved: false };
}

let refreshing = null;
function refreshOnce() {
  if (!refreshing) {
    refreshing = refreshTrainer().finally(() => { refreshing = null; });
  }
  return refreshing;
}

async function openTrainer() {
  try {
    return (await refreshOnce()).response.clone();
  } catch (_) {
    const fallback = await storedTrainer().catch(() => null);
    return fallback ? offlineResponse(fallback) : new Response("Reconnect to open VP Hold Trainer.", {
      status: 503,
      headers: { "Content-Type": "text/plain; charset=utf-8" }
    });
  }
}

self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method === "GET" && request.mode === "navigate" && isTrainerURL(request.url)) {
    event.respondWith(openTrainer());
  }
});

self.addEventListener("message", event => {
  const type = event.data?.type;
  const reply = event.ports[0];
  if (!isTrainerURL(event.source?.url) || !reply ||
      (type !== "vp-trainer-offline-status" && type !== "vp-trainer-refresh")) return;
  event.waitUntil((async () => {
    const checked = type === "vp-trainer-refresh" ? await refreshOnce().catch(() => null) : null;
    const stored = await storedTrainer().catch(() => null);
    const report = { ready: Boolean(stored), version: stored?.version };
    if (type === "vp-trainer-refresh") {
      report.checkResult = checked?.saved && stored ? "ok" : "failed";
      report.checkedAt = Date.now();
    }
    reply.postMessage(report);
    reply.close();
  })());
});
