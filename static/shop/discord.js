'use strict';
(() => {
  const root = document.querySelector('[data-discord-status-url]');
  if (!root) return;
  const fmt = new Intl.NumberFormat('pt-BR');
  const state = root.querySelector('[data-discord-state]');
  const join = root.querySelector('[data-discord-join]');
  const note = root.querySelector('[data-discord-note]');
  const defaultUrl = join.href;
  let running = false;
  const valid = value => Number.isSafeInteger(value) && value >= 0;
  const stat = (name, value) => {
    const el = root.querySelector('[data-discord-' + name + ']');
    el.hidden = !valid(value);
    el.querySelector('dd').textContent = valid(value) ? fmt.format(value) : '—';
  };
  async function update() {
    if (document.hidden || running) return;
    running = true;
    let data = {};
    const controller = new AbortController();
    const stop = setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch(root.dataset.discordStatusUrl, {credentials:'same-origin', signal:controller.signal});
      if (response.ok) data = await response.json() || {};
    } catch {} finally { clearTimeout(stop); running = false; }
    stat('members', data.members);
    stat('online', data.online);
    state.dataset.active = valid(data.online) && data.online > 0 ? 'true' : 'false';
    state.lastElementChild.textContent = valid(data.online)
      ? fmt.format(data.online) + (data.online === 1 ? ' pessoa online agora' : ' pessoas online agora')
      : 'Presença indisponível no momento.';
    const linked = typeof data.invite === 'string' && /^https:\/\/(?:discord\.gg\/|discord\.com\/invite\/)[A-Za-z0-9_-]{2,64}\/?$/.test(data.invite);
    join.href = linked ? data.invite : defaultUrl;
    join.firstElementChild.textContent = linked ? 'Entrar no Discord' : 'Abrir no Discord';
    note.hidden = linked;
  }
  update();
  setInterval(update, 90000);
  document.addEventListener('visibilitychange', update);
})();
