const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
async function api(url, opts = {}) {
  const r = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || 'Request failed');
  return j;
}
const fmt = (x, d = 1) => (x == null ? '--' : Number(x).toFixed(d));
const pill = (id, cls, text) => { const e = $(id); e.className = 'pill ' + (cls || ''); e.textContent = text; };
const bar = (id, pct) => { $(id).style.width = Math.max(0, Math.min(100, pct || 0)) + '%'; };

const STATE = {
  NORMAL: { key: 'normal', icon: '✓', hint: 'All readings are within safe limits.' },
  'GAS LEAK': { key: 'gas', icon: '!', hint: 'Gas level is above the warning threshold. Ventilate and check the source.' },
  OVERHEATING: { key: 'heat', icon: '↑', hint: 'Temperature is above the limit. Check what is heating up.' },
  'HIGH FIRE RISK': { key: 'fire', icon: '!!', hint: 'Flame, or heat together with gas, was detected. Act now.' },
};
const CODE = ['NORMAL', 'GAS LEAK', 'OVERHEATING', 'HIGH FIRE RISK'];

/* ---------- navigation ---------- */
function route() {
  const pages = [...document.querySelectorAll('.page')].map(p => p.id);
  const id = pages.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'dashboard';
  document.querySelectorAll('.page').forEach(p => p.classList.toggle('active', p.id === id));
  document.querySelectorAll('nav a').forEach(a => a.classList.toggle('active', a.getAttribute('href') === '#' + id));
  $('sidebar').classList.remove('open');
  if (id === 'analytics') loadHistory();
  if (id === 'alerts') loadAlerts();
  if (id === 'config') loadConfig();
}
window.addEventListener('hashchange', route);
$('menuBtn').onclick = () => $('sidebar').classList.toggle('open');

