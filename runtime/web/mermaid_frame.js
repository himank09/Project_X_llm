(function () {
  "use strict";

  var initialized = false;

  function ensureInit() {
    if (initialized) return true;
    if (typeof window.mermaid === "undefined" || !window.mermaid) {
      return false;
    }
    try {
      window.mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        theme: "default",
        htmlLabels: false,
        flowchart: { htmlLabels: false },
        suppressErrorRendering: true,
      });
      initialized = true;
      return true;
    } catch (_) {
      return false;
    }
  }

  function cleanupTemp(renderId) {
    var stray = document.getElementById("d" + renderId);
    if (stray && stray.parentNode) {
      stray.parentNode.removeChild(stray);
    }
    var exact = document.getElementById(renderId);
    if (exact && exact.parentNode) {
      exact.parentNode.removeChild(exact);
    }
  }

  window.addEventListener("message", function (ev) {
    if (ev.source !== window.parent) {
      return;
    }
    var msg = ev.data;
    if (!msg || msg.type !== "render" || typeof msg.id !== "number" || typeof msg.code !== "string") {
      return;
    }
    var reqId = msg.id;
    var renderId = "vyom-mmd-" + String(reqId);
    if (!ensureInit()) {
      window.parent.postMessage({ type: "render-result", id: reqId, ok: false }, "*");
      return;
    }

    Promise.resolve()
      .then(function () {
        return window.mermaid.render(renderId, msg.code);
      })
      .then(function (result) {
        cleanupTemp(renderId);
        if (result && typeof result.svg === "string" && result.svg.trim().length > 0) {
          window.parent.postMessage(
            { type: "render-result", id: reqId, ok: true, svg: result.svg },
            "*"
          );
        } else {
          window.parent.postMessage({ type: "render-result", id: reqId, ok: false }, "*");
        }
      })
      .catch(function () {
        cleanupTemp(renderId);
        window.parent.postMessage({ type: "render-result", id: reqId, ok: false }, "*");
      });
  });

  ensureInit();
  if (window.parent && window.parent !== window) {
    window.parent.postMessage({ type: "mermaid-ready" }, "*");
  }
})();
