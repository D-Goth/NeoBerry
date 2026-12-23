/**
 * NeoBerry v2 — app.js
 * WebSocket, horloge semaine, actions système, toasts.
 */

// [APP-02]
(() => {
  const meta = document.querySelector('meta[name="csrf-token"]');
  const token = meta ? meta.content : '';
  const native = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const method = (init.method || 'GET').toUpperCase();
    const url = typeof input === 'string' ? input : input.url;
    const sameOrigin = url.startsWith('/') || url.startsWith(location.origin);
    if (token && sameOrigin && !['GET', 'HEAD', 'OPTIONS'].includes(method)) {
      const headers = new Headers(init.headers || {});
      headers.set('X-CSRF-Token', token);
      init = { ...init, headers };
    }
    return native(input, init);
  };
})();

const App = (() => {

  let _socket = null;

  // ── WebSocket ──────────────────────────────────────────────────────────────

  // [APP-01]
  function safe(fn) {
    return (...args) => {
      try { fn(...args); } catch (err) { console.error('NeoBerry :', err); }
    };
  }

  function initSocket() {
    _socket = io({ reconnectionDelay: 1000 });

    _socket.on('connect', () => {
      _setBadge('ws-badge', 'ws-label', 'En ligne', true);
    });
    _socket.on('disconnect', () => {
      _setBadge('ws-badge', 'ws-label', 'Déconnecté', false);
    });
    _socket.on('connect_error', () => {
      _setBadge('ws-badge', 'ws-label', 'Erreur WS', false);
    });

    _socket.on('system_snapshot', safe((data) => {
      if (data.gpio)    GPIO.applySnapshot(data.gpio);
      if (data.system)  SystemWidget.update(data.system);
      if (data.network) NetworkWidget.update(data.network);
      if (data.storage) StorageWidget.update(data.storage);
      if (data.battery) BatteryWidget.applySnapshot(data.battery);
      if (data.bt)      BT.applySnapshot(data.bt);
    }));

    _socket.on('metrics', safe((data) => {
      if (data.gpio)    GPIO.applyInputs(data.gpio);
      if (data.system)  SystemWidget.update(data.system);
      if (data.network) NetworkWidget.update(data.network);
      if (data.storage) StorageWidget.update(data.storage);
      if (data.battery) BatteryWidget.update(data.battery);
    }));

    _socket.on('gpio_state', safe(({ pin, state }) => GPIO.applyPinState(pin, state)));
    BT.bind(_socket);
  }

  function getSocket() { return _socket; }

  // ── Horloge topbar — style v1 ─────────────────────────────────────────────

  function initClock() {
    function tick() {
      const now = new Date();
      const h   = String(now.getHours()).padStart(2, '0');
      const m   = String(now.getMinutes()).padStart(2, '0');
      const s   = String(now.getSeconds()).padStart(2, '0');
      const day = now.getDay();

      const elH = document.getElementById('topbar-h');
      const elM = document.getElementById('topbar-m');
      const elS = document.getElementById('topbar-s');
      if (elH) elH.textContent = h;
      if (elM) elM.textContent = m;
      if (elS) elS.textContent = s;

      document.querySelectorAll('.topbar__clock-days span').forEach(span => {
        span.classList.toggle('active', parseInt(span.dataset.day) === day);
      });
    }
    tick();
    setInterval(tick, 1000);
  }

  // ── Actions système ────────────────────────────────────────────────────────

  async function sysAction(action) {
    const labels = {
      reboot:   'Rebooter le Raspberry Pi ?',
      shutdown: 'Éteindre le Raspberry Pi ?',
      update:   'Lancer la mise à jour du système ?',
      restart:  'Redémarrer NeoBerry ?',
    };
    if (!confirm(labels[action] || `Action : ${action} ?`)) return;
    try {
      const r = await fetch(`/api/system/${action}`, { method: 'POST' });
      const d = await r.json();
      showToast(d.ok ? (d.message || 'OK') : (d.error || 'Erreur'), d.ok ? 'green' : 'red');
    } catch { showToast('Erreur réseau', 'red'); }
  }

  function resetLayout() {
    localStorage.removeItem('neoberry_layout');
    location.reload();
  }

  // ── Autostart toggle ───────────────────────────────────────────────────────

  async function loadAutostart() {
    try {
      const d = await api('/api/system/autostart', 'GET');
      _applyAutostart(d.enabled, d.ok);
    } catch {
      // hors RPi / service absent — on cache silencieusement
      const el = document.getElementById('ctrl-autostart');
      if (el) el.style.display = 'none';
    }
  }

  async function setAutostart(enable) {
    const status = document.getElementById('autostart-status');
    if (status) { status.textContent = '…'; status.className = 'ctrl-autostart__status'; }
    try {
      const d = await api('/api/system/autostart', 'POST', { enable });
      _applyAutostart(d.enabled, d.ok);
      showToast(enable ? 'Démarrage auto activé' : 'Démarrage auto désactivé',
                enable ? 'green' : 'red');
    } catch {
      showToast('Erreur', 'red');
    }
  }

  function _applyAutostart(enabled, ok) {
    const toggle = document.getElementById('autostart-toggle');
    const status = document.getElementById('autostart-status');
    if (toggle) toggle.checked = !!enabled;
    if (status) {
      if (!ok) {
        status.textContent = 'N/A';
        status.className = 'ctrl-autostart__status';
        const el = document.getElementById('ctrl-autostart');
        if (el) el.style.opacity = '.45';
      } else {
        status.textContent = enabled ? 'Activé' : 'Désactivé';
        status.className   = 'ctrl-autostart__status ' + (enabled ? 'on' : 'off');
      }
    }
  }

  // ── Toast ─────────────────────────────────────────────────────────────────

  function showToast(msg, type = 'red') {
    const colors = {
      red:   'var(--nb-red)',
      green: 'var(--pin-on)',
      amber: '#ff8c00',
    };
    const t = document.createElement('div');
    Object.assign(t.style, {
      position: 'fixed', bottom: '20px', right: '20px', zIndex: '999',
      padding: '9px 16px', borderRadius: '8px',
      background: colors[type] || colors.red,
      color: type === 'red' ? '#fff' : '#000',
      fontWeight: '700', fontSize: '.82rem',
      boxShadow: '0 4px 20px rgba(0,0,0,.5)',
      animation: 'fade-in .2s ease',
      fontFamily: 'var(--mono)',
    });
    t.textContent = msg;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 3000);
  }

  // ── Net badge ─────────────────────────────────────────────────────────────

  function updateNetBadge(online) {
    const el  = document.getElementById('net-badge');
    const lbl = document.getElementById('net-label');
    if (!el || !lbl) return;
    lbl.textContent = online ? 'En ligne' : 'Hors ligne';
    el.className = 'topbar__badge ' + (online ? 'topbar__badge--on' : 'topbar__badge--off');
  }

  // ── API helper ─────────────────────────────────────────────────────────────

  async function api(url, method = 'POST', body = null) {
    const opts = { method, headers: { 'Content-Type': 'application/json' } };
    if (body) opts.body = JSON.stringify(body);
    const r = await fetch(url, opts);
    return r.json();
  }

  // ── Helpers ────────────────────────────────────────────────────────────────

  function _setBadge(badgeId, labelId, text, online) {
    const badge = document.getElementById(badgeId);
    const label = document.getElementById(labelId);
    if (!badge || !label) return;
    label.textContent = text;
    badge.className   = `topbar__badge topbar__badge--${online ? 'on' : 'off'}`;
  }

  // ── Init ──────────────────────────────────────────────────────────────────

  // [APP-03]
  async function initInterval() {
    const sel = document.getElementById('refresh-interval');
    if (!sel) return;
    try {
      const s = await api('/api/settings', 'GET');
      if (s.interval) {
        if (![...sel.options].some(o => +o.value === s.interval)) sel.add(new Option(`${s.interval} s`, s.interval));
        sel.value = String(s.interval);
      }
    } catch {}
    sel.addEventListener('change', async () => {
      const r = await api('/api/settings', 'POST', { interval: +sel.value });
      showToast(r.ok ? `Rafraîchissement : ${sel.value} s` : (r.error || 'Erreur'), r.ok ? 'green' : 'red');
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initInterval();
    initClock();
    initSocket();
    setTimeout(loadAutostart, 800);
  });

  return { sysAction, resetLayout, setAutostart, showToast, updateNetBadge, api, getSocket };
})();

