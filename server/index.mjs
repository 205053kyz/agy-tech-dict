import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createStorage } from './storage.mjs';
import { createDictEngine, normalizeQuery } from './dict-engine.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = path.resolve(__dirname, '..');
const APP_HTML_PATH = process.env.AGY_TECH_DICT_HTML
  ? path.resolve(process.env.AGY_TECH_DICT_HTML)
  : path.join(PLUGIN_ROOT, 'web', 'app.html');
const HELPER_SCRIPT_PATH = path.join(PLUGIN_ROOT, 'scripts', 'selection-helper.py');
const PLUGIN_VERSION = (() => {
  try {
    return JSON.parse(fs.readFileSync(path.join(PLUGIN_ROOT, 'plugin.json'), 'utf8')).version || '1.1.0';
  } catch {
    return '1.1.0';
  }
})();

export const APP_RESOURCE_URI = 'ui://agy-tech-dict/app.html';
export const APP_MIME_TYPE = 'text/html;profile=mcp-app';
const SUPPORTED_PROTOCOL_VERSIONS = new Set([
  '2025-11-25',
  '2025-06-18',
  '2025-03-26',
  '2024-11-05',
]);

function findPythonw() {
  if (process.platform !== 'win32') return 'python3';
  const pathDirs = (process.env.PATH || '').split(path.delimiter).filter(Boolean);
  for (const dir of pathDirs) {
    const pw = path.join(dir, 'pythonw.exe');
    if (fs.existsSync(pw)) return pw;
  }
  return 'pythonw';
}

