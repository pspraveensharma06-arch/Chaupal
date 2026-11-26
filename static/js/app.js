// Raay client: live results over WebSocket, native share, web push.
(function () {
  "use strict";

  // ---------- Live results (Django Channels) ----------
  const subscribed = new Set();
  let socket = null;
  let retry = 1000;

  function pollIds(root) {
    return Array.from((root || document).querySelectorAll("[data-poll-live]")).map((el) => el.dataset.pollLive);
  }

  function subscribe(ids) {
    const fresh = ids.filter((id) => !subscribed.has(id));
    if (!fresh.length || !socket || socket.readyState !== WebSocket.OPEN) return;
    fresh.forEach((id) => subscribed.add(id));
    socket.send(JSON.stringify({ subscribe: fresh }));
  }

  function applyResults(data) {
    document.querySelectorAll(`[data-poll-live="${data.poll}"]`).forEach((card) => {
      card.querySelectorAll("[data-total]").forEach((el) => { el.textContent = compact(data.total); });
      const body = card.querySelector(`#poll-${data.poll}-body`);
      if (!body || !body.querySelector("[data-fill]")) return; // results not shown to this viewer yet
      data.options.forEach((o) => {
        const row = body.querySelector(`[data-opt="${o.id}"]`);
        if (!row) return;
        const fill = row.querySelector("[data-fill]");
        const pct = row.querySelector("[data-pct]");
        if (fill) { fill.style.animation = "none"; fill.style.setProperty("--w", o.pct + "%"); }
        if (pct) pct.textContent = o.pct + "%";
        const cnt = row.querySelector("[data-count]");
        if (cnt) cnt.textContent = compact(o.count);
      });
    });
  }

  function compact(n) {
    if (n >= 1e7) return (n / 1e7).toFixed(1).replace(".0", "") + " Cr";
    if (n >= 1e5) return (n / 1e5).toFixed(1).replace(".0", "") + " L";
    if (n >= 1e3) return (n / 1e3).toFixed(1).replace(".0", "") + "K";
    return String(n);
  }

  function connect() {
    if (document.body.dataset.auth !== "1" || !("WebSocket" in window)) return;
    if (!pollIds().length) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    socket = new WebSocket(`${proto}://${location.host}/ws/polls/`);
    socket.onopen = () => { retry = 1000; subscribed.clear(); subscribe(pollIds()); };
    socket.onmessage = (e) => { try { applyResults(JSON.parse(e.data)); } catch (_) {} };
    socket.onclose = () => { socket = null; setTimeout(connect, retry); retry = Math.min(retry * 2, 30000); };
  }

  document.addEventListener("DOMContentLoaded", connect);
  document.addEventListener("htmx:afterSettle", (e) => {
    if (!socket) connect(); else subscribe(pollIds(e.target));
  });

  // ---------- Share ----------
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-share]");
    if (!btn) return;
    const url = btn.dataset.url, title = btn.dataset.title;
    if (navigator.share) {
      try { await navigator.share({ title, text: title + " - Aapki raay kya hai?", url }); } catch (_) {}
    } else if (navigator.clipboard) {
      await navigator.clipboard.writeText(url);
      const old = btn.getAttribute("aria-label");
      btn.setAttribute("aria-label", "Link copy ho gaya");
      btn.classList.add("text-accent");
      setTimeout(() => { btn.classList.remove("text-accent"); btn.setAttribute("aria-label", old); }, 1500);
    }
  });

  // ---------- Suniye: read the question aloud (helps everyone, esp. in villages) ----------
  let speakingBtn = null;
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-speak]");
    if (!btn || !("speechSynthesis" in window)) return;
    const synth = window.speechSynthesis;
    if (speakingBtn === btn) { synth.cancel(); btn.classList.remove("speaking"); speakingBtn = null; return; }
    synth.cancel();
    if (speakingBtn) speakingBtn.classList.remove("speaking");
    const u = new SpeechSynthesisUtterance(btn.dataset.speak);
    const voice = synth.getVoices().find((v) => v.lang === "hi-IN") || synth.getVoices().find((v) => v.lang.startsWith("en-IN"));
    u.lang = voice ? voice.lang : "hi-IN";
    if (voice) u.voice = voice;
    u.rate = 0.95;
    u.onend = u.onerror = () => { btn.classList.remove("speaking"); speakingBtn = null; };
    btn.classList.add("speaking");
    speakingBtn = btn;
    synth.speak(u);
  });

  // ---------- Bolkar likhein: voice typing in Hindi/Hinglish ----------
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  function initMics(root) {
    if (!Recognition) return;
    (root || document).querySelectorAll("[data-mic]").forEach((btn) => { btn.hidden = false; });
  }
  document.addEventListener("DOMContentLoaded", () => initMics());
  document.addEventListener("htmx:afterSettle", (e) => initMics(e.target));
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-mic]");
    if (!btn || !Recognition) return;
    const area = btn.closest("form").querySelector("[data-mic-target]");
    const label = btn.querySelector("[data-mic-label]");
    if (btn._rec) { btn._rec.stop(); return; }
    const rec = new Recognition();
    rec.lang = "hi-IN";
    rec.interimResults = false;
    const base = area.value ? area.value.trimEnd() + " " : "";
    rec.onresult = (ev) => {
      area.value = (base + Array.from(ev.results).map((r) => r[0].transcript).join(" ")).slice(0, 500);
      area.dispatchEvent(new Event("input", { bubbles: true }));
    };
    rec.onend = rec.onerror = () => {
      btn._rec = null; btn.classList.remove("text-live");
      if (label) label.textContent = "Bolkar likhein";
    };
    btn._rec = rec;
    btn.classList.add("text-live");
    if (label) label.textContent = "Sun raha hoon...";
    rec.start();
  });

  // ---------- Awaaz mein jawab: record a voice reply and post it with the form's fields ----------
  if (navigator.mediaDevices && window.MediaRecorder) {
    document.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-record]");
      if (!btn) return;
      const form = btn.closest("form");
      const status = form.querySelector("[data-record-status]");
      const label = btn.querySelector("[data-record-label]");
      const show = (msg) => { if (status) { status.textContent = msg; status.classList.toggle("hidden", !msg); } };
      if (btn._rec && btn._rec.state === "recording") { btn._rec.stop(); return; }
      let stream;
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
      catch (_) { show("Mic ki permission nahi mili."); return; }
      const chunks = [];
      const rec = new MediaRecorder(stream);
      const started = Date.now();
      btn._rec = rec;
      btn.classList.add("recording");
      if (label) label.textContent = "Rokein";
      const timer = setInterval(() => {
        const s = Math.round((Date.now() - started) / 1000);
        show(`🔴 Bol rahe hain... ${s}s · bhejne ke liye dobara dabayein`);
        if (s >= 60) rec.stop();
      }, 250);
      rec.ondataavailable = (ev) => ev.data.size && chunks.push(ev.data);
      rec.onstop = async () => {
        clearInterval(timer);
        stream.getTracks().forEach((t) => t.stop());
        btn._rec = null;
        btn.classList.remove("recording");
        if (label) label.textContent = "Awaaz";
        const secs = Math.max(1, Math.round((Date.now() - started) / 1000));
        const fd = new FormData();
        fd.append("audio", new Blob(chunks, { type: rec.mimeType || "audio/webm" }), "awaaz.webm");
        fd.append("seconds", secs);
        const parent = form.querySelector("[name=parent]");
        if (parent) fd.append("parent", parent.value);
        show("Bhej rahe hain...");
        const r = await fetch(btn.dataset.url, { method: "POST", body: fd, headers: { "X-CSRFToken": csrf(), "HX-Request": "true" } });
        if (!r.ok) { show("Awaaz nahi gayi, dobara koshish karein."); return; }
        const target = document.querySelector(btn.dataset.target);
        const tpl = document.createElement("template");
        tpl.innerHTML = (await r.text()).trim();
        const fresh = tpl.content.firstElementChild;
        if (target && fresh) { target.replaceWith(fresh); if (window.htmx) window.htmx.process(fresh); }
        show("");
      };
      rec.start();
    });
  } else {
    document.addEventListener("DOMContentLoaded", () => document.querySelectorAll("[data-record]").forEach((b) => { b.hidden = true; }));
  }

  // ---------- Story pe daalo: share the vertical image (falls back to opening it) ----------
  document.addEventListener("click", async (e) => {
    const link = e.target.closest("[data-story]");
    if (!link || !navigator.canShare) return;
    e.preventDefault();
    try {
      const blob = await (await fetch(link.href)).blob();
      const file = new File([blob], "raay-story.png", { type: "image/png" });
      if (navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], title: link.dataset.title });
        return;
      }
    } catch (_) { /* cancelled or unsupported */ return; }
    window.open(link.href, "_blank", "noopener");
  });

  // ---------- Web push (Aaj Ka Sawaal reminder) ----------
  function urlB64ToUint8Array(base64) {
    const pad = "=".repeat((4 - (base64.length % 4)) % 4);
    const raw = atob((base64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  }

  function csrf() {
    try { return JSON.parse(document.body.getAttribute("hx-headers"))["X-CSRFToken"]; } catch (_) { return ""; }
  }

  document.addEventListener("alpine:init", () => {
    window.Alpine.data("raayPush", (publicKey) => ({
      supported: !!publicKey && "serviceWorker" in navigator && "PushManager" in window,
      done: false,
      async init() {
        if (!this.supported) return;
        const reg = await navigator.serviceWorker.getRegistration("/");
        this.done = !!(reg && (await reg.pushManager.getSubscription()));
      },
      async subscribe() {
        if (await Notification.requestPermission() !== "granted") return;
        const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
        await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.subscribe({
          userVisibleOnly: true, applicationServerKey: urlB64ToUint8Array(publicKey),
        });
        const resp = await fetch("/push/subscribe/", {
          method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
          body: JSON.stringify(sub.toJSON()),
        });
        this.done = resp.ok;
      },
    }));
  });
})();
