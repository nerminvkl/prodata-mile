/* ProData admin: obavijest o novim narudžbama.
 * Svakih 30 s provjerava /admin/narudzbe/status/. Kad stigne nova narudžba:
 * zvučni signal, obavijest u browseru (ako je dozvoljena) i poruka u uglu ekrana.
 */
(function () {
  var URL = "/admin/narudzbe/status/";
  var KEY = "pd_last_seen_order";
  var INTERVAL = 30000;
  var baseTitle = document.title.replace(/^\(\d+\)\s*/, "");

  function getLastSeen() {
    try { return parseInt(localStorage.getItem(KEY) || "0", 10); } catch (e) { return 0; }
  }
  function setLastSeen(id) {
    try { localStorage.setItem(KEY, String(id)); } catch (e) {}
  }

  function beep() {
    try {
      var Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      var ctx = new Ctx();
      [880, 1175].forEach(function (freq, i) {
        var o = ctx.createOscillator(), g = ctx.createGain();
        o.type = "sine"; o.frequency.value = freq;
        o.connect(g); g.connect(ctx.destination);
        var t = ctx.currentTime + i * 0.22;
        g.gain.setValueAtTime(0.0001, t);
        g.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.2);
        o.start(t); o.stop(t + 0.21);
      });
    } catch (e) {}
  }

  function toast(data) {
    var old = document.getElementById("pd-order-toast");
    if (old) old.remove();
    var l = data.latest;
    var el = document.createElement("div");
    el.id = "pd-order-toast";
    el.setAttribute("role", "alert");
    el.style.cssText = "position:fixed;right:20px;bottom:20px;z-index:99999;max-width:340px;" +
      "background:#fff;color:#111827;border:1px solid #e5e7eb;border-left:5px solid #ef4444;" +
      "border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.18);padding:14px 16px;font:14px/1.4 system-ui,sans-serif";
    el.innerHTML =
      '<div style="display:flex;justify-content:space-between;gap:12px;align-items:start">' +
        '<strong style="font-size:15px">🛒 Nova narudžba #' + l.id + '</strong>' +
        '<button type="button" aria-label="Zatvori" style="border:0;background:none;font-size:18px;line-height:1;cursor:pointer;color:#6b7280">×</button>' +
      '</div>' +
      '<div style="margin:6px 0 10px;color:#374151">' + escapeHtml(l.kupac) + ' — ' + l.ukupno + ' KM' +
        (data.count > 1 ? '<br><span style="color:#6b7280">Ukupno novih: ' + data.count + '</span>' : '') +
      '</div>' +
      '<div style="display:flex;gap:8px">' +
        '<a href="' + l.url + '" style="background:#1a7ff5;color:#fff;padding:6px 12px;border-radius:8px;text-decoration:none;font-weight:600">Otvori</a>' +
        '<a href="' + data.list_url + '" style="padding:6px 12px;border-radius:8px;text-decoration:none;color:#1a7ff5;border:1px solid #cfe2fd">Sve nove</a>' +
      '</div>';
    el.querySelector("button").onclick = function () { el.remove(); };
    document.body.appendChild(el);
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function desktopNotify(data) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    try {
      var n = new Notification("Nova narudžba #" + data.latest.id, {
        body: data.latest.kupac + " — " + data.latest.ukupno + " KM",
        tag: "pd-order-" + data.latest.id,
      });
      n.onclick = function () { window.focus(); location.href = data.latest.url; };
    } catch (e) {}
  }

  function check(first) {
    fetch(URL, { credentials: "same-origin", headers: { "Accept": "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        document.title = (data.count ? "(" + data.count + ") " : "") + baseTitle;
        var last = getLastSeen();
        if (!last) { setLastSeen(data.latest_id); return; }  // prvo pokretanje: bez alarma
        if (data.latest_id > last) {
          setLastSeen(data.latest_id);
          toast(data);
          beep();
          desktopNotify(data);
        }
      })
      .catch(function () {});
  }

  // Dozvola za obavijesti u browseru traži se na prvi klik (browseri to zahtijevaju)
  document.addEventListener("click", function ask() {
    document.removeEventListener("click", ask);
    if ("Notification" in window && Notification.permission === "default") {
      Notification.requestPermission();
    }
  });

  function start() {
    check(true);
    setInterval(check, INTERVAL);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) check();
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
