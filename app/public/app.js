// Detailed view. Values are rendered with textContent only.

const TOKEN = document.querySelector('meta[name="session-token"]').content;
const $ = (id) => document.getElementById(id);
let EXPLORER = '';

async function api(path, body) {
  const res = await fetch(`/api/${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { 'X-Session-Token': TOKEN, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
  return data;
}

function say(id, text, kind = '') { $(id).textContent = text; $(id).className = `status ${kind}`; }

function el(tag, ...content) {
  const e = document.createElement(tag);
  e.append(...content.map((c) => (c instanceof Node ? c : String(c))));
  return e;
}

function button(label, onclick) {
  const b = el('button', label);
  b.onclick = onclick;
  return b;
}

function fill(table, rows) {
  $(table).querySelector('tbody').replaceChildren(...rows.map((cells) => el('tr', ...cells.map((c) => el('td', c)))));
  $(table).hidden = !rows.length;
}

async function busy(status, wait, fn) {
  const all = [...document.querySelectorAll('button')];
  all.forEach((b) => { b.disabled = true; });
  say(status, wait);
  try { await fn(); } catch (err) { say(status, err.message, 'error'); } finally { all.forEach((b) => { b.disabled = false; }); }
}

const short = (a) => `${a.slice(0, 10)}…${a.slice(-6)}`;

function draw(s) {
  const d = s.device;
  $('device-info').hidden = !d;
  if (d) {
    const rows = [['Address', d.address], ['Security', d.asset], ['Receipts', d.receipts], ['Rules, SHA-256', d.rules], ['Public key', d.key]];
    $('device-info').replaceChildren(...rows.flatMap(([k, v]) => [el('dt', k), el('dd', el('code', v))]));
  }
  $('pair').hidden = !d || d.paired;
  $('trust').hidden = !d || d.known;
  $('register-note').textContent = s.register
    ? `AegisRegister on Sepolia, ${s.register.contract}. Holdings move only with the device's signature; the issuer has no function to move them.`
    : 'Sepolia is off (README): approvals and receipts work with the device alone, nothing is submitted.';
  fill('transfer-table', s.transfers.map((t) => {
    const last = el('span');
    if (t.tx) { const a = el('a', 'transaction'); a.href = `${EXPLORER}/tx/${t.tx}`; a.target = '_blank'; a.rel = 'noopener noreferrer'; last.append(a); }
    else if (t.decision === 'APPROVED' && s.register) last.append(button('submit', () => submit(t.id)));
    const decided = el('span', `${t.signed.amount} to ${t.signed.name}`);
    if (t.differs.length) decided.className = 'error';
    const decision = el('span', t.decision.toLowerCase(), ` (${t.error ?? t.reason})`);
    decision.className = t.error || t.decision !== 'APPROVED' ? 'refused' : 'done';
    return [t.seq, `${t.intended.amount} to ${t.intended.name}`, decided, decision, last];
  }));
}

async function balances() {
  const rows = await api('balances');
  fill('balance-table', rows.map((r) => [r.name, el('code', short(r.address)), r.shares]));
}

async function refresh() { draw(await api('status')); await balances().catch((err) => say('register-status', err.message, 'error')); }

$('connect').onclick = () => busy('device-status', 'Connecting…', async () => {
  const s = await api('connect', {});
  draw(s);
  if (s.changed) say('device-status', 'This is NOT the device seen before. Accept it only if you compared its address and know why it changed.', 'error');
  else say('device-status', s.device.paired ? 'Connected and paired.' : 'Connected. Pair it with the register next.', 'ok');
  await balances();
});

$('trust').onclick = () => busy('device-status', 'Checking…', async () => { draw(await api('trust', {})); say('device-status', 'Accepted.', 'ok'); });

$('pair').onclick = () => busy('device-status', 'Look at the device: compare the register, then hold approve.', async () => {
  const r = await api('pair', {});
  if (r.blocked) { say('device-status', r.blocked, 'error'); return; }
  draw(r);
  say('device-status', 'Paired.', 'ok');
});

$('transfer-form').onsubmit = (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  busy('transfer-status', 'Look at the device. Is it what you asked for? Hold approve, or press reject.', async () => {
    const r = await api('requests', { to: f.get('to'), amount: f.get('amount'), attack: f.get('attack') });
    const differs = r.differs.length ? ` The request was changed on the way: ${r.differs.join('; ')}.` : '';
    say('transfer-status', `${r.decision}: ${r.reason}. Signed receipt no. ${r.seq}.${differs}`, r.differs.length || r.decision !== 'APPROVED' ? 'error' : 'ok');
    await refresh();
  });
};

const submit = (id) => busy('transfer-status', 'Submitting to the register. About half a minute…', async () => {
  const r = await api(`requests/${id}/submit`, {});
  if (r.blocked) say('transfer-status', r.blocked, 'error');
  else say('transfer-status', 'Executed: the register checked the signature of the device.', 'ok');
  await refresh();
});

$('audit').onclick = () => busy('auditor-status', 'Reading the receipts from the device…', async () => {
  const r = await api('audit', {});
  fill('audit-table', r.rows.map((x) => [x.seq, `${x.amount} to ${x.to}`, x.decision.toLowerCase(), x.reason, x.register === null ? 'not submitted' : x.register ? 'executed' : 'not confirmed']));
  if (r.ok) say('auditor-status', `Receipts checked: ${r.rows.length}. Signatures valid, chain complete${r.rows.some((x) => x.register) ? ', consistent with the register' : ''}.`, 'ok');
  else say('auditor-status', r.findings.join('. '), r.ok === null ? '' : 'error');
});

$('save').onclick = () => busy('auditor-status', 'Reading the receipts from the device…', async () => {
  const receipts = await api('receipts', {});
  const a = el('a');
  a.href = URL.createObjectURL(new Blob([receipts.map((r) => `${JSON.stringify(r)}\n`).join('')], { type: 'application/x-ndjson' }));
  a.download = 'aegis_receipts_v2.jsonl';
  a.click();
  URL.revokeObjectURL(a.href);
  say('auditor-status', `${receipts.length} receipts saved.`, 'ok');
});

EXPLORER = (await api('config')).explorer;
const first = await api('status');
const option = (value, label) => { const o = el('option', label); o.value = value; return o; };
$('transfer-form').to.replaceChildren(...first.holders.map((h) => option(h.address, `${h.name}, ${h.country} (${short(h.address)})`)), option('0x000000000000000000000000000000000000bad1', 'Unknown address'));
$('transfer-form').attack.replaceChildren(...Object.entries(first.attacks).map(([k, v]) => option(k, v)));
draw(first);
