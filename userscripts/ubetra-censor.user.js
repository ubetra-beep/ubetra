// ==UserScript==
// @name         UBETRA Smart censor
// @namespace    ubetra.browser-censor
// @version      1.0.1
// @description  Blurs images on every page first, then unblurs only the ones the on-device Smart censor model (or your UBETRA server) classifies as safe.
// @author       ubetra-beep
// @match        *://*/*
// @all-frames   true
// @run-at       document-start
// @require      http://192.168.11.11:18000/assets/vendor/tfjs/tf.min.js
// @require      http://192.168.11.11:18000/assets/vendor/nsfwjs/nsfwjs.min.js
// @resource     ubetraNsfwModelJson http://192.168.11.11:18000/assets/vendor/nsfw-model/model.json
// @resource     ubetraNsfwModelWeights http://192.168.11.11:18000/assets/vendor/nsfw-model/group1-shard1of1
// @connect      *
// @grant        GM_xmlhttpRequest
// @grant        GM_getResourceText
// @grant        GM_getResourceURL
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_deleteValue
// @grant        GM_registerMenuCommand
// @grant        GM_addStyle
// @grant        GM_info
// @updateURL    http://192.168.11.11:18000/userscripts/ubetra-censor.user.js
// @downloadURL  http://192.168.11.11:18000/userscripts/ubetra-censor.user.js
// ==/UserScript==

