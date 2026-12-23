const GPIO = (() => {

  let pins = {};
  let order = [];

  const $ = id => document.getElementById(id);

  // [GPJ-01]
  function title(pin, p) {
    if (p.reserved) return `GPIO ${pin} — utilisée par ${p.reserved}`;
    const mode = { free: 'libre', output: 'sortie', input: 'entrée' }[p.mode] || p.mode;
    return `GPIO ${pin} — ${mode} · clic droit ou appui long : entrée/sortie`;
  }

  function classes(p) {
    return ['pin-btn',
      p.state ? 'active' : '',
      p.mode === 'input' ? 'input-mode' : '',
      p.reserved ? 'reserved' : ''].filter(Boolean).join(' ');
  }

  function render() {
    const grid = $('gpio-grid');
    if (!grid) return;
    grid.innerHTML = '';
    order.forEach(pin => {
      const p = pins[pin];
      const btn = document.createElement('button');
      btn.className = classes(p);
      btn.dataset.pin = pin;
      btn.title = title(pin, p);
      btn.disabled = !!p.reserved;
      btn.innerHTML = `<div class="pin-btn__dot"></div><span class="pin-btn__num">${pin}</span>`
        + (p.reserved ? `<span class="pin-btn__tag">${p.reserved.replace('Fonction alternative', 'ALT')}</span>` : '');
      btn.addEventListener('click', () => toggle(pin));
      btn.addEventListener('contextmenu', e => { e.preventDefault(); switchMode(pin); });
      grid.appendChild(btn);
    });
  }

  function update(pin) {
    const btn = document.querySelector(`.pin-btn[data-pin="${pin}"]`);
    const p = pins[pin];
    if (!btn || !p) return;
    btn.className = classes(p);
    btn.title = title(pin, p);
  }

  // [GPJ-02]
  async function toggle(pin) {
    const p = pins[pin];
    if (!p || p.reserved || p.mode === 'input') return;
    const next = !p.state;
    p.state = next;
    update(pin);
    const r = await App.api(`/api/gpio/${pin}`, 'POST', { state: next });
    if (!r.ok) {
      p.state = !next;
      update(pin);
      App.showToast(r.error || 'Erreur GPIO', 'red');
    } else {
      p.mode = 'output';
      update(pin);
    }
  }

  async function switchMode(pin) {
    const p = pins[pin];
    if (!p || p.reserved) return;
    const mode = p.mode === 'input' ? 'output' : 'input';
    const r = await App.api(`/api/gpio/${pin}/mode`, 'POST', { mode });
    if (!r.ok) return App.showToast(r.error || 'Erreur GPIO', 'red');
    p.mode = mode;
    p.state = false;
    update(pin);
  }

  // [GPJ-03]
  function applySnapshot(data) {
    pins = {};
    order = Object.keys(data.pins || {}).map(Number).sort((a, b) => a - b);
    order.forEach(pin => { pins[pin] = data.pins[pin]; });
    render();
    const badge = $('gpio-sim-badge');
    if (badge) badge.style.display = data.simulation ? 'inline-flex' : 'none';
    const hdr = $('gpio-header');
    if (hdr) hdr.textContent = data.header ? `${data.header} broches` : '';
  }

  function applyPinState(pin, state) {
    if (!pins[pin]) return;
    pins[pin].state = state;
    if (pins[pin].mode === 'free') pins[pin].mode = 'output';
    update(pin);
  }

  function applyInputs(map) {
    Object.entries(map || {}).forEach(([pin, state]) => {
      if (pins[pin] && pins[pin].state !== state) {
        pins[pin].state = state;
        update(pin);
      }
    });
  }

  return { applySnapshot, applyPinState, applyInputs };
})();
