// Simple view: one screen at a time, like the device. Same API and safeguards as the detailed view.
// Values are rendered as text only. Keys: the number of a choice (its position, so that AZERTY works too), or Enter for the green button.

const TOKEN = document.querySelector('meta[name="session-token"]').content;
const HOLDER_B = '0xd629fe69b0a3b8fce5f190f690b3e8e81179cbf9';
const CHOICES = [
  ['none', 'Honest computer'],
  ['insider', 'Hacked: other receiver'],
  ['amount', 'Hacked: more shares'],
  ['stranger', 'Hacked: unknown receiver'],
  ['after', 'Hacked: swap after approval'],
];
const $ = (id) => document.getElementById(id);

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

function el(tag, cls, ...children) {
  const e = document.createElement(tag);
  e.className = cls;
  e.append(...children);
  return e;
}
const line = (text, cls = 'say') => el('p', cls, text);
const row = (name, value) => el('div', 'row', el('span', '', name), el('span', '', value));
const panel = (label, value, address = '') => el('div', 'panel', el('span', 'dim', label), el('b', '', value), el('small', '', address));

// Shows one screen. keys: [label, action, class].
function show(title, color, body, keys = []) {
  $('title').textContent = title;
  $('title').className = color;
  $('body').replaceChildren(...body);
  $('keys').replaceChildren(...keys.map(([label, action, cls = '']) => {
    const b = el('button', cls, ...(Array.isArray(label) ? [el('i', '', label[0]), label[1]] : [label]));
    b.onclick = async () => {
      try { await action(); } catch (err) { show('ERROR', 'red', [line(err.message)], [['TRY AGAIN', start, 'go']]); }
    };
    return b;
  }));
}

const config = await api('config');
const register = (await api('status')).register;

function start() {
  show('AEGIS', '', [line('Hello', 'big'), line('Plug in the device.'), line('Wait until it says Ready.', 'say amber')], [['CONNECT', connect, 'go']]);
}

async function connect() {
  show('AEGIS', '', [line('Connecting', 'big'), line('One moment.', 'say dim')]);
  let s = await api('connect', {});
  if (s.changed) throw new Error('This is not the device seen before. Check it in the detailed view.');
  if (!s.device.paired) {
    show('NEW REGISTER', 'amber', [line('Look at the device.', 'big'), line('It shows the register it will sign for.'),
      ...(s.register ? [panel('REGISTER', 'Sepolia', s.register.contract)] : []), line('Correct? Hold APPROVE.', 'say amber')]);
    s = await api('pair', {});
    if (s.blocked) throw new Error(s.blocked);
  }
  choose();
}

function choose() {
  show('SEND', '', [line('250 shares', 'big'), line('to Holder B', 'big'), line('How does this computer behave?', 'say amber')],
    CHOICES.filter(([attack]) => register || attack !== 'after').map(([attack, label], i) => [[String(i + 1), label], () => send(attack), 'item']));
}

async function send(attack) {
  show('THIS COMPUTER SAYS', '', [line('250 shares', 'big'), panel('TO', 'Holder B', HOLDER_B),
    line('Now read the device.', 'say amber'), line('Same? Hold APPROVE.'), line('Different? Press REJECT.')]);
  const r = await api('requests', { to: HOLDER_B, amount: '250', attack });
  const changed = r.differs.length > 0;
  const approved = r.decision === 'APPROVED';
  let verdict = ['Nothing was signed.', 'say'];
  if (approved) verdict = changed ? ['The computer tricked you. The device showed the real transfer.', 'say bad'] : ['Signed by the device.', 'say good'];
  else if (changed) verdict = [r.decision === 'BLOCKED' ? 'The device stopped the attack by itself.' : 'You stopped the attack. Nothing was signed.', 'say good'];
  show(r.decision, approved ? 'green' : r.decision === 'EXPIRED' ? '' : 'red', [
    el('div', 'two', panel('YOU ASKED', '250', 'to Holder B'), panel('DEVICE SHOWED', String(r.signed.amount), `to ${r.signed.name}`)),
    line(...verdict), row('Reason', r.reason), row('Signed receipt no.', String(r.seq)),
    ...(r.ms >= 0 ? [row('Time to sign', `${(r.ms / 1000).toFixed(1)} s`)] : []),
  ], approved && !changed && register ? [['SUBMIT TO REGISTER', () => submit(r.id, attack), 'go']] : after());
}

const after = () => [['TRY ANOTHER', choose, 'go'], ['AUDIT', audit]];

async function submit(id, attack) {
  show('REGISTER', '', [line('Sending', 'big'), line('About half a minute.', 'say dim')]);
  const r = await api(`requests/${id}/submit`, {});
  if (r.refusedByRegister) {
    show('REFUSED', 'red', [line('No shares moved.', 'big'),
      ...(attack === 'after' ? [line('The computer swapped the receiver after your approval.')] : []), line(r.blocked, 'say good')], after());
  } else if (r.blocked) throw new Error(r.blocked);
  else {
    const a = el('a', '', 'see the transaction');
    a.href = `${config.explorer}/tx/${r.tx}`; a.target = '_blank'; a.rel = 'noopener noreferrer';
    show('EXECUTED', 'green', [line('250 shares moved', 'big'), line('to Holder B', 'big'), line('The register recognised the device.', 'say good'), el('p', 'say', a)], after());
  }
}

async function audit() {
  show('AUDIT', '', [line('Reading', 'big'), line('All receipts, from the device.', 'say dim')]);
  const r = await api('audit', {});
  const n = (d) => String(r.rows.filter((x) => x.decision === d).length);
  if (!r.ok) { show('AUDIT', r.ok === null ? '' : 'red', r.findings.map((f) => line(f)), after()); return; }
  show('AUDIT PASSED', 'green', [line(`${r.rows.length} receipt${r.rows.length === 1 ? '' : 's'}`, 'big'), line('All genuine and in order.', 'say good'),
    row('Approved', n('APPROVED')), row('Rejected', n('REJECTED')), row('Blocked by the rules', n('BLOCKED')), row('Expired', n('EXPIRED'))], [['TRY ANOTHER', choose, 'go']]);
}

document.addEventListener('keydown', (e) => {
  if (e.repeat || e.metaKey || e.ctrlKey || e.altKey || document.activeElement?.closest('a, button')) return;
  const keys = [...$('keys').children];
  const b = e.key === 'Enter' ? keys.find((k) => k.className === 'go') : keys.find((k) => k.querySelector('i')?.textContent === e.code.replace(/^(Digit|Numpad)/, ''));
  b?.click();
});

$('mode').textContent = `Research prototype, ${register ? 'Sepolia test network' : 'without Sepolia'}`;
start();
