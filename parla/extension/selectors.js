// ============================================================================
//  SELETTORI DOM DI LUMO — l'unico file da toccare se Proton cambia l'interfaccia
// ============================================================================
// Ogni voce è una lista di selettori CSS provati in ordine. Il bridge funziona
// anche con liste vuote per "assistantMessage" (usa un'euristica automatica),
// ma impostare selettori precisi lo rende più affidabile.
// Vedi README → "Calibrazione selettori" per trovarli con i DevTools (F12).

window.PARLA_SELECTORS = {
  // Casella di testo dove si scrive il messaggio
  composer: [
    'textarea.composer',                                         // Lumo (verificato dic. 2026)
    '.lumo-input-container textarea:not([aria-hidden="true"])',
    '[data-testid*="composer" i] [contenteditable="true"]',
    '.ProseMirror[contenteditable="true"]',
    'div[contenteditable="true"][role="textbox"]',
    'div[contenteditable="true"]',
    'textarea',
  ],

  // Pulsante di invio (cercato vicino alla casella di testo)
  sendButton: [
    'button[class*="composer-subm"]',                            // Lumo: compare dopo aver scritto
    'button[data-testid*="send" i]',
    'button[aria-label*="send" i]',
    'button[aria-label*="invia" i]',
    'button[title*="send" i]',
    'button[title*="invia" i]',
    'button[type="submit"]',
  ],

  // Pulsante "Stop" visibile mentre Lumo genera la risposta
  stopButton: [
    'button[class*="composer-stop"]',
    'button[data-testid*="stop" i]',
    'button[aria-label*="stop" i]',
    'button[aria-label*="interrompi" i]',
    'button[aria-label*="ferma" i]',
    'button[title*="stop" i]',
  ],

  // (Opzionale) contenitore di UN messaggio dell'assistente.
  // Esempio: ['[data-testid="assistant-message"]', '.message--assistant']
  assistantMessage: [],

  // Testo segnaposto della casella vuota (se Lumo lo inserisce come testo vero)
  placeholderTexts: [
    "Chiedi qualsiasi cosa",
    "Ask anything",
  ],

  // Etichette dell'interfaccia da non leggere mai (confronto senza maiuscole,
  // su elementi brevi che contengono una di queste frasi)
  ignoreTexts: [
    "conversazione crittografata",
    "encrypted conversation",
    "crittografata end-to-end",
    "end-to-end encrypted",
  ],

  // Elementi da NON leggere dentro una risposta (pulsanti, icone, azioni...)
  ignoreInsideMessage: [
    'button', 'svg', 'img', 'style', 'script', 'noscript',
    '[aria-hidden="true"]', '.sr-only', '.visually-hidden',
    '[role="toolbar"]', '[data-testid*="action" i]', '[data-testid*="feedback" i]',
  ],
};
