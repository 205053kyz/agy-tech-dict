import { execFileSync, spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const INDEX_PATH = path.join(__dirname, 'index.mjs');

function detectWindowsSystemProxy() {
  if (process.platform !== 'win32') return '';
  try {
    const out = execFileSync(
      'reg',
      ['query', 'HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings'],
      { encoding: 'utf8', timeout: 1500, windowsHide: true }
    );
    if (!/ProxyEnable\s+REG_DWORD\s+0x1/i.test(out)) return '';
    const match = out.match(/ProxyServer\s+REG_SZ\s+([^\r\n]+)/i);
    if (!match) return '';
    let srv = match[1].trim();
    if (!srv) return '';
    if (srv.includes('=')) {
      const m = srv.match(/https=([^;\s]+)/i) || srv.match(/http=([^;\s]+)/i);
      srv = m ? m[1].trim() : '';
    }
    if (!srv) return '';
    return /^https?:\/\//i.test(srv) ? srv : `http://${srv}`;
  } catch {
    return '';
  }
}

const env = { ...process.env };
const existingProxy = env.HTTPS_PROXY || env.https_proxy || env.HTTP_PROXY || env.http_proxy || '';
const proxyUrl = existingProxy || detectWindowsSystemProxy();

const nodeArgs = [];
if (proxyUrl) {
  env.HTTP_PROXY = env.HTTP_PROXY || proxyUrl;
  env.HTTPS_PROXY = env.HTTPS_PROXY || proxyUrl;
  env.NODE_USE_ENV_PROXY = '1';
  nodeArgs.push('--use-env-proxy');
}
nodeArgs.push(INDEX_PATH, ...process.argv.slice(2));

const child = spawn(process.execPath, nodeArgs, {
  stdio: 'inherit',
  env,
  windowsHide: true,
});

for (const sig of ['SIGINT', 'SIGTERM']) {
  process.on(sig, () => {
    try {
      child.kill(sig);
    } catch {}
  });
}

child.on('exit', (code, signal) => {
  if (signal) {
    process.exit(1);
  }
  process.exit(code ?? 0);
});
