// Chaupal: live messages, presence, own-message styling, voice notes.
(function () {
  "use strict";
  const root = document.getElementById("chaupal");
  if (!root) return;
  const roomId = root.dataset.room;
  const uid = root.dataset.uid;
  const list = document.getElementById("msgs");

  function nearBottom() {
    return window.innerHeight + window.scrollY >= document.body.scrollHeight - 220;
  }
  function toBottom() { window.scrollTo({ top: document.body.scrollHeight }); }

  function markMine(scope) {
    if (!uid) return;
    (scope || list).querySelectorAll(".chp-msg").forEach((el) => {
      if (el.dataset.author === uid) el.classList.add("mine");
    });
  }

  function insertHtml(html, replaceId) {
    const tpl = document.createElement("template");
    tpl.innerHTML = html.trim();
    const el = tpl.content.firstElementChild;
    if (!el) return;
    const existing = document.getElementById(el.id);
    if (existing) {
      existing.replaceWith(el);
    } else if (replaceId) {
      return; // update for a message we don't show
    } else {
      const stick = nearBottom();
      list.appendChild(el);
      if (stick) toBottom();
    }
    document.getElementById("chp-empty")?.remove();
    markMine(el.parentElement);
    if (window.htmx) window.htmx.process(el);
  }

  // Own POST responses arrive here too (hx-swap beforeend); de-duplicate against the socket copy
  document.addEventListener("htmx:beforeSwap", (e) => {
    if (e.detail.target !== list || !e.detail.xhr) return;
    if (e.detail.xhr.status >= 400) {
      e.detail.shouldSwap = false;
      alert(e.detail.xhr.responseText || "Kuch gadbad hui");
      return;
    }
    e.detail.shouldSwap = false;
    insertHtml(e.detail.serverResponse);
    toBottom();
  });
  document.addEventListener("htmx:afterSwap", () => markMine());

  // ---------- live socket ----------
  let sock = null, retry = 1000, beat = null;
  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    sock = new WebSocket(`${proto}://${location.host}/ws/chaupal/${roomId}/`);
    sock.onopen = () => {
      retry = 1000;
      clearInterval(beat);
      beat = setInterval(() => { if (sock.readyState === 1) sock.send("{}"); }, 30000);
    };
    sock.onmessage = (e) => {
      let d; try { d = JSON.parse(e.data); } catch (_) { return; }
      if (d.type === "msg") insertHtml(d.html);
      else if (d.type === "update") insertHtml(d.html, d.id);
      else if (d.type === "presence") {
        const wrap = document.getElementById("chp-presence-wrap");
        if (wrap) wrap.innerHTML = d.html;
      }
    };
    sock.onclose = () => { clearInterval(beat); setTimeout(connect, retry); retry = Math.min(retry * 2, 30000); };
  }

  markMine();
  toBottom();
  connect();

  // ---------- voice note (tap to start, tap again to send) ----------
  const btn = document.querySelector("[data-voice-note]");
  const status = document.querySelector("[data-voice-status]");
  if (!btn) return;
  if (!navigator.mediaDevices || !window.MediaRecorder) { btn.hidden = true; return; }
  let rec = null, chunks = [], started = 0, timer = null;

  function csrf() {
    try { return JSON.parse(document.body.getAttribute("hx-headers"))["X-CSRFToken"]; } catch (_) { return ""; }
  }
  function say(msg) { status.textContent = msg; status.classList.toggle("hidden", !msg); }

  btn.addEventListener("click", async () => {
    if (rec && rec.state === "recording") { rec.stop(); return; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch (_) { say("Mic ki permission nahi mili."); return; }
    chunks = [];
    rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = async () => {
      clearInterval(timer);
      stream.getTracks().forEach((t) => t.stop());
      btn.classList.remove("text-live");
      const secs = Math.max(1, Math.round((Date.now() - started) / 1000));
      const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
      say("Bhej rahe hain...");
      const fd = new FormData();
      fd.append("audio", blob, "awaaz.webm");
      fd.append("seconds", secs);
      const r = await fetch(btn.dataset.url, { method: "POST", body: fd, headers: { "X-CSRFToken": csrf() } });
      if (r.ok) { insertHtml(await r.text()); toBottom(); say(""); }
      else say(await r.text());
    };
    rec.start();
    started = Date.now();
    btn.classList.add("text-live");
    timer = setInterval(() => {
      const s = Math.round((Date.now() - started) / 1000);
      say(`🔴 Bol rahe hain... ${s}s (rokne ke liye mic dabayein)`);
      if (s >= 60) rec.stop();
    }, 250);
  });
})();