(function () {
  "use strict";

  const LOG = "[UBETRA censor]";
  const VERSION = "1.0.1";
  const DEFAULT_SERVER = "http://192.168.11.11:18000";
  // Same rule as UBETRA's in-app Smart censor: Porn, Sexy or Hentai above 0.45.
  const DEFAULT_THRESHOLD = 0.45;
  const MIN_SIZE = 48;
  const LOCAL_TIMEOUT_MS = 4000;
  const SERVER_TIMEOUT_MS = 8000;
  const MODEL_LOAD_TIMEOUT_MS = 20000;
  const CONCURRENCY = 2;
  const LRU_MAX = 3000;
  const BLUR_PX = 22;

  const log = (...a) => { try { console.log(LOG, ...a); } catch (_) {} };
  const warn = (...a) => { try { console.warn(LOG, ...a); } catch (_) {} };

  // ---------- settings ----------
  const store = {
    get(k, d) {
      try { if (typeof GM_getValue === "function") return GM_getValue(k, d); } catch (_) {}
      return d;
    },
    set(k, v) {
      try { if (typeof GM_setValue === "function") GM_setValue(k, v); } catch (e) { warn("storage failed", e); }
    },
  };
  const host = location.hostname || location.host || "local";
  const settings = {
    get threshold() {
      const t = Number(store.get("threshold", DEFAULT_THRESHOLD));
      return Number.isFinite(t) && t > 0 && t < 1 ? t : DEFAULT_THRESHOLD;
    },
    get serverUrl() { return String(store.get("serverUrl", DEFAULT_SERVER) || DEFAULT_SERVER).replace(/\/+$/, ""); },
    get token() { return String(store.get("token", "") || ""); },
    get tapToReveal() { return !!store.get("tapToReveal", false); },
    get serverFirst() { return !!store.get("serverFirst", false); },
    list(k) { const v = store.get(k, []); return Array.isArray(v) ? v : []; },
  };
  const pausedHosts = new Set(); // session pause
  function isAllowlisted() { return settings.list("allowlist").includes(host); }
  function isActive() { return !pausedHosts.has(host) && !isAllowlisted(); }

  // ---------- stats ----------
  const stats = {
    found: 0, checked: 0, blocked: 0, safe: 0, skipped: 0, failed: 0, cached: 0,
    local: 0, server: 0, totalMs: 0, timed: 0, localMs: 0, localN: 0, serverMs: 0, serverN: 0,
    backend: "loading", modelState: "loading", lastError: "",
  };

  // ---------- censor-first CSS ----------
  const STYLE_ID = "ubetra-censor-style";
  const NOT_DONE = ':not([data-ubetra-censor="safe"]):not([data-ubetra-censor="skip"])';
  const TARGETS = ["img", "picture", "video", "canvas", 'input[type="image"]', "svg image", "[data-ubetra-bg]", '[style*="url("]'];
  const CSS = "html.ubetra-censor-on :is(" + TARGETS.join(", ") + ")" + NOT_DONE + " { filter: blur(" + BLUR_PX + "px) !important; }\n" +
    'html.ubetra-censor-on [data-ubetra-censor="blocked"] { filter: blur(' + (BLUR_PX + 8) + "px) !important; }\n" +
    "#ubetra-censor-stats { position: fixed !important; right: 8px !important; bottom: 8px !important; z-index: 2147483647 !important;" +
    " background: rgba(20,12,18,0.92) !important; color: #f6e9f0 !important; font: 12px/1.4 system-ui, sans-serif !important;" +
    " padding: 8px 10px !important; border-radius: 8px !important; max-width: 280px !important; filter: none !important;" +
    " box-shadow: 0 2px 10px rgba(0,0,0,.4) !important; }\n" +
    "#ubetra-censor-stats * { filter: none !important; }\n";
  function ensureStyle() {
    const root = document.documentElement;
    if (!root) return;
    if (!document.getElementById(STYLE_ID)) {
      const s = document.createElement("style");
      s.id = STYLE_ID;
      s.textContent = CSS;
      (document.head || root).appendChild(s);
    }
  }
  function applyActiveClass() {
    const root = document.documentElement;
    if (!root) return;
    root.classList.toggle("ubetra-censor-on", isActive());
  }
  ensureStyle();
  applyActiveClass();
  if (!document.documentElement) {
    const boot = new MutationObserver(() => {
      if (document.documentElement) { ensureStyle(); applyActiveClass(); boot.disconnect(); }
    });
    boot.observe(document, { childList: true });
  }

  // ---------- verdict LRU ----------
  const verdicts = new Map();
  function lruGet(k) {
    const v = verdicts.get(k);
    if (v) { verdicts.delete(k); verdicts.set(k, v); }
    return v;
  }
  function lruSet(k, v) {
    verdicts.set(k, v);
    if (verdicts.size > LRU_MAX) verdicts.delete(verdicts.keys().next().value);
  }
  function hashKey(str) {
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (let i = 0; i < str.length; i++) {
      const ch = str.charCodeAt(i);
      h1 = Math.imul(h1 ^ ch, 2654435761);
      h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36) + ":" + str.length;
  }

  // ---------- model ----------
  let modelPromise = null;
  let model = null;
  let backendName = "";
  function resourceText(name) {
    try { if (typeof GM_getResourceText === "function") return GM_getResourceText(name); } catch (_) {}
    return null;
  }
  async function resourceBuffer(name) {
    if (typeof GM_getResourceURL !== "function") throw new Error("GM_getResourceURL unavailable");
    let url;
    try { url = await Promise.resolve(GM_getResourceURL(name, false)); } catch (_) { url = await Promise.resolve(GM_getResourceURL(name)); }
    if (!url) throw new Error("resource " + name + " missing");
    if (url.startsWith("data:")) {
      const comma = url.indexOf(",");
      const meta = url.slice(0, comma);
      const payload = url.slice(comma + 1);
      if (/;base64/i.test(meta)) {
        const bin = atob(payload);
        const out = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
        return out.buffer;
      }
      return new TextEncoder().encode(decodeURIComponent(payload)).buffer;
    }
    const res = await fetch(url);
    return await res.arrayBuffer();
  }
  function withTimeout(promise, ms, label) {
    let t;
    const timeout = new Promise((_, rej) => { t = setTimeout(() => rej(new Error(label + " timed out")), ms); });
    return Promise.race([promise, timeout]).finally(() => clearTimeout(t));
  }
  async function tryBackend(b) {
    const tf = window.tf;
    try {
      const ok = await tf.setBackend(b);
      if (ok === false) return false;
      await tf.ready();
      return tf.getBackend() === b;
    } catch (e) {
      log("backend " + b + " unavailable:", e && e.message);
      return false;
    }
  }
  function probeCanvas(kind) {
    const c = document.createElement("canvas");
    c.width = 224; c.height = 224;
    const ctx = c.getContext("2d");
    if (kind === 0) {
      ctx.fillStyle = "#f4f4f4"; ctx.fillRect(0, 0, 224, 224);
      ctx.fillStyle = "#c02040"; ctx.fillRect(24, 30, 170, 150);
      ctx.fillStyle = "#2040c0"; ctx.fillRect(60, 80, 120, 120);
    } else {
      const g = ctx.createLinearGradient(0, 0, 224, 224);
      g.addColorStop(0, "#102040"); g.addColorStop(0.5, "#40a060"); g.addColorStop(1, "#f0e0a0");
      ctx.fillStyle = g; ctx.fillRect(0, 0, 224, 224);
      for (let i = 0; i < 224; i += 16) { ctx.fillStyle = i % 32 ? "#000" : "#fff"; ctx.fillRect(i, 0, 8, 224); }
    }
    return c;
  }
  // Some GPUs / software GL drivers (and broken WebGL implementations) make the model
  // return the same scores for every image. Detect that before trusting a backend.
  async function backendIsSane(m) {
    const a = predsToScores(await m.classify(probeCanvas(0), 5));
    const b = predsToScores(await m.classify(probeCanvas(1), 5));
    let diff = 0;
    for (const k of ["Drawing", "Hentai", "Neutral", "Porn", "Sexy"]) diff += Math.abs((a[k] || 0) - (b[k] || 0));
    if (diff < 0.01) {
      warn("backend " + tf_backend() + " failed self-test (identical scores " + JSON.stringify(roundScores(a)) + ")");
      return false;
    }
    return true;
  }
  function tf_backend() { try { return window.tf.getBackend(); } catch (_) { return "?"; } }
  async function buildModel() {
    const tf = window.tf;
    const nsfwjs = window.nsfwjs;
    const jsonText = resourceText("ubetraNsfwModelJson");
    if (jsonText && tf.io && tf.io.fromMemory) {
      const modelJson = JSON.parse(jsonText);
      const weights = await resourceBuffer("ubetraNsfwModelWeights");
      const specs = [];
      for (const g of modelJson.weightsManifest) specs.push(...g.weights);
      const handler = {
        load: async () => ({
          modelTopology: modelJson.modelTopology || modelJson,
          format: modelJson.format,
          generatedBy: modelJson.generatedBy,
          convertedBy: modelJson.convertedBy,
          weightSpecs: specs,
          weightData: weights,
        }),
      };
      return await nsfwjs.load(handler, { size: 224 });
    }
    log("model resource unavailable, loading from server");
    return await nsfwjs.load(settings.serverUrl + "/assets/vendor/nsfw-model/model.json", { size: 224 });
  }
  async function loadModel() {
    if (model) return model;
    if (modelPromise) return modelPromise;
    modelPromise = (async () => {
      if (!window.tf || !window.nsfwjs) throw new Error("tfjs/nsfwjs not loaded (@require failed)");
      const forced = store.get("forceBackend", "");
      const order = forced ? [forced] : ["webgl", "cpu"];
      let lastErr = null;
      for (const b of order) {
        try {
          if (!(await tryBackend(b))) throw new Error("backend " + b + " unavailable");
          const loaded = await buildModel();
          if (!(await backendIsSane(loaded))) {
            try { loaded.model && loaded.model.dispose && loaded.model.dispose(); } catch (_) {}
            throw new Error("backend " + b + " failed self-test");
          }
          model = loaded;
          backendName = b;
          stats.backend = b;
          stats.modelState = "ready";
          log("model ready, backend=" + b);
          return model;
        } catch (e) {
          lastErr = e;
          log("backend " + b + " rejected:", e && e.message);
        }
      }
      throw lastErr || new Error("no working on-device backend");
    })().catch((e) => {
      modelPromise = null;
      stats.modelState = "failed";
      stats.lastError = "model: " + (e && e.message);
      warn("model load failed", e);
      throw e;
    });
    return modelPromise;
  }

  // ---------- image bytes ----------
  function gmGet(url, responseType, timeout) {
    return new Promise((resolve, reject) => {
      if (typeof GM_xmlhttpRequest !== "function") return reject(new Error("GM_xmlhttpRequest unavailable"));
      GM_xmlhttpRequest({
        method: "GET", url, responseType, timeout: timeout || 15000,
        onload: (r) => (r.status >= 200 && r.status < 300 ? resolve(r) : reject(new Error("HTTP " + r.status))),
        onerror: () => reject(new Error("network error")),
        ontimeout: () => reject(new Error("timeout")),
      });
    });
  }
  async function fetchBlob(url) {
    if (url.startsWith("data:")) {
      const r = await fetch(url);
      return await r.blob();
    }
    if (url.startsWith("blob:")) {
      try {
        const r = await fetch(url);
        return await r.blob();
      } catch (e) {
        const resp = await gmGet(url, "blob");
        return resp.response;
      }
    }
    try {
      const resp = await gmGet(url, "blob");
      if (resp.response && resp.response.size) return resp.response;
      throw new Error("empty response");
    } catch (e) {
      const r = await fetch(url, { credentials: "include" });
      if (!r.ok) throw e;
      return await r.blob();
    }
  }
  async function blobToBitmap(blob) {
    if (typeof createImageBitmap === "function") {
      try { return await createImageBitmap(blob); } catch (_) {}
    }
    const url = URL.createObjectURL(blob);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      return img;
    } finally {
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    }
  }
  function drawTo224(source) {
    const c = document.createElement("canvas");
    c.width = 224; c.height = 224;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, 224, 224);
    ctx.drawImage(source, 0, 0, 224, 224);
    return c;
  }

  // ---------- classification ----------
  function decide(scores) {
    const t = settings.threshold;
    const hot = ["Porn", "Sexy", "Hentai"].some((k) => (scores[k] || 0) > t);
    return hot ? "blocked" : "safe";
  }
  function predsToScores(preds) {
    const s = {};
    for (const p of preds || []) s[p.className] = p.probability;
    return s;
  }
  async function classifyLocal(blob) {
    const m = await withTimeout(loadModel(), MODEL_LOAD_TIMEOUT_MS, "model load");
    const bmp = await blobToBitmap(blob);
    const canvas = drawTo224(bmp);
    if (bmp.close) try { bmp.close(); } catch (_) {}
    const t0 = performance.now();
    const preds = await withTimeout(m.classify(canvas, 5), LOCAL_TIMEOUT_MS, "local classify");
    const ms = performance.now() - t0;
    stats.localMs += ms; stats.localN++;
    return { scores: predsToScores(preds), via: "device", ms };
  }
  function gmPost(url, blob, token) {
    return new Promise((resolve, reject) => {
      if (typeof GM_xmlhttpRequest !== "function") return reject(new Error("GM_xmlhttpRequest unavailable"));
      GM_xmlhttpRequest({
        method: "POST", url, data: blob, responseType: "json", timeout: SERVER_TIMEOUT_MS,
        headers: { "Content-Type": blob.type || "application/octet-stream", Authorization: "Bearer " + token },
        onload: (r) => {
          if (r.status >= 200 && r.status < 300) {
            try { resolve(typeof r.response === "object" && r.response ? r.response : JSON.parse(r.responseText)); }
            catch (e) { reject(new Error("bad server response")); }
          } else reject(new Error("server HTTP " + r.status));
        },
        onerror: () => reject(new Error("server unreachable")),
        ontimeout: () => reject(new Error("server timeout")),
      });
    });
  }
  async function classifyServer(blob) {
    const token = settings.token;
    if (!token) throw new Error("no server token set");
    const t0 = performance.now();
    const res = await gmPost(settings.serverUrl + "/api/censor/classify", blob, token);
    const ms = performance.now() - t0;
    stats.serverMs += ms; stats.serverN++;
    if (!res || !res.scores) throw new Error("server returned no scores");
    return { scores: res.scores, via: "server", ms };
  }
  async function classifyBlob(blob) {
    const order = settings.serverFirst ? [classifyServer, classifyLocal] : [classifyLocal, classifyServer];
    let lastErr = null;
    for (const fn of order) {
      try {
        return await fn(blob);
      } catch (e) {
        lastErr = e;
        log((fn === classifyLocal ? "on-device" : "server") + " check failed: " + (e && e.message));
      }
    }
    throw lastErr || new Error("no classifier");
  }

  // ---------- queue ----------
  const queue = [];
  let activeJobs = 0;
  function enqueue(job, priority) {
    return new Promise((resolve) => {
      const item = { job, resolve };
      if (priority) queue.unshift(item); else queue.push(item);
      pump();
    });
  }
  function pump() {
    while (activeJobs < CONCURRENCY && queue.length) {
      const { job, resolve } = queue.shift();
      activeJobs++;
      Promise.resolve().then(job).then(resolve, (e) => { warn("job failed", e); resolve(null); }).finally(() => { activeJobs--; pump(); });
    }
  }

  // ---------- element handling ----------
  const state = new WeakMap();
  function setVerdict(el, v) {
    if (el.getAttribute("data-ubetra-censor") !== v) el.setAttribute("data-ubetra-censor", v);
  }
  function renderedSize(el) {
    const r = el.getBoundingClientRect();
    let w = r.width, h = r.height;
    if ((!w || !h) && el.tagName === "IMG") { w = w || el.naturalWidth; h = h || el.naturalHeight; }
    return { w, h };
  }
  function bgUrls(el) {
    const urls = [];
    try {
      const bg = getComputedStyle(el).backgroundImage;
      if (bg && bg !== "none") {
        const re = /url\((['"]?)(.*?)\1\)/g;
        let m;
        while ((m = re.exec(bg))) if (m[2]) urls.push(m[2]);
      }
    } catch (_) {}
    return urls;
  }
  function absUrl(u) {
    try { return new URL(u, document.baseURI).href; } catch (_) { return u; }
  }
  function sourceFor(el) {
    const tag = el.tagName;
    if (tag === "IMG" || tag === "INPUT") {
      const u = el.currentSrc || el.src || el.getAttribute("data-src") || "";
      return u ? { kind: "url", url: absUrl(u) } : null;
    }
    if (tag === "VIDEO") {
      const p = el.poster || el.getAttribute("poster");
      return p ? { kind: "url", url: absUrl(p) } : { kind: "video" };
    }
    if (tag === "CANVAS") return { kind: "canvas" };
    if (tag === "image") {
      const u = el.getAttribute("href") || el.getAttribute("xlink:href");
      return u ? { kind: "url", url: absUrl(u) } : null;
    }
    const bgs = bgUrls(el);
    if (bgs.length) return { kind: "bg", url: bgs[0].startsWith("data:") ? bgs[0] : absUrl(bgs[0]), urls: bgs.map(absUrl) };
    return null;
  }
  function keyFor(el, src) {
    if (!src) return "";
    if (src.kind === "url" || src.kind === "bg") return hashKey(src.kind + "|" + (src.urls ? src.urls.join(" ") : src.url));
    if (src.kind === "canvas") {
      try { return hashKey("canvas|" + el.width + "x" + el.height + "|" + el.toDataURL("image/jpeg", 0.5).slice(-4096)); }
      catch (_) { return ""; }
    }
    if (src.kind === "video") return hashKey("video|" + (el.currentSrc || el.src || "") + "|" + el.videoWidth + "x" + el.videoHeight);
    return "";
  }
  async function blobFor(el, src) {
    if (src.kind === "url" || src.kind === "bg") return await fetchBlob(src.url);
    if (src.kind === "canvas") {
      const blob = await new Promise((res) => { try { el.toBlob(res, "image/png"); } catch (_) { res(null); } });
      if (!blob) throw new Error("canvas unreadable");
      return blob;
    }
    if (src.kind === "video") {
      if (!el.videoWidth) throw new Error("video has no readable frame");
      const c = document.createElement("canvas");
      c.width = el.videoWidth; c.height = el.videoHeight;
      c.getContext("2d").drawImage(el, 0, 0);
      const blob = await new Promise((res, rej) => { try { c.toBlob(res, "image/jpeg", 0.85); } catch (e) { rej(e); } });
      if (!blob) throw new Error("video frame unreadable");
      return blob;
    }
    throw new Error("unsupported element");
  }
  function markPicture(el) {
    const pic = el.tagName === "IMG" && el.closest ? el.closest("picture") : null;
    if (pic) setVerdict(pic, el.getAttribute("data-ubetra-censor") || "pending");
  }
  async function processElement(el, visible) {
    if (!el || !el.isConnected || !isActive()) return;
    if (el.id === "ubetra-censor-stats") return;
    const src = sourceFor(el);
    if (!src) {
      if (el.hasAttribute("data-ubetra-bg")) { el.removeAttribute("data-ubetra-bg"); el.removeAttribute("data-ubetra-censor"); }
      return;
    }
    if (src.kind === "bg" && !el.hasAttribute("data-ubetra-bg")) el.setAttribute("data-ubetra-bg", "1");
    const { w, h } = renderedSize(el);
    if (w && h && (w < MIN_SIZE || h < MIN_SIZE)) {
      if (el.getAttribute("data-ubetra-censor") !== "skip") { setVerdict(el, "skip"); stats.skipped++; }
      markPicture(el);
      return;
    }
    const key = keyFor(el, src);
    const st = state.get(el) || { key: null, gen: 0, busy: false };
    const cur = el.getAttribute("data-ubetra-censor");
    if (st.key === key && cur && cur !== "pending") return;
    if (st.key === key && st.busy) return;
    st.key = key; st.gen++; st.busy = true;
    state.set(el, st);
    const gen = st.gen;
    setVerdict(el, "pending");
    markPicture(el);
    stats.found++;
    const cached = key && lruGet(key);
    if (cached) {
      stats.cached++;
      finish(el, st, gen, cached.verdict);
      return;
    }
    await enqueue(async () => {
      if (!el.isConnected) { st.busy = false; return; }
      const t0 = performance.now();
      let verdict = "blocked";
      try {
        const blob = await blobFor(el, src);
        const result = await classifyBlob(blob);
        verdict = decide(result.scores);
        stats.checked++;
        if (result.via === "device") stats.local++; else stats.server++;
        const ms = performance.now() - t0;
        stats.totalMs += ms; stats.timed++;
        if (verdict === "blocked") stats.blocked++; else stats.safe++;
        if (key) lruSet(key, { verdict });
        log(verdict, "via", result.via, Math.round(ms) + "ms", JSON.stringify(roundScores(result.scores)), shortUrl(src.url || src.kind));
      } catch (e) {
        verdict = "blocked"; // fail closed
        stats.failed++;
        stats.lastError = (e && e.message) || String(e);
        log("kept blurred (check failed):", stats.lastError, shortUrl(src.url || src.kind));
      }
      finish(el, st, gen, verdict);
    }, visible);
  }
  function finish(el, st, gen, verdict) {
    st.busy = false;
    if (st.gen !== gen) return;
    if (el.__ubetraRevealed && settings.tapToReveal) return;
    setVerdict(el, verdict);
    markPicture(el);
    updateOverlay();
  }
  function roundScores(s) {
    const o = {};
    for (const k in s) o[k] = Math.round(s[k] * 100) / 100;
    return o;
  }
  function shortUrl(u) {
    u = String(u || "");
    return u.length > 90 ? u.slice(0, 60) + "…" + u.slice(-20) : u;
  }

  const SELECTOR = 'img, video, canvas, input[type="image"], svg image, [style*="url("], [data-ubetra-bg]';
  const io = typeof IntersectionObserver === "function" ? new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (en.isIntersecting) processElement(en.target, true);
    }
  }, { rootMargin: "300px" }) : null;

  function consider(el) {
    if (!(el instanceof Element)) return;
    if (el.id === "ubetra-censor-stats" || (el.closest && el.closest("#ubetra-censor-stats"))) return;
    if (el.tagName === "PICTURE" || el.tagName === "SOURCE") {
      const img = el.tagName === "PICTURE" ? el.querySelector("img") : el.parentElement && el.parentElement.querySelector("img");
      if (img) consider(img);
      return;
    }
    if (!["IMG", "VIDEO", "CANVAS", "INPUT", "image"].includes(el.tagName) && !el.hasAttribute("data-ubetra-bg")) {
      // Stylesheet background images have no inline style, so mark them before matching.
      if (bgUrls(el).length) el.setAttribute("data-ubetra-bg", "1");
    }
    if (!el.matches(SELECTOR)) return;
    if (!["IMG", "VIDEO", "CANVAS", "INPUT", "image"].includes(el.tagName)) {
      if (!el.hasAttribute("data-ubetra-bg") && !bgUrls(el).length) return;
    }
    if (io) io.observe(el);
    processElement(el, false);
  }
  let scanning = false;
  function scan(root) {
    if (!root || scanning) return;
    scanning = true;
    try {
      if (root instanceof Element) consider(root);
      if (root.querySelectorAll) {
        for (const el of root.querySelectorAll(SELECTOR + ", picture, source")) consider(el);
        let n = 0;
        for (const el of root.querySelectorAll("div, a, span, li, section, article, figure, header, button, td")) {
          if (++n > 4000) break;
          if (el.hasAttribute("data-ubetra-bg")) { consider(el); continue; }
          if (bgUrls(el).length) consider(el);
        }
      }
    } finally {
      scanning = false;
    }
  }

  const WATCH_ATTRS = ["src", "srcset", "data-src", "data-srcset", "poster", "style", "href", "xlink:href", "class"];
  const mo = new MutationObserver((muts) => {
    ensureStyle();
    for (const m of muts) {
      if (m.type === "childList") {
        for (const n of m.addedNodes) {
          if (n.nodeType === 1 && n.id !== STYLE_ID) scan(n);
        }
      } else if (m.type === "attributes") {
        const el = m.target;
        if (el.tagName === "SOURCE") { consider(el); continue; }
        const st = state.get(el);
        if (st) {
          const src = sourceFor(el);
          const key = keyFor(el, src);
          if (key !== st.key) {
            st.key = null;
            st.gen++;
            el.removeAttribute("data-ubetra-censor");
          }
        }
        consider(el);
      }
    }
  });

  let started = false;
  function startObservers() {
    if (started || !document.documentElement) return;
    started = true;
    ensureStyle();
    applyActiveClass();
    mo.observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: WATCH_ATTRS });
    document.addEventListener("load", (e) => {
      const el = e.target;
      if (el instanceof Element && el.matches && el.matches('img, video, input[type="image"]')) {
        consider(el);
        processElement(el, true);
      }
    }, true);
    document.addEventListener("loadeddata", (e) => {
      const el = e.target;
      if (el instanceof HTMLVideoElement && !el.poster) { const st = state.get(el); if (st) st.key = null; processElement(el, true); }
    }, true);
    scan(document.documentElement);
  }
  startObservers();
  if (!started) {
    const wait = new MutationObserver(() => { startObservers(); if (started) wait.disconnect(); });
    wait.observe(document, { childList: true });
  }
  document.addEventListener("DOMContentLoaded", () => { ensureStyle(); applyActiveClass(); scan(document.documentElement); loadModel().catch(() => {}); startOverlay(); });
  window.addEventListener("load", () => scan(document.documentElement));
  setInterval(() => { if (isActive() && document.visibilityState !== "hidden") scan(document.documentElement); }, 2500);

  // ---------- tap to reveal (optional, off by default) ----------
  document.addEventListener("click", (e) => {
    if (!settings.tapToReveal) return;
    const el = e.target instanceof Element ? e.target.closest('[data-ubetra-censor="blocked"]') : null;
    if (!el) return;
    el.__ubetraRevealed = true;
    setVerdict(el, "safe");
    markPicture(el);
  }, true);

  // ---------- overlay ----------
  let overlayOn = !!store.get("overlay", false);
  let overlayTimer = 0;
  function updateOverlay() {
    if (!overlayOn || window.top !== window) return;
    let box = document.getElementById("ubetra-censor-stats");
    if (!box) {
      if (!document.body) return;
      box = document.createElement("div");
      box.id = "ubetra-censor-stats";
      document.body.appendChild(box);
    }
    const avg = stats.timed ? Math.round(stats.totalMs / stats.timed) : 0;
    const lavg = stats.localN ? Math.round(stats.localMs / stats.localN) : 0;
    const savg = stats.serverN ? Math.round(stats.serverMs / stats.serverN) : 0;
    const lines = [
      "UBETRA Smart censor " + VERSION + (isActive() ? "" : " (paused here)"),
      "Checked: " + stats.checked + "  Blocked: " + stats.blocked + "  Safe: " + stats.safe,
      "Skipped tiny: " + stats.skipped + "  Cached: " + stats.cached + "  Failed (kept blurred): " + stats.failed,
      "Avg per image: " + avg + " ms",
      "On phone: " + stats.local + " (model " + lavg + " ms)  Server: " + stats.server + " (" + savg + " ms)",
      "Backend: " + stats.backend + "  Model: " + stats.modelState,
      "Threshold: " + settings.threshold + (settings.tapToReveal ? "  tap-to-reveal ON" : ""),
    ];
    if (stats.lastError) lines.push("Last error: " + stats.lastError);
    box.textContent = lines.join("\n");
    box.style.whiteSpace = "pre-line";
  }
  function startOverlay() {
    if (overlayTimer) clearInterval(overlayTimer);
    if (overlayOn) overlayTimer = setInterval(updateOverlay, 1000);
    else { const b = document.getElementById("ubetra-censor-stats"); if (b) b.remove(); }
  }

  // ---------- menu ----------
  function recheckAll() {
    verdicts.clear();
    document.querySelectorAll("[data-ubetra-censor]").forEach((el) => {
      const st = state.get(el);
      if (st) { st.key = null; st.gen++; }
      el.__ubetraRevealed = false;
      el.removeAttribute("data-ubetra-censor");
    });
    scan(document.documentElement);
  }
  function refreshActive() {
    applyActiveClass();
    if (isActive()) recheckAll();
    updateOverlay();
  }
  function registerMenus() {
    if (typeof GM_registerMenuCommand !== "function" || window.top !== window) return;
    GM_registerMenuCommand("Pause / resume on this site", () => {
      if (pausedHosts.has(host)) pausedHosts.delete(host); else pausedHosts.add(host);
      refreshActive();
      log(pausedHosts.has(host) ? "paused on" : "resumed on", host);
    });
    GM_registerMenuCommand("Allowlist / un-allowlist this site", () => {
      const was = isAllowlisted();
      const list = settings.list("allowlist").filter((h) => h !== host);
      if (!was) list.push(host);
      store.set("allowlist", list);
      refreshActive();
      log(was ? "removed from allowlist:" : "allowlisted:", host);
    });
    GM_registerMenuCommand("Sensitivity (threshold " + settings.threshold + ")", () => {
      const v = prompt("UBETRA censor sensitivity.\nEnter 1 (least strict) to 10 (most strict), or a threshold like 0.45.\nDefault 0.45 matches UBETRA's Smart censor. A lower threshold keeps more images blurred.", String(settings.threshold));
      if (v == null) return;
      const n = Number(v.trim());
      if (!Number.isFinite(n)) return;
      let t;
      if (n >= 1 && n <= 10 && Number.isInteger(n)) t = 0.72 - ((n - 1) / 9) * 0.40;
      else if (n > 0 && n < 1) t = n;
      else return;
      store.set("threshold", Math.round(t * 1000) / 1000);
      recheckAll();
    });
    GM_registerMenuCommand("Server URL / token", () => {
      const url = prompt("UBETRA server URL (fallback classifier)", settings.serverUrl);
      if (url != null && url.trim()) store.set("serverUrl", url.trim().replace(/\/+$/, ""));
      const tok = prompt("Browser censor token from UBETRA Settings > Smart censor > Browser censor (Edge).\nLeave blank to keep the current token (" + (settings.token ? "set" : "not set") + ").", "");
      if (tok != null && tok.trim()) store.set("token", tok.trim());
      alert("Saved.\nServer: " + settings.serverUrl + "\nToken: " + (settings.token ? "set" : "not set"));
    });
    GM_registerMenuCommand(settings.tapToReveal ? "Tap to reveal: ON (tap to turn off)" : "Tap to reveal: OFF (tap to turn on)", () => {
      store.set("tapToReveal", !settings.tapToReveal);
      recheckAll();
    });
    GM_registerMenuCommand(overlayOn ? "Hide stats overlay" : "Show stats / debug overlay", () => {
      overlayOn = !overlayOn;
      store.set("overlay", overlayOn);
      startOverlay();
      updateOverlay();
    });
  }
  registerMenus();

  try {
    window.__ubetraCensor = {
      stats, verdicts, version: VERSION,
      settings: () => ({ threshold: settings.threshold, serverUrl: settings.serverUrl, hasToken: !!settings.token, tapToReveal: settings.tapToReveal, active: isActive() }),
    };
  } catch (_) {}

  log("started v" + VERSION + " on", host, isActive() ? "" : "(inactive)");
})();