// [APP-04]
(() => {
  const clicks = {
    'bt-open':       () => openBluetooth(),
    'bt-close':      () => closeBluetooth(),
    'sys':           el => App.sysAction(el.dataset.arg),
    'layout-reset':  () => App.resetLayout(),
    'bt-agent':      el => BT.agentAnswer(el.dataset.arg === 'accept'),
    'bt-scan':       () => BT.toggleScan(),
    'bt-send':       () => BT.sendData(),
    'bt-pair':       el => BT.pair(el.dataset.mac),
    'bt-connect':    el => BT.connect(el.dataset.mac),
    'bt-disconnect': el => BT.disconnect(el.dataset.mac),
    'bt-select':     el => BT.selectForSend(el.dataset.mac),
    'bt-trust':      el => BT.trust(el.dataset.mac, el.dataset.arg === 'on'),
    'bt-remove':     el => BT.remove(el.dataset.mac),
  };
  const changes = {
    'autostart': el => App.setAutostart(el.checked),
    'bt-power':  el => BT.setPower(el.checked),
  };
  document.addEventListener('click', e => {
    const el = e.target.closest('[data-action]');
    if (el && clicks[el.dataset.action]) {
      e.preventDefault();
      clicks[el.dataset.action](el);
      return;
    }
    if (e.target.id === 'bt-modal-overlay') closeBluetooth();
  });
  document.addEventListener('change', e => {
    const el = e.target.closest('[data-action]');
    if (el && changes[el.dataset.action]) changes[el.dataset.action](el);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') closeBluetooth();
  });
})();

function openBluetooth()    { document.getElementById('bt-modal-overlay').classList.add('open'); BT.open(); }
function closeBluetooth(e)  { if (!e || e.target === document.getElementById('bt-modal-overlay')) document.getElementById('bt-modal-overlay').classList.remove('open'); }