/* ---------- live dashboard ---------- */
function render(d) {
  const v = d.values, b = d.blynk, t = d.thingspeak;
  let msg = '';
  if (!b.configured) msg = 'Add your Blynk token and ThingSpeak Write API Key on the Configuration page.';
  else if (b.apiOk === false) msg = 'Cannot read Blynk right now: ' + (b.error || 'unknown error');
  else if (b.device === 'offline') msg = 'The Pico W looks offline. Showing the last values it sent.';
  $('banner').textContent = msg; $('banner').hidden = !msg;

  const online = b.device === 'online';
  $('sideDot').className = 'dot ' + (online ? 'on' : b.device === 'offline' ? 'off' : '');
  $('sideText').textContent = online ? 'Pico W online' : b.device === 'offline' ? 'Pico W offline' : b.configured ? 'Waiting for Pico W' : 'Not configured';
  $('alertBadge').hidden = !d.activeAlerts; $('alertBadge').textContent = d.activeAlerts;
  document.querySelectorAll('#dashboard .card').forEach(c => c.classList.toggle('stale', b.device === 'offline'));
  $('lastUpdate').textContent = b.lastSeen ? 'Last update ' + new Date(b.lastSeen * 1000).toLocaleTimeString() : 'Waiting for data…';

  if (v) {
    const st = STATE[v.status];
    $('beacon').dataset.state = st ? st.key : 'unknown';
    $('beaconIcon').textContent = st ? st.icon : '?';
    $('beaconText').textContent = v.status === 'UNKNOWN' ? 'No status yet' : v.status.charAt(0) + v.status.slice(1).toLowerCase();
    $('beaconHint').textContent = st ? st.hint : 'Waiting for the Pico W to report a status.';

    $('lm35').textContent = fmt(v.lm35);
    bar('lm35Bar', ((v.lm35 ?? 0) / 60) * 100);
    if (v.lm35 == null) pill('lm35Pill', '', 'No data');
    else if (v.lm35 > d.tempLimit) pill('lm35Pill', 'heat', 'Overheating');
    else pill('lm35Pill', 'ok', 'Normal');

    $('dht').textContent = fmt(v.dht);
    bar('dhtBar', ((v.dht ?? 0) / 60) * 100);
    pill('dhtPill', v.dht == null ? 'warn' : 'ok', v.dht == null ? 'Sensor unavailable' : 'Available');

    $('hum').textContent = fmt(v.humidity, 0);
    bar('humBar', v.humidity);
    pill('humPill', v.humidity == null ? '' : 'ok', v.humidity == null ? 'No data' : v.humidity > 85 ? 'Very humid' : v.humidity < 20 ? 'Very dry' : 'Comfortable');

    $('gas').textContent = fmt(v.gas, 0);
    bar('gasBar', ((v.gas ?? 0) / 65535) * 100);
    if (v.gas == null) pill('gasPill', '', 'No data');
    else if (v.status === 'GAS LEAK') pill('gasPill', 'warn', 'Gas leak');
    else pill('gasPill', 'ok', 'No gas alarm');

    $('flame').textContent = v.flame ? 'FLAME DETECTED' : 'No flame';
    pill('flamePill', v.flame ? 'bad' : 'ok', v.flame ? 'Danger' : 'Clear');
    $('buzzer').textContent = v.buzzer ? 'On' : 'Off';
    $('led').textContent = v.led ? 'On' : 'Off';
  } else {
    $('beacon').dataset.state = 'unknown'; $('beaconIcon').textContent = '…';
    $('beaconText').textContent = 'No data yet';
    $('beaconHint').textContent = 'Save your credentials and power on the Pico W.';
  }

  const dev = { online: ['Online', 'ok'], offline: ['Offline', 'bad'], unknown: ['Waiting', ''] }[b.device];
  const ok = (cond, yes, no) => cond ? [yes, 'ok'] : [no, 'warn'];
  const rows = [
    ['Raspberry Pi Pico W', ...dev],
    ['Wi-Fi (from heartbeat)', ...(online ? ['Connected', 'ok'] : b.device === 'offline' ? ['No signal', 'bad'] : ['Unknown', ''])],
    ['Blynk', ...(!b.configured ? ['Not configured', ''] : b.apiOk ? ['Connected', 'ok'] : ['Error', 'bad'])],
    ['ThingSpeak', ...(!t.configured ? ['Not configured', ''] : !t.channelKnown ? ['Waiting for channel ID', 'warn'] : t.reachable ? ['Connected', 'ok'] : ['Error', 'bad'])],
    ['Last sensor update', b.lastSeen ? new Date(b.lastSeen * 1000).toLocaleString() : '--', ''],
    ['Last ThingSpeak upload', t.lastUpload ? new Date(t.lastUpload).toLocaleString() : '--', ''],
    ['LM35', ...ok(v && v.lm35 != null, 'Available', 'No data')],
    ['DHT22', ...ok(v && v.dht != null, 'Available', 'Unavailable')],
    ['MQ-2', ...ok(v && v.gas != null, 'Available', 'No data')],
    ['Operating status', v ? v.status : '--', v && STATE[v.status] ? ({ normal: 'ok', gas: 'warn', heat: 'heat', fire: 'bad' })[STATE[v.status].key] : ''],
  ];
  $('sysGrid').innerHTML = rows.map(([k, val, c]) =>
    `<article class="glass card"><h3>${esc(k)}</h3><span class="pill ${c}">${esc(val)}</span></article>`).join('')
    + (t.error ? `<article class="glass card"><h3>ThingSpeak message</h3><span class="muted">${esc(t.error)}</span></article>` : '');
}
async function refresh() {
  try { render(await api('/api/live')); }
  catch { $('banner').textContent = 'The website server is not responding. Is it still running?'; $('banner').hidden = false; }
}
setInterval(refresh, 3000);

/* ---------- analytics ---------- */
function makeChart(id, color, o = {}) {
  return new Chart($(id), {
    type: 'line',
    data: { labels: [], datasets: [{ data: [], borderColor: color, borderWidth: 2, tension: .3, pointRadius: 0, pointHoverRadius: 4,
      fill: true, stepped: !!o.stepped, spanGaps: true,
      backgroundColor: ctx => { const g = ctx.chart.ctx.createLinearGradient(0, 0, 0, 250); g.addColorStop(0, color + '66'); g.addColorStop(1, color + '00'); return g; } }] },
    options: { responsive: true, maintainAspectRatio: false, animation: { duration: 500 }, interaction: { mode: 'index', intersect: false },
      plugins: { legend: { display: false }, tooltip: { callbacks: o.label ? { label: c => o.label(c.parsed.y) } : {} } },
      scales: { x: { ticks: { maxTicksLimit: 6, maxRotation: 0, color: '#8ea3c4' }, grid: { display: false } },
                y: { min: o.min, max: o.max, ticks: { color: '#8ea3c4', stepSize: o.step, callback: o.tick }, grid: { color: 'rgba(160,200,255,.08)' } } } }
  });
}
const H = {
  lm35: makeChart('hc-lm35', '#22d3ee'), dht: makeChart('hc-dht', '#3b82f6'),
  humidity: makeChart('hc-humidity', '#a78bfa'), gas: makeChart('hc-gas', '#22c55e'),
  flame: makeChart('hc-flame', '#fb923c', { stepped: true, min: 0, max: 1, step: 1, tick: v => ['No flame', 'Flame'][v], label: v => v ? 'Flame detected' : 'No flame' }),
  status: makeChart('hc-status', '#ef4444', { stepped: true, min: 0, max: 3, step: 1, tick: v => ['Normal', 'Gas leak', 'Overheating', 'High risk'][v], label: v => CODE[v] || v }),
};
let range = '1h';
async function loadHistory() {
  $('histMsg').textContent = 'Loading history…';
  try {
    const { feeds } = await api('/api/history?range=' + range);
    const short = range === '1h' || range === '6h';
    const labels = feeds.map(f => new Date(f.t).toLocaleString([], short ? { hour: '2-digit', minute: '2-digit' } : { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }));
    for (const k of Object.keys(H)) { H[k].data.labels = labels; H[k].data.datasets[0].data = feeds.map(f => f[k]); H[k].update(); }
    $('histMsg').textContent = feeds.length ? `${feeds.length} readings from ThingSpeak.` : 'No readings in this period yet.';
  } catch (e) { $('histMsg').textContent = e.message; }
}
$('rangeSeg').onclick = e => {
  const b = e.target.closest('button'); if (!b) return;
  range = b.dataset.r;
  document.querySelectorAll('#rangeSeg button').forEach(x => x.classList.toggle('on', x === b));
  loadHistory();
};

