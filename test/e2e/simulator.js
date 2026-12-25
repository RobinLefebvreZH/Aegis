// Runs firmware/simulator.py and presses its keys. Used by the end-to-end tests.
import { spawn } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export function startSimulator(state = mkdtempSync(join(tmpdir(), 'aegis-sim-'))) {
  const child = spawn('python3', ['-u', 'firmware/simulator.py'], { env: { ...process.env, AEGIS_SIM_STATE: state }, stdio: ['pipe', 'pipe', 'inherit'] });
  let screen = '';
  child.stdout.on('data', (d) => { screen += d; });
  async function shows(text, timeoutMs = 20_000) {
    const end = Date.now() + timeoutMs;
    for (;;) {
      const m = text instanceof RegExp ? screen.match(text) : screen.includes(text) && [text];
      if (m) { const seen = screen; screen = ''; return { m, seen }; }
      if (Date.now() > end) throw new Error(`The device never showed ${text}. Last screen:\n${screen.slice(-800)}`);
      await new Promise((r) => { setTimeout(r, 20); });
    }
  }
  return {
    state,
    shows,
    async path() { return (await shows(/Simulated AEGIS on (\S+)/)).m[1]; },
    // Waits for the decision screen, returns what it showed, then presses the key.
    async press(key, title = 'REVIEW') {
      const { seen } = await shows(new RegExp(`${title}[\\s\\S]*hold`));
      await new Promise((r) => { setTimeout(r, 700); }); // a key held from before does not count
      child.stdin.write(`${key}\n`);
      return seen;
    },
    stop() { child.kill('SIGKILL'); },
  };
}
