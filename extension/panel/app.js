// Pannello di controllo: parla con il server via WebSocket (/ws/ui).
(() => {
  "use strict";
  if (window.top !== window) document.documentElement.classList.add("embedded");
  else if (location.protocol.endsWith("extension:")) document.documentElement.classList.add("embedded", "popup");
  const $ = (id) => document.getElementById(id);

  const STATES = {
    loading:      ["Caricamento modelli…", "Whisper e la voce vengono caricati in locale"],
    error:        ["Errore", "Controlla il terminale per i dettagli"],
    paused:       ["In pausa", "Premi “Avvia ascolto” per la conversazione a mani libere"],
    listening:    ["In ascolto…", "Parla quando vuoi"],
    hearing:      ["Ti sento…", "Smetti di parlare per inviare"],
    transcribing: ["Trascrizione…", "Whisper sta trascrivendo sul tuo computer"],
    waiting:      ["In attesa di Lumo…", "Messaggio inviato"],
    speaking:     ["Lumo sta parlando…", ""],
  };

  let ws = null;
  let settings = {};
  let listening = false;
  let lastAssistant = null;   // { id, el } per accodare il testo in streaming

  function send(obj) { if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj)); }
  const setSetting = (key, value) => send({ cmd: "set", key, value });

  function connect() {
    // servito dal server (http://127.0.0.1:8765) oppure dall'estensione dentro Lumo
    const url = location.protocol.startsWith("http") ? `ws://${location.host}/ws/ui` : "ws://127.0.0.1:8765/ws/ui";
    ws = new WebSocket(url);
    ws.onmessage = (ev) => handle(JSON.parse(ev.data));
    ws.onclose = () => {
      setState("error");
      $("state-label").textContent = "Server non raggiungibile";
      $("state-hint").textContent = "Avvio automatico in corso (se installato), altrimenti avvia python run.py…";
      setTimeout(connect, 2000);
    };
  }

  // ------------------------------------------------------------- rendering
  function setState(state) {
    $("orb").dataset.state = state;
    let [label, hint] = STATES[state] || [state, ""];
    const deaf = (settings.barge_in_mode ?? "off") === "off";
    const kw = settings.barge_in_mode === "keyword";
    if (state === "speaking") hint = deaf ? "Microfono in pausa: si riattiva quando Lumo ha finito"
      : kw ? "Di' «stop» o «Lumo, …» per interromperlo" : "Parla per interromperlo";
    if (state === "waiting" && deaf) hint = "Microfono in pausa finché Lumo risponde";
    $("state-label").textContent = label;
    $("state-hint").textContent = hint;
    $("btn-listen").disabled = state === "loading" || state === "error";
  }

  function setListening(on) {
    listening = on;
    const b = $("btn-listen");
    b.textContent = on ? "Metti in pausa" : "Avvia ascolto";
    b.classList.toggle("is-on", on);
  }

  function setLumo(status) {
    const pill = $("lumo-pill");
    pill.className = "pill";
    if (status.bridge && status.tabs) { pill.classList.add("pill-on"); pill.textContent = "Lumo: collegato"; }
    else if (status.bridge) { pill.classList.add("pill-on"); pill.textContent = "Lumo: pronto (scheda chiusa)"; pill.title = "Alla prima domanda l'estensione aprirà Lumo in una scheda in background"; }
    else { pill.classList.add("pill-off"); pill.textContent = "Lumo: estensione non collegata"; }
  }

  function fillSelect(sel, items, current, withDefault) {
    sel.innerHTML = "";
    if (withDefault) sel.add(new Option("Predefinito di sistema", ""));
    for (const it of items) sel.add(new Option(it.name ?? it.label, it.index ?? it.id));
    sel.value = current ?? "";
  }

  function applySettings(s) {
    settings = s;
    $("sel-input").value = s.input_device ?? "";
    $("sel-output").value = s.output_device ?? "";
    $("sel-voice").value = s.voice;
    $("rng-rate").value = s.speech_rate;
    $("out-rate").textContent = `${Number(s.speech_rate).toFixed(2)}×`;
    $("rng-sil").value = s.end_silence_ms;
    $("out-sil").textContent = `${(s.end_silence_ms / 1000).toFixed(2).replace(".", ",")} s`;
    $("rng-vad").value = s.vad_threshold;
    $("out-vad").textContent = Number(s.vad_threshold).toFixed(2);
    for (const r of document.querySelectorAll('input[name="barge"]')) r.checked = r.value === s.barge_in_mode;
    $("sel-stt").value = s.stt_profile;
    $("barge-help").textContent = {
      keyword: "Mentre Lumo parla, di' «stop», «basta» o «Lumo, …» per interromperlo o fare una nuova domanda. Rumori e la voce dell'app vengono ignorati.",
      off: "Il microfono si chiude mentre Lumo elabora e parla, così non trascrive rumori o la voce dell'app.",
      headphones: "Puoi interrompere Lumo parlando. Usa le cuffie, altrimenti il microfono sente la voce dell'app.",
      speakers: "Puoi interrompere Lumo parlando, con un filtro anti-eco: devi parlare a voce più alta della lettura.",
    }[s.barge_in_mode] || "";
    $("chk-stop-lumo").checked = !!s.stop_lumo_on_barge_in;
    $("chk-wake").checked = !!s.wake_word_required;
    $("chk-typed").checked = s.read_typed_messages !== false;
    $("chk-confirm").checked = !!s.confirm_before_send;
    $("chk-debug").checked = !!s.debug_dom;
  }

  function addLog(role, text, id, append) {
    const log = $("log");
    if (role === "assistant" && append && lastAssistant && lastAssistant.id === id) {
      lastAssistant.el.textContent += (lastAssistant.el.textContent ? " " : "") + text;
    } else {
      const el = document.createElement("div");
      el.className = `msg msg-${role}`;
      el.textContent = text;
      log.appendChild(el);
      lastAssistant = role === "assistant" ? { id, el } : null;
    }
    while (log.children.length > 60) log.firstChild.remove();
    log.scrollTop = log.scrollHeight;
  }

  let toastTimer = null;
  function toast(message) {
    const t = $("toast");
    t.textContent = message;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.hidden = true), 6000);
  }

  // --------------------------------------------------------------- eventi
  function handle(msg) {
    switch (msg.type) {
      case "snapshot":
        fillSelect($("sel-input"), msg.devices.inputs, msg.settings.input_device, true);
        fillSelect($("sel-output"), msg.devices.outputs, msg.settings.output_device, true);
        fillSelect($("sel-voice"), msg.voices, msg.settings.voice, false);
        fillSelect($("sel-stt"), msg.stt_profiles, msg.settings.stt_profile, false);
        if (!msg.voices.length) toast("Nessuna voce trovata: esegui python scripts/download_models.py");
        applySettings(msg.settings);
        setListening(msg.listening);
        setLumo(msg.lumo);
        setState(msg.state);
        if (msg.error) toast(msg.error);
        break;
      case "state": setState(msg.state); break;
      case "listening": setListening(msg.value); break;
      case "settings": applySettings(msg.settings); break;
      case "lumo": setLumo(msg.status); break;
      case "log": addLog(msg.role, msg.text, msg.id, msg.append); break;
      case "error": toast(msg.message); break;
      case "timing": $("state-hint").textContent = `Trascritto in ${String(msg.stt_s).replace(".", ",")} s`; break;
      case "level": {
        const lvl = Math.min(1, Math.sqrt(msg.rms) * 3.2);
        $("ring").style.setProperty("--lvl", listening ? lvl : 0);
        $("meter-bar").style.width = `${Math.round(lvl * 100)}%`;
        $("meter-bar").style.background = msg.vad >= (settings.vad_threshold ?? 0.5) ? "var(--s-hearing)" : "var(--s-paused)";
        break;
      }
    }
  }

  $("btn-listen").onclick = () => send({ cmd: "set_listening", value: !listening });
  $("btn-stop").onclick = () => send({ cmd: "stop_speaking" });
  $("btn-test").onclick = () => send({ cmd: "test_voice" });

  const deviceValue = (v) => (v === "" ? null : Number(v));
  $("sel-input").onchange = (e) => setSetting("input_device", deviceValue(e.target.value));
  $("sel-output").onchange = (e) => setSetting("output_device", deviceValue(e.target.value));
  $("sel-voice").onchange = (e) => setSetting("voice", e.target.value);
  $("sel-stt").onchange = (e) => { setSetting("stt_profile", e.target.value); toast("Caricamento del modello di riconoscimento…"); };
  $("rng-rate").oninput = (e) => ($("out-rate").textContent = `${Number(e.target.value).toFixed(2)}×`);
  $("rng-rate").onchange = (e) => setSetting("speech_rate", Number(e.target.value));
  $("rng-sil").oninput = (e) => ($("out-sil").textContent = `${(e.target.value / 1000).toFixed(2).replace(".", ",")} s`);
  $("rng-sil").onchange = (e) => setSetting("end_silence_ms", Number(e.target.value));
  $("rng-vad").oninput = (e) => ($("out-vad").textContent = Number(e.target.value).toFixed(2));
  $("rng-vad").onchange = (e) => setSetting("vad_threshold", Number(e.target.value));
  for (const r of document.querySelectorAll('input[name="barge"]')) {
    r.onchange = (e) => setSetting("barge_in_mode", e.target.value);
  }
  $("chk-stop-lumo").onchange = (e) => setSetting("stop_lumo_on_barge_in", e.target.checked);
  $("chk-confirm").onchange = (e) => setSetting("confirm_before_send", e.target.checked);
  $("chk-typed").onchange = (e) => setSetting("read_typed_messages", e.target.checked);
  $("chk-wake").onchange = (e) => setSetting("wake_word_required", e.target.checked);
  $("chk-debug").onchange = (e) => setSetting("debug_dom", e.target.checked);

  $("form-text").onsubmit = (e) => {
    e.preventDefault();
    const text = $("inp-text").value.trim();
    if (text) { send({ cmd: "send_text", text }); $("inp-text").value = ""; }
  };

  // Barra spaziatrice = avvia/pausa (quando non si sta scrivendo)
  document.addEventListener("keydown", (e) => {
    if (e.code === "Space" && !["INPUT", "SELECT", "TEXTAREA", "BUTTON"].includes(document.activeElement.tagName)) {
      e.preventDefault();
      $("btn-listen").click();
    }
  });

  connect();
})();