export function createTechDictServer(opts = {}) {
  const storage = createStorage(opts.dataDir);
  const engine = createDictEngine(storage);

  let eventSeq = 0;
  let lastCapturedEvent = null;
  let lastVisiblePollAt = 0;

  function isSidePaneVisible() {
    return Date.now() - lastVisiblePollAt < 950;
  }

  function emitCapturedWord(word, source) {
    const cleaned = normalizeQuery(word);
    if (!cleaned) return;
    eventSeq += 1;
    lastCapturedEvent = {
      id: `${process.pid}-${eventSeq}-${Date.now()}`,
      seq: eventSeq,
      word: cleaned,
      source,
      at: Date.now(),
    };
  }

  // Localhost-only HTTP bridge for the Windows selection floating pill & popup card
  const bridgeToken = crypto.randomBytes(24).toString('hex');
  let bridgeServer = null;
  let bridgePort = 0;
  let helperProc = null;
  let helperError = '';

  function ensureBridge() {
    if (bridgeServer && bridgePort > 0) return Promise.resolve(bridgePort);
    return new Promise((resolve, reject) => {
      const srv = http.createServer(async (req, res) => {
        try {
          if (req.headers['x-dict-token'] !== bridgeToken) {
            res.writeHead(403, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ ok: false, error: 'forbidden' }));
            return;
          }
          const urlObj = new URL(req.url || '/', `http://127.0.0.1:${bridgePort || 80}`);

          if (req.method === 'GET' && urlObj.pathname === '/api/health') {
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({
              ok: true,
              sidePaneVisible: isSidePaneVisible(),
              settings: storage.getSettings(),
            }));
            return;
          }

          if (req.method === 'GET' && urlObj.pathname === '/api/lookup') {
            const word = urlObj.searchParams.get('word') || '';
            const source = urlObj.searchParams.get('source') || 'selection';
            const fast = urlObj.searchParams.get('fast') !== '0';
            const data = await engine.lookupWord(word, { fast });
            if (data.ok) emitCapturedWord(data.word, source);
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({ ...data, sidePaneVisible: isSidePaneVisible() }));
            return;
          }

          if (req.method === 'GET' && urlObj.pathname === '/api/enrich') {
            const word = urlObj.searchParams.get('word') || '';
            const data = await engine.enrichWord(word);
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({ ...data, sidePaneVisible: isSidePaneVisible() }));
            return;
          }

          if (req.method === 'GET' && urlObj.pathname === '/api/prefetch') {
            const word = urlObj.searchParams.get('word') || '';
            if (word) engine.prefetchAudio(word);
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end('{"ok":true}');
            return;
          }

          if (req.method === 'GET' && urlObj.pathname === '/api/audio') {
            const word = urlObj.searchParams.get('word') || '';
            const accent = urlObj.searchParams.get('accent') || 'us';
            const data = await engine.fetchAudio(word, accent);
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({
              ok: data.ok,
              word: data.word,
              accent: data.accent,
              filePath: data.filePath || '',
              error: data.error || '',
            }));
            return;
          }

          if (req.method === 'GET' && urlObj.pathname === '/api/vocab') {
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({ ok: true, vocab: storage.getVocab() }));
            return;
          }

          if (req.method === 'POST' && urlObj.pathname === '/api/vocab/toggle') {
            let body = '';
            for await (const chunk of req) body += chunk;
            const parsed = JSON.parse(body || '{}');
            const out = storage.toggleVocab(parsed);
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({ ok: true, saved: out.saved, vocab: out.vocab }));
            return;
          }

          if (req.method === 'POST' && urlObj.pathname === '/api/drawer-width') {
            let body = '';
            for await (const chunk of req) body += chunk;
            const parsed = JSON.parse(body || '{}');
            const saved = storage.saveSettings({ drawerWidth: parsed.width });
            res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
            res.end(JSON.stringify({ ok: true, width: saved.drawerWidth }));
            return;
          }

          res.writeHead(404, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ ok: false, error: 'not found' }));
        } catch (err) {
          res.writeHead(500, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ ok: false, error: String(err?.message || err) }));
        }
      });

      srv.on('error', reject);
      srv.listen(0, '127.0.0.1', () => {
        const addr = srv.address();
        bridgeServer = srv;
        bridgePort = typeof addr === 'object' && addr ? addr.port : 0;
        resolve(bridgePort);
      });
    });
  }

  function helperStatus() {
    return {
      running: Boolean(helperProc && !helperProc.killed && helperProc.exitCode === null),
      pid: helperProc?.pid || null,
      error: helperError,
      scriptExists: fs.existsSync(HELPER_SCRIPT_PATH),
    };
  }

  async function startHelper() {
    if (process.platform !== 'win32') {
      helperError = '桌面划词浮窗仅支持 Windows 系统';
      return helperStatus();
    }
    if (!fs.existsSync(HELPER_SCRIPT_PATH)) {
      helperError = '找不到划词助手脚本 scripts/selection-helper.py';
      return helperStatus();
    }
    stopHelper();
    helperError = '';
    const port = await ensureBridge();
    const settings = storage.getSettings();
    const pyExe = findPythonw();

    try {
      helperProc = spawn(
        pyExe,
        [
          HELPER_SCRIPT_PATH,
          '--port', String(port),
          '--token', bridgeToken,
          '--mode', settings.mouseSelectMode === 'hotkey' ? 'hotkey' : 'badge',
          '--hotkey', settings.hotkey || 'Alt+Q',
          '--theme', settings.popupTheme || 'auto',
          '--autoplay', settings.autoPlay || 'off',
          '--width', String(settings.drawerWidth || 390),
          '--parent-pid', String(process.pid),
        ],
        {
          stdio: ['ignore', 'ignore', 'pipe'],
          windowsHide: true,
        }
      );

      let stderrBuf = '';
      helperProc.stderr?.on('data', (d) => {
        stderrBuf += d.toString('utf8');
        if (stderrBuf.length > 500) stderrBuf = stderrBuf.slice(-500);
      });
      helperProc.on('error', (err) => {
        helperError = String(err?.message || err);
        helperProc = null;
      });
      helperProc.on('exit', (code) => {
        if (code && code !== 0 && stderrBuf.trim()) {
          helperError = stderrBuf.trim().split(/\r?\n/).slice(-2).join(' | ');
        }
        helperProc = null;
      });
    } catch (err) {
      helperError = String(err?.message || err);
      helperProc = null;
    }

    return helperStatus();
  }

  function stopHelper() {
    if (helperProc && !helperProc.killed) {
      try { helperProc.kill(); } catch {}
    }
    helperProc = null;
    return helperStatus();
  }

  async function applySettingsRuntime(settings) {
    if (!opts.disableBackground) {
      if (settings.desktopPopup) {
        await startHelper();
      } else {
        stopHelper();
      }
    }
  }

  async function start() {
    const settings = storage.getSettings();
    await applySettingsRuntime(settings);
  }

  function dispose() {
    stopHelper();
    if (bridgeServer) {
      try { bridgeServer.close(); } catch {}
      bridgeServer = null;
      bridgePort = 0;
    }
  }

  function buildInitialState(lookupResult = null) {
    return {
      version: PLUGIN_VERSION,
      settings: storage.getSettings(),
      history: storage.getHistory().slice(0, 40),
      vocab: storage.getVocab(),
      customGlossary: storage.getCustomGlossary(),
      builtinCount: engine.builtinCount,
      helper: helperStatus(),
      eventSeq,
      lastCapturedEvent,
      initialLookup: lookupResult,
    };
  }

  const tools = [
    {
      name: 'open_tech_dict',
      title: '专业词典',
      description: '在右侧辅助栏打开零额度消耗的 AGY 专业词典面板（支持框选浮条查词、独立无冲突快捷键、英/美真人发音与专业技术术语词库）。参数 word 可选。',
      inputSchema: {
        type: 'object',
        properties: {
          word: { type: 'string', description: '可选：打开面板时立即查询的英文单词或专业术语（如 Harness、TCP、API）' },
        },
        additionalProperties: false,
      },
      _meta: {
        ui: {
          resourceUri: APP_RESOURCE_URI,
          visibility: ['model', 'app'],
        },
        'com.google.antigravity/ui': {
          entrypoints: [
            { type: 'aux_pane', title: '专业词典', hideFloatingComposer: true },
          ],
        },
      },
    },
    {
      name: 'dict_lookup',
      title: 'Lookup Word (App-only)',
      description: 'App-only zero-quota dictionary lookup combining local tech glossary, offline basic dictionary, custom terms, Youdao academic/special dictionary, Free Dictionary, GitHub, and Wikipedia.',
      inputSchema: {
        type: 'object',
        properties: {
          word: { type: 'string' },
          skipCache: { type: 'boolean' },
          skipHistory: { type: 'boolean' },
          fast: { type: 'boolean' },
        },
        required: ['word'],
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_enrich',
      title: 'Enrich Word With Online Encyclopedia (App-only)',
      description: 'App-only progressive background enrichment returning full online encyclopedia/GitHub/examples after an instant fast lookup.',
      inputSchema: {
        type: 'object',
        properties: {
          word: { type: 'string' },
        },
        required: ['word'],
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_audio',
      title: 'Fetch Pronunciation Audio (App-only)',
      description: 'App-only British (uk) or American (us) MP3 pronunciation fetcher with local disk cache.',
      inputSchema: {
        type: 'object',
        properties: {
          word: { type: 'string' },
          accent: { type: 'string', enum: ['uk', 'us'] },
        },
        required: ['word'],
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_suggest',
      title: 'Word Suggestions (App-only)',
      description: 'App-only autocomplete suggestions from local tech glossary and online dictionary.',
      inputSchema: {
        type: 'object',
        properties: {
          prefix: { type: 'string' },
        },
        required: ['prefix'],
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_poll',
      title: 'Poll Captured Selection (App-only)',
      description: 'App-only lightweight poll returning newly captured English words from the Windows selection helper.',
      inputSchema: {
        type: 'object',
        properties: {
          sinceSeq: { type: 'number' },
          sinceId: { type: 'string' },
          visible: { type: 'boolean' },
        },
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_vocab',
      title: 'Vocabulary Book Action (App-only)',
      description: 'App-only vocabulary book manager (toggle/list).',
      inputSchema: {
        type: 'object',
        properties: {
          action: { type: 'string', enum: ['list', 'toggle'] },
          entry: { type: 'object' },
        },
        required: ['action'],
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_history',
      title: 'Lookup History Action (App-only)',
      description: 'App-only history reader/clearer.',
      inputSchema: {
        type: 'object',
        properties: {
          action: { type: 'string', enum: ['list', 'clear'] },
        },
        required: ['action'],
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_glossary',
      title: 'Glossary & Custom Terms (App-only)',
      description: 'App-only manager for built-in tech glossary listing and user custom terminology CRUD.',
      inputSchema: {
        type: 'object',
        properties: {
          action: { type: 'string', enum: ['list', 'upsert', 'delete'] },
          term: { type: 'object' },
          word: { type: 'string' },
        },
        required: ['action'],
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
    {
      name: 'dict_settings',
      title: 'Settings & Helper Control (App-only)',
      description: 'App-only settings updater and Windows desktop selection floating popup helper controller.',
      inputSchema: {
        type: 'object',
        properties: {
          patch: { type: 'object' },
          restartHelper: { type: 'boolean' },
        },
        additionalProperties: false,
      },
      _meta: { ui: { visibility: ['app'] } },
    },
  ];

  const resources = [
    {
      uri: APP_RESOURCE_URI,
      name: 'AGY 专业词典 (TechDict)',
      description: 'Self-contained zero-quota technical English dictionary UI for the right auxiliary pane.',
      mimeType: APP_MIME_TYPE,
      _meta: { ui: { prefersBorder: false } },
    },
  ];

  async function handleMessage(msg) {
    try {
      return await handleMessageInner(msg);
    } catch (err) {
      if (!msg || typeof msg !== 'object' || msg.id === undefined) return null;
      return {
        jsonrpc: '2.0',
        id: msg.id,
        error: { code: -32603, message: `Internal error: ${String(err?.message || err)}` },
      };
    }
  }

  async function handleMessageInner(msg) {
    if (!msg || typeof msg !== 'object') return null;
    if (msg.id === undefined) return null; // notification
    const { id } = msg;
    const method = String(msg.method || '');
    const params = msg.params && typeof msg.params === 'object' ? msg.params : {};

    if (method === 'initialize') {
      const requested = String(params.protocolVersion || '').trim();
      const protocolVersion = SUPPORTED_PROTOCOL_VERSIONS.has(requested) ? requested : '2025-03-26';
      return {
        jsonrpc: '2.0',
        id,
        result: {
          protocolVersion,
          capabilities: { tools: {}, resources: {} },
          serverInfo: { name: 'agy-tech-dict', version: PLUGIN_VERSION },
        },
      };
    }

    if (method === 'ping') {
      return { jsonrpc: '2.0', id, result: {} };
    }

    if (method === 'tools/list') {
      return { jsonrpc: '2.0', id, result: { tools } };
    }

    if (method === 'resources/list') {
      return { jsonrpc: '2.0', id, result: { resources } };
    }

    if (method === 'resources/read') {
      const uri = String(params.uri || '');
      if (uri !== APP_RESOURCE_URI) {
        return { jsonrpc: '2.0', id, error: { code: -32602, message: `Unknown resource: ${uri}` } };
      }
      const html = fs.readFileSync(APP_HTML_PATH, 'utf8');
      return {
        jsonrpc: '2.0',
        id,
        result: {
          contents: [
            {
              uri: APP_RESOURCE_URI,
              mimeType: APP_MIME_TYPE,
              text: html,
            },
          ],
        },
      };
    }

    if (method === 'tools/call') {
      const name = String(params.name || '');
      const args = params.arguments && typeof params.arguments === 'object' ? params.arguments : {};

      if (name === 'open_tech_dict') {
        lastVisiblePollAt = Date.now();
        const argWord = typeof args.word === 'string' && args.word.trim() ? args.word.trim() : '';
        const recentCapturedWord =
          !argWord && lastCapturedEvent && Date.now() - lastCapturedEvent.at < 5 * 60 * 1000
            ? lastCapturedEvent.word
            : '';
        const word = argWord || recentCapturedWord;
        const lookup = word ? await engine.lookupWord(word, { fast: true }) : null;
        const state = buildInitialState(lookup);
        const summaryText = lookup?.ok
          ? `已在右侧栏专业词典中打开「${lookup.display}」：${lookup.summary}`
          : '已在右侧栏打开 AGY 专业词典面板（支持框选浮条查词、Alt+Q 快捷键与英/美真人发音，全程零额度消耗）。';
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [{ type: 'text', text: summaryText }],
            structuredContent: state,
          },
        };
      }

      if (name === 'dict_lookup') {
        const data = await engine.lookupWord(args.word, {
          skipCache: Boolean(args.skipCache),
          skipHistory: Boolean(args.skipHistory),
          fast: Boolean(args.fast),
        });
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [{ type: 'text', text: data.ok ? `${data.display}: ${data.summary}` : data.error }],
            structuredContent: {
              lookup: data,
              history: storage.getHistory().slice(0, 40),
            },
          },
        };
      }

      if (name === 'dict_enrich') {
        const data = await engine.enrichWord(args.word);
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [],
            structuredContent: {
              lookup: data,
            },
          },
        };
      }

      if (name === 'dict_audio') {
        const data = await engine.fetchAudio(args.word, args.accent || 'us');
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [],
            structuredContent: {
              ok: data.ok,
              word: data.word,
              accent: data.accent,
              cached: Boolean(data.cached),
              dataUri: data.dataUri || '',
              error: data.error || '',
            },
          },
        };
      }

      if (name === 'dict_suggest') {
        const items = await engine.suggestWords(args.prefix);
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [],
            structuredContent: { items },
          },
        };
      }

      if (name === 'dict_poll') {
        if (args.visible !== false) {
          lastVisiblePollAt = Date.now();
        }
        const sinceId = typeof args.sinceId === 'string' ? args.sinceId : '';
        const sinceSeq = Number(args.sinceSeq || 0);
        const hasNew = Boolean(
          lastCapturedEvent &&
          (sinceId ? lastCapturedEvent.id !== sinceId : lastCapturedEvent.seq > sinceSeq)
        );
        let lookup = null;
        if (hasNew) {
          lookup = await engine.lookupWord(lastCapturedEvent.word, { fast: true });
        }
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [],
            structuredContent: {
              eventSeq,
              eventId: lastCapturedEvent?.id || '',
              captured: hasNew ? lastCapturedEvent : null,
              lookup,
              history: hasNew ? storage.getHistory().slice(0, 40) : undefined,
              helper: helperStatus(),
            },
          },
        };
      }

      if (name === 'dict_vocab') {
        if (args.action === 'toggle') {
          const out = storage.toggleVocab(args.entry || {});
          return {
            jsonrpc: '2.0',
            id,
            result: { content: [], structuredContent: out },
          };
        }
        return {
          jsonrpc: '2.0',
          id,
          result: { content: [], structuredContent: { vocab: storage.getVocab() } },
        };
      }

      if (name === 'dict_history') {
        const history = args.action === 'clear' ? storage.clearHistory() : storage.getHistory().slice(0, 40);
        return {
          jsonrpc: '2.0',
          id,
          result: { content: [], structuredContent: { history } },
        };
      }

      if (name === 'dict_glossary') {
        if (args.action === 'upsert') {
          const customGlossary = storage.upsertCustomTerm(args.term || {});
          return {
            jsonrpc: '2.0',
            id,
            result: {
              content: [],
              structuredContent: {
                ok: true,
                customGlossary,
                builtin: engine.listBuiltinGlossary(),
              },
            },
          };
        }
        if (args.action === 'delete') {
          const customGlossary = storage.deleteCustomTerm(args.word || '');
          return {
            jsonrpc: '2.0',
            id,
            result: {
              content: [],
              structuredContent: {
                ok: true,
                customGlossary,
                builtin: engine.listBuiltinGlossary(),
              },
            },
          };
        }
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [],
            structuredContent: {
              customGlossary: storage.getCustomGlossary(),
              builtin: engine.listBuiltinGlossary(),
            },
          },
        };
      }

      if (name === 'dict_settings') {
        const next = args.patch ? storage.saveSettings(args.patch) : storage.getSettings();
        const needRestartHelper = Boolean(
          args.restartHelper ||
          (args.patch &&
            ['desktopPopup', 'mouseSelectMode', 'hotkey', 'popupTheme', 'autoPlay'].some(
              (k) => k in args.patch
            ))
        );
        if (needRestartHelper) {
          await applySettingsRuntime(next);
        }
        return {
          jsonrpc: '2.0',
          id,
          result: {
            content: [],
            structuredContent: {
              settings: next,
              helper: helperStatus(),
            },
          },
        };
      }

      return { jsonrpc: '2.0', id, error: { code: -32602, message: `Unknown tool: ${name}` } };
    }

    return { jsonrpc: '2.0', id, error: { code: -32601, message: `Method not found: ${method}` } };
  }

  return {
    handleMessage,
    start,
    dispose,
    tools,
    resources,
    engine,
    storage,
  };
}

