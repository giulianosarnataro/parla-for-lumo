// Service worker: unico punto di contatto con il server locale.
// Le pagine di Lumo (content script) parlano con questo worker tramite porte
// chrome.runtime; il worker parla con il server via WebSocket su 127.0.0.1.
//
// Funziona anche con Lumo in secondo piano o chiuso:
//  - la connessione al server resta attiva finché Chrome è aperto (chrome.alarms
//    risveglia il worker se Chrome lo ha sospeso);
//  - se arriva un comando e nessuna scheda di Lumo è aperta, ne apre una;
//  - fornisce i "tick" alle schede: i timer delle schede in background vengono
//    rallentati da Chrome (fino a uno al minuto), quelli del worker no.

const WS_URL = "ws://127.0.0.1:8765/ws/bridge";
const LUMO_URL = "https://lumo.proton.me/";

let ws = null;
let backoff = 1000;
let reconnectTimer = null;
const ports = new Map();     // tabId -> Port
let activeTab = null;        // scheda Lumo a cui inviare i comandi
let pending = [];            // comandi arrivati quando nessuna scheda era aperta
let openingTab = false;

// ---------------------------------------------------------------- avvio automatico del server
// Se il server non risponde, chiediamo a Chrome di avviarlo (native messaging,
// installato una volta con install_windows.ps1). Finché questa porta resta
// aperta il server resta acceso; quando Chrome si chiude, il server si spegne.
const NATIVE_HOST = "com.parla.server";
let nativePort = null;
let lastNativeTry = 0;

function startNativeServer() {
  if (nativePort || Date.now() - lastNativeTry < 20000) return;
  lastNativeTry = Date.now();
  try {
    nativePort = chrome.runtime.connectNative(NATIVE_HOST);
  } catch (e) {
    nativePort = null;
    return;
  }
  nativePort.onDisconnect.addListener(() => {
    // host non installato, server già avviato a mano, oppure server terminato
    const why = chrome.runtime.lastError?.message || "terminato";
    console.info("[Parla] server automatico non attivo:", why);
    nativePort = null;
  });
  setTimeout(connectWS, 1500);   // il server impiega un attimo ad aprire la porta
}

function wsSend(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

function reportTabs() {
  wsSend({ type: "tabs", tabs: [...ports.keys()] });
}

function connectWS() {
  if (ws && (ws.readyState === WebSocket.CONNECTING || ws.readyState === WebSocket.OPEN)) return;
  clearTimeout(reconnectTimer);
  try {
    ws = new WebSocket(WS_URL);
  } catch (e) {
    scheduleReconnect();
    return;
  }
  ws.onopen = () => {
    backoff = 1000;
    reportTabs();
    for (const p of ports.values()) p.postMessage({ type: "bridge_status", connected: true });
  };
  ws.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.type === "pong") return;
    if (msg.type === "config" || msg.type === "voice_state") {   // a tutte le schede
      for (const p of ports.values()) p.postMessage(msg);
      return;
    }
    deliver(msg);
  };
  ws.onclose = () => {
    for (const p of ports.values()) p.postMessage({ type: "bridge_status", connected: false });
    startNativeServer();     // nessun server in ascolto: proviamo ad avviarlo noi
    scheduleReconnect();
  };
  ws.onerror = () => { /* onclose gestisce il retry */ };
}

function scheduleReconnect() {
  clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(connectWS, backoff);
  backoff = Math.min(backoff * 2, 15000);
}

// Invia un comando alla scheda di Lumo; se non ce n'è nessuna, la apre in background.
function deliver(msg) {
  const port = ports.get(activeTab) || [...ports.values()].pop();
  if (port) { port.postMessage(msg); return; }
  if (msg.type !== "send_prompt") return;          // cancel ecc. senza schede: niente da fare
  pending.push(msg);
  if (!openingTab) {
    openingTab = true;
    chrome.tabs.create({ url: LUMO_URL, active: false }, () => {
      setTimeout(() => {                            // pagina mai caricata (es. disconnessi)
        openingTab = false;
        if (pending.length) {
          for (const m of pending) wsSend({ type: "prompt_error", id: m.id, error: "la scheda di Lumo non si è caricata" });
          pending = [];
        }
      }, 45000);
    });
  }
}

chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== "parla" || !port.sender?.tab) return;
  const tabId = port.sender.tab.id;
  ports.set(tabId, port);
  activeTab = tabId;
  connectWS();
  reportTabs();
  port.postMessage({ type: "bridge_status", connected: ws?.readyState === WebSocket.OPEN });

  // comandi in attesa (scheda appena aperta automaticamente)
  if (pending.length) {
    const queued = pending;
    pending = [];
    openingTab = false;
    for (const m of queued) port.postMessage(m);
  }

  port.onMessage.addListener((msg) => {
    switch (msg.type) {
      case "focus": activeTab = tabId; return;
      case "keepalive": wsSend({ type: "ping" }); return;
      case "timer":      // timer "non rallentato" per le schede in background
        setTimeout(() => { try { port.postMessage({ type: "timer", id: msg.id }); } catch { /* scheda chiusa */ } },
          Math.max(0, Math.min(msg.ms, 60000)));
        return;
      default: wsSend({ ...msg, tabId });
    }
  });
  port.onDisconnect.addListener(() => {
    ports.delete(tabId);
    if (activeTab === tabId) activeTab = [...ports.keys()].pop() ?? null;
    reportTabs();
  });
});

// Le schede attive aggiornano "activeTab" quando prendono il focus.
chrome.tabs.onActivated.addListener(({ tabId }) => {
  if (ports.has(tabId)) activeTab = tabId;
});

// Le schede di Lumo già aperte quando l'estensione viene installata o
// ricaricata non ricevono il content script finché non vengono ricaricate:
// lo iniettiamo noi, così non serve aggiornare la pagina.
async function injectIntoOpenTabs() {
  const tabs = await chrome.tabs.query({ url: "https://lumo.proton.me/*" });
  for (const tab of tabs) {
    try {
      await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["selectors.js", "content.js"] });
    } catch (e) {
      console.warn("[Parla] iniezione non riuscita nella scheda", tab.id, e);
    }
  }
}
chrome.runtime.onInstalled.addListener(injectIntoOpenTabs);
chrome.runtime.onStartup.addListener(() => { injectIntoOpenTabs(); connectWS(); });

// Risveglio periodico: se Chrome ha sospeso il worker, ricollega il server.
chrome.alarms.create("parla-keepalive", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "parla-keepalive") connectWS(); });

// Il traffico WebSocket (Chrome >= 116) mantiene vivo il worker; il ping lo garantisce.
setInterval(() => wsSend({ type: "ping" }), 20000);

connectWS();
