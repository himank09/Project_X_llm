(function () {
  "use strict";

  const MAX_SVG_BYTES = 262144; // 256 KiB
  const MERMAID_TIMEOUT_MS = 5000;

  // Extract token from URL fragment (#t=...) and strip it from the address bar immediately.
  function readAndClearToken() {
    const hash = window.location.hash || "";
    const raw = hash.startsWith("#") ? hash.slice(1) : hash;
    const params = new URLSearchParams(raw);
    const tok = params.get("t") || "";
    if (hash) {
      try {
        window.history.replaceState(
          null,
          "",
          window.location.pathname + window.location.search
        );
      } catch (_) {
        // Ignore history restrictions in unusual contexts.
      }
    }
    return tok;
  }

  const AUTH_TOKEN = readAndClearToken();

  // DOM references
  const chatLog = document.getElementById("chat-log");
  const emptyState = document.getElementById("empty-state");
  const memoryBanner = document.getElementById("memory-banner");
  const errorBanner = document.getElementById("error-banner");
  const errorText = document.getElementById("error-text");
  const composerForm = document.getElementById("composer-form");
  const promptInput = document.getElementById("prompt-input");
  const sendBtn = document.getElementById("send-btn");
  const stopBtn = document.getElementById("stop-btn");
  const newChatBtn = document.getElementById("new-chat-btn");
  const statusLine = document.getElementById("status-line");
  const themeButtons = Array.from(document.querySelectorAll("[data-theme-choice]"));

  // Conversation state
  // Each entry: { role: "user", content: string } |
  //             { role: "assistant", pieces: Array<{type:"text", text:string} | {type:"calc", expr:string, result:string}> }
  let history = [];
  let activeController = null;
  let isGenerating = false;
  let mermaidCounter = 0;
  let currentTheme = "light";

  // Sandboxed opaque-origin iframe state for Mermaid rendering (H1).
  // The main page (holding AUTH_TOKEN) never loads or executes mermaid.min.js.
  let mermaidFrame = null;
  let mermaidFrameReady = false;
  let mermaidQueue = [];
  const mermaidPending = new Map();

  // ---------------------------------------------------------------------------
  // Theme handling (Light, Dark, High contrast)
  // ---------------------------------------------------------------------------
  function detectInitialTheme() {
    if (
      window.matchMedia &&
      (window.matchMedia("(prefers-contrast: more)").matches ||
        window.matchMedia("(forced-colors: active)").matches)
    ) {
      return "high-contrast";
    }
    if (
      window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
    ) {
      return "dark";
    }
    return "light";
  }

  function applyTheme(theme) {
    currentTheme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    for (const btn of themeButtons) {
      const active = btn.getAttribute("data-theme-choice") === theme;
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    }
  }

  for (const btn of themeButtons) {
    btn.addEventListener("click", function () {
      const choice = btn.getAttribute("data-theme-choice");
      if (choice) {
        applyTheme(choice);
      }
    });
  }

  // Accessible click/tap toggle for all ⓘ infobox buttons (delegated)
  document.addEventListener("click", function (ev) {
    const btn = ev.target.closest ? ev.target.closest(".info-btn") : null;
    if (btn) {
      const wrap = btn.closest(".info-wrap");
      if (wrap) {
        const nowOpen = !wrap.classList.contains("open");
        closeAllInfoTips();
        if (nowOpen) {
          wrap.classList.add("open");
          btn.setAttribute("aria-expanded", "true");
        }
      }
      return;
    }
    closeAllInfoTips();
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      closeAllInfoTips();
    }
  });

  function closeAllInfoTips() {
    const openWraps = document.querySelectorAll(".info-wrap.open");
    for (const w of openWraps) {
      w.classList.remove("open");
      const b = w.querySelector(".info-btn");
      if (b) {
        b.setAttribute("aria-expanded", "false");
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Utilities: banners, clipboard, base64 UTF-8, safe SVG <img>
  // ---------------------------------------------------------------------------
  function showError(msg) {
    errorText.textContent = msg;
    errorBanner.classList.remove("hidden");
  }

  function clearError() {
    errorText.textContent = "";
    errorBanner.classList.add("hidden");
  }

  function setMemoryDropped(dropped) {
    if (dropped > 0) {
      memoryBanner.classList.remove("hidden");
    } else {
      memoryBanner.classList.add("hidden");
    }
  }

  function copyText(text, button) {
    const done = function () {
      if (!button) return;
      const orig = button.textContent;
      button.textContent = "Copied";
      window.setTimeout(function () {
        button.textContent = orig;
      }, 1400);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () {
        fallbackCopy(text, done);
      });
    } else {
      fallbackCopy(text, done);
    }
  }

  function fallbackCopy(text, cb) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.className = "sr-only";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      cb();
    } catch (_) {
      // Ignore if clipboard blocked.
    }
    document.body.removeChild(ta);
  }

  function utf8Bytes(str) {
    return new TextEncoder().encode(str);
  }

  function bytesToBase64(bytes) {
    let bin = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      const slice = bytes.subarray(i, Math.min(i + chunk, bytes.length));
      bin += String.fromCharCode.apply(null, slice);
    }
    return window.btoa(bin);
  }

  function ensureSvgXmlns(svgText) {
    const trimmed = svgText.trim();
    const openMatch = /^<svg\b([^>]*)>/i.exec(trimmed);
    if (!openMatch) {
      return null;
    }
    if (!/\bxmlns\s*=/i.test(openMatch[1])) {
      return trimmed.replace(
        /^<svg\b/i,
        '<svg xmlns="http://www.w3.org/2000/svg"'
      );
    }
    return trimmed;
  }

  function makeInfoIcon(ariaLabel, tipText) {
    const wrap = document.createElement("span");
    wrap.className = "info-wrap";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "info-btn";
    btn.setAttribute("aria-label", ariaLabel);
    btn.setAttribute("aria-expanded", "false");
    btn.textContent = "ⓘ";

    const tip = document.createElement("span");
    tip.className = "info-tip";
    tip.setAttribute("role", "tooltip");
    tip.textContent = tipText;

    wrap.appendChild(btn);
    wrap.appendChild(tip);
    return wrap;
  }

  function buildDiagramFallback(card, labelText, sourceCode) {
    while (card.firstChild) {
      card.removeChild(card.firstChild);
    }
    const bar = document.createElement("div");
    bar.className = "card-bar";

    const lbl = document.createElement("span");
    lbl.className = "card-label";
    lbl.textContent = labelText;

    const actions = document.createElement("div");
    actions.className = "card-actions";
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "small-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", function () {
      copyText(sourceCode, copyBtn);
    });
    actions.appendChild(copyBtn);

    bar.appendChild(lbl);
    bar.appendChild(actions);

    const errDiv = document.createElement("div");
    errDiv.className = "diagram-error";
    errDiv.textContent = "Couldn't draw this diagram";

    const pre = document.createElement("pre");
    pre.className = "code-pre";
    const codeEl = document.createElement("code");
    codeEl.textContent = sourceCode;
    pre.appendChild(codeEl);

    card.appendChild(bar);
    card.appendChild(errDiv);
    card.appendChild(pre);
  }

  // Render an SVG string strictly as <img src="data:image/svg+xml;base64,..."> (never inlined).
  function populateSvgImageCard(card, labelText, svgString, sourceCode) {
    const normalized = ensureSvgXmlns(svgString);
    if (!normalized) {
      buildDiagramFallback(card, labelText, sourceCode);
      return;
    }
    const bytes = utf8Bytes(normalized);
    if (bytes.length === 0 || bytes.length > MAX_SVG_BYTES) {
      buildDiagramFallback(card, labelText, sourceCode);
      return;
    }

    const dataUri = "data:image/svg+xml;base64," + bytesToBase64(bytes);

    while (card.firstChild) {
      card.removeChild(card.firstChild);
    }

    const bar = document.createElement("div");
    bar.className = "card-bar";

    const lbl = document.createElement("span");
    lbl.className = "card-label";
    lbl.textContent = labelText;

    const actions = document.createElement("div");
    actions.className = "card-actions";

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = "small-btn";
    toggleBtn.textContent = "Show code";
    toggleBtn.setAttribute("aria-expanded", "false");

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "small-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", function () {
      copyText(sourceCode, copyBtn);
    });

    actions.appendChild(toggleBtn);
    actions.appendChild(copyBtn);
    bar.appendChild(lbl);
    bar.appendChild(actions);

    const body = document.createElement("div");
    body.className = "diagram-body";

    const img = document.createElement("img");
    img.className = "diagram-img";
    img.alt = labelText;
    img.decoding = "async";

    const pre = document.createElement("pre");
    pre.className = "code-pre hidden";
    const codeEl = document.createElement("code");
    codeEl.textContent = sourceCode;
    pre.appendChild(codeEl);

    toggleBtn.addEventListener("click", function () {
      const showing = !pre.classList.contains("hidden");
      if (showing) {
        pre.classList.add("hidden");
        toggleBtn.textContent = "Show code";
        toggleBtn.setAttribute("aria-expanded", "false");
      } else {
        pre.classList.remove("hidden");
        toggleBtn.textContent = "Hide code";
        toggleBtn.setAttribute("aria-expanded", "true");
      }
    });

    img.addEventListener("error", function () {
      buildDiagramFallback(card, labelText, sourceCode);
    });

    img.addEventListener("load", function () {
      if (img.naturalWidth === 0 && img.naturalHeight === 0) {
        buildDiagramFallback(card, labelText, sourceCode);
      }
    });

    img.src = dataUri;
    body.appendChild(img);

    card.appendChild(bar);
    card.appendChild(body);
    card.appendChild(pre);
  }

  function destroyMermaidSandbox() {
    if (mermaidFrame && mermaidFrame.parentNode) {
      mermaidFrame.parentNode.removeChild(mermaidFrame);
    }
    mermaidFrame = null;
    mermaidFrameReady = false;
  }

  function flushMermaidQueue() {
    if (!mermaidFrameReady || !mermaidFrame || !mermaidFrame.contentWindow) {
      return;
    }
    while (mermaidQueue.length > 0) {
      const job = mermaidQueue.shift();
      if (!mermaidPending.has(job.id)) {
        continue;
      }
      try {
        mermaidFrame.contentWindow.postMessage(
          { type: "render", id: job.id, code: job.code },
          "*"
        );
      } catch (_) {
        const entry = mermaidPending.get(job.id);
        if (entry) {
          window.clearTimeout(entry.timer);
          mermaidPending.delete(job.id);
          buildDiagramFallback(entry.card, "Mermaid diagram", entry.code);
        }
      }
    }
  }

  function ensureMermaidSandbox() {
    if (mermaidFrame) {
      return;
    }
    const iframe = document.createElement("iframe");
    iframe.setAttribute("sandbox", "allow-scripts");
    iframe.setAttribute("aria-hidden", "true");
    iframe.setAttribute("tabindex", "-1");
    iframe.className = "mermaid-sandbox";
    iframe.src = "/mermaid-frame.html";
    mermaidFrameReady = false;
    mermaidFrame = iframe;
    document.body.appendChild(iframe);
  }

  window.addEventListener("message", function (ev) {
    // Strictly validate opaque origin ("null") and exact sandbox iframe contentWindow.
    if (!mermaidFrame || ev.source !== mermaidFrame.contentWindow || ev.origin !== "null") {
      return;
    }
    const msg = ev.data;
    if (!msg || typeof msg !== "object") {
      return;
    }
    if (msg.type === "mermaid-ready") {
      mermaidFrameReady = true;
      flushMermaidQueue();
      return;
    }
    if (msg.type === "render-result" && typeof msg.id === "number") {
      const entry = mermaidPending.get(msg.id);
      if (!entry) {
        return;
      }
      window.clearTimeout(entry.timer);
      mermaidPending.delete(msg.id);
      if (msg.ok && typeof msg.svg === "string" && msg.svg.trim().length > 0) {
        populateSvgImageCard(entry.card, "Mermaid diagram", msg.svg, entry.code);
      } else {
        buildDiagramFallback(entry.card, "Mermaid diagram", entry.code);
      }
    }
  });

  function renderMermaidIntoCard(card, mermaidCode) {
    const reqId = ++mermaidCounter;
    ensureMermaidSandbox();

    const timer = window.setTimeout(function () {
      const entry = mermaidPending.get(reqId);
      if (!entry) {
        return;
      }
      mermaidPending.delete(reqId);
      buildDiagramFallback(entry.card, "Mermaid diagram", entry.code);
      // Recycle sandbox iframe if a render timed out so subsequent diagrams recover.
      destroyMermaidSandbox();
    }, MERMAID_TIMEOUT_MS);

    mermaidPending.set(reqId, { card: card, code: mermaidCode, timer: timer });
    mermaidQueue.push({ id: reqId, code: mermaidCode });
    flushMermaidQueue();
  }

  function createCodeBlockNode(lang, code) {
    const normLang = (lang || "").trim().toLowerCase();
    const isPython =
      normLang === "python" || normLang === "py" || normLang === "matplotlib";

    const card = document.createElement("div");
    card.className = "code-card";

    const bar = document.createElement("div");
    bar.className = "card-bar";

    const lbl = document.createElement("span");
    lbl.className = "card-label";
    lbl.textContent = normLang ? normLang : "code";

    if (isPython) {
      lbl.appendChild(
        makeInfoIcon(
          "Why Python code is not run",
          "Vyom doesn't run code. Copy this snippet and run it in Python to see the chart."
        )
      );
    }

    const actions = document.createElement("div");
    actions.className = "card-actions";
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "small-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", function () {
      copyText(code, copyBtn);
    });
    actions.appendChild(copyBtn);

    bar.appendChild(lbl);
    bar.appendChild(actions);

    const pre = document.createElement("pre");
    pre.className = "code-pre";
    const codeEl = document.createElement("code");
    codeEl.textContent = code;
    pre.appendChild(codeEl);

    card.appendChild(bar);
    card.appendChild(pre);
    return card;
  }

  // ---------------------------------------------------------------------------
  // Safe block parser (fences + bare <svg>...</svg> + paragraphs).
  // Every text node uses textContent only; raw HTML string injection is never used.
  // ---------------------------------------------------------------------------
  function splitProseAndBareSvg(text) {
    const parts = [];
    const re = /<svg\b[\s\S]*?<\/svg>/gi;
    let lastIndex = 0;
    let match;
    while ((match = re.exec(text)) !== null) {
      if (match.index > lastIndex) {
        parts.push({ type: "prose", text: text.slice(lastIndex, match.index) });
      }
      parts.push({ type: "svg", code: match[0] });
      lastIndex = re.lastIndex;
    }
    if (lastIndex < text.length) {
      parts.push({ type: "prose", text: text.slice(lastIndex) });
    }
    return parts;
  }

  function parseFormattedSegments(text, isFinal) {
    // Parse fenced code blocks line-by-line so unclosed fences while streaming stay plain code.
    const lines = text.split("\n");
    const blocks = [];
    let proseBuf = [];
    let inFence = false;
    let fenceLang = "";
    let fenceBuf = [];

    const flushProse = function () {
      if (proseBuf.length === 0) return;
      const proseText = proseBuf.join("\n");
      proseBuf = [];
      if (isFinal) {
        const split = splitProseAndBareSvg(proseText);
        for (const item of split) {
          blocks.push(item);
        }
      } else {
        blocks.push({ type: "prose", text: proseText });
      }
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (!inFence) {
        const m = /^```([A-Za-z0-9_+-]*)\s*$/.exec(line.trimEnd());
        if (m) {
          flushProse();
          inFence = true;
          fenceLang = (m[1] || "").toLowerCase();
          fenceBuf = [];
        } else {
          proseBuf.push(line);
        }
      } else {
        if (/^```\s*$/.test(line.trimEnd())) {
          blocks.push({
            type: "fence",
            lang: fenceLang,
            code: fenceBuf.join("\n"),
            closed: true,
          });
          inFence = false;
          fenceLang = "";
          fenceBuf = [];
        } else {
          fenceBuf.push(line);
        }
      }
    }

    if (inFence) {
      blocks.push({
        type: "fence",
        lang: fenceLang,
        code: fenceBuf.join("\n"),
        closed: false,
      });
    } else {
      flushProse();
    }

    return blocks;
  }

  function appendProseParagraphs(container, proseText) {
    const paragraphs = proseText.split(/\n{2,}/);
    for (const para of paragraphs) {
      if (!para) continue;
      const p = document.createElement("p");
      p.className = "msg-p";
      p.textContent = para;
      container.appendChild(p);
    }
  }

  function renderAssistantPieces(bubbleEl, pieces, isFinal) {
    while (bubbleEl.firstChild) {
      bubbleEl.removeChild(bubbleEl.firstChild);
    }

    let hasVisible = false;
    for (const piece of pieces) {
      if (piece.type === "calc") {
        hasVisible = true;
        const chip = document.createElement("div");
        chip.className = "calc-chip";
        chip.textContent = "Calculator: " + piece.expr + " = " + piece.result;
        bubbleEl.appendChild(chip);
        continue;
      }

      if (!piece.text) {
        continue;
      }
      hasVisible = true;
      const blocks = parseFormattedSegments(piece.text, isFinal);
      for (const blk of blocks) {
        if (blk.type === "prose") {
          appendProseParagraphs(bubbleEl, blk.text);
        } else if (blk.type === "svg") {
          const card = document.createElement("div");
          card.className = "diagram-card";
          populateSvgImageCard(card, "SVG diagram", blk.code, blk.code);
          bubbleEl.appendChild(card);
        } else if (blk.type === "fence") {
          if (blk.lang === "svg" && (blk.closed || isFinal)) {
            const card = document.createElement("div");
            card.className = "diagram-card";
            populateSvgImageCard(card, "SVG diagram", blk.code, blk.code);
            bubbleEl.appendChild(card);
          } else if (blk.lang === "mermaid" && (blk.closed || isFinal)) {
            const card = document.createElement("div");
            card.className = "diagram-card";
            const loading = document.createElement("div");
            loading.className = "diagram-body";
            const span = document.createElement("span");
            span.className = "loading-indicator";
            span.textContent = "Drawing diagram...";
            loading.appendChild(span);
            card.appendChild(loading);
            bubbleEl.appendChild(card);
            renderMermaidIntoCard(card, blk.code);
          } else {
            bubbleEl.appendChild(createCodeBlockNode(blk.lang, blk.code));
          }
        }
      }
    }

    if (!hasVisible && !isFinal) {
      const ind = document.createElement("span");
      ind.className = "loading-indicator";
      ind.textContent = "Thinking...";
      bubbleEl.appendChild(ind);
    }
  }

  function piecesToPlainText(pieces) {
    const out = [];
    for (const p of pieces) {
      if (p.type === "calc") {
        out.push("Calculator: " + p.expr + " = " + p.result);
      } else if (p.text) {
        out.push(p.text);
      }
    }
    return out.join("");
  }

  function appendUserMessageDom(text) {
    emptyState.classList.add("hidden");
    const msg = document.createElement("article");
    msg.className = "message message-user";

    const header = document.createElement("div");
    header.className = "message-header";
    const role = document.createElement("span");
    role.className = "message-role";
    role.textContent = "You";
    header.appendChild(role);

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    const p = document.createElement("p");
    p.className = "msg-p";
    p.textContent = text;
    bubble.appendChild(p);

    msg.appendChild(header);
    msg.appendChild(bubble);
    chatLog.appendChild(msg);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function createAssistantMessageDom(pieces) {
    emptyState.classList.add("hidden");
    const msg = document.createElement("article");
    msg.className = "message message-assistant";

    const header = document.createElement("div");
    header.className = "message-header";

    const role = document.createElement("span");
    role.className = "message-role";
    role.textContent = "Vyom";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "small-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", function () {
      copyText(piecesToPlainText(pieces), copyBtn);
    });

    header.appendChild(role);
    header.appendChild(copyBtn);

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    renderAssistantPieces(bubble, pieces, false);

    msg.appendChild(header);
    msg.appendChild(bubble);
    chatLog.appendChild(msg);
    chatLog.scrollTop = chatLog.scrollHeight;
    return bubble;
  }

  // ---------------------------------------------------------------------------
  // Serialize conversation history for POST /api/chat
  // ---------------------------------------------------------------------------
  function buildRequestMessages() {
    const out = [];
    for (const msg of history) {
      if (msg.role === "user") {
        out.push({ role: "user", content: msg.content });
      } else {
        const hasCalc = msg.pieces.some(
          (p) => p.type === "calc" && p.expr && p.expr.trim().length > 0
        );
        if (!hasCalc) {
          const txt = piecesToPlainText(msg.pieces);
          if (txt.trim().length === 0) {
            continue;
          }
          out.push({ role: "assistant", content: txt });
        } else {
          const arr = [];
          for (const p of msg.pieces) {
            if (p.type === "calc") {
              if (p.expr && p.expr.trim().length > 0) {
                arr.push({ calc: p.expr });
              } else {
                arr.push("Calculator: = " + p.result);
              }
            } else if (p.text) {
              arr.push(p.text);
            }
          }
          out.push({ role: "assistant", content: arr });
        }
      }
    }
    return out;
  }

  // ---------------------------------------------------------------------------
  // SSE streaming client
  // ---------------------------------------------------------------------------
  function setGeneratingUI(active) {
    isGenerating = active;
    sendBtn.disabled = active;
    promptInput.disabled = active;
    if (active) {
      stopBtn.classList.remove("hidden");
      statusLine.textContent = "Generating...";
    } else {
      stopBtn.classList.add("hidden");
    }
  }

  function appendPieceText(pieces, chunk) {
    if (!chunk) return;
    if (pieces.length > 0 && pieces[pieces.length - 1].type === "text") {
      pieces[pieces.length - 1].text += chunk;
    } else {
      pieces.push({ type: "text", text: chunk });
    }
  }

  async function sendChat(userText) {
    clearError();
    if (!AUTH_TOKEN) {
      showError(
        "Missing session token. Open the full URL printed by xlm in your terminal."
      );
      return;
    }

    history.push({ role: "user", content: userText });
    appendUserMessageDom(userText);

    const requestPayload = { messages: buildRequestMessages() };
    const assistantPieces = [];
    const bubbleEl = createAssistantMessageDom(assistantPieces);

    const controller = new AbortController();
    activeController = controller;
    setGeneratingUI(true);

    let donePayload = null;
    let streamErrored = false;

    try {
      const resp = await window.fetch("/api/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Vyom-Token": AUTH_TOKEN,
        },
        body: JSON.stringify(requestPayload),
        signal: controller.signal,
      });

      if (!resp.ok) {
        const errBody = await resp.text();
        let msg = "Request failed (" + resp.status + ")";
        try {
          const parsed = JSON.parse(errBody);
          if (parsed && typeof parsed.error === "string") {
            msg = parsed.error;
          }
        } catch (_) {
          if (errBody.trim()) {
            msg = errBody.trim();
          }
        }
        history.pop(); // remove unsent user turn
        bubbleEl.parentNode.remove();
        showError(msg);
        statusLine.textContent = "";
        return;
      }

      if (!resp.body) {
        throw new Error("Streaming response body unavailable.");
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";

      const handleEventBlock = function (block) {
        const lines = block.split(/\r?\n/);
        let evName = "";
        const dataLines = [];
        for (const line of lines) {
          if (line.startsWith("event:")) {
            evName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
          }
        }
        if (!evName || dataLines.length === 0) return;
        let payload;
        try {
          payload = JSON.parse(dataLines.join("\n"));
        } catch (_) {
          return;
        }
        if (evName === "token" && typeof payload.text === "string") {
          appendPieceText(assistantPieces, payload.text);
          renderAssistantPieces(bubbleEl, assistantPieces, false);
          chatLog.scrollTop = chatLog.scrollHeight;
        } else if (evName === "calc") {
          assistantPieces.push({
            type: "calc",
            expr: typeof payload.expr === "string" ? payload.expr : "",
            result: typeof payload.result === "string" ? payload.result : "error",
          });
          renderAssistantPieces(bubbleEl, assistantPieces, false);
          chatLog.scrollTop = chatLog.scrollHeight;
        } else if (evName === "done") {
          donePayload = payload;
          if (typeof payload.dropped_exchanges === "number") {
            setMemoryDropped(payload.dropped_exchanges);
          }
        } else if (evName === "error") {
          streamErrored = true;
          showError(
            typeof payload.message === "string"
              ? payload.message
              : "Generation error"
          );
        }
      };

      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let sepIdx;
        while ((sepIdx = buf.indexOf("\n\n")) !== -1) {
          const block = buf.slice(0, sepIdx);
          buf = buf.slice(sepIdx + 2);
          if (block.trim()) {
            handleEventBlock(block);
          }
        }
      }
      buf += decoder.decode();
      if (buf.trim()) {
        handleEventBlock(buf);
      }

      renderAssistantPieces(bubbleEl, assistantPieces, true);
      chatLog.scrollTop = chatLog.scrollHeight;

      const hasContent = assistantPieces.some(
        (p) =>
          (p.type === "calc" && p.expr.trim().length > 0) ||
          (p.type === "text" && p.text.trim().length > 0)
      );
      if (hasContent && !streamErrored) {
        history.push({ role: "assistant", pieces: assistantPieces });
      } else if (!hasContent) {
        history.pop();
        if (!streamErrored) {
          const p = document.createElement("p");
          p.className = "msg-p";
          p.textContent = "(Empty response)";
          bubbleEl.appendChild(p);
        }
      }

      if (donePayload) {
        const tps =
          typeof donePayload.tokens_per_s === "number"
            ? donePayload.tokens_per_s.toFixed(1)
            : "0.0";
        const ttft =
          typeof donePayload.ms_to_first_token === "number"
            ? Math.round(donePayload.ms_to_first_token)
            : 0;
        statusLine.textContent =
          String(donePayload.generated_tokens || 0) +
          " tokens · " +
          ttft +
          " ms to first token · " +
          tps +
          " tok/s";
      } else {
        statusLine.textContent = "";
      }
    } catch (err) {
      if (err && err.name === "AbortError") {
        renderAssistantPieces(bubbleEl, assistantPieces, true);
        const hasContent = assistantPieces.some(
          (p) =>
            (p.type === "calc" && p.expr.trim().length > 0) ||
            (p.type === "text" && p.text.trim().length > 0)
        );
        if (hasContent) {
          history.push({ role: "assistant", pieces: assistantPieces });
        } else {
          history.pop();
          bubbleEl.parentNode.remove();
        }
        statusLine.textContent = "Stopped";
      } else {
        history.pop();
        renderAssistantPieces(bubbleEl, assistantPieces, true);
        showError("Connection lost while waiting for Vyom.");
        statusLine.textContent = "";
      }
    } finally {
      if (activeController === controller) {
        activeController = null;
      }
      setGeneratingUI(false);
      promptInput.focus();
    }
  }

  // ---------------------------------------------------------------------------
  // Form & control handlers
  // ---------------------------------------------------------------------------
  composerForm.addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (isGenerating) return;
    const text = promptInput.value.trim();
    if (!text) return;
    promptInput.value = "";
    sendChat(text);
  });

  promptInput.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter" && !ev.shiftKey) {
      ev.preventDefault();
      if (!isGenerating && promptInput.value.trim()) {
        composerForm.requestSubmit();
      }
    }
  });

  stopBtn.addEventListener("click", function () {
    if (activeController) {
      activeController.abort();
    }
  });

  newChatBtn.addEventListener("click", function () {
    if (activeController) {
      activeController.abort();
      activeController = null;
    }
    history = [];
    clearError();
    setMemoryDropped(0);
    statusLine.textContent = "";
    const msgs = chatLog.querySelectorAll(".message");
    for (const m of msgs) {
      m.remove();
    }
    emptyState.classList.remove("hidden");
    promptInput.focus();
  });

  // Initialize
  applyTheme(detectInitialTheme());
  if (!AUTH_TOKEN) {
    showError(
      "Missing session token. Open the full URL printed by xlm in your terminal."
    );
  }
})();