function startStdioServer() {
  let dataDir = '';
  for (const arg of process.argv.slice(2)) {
    if (arg.startsWith('--data-dir=')) dataDir = arg.slice('--data-dir='.length).trim();
  }
  const server = createTechDictServer({ dataDir });
  Promise.resolve(server.start()).catch((err) => {
    process.stderr.write(`[agy-tech-dict] startup warning: ${String(err?.message || err)}\n`);
  });

  process.once('exit', () => server.dispose());
  process.once('SIGINT', () => { server.dispose(); process.exit(0); });
  process.once('SIGTERM', () => { server.dispose(); process.exit(0); });

  let framingMode = 'line';
  let rawBuffer = Buffer.alloc(0);

  function writeResponse(payload, mode) {
    const body = JSON.stringify(payload);
    if (mode === 'lsp') {
      process.stdout.write(`Content-Length: ${Buffer.byteLength(body, 'utf8')}\r\n\r\n${body}`);
    } else {
      process.stdout.write(`${body}\n`);
    }
  }

  function dispatch(parsed, mode) {
    if (Array.isArray(parsed)) {
      Promise.all(parsed.map((item) => server.handleMessage(item)))
        .then((list) => {
          const out = list.filter(Boolean);
          if (out.length > 0) writeResponse(out, mode);
        })
        .catch(() => {});
      return;
    }
    Promise.resolve(server.handleMessage(parsed))
      .then((res) => { if (res) writeResponse(res, mode); })
      .catch(() => {});
  }

  function drain() {
    while (rawBuffer.length > 0) {
      const head = rawBuffer.subarray(0, Math.min(rawBuffer.length, 64)).toString('utf8');
      if (/^Content-Length:/i.test(head.trimStart())) {
        framingMode = 'lsp';
        const sep = rawBuffer.indexOf('\r\n\r\n');
        const lfSep = sep < 0 ? rawBuffer.indexOf('\n\n') : -1;
        const headerEnd = sep >= 0 ? sep : lfSep;
        const sepLen = sep >= 0 ? 4 : 2;
        if (headerEnd < 0) return;
        const header = rawBuffer.subarray(0, headerEnd).toString('utf8');
        const m = header.match(/Content-Length:\s*(\d+)/i);
        if (!m) {
          rawBuffer = rawBuffer.subarray(headerEnd + sepLen);
          continue;
        }
        const contentLen = Number(m[1]);
        const total = headerEnd + sepLen + contentLen;
        if (rawBuffer.length < total) return;
        const text = rawBuffer.subarray(headerEnd + sepLen, total).toString('utf8');
        rawBuffer = rawBuffer.subarray(total);
        try { dispatch(JSON.parse(text), 'lsp'); } catch {}
        continue;
      }

      const nl = rawBuffer.indexOf(0x0a);
      if (nl < 0) return;
      const line = rawBuffer.subarray(0, nl).toString('utf8').trim();
      rawBuffer = rawBuffer.subarray(nl + 1);
      if (!line) continue;
      try { dispatch(JSON.parse(line), framingMode); } catch {}
    }
  }

  process.stdin.on('data', (chunk) => {
    const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(String(chunk), 'utf8');
    rawBuffer = rawBuffer.length === 0 ? buf : Buffer.concat([rawBuffer, buf]);
    drain();
  });
  process.stdin.on('end', () => { server.dispose(); process.exit(0); });
  process.stdin.on('close', () => { server.dispose(); process.exit(0); });
  process.stdin.resume();
}

const isEntry = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isEntry) {
  startStdioServer();
}
