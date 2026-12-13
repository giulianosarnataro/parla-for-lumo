// Content script iniettato in https://lumo.proton.me/*
//  1. riceve dal server (via service worker) il testo trascritto e lo invia a Lumo
//  2. osserva il DOM con un MutationObserver, estrae la risposta man mano che
//     arriva in streaming e manda al server le frasi complete e stabili.

(() => {
  "use strict";
  if (window.__parlaLoaded) return;
  window.__parlaLoaded = true;

  const S = window.PARLA_SELECTORS || {};
  const TAG = "[Parla]";
  let debug = false;
  const log = (...a) => { if (debug) console.log(TAG, ...a); };
  // Attese "affidabili": nelle schede in background Chrome rallenta setTimeout
  // (fino a una volta al minuto), quindi chiediamo il risveglio al service worker.
  const timers = new Map();
  let timerSeq = 0;
  function sleep(ms) {
    return new Promise((resolve) => {
      if (!port) { setTimeout(resolve, ms); return; }
      const id = ++timerSeq;
      timers.set(id, resolve);
      post({ type: "timer", id, ms });
      setTimeout(() => { if (timers.delete(id)) resolve(); }, ms + 3000); // rete di sicurezza
    });
  }

  // ======================================================== porta verso il worker
  let port = null;
  function connect() {
    if (!chrome.runtime?.id) return; // estensione ricaricata: questo script è orfano
    try { port = chrome.runtime.connect({ name: "parla" }); } catch { return; }
    port.onMessage.addListener(onMessage);
    port.onDisconnect.addListener(() => { port = null; setTimeout(connect, 1000); });
  }
  function post(msg) { try { port?.postMessage(msg); } catch { /* worker in riavvio */ } }
  setInterval(() => post({ type: "keepalive" }), 20000);
  window.addEventListener("focus", () => post({ type: "focus" }));
  document.addEventListener("visibilitychange", () => { if (!document.hidden) post({ type: "focus" }); });

  // ================================================================ utilità DOM
  // visibile davvero: esclude le copie nascoste che alcuni editor usano per misurare
  // il testo (Lumo ha una seconda <textarea> invisibile, aria-hidden, sempre con una "x")
  const isVisible = (el) => {
    if (!el || !el.isConnected) return false;
    if (!(el.offsetWidth > 0 || el.offsetHeight > 0 || el.getClientRects().length > 0)) return false;
    if (el.closest?.('[aria-hidden="true"]')) return false;
    const cs = getComputedStyle(el);
    return cs.visibility !== "hidden" && cs.display !== "none";
  };
  const qsa = (sel, root = document) => { try { return [...root.querySelectorAll(sel)]; } catch { return []; } };
  function findVisible(selectors, root = document) {
    for (const sel of selectors || []) {
      const els = qsa(sel, root).filter(isVisible);
      if (els.length) return els[els.length - 1];
    }
    return null;
  }
  function findNear(selectors, anchor, maxDepth = 7) {
    for (let el = anchor, i = 0; el && i < maxDepth; i++, el = el.parentElement) {
      const f = findVisible(selectors, el);
      if (f) return f;
    }
    return null;
  }
  const findComposer = () => findVisible(S.composer);
  const findStopButton = () => findVisible(S.stopButton);
  const isGenerating = () => !!findStopButton();
  const isDisabled = (b) => b.disabled || b.getAttribute("aria-disabled") === "true";
  const norm = (s) => (s || "").toLowerCase().replace(/\s+/g, " ").trim();
  // Testo REALE della casella, senza il segnaposto ("Chiedi qualsiasi cosa..."),
  // che alcuni editor inseriscono come testo vero e non solo come stile
  const PLACEHOLDER_SEL = "[data-placeholder], [aria-placeholder], [placeholder]";
  function placeholdersOf(c) {
    const out = new Set();
    for (const el of [c, ...qsa(PLACEHOLDER_SEL, c)]) {
      for (const a of ["data-placeholder", "aria-placeholder", "placeholder"]) {
        const v = el.getAttribute?.(a);
        if (v) out.add(norm(v));
      }
    }
    for (const p of S.placeholderTexts || []) out.add(norm(p));
    return out;
  }
  function composerText(c) {
    if (c.value !== undefined) return c.value || "";
    // gli editor marcano spesso il paragrafo vuoto (TipTap/ProseMirror: "is-empty")
    if (c.querySelector(".is-editor-empty, p.is-empty:only-child")) return "";
    const txt = c.innerText || "";
    const n = norm(txt).replace(/[.…]+$/, "");
    if (!n) return "";
    for (const p of placeholdersOf(c)) if (p && n === p.replace(/[.…]+$/, "")) return "";
    return txt;
  }
  const composerHas = (c, text) => norm(composerText(c)).includes(norm(text).slice(0, 20));

  // Conteggio di lettere/cifre: misura "quanto testo è già stato letto" in modo
  // robusto ai cambi di spazi/markup durante il rendering del Markdown.
  const ALNUM = /[\p{L}\p{N}]/u;
  function countAlnum(s) { let n = 0; for (const ch of s) if (ALNUM.test(ch)) n++; return n; }
  function indexAfterAlnum(s, n) {
    if (n <= 0) return 0;
    let c = 0, i = 0;
    for (const ch of s) { i += ch.length; if (ALNUM.test(ch) && ++c >= n) return i; }
    return s.length;
  }

  function scrollContainer(el) {
    for (let e = el?.parentElement; e && e !== document.body; e = e.parentElement) {
      const oy = getComputedStyle(e).overflowY;
      if ((oy === "auto" || oy === "scroll") && e.scrollHeight > e.clientHeight + 4) return e;
    }
    return document.querySelector("main, [role='main']") || document.body;
  }

  function cssPath(el) { // per la calibrazione: percorso leggibile da copiare in selectors.js
    const parts = [];
    for (let e = el; e && e.nodeType === 1 && parts.length < 5; e = e.parentElement) {
      let p = e.tagName.toLowerCase();
      if (e.id) { p += `#${e.id}`; parts.unshift(p); break; }
      const tid = e.getAttribute("data-testid");
      if (tid) p += `[data-testid="${tid}"]`;
      else if (e.classList.length) p += "." + [...e.classList].slice(0, 2).join(".");
      parts.unshift(p);
    }
    return parts.join(" > ");
  }

  const marked = new Set();
  function mark(el, color, label) {
    if (!debug || !el) return;
    el.style.outline = `2px dashed ${color}`;
    el.style.outlineOffset = "2px";
    marked.add(el);
    console.log(TAG, `${label}:`, cssPath(el), el);
  }
  function clearMarks() { for (const el of marked) el.style.outline = ""; marked.clear(); }

  // ================================================ estrazione del testo leggibile
  const BLOCK = new Set(["P", "DIV", "LI", "H1", "H2", "H3", "H4", "H5", "H6", "TR", "BLOCKQUOTE",
    "SECTION", "ARTICLE", "UL", "OL", "TABLE", "HEADER", "FOOTER", "DD", "DT", "FIGCAPTION"]);
  const IGNORE = (S.ignoreInsideMessage || []).join(",");
  const IGNORE_TEXTS = (S.ignoreTexts || []).map((t) => t.toLowerCase());
  const isUiLabel = (txt) => {
    if (!IGNORE_TEXTS.length || txt.length > 80) return false;
    const n = norm(txt);
    return !!n && IGNORE_TEXTS.some((t) => n.includes(t));
  };

  function extractText(root) {
    let out = "";
    const walk = (node) => {
      if (node.nodeType === 3) { if (!isUiLabel(node.nodeValue)) out += node.nodeValue; return; }
      if (node.nodeType !== 1) return;
      const el = node;
      if (IGNORE && el.matches(IGNORE)) return;
      if (el.hidden) return;
      if (el !== root && (el.textContent || "").length <= 80 && isUiLabel(el.textContent)) return;
      if (el.offsetParent === null && el !== root && getComputedStyle(el).display === "none") return;
      const tag = el.tagName;
      if (tag === "PRE") { out += "\n[[CODE_BLOCK]]\n"; return; }   // il codice non si legge
      if (tag === "BR") { out += "\n"; return; }
      if (tag === "TD" || tag === "TH") out += " ";
      const block = BLOCK.has(tag);
      if (block) out += "\n";
      for (const c of el.childNodes) walk(c);
      if (block) out += "\n";
    };
    walk(root);
    return out.replace(/[ \t ]+/g, " ").replace(/ *\n[\s]*/g, "\n").trim();
  }

  function snapshotDom() {
    const ws = new WeakSet(document.body.querySelectorAll("*"));
    ws.add(document.body);
    return ws;
  }

  // =========================================================== tracker risposta
  class ResponseTracker {
    constructor(id, prompt, composer, snapshot = null) {
      this.id = id;
      this.promptHead = norm(prompt).slice(0, 24);
      this.composer = composer;
      this.userEl = null;
      this.area = null;
      // tutti gli elementi già presenti al momento dell'invio: la risposta sarà
      // per forza in un sotto-albero NUOVO della pagina
      this.before = snapshot || snapshotDom();
      this.candidates = new Set();
      this.root = null;
      this.spoken = 0;            // caratteri alfanumerici già inviati al TTS
      this.prevRest = "";
      this.lastText = "";
      this.lastChange = Date.now();
      this.start = Date.now();
      this.lastUserSearch = 0;
      this.sawStop = false;
      this.sawContent = false;
      this.doneSent = false;
      this.stopped = false;
      this.preexisting = new Set((S.assistantMessage || []).flatMap((s) => qsa(s)));
      this.observer = new MutationObserver((muts) => this.onMutations(muts));
      this.observer.observe(document.body, { childList: true, subtree: true, characterData: true });
      this.run();
    }

    async run() {
      while (!this.stopped) {
        await sleep(120);
        if (!this.stopped) this.tick();
      }
    }

    stop() {
      this.stopped = true;
      this.observer.disconnect();
      clearMarks();
    }

    inComposer(el) {
      const c = this.composer?.isConnected ? this.composer : (this.composer = findComposer());
      return !!c && (c === el || c.contains(el));
    }

    // Il messaggio dell'utente appena inviato: ultimo nodo di testo visibile
    // (preferibilmente dentro <main>) che contiene l'inizio del prompt.
    locateUser() {
      if (!this.promptHead) return null;
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      let best = null, bestInMain = null, n;
      while ((n = walker.nextNode())) {
        if (n.nodeValue.length < 3 || !norm(n.nodeValue).includes(this.promptHead)) continue;
        const el = n.parentElement;
        if (!el || this.inComposer(el) || !isVisible(el)) continue;
        best = el;
        if (el.closest("main, [role='main']")) bestInMain = el;
      }
      return bestInMain || best;
    }

    isNew(el) { return !this.before.has(el); }
    hasPrompt(el) { return !!this.promptHead && norm(el.textContent).includes(this.promptHead); }
    outsideChat(el) {
      // barra laterale, intestazioni, finestre di dialogo: mai lette
      return !!el.closest("nav, aside, header, [role='navigation'], [role='complementary'], [role='dialog'], [role='menu'], [role='tooltip']");
    }

    candidateRoot(node) {
      let el = node.nodeType === 1 ? node : node.parentElement;
      if (!el || !el.isConnected || this.inComposer(el) || this.outsideChat(el)) return null;

      // 1) selettori espliciti, se configurati in selectors.js
      if (S.assistantMessage?.length) {
        for (const sel of S.assistantMessage) {
          let m = null;
          try { m = el.closest(sel); } catch { /* selettore non valido */ }
          if (m && !this.preexisting.has(m)) return m;
        }
        return null;
      }

      // 2) sotto-albero nuovo: risali finché il genitore è anch'esso nuovo e
      //    non contiene il tuo messaggio. Funziona dal primo istante, senza
      //    dover riconoscere il messaggio dell'utente.
      if (this.isNew(el)) {
        while (el.parentElement && this.isNew(el.parentElement) && !this.hasPrompt(el.parentElement)) {
          el = el.parentElement;
        }
        const c = this.composer;
        if (this.hasPrompt(el) || (c && el.contains(c))) return null;
        return el;
      }

      // 3) testo aggiunto dentro un elemento già esistente: serve il messaggio utente come riferimento
      if (this.userEl?.isConnected && this.area?.contains(el)) {
        const pos = this.userEl.compareDocumentPosition(el);
        if (!(pos & Node.DOCUMENT_POSITION_FOLLOWING) || (pos & Node.DOCUMENT_POSITION_CONTAINED_BY)) return null;
        while (el.parentElement && el.parentElement !== this.area && !el.parentElement.contains(this.userEl)) {
          el = el.parentElement;
        }
        return el.contains(this.userEl) ? null : el;
      }
      return null;
    }

    onMutations(muts) {
      if (this.stopped) return;
      for (const m of muts) {
        const r = this.candidateRoot(m.target);
        if (r) this.candidates.add(r);
        if (m.type === "childList") {
          for (const added of m.addedNodes) {
            const r2 = this.candidateRoot(added);
            if (r2) this.candidates.add(r2);
          }
        }
      }
    }

    // la risposta è il candidato connesso con più testo (cresce durante lo streaming)
    pickRoot() {
      let best = null, bestLen = -1;
      for (const c of this.candidates) {
        if (!c.isConnected) { this.candidates.delete(c); continue; }
        const len = countAlnum(extractText(c));
        if (len > bestLen) { best = c; bestLen = len; }
      }
      if (best && best !== this.root) {
        if (this.root && this.spoken > 0) log("radice cambiata durante la lettura");
        if (this.root) this.spoken = 0;
        this.root = best;
        this.prevRest = "";
        mark(best, "#ff3da5", "Risposta rilevata");
      }
      return this.root;
    }

    tick() {
      if (this.stopped) return;
      const now = Date.now();

      if (!this.userEl && !S.assistantMessage?.length && now - this.lastUserSearch > 500) {
        this.lastUserSearch = now;   // ricerca opportunistica, non blocca la lettura
        const u = this.locateUser();
        if (u) {
          this.userEl = u;
          this.area = scrollContainer(u);
          mark(u, "#2f9bff", "Messaggio utente");
        }
      }

      const generating = isGenerating();
      if (generating) this.sawStop = true;

      const root = this.pickRoot();
      if (!root) {
        if (now - this.start > 90000) { post({ type: "no_response", id: this.id }); this.stop(); }
        return;
      }

      const text = extractText(root);
      if (text !== this.lastText) { this.lastText = text; this.lastChange = now; }
      if (countAlnum(text) > 0) this.sawContent = true;
      const quiet = now - this.lastChange;
      const finished = (this.sawContent && !generating && quiet > (this.sawStop ? 250 : 2000))
        || now - this.start > 300000;

      // la punteggiatura che chiude la frase già letta appartiene al chunk precedente
      const rest = text.slice(indexAfterAlnum(text, this.spoken)).replace(/^[\s.,!?:;…"»”’')\]]+/u, "");
      let cut = 0;
      if (finished) {
        cut = rest.length;
      } else {
        // confini di frase: punteggiatura forte seguita da spazio, oppure a capo.
        // Si emette solo fino al confine più lontano già presente al tick
        // precedente (testo "stabilizzato").
        const re = /[.!?:;]+["»”’')\]]*(?=\s)|\n/g;
        let m;
        while ((m = re.exec(rest))) {
          const b = m.index + m[0].length;
          if (this.prevRest.startsWith(rest.slice(0, b))) cut = b; else break;
        }
        // frase lunghissima senza punto: per non far aspettare, leggi fino all'ultima virgola
        if (!cut && rest.length > 220) {
          const comma = rest.lastIndexOf(", ", 200);
          if (comma > 60 && this.prevRest.startsWith(rest.slice(0, comma + 1))) cut = comma + 1;
        }
      }

      if (cut > 0) {
        const chunk = rest.slice(0, cut).trim();
        if (countAlnum(chunk) > 0) post({ type: "assistant_chunk", id: this.id, text: chunk });
        this.spoken += countAlnum(rest.slice(0, cut));
        this.prevRest = rest.slice(cut);
      } else {
        this.prevRest = rest;
      }

      if (finished && !this.doneSent) {
        this.doneSent = true;
        post({ type: "assistant_done", id: this.id });
        log("risposta completata");
      }
      // dopo la fine resta in ascolto ancora un po': se Lumo riprende (es. dopo
      // una ricerca web) il testo nuovo verrà letto comunque
      if (this.doneSent && quiet > (this.sawStop ? 4000 : 15000)) this.stop();
    }
  }

  // ================================================================ invio prompt
  async function insertText(el, text) {
    el.focus();
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") el.select();
    else {
      const range = document.createRange();
      range.selectNodeContents(el);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
    }
    // execCommand genera beforeinput/input "veri": funziona con React, ProseMirror, Lexical...
    let ok = false;
    try { ok = document.execCommand("insertText", false, text); } catch { ok = false; }
    await sleep(30);
    if (ok && composerHas(el, text)) return;

    // ripiego 1: evento paste sintetico
    const dt = new DataTransfer();
    dt.setData("text/plain", text);
    el.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
    await sleep(30);
    if (composerHas(el, text)) return;

    // ripiego 2: textarea controllata da React
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
      el.value = text;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }
  }

  function pressEnter(el) {
    const o = { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true };
    el.focus();
    el.dispatchEvent(new KeyboardEvent("keydown", o));
    el.dispatchEvent(new KeyboardEvent("keypress", o));
    el.dispatchEvent(new KeyboardEvent("keyup", o));
  }

  async function waitCleared(text, tries) {
    for (let i = 0; i < tries * 2; i++) {      // controllo ogni 50 ms
      await sleep(50);
      const c = findComposer();
      if (!c || !composerHas(c, text)) return true;
    }
    return false;
  }

  // Contenitore della casella di testo con la sua barra (pulsanti +, strumenti, invio...)
  function composerBox(composer) {
    const lumoBox = composer.closest?.(".lumo-input-container");
    if (lumoBox) return lumoBox;
    let el = composer;
    for (let i = 0; i < 8 && el.parentElement; i++) {
      el = el.parentElement;
      if (qsa("button, [role='button']", el).filter(isVisible).length >= 2) return el;
    }
    return composer.parentElement || document.body;
  }
  const buttonsIn = (box) => qsa("button, [role='button']", box).filter(isVisible);
  const NOT_SEND = /micro|mic\b|voice|voce|dett|dictat|attach|allega|aggiungi|add|strument|tool|model|lumo \d|upload|file|plus/i;
  const label = (b) => `${b.getAttribute("aria-label") || ""} ${b.getAttribute("title") || ""} ${b.textContent || ""}`.trim();

  // pulsanti che NON sono l'invio: menu (+, allegati, strumenti), microfono, modello
  const isNotSend = (b) =>
    b.hasAttribute("aria-haspopup") || b.hasAttribute("aria-expanded") ||
    NOT_SEND.test(label(b)) || /^[+＋]$/.test((b.textContent || "").trim());
  // identità "visiva" di un pulsante: sopravvive al ridisegno della barra da parte di Lumo
  const buttonKey = (b) => `${label(b)}|${(b.querySelector("svg")?.innerHTML || "").slice(0, 120)}`;

  let sendWith = null;   // metodo che ha funzionato l'ultima volta: si riprova per primo

  async function submit(composer, text, before) {
    const box = composerBox(composer);
    const tries = [["tasto Invio", null]];   // 1) Invio: non può mai premere il pulsante sbagliato

    // 2) selettori di selectors.js
    const bySel = findNear(S.sendButton, composer);
    if (bySel && !isDisabled(bySel) && !isNotSend(bySel)) tries.push(["selettore sendButton", bySel]);
    // 3) pulsante davvero nuovo (o appena abilitato) dopo aver scritto il testo
    const changed = buttonsIn(box).filter((b) => !isDisabled(b) && !isNotSend(b) && b !== bySel &&
      ((!before.nodes.has(b) && !before.keys.has(buttonKey(b))) || before.nodes.get(b) === true));
    if (changed.length === 1) tries.push(["pulsante comparso dopo la scrittura", changed[0]]);
    if (sendWith && sendWith !== "tasto Invio") {
      const i = tries.findIndex(([how]) => how === sendWith);
      if (i > 0) tries.unshift(...tries.splice(i, 1));   // niente attesa per un Invio che non funziona
    }

    for (const [how, btn] of tries) {
      const c = findComposer() || composer;
      if (btn) { mark(btn, "#2fd17a", "Pulsante invio"); btn.click(); }
      else pressEnter(c);
      if (await waitCleared(text, 12)) {
        sendWith = how;
        console.info(TAG, `messaggio inviato con: ${how}`, btn ? cssPath(btn) : "");
        return true;
      }
      console.info(TAG, `tentativo fallito: ${how}`, btn ? cssPath(btn) : "");
    }
    return false;
  }

  let tracker = null;

  async function handleSendPrompt({ id, text, stop_current, submit: autoSubmit = true }) {
    voiceSending = true;
    try {
      if (tracker) { tracker.stop(); tracker = null; }
      if (isGenerating()) {
        if (stop_current) findStopButton()?.click();
        const deadline = Date.now() + (stop_current ? 5000 : 120000);
        while (isGenerating() && Date.now() < deadline) await sleep(200);
      }
      let composer = null;
      for (let i = 0; i < 100 && !composer; i++) {   // fino a 20 s: la scheda può essere appena stata aperta
        composer = findComposer();
        if (!composer) await sleep(200);
      }
      if (!composer) throw new Error("casella di testo di Lumo non trovata (controlla selectors.js)");
      mark(composer, "#ffb020", "Casella di testo");
      const btns = buttonsIn(composerBox(composer));
      const before = { nodes: new Map(btns.map((b) => [b, isDisabled(b)])), keys: new Set(btns.map(buttonKey)) };
      await insertText(composer, text);
      await sleep(40);
      if (!composerHas(composer, text)) throw new Error("impossibile scrivere nella casella di testo");
      if (!autoSubmit) {
        // "conferma prima dell'invio": il testo resta nella casella; l'invio lo
        // fa l'utente e viene rilevato come messaggio scritto a mano
        composer.focus();
        post({ type: "prompt_staged", id });
        return;
      }
      tracker = new ResponseTracker(id, text, composer); // osserva PRIMA di inviare
      if (await submit(composer, text, before)) {
        post({ type: "prompt_sent", id });
      } else {
        // il tracker resta attivo: se premi Invio a mano, la risposta viene letta lo stesso
        post({ type: "prompt_unsent", id, error: "non trovo il pulsante di invio: premi Invio nella pagina di Lumo" });
      }
    } catch (e) {
      console.warn(TAG, e);
      post({ type: "prompt_error", id, error: String(e?.message || e) });
    } finally {
      setTimeout(() => { voiceSending = false; }, 400);
    }
  }


  // ================================================ pulsante nella pagina di Lumo
  // Shadow DOM: gli stili di Lumo non toccano i nostri e viceversa.
  const STATE_INFO = {
    // colori dei segnali e del viola di Lumo
    offline:      ["#707070", "Server vocale non attivo (si avvia con il browser, oppure python run.py)"],
    loading:      ["#ff9900", "Caricamento modelli…"],
    error:        ["#f5385a", "Errore: apri le impostazioni per i dettagli"],
    paused:       ["#949494", "Ascolto in pausa: clicca per avviare"],
    listening:    ["#1ea885", "In ascolto: clicca per mettere in pausa"],
    hearing:      ["#3fd6ab", "Ti sento…"],
    transcribing: ["#ff9900", "Trascrizione…"],
    waiting:      ["#239ece", "In attesa di Lumo…"],
    speaking:     ["#8a6cff", "Lumo sta parlando"],
  };
  const ui = { host: null, root: null, listening: false, state: "offline", connected: false };

  function mountUI() {
    // dopo un aggiornamento dell'estensione resta il pulsante della versione
    // precedente, collegato a un contesto non più valido: lo sostituiamo
    document.getElementById("parla-host")?.remove();
    // elemento con un nome proprio: le regole CSS di Lumo su div/span non lo toccano
    const host = document.createElement("parla-ui");
    host.id = "parla-host";
    const force = {
      position: "fixed", right: "20px", bottom: "20px", left: "auto", top: "auto", inset: "auto 20px 20px auto",
      "z-index": "2147483646", display: "block", visibility: "visible", opacity: "1",
      margin: "0", padding: "0", border: "0", background: "transparent", overflow: "visible",
      width: "auto", height: "auto", transform: "none", filter: "none", "pointer-events": "auto",
    };
    for (const [k, v] of Object.entries(force)) host.style.setProperty(k, v, "important");
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host { all: initial; }
        .bar { display:flex; gap:4px; padding:4px; border-radius:9999px; background:#191919f2;
               border:1px solid #3f3f3f; box-shadow:0 8px 24px #0009; backdrop-filter: blur(8px); }
        button { all: unset; cursor:pointer; width:40px; height:40px; border-radius:50%;
                 display:grid; place-items:center; color:#f6f6f6; position:relative; }
        button:hover { background:#292929; }
        button:focus-visible { outline:2px solid #7c6df9; outline-offset:2px; }
        .mic { background: color-mix(in srgb, var(--c) 22%, transparent); color: var(--c); }
        .mic.on::after { content:""; position:absolute; inset:-3px; border-radius:50%;
                         border:2px solid var(--c); opacity:.55; animation: ring 1.6s ease-out infinite; }
        @keyframes ring { from { transform:scale(.85); opacity:.7 } to { transform:scale(1.25); opacity:0 } }
        @media (prefers-reduced-motion: reduce) { .mic.on::after { animation:none } }
        svg { width:20px; height:20px; }
        .pop { position:absolute; right:0; bottom:58px; width:380px; height:min(680px, calc(100vh - 100px));
               border-radius:28px; overflow:hidden; border:1px solid #3f3f3f; box-shadow:0 12px 40px #000a;
               background:#141414; }
        .pop[hidden] { display:none; }
        iframe { border:0; width:100%; height:100%; display:block; }
      </style>
      <div class="pop" hidden></div>
      <div class="bar">
        <button class="mic" aria-label="Avvia o metti in pausa l'ascolto">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5"/></svg>
        </button>
        <button class="gear" aria-label="Impostazioni della voce" title="Impostazioni della voce">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/></svg>
        </button>
      </div>`;
    (document.body || document.documentElement).appendChild(host);
    // "top layer": sopra qualunque contenuto della pagina, indipendentemente da z-index e overflow
    if (typeof host.showPopover === "function") {
      try { host.setAttribute("popover", "manual"); host.showPopover(); } catch { /* non supportato */ }
    }
    ui.host = host;
    ui.root = root;

    root.querySelector(".mic").addEventListener("click", () => {
      if (!ui.connected) { togglePanel(true); return; }
      post({ type: "ui_cmd", cmd: "set_listening", value: !ui.listening });
    });
    root.querySelector(".gear").addEventListener("click", () => togglePanel());
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") togglePanel(false); });
    renderUI();
  }

  function togglePanel(force) {
    const pop = ui.root.querySelector(".pop");
    const open = force ?? pop.hidden;
    if (open && !pop.firstChild) {
      // l'iframe viene creato solo alla prima apertura (pagina dell'estensione,
      // non soggetta alla CSP di Lumo)
      const f = document.createElement("iframe");
      f.src = chrome.runtime.getURL("panel/index.html");
      f.title = "Impostazioni Parla";
      f.allow = "autoplay";
      pop.appendChild(f);
    }
    pop.hidden = !open;
  }

  function renderUI() {
    if (!ui.root) return;
    const key = ui.connected ? ui.state : "offline";
    const [color, tip] = STATE_INFO[key] || STATE_INFO.paused;
    const mic = ui.root.querySelector(".mic");
    mic.style.setProperty("--c", color);
    mic.title = tip;
    mic.classList.toggle("on", ui.connected && ui.listening);
  }

  // ============================================== messaggi scritti a mano in Lumo
  // Non dipende da come invii (Invio, pulsante, scorciatoie): l'estensione
  // osserva la casella di testo. Quando il testo sparisce E compare nella
  // conversazione come nuovo messaggio, il messaggio è partito e ne leggiamo
  // la risposta. Gli invii fatti a voce sono esclusi (voiceSending).
  let voiceSending = false;
  let draft = { text: "", snap: null, snapAt: 0 };
  let manualSeq = 0;

  function newMessageWith(text, snap, composer) {
    // esiste un elemento NUOVO (non presente prima dell'invio), fuori dalla
    // casella, che contiene l'inizio del testo inviato?
    const head = norm(text).slice(0, 24);
    if (!head) return false;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
    let el;
    while ((el = walker.nextNode())) {
      if (snap.has(el) || (composer && (composer === el || composer.contains(el)))) continue;
      if (el.id === "parla-host") continue;
      if (norm(el.textContent).includes(head)) return true;
    }
    return false;
  }

  async function confirmManualSend(text, snap, composer) {
    const t = new ResponseTracker(`m${Date.now()}-${++manualSeq}`, text, composer, snap);
    for (let i = 0; i < 20; i++) {                 // fino a ~3 s
      if (newMessageWith(text, snap, composer)) {
        if (tracker && tracker !== t) tracker.stop();
        tracker = t;
        console.info(TAG, "messaggio scritto rilevato: leggo la risposta");
        post({ type: "manual_prompt", id: t.id, text });
        return;
      }
      await sleep(150);
    }
    t.stop();
    console.info(TAG, "casella svuotata ma nessun nuovo messaggio nella conversazione: ignorato");
  }

  async function watchComposer() {
    while (chrome.runtime?.id) {
      await sleep(150);
      if (voiceSending) { draft = { text: "", snap: null, snapAt: 0 }; continue; }
      const c = findComposer();
      const txt = c ? composerText(c).trim() : "";
      if (debug && txt !== draft.text) {
        console.log(TAG, c ? `casella: «${txt.slice(0, 60)}»` : "casella di testo non trovata");
      }
      if (txt) {
        // istantanea della pagina "prima dell'invio", aggiornata ogni 1,5 s mentre scrivi
        if (!draft.snap || Date.now() - draft.snapAt > 1500) { draft.snap = snapshotDom(); draft.snapAt = Date.now(); }
        draft.text = txt;
      } else if (draft.text) {
        const { text, snap } = draft;
        draft = { text: "", snap: null, snapAt: 0 };
        confirmManualSend(text, snap, c || findComposer());
      }
    }
  }

  // ======================================================= messaggi dal server
  function onMessage(msg) {
    switch (msg.type) {
      case "timer": {
        const r = timers.get(msg.id);
        if (r) { timers.delete(msg.id); r(); }
        break;
      }
      case "send_prompt":
        handleSendPrompt(msg);
        break;
      case "cancel":
        if (tracker && tracker.id === msg.id) { tracker.stop(); tracker = null; }
        if (msg.stop_generation && isGenerating()) findStopButton()?.click();
        break;
      case "config":
        debug = !!msg.debug;
        if (!debug) clearMarks();
        console.log(TAG, `debug DOM ${debug ? "attivo" : "disattivo"}`);
        break;
      case "bridge_status":
        ui.connected = !!msg.connected;
        if (!ui.connected) ui.state = "offline";
        renderUI();
        log(`server locale ${msg.connected ? "collegato" : "non raggiungibile"}`);
        break;
      case "voice_state":
        ui.connected = true;
        ui.state = msg.state;
        ui.listening = !!msg.listening;
        renderUI();
        break;
    }
  }

  connect();
  mountUI();
  watchComposer();

  // Lumo può ricostruire la pagina dopo il caricamento e rimuovere il pulsante:
  // lo reinseriamo appena sparisce (osservatore + controllo periodico di riserva)
  function ensureUI() {
    if (!chrome.runtime?.id) return;               // estensione ricaricata: script orfano
    if (ui.host?.isConnected && typeof ui.host.showPopover === "function") {
      try { if (!ui.host.matches(":popover-open")) ui.host.showPopover(); } catch { /* ignora */ }
    }
    if (!ui.host || !ui.host.isConnected) {
      const wasOpen = ui.root && !ui.root.querySelector(".pop").hidden;
      mountUI();
      if (wasOpen) togglePanel(true);
    }
  }
  new MutationObserver(ensureUI).observe(document.documentElement, { childList: true });
  if (document.body) new MutationObserver(ensureUI).observe(document.body, { childList: true });
  setInterval(ensureUI, 1000);
  console.log(TAG, "bridge caricato");
})();
