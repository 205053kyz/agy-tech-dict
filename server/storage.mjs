import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';

const DEFAULT_SETTINGS = {
  autoPlay: 'off', // 'off' | 'uk' | 'us'
  playbackRate: 1.0, // 0.75 | 1.0
  desktopPopup: true, // Enables Alt+Q + selection pill -> native tab or pixel-aligned right docked drawer
  mouseSelectMode: 'badge', // 'badge' | 'hotkey'
  hotkey: 'Alt+Q', // Non-conflicting default hotkey (Alt+Q / Alt+D / Ctrl+Alt+D / F9)
  popupTheme: 'auto', // 'auto' | 'dark' | 'light'
  drawerWidth: 390,
};

const VALID_HOTKEYS = ['Alt+Q', 'Alt+D', 'Ctrl+Alt+D', 'F9'];

const MAX_HISTORY = 100;
const MAX_VOCAB = 500;
const MAX_CACHE = 600;
const MAX_AUDIO_FILES = 300;
const CACHE_TTL_MS = 30 * 24 * 3600 * 1000;
const CACHE_VERSION = 5;

function atomicWriteJson(filePath, data) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmp = `${filePath}.${process.pid}.${Date.now()}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2), 'utf8');
  fs.renameSync(tmp, filePath);
}

function readJsonSafe(filePath, fallback) {
  try {
    if (!fs.existsSync(filePath)) return fallback;
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return fallback;
  }
}

export function resolveDataDir(cliDataDir) {
  if (cliDataDir && cliDataDir.trim()) return path.resolve(cliDataDir.trim());
  return path.join(os.homedir(), '.gemini', 'config', 'plugin-data', 'agy-tech-dict');
}

export function createStorage(dataDir) {
  const root = resolveDataDir(dataDir);
  const audioDir = path.join(root, 'audio-cache');
  fs.mkdirSync(audioDir, { recursive: true });

  const paths = {
    settings: path.join(root, 'settings.json'),
    history: path.join(root, 'history.json'),
    vocab: path.join(root, 'vocab.json'),
    customGlossary: path.join(root, 'custom-glossary.json'),
    dictCache: path.join(root, 'dict-cache.json'),
    audioDir,
  };

  function getSettings() {
    const raw = readJsonSafe(paths.settings, {});
    const merged = { ...DEFAULT_SETTINGS, ...(raw && typeof raw === 'object' ? raw : {}) };
    // Migrate legacy keys cleanly
    delete merged.clipboardWatch;
    if (!VALID_HOTKEYS.includes(merged.hotkey)) merged.hotkey = DEFAULT_SETTINGS.hotkey;
    if (!['badge', 'hotkey'].includes(merged.mouseSelectMode)) {
      merged.mouseSelectMode = DEFAULT_SETTINGS.mouseSelectMode;
    }
    delete merged.popupWidth;
    delete merged.popupHeight;
    merged.drawerWidth = Math.max(320, Math.min(860, Number(merged.drawerWidth) || 390));
    return merged;
  }

  function saveSettings(patch) {
    const next = { ...getSettings() };
    if (patch && typeof patch === 'object') {
      if (['off', 'uk', 'us'].includes(patch.autoPlay)) next.autoPlay = patch.autoPlay;
      if ([0.75, 1, 1.0].includes(Number(patch.playbackRate))) next.playbackRate = Number(patch.playbackRate);
      if (typeof patch.desktopPopup === 'boolean') next.desktopPopup = patch.desktopPopup;
      if (['hotkey', 'badge'].includes(patch.mouseSelectMode)) next.mouseSelectMode = patch.mouseSelectMode;
      if (VALID_HOTKEYS.includes(patch.hotkey)) next.hotkey = patch.hotkey;
      if (['auto', 'dark', 'light'].includes(patch.popupTheme)) next.popupTheme = patch.popupTheme;
      if (patch.drawerWidth !== undefined) {
        next.drawerWidth = Math.max(320, Math.min(860, Math.round(Number(patch.drawerWidth) || 390)));
      }
    }
    atomicWriteJson(paths.settings, next);
    return next;
  }

  function getHistory() {
    const list = readJsonSafe(paths.history, []);
    return Array.isArray(list) ? list : [];
  }

  function addHistory(entry) {
    if (!entry || !entry.word) return getHistory();
    const key = String(entry.word).toLowerCase();
    const prev = getHistory().filter((x) => String(x.word || '').toLowerCase() !== key);
    prev.unshift({
      word: entry.word,
      display: entry.display || entry.word,
      summary: entry.summary || '',
      domain: entry.domain || '',
      uk: entry.uk || '',
      us: entry.us || '',
      at: Date.now(),
    });
    const trimmed = prev.slice(0, MAX_HISTORY);
    atomicWriteJson(paths.history, trimmed);
    return trimmed;
  }

  function clearHistory() {
    atomicWriteJson(paths.history, []);
    return [];
  }

  function getVocab() {
    const list = readJsonSafe(paths.vocab, []);
    return Array.isArray(list) ? list : [];
  }

  function toggleVocab(entry) {
    if (!entry || !entry.word) return { saved: false, vocab: getVocab() };
    const key = String(entry.word).toLowerCase();
    const list = getVocab();
    const idx = list.findIndex((x) => String(x.word || '').toLowerCase() === key);
    let saved = false;
    if (idx >= 0) {
      list.splice(idx, 1);
      saved = false;
    } else {
      list.unshift({
        word: entry.word,
        display: entry.display || entry.word,
        summary: entry.summary || '',
        domain: entry.domain || '',
        uk: entry.uk || '',
        us: entry.us || '',
        savedAt: Date.now(),
      });
      saved = true;
    }
    const trimmed = list.slice(0, MAX_VOCAB);
    atomicWriteJson(paths.vocab, trimmed);
    return { saved, vocab: trimmed };
  }

  function isVocabSaved(word) {
    const key = String(word || '').toLowerCase();
    return getVocab().some((x) => String(x.word || '').toLowerCase() === key);
  }

  function getCustomGlossary() {
    const obj = readJsonSafe(paths.customGlossary, {});
    return obj && typeof obj === 'object' && !Array.isArray(obj) ? obj : {};
  }

  function upsertCustomTerm(term) {
    const key = String(term?.word || '').trim().toLowerCase();
    if (!key) throw new Error('Term word is required');
    const glossary = getCustomGlossary();
    glossary[key] = {
      display: String(term.display || term.word).trim(),
      fullName: String(term.fullName || '').trim(),
      uk: String(term.uk || '').trim(),
      us: String(term.us || '').trim(),
      domain: String(term.domain || '自定义术语').trim(),
      summary: String(term.summary || '').trim(),
      details: Array.isArray(term.details)
        ? term.details.map((s) => String(s).trim()).filter(Boolean)
        : String(term.details || '').split(/\r?\n/).map((s) => s.trim()).filter(Boolean),
      custom: true,
      updatedAt: Date.now(),
    };
    atomicWriteJson(paths.customGlossary, glossary);
    return glossary;
  }

  function deleteCustomTerm(word) {
    const key = String(word || '').trim().toLowerCase();
    const glossary = getCustomGlossary();
    delete glossary[key];
    atomicWriteJson(paths.customGlossary, glossary);
    return glossary;
  }

  function getCachedDict(key) {
    const cache = readJsonSafe(paths.dictCache, {});
    const item = cache[key];
    if (!item || typeof item !== 'object') return null;
    if (item.v !== CACHE_VERSION) return null;
    if (Date.now() - (item.cachedAt || 0) > CACHE_TTL_MS) return null;
    return item.data || null;
  }

  function setCachedDict(key, data) {
    const cache = readJsonSafe(paths.dictCache, {});
    cache[key] = { v: CACHE_VERSION, cachedAt: Date.now(), data };
    const keys = Object.keys(cache);
    if (keys.length > MAX_CACHE) {
      keys
        .sort((a, b) => (cache[a]?.cachedAt || 0) - (cache[b]?.cachedAt || 0))
        .slice(0, keys.length - MAX_CACHE)
        .forEach((k) => delete cache[k]);
    }
    atomicWriteJson(paths.dictCache, cache);
  }

  function audioCachePath(word, accent, ext = 'mp3') {
    const norm = String(word || '').trim().toLowerCase();
    const cleanExt = ext === 'wav' ? 'wav' : 'mp3';
    const hash = crypto.createHash('sha1').update(`v4:${accent}:${norm}`).digest('hex').slice(0, 16);
    const safe = norm.replace(/[^a-z0-9]+/g, '_').slice(0, 24) || 'word';
    return path.join(paths.audioDir, `${safe}_${accent}_${hash}.${cleanExt}`);
  }

  function pruneAudioCache() {
    try {
      const files = fs.readdirSync(paths.audioDir)
        .filter((f) => f.endsWith('.mp3') || f.endsWith('.wav'))
        .map((f) => {
          const full = path.join(paths.audioDir, f);
          try { return { full, mtime: fs.statSync(full).mtimeMs }; } catch { return null; }
        })
        .filter(Boolean);
      if (files.length <= MAX_AUDIO_FILES) return;
      files.sort((a, b) => a.mtime - b.mtime)
        .slice(0, files.length - MAX_AUDIO_FILES)
        .forEach((item) => { try { fs.unlinkSync(item.full); } catch {} });
    } catch {}
  }

  return {
    root,
    paths,
    getSettings,
    saveSettings,
    getHistory,
    addHistory,
    clearHistory,
    getVocab,
    toggleVocab,
    isVocabSaved,
    getCustomGlossary,
    upsertCustomTerm,
    deleteCustomTerm,
    getCachedDict,
    setCachedDict,
    audioCachePath,
    pruneAudioCache,
  };
}
