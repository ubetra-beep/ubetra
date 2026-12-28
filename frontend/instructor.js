/* UBETRA Instructor — Playtime game.
 *
 * Game design adapted from rororosi/fapinstructor-client (GPL-2.0), itself a
 * Fap Instructor client. Auth0/Sentry/live scrapers are not included.
 * Media is local redgifs + optional chat vault. See plugins/instructor/LICENSE.txt.
 *
 * Depends on globals from app.js: el, api, API, state, showToast, navigate
 */
(function (global) {
  const HUD_KEY = "ubetra-instructor-hud";
  const BEAT_PX_PER_SEC = 92;
  let overlayOpen = false;
  let overlayIncoming = null;
  let pendingIncoming = null;
  let dismissedSessionId = "";
  const GRIP_LABELS = ["Barely touching", "Very light", "Light", "Normal", "Tight", "Very tight", "Death grip"];
  const STYLE_LABELS = {
    dominant: "Dominant",
    nondominant: "Nondominant",
    headOnly: "Head Only",
    shaftOnly: "Shaft Only",
    fullStroke: "Full Stroke",
    overhandGrip: "Overhand Grip",
    bothHands: "Both Hands",
    handsOff: "Hands Off",
  };
  const STYLE_CUES = {
    dominant: "Use your dominant hand.",
    nondominant: "Use your nondominant hand.",
    headOnly: "Stroke only the head.",
    shaftOnly: "Stroke only the shaft.",
    fullStroke: "Full strokes.",
    overhandGrip: "Stroke with the overhand grip.",
    bothHands: "Use both of your hands.",
  };
  const STROKE_STYLES = Object.keys(STYLE_CUES);
  const TASK_GROUPS = [
    {
      id: "style",
      label: "Stroke Style",
      tasks: {
        shaftOnly: "Shaft only",
        headOnly: "Head only",
        fullStroke: "Full stroke",
      },
    },
    {
      id: "anal",
      label: "Anal",
      tasks: {
        buttplug: "Butt plug",
        wand: "Wand",
        vibratorPlug: "Vibrator plug",
      },
    },
    {
      id: "nipple",
      label: "Nipples",
      tasks: {
        rubNipples: "Rub nipples only",
        nipplesAndStroke: "Rub nipples while stroking",
      },
    },
    {
      id: "sm",
      label: "S&M",
      tasks: {
        precum: "Precum eating (during play)",
        cumEating: "Cum eating (after play)",
        ropeBinding: "Rope binding",
        pinNipples: "Clothespins, nipples",
        pinTongue: "Clothespins, tongue",
        pinBalls: "Clothespins, ball sack",
        squeezeBalls: "Squeeze balls",
        ballSlaps: "Tap/Slap balls",
        breathPlay: "Hold breath",
        cbtIce: "Ice balls",
        ballGag: "Ball gag",
        pushups: "Pushups",
        jumpingJacks: "Jumping jacks",
        squats: "Squats",
        coldPlunge: "Cold plunge",
        coldShower: "Cold shower",
      },
    },
    {
      id: "poses",
      label: "Poses",
      tasks: {
        poseKneel: "Kneel",
        poseAllFours: "All fours",
        poseBentOver: "Bent over",
        poseHandsHead: "Hands behind head",
        posePresent: "Present",
        poseFaceDown: "Face down, ass up",
      },
    },
  ];
  const STROKE_BEATS = new Set([
    "doubleStrokes", "halvedStrokes", "teasingStrokes", "randomStrokeSpeed", "randomBeat",
    "accelerationCycles", "clusterStrokes", "gripChallenge",
    "dominant", "nondominant", "headOnly", "shaftOnly", "fullStroke", "overhandGrip", "bothHands",
    "nipplesAndStroke",
  ]);
  const BEAT_ON_TASKS = new Set(["ballSlaps"]);
  // Gear is set up once (button), then stays on while stroking continues.
  const GEAR_TASKS = {
    buttplug: { setup: "Get the butt plug and put it in.", button: "It's in", run: "Plug in. Keep stroking.", off: "You can take the plug out.", sec: 120 },
    vibratorPlug: { setup: "Get the vibrator plug, put it in, turn it on.", button: "It's in", run: "Vibrator plug in. Keep stroking.", off: "You can take the plug out.", sec: 120 },
    wand: { setup: "Get the wand and turn it on.", button: "It's on", run: "Wand on. Keep stroking.", off: "Wand off.", sec: 90 },
    ropeBinding: { setup: "Get the rope and bind yourself.", button: "Bound", run: "Stay bound. Keep stroking.", off: "You can untie.", sec: 120 },
    bindCockBalls: { setup: "Bind your cock and balls.", button: "Bound", run: "Stay bound. Keep stroking.", off: "You can untie.", sec: 120 },
    rubberBands: { setup: "Add a rubber band.", button: "It's on", run: "Band on. Keep stroking.", off: "Band off.", sec: 60 },
    clothespins: { setup: "Add a clothespin.", button: "Clipped", run: "Pin stays on. Keep stroking.", off: "Pin off.", sec: 60 },
    pinNipples: { setup: "Put clothespins on your nipples.", button: "Clipped", run: "Pins stay on. Keep stroking.", off: "Pins off.", sec: 60 },
    pinTongue: { setup: "Put a clothespin on your tongue.", button: "Clipped", run: "Pin stays on. Keep stroking.", off: "Pin off.", sec: 60 },
    pinBalls: { setup: "Put clothespins on your ball sack.", button: "Clipped", run: "Pins stay on. Keep stroking.", off: "Pins off.", sec: 60 },
    ballGag: { setup: "Put the ball gag in.", button: "It's in", run: "Gag in. Keep stroking.", off: "You can take the gag out.", sec: 120 },
    icyHot: { setup: "Apply icy hot where it stings.", button: "Applied", run: "Feel it. Keep stroking.", off: "", sec: 60 },
    toothpaste: { setup: "Toothpaste. You know where.", button: "Applied", run: "Feel it. Keep stroking.", off: "", sec: 60 },
  };
  // A break from stroking that needs setup first, then is timed.
  const SETUP_BREAKS = {
    cbtIce: { setup: "Get some ice.", button: "Got it", run: "Hold ice on your balls.", sec: 30 },
    coldPlunge: { setup: "Get to the cold plunge.", button: "I'm in", run: "Cold plunge. Stay in." },
    coldShower: { setup: "Get under a cold shower.", button: "I'm in", run: "Cold shower. Stay under." },
  };
  // A timed break from stroking with no buttons. Stroking resumes after.
  const BREAKS = {
    rubNipples: ["Rub your nipples. No stroking.", 30],
    squeezeBalls: ["Squeeze your balls. Hold it.", 10],
    ballSlaps: ["Tap and slap your balls to the beat.", 20],
    precum: ["Taste your precum.", 10],
    flicking: ["Flick the head.", 10],
    headPalming: ["Palm the head. Hold pressure.", 15],
    scratching: ["Scratch your chest, shoulders, or thighs.", 15],
  };
  // Done while stroking, with no buttons.
  const WITH_STROKE = {
    shaftOnly: 20,
    headOnly: 20,
    fullStroke: 20,
    nipplesAndStroke: 30,
    cumEating: 6,
  };
  const COUNT_TASKS = { pushups: "Pushups", jumpingJacks: "Jumping jacks", squats: "Squats" };
  const POSE_IDS = new Set(["poseKneel", "poseAllFours", "poseBentOver", "poseHandsHead", "posePresent", "poseFaceDown"]);
  function taskKind(id) {
    if (GEAR_TASKS[id]) return "gear";
    if (SETUP_BREAKS[id]) return "setup";
    if (WITH_STROKE[id] || STROKE_BEATS.has(id)) return "stroke";
    if (BREAKS[id] || POSE_IDS.has(id) || id === "breathPlay" || id === "handsOff") return "break";
    return "count";
  }
  function taskNeedsSetup(id) {
    const kind = taskKind(id);
    return kind === "gear" || kind === "setup";
  }
  function taskBeatOn(id) {
    const kind = taskKind(id);
    return kind === "stroke" || kind === "gear" || BEAT_ON_TASKS.has(id);
  }
  function taskSetup(id) {
    return GEAR_TASKS[id] || SETUP_BREAKS[id] || null;
  }
  function taskSeconds(id, config) {
    if (id === "breathPlay") return Number(config.breath_sec || 20);
    if (id === "coldPlunge") return coldSeconds(config, "cold_plunge_sec", "cold_plunge_min", 30);
    if (id === "coldShower") return coldSeconds(config, "cold_shower_sec", "cold_shower_min", 60);
    if (POSE_IDS.has(id)) return Number(config.pose_sec || 45);
    if (id === "handsOff") return 15;
    return GEAR_TASKS[id]?.sec || SETUP_BREAKS[id]?.sec || BREAKS[id]?.[1] || WITH_STROKE[id] || 0;
  }
  function clockText(sec) {
    const left = Math.max(0, Math.round(sec));
    return left >= 60 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` : `${left}s`;
  }
  const MARBLE_LOOK = {
    R: { name: "Ruin", color: "#a855f7" },
    D: { name: "Denial", color: "#d64545" },
    O: { name: "Orgasm", color: "#f4f4f4" },
  };
  const TASK_WEIGHT = {
    doubleStrokes: 15,
    halvedStrokes: 5,
    teasingStrokes: 5,
    randomBeat: 5,
    randomStrokeSpeed: 20,
    accelerationCycles: 7,
    redLightGreenLight: 7,
    clusterStrokes: 7,
    handsOff: 5,
    gripChallenge: 7,
    dominant: 15,
    nondominant: 5,
    headOnly: 1,
    shaftOnly: 2,
    overhandGrip: 1,
    bothHands: 5,
    precum: 3,
    cumEating: 1,
    buttplug: 3,
    wand: 4,
    vibratorPlug: 3,
    rubNipples: 5,
    nipplesAndStroke: 10,
    fullStroke: 12,
    ropeBinding: 2,
    pinNipples: 3,
    pinTongue: 2,
    pinBalls: 3,
    ballGag: 2,
    smCustom: 2,
    ballSlaps: 4,
    squeezeBalls: 4,
    rubberBands: 2,
    bindCockBalls: 1,
    icyHot: 1,
    toothpaste: 1,
    headPalming: 1,
    breathPlay: 1,
    pushups: 3,
    jumpingJacks: 3,
    squats: 3,
    coldPlunge: 1,
    coldShower: 1,
    poseKneel: 2,
    poseAllFours: 2,
    poseBentOver: 2,
    poseHandsHead: 2,
    posePresent: 2,
    poseFaceDown: 2,
    scratching: 1,
    flicking: 1,
    cbtIce: 1,
    clothespins: 3,
  };
  const EDGE_LINES = [
    "Edge! I know you can do it.",
    "Get to the edge for me.",
    "Edge!",
    "Get to the edge.",
    "Edge for me.",
    "Time to Edge!",
  ];
  const RUIN_LINES = [
    "RUIN IT! That's right, no full orgasms for you!",
    "Ruin it. Hands off as soon as you start.",
    "RUIN. NOW.",
  ];
  const DENY_LINES = [
    "Hands off! No cumming for you today.",
    "Stop. Put it away.",
    "STOP! No cumming.",
  ];
  const ORGASM_LINES = [
    "Cum. Now.",
    "Orgasm. Let it happen.",
    "Come for me.",
  ];
  const EDGE_PUNISHMENTS = [
    ["ballSlaps", "Ball slaps"],
    ["squeezeBalls", "Squeeze"],
    ["cbtIce", "Ice"],
    ["pushups", "Pushups"],
    ["flicking", "Flick the head"],
    ["clothespins", "Clothespin"],
  ];
  const HANDS_OFF_LINES = [
    "Let go.",
    "Hands off!",
    "Don't you dare touch.",
    "Relax. Rest for a bit.",
  ];

  function clamp(n, lo, hi) {
    return Math.max(lo, Math.min(hi, n));
  }
  function coldSeconds(cfg, secKey, minKey, fallback) {
    const secs = Number(cfg && cfg[secKey]);
    if (secs > 0) return secs;
    const mins = Number(cfg && cfg[minKey]);
    if (mins > 0) return mins * 60;
    return fallback;
  }
  function randInt(lo, hi) {
    return lo + Math.floor(Math.random() * (hi - lo + 1));
  }
  function pick(list) {
    return list[Math.floor(Math.random() * list.length)];
  }
  function orgasmPlan(marbles) {
    const list = (marbles || []).map(String).filter((m) => m === "O" || m === "D" || m === "R");
    if (!list.length) {
      return { empty: true, denial: false, denials: 0, orgasms: 0, ruins: 0 };
    }
    const denials = list.filter((m) => m === "D").length;
    if (list[0] === "D") {
      return { empty: false, denial: true, denials, orgasms: 0, ruins: 0 };
    }
    return {
      empty: false,
      denial: false,
      denials,
      orgasms: list.filter((m) => m === "O").length,
      ruins: list.filter((m) => m === "R").length,
    };
  }
  function shuffle(list) {
    const next = list.slice();
    for (let i = next.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [next[i], next[j]] = [next[j], next[i]];
    }
    return next;
  }
  function loadHud(isDom) {
    const base = { ticks: true, beatMeter: true, videoAudio: true, videoVolume: 0.7, statusOpen: true, zoom: false };
    try {
      const saved = JSON.parse(localStorage.getItem(HUD_KEY) || "{}");
      const merged = { ...base, ...saved };
      if (merged.videoVolume == null || Number.isNaN(Number(merged.videoVolume))) merged.videoVolume = 0.7;
      return merged;
    } catch {
      return base;
    }
  }
  function saveHud(hud) {
    try { localStorage.setItem(HUD_KEY, JSON.stringify(hud)); } catch { /* ignore */ }
  }

  let sharedAudioCtx = null;
  function unlockInstructorAudio() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!sharedAudioCtx || sharedAudioCtx.state === "closed") {
      sharedAudioCtx = new AC();
    }
    sharedAudioCtx.resume?.();
    try {
      const buf = sharedAudioCtx.createBuffer(1, 1, 22050);
      const src = sharedAudioCtx.createBufferSource();
      src.buffer = buf;
      src.connect(sharedAudioCtx.destination);
      src.start(0);
    } catch { /* ignore */ }
    return sharedAudioCtx;
  }
  function controllerDisplayName() {
    const partner = (state.currentDynamic?.partners || []).find((p) => p.role === "dominant");
    return String(partner?.display_name || partner?.username || "Instructor");
  }
  function tokenQuery(url) {
    if (!state?.token) return url;
    return url + (url.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(state.token);
  }
  function mediaSrc(item) {
    if (item?.url && item.url.startsWith("/api/")) return tokenQuery(item.url);
    return "";
  }
  function vaultBlob(item) {
    const raw = String(item?.image_encrypted || "");
    return raw.startsWith("ubetra:plain:") ? raw.slice("ubetra:plain:".length) : raw;
  }
  function speak(text, hud) {
    if (!hud.voice || !text) return;
    try {
      window.speechSynthesis?.cancel();
      const u = new SpeechSynthesisUtterance(String(text).replace(/[!]+/g, "."));
      u.rate = 1;
      u.pitch = 1.05;
      window.speechSynthesis.speak(u);
    } catch { /* ignore */ }
  }

  function createAudio() {
    let tickTimer = null;
    let speed = 1;
    let hud = { ticks: true };
    let pulseFn = null;
    let silent = false;
    let nextBeatAt = 0;
    let epoch = Date.now();

    function ensure() {
      return unlockInstructorAudio();
    }
    function intervalMs() {
      return Math.max(120, Math.round(1000 / Math.max(0.15, speed)));
    }
    function nextAligned() {
      const ms = intervalMs();
      const elapsed = Date.now() - epoch;
      const rem = ((elapsed % ms) + ms) % ms;
      return Date.now() + (ms - rem || ms);
    }
    function beep() {
      const audio = ensure();
      if (!audio) return;
      const play = () => {
        if (audio.state !== "running") return;
        const t = clamp((speed - 0.2) / 3.8, 0, 1);
        const osc = audio.createOscillator();
        const gain = audio.createGain();
        osc.type = "triangle";
        osc.frequency.value = 196 * Math.pow(2, t * 2.15);
        gain.gain.value = 0.11 + t * 0.05;
        osc.connect(gain);
        gain.connect(audio.destination);
        osc.start();
        const dur = 0.08;
        gain.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + dur);
        osc.stop(audio.currentTime + dur + 0.02);
      };
      if (audio.state === "suspended") {
        Promise.resolve(audio.resume?.()).then(play).catch(() => {});
        return;
      }
      play();
    }
    function tick() {
      pulseFn?.(true);
      if (silent || !hud.ticks) return;
      try { beep(); } catch { /* ignore */ }
    }
    function scheduleTick() {
      if (tickTimer) clearTimeout(tickTimer);
      nextBeatAt = nextAligned();
      const loop = () => {
        tick();
        nextBeatAt += intervalMs();
        tickTimer = setTimeout(loop, Math.max(10, nextBeatAt - Date.now()));
      };
      tickTimer = setTimeout(loop, Math.max(10, nextBeatAt - Date.now()));
    }
    return {
      setPulse(fn) { pulseFn = fn; },
      setHud(next) { hud = next || hud; },
      setEpoch(ms) {
        epoch = Number(ms) || Date.now();
        scheduleTick();
      },
      setSpeed(next, epochMs) {
        speed = clamp(Number(next) || 1, 0.1, 8);
        if (epochMs != null && Number(epochMs) > 0) epoch = Number(epochMs);
        scheduleTick();
        return speed;
      },
      getSpeed() { return speed; },
      getIntervalMs: intervalMs,
      getNextBeatAt() { return nextBeatAt; },
      nextBeatIn() { return Math.max(0, (nextBeatAt - Date.now()) / 1000); },
      mute(on) { silent = !!on; },
      resume() {
        ensure()?.resume?.();
        scheduleTick();
      },
      stop() {
        if (tickTimer) clearTimeout(tickTimer);
        tickTimer = null;
      },
    };
  }

  async function fetchCatalog(dynamicId) {
    return api(`/dynamics/${dynamicId}/instructor/catalog`);
  }

  function applyLive(root, live, audio, videoEl, hud, stageWrap) {
    const paused = !!live?.paused;
    const red = !!live?.red_light;
    const lock = !!live?.lock_input;
    root.classList.toggle("instructor-paused", paused);
    let cover = stageWrap?.querySelector(".instructor-red-cover");
    if (red) {
      if (!cover && stageWrap) {
        cover = el("div", { className: "instructor-red-cover" }, "RED LIGHT");
        stageWrap.appendChild(cover);
      }
    } else {
      cover?.remove();
    }
    if (videoEl) {
      const ended = videoEl.tagName === "VIDEO" && videoEl.ended;
      if (paused || red || ended) videoEl.pause?.();
      else if (videoEl.tagName === "VIDEO") videoEl.play?.().catch(() => {});
      if (videoEl.tagName === "VIDEO") {
        const vol = clamp(Number(hud.videoVolume ?? (hud.videoAudio ? 0.7 : 0)), 0, 1);
        videoEl.volume = vol;
        videoEl.muted = red || vol <= 0;
      }
    }
    return { paused, red, lock };
  }

  function switchRow(id, label, checked, onChange) {
    const box = el("input", { type: "checkbox", id, className: "instructor-switch-input" });
    box.checked = !!checked;
    box.addEventListener("change", () => onChange(!!box.checked));
    return el("label", { className: "instructor-switch" }, [
      box,
      label,
      el("span", { className: "instructor-switch-track" }, el("span", { className: "instructor-switch-thumb" })),
    ]);
  }

  function showOverlaySheet(host, { title, message, buttons }) {
    return new Promise((resolve) => {
      const sheet = el("div", { className: "instructor-sheet" }, [
        el("p", { className: "instructor-sheet-title" }, title),
        ...(message ? [el("p", { className: "instructor-sheet-copy" }, message)] : []),
        ...buttons.map((btn) => el("button", {
          type: "button",
          className: btn.danger ? "danger-btn" : (btn.primary ? "primary-btn" : "ghost-btn"),
          onClick: () => {
            sheet.remove();
            resolve(btn.id);
          },
        }, btn.label)),
      ]);
      host.appendChild(sheet);
    });
  }

  async function openSession(dynamicId, opts = {}) {
    unlockInstructorAudio();
    if (overlayOpen) return;
    overlayOpen = true;
    const you = state.currentDynamic?.partners?.find((p) => p.is_you);
    const isDom = you?.role === "dominant";
    const controllerName = controllerDisplayName();
    let catalog;
    try {
      catalog = await fetchCatalog(dynamicId);
    } catch (err) {
      overlayOpen = false;
      showToast(err.message || "Could not load Instructor");
      return;
    }
    const config = catalog.config || {};
    const hud = loadHud(isDom);
    const minMin = Number(config.duration_min || 5);
    const maxMin = Math.max(minMin, Number(config.duration_max || minMin));
    const durationMin = opts.minutes || randInt(minMin, maxMin);
    const actionSec = Number(config.action_frequency || 30);
    const speedMin = Number(config.stroke_min || 0.25);
    const speedMax = Number(config.stroke_max || 4);
    const tasks = (config.tasks || []).filter((id) => TASK_WEIGHT[id] || STYLE_LABELS[id]);
    if (String(config.sm_custom || "").trim() && !tasks.includes("smCustom")) tasks.push("smCustom");
    if ((config.allow_milking || Number(config.opening_milk_sec) > 0) && !tasks.includes("wand")) tasks.push("wand");

    function mediaByKey(list) {
      const map = new Map();
      (list || []).forEach((item) => {
        if (item?.key) map.set(item.key, item);
      });
      return map;
    }
    function orderMedia(live, catalogMedia) {
      const byKey = mediaByKey(catalogMedia);
      const keys = live?.media_keys || [];
      const ordered = keys.map((key) => byKey.get(key)).filter(Boolean);
      return ordered.length ? ordered : (catalogMedia || []).slice();
    }
    function newCmdId() {
      try { return crypto.randomUUID(); } catch { return `c-${Date.now()}-${Math.random().toString(16).slice(2)}`; }
    }

    let liveState = catalog.live || {};
    if (opts.rejoin) dismissedSessionId = "";
    if (opts.source === "live" && !opts.rejoin && dismissedSessionId && dismissedSessionId === liveState.session_id) {
      overlayOpen = false;
      return;
    }
    if (opts.source !== "live") dismissedSessionId = "";
    const joining = !opts.control && !isDom && !!liveState.session_id && !liveState.force_end;
    if (!isDom && !joining) {
      overlayOpen = false;
      showToast("A marble pull has to start this game.");
      return;
    }
    let session = null;
    let ownsSession = false;
    if (opts.control) {
      session = { id: liveState.session_id };
      ownsSession = true;
    } else if (!joining) {
      try {
        session = await api(`/dynamics/${dynamicId}/instructor/sessions`, {
          method: "POST",
          body: JSON.stringify({
            title: "Instructor",
            source: opts.source || "manual",
            task_id: opts.taskId || null,
          }),
        });
        ownsSession = true;
        liveState = await api(`/dynamics/${dynamicId}/instructor/live`);
      } catch { /* still play */ }
    } else {
      session = { id: liveState.session_id };
    }

    let media = orderMedia(liveState, catalog.media || []);
    const audio = createAudio();
    const started = Date.now();
    const testSession = !isDom && opts.source !== "live" && !opts.taskId && !joining;
    let previewShrunk = false;
    let previewTimer = null;
    let playing = false;
    let closed = false;
    let holdSlide = false;
    let mediaIndex = Number(liveState.media_index || 0);
    let lastMediaSeq = Number(liveState.media_seq || 0);
    let lastReplaySeq = Number(liveState.replay_seq || 0);
    let advanceSentSeq = -1;
    let lastLiveBeat = null;
    let lastEpoch = Number(liveState.beat_epoch_ms || 0);
    let lastCommandId = "";
    let lastEventAt = 0;
    let commandBusy = false;
    let gen = 0;
    let liveTimer = null;
    let actionTimer = null;
    let clock = null;
    let status = {
      grip: Number(config.initial_grip ?? 3),
      style: config.default_style || "dominant",
      edges: 0,
      ruins: 0,
      orgasms: 0,
      plug: false,
      bands: 0,
      pins: 0,
      bound: false,
    };
    let cooldownUntil = 0;
    let cooldownSent = null;
    let callCtl = null;
    let lastCamId = "";
    let setWantCamera = async () => {};
    let setWantDomCamera = async () => {};
    let localCamOn = true;
    let recorder = null;
    let recChunks = [];
    let beatRaf = 0;
    const endAt = { t: started + durationMin * 60000 };

    const elapsedEl = el("span", { className: "instructor-stat-val" }, "0 min");
    const gripEl = el("span", { className: "instructor-stat-val" }, GRIP_LABELS[status.grip] || "Normal");
    const gripMinus = el("button", { type: "button", className: "instructor-dom-btn", title: "Looser grip" }, "−");
    const gripPlus = el("button", { type: "button", className: "instructor-dom-btn", title: "Tighter grip" }, "+");
    const styleEl = el("span", { className: "instructor-stat-val" }, STYLE_LABELS[status.style] || "Dominant");
    const extraStats = el("div", { className: "instructor-stat-extra" });
    const instructionText = el("div", { className: "instructor-instruction-text" }, "Get ready");
    const progress = el("div", { className: "instructor-progress-bar" });
    const phaseClockIcon = el("span", { className: "instructor-clock-icon", "aria-hidden": "true" });
    phaseClockIcon.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>';
    const phaseClockTime = el("span", { className: "instructor-clock-time" }, "0:00");
    const phaseClockEl = el("div", { className: "instructor-clock hidden" }, [phaseClockIcon, phaseClockTime]);
    const instruction = el("div", { className: "instructor-instruction" }, [phaseClockEl, instructionText, progress]);
    let phaseClock = null;
    let riderShowing = false;
    function paintPhaseClock() {
      if (!phaseClock || phaseClock.until <= Date.now() || (!isDom && riderShowing)) {
        phaseClockEl.classList.add("hidden");
        return;
      }
      const left = Math.max(0, Math.ceil((phaseClock.until - Date.now()) / 1000));
      const mins = Math.floor(left / 60);
      const secs = String(left % 60).padStart(2, "0");
      phaseClockTime.textContent = `${mins}:${secs}`;
      phaseClockEl.classList.toggle("is-edge", phaseClock.kind === "edge");
      phaseClockEl.classList.toggle("is-cooldown", phaseClock.kind !== "edge");
      phaseClockEl.classList.remove("hidden");
    }
    function armClock(until, kind) {
      const token = (phaseClock?.token || 0) + 1;
      phaseClock = { until, kind, token };
      paintPhaseClock();
      return token;
    }
    function clearClock(token) {
      if (!phaseClock) return;
      if (token != null && phaseClock.token !== token) return;
      phaseClock = null;
      paintPhaseClock();
    }
    const stage = el("div", { className: "instructor-stage" });
    const stageWrap = el("div", { className: "instructor-stage-wrap" }, [stage]);
    if (testSession) {
      previewTimer = setTimeout(() => {
        previewShrunk = true;
        stageWrap.classList.add("instructor-preview-ended");
        stage.querySelectorAll("video").forEach((video) => { video.muted = true; });
      }, 25000);
    }
    const triggers = el("div", { className: "instructor-triggers" });
    const edgeNowBtn = el("button", { type: "button", className: "instructor-edge", title: "I'm on the edge" }, ["I'm there", el("span", { className: "instructor-hotkey" }, "[e]")]);
    const stopBtn = el("button", { type: "button", className: "instructor-stop", title: "Hands off" }, ["Stop", el("span", { className: "instructor-hotkey" }, "[s]")]);
    const playDock = el("div", { className: "instructor-play-dock hidden" }, [edgeNowBtn, stopBtn]);
    const tapBtn = el("button", { type: "button", className: "danger-btn instructor-tapout" }, "Tap out");
    if (isDom || !(config.ending_marbles || []).length) tapBtn.classList.add("hidden");
    tapBtn.addEventListener("click", () => { tapOut(); });
    const beatDots = el("div", { className: "instructor-beat-lane-flow" });
    const beatHit = el("div", { className: "instructor-beat-hit" });
    const beatLane = el("div", { className: "instructor-beat-lane" }, [beatDots, beatHit]);
    beatLane.classList.toggle("hidden", !hud.beatMeter);
    const blocked = el("div", { className: "instructor-blocked hidden" }, `${controllerName} has the controls`);
    const empty = el("p", { className: "muted instructor-empty hidden" }, "No playlists yet.");
    if (!media.length) empty.classList.remove("hidden");
    const camVideo = el("video", { className: "instructor-cam-video", autoplay: "true", playsinline: "true", muted: "true" });
    camVideo.muted = true;
    camVideo.playsInline = true;
    camVideo.autoplay = true;
    const camPane = el("div", { className: "instructor-cam-pane hidden" }, [camVideo]);
    const recBadge = el("div", { className: "instructor-rec-badge hidden" }, "REC");
    camPane.appendChild(recBadge);
    const camSelect = el("select", { className: "instructor-cam-select" });
    camSelect.appendChild(el("option", { value: "" }, "Waiting for cameras…"));
    const camLabel = el("label", { className: "instructor-cam-label hidden" }, ["Sub camera", camSelect]);
    const recSelect = el("select", { className: "instructor-cam-select" });
    [["off", "Recording: off"], ["sub", "Record sub"], ["domme", "Record me"], ["both", "Record both"]].forEach(([value, label]) => {
      recSelect.appendChild(el("option", { value }, label));
    });
    recSelect.value = liveState.recording || "off";
    const recLabel = el("label", { className: "instructor-cam-label" }, ["Recording", recSelect]);
    const subCamFlip = el("button", { type: "button", className: "ghost-btn instructor-dom-btn" }, "Flip camera");
    const subCamToggle = el("button", { type: "button", className: "ghost-btn instructor-dom-btn" }, "Camera off");
    const subCamSelect = el("select", { className: "instructor-cam-select" });
    const subCamBox = el("div", { className: "instructor-sub-cam-ctl" }, [
      el("div", { className: "instructor-dom-row" }, [subCamFlip, subCamToggle]),
      el("label", { className: "instructor-cam-label" }, ["My camera", subCamSelect]),
    ]);
    if (isDom) subCamBox.classList.add("hidden");

    const redBtn = el("button", { type: "button", className: "ghost-btn instructor-dom-btn hidden" }, "Red light");
    const endBtn = el("button", { type: "button", className: "ghost-btn instructor-dom-btn hidden" }, "End");
    const scriptNow = el("p", { className: "instructor-script-now" }, "");
    if (isDom) [redBtn, endBtn].forEach((btn) => btn.classList.remove("hidden"));
    redBtn.classList.add("is-toggle");

    const speedValEl = el("span", { className: "instructor-beat-speed" }, "1.00 /s");
    const nextBeatEl = el("span", { className: "instructor-beat-next" }, "next beat in —");
    const beatSlider = el("input", {
      type: "range",
      className: "instructor-beat-slider",
      min: String(speedMin),
      max: String(Math.max(speedMin, speedMax)),
      step: "0.05",
      value: String(Number(liveState.beat_speed) || (speedMin + speedMax) / 2),
    });
    const beatMinus = el("button", { type: "button", className: "instructor-beat-step" }, "−");
    const beatPlus = el("button", { type: "button", className: "instructor-beat-step" }, "+");
    const beatCtl = el("div", { className: "instructor-beat-ctl" }, [
      beatMinus, beatSlider, beatPlus, speedValEl, nextBeatEl,
    ]);
    if (!isDom) beatCtl.classList.add("hidden");

    function timeSlider(start) {
      const input = el("input", { type: "range", min: "5", max: "40", step: "1", value: String(start) });
      const label = el("span", {}, `${start}s`);
      input.addEventListener("input", () => { label.textContent = `${input.value}s`; });
      return { input, row: el("div", { className: "instructor-time" }, [input, label]) };
    }
    const endingMarbles = (config.ending_marbles || []).map(String);
    const canRuin = endingMarbles.some((m) => m === "R" || m === "O");
    const canOrgasm = endingMarbles.some((m) => m === "O");
    const ruinTime = timeSlider(20);
    const orgasmTime = timeSlider(20);
    const edgeTime = timeSlider(20);
    const denialTime = timeSlider(20);
    const ruinBtn = el("button", { type: "button", className: "instructor-ruin" }, ["Ruin", el("span", { className: "instructor-hotkey" }, "[r]")]);
    const orgasmBtn = el("button", { type: "button", className: "instructor-orgasm" }, ["Orgasm", el("span", { className: "instructor-hotkey" }, "[o]")]);
    const denialBtn = el("button", { type: "button", className: "instructor-denial" }, "Denial");
    const edgeBtn = el("button", { type: "button", className: "instructor-edge" }, ["Edge", el("span", { className: "instructor-hotkey" }, "[e]")]);
    ruinBtn.disabled = !canRuin;
    orgasmBtn.disabled = !canOrgasm;
    const persistent = el("div", { className: "instructor-persistent" }, isDom ? [
      el("div", { className: "instructor-cmd" }, [ruinBtn, ruinTime.row]),
      el("div", { className: "instructor-cmd" }, [orgasmBtn, orgasmTime.row]),
      el("div", { className: "instructor-cmd" }, [denialBtn, denialTime.row]),
      el("div", { className: "instructor-cmd" }, [edgeBtn, edgeTime.row]),
    ] : []);

    function paintStats() {
      const mins = Math.max(0, Math.floor((Date.now() - started) / 60000));
      elapsedEl.textContent = `${mins} min`;
      gripEl.textContent = GRIP_LABELS[status.grip] || "Normal";
      styleEl.textContent = STYLE_LABELS[status.style] || "Dominant";
      extraStats.replaceChildren();
      const add = (k, v) => extraStats.appendChild(el("div", { className: "instructor-stat-line" }, [
        el("span", { className: "instructor-stat-key" }, k),
        el("span", { className: "instructor-stat-val" }, v),
      ]));
      if (status.plug) add("Butt Plug:", "Inserted");
      if (status.bands) add("Rubberbands:", String(status.bands));
      if (status.pins) add("Clothespins:", String(status.pins));
      if (status.bound) add("Cock & Balls:", "Bound");
      if (status.edges) add("Edges:", String(status.edges));
      if (status.ruins) add("Ruins:", String(status.ruins));
      if (status.orgasms) add("Orgasms:", String(status.orgasms));
    }

    function syncBeatLane() {
      if (beatLane.classList.contains("hidden") || beatLane.classList.contains("is-quiet") || beatLane.classList.contains("is-held")) return;
      const laneW = beatLane.clientWidth || 1;
      const center = laneW / 2;
      const interval = audio.getIntervalMs();
      const next = audio.getNextBeatAt();
      const now = Date.now();
      const spacing = Math.max(22, (interval / 1000) * BEAT_PX_PER_SEC);
      const maxI = Math.ceil((laneW / 2) / spacing) + 3;
      const needed = maxI * 2 + 1;
      while (beatDots.childElementCount < needed) beatDots.appendChild(el("span", { className: "instructor-beat-dot" }));
      while (beatDots.childElementCount > needed) beatDots.lastChild.remove();
      const dots = beatDots.children;
      let n = 0;
      for (let i = -maxI; i <= maxI; i += 1) {
        const t = next + i * interval;
        const x = center + ((t - now) / 1000) * BEAT_PX_PER_SEC;
        const span = dots[n];
        n += 1;
        if (!span) continue;
        if (x < -28 || x > laneW + 28) {
          span.style.opacity = "0";
          continue;
        }
        const past = i < 0;
        const dist = Math.abs(i);
        const fade = past ? clamp(1 - dist / Math.max(2, maxI * 0.7), 0.08, 0.55) : clamp(0.95 - dist * 0.04, 0.45, 0.95);
        const scale = past ? 0.65 + fade * 0.4 : 1;
        span.style.opacity = String(fade);
        span.style.transform = `translate3d(${x}px, -50%, 0) scale(${scale})`;
      }
    }
    function paintBeatHud() {
      const spd = audio.getSpeed();
      speedValEl.textContent = `${spd.toFixed(2)} /s`;
      nextBeatEl.textContent = `next beat in ${audio.nextBeatIn().toFixed(1)}s`;
      if (document.activeElement !== beatSlider) beatSlider.value = String(spd);
      syncBeatLane();
    }
    function paintCameras(list, selected) {
      const cams = list || [];
      camSelect.replaceChildren();
      if (!cams.length) {
        camSelect.appendChild(el("option", { value: "" }, "Waiting for cameras…"));
        camLabel.classList.add("hidden");
        return;
      }
      camLabel.classList.remove("hidden");
      cams.forEach((cam) => {
        const opt = el("option", { value: cam.id }, cam.label || "Camera");
        if (cam.id === selected) opt.selected = true;
        camSelect.appendChild(opt);
      });
    }

    function applyVideoAudio(video) {
      if (!video || video.tagName !== "VIDEO") return;
      const red = !!stageWrap.querySelector(".instructor-red-cover");
      const vol = clamp(Number(hud.videoVolume ?? 0.7), 0, 1);
      video.volume = vol;
      video.muted = red || previewShrunk || vol <= 0;
    }
    function setHudFlag(key, value) {
      hud[key] = value;
      saveHud(hud);
      audio.setHud(hud);
      beatLane.classList.toggle("hidden", !hud.beatMeter);
      const video = stage.querySelector("video");
      if (video) applyVideoAudio(video);
      root.classList.toggle("is-zoom", !!hud.zoom);
      paintTransport();
    }

    const gripRow = el("div", { className: "instructor-grip-row" }, [
      el("span", { className: "instructor-stat-key" }, "Grip"),
      gripEl,
      gripMinus,
      gripPlus,
    ]);
    const statusBody = el("div", { className: "instructor-status-body" }, [
      ...(isDom ? [gripRow] : []),
      el("div", { className: "instructor-stat-grid" }, [
        el("div", {}, [
          el("div", { className: "instructor-stat-line" }, [el("span", { className: "instructor-stat-key" }, "Elapsed Time:"), elapsedEl]),
          el("div", { className: "instructor-stat-line" }, isDom
            ? [el("span", { className: "instructor-stat-key" }, "Stroke Grip:")]
            : [el("span", { className: "instructor-stat-key" }, "Stroke Grip:"), gripEl]),
          el("div", { className: "instructor-stat-line" }, [el("span", { className: "instructor-stat-key" }, "Stroke Style:"), styleEl]),
          extraStats,
        ]),
      ]),
      el("div", { className: "instructor-toggles" }, [
        el("label", { className: "instructor-volume" }, [
          "Video volume",
          el("input", {
            type: "range",
            min: "0",
            max: "100",
            step: "1",
            value: String(Math.round((Number(hud.videoVolume) || 0) * 100)),
            onInput: (event) => {
              const vol = clamp(Number(event.target.value) / 100, 0, 1);
              hud.videoVolume = vol;
              hud.videoAudio = vol > 0;
              saveHud(hud);
              const video = stage.querySelector("video");
              if (video) {
                applyVideoAudio(video);
                if (vol > 0) video.play?.().catch(() => {});
              }
            },
          }),
        ]),
      ]),
      el("div", { className: "instructor-toggles instructor-quiet" }, [
        switchRow("enableTicks", "Metronome", hud.ticks, (v) => {
          setHudFlag("ticks", v);
          if (v) {
            unlockInstructorAudio();
            audio.resume();
          }
        }),
        switchRow("enableBeatMeter", "Beat Meter", hud.beatMeter, (v) => setHudFlag("beatMeter", v)),
      ]),
      ...(isDom ? [
        el("div", { className: "instructor-toggles" }, [
          switchRow("enableSubCam", "Sub camera", false, (v) => { setWantCamera(v); }),
        ]),
        el("div", { className: "instructor-toggles" }, [
          switchRow("enableDomCam", "My camera", false, (v) => { setWantDomCamera(v); }),
        ]),
        camLabel,
        recLabel,
      ] : []),
      el("div", { className: "instructor-dom-row" }, [redBtn, endBtn]),
      ...(isDom ? [scriptNow] : []),
    ]);
    if (!hud.statusOpen) statusBody.classList.add("hidden");
    const statusToggle = el("button", { type: "button", className: "instructor-brand" }, [
      el("span", { className: "instructor-brand-mark" }, "▲"),
      controllerName,
      el("span", { className: "instructor-caret" }, hud.statusOpen ? "▾" : "▴"),
    ]);
    statusToggle.addEventListener("click", () => {
      hud.statusOpen = !hud.statusOpen;
      saveHud(hud);
      statusBody.classList.toggle("hidden", !hud.statusOpen);
      statusToggle.querySelector(".instructor-caret").textContent = hud.statusOpen ? "▾" : "▴";
      root.classList.toggle("is-sidebar-collapsed", isDom && !hud.statusOpen);
    });
    const statusPanel = el("div", { className: "instructor-status" }, [statusToggle, statusBody]);

    function currentMedia() {
      if (!media.length) return null;
      return media[((mediaIndex % media.length) + media.length) % media.length];
    }
    function isVideoItem(item) {
      return item?.kind === "video" || item?.media_type === "video";
    }
    function mediaUnlocked() {
      return !!(liveState.playing || liveState.sub_ready);
    }
    function showMedia() {
      if (!mediaUnlocked()) {
        stage.replaceChildren();
        return;
      }
      stage.replaceChildren();
      const item = currentMedia();
      if (!item) return;
      const attachVideo = (video) => {
        applyVideoAudio(video);
        video.loop = false;
        video.autoplay = false;
        video.removeAttribute("autoplay");
        video.removeAttribute("loop");
        video.addEventListener("ended", () => {
          video.pause?.();
          onNaturalEnd();
        });
        stage.appendChild(video);
        const holding = !!(liveState.paused || root.classList.contains("instructor-paused"));
        if (!holding) video.play?.().catch(() => {});
      };
      if (item.url && item.url.startsWith("vault:")) {
        const src = vaultBlob(item);
        if (isVideoItem(item) && src.startsWith("data:video")) {
          const video = el("video", { className: "instructor-media", playsinline: "true" });
          video.src = src;
          video.setAttribute("playsinline", "");
          video.playsInline = true;
          attachVideo(video);
        } else {
          stage.appendChild(el("img", { className: "instructor-media", alt: item.name || "media", src }));
        }
        return;
      }
      const href = mediaSrc(item);
      if (!href) return;
      if (isVideoItem(item)) {
        const video = el("video", { className: "instructor-media", playsinline: "true" });
        video.src = href;
        video.setAttribute("playsinline", "");
        video.playsInline = true;
        attachVideo(video);
      } else {
        stage.appendChild(el("img", { className: "instructor-media", alt: item.name || "media", src: href }));
      }
      attachInstructorCensor();
    }
    let instructorCensor = null;
    let instructorCensorStatus = null;
    async function attachInstructorCensor() {
      if (isDom) return;
      const apiCensor = global.UbetraCensor;
      if (!apiCensor?.startDisplayCensor) return;
      if (!instructorCensorStatus) {
        instructorCensorStatus = el("p", { className: "video-censor-status" }, "Smart censor: loading…");
        stageWrap.appendChild(instructorCensorStatus);
      }
      try {
        const mode = await apiCensor.currentMlCensorMode(dynamicId);
        if (!apiCensor.shouldEnableSubCensor(mode)) {
          instructorCensorStatus.textContent = mode === "off" ? "Smart censor: off" : "Smart censor: unavailable on this device";
          instructorCensor?.stop?.();
          instructorCensor = null;
          return;
        }
        if (instructorCensor) return;
        instructorCensor = apiCensor.startDisplayCensor(null, {
          sourceFn: () => stage.querySelector("video.instructor-media, img.instructor-media, video, img"),
          enabledFn: () => overlayOpen && !closed,
          onStatus: ({ state, reason }) => {
            if (!instructorCensorStatus) return;
            if (state === "loading") instructorCensorStatus.textContent = "Smart censor: loading…";
            else if (state === "active") instructorCensorStatus.textContent = `Smart censor: active${reason ? ` — ${reason}` : ""}`;
            else instructorCensorStatus.textContent = `Smart censor: unavailable${reason ? ` — ${reason}` : ""}`;
          },
        });
        stageWrap.appendChild(instructorCensor.canvas);
      } catch (err) {
        instructorCensorStatus.textContent = `Smart censor: unavailable — ${err?.message || "could not start"}`;
      }
    }
    let endBusy = false;
    let advanceHoldUntil = 0;
    async function onNaturalEnd() {
      if (endBusy || closed || !mediaUnlocked()) return;
      if (root.classList.contains("instructor-paused") || liveState.paused) return;
      endBusy = true;
      try {
        if (isDom && Number(liveState.media_loops || 0) > 0) {
          const slide = Number(config.slide_duration || 10) * 1000;
          await patchLive({ consume_loop: true, media_until: Date.now() + slide });
          return;
        }
        await requestAdvance("ended");
      } finally {
        endBusy = false;
      }
    }
    async function requestAdvance(reason) {
      if (closed || !mediaUnlocked()) return;
      if (reason !== "nav" && (holdSlide || root.classList.contains("instructor-paused") || liveState.paused)) return;
      if (reason !== "nav" && Date.now() < advanceHoldUntil) return;
      if (reason !== "nav" && advanceSentSeq === lastMediaSeq) return;
      const sent = lastMediaSeq;
      advanceSentSeq = sent;
      const live = await patchLive({ advance_media: true, expect_seq: sent });
      const moved = !!live && Number(live.media_seq || 0) !== sent;
      if (!moved) {
        advanceSentSeq = -1;
        advanceHoldUntil = Date.now() + 1500;
      }
    }
    async function requestPrev() {
      if (closed || !media.length || !mediaUnlocked()) return;
      const idx = (mediaIndex - 1 + media.length) % media.length;
      await patchLive({ media_index: idx });
    }
    function maybeAdvanceImage(live) {
      if (!isDom || !mediaUnlocked()) return;
      const item = currentMedia();
      if (!item || isVideoItem(item)) return;
      const until = Number(live?.media_until || liveState.media_until || 0);
      if (!until || Date.now() <= until) return;
      onNaturalEnd();
    }

    const bookmarkBtn = el("button", { type: "button", className: "instructor-icon-btn is-toggle", title: "Hold this slide" }, "🔖");
    bookmarkBtn.addEventListener("click", () => {
      holdSlide = !holdSlide;
      bookmarkBtn.classList.toggle("on", holdSlide);
      bookmarkBtn.classList.toggle("is-on", holdSlide);
    });
    const playBtn = el("button", { type: "button", className: "instructor-nav-btn is-toggle", title: "Play or pause media" }, "Play");
    const loopBtn = el("button", { type: "button", className: "instructor-nav-btn is-toggle", title: "Loop this media" }, "Loop");
    const prevBtn = el("button", { type: "button", className: "instructor-nav-btn", title: "Previous" }, "⏮");
    const nextBtn = el("button", { type: "button", className: "instructor-nav-btn", title: "Next" }, "⏭");
    function paintTransport() {
      const playingMedia = !root.classList.contains("instructor-paused") && !liveState.paused;
      playBtn.textContent = playingMedia ? "Pause" : "Play";
      playBtn.classList.toggle("is-on", playingMedia);
      const loops = Number(liveState.media_loops || 0);
      loopBtn.textContent = loops ? `Loop ${loops}` : "Loop";
      loopBtn.classList.toggle("is-on", loops > 0);
      redBtn.classList.toggle("is-on", !!liveState.red_light);
      zoomBtn.classList.toggle("is-on", !!hud.zoom);
    }
    playBtn.addEventListener("click", () => {
      const pausing = !root.classList.contains("instructor-paused") && !liveState.paused;
      const body = { paused: pausing };
      if (!pausing) body.media_until = Date.now() + Number(config.slide_duration || 10) * 1000;
      patchLive(body);
    });
    loopBtn.addEventListener("click", () => {
      const next = Math.min(99, Number(liveState.media_loops || 0) + 1);
      patchLive({ media_loops: next });
    });
    prevBtn.addEventListener("click", () => requestPrev());
    nextBtn.addEventListener("click", () => requestAdvance("nav"));
    const zoomBtn = el("button", { type: "button", className: "instructor-icon-btn instructor-zoom-btn hidden", title: "Zoom stage" }, "Zoom");
    if (isDom) zoomBtn.classList.remove("hidden");
    zoomBtn.classList.add("is-toggle");
    zoomBtn.addEventListener("click", () => setHudFlag("zoom", !hud.zoom));
    const exitBtn = el("button", { type: "button", className: "instructor-exit-btn", title: "Exit" }, "Exit");
    const fullBtn = el("button", { type: "button", className: "instructor-icon-btn", title: "Fullscreen" }, "⛶");
    fullBtn.addEventListener("click", () => {
      if (document.fullscreenElement) document.exitFullscreen?.();
      else root.requestFullscreen?.().catch(() => {});
    });
    const nav = el("div", { className: "instructor-nav" }, isDom
      ? [playBtn, loopBtn, prevBtn, nextBtn, bookmarkBtn, zoomBtn, exitBtn, fullBtn]
      : [bookmarkBtn, exitBtn, fullBtn]);
    if (isDom) {
      statusBody.appendChild(persistent);
      statusBody.appendChild(beatCtl);
      statusBody.appendChild(nav);
    }

    const split = el("div", { className: "instructor-split" }, [camPane, stageWrap]);
    const sidebar = isDom
      ? el("aside", { className: "instructor-sidebar" }, [statusPanel])
      : el("div", { className: "instructor-hud-top" }, [
        el("div", { className: "instructor-hud-left" }, [statusPanel, persistent]),
        nav,
      ]);

    const root = el("div", {
      className: `instructor-overlay${isDom ? " is-dom" : ""}${hud.zoom ? " is-zoom" : ""}${isDom && !hud.statusOpen ? " is-sidebar-collapsed" : ""}`,
      role: "dialog",
      "aria-label": controllerName,
    }, [
      sidebar,
      split,
      instruction,
      triggers,
      playDock,
      tapBtn,
      beatLane,
      ...(isDom ? [] : [beatCtl]),
      empty,
      blocked,
    ]);
    document.body.appendChild(root);
    root.addEventListener("pointerdown", () => unlockInstructorAudio(), { passive: true });
    root.addEventListener("click", (event) => {
      const btn = event.target.closest?.("button");
      if (!btn || !root.contains(btn)) return;
      try { navigator.vibrate?.(15); } catch { /* ignore */ }
      if (btn.classList.contains("is-toggle")) return;
      btn.classList.remove("is-pulse");
      void btn.offsetWidth;
      btn.classList.add("is-pulse");
    });
    root.addEventListener("change", (event) => {
      if (!event.target.closest?.(".instructor-switch")) return;
      try { navigator.vibrate?.(15); } catch { /* ignore */ }
    });

    audio.setPulse(() => {
      beatLane.classList.remove("tick");
      void beatLane.offsetWidth;
      beatLane.classList.add("tick");
    });
    audio.setHud(hud);
    const startSpeed = Number(liveState.beat_speed) || (speedMin + speedMax) / 2;
    lastLiveBeat = startSpeed;
    audio.setSpeed(startSpeed, liveState.beat_epoch_ms);
    audio.resume();
    paintBeatHud();
    function beatLoop() {
      if (closed) return;
      syncBeatLane();
      beatRaf = requestAnimationFrame(beatLoop);
    }
    beatRaf = requestAnimationFrame(beatLoop);

    function setSpeed(next) {
      const value = audio.setSpeed(clamp(next, 0.1, 8));
      paintBeatHud();
      return value;
    }
    function setStyle(id) {
      status.style = id;
      paintStats();
    }
    function allowedGrips() {
      const raw = (config.grips || []).map(Number).filter((n) => n >= 0 && n <= 6);
      return raw.length ? raw : [0, 1, 2, 3, 4, 5, 6];
    }
    function setGrip(next) {
      const allowed = allowedGrips();
      const value = allowed.includes(Number(next)) ? Number(next) : allowed[0];
      status.grip = value;
      paintStats();
      return value;
    }
    let freeStroke = false;
    let edgeAwait = null;
    let edgeOpen = false;
    let holdingEdge = false;
    let lastSpeedNudge = Date.now();
    let lastGripNudge = Date.now();
    let lastStyleNudge = Date.now();
    let paceBaseline = (speedMin + speedMax) / 2;
    let lastBaselineAt = Date.now();
    function playPaused() {
      return !!liveState.paused || root.classList.contains("instructor-paused");
    }
    function paintPlayDock() {
      const show = !isDom && playing && !liveState.red_light && !playPaused() && !triggers.children.length
        && !(commandBusy && root.classList.contains("is-quiet"));
      playDock.classList.toggle("hidden", !show);
      const off = handsAreOff();
      edgeNowBtn.disabled = off || holdingEdge;
      stopBtn.disabled = off;
    }
    function nudgeSpeed(next) {
      const value = setSpeed(clamp(next, speedMin, Math.max(speedMin, speedMax)));
      patchLive({ beat_speed: value });
      return value;
    }
    function activeStrokeStyles() {
      const checked = STROKE_STYLES.filter((id) => tasks.includes(id));
      return checked.length ? checked : STROKE_STYLES.slice();
    }
    function paceWord() {
      const speed = audio.getSpeed();
      const mid = (speedMin + speedMax) / 2;
      if (speed >= mid * 1.2) return "Faster.";
      if (speed <= mid * 0.85) return "Slower.";
      return "Steady pace.";
    }
    function playCue() {
      const style = STYLE_CUES[status.style] || "Stroke.";
      const grip = (GRIP_LABELS[status.grip] || "Normal").toLowerCase();
      return `${paceWord()} ${style} Grip: ${grip}.`;
    }
    function freshSpeed() {
      const slow = clamp(speedMin * 2, speedMin, speedMax);
      const fast = clamp(speedMax / 1.4, speedMin, speedMax);
      const lo = Math.min(slow, fast);
      const hi = Math.max(slow, fast);
      return lo + Math.random() * Math.max(0.05, hi - lo);
    }
    function resumeChanged() {
      const pool = activeStrokeStyles().filter((id) => id !== status.style);
      const style = pick(pool.length ? pool : activeStrokeStyles());
      setStyle(style);
      nudgeSpeed(freshSpeed());
      setBeatQuiet(false);
      freeStroke = true;
      const now = Date.now();
      lastSpeedNudge = now;
      lastGripNudge = now;
      lastStyleNudge = now;
      return style;
    }
    function resumeStroke() {
      resumeChanged();
      notice(`Start stroking again. ${playCue()}`, 4000, true);
    }
    function tickPaceBaseline() {
      if (Date.now() - lastBaselineAt < 60000) return;
      lastBaselineAt = Date.now();
      const span = Math.max(60000, endAt.t - started);
      const t = clamp((Date.now() - started) / span, 0, 1);
      paceBaseline = speedMin + (speedMax - speedMin) * t;
    }
    function biasedNudge() {
      tickPaceBaseline();
      const current = audio.getSpeed();
      const adj = (paceBaseline - current) / Math.max(0.05, speedMax);
      const weight = clamp(0.5 * (1 + adj), 0.08, 0.92);
      const decrease = Math.random() >= weight;
      nudgeSpeed(current * (decrease ? 0.9 : 1.1));
    }
    function handsAreOff() {
      return status.style === "handsOff" && root.classList.contains("is-quiet");
    }
    async function recover(my, line, ms) {
      cooldownUntil = Date.now() + ms;
      freeStroke = false;
      return runFor(line, ms, my, { silence: true, style: "handsOff" });
    }
    async function forcedEdge() {
      if (isDom || !playing || closed || liveState.red_light || playPaused() || handsAreOff() || edgeOpen || holdingEdge) return;
      const my = ++gen;
      edgeOpen = true;
      edgeAwait = null;
      commandBusy = false;
      freeStroke = false;
      if (actionTimer) clearTimeout(actionTimer);
      setTriggers([]);
      status.edges += 1;
      paintStats();
      setSpeed(speedMax);
      try {
        const outcome = await stayOnEdge(my);
        if (cancelled(my) || outcome === "cancel") return;
        if (outcome === "bail") await edgeFailCooldown(my);
        else {
          await dareTouch(my);
          if (cancelled(my)) return;
          resumeStroke();
          if (playing) scheduleAction();
        }
      } finally {
        edgeOpen = false;
        paintPlayDock();
      }
    }
    async function forcedStop() {
      if (isDom || !playing || closed || liveState.red_light || playPaused() || handsAreOff()) return;
      const my = ++gen;
      edgeAwait = null;
      edgeOpen = false;
      commandBusy = false;
      freeStroke = false;
      if (actionTimer) clearTimeout(actionTimer);
      setTriggers([]);
      const ms = Math.max(8000, Math.min(Number(config.edge_cooldown || 10) * 1000, 20000));
      const ok = await recover(my, "Don't you dare touch.", ms);
      if (!ok || cancelled(my)) return;
      resumeStroke();
      if (playing) scheduleAction();
    }
    function onEdgePressed() {
      if (isDom || !playing || closed || liveState.red_light || playPaused() || handsAreOff()) return;
      if (edgeAwait) {
        const fn = edgeAwait;
        edgeAwait = null;
        fn();
        return;
      }
      if (edgeOpen || holdingEdge) return;
      forcedEdge();
    }
    edgeNowBtn.addEventListener("click", () => onEdgePressed());
    stopBtn.addEventListener("click", () => { forcedStop(); });
    function stepGrip(dir) {
      const allowed = allowedGrips();
      const idx = Math.max(0, allowed.indexOf(status.grip));
      const next = setGrip(allowed[(idx + dir + allowed.length) % allowed.length]);
      patchLive({ grip: next });
    }
    gripMinus.addEventListener("click", () => stepGrip(-1));
    gripPlus.addEventListener("click", () => stepGrip(1));
    function mediaEl() {
      return stage.querySelector("video, img");
    }
    function setTriggers(items) {
      triggers.replaceChildren();
      (items || []).forEach((item) => {
        const btn = el("button", { type: "button", className: item.primary ? "instructor-go" : "instructor-go instructor-go-alt" }, item.label);
        btn.addEventListener("click", () => item.onClick());
        triggers.appendChild(btn);
      });
      paintPlayDock();
    }
    let lastScriptSent = "";
    function publishScript(text, stroke) {
      if (isDom) return;
      const body = {};
      if (text != null) {
        const line = String(text).replace(/\s+\d+s$/, "").trim();
        if (line && line !== lastScriptSent) {
          lastScriptSent = line;
          body.script_text = line.slice(0, 160);
        }
      }
      if (typeof stroke === "boolean") body.script_stroke = stroke;
      if (!Object.keys(body).length) return;
      api(`/dynamics/${dynamicId}/instructor/live`, {
        method: "PATCH",
        body: JSON.stringify(body),
      }).catch(() => {});
    }
    function notice(text, durationMs, stroke) {
      instructionText.textContent = text;
      publishScript(text, stroke);
      progress.style.transition = "none";
      progress.style.width = durationMs > 0 ? "100%" : "0";
      void progress.offsetWidth;
      if (durationMs > 0) {
        progress.style.transition = `width ${durationMs}ms linear`;
        progress.style.width = "0";
      }
    }
    function cancelled(my) {
      return closed || my !== gen;
    }
    function sleep(ms, my) {
      return new Promise((resolve) => {
        let left = ms;
        const step = () => {
          if (cancelled(my)) {
            resolve(false);
            return;
          }
          if (liveState.red_light || (!isDom && liveState.paused)) {
            setTimeout(step, 200);
            return;
          }
          if (left <= 0) {
            resolve(true);
            return;
          }
          const slice = Math.min(200, left);
          left -= slice;
          setTimeout(step, slice);
        };
        step();
      });
    }
    function setBeatQuiet(on) {
      root.classList.toggle("is-quiet", !!on);
      const hold = !!on || !!liveState.red_light;
      audio.mute(hold);
      beatLane.classList.toggle("is-quiet", hold);
      beatLane.classList.toggle("hidden", !!liveState.red_light || !hud.beatMeter);
    }
    async function runFor(text, ms, my, extras = {}) {
      notice(text, ms);
      if (extras.speed != null) setSpeed(extras.speed);
      if (extras.style) setStyle(extras.style);
      if (extras.grip != null) setGrip(extras.grip);
      const clockToken = (extras.silence || extras.clock) ? armClock(Date.now() + ms, extras.clock || "cooldown") : null;
      if (extras.silence) setBeatQuiet(true);
      const ok = await sleep(ms, my);
      if (extras.silence && ok) setBeatQuiet(false);
      if (clockToken != null) clearClock(clockToken);
      return ok;
    }
    async function countdown(text, ms, my, stop, kind = "edge") {
      if (!(ms > 0) || cancelled(my)) return !cancelled(my);
      const end = Date.now() + ms;
      const clockToken = armClock(end, kind);
      progress.style.transition = "none";
      progress.style.width = "100%";
      void progress.offsetWidth;
      progress.style.transition = `width ${ms}ms linear`;
      progress.style.width = "0";
      while (!cancelled(my) && !(stop && stop()) && Date.now() < end) {
        const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
        instructionText.textContent = riderShowing ? text : `${text} ${left}s`;
        await sleep(200, my);
      }
      clearClock(clockToken);
      return !cancelled(my) && !(stop && stop());
    }
    function waitFor(text, label) {
      const my = gen;
      return new Promise((resolve) => {
        notice(text, 0);
        let done = false;
        const finish = (value) => {
          if (done) return;
          done = true;
          if (value) setTriggers([]);
          resolve(!!value);
        };
        setTriggers([{
          label: label || "Done",
          primary: true,
          onClick: () => finish(true),
        }]);
        const poll = () => {
          if (done) return;
          if (my !== gen || closed) {
            finish(false);
            return;
          }
          setTimeout(poll, 200);
        };
        setTimeout(poll, 200);
      });
    }

    async function doTask(id, my, overrideMs = 0, setupDone = false) {
      const dur = () => overrideMs || randInt(5, 30) * 1000;
      const timed = () => overrideMs || taskSeconds(id, config) * 1000;
      const base = audio.getSpeed();
      const setup = taskSetup(id);
      if (setup && !setupDone) {
        freeStroke = false;
        publishScript(null, false);
        setBeatQuiet(true);
        const ready = await waitFor(setup.setup, setup.button);
        if (!ready || cancelled(my)) return;
      }
      const quietTask = !taskBeatOn(id);
      freeStroke = false;
      publishScript(null, !quietTask);
      setBeatQuiet(quietTask);
      try {
      if (id === "doubleStrokes") {
        await runFor("Double your stroke speed!", dur(), my, { speed: base * 2 });
        if (!cancelled(my)) setSpeed(base);
        return;
      }
      if (id === "halvedStrokes") {
        await runFor("Half speed.", dur(), my, { speed: base / 2 });
        if (!cancelled(my)) setSpeed(base);
        return;
      }
      if (id === "teasingStrokes") {
        await runFor("Teasing strokes. Barely there.", dur(), my, { speed: speedMin });
        if (!cancelled(my)) setSpeed(base);
        return;
      }
      if (id === "randomStrokeSpeed" || id === "randomBeat") {
        await runFor("Random stroke speed.", dur(), my, { speed: speedMin + Math.random() * (speedMax - speedMin) });
        return;
      }
      if (id === "accelerationCycles") {
        const steps = 6;
        const step = ((speedMax - speedMin) / steps);
        notice("Acceleration cycle. Faster.", steps * 2500);
        for (let i = 0; i <= steps && !cancelled(my); i += 1) {
          setSpeed(speedMin + step * i);
          await sleep(2500, my);
        }
        if (!cancelled(my)) setSpeed(base);
        return;
      }
      if (id === "redLightGreenLight") {
        await runFor("Red light. Hands off.", randInt(4, 10) * 1000, my, { silence: true, style: "handsOff" });
        if (cancelled(my)) return;
        setBeatQuiet(false);
        publishScript(null, true);
        await runFor("Green light. Stroke.", randInt(6, 14) * 1000, my, { style: config.default_style || "dominant" });
        return;
      }
      if (id === "clusterStrokes") {
        await runFor("Cluster strokes. Fast bursts.", 8000, my, { speed: speedMax });
        if (!cancelled(my)) setSpeed(base);
        return;
      }
      if (id === "gripChallenge") {
        const tight = allowedGrips().slice().sort((a, b) => a - b).pop();
        await runFor("Grip challenge. Squeeze tighter.", dur(), my, { grip: tight });
        if (!cancelled(my)) setGrip(config.initial_grip ?? allowedGrips()[0]);
        return;
      }
      if (id === "handsOff") {
        await runFor(pick(HANDS_OFF_LINES), overrideMs || randInt(8, 18) * 1000, my, { silence: true, style: "handsOff" });
        if (!cancelled(my)) setStyle(config.default_style || "dominant");
        return;
      }
      if (STYLE_LABELS[id]) {
        await runFor(`Stroke style: ${STYLE_LABELS[id]}`, overrideMs || taskSeconds(id, config) * 1000 || dur(), my, { style: id });
        if (!cancelled(my) && overrideMs) setStyle(config.default_style || "dominant");
        return;
      }
      if (id === "nipplesAndStroke") {
        await runFor("Rub your nipples while you stroke.", timed(), my);
        return;
      }
      if (id === "cumEating") {
        await runFor("When this ends, you eat it.", timed() || 6000, my);
        return;
      }
      if (GEAR_TASKS[id]) {
        const gear = GEAR_TASKS[id];
        if (id === "buttplug" || id === "vibratorPlug") status.plug = true;
        if (id === "rubberBands") status.bands += 1;
        if (id === "clothespins") status.pins += 1;
        if (id === "bindCockBalls") status.bound = true;
        paintStats();
        await runFor(gear.run, timed(), my);
        if (cancelled(my)) return;
        if (id === "buttplug" || id === "vibratorPlug") status.plug = false;
        if (id === "bindCockBalls") status.bound = false;
        paintStats();
        if (gear.off) notice(gear.off, 4000);
        return;
      }
      if (SETUP_BREAKS[id]) {
        await runFor(SETUP_BREAKS[id].run, timed(), my, { silence: true });
        return;
      }
      if (id === "breathPlay") {
        await runFor("Hold your breath.", timed(), my, { silence: true });
        if (!cancelled(my)) notice("Breathe.", 2000);
        return;
      }
      if (BREAKS[id]) {
        await runFor(BREAKS[id][0], timed(), my, BEAT_ON_TASKS.has(id) ? {} : { silence: true });
        return;
      }
      const poses = {
        poseKneel: "Kneel",
        poseAllFours: "All fours",
        poseBentOver: "Bent over",
        poseHandsHead: "Hands behind your head",
        posePresent: "Present",
        poseFaceDown: "Face down, ass up",
      };
      if (poses[id]) {
        await runFor(`${poses[id]}. Hold still.`, timed(), my, { silence: true });
        return;
      }
      if (COUNT_TASKS[id]) {
        const reps = Number(config.exercise_reps || 20);
        await waitFor(`${reps} ${COUNT_TASKS[id]}.`, "Done");
        return;
      }
      const custom = id === "smCustom" ? String(config.sm_custom || "").trim() : "";
      if (custom) await waitFor(custom, "Done");
      } finally {
        if (quietTask && !cancelled(my)) {
          setBeatQuiet(false);
          if (playing && !liveState.red_light) notice(playCue(), 0);
        }
      }
    }

    function pickTaskId() {
      const pool = tasks.filter((id) => id !== "cumEating");
      if (!pool.length) return "fullStroke";
      const weighted = [];
      pool.forEach((id) => {
        const w = TASK_WEIGHT[id] || 2;
        for (let i = 0; i < w; i += 1) weighted.push(id);
      });
      return pick(weighted);
    }

    function beltHoldsSub() {
      const belt = liveState.belt;
      if (!belt) return false;
      return belt.hold === "start" || belt.phase === "wait" || belt.phase === "drop";
    }
    async function fireTask() {
      if (isDom || !playing || closed || commandBusy || liveState.red_light || beltHoldsSub()) return;
      if (Date.now() < cooldownUntil) return;
      if (Math.random() * 100 < Number(config.edge_frequency || 0)) {
        beginEdge();
        return;
      }
      const my = ++gen;
      freeStroke = false;
      setTriggers([]);
      await doTask(pickTaskId(), my);
      if (!cancelled(my) && playing) {
        freeStroke = true;
        scheduleAction();
      }
    }

    function scheduleAction() {
      if (actionTimer) clearTimeout(actionTimer);
      if (isDom || !actionSec || liveState.red_light || commandBusy || beltHoldsSub()) return;
      actionTimer = setTimeout(fireTask, actionSec * 1000);
    }

    function inCooldown() {
      return Date.now() < cooldownUntil;
    }

    function stopMedia() {
      stage.querySelectorAll("video").forEach((video) => {
        video.pause?.();
        video.muted = true;
      });
      audio.mute(true);
    }
    function smPool() {
      const group = TASK_GROUPS.find((item) => item.id === "sm");
      const ids = new Set(Object.keys(group?.tasks || {}));
      const pool = (config.tasks || []).filter((id) => ids.has(id));
      if (String(config.sm_custom || "").trim()) pool.push("smCustom");
      return pool;
    }
    function holdMs() {
      const n = Number(config.edge_hold_sec);
      return (Number.isFinite(n) ? n : 10) * 1000;
    }
    function restMs() {
      return Number(config.edge_cooldown || 10) * 1000;
    }
    async function dareTouch(my) {
      const ms = restMs();
      cooldownUntil = Date.now() + Math.max(ms, 0);
      await runFor("Don't you dare touch.", Math.max(ms, 1000), my, { silence: true, style: "handsOff" });
    }
    async function restHandsOff(my) {
      const ms = restMs();
      cooldownUntil = Date.now() + Math.max(ms, 0);
      await runFor("Rest. Hands off.", Math.max(ms, 1000), my, { silence: true, style: "handsOff" });
    }
    async function cantHold(my) {
      const pool = smPool();
      if (!pool.length) {
        await restHandsOff(my);
        return;
      }
      cooldownUntil = Date.now() + 60 * 60 * 1000;
      await doTask(pick(pool), my);
      if (cancelled(my)) return;
      await waitFor("Resume when you're ready.", "Resume");
      cooldownUntil = Date.now();
    }
    async function stayOnEdge(my) {
      let bailed = false;
      holdingEdge = true;
      paintPlayDock();
      setTriggers([{
        label: "I can't hold it",
        onClick: () => { bailed = true; },
      }]);
      const ms = holdMs();
      cooldownUntil = Date.now() + ms;
      try {
        const held = await countdown("Stay there. Don't cum.", ms, my, () => bailed);
        setTriggers([]);
        if (cancelled(my)) return "cancel";
        return held ? "held" : "bail";
      } finally {
        holdingEdge = false;
        paintPlayDock();
      }
    }
    async function edgePunishment(my) {
      const pool = smPool();
      if (!pool.length) {
        await runFor("Too late. Hands off.", Number(config.edge_cooldown || 10) * 1000, my, { silence: true, style: "handsOff" });
        return;
      }
      notice("Too late.", 1200);
      await doTask(pick(pool), my);
    }
    async function beginEdge() {
      if (isDom || inCooldown() || closed) return;
      const my = ++gen;
      freeStroke = false;
      const line = pick(EDGE_LINES);
      setSpeed(speedMax);
      let settled = false;
      const limit = Number(config.edge_limit_sec || 0);
      const deadline = limit > 0 ? Date.now() + limit * 1000 : 0;
      async function resumeAfter() {
        if (cancelled(my)) return;
        edgeAwait = null;
        resumeStroke();
        if (playing) scheduleAction();
      }
      const madeIt = async () => {
        if (settled || cancelled(my)) return;
        settled = true;
        edgeAwait = null;
        status.edges += 1;
        paintStats();
        const outcome = await stayOnEdge(my);
        if (cancelled(my) || outcome === "cancel") return;
        if (outcome === "bail") await edgeFailCooldown(my);
        else await dareTouch(my);
        await resumeAfter();
      };
      const rest = async () => {
        if (settled || cancelled(my)) return;
        settled = true;
        edgeAwait = null;
        setTriggers([]);
        await edgeFailCooldown(my);
      };
      edgeAwait = () => { madeIt(); };
      setTriggers([
        { label: "I'm there", primary: true, onClick: madeIt },
        { label: "I can't hold it", onClick: rest },
      ]);
      if (!deadline) {
        notice(line, 0);
        return;
      }
      const edgeToken = armClock(deadline, "edge");
      while (!settled && !cancelled(my) && Date.now() < deadline) {
        const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
        notice(riderShowing ? line : `${line} ${left}s`, 0);
        await sleep(200, my);
      }
      if (!settled) clearClock(edgeToken);
      if (settled || cancelled(my)) {
        if (cancelled(my)) edgeAwait = null;
        return;
      }
      settled = true;
      edgeAwait = null;
      setTriggers([]);
      await edgeFailCooldown(my);
    }

    async function beginRuin(accidental) {
      if (isDom || inCooldown() || closed) return;
      const my = ++gen;
      notice(pick(RUIN_LINES), 0);
      setTriggers([{
        label: "Ruined",
        primary: true,
        onClick: async () => {
          if (cancelled(my)) return;
          status.ruins += 1;
          paintStats();
          cooldownUntil = Date.now() + Number(config.ruin_cooldown || 20) * 1000;
          await runFor(pick(HANDS_OFF_LINES), Number(config.ruin_cooldown || 20) * 1000, my, { silence: true, style: "handsOff" });
          if (!cancelled(my) && playing && accidental) {
            setStyle(config.default_style || "dominant");
            scheduleAction();
          }
        },
      }]);
    }

    async function edgeFailCooldown(my) {
      const cd = Math.max(5, Number(config.edge_cooldown || 10)) * 1000;
      cooldownUntil = Date.now() + cd;
      notice("Hands off.", 0);
      await runFor("Hands off.", cd, my, { silence: true, style: "handsOff", clock: "cooldown" });
      if (cancelled(my)) return;
      await patchLive({
        command_failed: true,
        reason: "edge",
        at_ms: Date.now(),
        message: "Edge cooldown ended.",
      });
      const until = Date.now() + 20000;
      while (!cancelled(my) && Date.now() < until) {
        const cmd = liveState.command;
        if (cmd && cmd.type === "task" && cmd.id && cmd.id !== lastCommandId) {
          commandBusy = false;
          await handleDomCommand(cmd);
          return;
        }
        if ((liveState.script_text || "") === "Resume.") break;
        await sleep(300, my);
      }
      if (!cancelled(my) && playing) {
        resumeStroke();
        scheduleAction();
      }
    }

    async function handleDomCommand(cmd) {
      if (isDom || !cmd || commandBusy) return;
      if (cmd.id && cmd.id === lastCommandId) return;
      lastCommandId = cmd.id || "";
      if (cmd.type === "task") {
        commandBusy = true;
        const my = ++gen;
        notice(cmd.label || "Do this.", 0);
        const span = Number(cmd.deadline_ms || 0) - Number(cmd.issued_ms || 0);
        armRiderClock(span);
        await doTask(cmd.task || "smCustom", my, span > 0 ? span : 0, true);
        if (!cancelled(my)) {
          await patchLive({ command_ack: true, at_ms: Date.now(), message: cmd.label || "Done" });
        }
        commandBusy = false;
        if (!cancelled(my) && playing && !liveState.red_light && !beltHoldsSub() && liveState.belt?.phase !== "ride") scheduleAction();
        return;
      }
      commandBusy = true;
      const my = ++gen;
      freeStroke = false;
      edgeAwait = null;
      const kind = cmd.type === "orgasm" ? "orgasm" : cmd.type === "edge" ? "edge" : "ruin";
      const line = pick(kind === "edge" ? EDGE_LINES : kind === "orgasm" ? ORGASM_LINES : RUIN_LINES);
      if (kind === "edge") setSpeed(speedMax);
      let settled = false;
      const handsOff = async () => {
        setTriggers([]);
        const cd = Number(kind === "edge" ? config.edge_cooldown || 10 : config.ruin_cooldown || 20) * 1000;
        cooldownUntil = Date.now() + cd;
        notice("Hands off.", 0);
        await runFor("Hands off.", cd, my, { silence: true, style: "handsOff", clock: "cooldown" });
      };
      const finishAck = async () => {
        if (settled || cancelled(my)) return;
        settled = true;
        if (kind === "edge") status.edges += 1;
        else if (kind === "orgasm") status.orgasms += 1;
        else status.ruins += 1;
        paintStats();
        cooldownSent = true;
        await patchLive({ command_ack: true, at_ms: Date.now(), cooldown: true });
        if (kind !== "edge") {
          await handsOff();
          commandBusy = false;
          if (!cancelled(my)) {
            setStyle(config.default_style || "dominant");
            if (playing) scheduleAction();
          }
          return;
        }
        const outcome = await stayOnEdge(my);
        if (cancelled(my) || outcome === "cancel") {
          commandBusy = false;
          return;
        }
        if (outcome === "bail") await edgeFailCooldown(my);
        else await dareTouch(my);
        commandBusy = false;
        if (!cancelled(my) && playing && outcome !== "bail") {
          resumeStroke();
          scheduleAction();
        }
      };
      const failTimeout = async () => {
        if (settled || cancelled(my)) return;
        settled = true;
        setTriggers([]);
        if (kind === "edge") {
          await edgeFailCooldown(my);
          commandBusy = false;
          return;
        }
        cooldownSent = true;
        await patchLive({
          command_failed: true,
          cooldown: true,
          reason: "timeout",
          at_ms: Date.now(),
          message: kind === "orgasm" ? "Orgasm timed out." : "Ruin timed out.",
        });
        await handsOff();
        commandBusy = false;
        if (!cancelled(my) && playing) {
          setStyle(config.default_style || "dominant");
          scheduleAction();
        }
      };
      const edgeButtons = [
        { label: "I'm there", primary: true, onClick: finishAck },
        {
          label: "I can't hold it",
          onClick: async () => {
            if (settled || cancelled(my)) return;
            settled = true;
            setTriggers([]);
            await edgeFailCooldown(my);
            commandBusy = false;
          },
        },
      ];
      if (kind === "edge") edgeAwait = () => { finishAck(); };
      setTriggers(kind === "edge" ? edgeButtons : [{
        label: kind === "orgasm" ? "I came" : "Ruined",
        primary: true,
        onClick: finishAck,
      }]);
      const span = Number(cmd.deadline_ms || 0) - Number(cmd.issued_ms || 0);
      armRiderClock(span);
      const deadline = span > 0 ? Date.now() + span : 0;
      if (deadline > Date.now()) {
        const clockKind = kind === "edge" ? "edge" : "cooldown";
        const clockToken = armClock(deadline, clockKind);
        while (!settled && !cancelled(my) && Date.now() < deadline) {
          const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
          notice(riderShowing ? line : `${line} ${left}s`, 0);
          await sleep(200, my);
        }
        if (!settled) clearClock(clockToken);
        if (!settled && !cancelled(my)) await failTimeout();
      } else {
        notice(line, 0);
      }
    }

    const GROUP_COLOR = {
      style: "#e91e63",
      anal: "#ff9800",
      nipple: "#f48fb1",
      sm: "#e53935",
      poses: "#42a5f5",
      edge: "#d8d8d8",
      ruin: "#a855f7",
      orgasm: "#f4f4f4",
      denial: "#d64545",
    };
    const taskQueue = [];
    let riding = null;
    let ridingPhase = "";
    let waitingStart = false;
    let pumpWanted = false;
    let beltWaitId = "";
    let subBeltHeld = false;
    let subPausedShown = false;
    let textBeforePause = "";
    let subRun = { id: "", until: 0 };
    const taskStack = el("div", { className: "task-stack" });
    const riderLabel = el("span", { className: "task-rider-label" });
    const riderClock = el("span", { className: "task-rider-clock" });
    const taskRider = el("div", { className: "task-rider hidden" }, [riderLabel, riderClock]);
    if (isDom) root.append(taskStack);
    root.append(taskRider);
    function lightChip(color) {
      return color === "#f4f4f4" || color === "#d8d8d8";
    }
    function chipText(item) {
      return item?.seconds ? `${item.label} ${clockText(item.seconds)}` : (item?.label || "");
    }
    function needsReady(item) {
      return !!item && taskNeedsSetup(item.key);
    }
    function beatOn(item) {
      return !!item && (item.stroke || taskBeatOn(item.key));
    }
    function paintTaskStack() {
      taskStack.replaceChildren();
      if (taskQueue.length && !riding && liveState.cooldown) {
        taskStack.appendChild(el("div", { className: "task-stack-note" }, "Waiting for the cooldown"));
      }
      taskQueue.forEach((item, index) => {
        taskStack.appendChild(el("div", {
          className: "task-chip",
          "data-index": String(index),
          title: "Tap to remove",
          style: `border-color:${item.color};color:${item.color === "#f4f4f4" ? "#fff" : item.color}`,
        }, chipText(item)));
      });
    }
    function packItem(item) {
      return {
        id: String(item.id || "").slice(0, 24),
        key: String(item.key || "task").slice(0, 32),
        label: String(item.label || "").slice(0, 48),
        stroke: !!item.stroke,
        color: item.color || "#ffffff",
        seconds: Number(item.seconds) || 0,
      };
    }
    function beltBody() {
      const items = riding ? [packItem(riding)] : [];
      const waiting = needsReady(riding) && (ridingPhase === "drop" || ridingPhase === "wait");
      return {
        rev: Date.now() % 1000000,
        index: 0,
        hold: !riding ? "" : (waiting ? "start" : "run"),
        phase: ridingPhase,
        items,
      };
    }
    function publishBelt(extra) {
      const body = { belt: beltBody() };
      const settingUp = needsReady(riding) && (ridingPhase === "drop" || ridingPhase === "wait");
      body.script_stroke = !riding || ridingPhase === "ride" || (beatOn(riding) && !settingUp);
      if (riding) body.script_text = riding.label;
      if (extra) Object.assign(body, extra);
      return patchLive(body);
    }
    function showRider(item) {
      riderLabel.textContent = item.label;
      riderClock.textContent = item.seconds ? clockText(item.seconds) : "";
      taskRider.style.background = item.color || "#fff";
      taskRider.style.color = lightChip(item.color) ? "#111" : "#fff";
      taskRider.classList.remove("hidden");
      riderShowing = true;
    }
    function hideRider() {
      taskRider.classList.add("hidden");
      setRiderPhase("");
      riderShowing = false;
    }
    function setRiderPhase(phase) {
      taskRider.classList.remove("is-drop", "is-wait", "is-run", "is-riding");
      void taskRider.offsetWidth;
      if (phase) taskRider.classList.add(phase === "ride" ? "is-riding" : `is-${phase}`);
    }
    function armRiderClock(span) {
      const active = liveState.belt?.items?.[0];
      if (isDom || !active || span <= 0) return;
      subRun = { id: active.id, until: Date.now() + span };
    }
    function laneHeld(on) {
      beatLane.classList.toggle("is-held", !!on);
    }
    function finishRide() {
      if (!riding) return;
      riding = null;
      ridingPhase = "";
      waitingStart = false;
      hideRider();
      laneHeld(false);
      paintTaskStack();
      if (!pumpQueue()) publishBelt();
    }
    function returnRide() {
      if (!riding || ridingPhase === "ride") return;
      ridingPhase = "ride";
      riderClock.textContent = "";
      setRiderPhase("ride");
      publishBelt();
    }
    function launchRide() {
      if (!riding || ridingPhase === "run" || ridingPhase === "ride") return;
      waitingStart = false;
      ridingPhase = "run";
      riding.startedAt = Date.now();
      laneHeld(false);
      setRiderPhase("run");
      const extra = {};
      if (riding.command) {
        const cmd = riding.command();
        riding.sentId = cmd.id;
        riding.seen = false;
        extra.command = cmd;
      }
      publishBelt(extra);
    }
    function pumpQueue() {
      if (riding || !taskQueue.length) return false;
      if (liveState.command?.id || liveState.cooldown) {
        pumpWanted = true;
        paintTaskStack();
        return false;
      }
      pumpWanted = false;
      riding = taskQueue.shift();
      ridingPhase = "drop";
      paintTaskStack();
      showRider(riding);
      setRiderPhase("drop");
      laneHeld(needsReady(riding));
      waitingStart = needsReady(riding);
      publishBelt();
      return true;
    }
    function queueItem(item, front = false) {
      const fresh = { id: newCmdId(), ...item };
      if (front) taskQueue.unshift(fresh);
      else taskQueue.push(fresh);
      paintTaskStack();
      if (!riding) pumpQueue();
    }
    taskStack.addEventListener("click", (event) => {
      if (!isDom) return;
      const chip = event.target.closest?.(".task-chip");
      if (!chip) return;
      const index = Number(chip.dataset.index);
      if (!Number.isInteger(index) || index < 0) return;
      taskQueue.splice(index, 1);
      paintTaskStack();
    });
    taskRider.addEventListener("animationend", (event) => {
      if (!isDom || !riding) return;
      if (event.animationName === "task-drop") {
        if (needsReady(riding)) {
          ridingPhase = "wait";
          setRiderPhase("wait");
          publishBelt();
          return;
        }
        launchRide();
        return;
      }
      if (event.animationName === "task-ride") finishRide();
    });
    function tickRider() {
      const now = Date.now();
      if (isDom) {
        if (!riding || ridingPhase !== "run") return;
        const left = riding.seconds ? Math.ceil((riding.startedAt + riding.seconds * 1000 - now) / 1000) : 0;
        riderClock.textContent = left > 0 ? clockText(left) : "";
        if (riding.sentId) {
          if (liveState.command?.id === riding.sentId) riding.seen = true;
          else if (riding.seen) {
            returnRide();
            return;
          }
        }
        if (now - riding.startedAt > (riding.seconds || 300) * 1000 + 30000) returnRide();
        return;
      }
      if (!riderShowing || !taskRider.classList.contains("is-run")) return;
      const until = subRun.until > now ? subRun.until : (phaseClock && phaseClock.until > now ? phaseClock.until : 0);
      const left = until > now ? Math.ceil((until - now) / 1000) : 0;
      riderClock.textContent = left ? clockText(left) : "";
    }
    function commandMenu() {
      const box = el("div", { className: "instructor-command-menu" });
      const add = (label, color, onClick, solid) => {
        const btn = el("button", {
          type: "button",
          className: `instructor-dom-btn${solid ? " is-solid" : ""}`,
          style: solid
            ? `background:${color};color:${color === "#f4f4f4" || color === "#d8d8d8" ? "#111" : "#fff"};border-color:${color}`
            : `border-color:${color};color:${color}`,
        }, label);
        btn.addEventListener("click", onClick);
        box.appendChild(btn);
      };
      TASK_GROUPS.forEach((group) => {
        const color = GROUP_COLOR[group.id] || "#fff";
        const head = el("div", { className: "instructor-command-group", style: `color:${color}` }, group.label);
        box.appendChild(head);
        Object.entries(group.tasks).forEach(([id, label]) => {
          add(label, color, () => {
            const seconds = taskSeconds(id, config);
            queueItem({
              label,
              color,
              stroke: taskKind(id) === "stroke",
              key: id,
              seconds,
              command: () => {
                const now = Date.now();
                return { type: "task", task: id, label, id: newCmdId(), issued_ms: now, deadline_ms: seconds ? now + seconds * 1000 : 0 };
              },
            });
          });
        });
      });
      const custom = String(config.sm_custom || "").trim();
      if (custom) add(custom, GROUP_COLOR.sm, () => queueItem({
        label: custom, color: GROUP_COLOR.sm, stroke: false, key: "smCustom",
        command: () => ({ type: "task", task: "smCustom", label: custom, id: newCmdId(), issued_ms: Date.now(), deadline_ms: 0 }),
      }));
      return el("details", { className: "instructor-fold instructor-command-fold" }, [
        el("summary", {}, "Commands"),
        box,
      ]);
    }
    if (isDom) statusBody.appendChild(commandMenu());
    function showEdgePunishments() {
      root.querySelector(".instructor-punish")?.remove();
      const panel = el("div", { className: "instructor-punish card stack" }, [
        el("strong", {}, "Hands-off is over. A quick punishment?"),
      ]);
      const close = () => panel.remove();
      EDGE_PUNISHMENTS.forEach(([id, label]) => {
        const btn = el("button", { type: "button", className: "solid-btn" }, label);
        btn.addEventListener("click", () => {
          close();
          const seconds = taskSeconds(id, config);
          queueItem({
            label,
            color: GROUP_COLOR.sm,
            stroke: false,
            key: id,
            seconds,
            command: () => {
              const now = Date.now();
              return { type: "task", task: id, label, id: newCmdId(), issued_ms: now, deadline_ms: seconds ? now + seconds * 1000 : 0 };
            },
          }, true);
        });
        panel.appendChild(btn);
      });
      const none = el("button", { type: "button", className: "ghost-btn" }, "None");
      none.addEventListener("click", () => {
        close();
        patchLive({ script_text: "Resume." });
      });
      panel.appendChild(none);
      root.appendChild(panel);
      setTimeout(() => {
        if (panel.isConnected) {
          close();
          patchLive({ script_text: "Resume." });
        }
      }, 20000);
    }

    async function finale() {
      if (isDom) return;
      playing = false;
      if (actionTimer) clearTimeout(actionTimer);
      const my = ++gen;
      const needEdges = Number(config.minimum_edges || 0);
      if (status.edges < needEdges) {
        notice(`Minimum edges: ${needEdges}. Edge again.`, 0);
        playing = true;
        beginEdge();
        endAt.t = Date.now() + 20000;
        return;
      }
      const plan = orgasmPlan(config.ending_marbles);
      let orgasmCount = plan.orgasms;
      let torture = !!config.post_orgasm_torture && orgasmCount === 1;
      if (orgasmCount >= 2) {
        if (config.orgasm_choice === "one_pot") {
          orgasmCount = 1;
          torture = true;
        } else {
          torture = false;
        }
      }
      async function oneOrgasm() {
        status.orgasms += 1;
        paintStats();
        await waitFor("Cum. Now.", "Finished");
        if (cancelled(my) || !torture) return;
        const pot = randInt(Number(config.pot_min || 10), Number(config.pot_max || 90)) * 1000;
        await runFor("Keep going. Post-orgasm torture.", pot, my, { speed: speedMax });
      }
      async function anotherMarble() {
        await new Promise((resolve) => {
          notice("you have another marble ;-)", 0);
          setTriggers([{ label: "Continue", primary: true, onClick: () => resolve() }]);
        });
        setTriggers([]);
      }
      async function eatIfNeeded(afterOrgasm) {
        if (!afterOrgasm || !tasks.includes("cumEating") || cancelled(my)) return;
        await waitFor("Eat it.", "Done");
      }
      if (!plan.empty) {
        if (plan.denials > 0 && !cancelled(my)) {
          if (config.allow_milking) {
            await runMilkingAttempts(my, plan.denials, plan);
          } else {
            setBeatQuiet(true);
            publishScript(null, false);
            for (let i = 0; i < plan.denials && !cancelled(my); i += 1) {
              await waitFor(pick(DENY_LINES), plan.denials > 1 ? `Denial ${i + 1}/${plan.denials}` : "Stopped");
              if (i < plan.denials - 1 || plan.ruins > 0 || orgasmCount > 0) await anotherMarble();
            }
            setBeatQuiet(false);
          }
        }
        if (!plan.denial && !cancelled(my)) {
          for (let i = 0; i < plan.ruins && !cancelled(my); i += 1) {
            await waitFor(pick(RUIN_LINES), plan.ruins > 1 ? `Ruined ${i + 1}/${plan.ruins}` : "Ruined");
            status.ruins += 1;
            paintStats();
          }
          for (let i = 0; i < orgasmCount && !cancelled(my); i += 1) {
            if (orgasmCount > 1) notice(`Orgasm ${i + 1} of ${orgasmCount}.`, 0);
            await oneOrgasm();
          }
          await eatIfNeeded(orgasmCount > 0);
        }
      } else {
        const o = Number(config.finale_orgasm || 0);
        const d = Number(config.finale_denied || 0);
        const r = Number(config.finale_ruined || 0);
        const roll = Math.random() * Math.max(1, o + d + r);
        let mode = "denied";
        if (roll < o) mode = "orgasm";
        else if (roll < o + r) mode = "ruined";
        if (mode === "orgasm") await oneOrgasm();
        else if (mode === "ruined") {
          await waitFor(pick(RUIN_LINES), "Ruined");
          status.ruins += 1;
          paintStats();
        } else await waitFor(pick(DENY_LINES), "Stopped");
        await eatIfNeeded(mode === "orgasm");
      }
      if (cancelled(my)) return;
      await patchLive({ force_end: true, last_game: gameReport(false) });
      shutdown({ endSession: false });
    }

    function paintPauseMark() {
      let mark = stageWrap.querySelector(".instructor-pause-mark");
      const show = root.classList.contains("instructor-paused");
      if (show && !mark) {
        mark = el("div", { className: "instructor-pause-mark", "aria-hidden": "true" });
        mark.innerHTML = '<svg viewBox="0 0 24 24" width="88" height="88" fill="currentColor"><rect x="5" y="3" width="5" height="18" rx="1.2"/><rect x="14" y="3" width="5" height="18" rx="1.2"/></svg>';
        stageWrap.appendChild(mark);
      } else if (!show && mark) {
        mark.remove();
      }
    }
    async function runMilkingAttempts(my, count, plan) {
      setBeatQuiet(true);
      publishScript(null, false);
      const secs = Math.max(60, Number(config.opening_milk_sec) || 300);
      for (let i = 0; i < count && !cancelled(my); i += 1) {
        const end = Date.now() + secs * 1000;
        const clockToken = armClock(end, "cooldown");
        setTriggers([]);
        const which = count > 1 ? `Milking ${i + 1} of ${count}. ` : "Milking. ";
        while (!cancelled(my) && Date.now() < end) {
          const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
          instructionText.textContent = `${which}Toys only. Do not touch your cock. ${left}s`;
          await sleep(250, my);
        }
        clearClock(clockToken);
        if (cancelled(my)) return;
        stopMedia();
        const milked = await new Promise((resolve) => {
          notice("Stop now. Lock back up.", 0);
          setTriggers([
            { label: "I milked", primary: true, onClick: () => resolve(true) },
            { label: "Nothing came out", onClick: () => resolve(false) },
          ]);
        });
        if (cancelled(my)) return;
        showToast(milked ? "Milked." : "Nothing came out.");
        const another = i < count - 1 || plan.orgasms > 0 || plan.ruins > 0;
        if (another) {
          await new Promise((resolve) => {
            notice("you have another marble ;-)", 0);
            setTriggers([{ label: "Continue", primary: true, onClick: () => resolve() }]);
          });
          setTriggers([]);
        }
      }
      setBeatQuiet(false);
    }
    async function beginStroke(remainMs) {
      gen += 1;
      playing = true;
      endAt.t = Date.now() + (remainMs > 0 ? remainMs : durationMin * 60000);
      setSpeed(Number(liveState.beat_speed) || (speedMin + speedMax) / 2);
      setStyle(config.default_style || "dominant");
      setTriggers([]);
      freeStroke = true;
      const now = Date.now();
      lastSpeedNudge = now;
      lastGripNudge = now;
      lastStyleNudge = now;
      lastBaselineAt = now;
      paceBaseline = (speedMin + speedMax) / 2;
      paintPlayDock();
      notice("Stroke to the beat.", 4000, true);
      if (!liveState.red_light) setBeatQuiet(false);
      scheduleAction();
    }
    async function startPlay() {
      if (isDom) return;
      await beginStroke(0);
    }
    async function resumeFromAway() {
      const remain = Number(liveState.game_remain_ms || 0);
      const wasPlaying = !!(liveState.sub_ready || liveState.playing || remain > 0);
      await patchLive({ sub_away: false, paused: wasPlaying ? false : !!liveState.paused, game_remain_ms: 0 });
      if (!wasPlaying) {
        setTriggers(startTriggers());
        notice("Warm up, or start when you're ready.", 0);
        return;
      }
      await beginStroke(remain);
    }

    async function warmup() {
      await patchLive({ playing: true });
      const my = ++gen;
      setSpeed(0.5);
      if (!(await runFor("Warming up", 30000, my, { speed: 0.5 }))) return;
      if (!(await runFor("Warming up", 60000, my, { speed: 1 }))) return;
      setSpeed(0.75);
      notice("When you're ready…", 0);
      setTriggers(startTriggers());
    }

    function startTriggers() {
      return [
        { label: "WARM UP", onClick: warmup },
        {
          label: "I'M READY!",
          primary: true,
          onClick: async () => {
            await patchLive({ sub_ready: true, playing: true });
            startPlay();
          },
        },
      ];
    }

    if (isDom) {
      ruinBtn.addEventListener("click", () => {
        if (ruinBtn.disabled) return;
        const seconds = Number(ruinTime.input.value) || 20;
        queueItem({
          label: "Ruin", color: "#a855f7", stroke: true, seconds, key: "ruin",
          command: () => ({ type: "ruin", id: newCmdId(), issued_ms: Date.now(), deadline_ms: Date.now() + seconds * 1000 }),
        });
      });
      orgasmBtn.addEventListener("click", () => {
        if (orgasmBtn.disabled) return;
        const seconds = Number(orgasmTime.input.value) || 20;
        queueItem({
          label: "Orgasm", color: "#f4f4f4", stroke: true, seconds, key: "orgasm",
          command: () => ({ type: "orgasm", id: newCmdId(), issued_ms: Date.now(), deadline_ms: Date.now() + seconds * 1000 }),
        });
      });
      edgeBtn.addEventListener("click", () => {
        const seconds = Number(edgeTime.input.value) || 20;
        queueItem({
          label: "Edge", color: "#d8d8d8", stroke: true, seconds, key: "edge",
          command: () => ({ type: "edge", id: newCmdId(), issued_ms: Date.now(), deadline_ms: Date.now() + seconds * 1000 }),
        });
      });
      denialBtn.addEventListener("click", () => {
        const seconds = Number(denialTime.input.value) || 20;
        queueItem({
          label: "Denial", color: "#d64545", stroke: false, seconds, key: "handsOff",
          command: () => ({ type: "task", task: "handsOff", label: "Denial. Hands off.", id: newCmdId(), issued_ms: Date.now(), deadline_ms: Date.now() + seconds * 1000 }),
        });
      });
    }

    async function patchLive(body) {
      try {
        const live = await api(`/dynamics/${dynamicId}/instructor/live`, {
          method: "PATCH",
          body: JSON.stringify(body),
        });
        applyIncomingLive(live);
        return live;
      } catch (err) {
        showToast(err.message || "Could not update controls");
        return null;
      }
    }

    function paintSharedBelt(belt) {
      if (isDom) return;
      const phase = belt?.phase || "";
      const active = phase && belt?.items?.[0] ? belt.items[0] : null;
      if (!active) {
        if (riderShowing) hideRider();
        taskRider.dataset.bid = "";
        laneHeld(false);
        beltWaitId = "";
        subRun = { id: "", until: 0 };
        if (subBeltHeld && playing && !commandBusy) {
          subBeltHeld = false;
          freeStroke = true;
          scheduleAction();
          if (!liveState.red_light) setBeatQuiet(false);
        }
        return;
      }
      const bid = `${active.id}:${phase}`;
      if (taskRider.dataset.bid !== bid) {
        taskRider.dataset.bid = bid;
        showRider(active);
        setRiderPhase(phase);
        if (phase === "run" && subRun.id !== active.id) {
          subRun = { id: active.id, until: active.seconds ? Date.now() + active.seconds * 1000 : 0 };
        }
        if (phase !== "run") riderClock.textContent = "";
      }
      const holding = belt.hold === "start";
      laneHeld(holding);
      if (holding) {
        subBeltHeld = true;
        freeStroke = false;
        if (actionTimer) clearTimeout(actionTimer);
        setBeatQuiet(true);
      }
    }
    function applyIncomingLive(live) {
      if (!live || closed) return;
      liveState = live;
      blocked.classList.add("hidden");
      scriptNow.textContent = live.script_text ? `Now: ${live.script_text}` : "";
      const redOn = !!live.red_light;
      const redChanged = redOn !== root.classList.contains("instructor-red");
      root.classList.toggle("instructor-red", redOn);
      if (redOn) {
        if (actionTimer) clearTimeout(actionTimer);
        audio.mute(true);
        beatLane.classList.add("hidden");
        stage.querySelectorAll("video").forEach((video) => { video.muted = true; });
      } else if (redChanged) {
        beatLane.classList.toggle("hidden", !hud.beatMeter);
        if (!root.classList.contains("is-quiet")) audio.mute(false);
        const video = stage.querySelector("video");
        if (video) applyVideoAudio(video);
        if (!isDom && playing) scheduleAction();
      }
      if (!isDom && playing && !live.sub_away && !!live.paused !== subPausedShown) {
        subPausedShown = !!live.paused;
        if (subPausedShown) {
          textBeforePause = instructionText.textContent;
          setBeatQuiet(true);
          notice("Paused. Wait.", 0);
        } else {
          notice(textBeforePause || playCue(), 0);
          if (freeStroke && !redOn) setBeatQuiet(false);
        }
      }
      if (isDom && typeof live.script_stroke === "boolean" && !redOn) {
        if (!live.script_stroke) {
          audio.mute(true);
          beatLane.classList.add("is-quiet");
        } else if (!root.classList.contains("is-quiet")) {
          audio.mute(false);
          beatLane.classList.remove("is-quiet");
          beatLane.classList.toggle("hidden", !hud.beatMeter);
        }
      }
      if (live.media_keys?.length) {
        const nextMedia = orderMedia(live, catalog.media || []);
        if (nextMedia.length) media = nextMedia;
        empty.classList.toggle("hidden", !!media.length);
      }
      const seq = Number(live.media_seq || 0);
      const replay = Number(live.replay_seq || 0);
      if (seq !== lastMediaSeq) {
        lastMediaSeq = seq;
        lastReplaySeq = replay;
        advanceSentSeq = -1;
        mediaIndex = Number(live.media_index || 0);
        showMedia();
      } else {
        mediaIndex = Number(live.media_index || 0);
        if (replay !== lastReplaySeq) {
          lastReplaySeq = replay;
          const video = stage.querySelector("video");
          if (video) {
            try { video.currentTime = 0; } catch { /* ignore */ }
            if (!live.paused) video.play?.().catch(() => {});
          }
        }
      }
      applyLive(root, live, audio, mediaEl(), hud, stageWrap);
      paintPauseMark();
      if (isDom) {
        const status = live.sub_away
          ? "Sub is away."
          : (live.sub_ready || live.playing)
            ? ""
            : (live.session_id ? "Sub has not joined yet." : "");
        if (instructionText.textContent !== status) notice(status, 0);
      }
      if (mediaUnlocked() !== !!stage.querySelector(".instructor-media, img.instructor-media")) {
        showMedia();
      }
      const beat = Number(live.beat_speed);
      const epoch = Number(live.beat_epoch_ms || 0);
      if (Number.isFinite(beat) && (beat !== lastLiveBeat || epoch !== lastEpoch)) {
        lastLiveBeat = beat;
        lastEpoch = epoch;
        audio.setSpeed(beat, epoch);
        paintBeatHud();
      }
      if (live.grip != null && Number.isFinite(Number(live.grip))) setGrip(Number(live.grip));
      if (isDom && live.command_event && Number(live.command_event.at_ms || 0) !== lastEventAt) {
        lastEventAt = Number(live.command_event.at_ms || 0);
        const evt = live.command_event;
        const fallback = evt.type === "completed" ? "Sub acknowledged." : "Sub missed the command.";
        if (evt.command_type === "edge" && evt.message === "Edge cooldown ended.") showEdgePunishments();
        else if (evt.type !== "completed") showToast(evt.message || fallback);
        patchLive({ clear_command_event: true });
      }
      paintSharedBelt(live.belt);
      const subCooling = !isDom && (inCooldown() || holdingEdge);
      if (!isDom && live.command?.id && live.command.id !== lastCommandId) {
        if (!subCooling) handleDomCommand(live.command);
      } else if (!isDom && playing && !commandBusy && !subCooling && live.belt?.hold === "start" && live.belt.items?.[0]) {
        const active = live.belt.items[0];
        if (beltWaitId !== active.id) {
          beltWaitId = active.id;
          gen += 1;
          freeStroke = false;
          if (actionTimer) clearTimeout(actionTimer);
          setBeatQuiet(true);
          const setup = taskSetup(active.key);
          notice(setup ? setup.setup : `Next: ${active.label}.`, 0, false);
          const belt = live.belt;
          setTriggers([{
            label: setup ? setup.button : "I'm ready",
            primary: true,
            onClick: () => {
              setTriggers([]);
              notice(active.label, 0, false);
              patchLive({
                belt: {
                  ...belt,
                  hold: "run",
                  phase: "run",
                  rev: (Number(belt.rev) || 0) + 1,
                },
              });
            },
          }]);
        }
      }
      if (window.UbetraBelt?.stage) UbetraBelt.stage.hidden = true;
      if (isDom && waitingStart && live.belt?.hold === "run") launchRide();
      if (isDom && !riding) paintTaskStack();
      if (isDom && pumpWanted && !riding && taskQueue.length && !live.command?.id && !live.cooldown) pumpQueue();
      if (isDom) {
        paintCameras(live.cameras || [], live.camera_device_id || lastCamId);
        if (document.activeElement !== recSelect) recSelect.value = live.recording || "off";
      } else if (live.camera_device_id && live.camera_device_id !== lastCamId && callCtl && typeof switchCallCamera === "function") {
        lastCamId = live.camera_device_id;
        switchCallCamera(callCtl, lastCamId).catch(() => {});
      }
      if (!isDom && callCtl) {
        if (typeof setCallVideoEnabled === "function") setCallVideoEnabled(callCtl, !!live.want_camera);
      }
      if (isDom) {
        camPane.classList.toggle("hidden", !live.want_camera);
        root.classList.toggle("has-cam", !!live.want_camera && !camPane.classList.contains("hidden"));
      } else {
        camPane.classList.toggle("hidden", !live.want_dom_camera);
        root.classList.toggle("has-cam", !!live.want_dom_camera);
      }
      syncRecording(live.recording || "off");
      if (live.force_end) shutdown({ endSession: isDom });
      paintTransport();
    }

    redBtn.addEventListener("click", () => patchLive({ red_light: !root.querySelector(".instructor-red-cover") }));
    endBtn.addEventListener("click", () => requestExit());
    function nudgeBeat(delta) {
      const next = clamp(audio.getSpeed() + delta, speedMin, Math.max(speedMin, speedMax));
      audio.setSpeed(next, Date.now());
      paintBeatHud();
      patchLive({ beat_speed: next });
    }
    beatMinus.addEventListener("click", () => nudgeBeat(-0.1));
    beatPlus.addEventListener("click", () => nudgeBeat(0.1));
    beatSlider.addEventListener("change", () => {
      const next = clamp(Number(beatSlider.value) || 1, 0.1, 8);
      audio.setSpeed(next, Date.now());
      paintBeatHud();
      patchLive({ beat_speed: next });
    });
    camSelect.addEventListener("change", () => {
      const id = camSelect.value;
      lastCamId = id;
      patchLive({ camera_device_id: id });
      if (callCtl && typeof patchVideoControls === "function") {
        patchVideoControls(callCtl, { camera_facing: id || "user" }).catch(() => {});
      }
    });

    function camEmbed() {
      return {
        remoteEl: camVideo,
        onLive() {
          const show = isDom ? !!liveState.want_camera : !!liveState.want_dom_camera;
          camPane.classList.toggle("hidden", !show);
          root.classList.toggle("has-cam", show);
        },
      };
    }
    async function fillLocalCameras() {
      if (typeof listVideoInputs !== "function") return [];
      const devices = await listVideoInputs().catch(() => []);
      const target = isDom ? null : subCamSelect;
      if (target) {
        target.replaceChildren();
        devices.forEach((d, i) => {
          target.appendChild(el("option", { value: d.deviceId }, d.label || `Camera ${i + 1}`));
        });
        if (!devices.length) {
          target.appendChild(el("option", { value: "user" }, "Front"));
          target.appendChild(el("option", { value: "environment" }, "Rear"));
        }
      }
      return devices;
    }
    async function publishSubCameras() {
      if (isDom) return;
      try {
        const devices = await fillLocalCameras();
        await patchLive({
          cameras: devices.map((d, i) => ({
            id: d.deviceId || (i === 0 ? "user" : "environment"),
            label: d.label || `Camera ${i + 1}`,
          })),
        });
      } catch { /* ignore */ }
    }
    async function joinEmbedCall(call) {
      if (closed || callCtl || !call || call.status === "ended") return;
      if (typeof joinVideoCall !== "function") return;
      try {
        if (call.status === "ringing" && !call.you_are_caller) {
          await api(`/dynamics/${dynamicId}/video/calls/${call.id}/accept`, { method: "POST", body: "{}" });
        }
        const next = await joinVideoCall(dynamicId, call, {
          isCaller: !!call.you_are_caller,
          alreadyAccepted: true,
          embed: camEmbed(),
        });
        if (next && !next.embedded) return;
        callCtl = next || callCtl;
        await publishSubCameras();
        if (isDom && liveState.want_dom_camera) await setWantDomCamera(true);
      } catch (err) {
        showToast(err.message || "Could not open camera");
      }
    }
    overlayIncoming = (dynId, call) => {
      if (dynId !== dynamicId) return;
      joinEmbedCall(call);
    };
    async function ensureCam({ demandSub = false } = {}) {
      if (closed || callCtl) return;
      if (typeof startVideoCall !== "function" && typeof joinVideoCall !== "function") return;
      try {
        const data = await api(`/dynamics/${dynamicId}/video/call`).catch(() => null);
        const existing = data?.call;
        if (existing && existing.status !== "ended") {
          await joinEmbedCall(existing);
          return;
        }
        if (!isDom) return;
        const next = await startVideoCall(dynamicId, {
          demandCamera: !!demandSub,
          embed: camEmbed(),
        });
        if (next && !next.embedded) return;
        callCtl = next || callCtl;
      } catch (err) {
        showToast(err.message || "Could not open camera");
      }
    }
    setWantCamera = async (on) => {
      await patchLive({ want_camera: !!on });
      if (on) {
        await ensureCam({ demandSub: true });
        camPane.classList.remove("hidden");
        root.classList.add("has-cam");
        if (callCtl && typeof setCallVideoEnabled === "function") setCallVideoEnabled(callCtl, true);
        return;
      }
      camPane.classList.add("hidden");
      root.classList.remove("has-cam");
      if (!liveState.want_dom_camera && callCtl?.embedded && typeof leaveVideoCall === "function") {
        await leaveVideoCall().catch(() => {});
        callCtl = null;
      }
    };
    setWantDomCamera = async (on) => {
      await patchLive({ want_dom_camera: !!on });
      if (!on) return;
      await ensureCam({ demandSub: false });
      if (callCtl && typeof enableEmbeddedCamera === "function") {
        try {
          await enableEmbeddedCamera(callCtl);
        } catch (err) {
          showToast(err.message || "Could not open your camera");
        }
      }
    };
    if (pendingIncoming?.dynamicId === dynamicId) {
      const queued = pendingIncoming;
      pendingIncoming = null;
      joinEmbedCall(queued.call);
    }

    recSelect.addEventListener("change", () => patchLive({ recording: recSelect.value || "off" }));
    subCamFlip.addEventListener("click", async () => {
      if (!callCtl || typeof switchCallCamera !== "function") return;
      const next = callCtl.cameraFacing === "environment" ? "user" : "environment";
      try {
        await switchCallCamera(callCtl, next);
        lastCamId = next;
        await patchLive({ camera_device_id: next });
        await publishSubCameras();
      } catch (err) {
        showToast(err.message || "Could not flip camera");
      }
    });
    subCamToggle.addEventListener("click", () => {
      localCamOn = !localCamOn;
      if (liveState.want_camera && !localCamOn) {
        localCamOn = true;
        showToast(`${controllerName} has your camera on`);
      }
      if (callCtl && typeof setCallVideoEnabled === "function") setCallVideoEnabled(callCtl, localCamOn);
      subCamToggle.textContent = localCamOn ? "Camera off" : "Camera on";
    });
    subCamSelect.addEventListener("change", async () => {
      const id = subCamSelect.value;
      lastCamId = id;
      await patchLive({ camera_device_id: id });
      if (callCtl && typeof switchCallCamera === "function") {
        switchCallCamera(callCtl, id).catch((err) => showToast(err.message || "Could not switch camera"));
      }
    });

    function shouldRecordHere(mode) {
      if (mode === "both") return true;
      if (mode === "sub") return !isDom;
      if (mode === "domme") return isDom;
      return false;
    }
    function stopRecorder() {
      try { recorder?.stop(); } catch { /* ignore */ }
      recorder = null;
      recBadge.classList.add("hidden");
    }
    async function uploadClip(file) {
      try {
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = reject;
          reader.readAsDataURL(file);
        });
        await api(`/dynamics/${dynamicId}/chat/messages`, {
          method: "POST",
          body: JSON.stringify({
            message_type: "image",
            image_data: data,
            save_to_vault: true,
            media_kind: "video",
          }),
        });
        showToast("Recording saved to vault");
      } catch (err) {
        showToast(err.message || "Could not save recording");
      }
    }
    function syncRecording(mode) {
      const want = shouldRecordHere(mode);
      recBadge.classList.toggle("hidden", !want);
      if (!want) {
        stopRecorder();
        return;
      }
      if (recorder) return;
      const stream = callCtl?.rawStream || camVideo.srcObject;
      if (!stream || typeof MediaRecorder === "undefined") return;
      recChunks = [];
      const mime = typeof pickRecorderMime === "function" ? pickRecorderMime() : "";
      try {
        recorder = mime ? new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 400000 }) : new MediaRecorder(stream);
      } catch {
        recBadge.classList.add("hidden");
        return;
      }
      recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size) recChunks.push(ev.data); };
      recorder.onstop = () => {
        const type = recorder?.mimeType || mime || "video/webm";
        const blob = new Blob(recChunks, { type });
        if (blob.size) {
          const ext = type.includes("mp4") ? "mp4" : "webm";
          uploadClip(new File([blob], `instructor-${Date.now()}.${ext}`, { type }));
        }
        recorder = null;
      };
      try { recorder.start(400); } catch { recorder = null; recBadge.classList.add("hidden"); }
    }

    async function pollLive() {
      try {
        const live = await api(`/dynamics/${dynamicId}/instructor/live`);
        applyIncomingLive(live);
        maybeAdvanceImage(live);
        if (callCtl?.leaving) {
          callCtl = null;
          camPane.classList.add("hidden");
          root.classList.remove("has-cam");
        }
        if (!callCtl) {
          const data = await api(`/dynamics/${dynamicId}/video/call`).catch(() => null);
          if (data?.call && data.call.status !== "ended") joinEmbedCall(data.call);
        }
      } catch { /* ignore */ }
    }

    function onKey(event) {
      if (closed || event.repeat || event.target?.closest?.("input,textarea,select")) return;
      if (event.key === "e") {
        if (isDom) edgeBtn.click();
        else onEdgePressed();
      }
      if (!isDom && event.key === "s") forcedStop();
      if (event.key === "r") {
        if (isDom) ruinBtn.click();
        else beginRuin(true);
      }
      if (isDom && event.key === "o") orgasmBtn.click();
      if (isDom && event.key === "ArrowRight") requestAdvance("nav");
      if (isDom && event.key === "ArrowLeft") requestPrev();
    }
    document.addEventListener("keydown", onKey);

    let awaySent = false;
    function awayBody() {
      const remain = playing ? Math.max(0, Math.round(endAt.t - Date.now())) : Number(liveState.game_remain_ms || 0);
      return { sub_away: true, paused: true, game_remain_ms: remain };
    }
    async function markAway() {
      if (isDom || awaySent || liveState.force_end) return;
      awaySent = true;
      try {
        await api(`/dynamics/${dynamicId}/instructor/live`, {
          method: "PATCH",
          body: JSON.stringify(awayBody()),
          keepalive: true,
        });
      } catch { /* the overlay is closing */ }
    }
    function onPageHide() { markAway(); }
    window.addEventListener("pagehide", onPageHide);
    async function shutdown({ endSession = false } = {}) {
      if (closed) return;
      window.removeEventListener("pagehide", onPageHide);
      if (!isDom && !liveState.force_end) await markAway();
      closed = true;
      instructorCensor?.stop?.();
      instructorCensor = null;
      playing = false;
      if (previewTimer) clearTimeout(previewTimer);
      gen += 1;
      if (beatRaf) cancelAnimationFrame(beatRaf);
      stopRecorder();
      clearInterval(clock);
      if (liveTimer) clearInterval(liveTimer);
      if (actionTimer) clearTimeout(actionTimer);
      document.removeEventListener("keydown", onKey);
      audio.stop();
      overlayOpen = false;
      overlayIncoming = null;
      pendingIncoming = null;
      if (callCtl?.embedded && typeof leaveVideoCall === "function") {
        leaveVideoCall().catch(() => {});
        callCtl = null;
      }
      try { if (document.fullscreenElement) document.exitFullscreen?.(); } catch { /* ignore */ }
      const elapsed = Math.max(0, Math.round((Date.now() - started) / 1000));
      if (endSession && ownsSession && session?.id) {
        api(`/dynamics/${dynamicId}/instructor/sessions/${session.id}`, {
          method: "PATCH",
          body: JSON.stringify({ duration_sec: elapsed, title: "Instructor" }),
        }).catch(() => {});
      }
      root.remove();
      opts.onClose?.();
    }

    async function tapOut() {
      if (closed || isDom) return;
      const choice = await showOverlaySheet(root, {
        title: "Are you done?",
        message: "The game will end if you continue.",
        buttons: [
          { id: "end", label: "End the game", danger: true },
          { id: "stay", label: "Keep going" },
        ],
      });
      if (choice !== "end") return;
      try {
        await api(`/dynamics/${dynamicId}/play-games/roulette/hold`, {
          method: "POST",
          body: JSON.stringify({ action: "tapout" }),
        });
      } catch (err) {
        if (!/no marbles are held/i.test(err.message || "")) showToast(err.message || "Could not return the marbles");
      }
      await patchLive({ force_end: true, last_game: gameReport(true) });
      shutdown({ endSession: false });
    }
    function gameReport(tapOut) {
      return {
        edges: status.edges || 0,
        ruins: status.ruins || 0,
        orgasms: status.orgasms || 0,
        tap_out: !!tapOut,
        seconds: Math.max(0, Math.round((Date.now() - started) / 1000)),
      };
    }
    async function requestExit() {
      if (isDom) {
        const choice = await showOverlaySheet(root, {
          title: "Leave Instructor?",
          buttons: [
            { id: "continue", label: "Allow sub to continue till game ends", primary: true },
            { id: "end", label: "End sub's game now", danger: true },
            { id: "cancel", label: "Cancel" },
          ],
        });
        if (!choice || choice === "cancel") return;
        if (choice === "end") {
          await patchLive({ force_end: true, last_game: gameReport(false) });
          await shutdown({ endSession: true });
          return;
        }
        await shutdown({ endSession: false });
        return;
      }
      const choice = await showOverlaySheet(root, {
        title: "Leave Instructor?",
        buttons: [
          { id: "leave", label: "Leave", danger: true },
          { id: "cancel", label: "Cancel" },
        ],
      });
      if (choice !== "leave") return;
      dismissedSessionId = liveState.session_id || session?.id || "";
      shutdown({ endSession: false });
    }
    exitBtn.addEventListener("click", () => requestExit());

    clock = setInterval(() => {
      tickRider();
      if (!isDom) {
        paintPlayDock();
        const cooling = playing && (inCooldown() || holdingEdge);
        if (cooling !== cooldownSent) {
          cooldownSent = cooling;
          patchLive({ cooldown: cooling });
        }
      }
      paintStats();
      paintBeatHud();
      paintPhaseClock();
      paintPlayDock();
      if (freeStroke && playing && !beltHoldsSub() && !commandBusy && !liveState.red_light && !playPaused() && !handsAreOff() && !holdingEdge && !edgeOpen) {
        const now = Date.now();
        let changed = false;
        if (now - lastSpeedNudge >= 10000) {
          lastSpeedNudge = now;
          biasedNudge();
          changed = true;
        }
        if (config.grip_adjustments !== false && now - lastGripNudge >= 30000) {
          lastGripNudge = now;
          stepGrip(Math.random() < 0.5 ? -1 : 1);
          changed = true;
        }
        if (now - lastStyleNudge >= 20000) {
          lastStyleNudge = now;
          const pool = activeStrokeStyles().filter((id) => id !== status.style);
          setStyle(pick(pool.length ? pool : activeStrokeStyles()));
          changed = true;
        }
        if (changed) notice(playCue(), 8000, true);
      }
      maybeAdvanceImage(liveState);
      if (!isDom && playing && Date.now() >= endAt.t) finale();
    }, 200);
    liveTimer = setInterval(pollLive, 800);
    showMedia();
    paintStats();
    if (!isDom && liveState.sub_away) {
      playing = false;
      setTriggers([{ label: "Resume", primary: true, onClick: resumeFromAway }]);
      notice("Paused.", 0);
    } else if (!isDom && !liveState.sub_ready) {
      setTriggers(startTriggers());
      notice("Warm up, or start when you're ready.", 0);
    } else if (!isDom && liveState.sub_ready) {
      startPlay();
    } else if (liveState.sub_away) {
      notice("Sub is away.", 0);
    } else if (!(liveState.sub_ready || liveState.playing)) {
      notice(liveState.session_id ? "Sub has not joined yet." : "", 0);
    }
    applyIncomingLive(liveState);
    if (isDom && liveState.belt?.items?.length) publishBelt();
    global.__ubetraInstructorClose = shutdown;
  }

  function tagChecks(allTags, selected) {
    const chosen = new Set((selected || []).map((tag) => String(tag).toLowerCase()));
    const box = el("div", { className: "stack instructor-playlists" });
    if (!allTags.length) {
      box.appendChild(el("p", { className: "muted" }, "No tags yet. RedGIFs videos need a tag list next to the file."));
      return { box, values: () => [] };
    }
    const inputs = [];
    allTags.forEach((tag) => {
      const cb = el("input", { type: "checkbox" });
      cb.checked = chosen.has(String(tag.id).toLowerCase());
      inputs.push({ id: tag.id, cb });
      const count = Number(tag.count) || 0;
      box.appendChild(el("label", { className: "instructor-check" }, [
        cb,
        ` ${tag.title} (${count} video${count === 1 ? "" : "s"})`,
      ]));
    });
    return {
      box,
      values() {
        return inputs.filter((row) => row.cb.checked).map((row) => row.id);
      },
    };
  }

  function numField(label, value, attrs) {
    const input = el("input", { type: "number", value: String(value), ...attrs });
    return { input, wrap: el("label", {}, [label, input]) };
  }

  function taskPicker(selected) {
    const chosen = new Set(selected || []);
    const boxes = {};
    const wrap = el("div", { className: "stack instructor-task-groups" });
    const randomBtn = el("button", { type: "button", className: "ghost-btn" }, "Randomize");
    wrap.appendChild(randomBtn);
    TASK_GROUPS.forEach((group) => {
      const ids = Object.keys(group.tasks);
      const list = el("div", { className: "instructor-task-list" });
      const all = el("input", { type: "checkbox" });
      const refreshAll = () => { all.checked = ids.every((id) => boxes[id]?.checked); };
      all.addEventListener("change", () => {
        ids.forEach((id) => { boxes[id].checked = all.checked; });
      });
      list.appendChild(el("label", { className: "instructor-check" }, [all, " Select All"]));
      ids.forEach((id) => {
        const cb = el("input", { type: "checkbox" });
        cb.checked = chosen.has(id);
        boxes[id] = cb;
        cb.addEventListener("change", refreshAll);
        const row = el("label", { className: "instructor-check" }, [cb, ` ${group.tasks[id]}`]);
        row.dataset.task = id;
        list.appendChild(row);
      });
      refreshAll();
      wrap.appendChild(el("details", { className: "instructor-task-group", open: true }, [
        el("summary", {}, group.label),
        list,
      ]));
    });
    randomBtn.addEventListener("click", () => {
      Object.values(boxes).forEach((cb) => { cb.checked = Math.random() < 0.5; });
      wrap.querySelectorAll(".instructor-task-group input").forEach((cb) => cb.dispatchEvent(new Event("change")));
    });
    return {
      wrap,
      values() {
        return Object.entries(boxes).filter(([, cb]) => cb.checked).map(([id]) => id);
      },
      set(id, on) {
        if (!boxes[id]) return;
        boxes[id].checked = !!on;
        boxes[id].dispatchEvent(new Event("change"));
      },
    };
  }

  function askOrgasmChoice() {
    return new Promise((resolve) => {
      const two = el("button", { type: "button", className: "primary-btn" }, "Two full orgasms");
      const one = el("button", { type: "button", className: "ghost-btn" }, "One, with post-orgasm torture");
      const root = el("div", { className: "video-incoming", role: "dialog", "aria-label": "Two orgasms" }, [
        el("div", { className: "card stack video-incoming-card" }, [
          el("strong", {}, "Two orgasms"),
          el("p", {}, "Play both as full orgasms, or one orgasm followed by post-orgasm torture."),
          el("div", { className: "row wrap" }, [two, one]),
        ]),
      ]);
      const finish = (value) => { root.remove(); resolve(value); };
      two.addEventListener("click", () => finish("all"));
      one.addEventListener("click", () => finish("one_pot"));
      document.body.appendChild(root);
    });
  }
  function askMilkLimit(currentMinutes) {
    return new Promise((resolve) => {
      const input = el("input", { type: "number", min: "1", max: "30", value: String(currentMinutes || 5) });
      const ok = el("button", { type: "button", className: "primary-btn" }, "Set time limit");
      const root = el("div", { className: "video-incoming", role: "dialog", "aria-label": "Milking time" }, [
        el("div", { className: "card stack video-incoming-card" }, [
          el("strong", {}, "Milking time"),
          el("p", {}, "Each milking attempt can last up to this long. When the time is up, the attempt is over."),
          el("label", {}, ["Minutes", input]),
          ok,
        ]),
      ]);
      ok.addEventListener("click", () => {
        const mins = Math.max(1, Math.min(30, Number(input.value) || 5));
        root.remove();
        resolve(mins);
      });
      document.body.appendChild(root);
    });
  }
  function askYesNo(title, detail, yesLabel, noLabel) {
    return new Promise((resolve) => {
      const yes = el("button", { type: "button", className: "primary-btn" }, yesLabel);
      const no = el("button", { type: "button", className: "ghost-btn" }, noLabel);
      const root = el("div", { className: "video-incoming", role: "dialog", "aria-label": title }, [
        el("div", { className: "card stack video-incoming-card" }, [
          el("strong", {}, title),
          el("p", { className: "muted" }, detail),
          el("div", { className: "row wrap" }, [yes, no]),
        ]),
      ]);
      const finish = (value) => { root.remove(); resolve(value); };
      yes.addEventListener("click", () => finish(true));
      no.addEventListener("click", () => finish(false));
      document.body.appendChild(root);
    });
  }
  function helpBits(text) {
    const note = el("p", { className: "muted hidden" }, text);
    const btn = el("button", { type: "button", className: "instructor-help", title: "How this changes the game" }, "?");
    btn.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      note.classList.toggle("hidden");
    });
    return { btn, note };
  }
  function titled(label, help) {
    const bits = helpBits(help);
    return {
      head: el("div", { className: "instructor-title-row" }, [el("h3", {}, label), bits.btn]),
      note: bits.note,
    };
  }
  function fold(title, help, nodes) {
    const bits = helpBits(help);
    return el("details", { className: "instructor-fold" }, [
      el("summary", {}, [el("span", {}, title), bits.btn]),
      el("div", { className: "stack" }, [bits.note, ...nodes]),
    ]);
  }

  async function renderHub(dynamicId, viewEl, opts = {}) {
    viewEl.replaceChildren(el("p", { className: "muted" }, "Loading Instructor…"));
    try {
      const [catalog, cfg, rouletteGame, dynamic] = await Promise.all([
        fetchCatalog(dynamicId),
        api(`/dynamics/${dynamicId}/instructor/config`),
        api(`/dynamics/${dynamicId}/play-games/roulette`).catch(() => null),
        (typeof loadDynamic === "function" ? loadDynamic(dynamicId) : Promise.resolve(state.currentDynamic)).catch(() => state.currentDynamic),
      ]);
      const you = (dynamic?.partners || state.currentDynamic?.partners || []).find((p) => p.is_you);
      const isDom = !!(rouletteGame?.you_are_dominant || you?.role === "dominant");
      const error = el("div", { className: "error hidden" });
      const embedded = !!opts.embedded;
      const stack = el("div", { className: "stack" }, embedded ? [error] : [
        el("h1", {}, "Instructor"),
        error,
      ]);
      if (!catalog.ok || catalog.empty) {
        stack.appendChild(el("div", { className: "card stack" }, [
          el("p", { className: "muted" }, "No playlists yet. Drop video/image files into subdirectories of the Instructor media folder on the host (UBETRA_REDGIFS_HOST)."),
        ]));
      }
      const marbleEnding = (new URLSearchParams((location.hash.split("?")[1] || "").split("#")[0]).get("ending") || "");
      const ending = marbleEnding === "O" || marbleEnding === "D" || marbleEnding === "R" ? marbleEnding : "";
      const heldMarbles = Array.isArray(rouletteGame?.hold?.marbles) ? rouletteGame.hold.marbles : [];
      const marbles = (heldMarbles.length ? heldMarbles : (ending ? [ending] : []))
        .map(String)
        .filter((m) => m === "O" || m === "D" || m === "R");
      const refreshMarbles = () => {
        if (typeof renderRoute === "function" && location.hash.includes("/assistant/games/roulette")) renderRoute();
      };
      const lastGame = catalog.live?.last_game;
      if (isDom && lastGame) {
        const mins = Math.max(0, Math.round((Number(lastGame.seconds) || 0) / 60));
        const card = el("div", { className: "card stack" }, [
          el("h2", {}, "Last game"),
          lastGame.ended_from_page
            ? el("p", {}, lastGame.tap_out ? "They ended it from the Marbles screen (tap out)." : "You ended it from the Marbles screen.")
            : el("p", {}, `Edges ${lastGame.edges || 0} · Ruins ${lastGame.ruins || 0} · Orgasms ${lastGame.orgasms || 0}`),
          lastGame.ended_from_page ? null : el("p", { className: "muted" }, `${lastGame.tap_out ? "They tapped out." : "They did not tap out."} ${mins} min.`),
        ]);
        if (opts.startHost) opts.startHost.prepend(card);
        else stack.appendChild(card);
      }
      {
        const durationMin = numField("Minimum game duration (min)", cfg.duration_min || 5, { min: "1" });
        const durationMax = numField("Maximum game duration (min)", cfg.duration_max || cfg.duration_min || 15, { min: "1" });
        const slide = numField("Slide duration (sec)", cfg.slide_duration || 10, { min: "3" });
        const strokeMin = numField("Minimum stroke speed (per sec)", cfg.stroke_min || 0.25, { min: "0.1", step: "0.05" });
        const strokeMax = numField("Maximum stroke speed (per sec)", cfg.stroke_max || 4, { min: "0.1", step: "0.05" });
        const chosenGrips = new Set((Array.isArray(cfg.grips) && cfg.grips.length ? cfg.grips : GRIP_LABELS.map((_, i) => i)).map(Number));
        const gripBoxes = GRIP_LABELS.map((label, value) => {
          const cb = el("input", { type: "checkbox" });
          cb.checked = chosenGrips.has(value);
          return { value, cb, row: el("label", { className: "instructor-check" }, [cb, ` ${label}`]) };
        });
        const minEdges = numField("Minimum edges", cfg.minimum_edges || 0, { min: "0" });
        const edgeFreq = numField("Edge frequency %", cfg.edge_frequency ?? 10, { min: "0", max: "100" });
        const edgeCd = numField("Rest after an edge (sec)", cfg.edge_cooldown || 10, { min: "0" });
        const edgeLimit = numField("Seconds to reach the edge", cfg.edge_limit_sec ?? 60, { min: "0" });
        const edgeHold = numField("Seconds to hold the edge", cfg.edge_hold_sec ?? 10, { min: "0" });
        const ruinCd = numField("Rest after a ruin (sec)", cfg.ruin_cooldown || 20, { min: "0" });
        const pot = el("input", { type: "checkbox" });
        pot.checked = !!cfg.post_orgasm_torture;
        const potMin = numField("Minimum post-orgasm torture (sec)", cfg.pot_min || 10, { min: "0" });
        const potMax = numField("Maximum post-orgasm torture (sec)", cfg.pot_max || 90, { min: "0" });
        const potBox = el("div", { className: pot.checked ? "stack instructor-nest" : "stack instructor-nest hidden" }, [potMin.wrap, potMax.wrap]);
        const potLabel = el("label", { className: "instructor-check" }, [pot, " Post orgasm torture"]);
        pot.addEventListener("change", () => potBox.classList.toggle("hidden", !pot.checked || potLabel.classList.contains("hidden")));
        const milk = el("input", { type: "checkbox" });
        milk.checked = !!cfg.allow_milking;
        const savedMilkMin = Number(cfg.opening_milk_sec) > 0 ? Math.max(1, Math.round(Number(cfg.opening_milk_sec) / 60)) : 5;
        const milkMinutes = numField("Max milking time (min)", savedMilkMin, { min: "1", max: "30" });
        const milkBox = el("div", { className: milk.checked ? "stack instructor-nest" : "stack instructor-nest hidden" }, [
          el("p", { className: "muted" }, "Each attempt can last up to this long. The wand is selected when this is on."),
          milkMinutes.wrap,
        ]);
        const milkLabel = el("label", { className: "instructor-check" }, [milk, " Allow milking?"]);
        const freq = numField("Task frequency (sec)", cfg.action_frequency ?? 30, { min: "0" });
        const hide = el("input", { type: "checkbox" });
        hide.checked = cfg.hide_settings !== false;
        const breath = numField("Hold breath (sec)", cfg.breath_sec || 20, { min: "5" });
        const exerciseReps = numField("Reps for pushups, jacks, and squats", cfg.exercise_reps || 20, { min: "1" });
        const coldPlunge = numField("Cold plunge (sec)", coldSeconds(cfg, "cold_plunge_sec", "cold_plunge_min", 30), { min: "1", max: "600" });
        const coldShower = numField("Cold shower (sec)", coldSeconds(cfg, "cold_shower_sec", "cold_shower_min", 60), { min: "1", max: "600" });
        const poseHold = numField("Pose hold (sec)", cfg.pose_sec || 45, { min: "5" });
        let orgasmChoice = cfg.orgasm_choice === "one_pot" ? "one_pot" : "all";
        const customOn = el("input", { type: "checkbox" });
        customOn.checked = !!String(cfg.sm_custom || "").trim();
        const custom = el("input", { type: "text", value: cfg.sm_custom || "", placeholder: "count backwards from 50", maxLength: "80" });
        const vault = el("input", { type: "checkbox" });
        vault.checked = !!cfg.include_chat_vault;
        const kinds = {};
        const kindRow = el("div", { className: "row wrap" });
        ["picture", "gif", "video"].forEach((kind) => {
          const cb = el("input", { type: "checkbox" });
          cb.checked = (cfg.media_kinds || ["picture", "gif", "video"]).includes(kind);
          kinds[kind] = cb;
          kindRow.appendChild(el("label", { className: "instructor-check" }, [cb, ` ${kind}`]));
        });
        const lists = tagChecks(catalog.tags || [], cfg.media_tags || []);
        const tasks = taskPicker(cfg.tasks || []);
        function ensureWand() {
          if (milk.checked) tasks.set("wand", true);
        }
        ensureWand();
        milk.addEventListener("change", async () => {
          milkBox.classList.toggle("hidden", !milk.checked);
          if (milk.checked) {
            tasks.set("wand", true);
            if (orgasmPlan(marbles).denials > 0) {
              const mins = await askMilkLimit(Number(milkMinutes.input.value) || 5);
              milkMinutes.input.value = String(mins);
            }
          }
          paintPlan();
          syncActions();
        });
        const sessionLive = !!(catalog.live?.session_id && !catalog.live.force_end);
        const intro = el("p", { className: "muted" }, "");
        const pulledBalls = el("div", { className: "instructor-pulled" });
        const orgasmLine = el("p", {}, "");
        const denialLine = el("p", {}, "");
        const ruinLine = el("p", {}, "");
        const denialNote = el("p", { className: "muted" }, "");
        function paintBalls() {
          pulledBalls.replaceChildren();
          if (!marbles.length) {
            pulledBalls.appendChild(el("p", { className: "muted" }, "No marbles pulled yet."));
            return;
          }
          marbles.forEach((key) => {
            const look = MARBLE_LOOK[key];
            if (!look) return;
            const ball = el("span", { className: `instructor-ball marble-${key}` });
            ball.style.background = look.color;
            pulledBalls.appendChild(el("span", { className: "instructor-ball-wrap" }, [
              ball,
              el("span", {}, look.name),
            ]));
          });
        }
        function paintPlan() {
          const plan = orgasmPlan(marbles);
          paintBalls();
          orgasmLine.textContent = `Full orgasms: ${plan.orgasms}`;
          const showPot = plan.orgasms === 1;
          potLabel.classList.toggle("hidden", !showPot);
          potBox.classList.toggle("hidden", !showPot || !pot.checked);
          denialLine.textContent = plan.denials === 1 ? "Denial: 1" : `Denials: ${plan.denials}`;
          denialLine.classList.toggle("hidden", plan.denials < 1);
          const milkOn = !!milk.checked;
          denialNote.textContent = plan.denials < 1
            ? ""
            : milkOn
              ? `Stroke first. Then ${plan.denials} milking attempt${plan.denials === 1 ? "" : "s"}.`
              : "Stroke first. The denial pulls end in a denial.";
          denialNote.classList.toggle("hidden", plan.denials < 1);
          milkLabel.classList.toggle("hidden", plan.denials < 1);
          milkBox.classList.toggle("hidden", plan.denials < 1 || !milkOn);
          ruinLine.textContent = `Ruins: ${plan.ruins}`;
          ruinLine.classList.toggle("hidden", plan.ruins < 1);
          ruinCd.wrap.classList.toggle("hidden", plan.ruins < 1);
        }
        paintPlan();
        function configBody() {
          const grips = gripBoxes.filter((row) => row.cb.checked).map((row) => row.value);
          const media = {
            slide_duration: Number(slide.input.value) || 10,
            include_chat_vault: !!vault.checked,
            media_kinds: Object.keys(kinds).filter((k) => kinds[k].checked),
            media_tags: lists.values(),
          };
          if (!isDom && cfg.hide_settings !== false) return media;
          const full = {
            ...media,
            ...(isDom ? {
              duration_min: Number(durationMin.input.value) || 5,
              duration_max: Number(durationMax.input.value) || 15,
            } : {}),
            stroke_min: Number(strokeMin.input.value) || 0.25,
            stroke_max: Number(strokeMax.input.value) || 4,
            grip_adjustments: true,
            grips: grips.length ? grips : [3],
            initial_grip: grips[0] ?? 3,
            minimum_edges: Number(minEdges.input.value) || 0,
            edge_frequency: Number(edgeFreq.input.value) || 0,
            edge_cooldown: Number(edgeCd.input.value) || 10,
            edge_limit_sec: Number(edgeLimit.input.value) || 0,
            edge_hold_sec: Number(edgeHold.input.value) || 0,
            ruin_cooldown: Number(ruinCd.input.value) || 20,
            post_orgasm_torture: !!pot.checked,
            pot_min: Number(potMin.input.value) || 10,
            pot_max: Number(potMax.input.value) || 90,
            allow_milking: !!milk.checked,
            milking_min: (Number(milkMinutes.input.value) || 5) * 60,
            milking_max: (Number(milkMinutes.input.value) || 5) * 60,
            opening_milk_sec: milk.checked && orgasmPlan(marbles).denials > 0 ? (Number(milkMinutes.input.value) || 5) * 60 : 0,
            action_frequency: Number(freq.input.value) || 30,
            breath_sec: Number(breath.input.value) || 20,
            exercise_reps: Number(exerciseReps.input.value) || 20,
            cold_plunge_sec: Number(coldPlunge.input.value) || 30,
            cold_shower_sec: Number(coldShower.input.value) || 60,
            pose_sec: Number(poseHold.input.value) || 45,
            orgasm_choice: orgasmChoice,
            sm_custom: customOn.checked ? custom.value.trim() : "",
            tasks: (() => {
              const ids = tasks.values();
              if (milk.checked && !ids.includes("wand")) ids.push("wand");
              return ids;
            })(),
            ...(isDom ? {
              hide_settings: !!hide.checked,
              ending_marbles: marbles.slice(),
            } : {}),
          };
          return full;
        }
        async function persistConfig() {
          await api(`/dynamics/${dynamicId}/instructor/config`, {
            method: "PUT",
            body: JSON.stringify(configBody()),
          });
          return true;
        }
        const pullBtn = null;
        const forfeitBtn = null;
        const startButtons = [];
        const makeStart = (label, mode) => {
          if (!isDom) return null;
          const btn = el("button", { type: "button", className: mode === "auto" ? "solid-btn" : "primary-btn" }, label);
          btn.dataset.mode = mode;
          startButtons.push(btn);
          return btn;
        };
        const interactiveStart = makeStart(sessionLive ? "Rejoin game" : "Start Interactive game", "live");
        const automaticStart = sessionLive ? null : makeStart("Start Automatic Game", "auto");
        if (opts.startHost) {
          if (interactiveStart) opts.startHost.appendChild(interactiveStart);
          if (automaticStart) opts.startHost.appendChild(automaticStart);
        }
        const subJoined = !!(catalog.live?.sub_ready || catalog.live?.playing || catalog.live?.sub_away);
        const subPlay = !isDom && sessionLive
          ? el("button", { type: "button", className: "primary-btn" }, subJoined ? "Rejoin game" : "Join game")
          : null;
        if (opts.startHost && subPlay) opts.startHost.appendChild(subPlay);
        const endLive = sessionLive ? el("div", { className: "stack marbles-end" }) : null;
        function paintEndLive(asking) {
          if (!endLive) return;
          endLive.replaceChildren();
          if (!asking) {
            endLive.appendChild(el("button", {
              type: "button",
              className: "solid-btn marbles-end-btn",
              onClick: () => paintEndLive(true),
            }, "End game"));
            return;
          }
          const question = isDom
            ? "End the game for both of you? The pulled marbles count as played."
            : "End the game? This counts as a tap out: the marbles go back and a denial is added.";
          const confirmBtn = el("button", { type: "button", className: "solid-btn marbles-end-btn" }, "End now");
          confirmBtn.addEventListener("click", async () => {
            confirmBtn.disabled = true;
            try {
              await endLiveGame();
              refreshMarbles();
            } catch (err) {
              showToast(err.message || "Could not end the game");
              confirmBtn.disabled = false;
            }
          });
          endLive.append(
            el("p", { className: "muted" }, question),
            el("div", { className: "row pull-row marbles-actions" }, [
              confirmBtn,
              el("button", { type: "button", className: "ghost-btn", onClick: () => paintEndLive(false) }, "Keep playing"),
            ]),
          );
        }
        async function endLiveGame() {
          if (isDom) {
            const sid = catalog.live?.session_id;
            if (sid) {
              await api(`/dynamics/${dynamicId}/instructor/sessions/${sid}`, {
                method: "PATCH",
                body: JSON.stringify({ title: "Instructor" }),
              });
            }
            await api(`/dynamics/${dynamicId}/instructor/live`, {
              method: "PATCH",
              body: JSON.stringify({ force_end: true, playing: false, last_game: { tap_out: false, ended_from_page: true } }),
            });
            return;
          }
          try {
            await api(`/dynamics/${dynamicId}/play-games/roulette/hold`, {
              method: "POST",
              body: JSON.stringify({ action: "tapout" }),
            });
          } catch (err) {
            if (!/no marbles are held/i.test(err.message || "")) throw err;
          }
          await api(`/dynamics/${dynamicId}/instructor/live`, {
            method: "PATCH",
            body: JSON.stringify({ force_end: true, last_game: { tap_out: true, ended_from_page: true } }),
          });
        }
        paintEndLive(false);
        if (opts.startHost && endLive) opts.startHost.appendChild(endLive);
        function syncActions() {
          if (!isDom) intro.textContent = "Fill in the media.";
          else if (sessionLive) intro.textContent = "The game is already running.";
          else if (orgasmPlan(marbles).denial) intro.textContent = "Denial marble pulled first. Stroke, then end in denial.";
          else if (orgasmPlan(marbles).denials > 0 && !milk.checked) intro.textContent = "They stroke first. Without milking, extra denial marbles end in denial.";
          else if (orgasmPlan(marbles).denials > 0 && milk.checked) {
            const n = orgasmPlan(marbles).denials;
            intro.textContent = `They stroke first. Then ${n} milking attempt${n === 1 ? "" : "s"}.`;
          }
          else if (marbles.length) intro.textContent = "This is the ending. Start when you're ready.";
          else intro.textContent = "Pull a marble. It sets the ending.";
          startButtons.forEach((btn) => {
            const auto = btn.dataset.mode === "auto";
            btn.textContent = auto
              ? "Start Automatic Game"
              : (sessionLive ? "Rejoin game" : "Start Interactive game");
            btn.classList.toggle("hidden", !sessionLive && !marbles.length);
          });
          if (forfeitBtn) {
            const plan = orgasmPlan(marbles);
            forfeitBtn.classList.toggle("hidden", !(plan.ruins || plan.orgasms) || sessionLive);
          }
        }
        async function forfeitRewards() {
          error.classList.add("hidden");
          forfeitBtn.disabled = true;
          try {
            const next = await api(`/dynamics/${dynamicId}/play-games/roulette/hold`, {
              method: "POST",
              body: JSON.stringify({ action: "forfeit" }),
            });
            const nextMarbles = (next.hold?.marbles || []).map(String).filter((m) => m === "O" || m === "D" || m === "R");
            marbles.splice(0, marbles.length, ...nextMarbles);
            if (rouletteGame) rouletteGame.hold = next.hold || null;
            if (orgasmPlan(marbles).orgasms < 2) orgasmChoice = "all";
            paintPlan();
            syncActions();
          } catch (err) {
            error.textContent = err.message || "Could not put them back";
            error.classList.remove("hidden");
          } finally {
            forfeitBtn.disabled = false;
          }
        }
        if (forfeitBtn) forfeitBtn.addEventListener("click", () => { forfeitRewards(); });
        if (subPlay) {
          subPlay.addEventListener("click", () => {
            openSession(dynamicId, { source: "live", rejoin: true, onClose: refreshMarbles });
          });
        }
        syncActions();
        async function onStart(event) {
          const mode = event.currentTarget?.dataset?.mode || "live";
          error.classList.add("hidden");
          if (sessionLive) {
            if (mode === "auto") {
              showToast("The automatic game is already running for them.");
              return;
            }
            openSession(dynamicId, { control: true, source: "roulette", onClose: refreshMarbles });
            return;
          }
          startButtons.forEach((node) => { node.disabled = true; });
          try {
            if (!(await persistConfig())) {
              startButtons.forEach((node) => { node.disabled = false; });
              return;
            }
            await api(`/dynamics/${dynamicId}/instructor/sessions`, {
              method: "POST",
              body: JSON.stringify({ title: "Instructor", source: "roulette" }),
            });
            await api(`/dynamics/${dynamicId}/instructor/live`, {
              method: "PATCH",
              body: JSON.stringify({
                invite: true,
                force_end: false,
                playing: false,
                paused: false,
                red_light: false,
                sub_away: false,
                cooldown: false,
                command: null,
                clear_command_event: true,
                script_text: "",
                belt: { rev: Date.now() % 1000000, index: 0, hold: "", phase: "", items: [] },
              }),
            });
            await api(`/dynamics/${dynamicId}/play-games/roulette/hold`, {
              method: "POST",
              body: JSON.stringify({ action: "play" }),
            }).catch(() => {});
            if (mode === "auto") {
              startButtons.forEach((node) => { node.disabled = false; });
              showToast("Automatic game is ready. Video and tasks run without you in the controls.");
              return;
            }
            openSession(dynamicId, { control: true, source: "roulette", onClose: refreshMarbles });
          } catch (err) {
            error.textContent = err.message || "Could not start";
            error.classList.remove("hidden");
            startButtons.forEach((node) => { node.disabled = false; });
          }
        }
        startButtons.forEach((btn) => btn.addEventListener("click", onStart));
        const mediaHelp = "Which videos play. Several tags mean a video that has any one of them. None checked plays every video.";
        const strokeHelp = "The speed range, and which grips the game may call. Grip stays on. During the game the keyholder can change grip and speed directly.";
        const orgasmHelp = "The marbles pulled for this game set these numbers. A denial pulled first means no orgasm and no ruin. Otherwise every ruin is finished before the orgasms, whatever order they were pulled. Tap out puts those marbles back and adds a denial from reserve.";
        const edgeHelp = "How often an edge is called, how long they have to get there, how long they hold it without cumming, and the hands-off rest after. I'm there starts the hold. I can't hold it runs an S&M task when any are checked, then Resume. Missing the time runs an S&M task too.";
        const taskHelp = "These fire during play. Stroke style, anal, nipples, and S&M. Cum eating waits until the ending. Hold breath uses the timer below.";
        const taskGroups = [...tasks.wrap.querySelectorAll("details.instructor-task-group")];
        const smSet = taskGroups.find((node) => node.querySelector("summary")?.textContent === "S&M");
        const poseSet = taskGroups.find((node) => node.querySelector("summary")?.textContent === "Poses");
        function besideTask(id, wrap) {
          const row = tasks.wrap.querySelector(`[data-task="${id}"]`);
          if (row && wrap) row.after(wrap);
        }
        [breath.wrap, exerciseReps.wrap, coldPlunge.wrap, coldShower.wrap, poseHold.wrap].forEach((wrap) => {
          wrap.classList.add("instructor-timing");
        });
        besideTask("breathPlay", breath.wrap);
        besideTask("squats", exerciseReps.wrap);
        besideTask("coldPlunge", coldPlunge.wrap);
        besideTask("coldShower", coldShower.wrap);
        if (smSet) smSet.append(el("label", { className: "instructor-check" }, [customOn, " Custom"]), custom);
        if (poseSet) poseSet.append(poseHold.wrap);
        const hideRest = !isDom && cfg.hide_settings !== false;
        const orgasmHead = titled("Orgasms", orgasmHelp);
        const taskHead = titled("During play", taskHelp);
        stack.appendChild(el("div", { className: "card stack" }, [
          el("h2", {}, "Game"),
          intro,
          isDom ? pulledBalls : null,
          opts.startHost ? null : el("div", { className: "row wrap" }, [forfeitBtn, subPlay, endLive]),
          isDom ? el("h3", {}, "Game duration") : null,
          isDom ? durationMin.wrap : null,
          isDom ? durationMax.wrap : null,
          fold("Media", mediaHelp, [
            el("p", { className: "muted" }, "Check any tags you want. A video plays if it has one of them. Leave them all off to play every video."),
            kindRow,
            slide.wrap,
            el("h3", {}, "Tags"),
            lists.box,
            el("label", { className: "instructor-check" }, [vault, " Also use chat vault media"]),
          ]),
          isDom ? el("label", { className: "instructor-check" }, [hide, " Hide settings"]) : null,
          hideRest ? null : fold("Stroke & Grip", strokeHelp, [
            el("p", { className: "muted" }, "Usually set by the sub. The keyholder can edit it, and can change grip and speed during the game."),
            strokeMin.wrap,
            strokeMax.wrap,
            el("p", {}, "Grips"),
            ...gripBoxes.map((row) => row.row),
          ]),
          hideRest ? null : orgasmHead.head,
          hideRest ? null : orgasmHead.note,
          hideRest ? null : orgasmLine,
          hideRest ? null : ruinLine,
          hideRest ? null : potLabel,
          hideRest ? null : potBox,
          hideRest ? null : denialLine,
          hideRest ? null : denialNote,
          hideRest ? null : milkLabel,
          hideRest ? null : milkBox,
          hideRest ? null : ruinCd.wrap,
          hideRest ? null : fold("Edging", edgeHelp, [
            minEdges.wrap,
            edgeFreq.wrap,
            edgeCd.wrap,
            edgeLimit.wrap,
            edgeHold.wrap,
          ]),
          hideRest ? null : taskHead.head,
          hideRest ? null : taskHead.note,
          hideRest ? null : freq.wrap,
          hideRest ? null : tasks.wrap,
          el("button", {
            type: "button",
            className: "ghost-btn",
            onClick: async () => {
              error.classList.add("hidden");
              try {
                if (!(await persistConfig())) return;
                showToast("Settings saved.");
                if (!embedded) renderHub(dynamicId, viewEl, opts);
              } catch (err) {
                error.textContent = err.message;
                error.classList.remove("hidden");
              }
            },
          }, "Save Settings for later"),
        ]));
      }

      if (!embedded) {
        stack.appendChild(el("button", {
          type: "button",
          className: "ghost-btn",
          onClick: () => navigate(`/dynamic/${dynamicId}/assistant/games/roulette`),
        }, "Back to Marbles"));
      }
      stack.addEventListener("click", (event) => {
        const btn = event.target.closest?.("button");
        if (!btn || !stack.contains(btn)) return;
        try { navigator.vibrate?.(15); } catch { /* ignore */ }
        btn.classList.remove("is-pulse");
        void btn.offsetWidth;
        btn.classList.add("is-pulse");
      });
      viewEl.replaceChildren(stack);
    } catch (err) {
      viewEl.replaceChildren(el("p", { className: "error" }, err.message || "Could not load Instructor"));
    }
  }

  global.UbetraInstructor = {
    renderHub,
    openSession,
    isOpen() { return overlayOpen; },
    handleIncomingCall(dynamicId, call) {
      if (overlayIncoming) overlayIncoming(dynamicId, call);
      else pendingIncoming = { dynamicId, call };
    },
  };
})(window);
