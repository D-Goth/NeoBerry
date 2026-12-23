const BT = (() => {

  const devices = new Map();
  let status = {};
  let target = null;
  let agentReq = null;

  const $ = id => document.getElementById(id);

  // [BTJ-01]
  const ICONS = {
    'audio-headphones': '🎧', 'audio-headset': '🎧', 'audio-speakers': '🔊',
    'audio-card': '🔊', 'input-mouse': '🖱', 'input-keyboard': '⌨',
    'input-gaming': '🎮', 'input-tablet': '✍', 'phone': '📱', 'computer': '💻',
  };

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function rssiBars(rssi) {
    if (rssi == null) return '';
    const n = rssi >= -55 ? 4 : rssi >= -67 ? 3 : rssi >= -80 ? 2 : 1;
    return '▂▄▆█'.slice(0, n).padEnd(4, '·') + ` ${rssi} dBm`;
  }

  function setFooter(msg, kind) {
    const el = $('bt-status-text');
    if (!el) return;
    el.textContent = msg;
    el.style.color = kind === 'bad' ? '#ff4444' : kind === 'ok' ? 'var(--pin-on)' : '';
  }

  async function call(url, body) {
    try {
      const r = await fetch(url, {
        method: body === undefined ? 'GET' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      return await r.json();
    } catch {
      return { ok: false, error: 'Erreur réseau' };
    }
  }

  // [BTJ-02]
  function applyStatus(st) {
    status = st || {};
    const toggle = $('bt-power-toggle');
    if (toggle) toggle.checked = !!status.powered;

    const box = $('bt-issue');
    const btn = $('bt-issue-btn');
    const issue = status.issue;
    if (box) {
      box.hidden = !issue;
      box.classList.toggle('bt-issue--bad', !!issue && issue.code !== 'powered_off');
      $('bt-issue-text').textContent = issue ? issue.message : '';
      btn.hidden = !(issue && issue.action);
      if (issue?.action === 'unblock') { btn.textContent = 'Débloquer'; btn.onclick = unblock; }
      if (issue?.action === 'power')   { btn.textContent = 'Allumer';   btn.onclick = () => setPower(true); }
    }

    const scanBtn = $('bt-scan-btn');
    if (scanBtn) {
      scanBtn.disabled = !status.powered;
      scanBtn.innerHTML = status.scanning ? '<span class="scan-ring"></span> Arrêter' : 'Démarrer le scan';
    }
    if (!issue) setFooter(status.adapter ? `Adaptateur ${status.adapter}` : 'Prêt');
  }

  async function refreshStatus() {
    applyStatus(await call('/api/bluetooth/status'));
  }

  async function unblock() {
    setFooter('Déblocage rfkill…');
    const r = await call('/api/bluetooth/unblock', {});
    if (!r.ok) setFooter(r.error, 'bad');
    refreshStatus();
  }

  async function setPower(on) {
    setFooter(on ? 'Allumage…' : 'Extinction…');
    const r = await call('/api/bluetooth/power', { on });
    if (!r.ok) setFooter(r.error, 'bad');
    refreshStatus();
  }

  // [BTJ-03]
  async function toggleScan() {
    if (status.scanning) {
      await call('/api/bluetooth/scan/stop', {});
      status.scanning = false;
      applyStatus(status);
      return;
    }
    const r = await call('/api/bluetooth/scan/start', {});
    if (!r.ok) return setFooter(r.error, 'bad');
    status.scanning = true;
    applyStatus(status);
    setFooter('Recherche des appareils à proximité (30 s)…');
  }

  function upsert(dev) {
    if (!dev || !dev.address) return;
    devices.set(dev.address, { ...(devices.get(dev.address) || {}), ...dev });
    render();
  }

  // [BTJ-04]
  async function action(name, mac, label) {
    setFooter(`${label}…`);
    const r = await call(`/api/bluetooth/${name}/${encodeURIComponent(mac)}`, {});
    if (!r.ok) return setFooter(r.error, 'bad');
    if (!r.pending) {
      setFooter('OK', 'ok');
      loadDevices();
    }
  }

  const pair       = mac => action('pair', mac, 'Jumelage en cours, suivez les instructions éventuelles');
  const connect    = mac => action('connect', mac, 'Connexion');
  const disconnect = mac => action('disconnect', mac, 'Déconnexion');
  const trust      = (mac, on) => action(on ? 'trust' : 'untrust', mac, on ? 'Approbation' : 'Retrait de l’approbation');

  async function remove(mac) {
    if (!confirm('Oublier cet appareil ? Il faudra le jumeler à nouveau.')) return;
    await action('remove', mac, 'Suppression');
    devices.delete(mac);
    if (target === mac) selectForSend(null);
    render();
  }

  function onResult(kind) {
    return res => {
      if (res.ok) setFooter(kind === 'pair' ? 'Jumelage réussi' : 'Terminé', 'ok');
      else setFooter(res.error, 'bad');
      hideAgent();
      loadDevices();
    };
  }

  // [BTJ-05]
  function onAgentRequest(req) {
    agentReq = req;
    const who = esc(req.name || req.device);
    const titles = {
      confirm:   `Le code ci-dessous s’affiche-t-il aussi sur <b>${who}</b> ?`,
      authorize: `Autoriser <b>${who}</b> à se connecter ?`,
      pin:       `Saisissez le code PIN de <b>${who}</b> :`,
      passkey:   `Saisissez la clé à 6 chiffres affichée sur <b>${who}</b> :`,
    };
    $('bt-agent-title').innerHTML = titles[req.kind] || who;
    $('bt-agent-code').textContent = req.code || '';
    const input = $('bt-agent-input');
    input.hidden = !(req.kind === 'pin' || req.kind === 'passkey');
    input.value = '';
    $('bt-agent').hidden = false;
    openModal();
    if (!input.hidden) input.focus();
  }

  function onAgentDisplay(d) {
    agentReq = null;
    $('bt-agent-title').innerHTML = `Tapez ce code sur <b>${esc(d.device)}</b> puis validez par Entrée :`;
    $('bt-agent-code').textContent = d.code;
    $('bt-agent-input').hidden = true;
    $('bt-agent').hidden = false;
    openModal();
  }

  async function agentAnswer(accept) {
    if (!agentReq) return hideAgent();
    const value = $('bt-agent-input').value.trim();
    const r = await call('/api/bluetooth/agent', { id: agentReq.id, accept, value });
    if (!r.ok) return setFooter(r.error, 'bad');
    hideAgent();
  }

  function hideAgent() {
    agentReq = null;
    const box = $('bt-agent');
    if (box) box.hidden = true;
  }

  function onAgentDone(d) {
    if (d.expired) setFooter('Demande de jumelage expirée', 'bad');
    if (!agentReq || agentReq.id === d.id) hideAgent();
  }

  function openModal() {
    const o = $('bt-modal-overlay');
    if (o && !o.classList.contains('open')) o.classList.add('open');
  }

  // [BTJ-06]
  async function sendData() {
    if (!target) return setFooter('Sélectionnez d’abord un appareil connecté', 'bad');
    const input = $('bt-send-input');
    const message = input.value;
    if (!message.trim()) return;
    const channel = parseInt($('bt-send-channel').value, 10) || 1;
    const r = await call('/api/bluetooth/send', { address: target, message, channel });
    log(r.ok ? `✓ ${r.bytes_sent} octets envoyés à ${target}` : `✗ ${r.error}`);
    if (r.ok) input.value = '';
  }

  function log(msg) {
    const el = $('bt-send-log');
    if (!el) return;
    const line = document.createElement('div');
    line.textContent = `[${new Date().toLocaleTimeString('fr-FR')}] ${msg}`;
    el.appendChild(line);
    el.scrollTop = el.scrollHeight;
  }

  function selectForSend(mac) {
    target = mac;
    const dev = mac && devices.get(mac);
    $('bt-send-target').textContent = dev ? `Cible : ${dev.name} (${mac})` : 'Sélectionnez un appareil connecté';
    if (dev) $('bt-send-input').focus();
    render();
  }

  // [BTJ-07]
  function row(d) {
    const btns = [];
    const m = esc(d.address);
    if (!d.paired) {
      btns.push(`<button class="bt-action bt-action--blue" data-action="bt-pair" data-mac="${m}">Jumeler</button>`);
    } else if (d.connected) {
      btns.push(`<button class="bt-action bt-action--blue" data-action="bt-select" data-mac="${m}">Données</button>`);
      btns.push(`<button class="bt-action bt-action--red" data-action="bt-disconnect" data-mac="${m}">Déconnecter</button>`);
    } else {
      btns.push(`<button class="bt-action bt-action--green" data-action="bt-connect" data-mac="${m}">Connecter</button>`);
    }
    if (d.paired) {
      btns.push(`<button class="bt-action" title="${d.trusted ? 'Retirer l’approbation' : 'Approuver (reconnexion auto)'}" data-action="bt-trust" data-mac="${m}" data-arg="${d.trusted ? 'off' : 'on'}">${d.trusted ? '★' : '☆'}</button>`);
      btns.push(`<button class="bt-action bt-action--red" title="Oublier l’appareil" data-action="bt-remove" data-mac="${m}">✕</button>`);
    }
    const state = d.paired
      ? (d.connected ? '<span class="text-green">● Connecté</span>' : '<span class="muted">○ Déconnecté</span>')
      : `<span class="bt-device__rssi">${rssiBars(d.rssi)}</span>`;
    return `
      <div class="bt-device ${d.connected ? 'connected' : ''} ${target === d.address ? 'selected' : ''}">
        <div class="bt-device__icon">${ICONS[d.icon] || '📡'}</div>
        <div class="bt-device__info">
          <div class="bt-device__name">${esc(d.name)}</div>
          <div class="bt-device__addr">${m} &nbsp;${state}</div>
        </div>
        <div class="bt-device__actions">${btns.join('')}</div>
      </div>`;
  }

  function render() {
    const all = [...devices.values()];
    const paired = all.filter(d => d.paired);
    const found = all.filter(d => !d.paired).sort((a, b) => (b.rssi ?? -999) - (a.rssi ?? -999));
    const empty = txt => `<span class="muted" style="font-size:.8rem">${txt}</span>`;
    const p = $('bt-paired-list');
    const f = $('bt-discovered-list');
    if (p) p.innerHTML = paired.length ? paired.map(row).join('') : empty('Aucun appareil jumelé');
    if (f) f.innerHTML = found.length ? found.map(row).join('')
      : empty(status.scanning ? 'Recherche…' : 'Aucun appareil détecté. Lancez un scan.');
  }

  async function loadDevices() {
    const r = await call('/api/bluetooth/devices');
    devices.clear();
    (r.devices || []).forEach(d => devices.set(d.address, d));
    render();
  }

  async function open() {
    await refreshStatus();
    await loadDevices();
  }

  function applySnapshot(data) {
    applyStatus(data);
    (data.paired || []).forEach(d => devices.set(d.address, d));
    render();
  }

  // [BTJ-08]
  function bind(socket) {
    socket.on('bt_status',          applyStatus);
    socket.on('bt_device_found',    upsert);
    socket.on('bt_device_update',   upsert);
    socket.on('bt_device_removed',  () => loadDevices());
    socket.on('bt_pair_result',     onResult('pair'));
    socket.on('bt_connect_result',  onResult('connect'));
    socket.on('bt_agent_request',   onAgentRequest);
    socket.on('bt_agent_display',   onAgentDisplay);
    socket.on('bt_agent_done',      onAgentDone);
  }

  return {
    bind, open, applySnapshot, setPower, toggleScan,
    pair, connect, disconnect, trust, remove,
    agentAnswer, sendData, selectForSend,
  };
})();