/* ---------- alerts ---------- */
async function loadAlerts() {
  const list = await api('/api/alerts');
  const cls = { 'GAS LEAK': 'warn', OVERHEATING: 'heat', 'HIGH FIRE RISK': 'bad', 'DEVICE OFFLINE': '' };
  $('alertBody').innerHTML = list.length ? list.map(a => `<tr>
    <td><span class="pill ${cls[a.type] || ''}">${esc(a.type)}</span></td><td>${esc(a.sensor)}</td><td>${esc(a.reading)}</td>
    <td>${new Date(a.time).toLocaleString()}</td><td><span class="pill ${a.status === 'ACTIVE' ? 'bad' : 'ok'}">${a.status === 'ACTIVE' ? 'Active' : 'Resolved'}</span></td></tr>`).join('')
    : '<tr><td colspan="5" class="muted">No alerts yet.</td></tr>';
}
$('clearAlerts').onclick = async () => { if (confirm('Clear the whole alert log?')) { await api('/api/alerts', { method: 'DELETE' }); loadAlerts(); } };
setInterval(() => { if (location.hash === '#alerts') loadAlerts(); }, 5000);

/* ---------- configuration ---------- */
const say = (text, cls) => { $('cfgMsg').textContent = text; $('cfgMsg').className = 'msg ' + (cls || ''); };
let configured = false;
function lock(locked) {
  $('blynkToken').disabled = $('tsKey').disabled = locked;
  $('saveBtn').disabled = locked; $('editBtn').disabled = !locked;
  ['testBlynk', 'testTs', 'dlBtn'].forEach(id => $(id).disabled = !configured);
}
async function loadConfig() {
  const c = await api('/api/config');
  configured = c.blynkConfigured && c.thingspeakConfigured;
  $('blynkToken').value = ''; $('tsKey').value = '';
  $('blynkToken').placeholder = c.blynkConfigured ? c.blynkToken : '32 characters';
  $('tsKey').placeholder = c.thingspeakConfigured ? c.thingspeakKey : '16 characters';
  lock(configured);
}
$('editBtn').onclick = () => { lock(false); $('editBtn').disabled = true; say('Leave a field empty to keep its saved value.'); };
$('saveBtn').onclick = async () => {
  try {
    await api('/api/config', { method: 'POST', body: JSON.stringify({ blynkToken: $('blynkToken').value, thingspeakWriteKey: $('tsKey').value }) });
    await loadConfig(); say('Saved. Now test each connection, then download the Pico W code.', 'ok');
  } catch (e) { say(e.message, 'bad'); }
};
for (const [btn, svc] of [['testBlynk', 'blynk'], ['testTs', 'thingspeak']]) {
  $(btn).onclick = async () => {
    say('Testing…');
    try { say((await api('/api/test/' + svc, { method: 'POST' })).message, 'ok'); }
    catch (e) { say(e.message, 'bad'); }
  };
}
$('dlBtn').onclick = async () => {
  try {
    const r = await fetch('/api/firmware');
    if (!r.ok) throw new Error((await r.json()).error);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await r.blob()); a.download = 'pico_w_code.zip'; a.click();
    say('Downloaded pico_w_code.zip. Unzip it and set your Wi-Fi name and password in config.py.', 'ok');
  } catch (e) { say(e.message, 'bad'); }
};

route(); refresh();
