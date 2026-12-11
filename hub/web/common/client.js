/* Shared by the show, host and editor pages: live state, commands, keyboard map. Plain JS, no build step. */
"use strict";

const GSB = (() => {
  const params = new URLSearchParams(location.search);

  /* Live state. ?once=1 fetches one snapshot (headless screenshots), ?snap=<url> renders a stored snapshot
     (editor preview), otherwise Server-Sent Events with automatic reconnect (and polling as a fallback). */
  function connect(role, onState, onLink) {
    const link = onLink || (() => {});
    if (params.get("preview") === "1") {     // editor preview: the parent page sends made-up snapshots
      addEventListener("message", e => {
        if (e.source === window.parent && e.data && e.data.gsbSnapshot) onState(e.data.gsbSnapshot, performance.now());
      });
      if (window.parent !== window) window.parent.postMessage({ gsbPreviewReady: true }, "*");
      return;
    }
    if (params.get("snap")) {
      fetch(params.get("snap")).then(r => r.json()).then(s => onState(s, performance.now()));
      return;
    }
    const url = "/api/state?role=" + role;
    if (params.get("once") || !window.EventSource) {
      const poll = () => fetch(url, { cache: "no-store" })
        .then(r => (r.status === 401 ? Promise.reject("login") : r.json()))
        .then(s => { link(true); onState(s, performance.now()); })
        .catch(e => link(e === "login" ? "login" : false));
      poll();
      if (!params.get("once")) setInterval(poll, 1000);
      return;
    }
    let es = null;
    const open = () => {
      es = new EventSource("/api/events?role=" + role);
      es.addEventListener("state", ev => { link(true); onState(JSON.parse(ev.data), performance.now()); });
      es.onerror = () => {   // EventSource reconnects by itself (retry: 1000); a lost login stops it
        link(false);
        if (role === "host") whoami().then(w => { if (!w.host) { es.close(); link("login"); } }).catch(() => {});
      };
    };
    open();
  }

  function whoami() {
    return fetch("/api/whoami", { cache: "no-store" }).then(r => r.json());
  }

  function getJSON(url) {
    return fetch(url, { cache: "no-store" }).then(r => r.json().then(j => (r.ok ? j : Promise.reject(j.error || r.status))));
  }

  function postJSON(url, body) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) })
      .then(r => r.json().then(j => (r.ok ? j : Promise.reject(j.error || ("The hub didn't answer (error " + r.status + "). Try again.")))));
  }

  /* Every control sends the same commands to the server. */
  function cmd(name, args) {
    return fetch("/api/cmd", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cmd: name, args: args || {} }),
    }).then(r => r.json().then(j => (r.ok ? j : Promise.reject(j.error || ("The hub didn't answer (error " + r.status + "). Try again.")))));
  }

  /* Default keyboard / presenter-remote map. Remotes send PageDown/PageUp, B or "." (blank) and F5/Esc. */
  const KEYS = {
    " ": "next", "PageDown": "next", "ArrowRight": "next", "Enter": "next",
    "r": "judge_right", "w": "judge_wrong", "o": "open_buzzers", "a": "reveal", "x": "skip",
    "s": "show_scores", "l": "lobby",
    "p": "@pause", "b": "@pause", ".": "@pause", "m": "@mute",
  };

  function keyToCommand(e, state) {
    if (e.ctrlKey || e.altKey || e.metaKey) return null;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const c = KEYS[k];
    if (!c) return null;
    if (c === "@pause") return state && state.paused ? ["resume", {}] : ["pause", {}];
    if (c === "@mute") return ["mute", { on: !(state && state.sound && state.sound.muted) }];
    return [c, {}];
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  return { params, connect, cmd, keyToCommand, esc, KEYS, whoami, getJSON, postJSON };
})();
