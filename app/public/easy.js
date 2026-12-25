// Simple view: one step at a time. Same API and safeguards as the detailed view. Values are
// rendered with textContent only.

const TOKEN = document.querySelector('meta[name="session-token"]').content;
const HOLDER_B = '0xd629fe69b0a3b8fce5f190f690b3e8e81179cbf9';
const $ = (id) => document.getElementById(id);
let EXPLORER = '';
const state = { attack: 'none', id: null, register: false };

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

function say(n, headline, kind = '', details = []) {
  $(`say-${n}`).replaceChildren(headline, ...details.map((d) => {
    const s = document.createElement('small');
    s.append(d);
    return s;
  }));
  $(`say-${n}`).className = `answer ${kind}`;
}

// executed: false when nothing was submitted, so that step 4 is not shown as done.
function go(step, executed = true) {
  for (let i = 1; i <= 5; i += 1) {
    const skipped = i === 4 && step === 5 && !executed;
    $(`dot-${i}`).className = `dot${skipped ? '' : i < step ? ' done' : i === step ? ' now' : ''}`;
    $(`step-${i}`).hidden = skipped || i > step;
  }
  $('again').hidden = step < 3;
}

async function busy(n, fn) {
  const all = [...document.querySelectorAll('button')];
  all.forEach((b) => { b.disabled = true; });
  try { await fn(); } catch (err) { say(n, err.message, 'no'); } finally { all.forEach((b) => { b.disabled = false; }); }
}

function reset() {
  state.id = null;
  for (let i = 2; i <= 5; i += 1) say(i, '');
  $('real').textContent = 'look at its screen';
  $('real-address').textContent = '';
  $('real-box').classList.remove('bad');
  go(2);
}

document.querySelectorAll('[data-attack]').forEach((b) => {
  b.onclick = () => {
    state.attack = b.dataset.attack;
    document.querySelectorAll('[data-attack]').forEach((x) => {
      x.classList.toggle('on', x === b);
      x.setAttribute('aria-checked', String(x === b));
    });
    reset();
  };
});

$('connect').onclick = () => busy(1, async () => {
  say(1, 'Connecting…', 'wait');
  let s = await api('connect', {});
  if (s.changed) { say(1, 'This is not the device seen before. Check it in the detailed view.', 'no'); return; }
  if (!s.device.paired) {
    say(1, 'Look at the device: it shows the register it will sign for. Hold approve to accept it.', 'wait');
    s = await api('pair', {});
    if (s.blocked) { say(1, s.blocked, 'no'); return; }
  }
  say(1, 'Connected.', 'yes', [`Compare with the device: ${s.device.address}`]);
  reset();
});

$('send').onclick = () => busy(3, async () => {
  say(2, 'Sent. Now look at the device.', 'wait');
  go(3);
  say(3, 'Waiting for your decision on the device…', 'wait');
  const r = await api('requests', { to: HOLDER_B, amount: '250', attack: state.attack });
  state.id = r.id;
  const changed = r.differs.length > 0;
  $('real').textContent = `${r.signed.amount} to ${r.signed.name}`;
  $('real-address').textContent = r.signed.to;
  $('real-box').classList.toggle('bad', changed);
  const receipt = `Signed receipt no. ${r.seq}`;
  if (r.decision === 'BLOCKED') { say(3, `The device refused by itself: ${r.reason.toLowerCase()}.`, 'yes', [receipt]); go(5, false); }
  else if (r.decision !== 'APPROVED') {
    say(3, changed ? 'Well spotted. The attack failed: nothing was signed.' : 'Not approved: nothing was signed.', changed ? 'yes' : 'warn', [`${r.reason}. ${receipt}`]);
    go(5, false);
  } else if (changed) {
    say(3, 'You approved a transfer you did not ask for. The device showed the real one: reading it is the last line of defence.', 'no', [receipt]);
    go(5, false);
  } else {
    say(3, 'Approved by hand and signed.', 'yes', [receipt]);
    go(state.register ? 4 : 5, state.register);
  }
});

$('submit').onclick = () => busy(4, async () => {
  say(4, 'Submitting. About half a minute…', 'wait');
  const r = await api(`requests/${state.id}/submit`, {});
  if (r.refusedByRegister) say(4, state.attack === 'after' ? 'The computer swapped the receiver after your approval. The register refused.' : 'The register refused.', state.attack === 'after' ? 'yes' : 'no', [r.blocked]);
  else if (r.blocked) { say(4, r.blocked, 'no'); return; }
  else {
    const a = document.createElement('a');
    a.href = `${EXPLORER}/tx/${r.tx}`; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = 'see it on the explorer';
    say(4, 'Executed. The register recognised the signature of the device.', 'yes', [a]);
  }
  go(5);
});

$('audit').onclick = () => busy(5, async () => {
  say(5, 'Reading the receipts from the device…', 'wait');
  const r = await api('audit', {});
  if (r.ok) {
    const n = (d) => r.rows.filter((x) => x.decision === d).length;
    say(5, r.rows.length === 1 ? 'One receipt, genuine.' : `${r.rows.length} receipts, all genuine and in order.`, 'yes', [`${n('APPROVED')} approved, ${n('REJECTED')} rejected, ${n('BLOCKED')} blocked by the rules, ${n('EXPIRED')} expired`]);
  } else say(5, r.findings.join('. '), r.ok === null ? 'wait' : 'no');
});

$('again').onclick = reset;

EXPLORER = (await api('config')).explorer;
state.register = Boolean((await api('status')).register);
$('after-choice').hidden = !state.register;
$('mode').textContent = state.register ? 'Transfers are executed on the Sepolia test network.' : 'Without Sepolia: approvals and receipts only, nothing is submitted.';
go(1);
