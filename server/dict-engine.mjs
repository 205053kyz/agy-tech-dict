import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BUILTIN_GLOSSARY_PATH = path.resolve(__dirname, '../data/tech-glossary.json');
const OFFLINE_BASIC_PATH = path.resolve(__dirname, '../data/offline-basic.json.gz');

const TECH_MAJOR_PRIORITY = [
  '计算机科学技术',
  '电子、通信与自动控制技术',
  '软件工程',
  '人工智能',
  '信息科学',
  '网络',
  '数学',
  '物理学',
  '机械工程',
  '动力与电气工程',
  '航空、航天科学技术',
  '经济学',
];

const FETCH_HEADERS = {
  'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AGY-TechDict/1.3',
  'Accept': 'application/json, text/plain, */*',
};

const GITHUB_HEADERS = {
  'User-Agent': 'AGY-TechDict/1.3',
  'Accept': 'application/vnd.github+json',
};

function loadBuiltinGlossary() {
  try {
    const raw = JSON.parse(fs.readFileSync(BUILTIN_GLOSSARY_PATH, 'utf8'));
    const out = {};
    for (const [k, v] of Object.entries(raw)) {
      out[k.toLowerCase()] = v;
    }
    return out;
  } catch {
    return {};
  }
}

const BUILTIN_GLOSSARY = loadBuiltinGlossary();

let offlineBasicCache = null;
function getOfflineBasicDict() {
  if (offlineBasicCache !== null) return offlineBasicCache;
  try {
    if (!fs.existsSync(OFFLINE_BASIC_PATH)) {
      offlineBasicCache = {};
      return offlineBasicCache;
    }
    const gz = fs.readFileSync(OFFLINE_BASIC_PATH);
    offlineBasicCache = JSON.parse(zlib.gunzipSync(gz).toString('utf8'));
  } catch {
    offlineBasicCache = {};
  }
  return offlineBasicCache;
}

// Warm offline 14.6k basic dictionary right after MCP startup without blocking handshake
setTimeout(() => {
  getOfflineBasicDict();
}, 80).unref();

function findOfflineBasic(query) {
  const dict = getOfflineBasicDict();
  const key = String(query || '').trim().toLowerCase();
  if (!key) return null;
  let entry = dict[key];
  if (!entry && key.length > 4) {
    // Simple morphological fallback for common inflections (-s, -es, -ed, -ing)
    const cands = [];
    if (key.endsWith('ies')) cands.push(key.slice(0, -3) + 'y');
    if (key.endsWith('es')) cands.push(key.slice(0, -2));
    if (key.endsWith('s')) cands.push(key.slice(0, -1));
    if (key.endsWith('ied')) cands.push(key.slice(0, -3) + 'y');
    if (key.endsWith('ed')) cands.push(key.slice(0, -2), key.slice(0, -1));
    if (key.endsWith('ing')) cands.push(key.slice(0, -3), key.slice(0, -3) + 'e');
    for (const c of cands) {
      if (dict[c]) {
        entry = dict[c];
        break;
      }
    }
  }
  if (!entry || !Array.isArray(entry)) return null;
  const defs = String(entry[0] || '')
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);
  if (!defs.length) return null;
  const tags = String(entry[1] || '')
    .split(/\s+/)
    .filter(Boolean);
  return { basicDefs: defs, examTags: tags };
}

/**
 * Clean raw selected/copied text into a dictionary query.
 */
export function normalizeQuery(raw) {
  let s = String(raw || '').trim();
  s = s.replace(/^[\s"'`“”‘’()[\]{}<>,.;:!?*#@\\/|—–-]+/, '');
  s = s.replace(/\(\)\s*$/, '');
  s = s.replace(/[\s"'`“”‘’()[\]{}<>,.;:!?*#@\\/|—–-]+$/, '');
  s = s.replace(/\s+/g, ' ').trim();
  return s.slice(0, 80);
}

/**
 * Check whether selection text looks like an English word/term/code identifier.
 */
export function isLookupCandidate(raw) {
  const s = String(raw || '').trim();
  if (!s || s.length > 72) return false;
  if (/[\r\n]/.test(s)) return false;
  if (/^https?:\/\//i.test(s)) return false;
  if (/^[A-Za-z]:\\/.test(s)) return false;
  if (/[{};=<>\\]/.test(s)) return false;
  const cleaned = normalizeQuery(s);
  if (!cleaned || cleaned.length < 2 || cleaned.length > 60) return false;
  if (!/[A-Za-z]/.test(cleaned)) return false;
  if (/[\u4e00-\u9fff]/.test(cleaned)) return false;
  const words = cleaned.split(/\s+/);
  if (words.length > 5) return false;
  if (!/^[A-Za-z][A-Za-z0-9_./+\- ']*$/.test(cleaned)) return false;
  return true;
}

/**
 * Split camelCase / PascalCase / snake_case / kebab-case / dot.case identifiers into sub-tokens.
 */
export function splitIdentifier(text) {
  const cleaned = normalizeQuery(text);
  if (!cleaned) return [];
  const rawParts = cleaned
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
    .split(/[\s_./+\-]+/)
    .map((p) => p.trim())
    .filter((p) => p.length >= 2 && /[A-Za-z]/.test(p));

  const unique = [];
  const seen = new Set();
  for (const p of rawParts) {
    const k = p.toLowerCase();
    if (!seen.has(k)) {
      seen.add(k);
      unique.push(p);
    }
  }
  if (unique.length <= 1) return [];
  return unique.slice(0, 8);
}

/**
 * Extract a concise Chinese gloss from a lookup result for compound synthesis.
 */
function extractShortChineseGloss(res) {
  if (!res || !res.ok) return '';
  if (res.techEntry?.summary) {
    return res.techEntry.summary.split(/[；;（(]/)[0].trim();
  }
  if (res.domainDefs?.[0]?.meanings?.[0]) {
    return res.domainDefs[0].meanings[0].split(/[（(]/)[0].trim();
  }
  if (res.basicDefs?.[0]) {
    const cleaned = res.basicDefs[0]
      .replace(/^(?:abbr|n|v|vt|vi|adj|adv|prep|conj|pron|int|art)\.\s*/i, '')
      .split(/[；;，,（(]/)[0]
      .trim();
    if (cleaned) return cleaned;
  }
  if (res.webTrans?.[0]) {
    return res.webTrans[0].split(/[（(；;]/)[0].trim();
  }
  return '';
}

function stripHtmlTags(str) {
  return String(str || '')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/\s+/g, ' ')
    .trim();
}

function majorRank(major) {
  const m = String(major || '');
  const idx = TECH_MAJOR_PRIORITY.findIndex((p) => m.includes(p));
  return idx >= 0 ? idx : 99;
}

async function fetchYoudao(word, timeoutMs = 4500) {
  const url = `https://dict.youdao.com/jsonapi?q=${encodeURIComponent(word)}`;
  const res = await fetch(url, {
    headers: FETCH_HEADERS,
    signal: AbortSignal.timeout(timeoutMs),
  });
  if (!res.ok) throw new Error(`Youdao HTTP ${res.status}`);
  const j = await res.json();

  const ecWord = j?.ec?.word?.[0] || null;
  const genericPhone = ecWord?.phone || j?.simple?.word?.[0]?.phone || '';
  const ukPhone = ecWord?.ukphone || j?.simple?.word?.[0]?.ukphone || genericPhone || '';
  const usPhone = ecWord?.usphone || j?.simple?.word?.[0]?.usphone || genericPhone || '';
  const examTags = Array.isArray(j?.ec?.exam_type) ? j.ec.exam_type : [];

  const basicDefs = [];
  if (Array.isArray(ecWord?.trs)) {
    for (const item of ecWord.trs) {
      const line = item?.tr?.[0]?.l?.i?.[0];
      if (typeof line === 'string' && line.trim()) {
        basicDefs.push(line.trim());
      }
    }
  }

  const wordForms = [];
  if (Array.isArray(ecWord?.wfs)) {
    for (const item of ecWord.wfs) {
      const wf = item?.wf;
      if (wf?.name && wf?.value) {
        wordForms.push({ name: wf.name, value: wf.value });
      }
    }
  }

  const domainDefs = [];
  const specialEntries = j?.special?.entries;
  if (Array.isArray(specialEntries)) {
    for (const wrap of specialEntries) {
      const entry = wrap?.entry;
      if (!entry?.major) continue;
      const trs = Array.isArray(entry.trs) ? entry.trs : [];
      const meanings = [];
      for (const t of trs) {
        const nat = t?.tr?.nat;
        if (nat && !meanings.includes(nat)) meanings.push(nat);
      }
      if (meanings.length > 0) {
        domainDefs.push({
          major: entry.major,
          meanings: meanings.slice(0, 6),
          rank: majorRank(entry.major),
        });
      }
    }
    domainDefs.sort((a, b) => a.rank - b.rank);
  }

  const webTrans = [];
  const wtList = j?.web_trans?.['web-translation'];
  if (Array.isArray(wtList) && wtList[0]?.trans) {
    for (const t of wtList[0].trans.slice(0, 5)) {
      if (t?.value) webTrans.push(String(t.value).trim());
    }
  }

  const phrases = [];
  const phrList = j?.phrs?.phrs;
  if (Array.isArray(phrList)) {
    for (const p of phrList.slice(0, 6)) {
      const head = p?.phr?.headword?.l?.i;
      const trans = p?.phr?.trs?.[0]?.tr?.l?.i;
      if (head && trans) {
        phrases.push({ en: String(head).trim(), zh: String(trans).trim() });
      }
    }
  }

  const examples = [];
  const sents = j?.blng_sents_part?.['sentence-pair'];
  if (Array.isArray(sents)) {
    for (const pair of sents.slice(0, 3)) {
      const en = stripHtmlTags(pair?.sentence || pair?.['sentence-eng'] || '');
      const zh = stripHtmlTags(pair?.['sentence-translation'] || '');
      if (en && zh) examples.push({ en, zh });
    }
  }

  let etymology = '';
  const etymItem = j?.etym?.etyms?.zh?.[0];
  if (etymItem?.desc) {
    etymology = stripHtmlTags(`${etymItem.value || ''} ${etymItem.desc}`).trim();
  }

  // Machine translation fallback for compound phrases (fanyi field in jsonapi)
  const fanyiTran = j?.fanyi?.tran ? String(j.fanyi.tran).trim() : '';

  // Youdao built-in wikipedia_digest / baike snippet (0ms extra latency!)
  const ydWikiSummary = stripHtmlTags(
    j?.wikipedia_digest?.summarys?.[0]?.summary ||
    j?.baike?.summarys?.[0]?.summary ||
    ''
  ).slice(0, 320);

  return {
    ukPhone,
    usPhone,
    genericPhone,
    examTags,
    basicDefs,
    wordForms,
    domainDefs: domainDefs.slice(0, 8).map(({ major, meanings }) => ({ major, meanings })),
    webTrans,
    phrases,
    examples,
    etymology,
    fanyiTran,
    ydWikiSummary,
  };
}

async function fetchFreeDict(word) {
  if (/\s/.test(word) || /[_./]/.test(word) || splitIdentifier(word).length > 1) return null;
  if (/^[A-Z0-9-]{2,6}$/.test(word)) return null;
  const url = `https://api.dictionaryapi.dev/api/v2/entries/en/${encodeURIComponent(word.toLowerCase())}`;
  const res = await fetch(url, {
    headers: FETCH_HEADERS,
    signal: AbortSignal.timeout(1800),
  });
  if (!res.ok) return null;
  const arr = await res.json();
  const entry = Array.isArray(arr) ? arr[0] : null;
  if (!entry) return null;

  let ukPhone = '';
  let usPhone = '';
  let ukAudioUrl = '';
  let usAudioUrl = '';

  if (Array.isArray(entry.phonetics)) {
    for (const ph of entry.phonetics) {
      const audio = String(ph?.audio || '');
      const text = String(ph?.text || '').replace(/^\/|\/$/g, '');
      if (audio.includes('-uk.') || audio.includes('/uk/')) {
        if (!ukAudioUrl) ukAudioUrl = audio;
        if (!ukPhone && text) ukPhone = text;
      } else if (audio.includes('-us.') || audio.includes('/us/')) {
        if (!usAudioUrl) usAudioUrl = audio;
        if (!usPhone && text) usPhone = text;
      } else if (text && !ukPhone && !usPhone) {
        ukPhone = text;
        usPhone = text;
      }
    }
  }

  const enDefs = [];
  const synonyms = new Set();
  if (Array.isArray(entry.meanings)) {
    for (const m of entry.meanings.slice(0, 3)) {
      const pos = m.partOfSpeech || '';
      if (Array.isArray(m.synonyms)) {
        m.synonyms.slice(0, 5).forEach((s) => synonyms.add(s));
      }
      if (Array.isArray(m.definitions)) {
        for (const d of m.definitions.slice(0, 2)) {
          if (d?.definition) {
            enDefs.push({ pos, def: d.definition, example: d.example || '' });
          }
        }
      }
    }
  }

  return {
    ukPhone,
    usPhone,
    ukAudioUrl,
    usAudioUrl,
    enDefs: enDefs.slice(0, 4),
    synonyms: Array.from(synonyms).slice(0, 8),
  };
}

const TECH_DESC_RE = /\b(software|programming|computing|computer|protocol|network|framework|library|database|language|algorithm|api|ai|artificial intelligence|machine learning|deep learning|diffusion|transformer|llm|gpu|nvidia|cuda|inference|quantization|fine-tuning|reinforcement learning|platform|operating system|browser|hardware|processor|cloud|cryptograph|web|server|tool|ide|developer|model|neural|google|microsoft|meta|amazon|openai|anthropic|deepseek|stability|hugging face|linux|windows|apple|open[- ]source)\b/i;

function escapeRegExp(s) {
  return String(s || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function looksLikeTechTermOrAcronym(word) {
  const s = String(word || '').trim();
  if (!s || s.length < 2 || s.length > 42) return false;
  if (/\s/.test(s)) return false;
  // All-caps acronyms (SDXL, GRPO, GGUF, GCP), mixed-case tech names (ComfyUI, vLLM, SGLang, DeepGEMM),
  // versioned/numeric tech terms (FP8, BF16, K8s, A100, H200, SD3, Llama3), or dotted/hyphenated tech tools
  if (/^[A-Z][A-Z0-9.+/-]{1,12}$/.test(s)) return true;
  if (/[a-z][A-Z]/.test(s) || /[A-Z]{2,}[a-z]/.test(s)) return true;
  if (/[A-Za-z]\d|\d[A-Za-z]/.test(s)) return true;
  if (/[.\-/]/.test(s)) return true;
  return false;
}

function extractAcronymExpansion(word, text, allowColonPrefix = false) {
  const src = String(text || '').trim();
  const w = String(word || '').trim();
  if (!src || !w || w.length < 2 || w.length > 12) return '';
  const esc = escapeRegExp(w);
  const valid = (cand) => {
    const c = String(cand || '').trim();
    return c.length > w.length + 3 && c.toLowerCase() !== w.toLowerCase();
  };
  // Pattern 1: "Full Term Name (WORD)"
  const p1 = new RegExp(`([A-Z][A-Za-z0-9\\-]{1,24}(?:\\s+(?:[A-Z][A-Za-z0-9\\-]{0,24}|of|for|in|and|to|with|on|the|by)){1,7})\\s*\\(\\s*${esc}\\s*\\)`, 'i');
  const m1 = src.match(p1);
  if (m1 && valid(m1[1])) return m1[1].trim();
  // Pattern 2: "WORD (Full Term Name)"
  const p2 = new RegExp(`\\b${esc}\\s*\\(\\s*([A-Z][A-Za-z0-9\\-\\s]{4,72})\\s*\\)`, 'i');
  const m2 = src.match(p2);
  if (m2 && valid(m2[1]) && !/^(?:also|see|or|e\.g\.|i\.e\.)/i.test(m2[1])) return m2[1].trim();
  // Pattern 3: "WORD: Full Paper Title" (used for academic Wikidata labels)
  if (allowColonPrefix) {
    const p3 = new RegExp(`^${esc}\\s*[:\\-–—]\\s*([A-Za-z0-9\\-\\s]{6,96})`, 'i');
    const m3 = src.match(p3);
    if (m3 && valid(m3[1])) return m3[1].trim();
  }
  return '';
}

const DISAMBIG_RE = /(?:may refer to|can refer to|has several meanings|other uses include|most commonly refers to|can also refer to)\s*:?|可以指\s*[：:]|有几个含义|可能指\s*[：:]|其他用法包括\s*[：:]|消歧义/i;

function isDisambiguationText(text) {
  const s = String(text || '').trim();
  if (!s) return true;
  if (DISAMBIG_RE.test(s) && (s.length < 220 || /[:：]\s*$/.test(s))) return true;
  if (/[:：]\s*$/.test(s) && s.length < 140) return true;
  return false;
}

function smartTrim(text, maxLen = 340) {
  const s = String(text || '').replace(/\s+/g, ' ').trim();
  const needsTrim = s.length > maxLen || (s.length > 100 && !/[.!?。！？…"”')）]$/.test(s));
  if (!needsTrim) return s;
  const cut = s.slice(0, maxLen);
  // Prefer ending at a full sentence boundary (. ! ? 。 ！ ？)
  const sentIdx = Math.max(
    cut.lastIndexOf('。'),
    cut.lastIndexOf('！'),
    cut.lastIndexOf('？'),
    cut.lastIndexOf('. '),
    cut.lastIndexOf('! '),
    cut.lastIndexOf('? ')
  );
  if (sentIdx >= Math.floor(Math.min(s.length, maxLen) * 0.45)) {
    return cut.slice(0, sentIdx + 1).trim();
  }
  if (s.length <= maxLen) return s;
  const spaceIdx = cut.lastIndexOf(' ');
  if (spaceIdx >= Math.floor(maxLen * 0.65)) {
    return cut.slice(0, spaceIdx).trim() + '…';
  }
  return cut.trim() + '…';
}

async function translateEnToZh(text) {
  const src = String(text || '').trim().slice(0, 480);
  if (!src) return '';
  // Skip if already mostly Chinese
  const zhChars = (src.match(/[\u4e00-\u9fff]/g) || []).length;
  if (zhChars > src.length * 0.3) return src;

  const raceValid = async (fn) => {
    const out = await fn();
    if (out && /[\u4e00-\u9fff]/.test(out)) return out;
    throw new Error('empty');
  };

  const tasks = [
    // Direct-CN non-Google fast JSON translator (Youdao jsonapi_s -> fanyi.tran)
    raceValid(async () => {
      const url = `https://dict.youdao.com/jsonapi_s?doctype=json&jsonversion=4&le=en&q=${encodeURIComponent(src)}`;
      const res = await fetch(url, {
        headers: { 'User-Agent': 'Mozilla/5.0' },
        signal: AbortSignal.timeout(3200),
      });
      if (!res.ok) return '';
      const j = await res.json();
      return String(j?.fanyi?.tran || '').trim();
    }),
    // Direct-CN non-Google multi-line POST translator (Youdao mobile)
    raceValid(async () => {
      const res = await fetch('https://m.youdao.com/translate', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
          'User-Agent': 'Mozilla/5.0',
        },
        body: new URLSearchParams({ inputtext: src, type: 'EN2ZH_CN' }),
        signal: AbortSignal.timeout(3200),
      });
      if (!res.ok) return '';
      const html = await res.text();
      const matches = [...html.matchAll(/<ul id="translateResult">([\s\S]*?)<\/ul>/gi)];
      if (!matches.length) return '';
      const lis = [...matches[0][1].matchAll(/<li>([\s\S]*?)<\/li>/gi)]
        .map((m) => stripHtmlTags(m[1]))
        .filter(Boolean);
      return lis.join('\n').trim();
    }),
    raceValid(async () => {
      const url = `https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=zh-CN&dt=t&q=${encodeURIComponent(src)}`;
      const res = await fetch(url, {
        headers: { 'User-Agent': 'Mozilla/5.0' },
        signal: AbortSignal.timeout(3500),
      });
      if (!res.ok) return '';
      const j = await res.json();
      if (!Array.isArray(j?.[0])) return '';
      return j[0].map((seg) => (Array.isArray(seg) ? seg[0] : '')).join('').trim();
    }),
    raceValid(async () => {
      const url = `https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=en&tl=zh-CN&q=${encodeURIComponent(src)}`;
      const res = await fetch(url, {
        headers: { 'User-Agent': 'Mozilla/5.0' },
        signal: AbortSignal.timeout(3500),
      });
      if (!res.ok) return '';
      const j = await res.json();
      if (Array.isArray(j) && typeof j[0] === 'string') return j[0].trim();
      if (Array.isArray(j?.[0]) && typeof j[0][0] === 'string') return j[0][0].trim();
      return '';
    }),
  ];

  try {
    return await Promise.any(tasks);
  } catch {
    return '';
  }
}

async function fetchZhWikiPage(title) {
  try {
    const url = `https://zh.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title.replace(/\s+/g, '_'))}`;
    const res = await fetch(url, {
      headers: {
        'User-Agent': 'AGY-TechDict/1.4',
        'Accept-Language': 'zh-CN,zh;q=0.9',
      },
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return null;
    const j = await res.json();
    if (!j?.extract || j.type === 'disambiguation') return null;
    const extract = smartTrim(j.extract, 260);
    if (!/[\u4e00-\u9fff]/.test(extract) || isDisambiguationText(extract)) return null;
    return {
      title: j.title || title,
      description: j.description || '',
      extract,
      url: j?.content_urls?.desktop?.page || '',
    };
  } catch {
    return null;
  }
}

async function fetchEnWikiPage(title) {
  try {
    const url = `https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title.replace(/\s+/g, '_'))}`;
    const res = await fetch(url, {
      headers: { 'User-Agent': 'AGY-TechDict/1.4' },
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return null;
    const j = await res.json();
    if (!j?.extract || j.type === 'disambiguation' || isDisambiguationText(j.extract)) return null;
    return {
      title: j.title || title,
      description: j.description || '',
      extract: smartTrim(j.extract, 340),
      url: j?.content_urls?.desktop?.page || '',
    };
  } catch {
    return null;
  }
}

async function searchTechWikiHit(word) {
  try {
    const q = `${word} AI OR software OR model OR computing OR technology OR protocol`;
    const url = `https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(q)}&format=json&srlimit=4`;
    const res = await fetch(url, {
      headers: { 'User-Agent': 'AGY-TechDict/1.3' },
      signal: AbortSignal.timeout(2600),
    });
    if (!res.ok) return null;
    const j = await res.json();
    const hits = Array.isArray(j?.query?.search) ? j.query.search : [];
    const lw = word.toLowerCase();
    const wordBoundaryRe = new RegExp(`\\b${escapeRegExp(word)}\\b`, 'i');

    let best = null;
    let bestScore = 0;

    for (let i = 0; i < hits.length; i += 1) {
      const hit = hits[i];
      const t = String(hit?.title || '');
      const lt = t.toLowerCase();
      const snip = stripHtmlTags(hit?.snippet || '');
      const isTech = TECH_DESC_RE.test(t) || TECH_DESC_RE.test(snip);
      if (!isTech) continue;

      let score = 0;
      if (lt === lw) score = 100;
      else if (lt.includes(lw)) score = 80;
      else if (wordBoundaryRe.test(snip)) score = 60 - i * 8;

      if (score > bestScore) {
        bestScore = score;
        best = { title: t, snippet: snip, directTitleMatch: lt.includes(lw) };
      }
    }
    return best;
  } catch {
    return null;
  }
}

const ZH_TECH_DESC_RE = /(软件|编程|计算机|电脑|协议|网络|框架|库|数据库|语言|算法|人工智能|机器学习|深度学习|扩散|模型|显卡|芯片|系统|浏览器|硬件|处理器|云|加密|服务器|工具|开发|开源|维基|百科|谷歌|微软|苹果|科技|技术)/;

async function fetchWikiSummary(word) {
  const [zhDirectRes, directRes, techHitRes] = await Promise.allSettled([
    fetchZhWikiPage(word),
    fetchEnWikiPage(word),
    searchTechWikiHit(word),
  ]);

  const zhDirect = zhDirectRes.status === 'fulfilled' ? zhDirectRes.value : null;
  const direct = directRes.status === 'fulfilled' ? directRes.value : null;
  const techHit = techHitRes.status === 'fulfilled' ? techHitRes.value : null;

  let chosen = direct;
  let matchedViaSnippet = false;
  let snippetHint = '';

  const directIsTech = Boolean(
    direct && (TECH_DESC_RE.test(direct.description) || TECH_DESC_RE.test(direct.extract))
  );
  const needTechRedirect = Boolean(
    (!direct || !directIsTech) &&
    techHit &&
    techHit.title.toLowerCase() !== (direct?.title || '').toLowerCase()
  );

  // Prefer native Simplified Chinese Wikipedia when available and no stronger English tech disambiguation overrides it
  if (zhDirect && (!needTechRedirect || ZH_TECH_DESC_RE.test(`${zhDirect.description} ${zhDirect.extract}`))) {
    const inferredFullName = extractAcronymExpansion(word, `${direct?.title || ''} ${direct?.extract || ''} ${zhDirect.extract}`);
    return {
      title: zhDirect.title,
      rawTitle: zhDirect.title,
      description: zhDirect.description,
      extract: zhDirect.extract,
      zhExtract: zhDirect.extract,
      inferredFullName,
      url: zhDirect.url,
    };
  }

  // Prefer tech-domain Wikipedia page if direct page is missing or non-tech (e.g. Antigravity -> physics, SDXL -> Stable Diffusion, GRPO -> DeepSeek)
  if (needTechRedirect) {
    const techPage = await fetchEnWikiPage(techHit.title);
    if (techPage) {
      chosen = techPage;
      matchedViaSnippet = !techHit.directTitleMatch;
      snippetHint = techHit.snippet || '';
    }
  }

  if (!chosen) return null;

  // Translate both description and extract together in a single request so the whole card is Chinese
  let zhDescription = chosen.description;
  let zhExtract = '';
  if (chosen.description) {
    const combined = await translateEnToZh(`${chosen.description}\n${chosen.extract}`);
    if (combined) {
      const nl = combined.indexOf('\n');
      if (nl > 0) {
        zhDescription = combined.slice(0, nl).trim();
        zhExtract = combined.slice(nl + 1).trim();
      } else {
        zhExtract = combined;
      }
    }
  } else {
    zhExtract = await translateEnToZh(chosen.extract);
  }
  const inferredFullName = extractAcronymExpansion(word, `${chosen.title} ${chosen.extract} ${snippetHint}`);

  return {
    title: matchedViaSnippet ? `${chosen.title}（关联词条）` : chosen.title,
    rawTitle: chosen.title,
    description: zhDescription,
    extract: chosen.extract,
    zhExtract,
    inferredFullName,
    url: chosen.url,
  };
}

async function fetchGithubProject(word) {
  if (!/^[A-Za-z][A-Za-z0-9_.\-/]{1,34}$/.test(word)) return null;
  try {
    const cleanQ = word.replace(/\//g, ' ').trim();
    const url = `https://api.github.com/search/repositories?q=${encodeURIComponent(`${cleanQ} in:name`)}&sort=stars&per_page=4`;
    const res = await fetch(url, {
      headers: GITHUB_HEADERS,
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return null;
    const j = await res.json();
    const items = Array.isArray(j?.items) ? j.items : [];
    const lw = word.toLowerCase();
    const normW = lw.replace(/[-_.\s]/g, '');

    let picked = null;
    for (const repo of items) {
      const name = String(repo?.name || '');
      const lname = name.toLowerCase();
      const normName = lname.replace(/[-_.\s]/g, '');
      const stars = Number(repo?.stargazers_count || 0);
      const desc = stripHtmlTags(repo?.description || '');
      if (!desc) continue;

      const exact = lname === lw || normName === normW;
      const strongPartial = (lname.includes(lw) || normName.includes(normW)) && stars >= 300;
      if ((exact && stars >= 30) || strongPartial) {
        picked = repo;
        break;
      }
    }

    if (!picked) return null;

    const description = stripHtmlTags(picked.description || '').slice(0, 300);
    const zhDescription = await translateEnToZh(description);
    const inferredFullName = extractAcronymExpansion(word, description, false);

    return {
      name: picked.name || word,
      fullName: picked.full_name || picked.name || word,
      stars: Number(picked.stargazers_count || 0),
      language: picked.language || '',
      topics: Array.isArray(picked.topics) ? picked.topics.slice(0, 5) : [],
      description,
      zhDescription,
      inferredFullName,
      url: picked.html_url || '',
    };
  } catch {
    return null;
  }
}

async function fetchWikidataEntity(word) {
  if (!word || word.length < 2 || word.length > 40) return null;
  try {
    const url = `https://www.wikidata.org/w/api.php?action=wbsearchentities&search=${encodeURIComponent(word)}&language=en&uselang=zh-cn&format=json&limit=5`;
    const res = await fetch(url, {
      headers: { 'User-Agent': 'AGY-TechDict/1.3' },
      signal: AbortSignal.timeout(2600),
    });
    if (!res.ok) return null;
    const j = await res.json();
    const list = Array.isArray(j?.search) ? j.search : [];
    if (!list.length) return null;

    const lw = word.toLowerCase();
    let best = null;
    let bestScore = -1;

    for (const item of list) {
      const label = String(item?.label || '').trim();
      const desc = String(item?.description || '').trim();
      const combined = `${label} ${desc}`;
      if (!label) continue;

      let score = 0;
      if (/学术文章|论文|scientific article|software|model|protocol|algorithm|framework|computing|ai|人工智能|软件|计算机|协议|标准|算法/i.test(combined)) {
        score += 50;
      }
      if (label.toLowerCase().startsWith(`${lw}:`) || label.toLowerCase().includes(`(${lw})`)) {
        score += 40;
      } else if (label.toLowerCase() === lw && desc && !/^organization$/i.test(desc)) {
        score += 20;
      }
      if (TECH_DESC_RE.test(combined)) score += 30;

      if (score > bestScore && score >= 30) {
        bestScore = score;
        best = item;
      }
    }

    if (!best) return null;
    const label = String(best.label || '').trim();
    const desc = String(best.description || '').trim();
    const zhLabel = await translateEnToZh(label);
    const zhDesc = desc ? await translateEnToZh(desc) : '';
    const inferredFullName = extractAcronymExpansion(word, label, true) || (label.toLowerCase() !== lw ? label : '');

    return {
      id: best.id || '',
      label,
      zhLabel,
      description: desc,
      zhDescription: zhDesc ? `${zhLabel || label}（${zhDesc}）` : (zhLabel || label),
      inferredFullName,
      url: best.concepturi || (best.id ? `https://www.wikidata.org/wiki/${best.id}` : ''),
    };
  } catch {
    return null;
  }
}

async function fetchMdnDocs(word) {
  if (!/^[A-Za-z][A-Za-z0-9_.\-]{1,28}$/.test(word)) return null;
  try {
    const url = `https://developer.mozilla.org/api/v1/search?q=${encodeURIComponent(word)}&locale=zh-CN&size=3`;
    const res = await fetch(url, {
      headers: { 'User-Agent': 'AGY-TechDict/1.2' },
      signal: AbortSignal.timeout(2200),
    });
    if (!res.ok) return null;
    const j = await res.json();
    const docs = Array.isArray(j?.documents) ? j.documents : [];
    const lw = word.toLowerCase();
    for (const d of docs) {
      const title = String(d?.title || '');
      const slug = String(d?.slug || '');
      const lastSeg = slug.split('/').pop() || '';
      const exactish =
        title.toLowerCase() === lw ||
        lastSeg.toLowerCase() === lw ||
        new RegExp(`\\b${lw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'i').test(title);
      if (exactish && d?.summary) {
        return {
          title,
          summary: String(d.summary).replace(/\s+/g, ' ').trim().slice(0, 220),
          url: `https://developer.mozilla.org${d.mdn_url}`,
        };
      }
    }
    return null;
  } catch {
    return null;
  }
}

export function createDictEngine(storage) {
  const enrichJobs = new Map();
  const audioJobs = new Map();

  function findLocalTerm(query) {
    const key = query.toLowerCase();
    const custom = storage.getCustomGlossary();
    if (custom[key]) return { ...custom[key], source: 'custom' };
    if (BUILTIN_GLOSSARY[key]) return { ...BUILTIN_GLOSSARY[key], source: 'builtin' };

    const hyphenKey = key.replace(/[\s_]+/g, '-');
    if (custom[hyphenKey]) return { ...custom[hyphenKey], source: 'custom' };
    if (BUILTIN_GLOSSARY[hyphenKey]) return { ...BUILTIN_GLOSSARY[hyphenKey], source: 'builtin' };

    return null;
  }

  async function fetchOnlineBundle(query, { queryForOnline, runEncyclopedia, localTech, ydPre = null }) {
    const [ydRes, fdRes, wikiRes, mdnRes] = await Promise.allSettled([
      ydPre ? Promise.resolve(ydPre) : fetchYoudao(queryForOnline),
      fetchFreeDict(query),
      runEncyclopedia ? fetchWikiSummary(query) : Promise.resolve(null),
      runEncyclopedia ? fetchMdnDocs(query) : Promise.resolve(null),
    ]);

    const yd = ydRes.status === 'fulfilled' ? ydRes.value : null;
    const fd = fdRes.status === 'fulfilled' ? fdRes.value : null;
    let wiki = wikiRes.status === 'fulfilled' ? wikiRes.value : null;
    const mdn = mdnRes.status === 'fulfilled' ? mdnRes.value : null;

    if (!wiki && yd?.ydWikiSummary && !isDisambiguationText(yd.ydWikiSummary)) {
      const cleanRaw = smartTrim(yd.ydWikiSummary, 320);
      if (!isDisambiguationText(cleanRaw)) {
        const zhDigest = await translateEnToZh(cleanRaw);
        if (!isDisambiguationText(zhDigest || cleanRaw)) {
          wiki = {
            title: query,
            description: '',
            extract: cleanRaw,
            zhExtract: zhDigest,
            url: '',
          };
        }
      }
    }

    const ydHasDef = Boolean(yd && (yd.basicDefs.length > 0 || yd.domainDefs.length > 0));
    const needEmergingLookup =
      runEncyclopedia &&
      !localTech &&
      (!ydHasDef || (!wiki && looksLikeTechTermOrAcronym(query)));

    let github = null;
    let wikidata = null;
    if (needEmergingLookup) {
      const [ghRes, wdRes] = await Promise.allSettled([
        fetchGithubProject(query),
        !ydHasDef ? fetchWikidataEntity(query) : Promise.resolve(null),
      ]);
      github = ghRes.status === 'fulfilled' ? ghRes.value : null;
      wikidata = wdRes.status === 'fulfilled' ? wdRes.value : null;
    }

    const online = { yd, fd, wiki, mdn, github, wikidata };
    // Avoid permanently caching an untranslated English-only wiki card if translation temporarily failed
    const wikiTranslationFailed = Boolean(wiki && wiki.extract && !wiki.zhExtract);
    if (!wikiTranslationFailed && (yd || fd || wiki || mdn || github || wikidata)) {
      storage.setCachedDict(query.toLowerCase(), online);
    }
    return online;
  }

  function ensureEnrichJob(query, params) {
    const key = query.toLowerCase();
    if (enrichJobs.has(key)) return enrichJobs.get(key);
    const job = fetchOnlineBundle(query, params)
      .catch(() => null)
      .finally(() => {
        enrichJobs.delete(key);
      });
    enrichJobs.set(key, job);
    return job;
  }

  async function lookupWord(rawInput, opts = {}) {
    const query = normalizeQuery(rawInput);
    if (!query) {
      return { ok: false, error: '请输入要查询的英文单词或专业术语' };
    }

    const localTech = findLocalTerm(query);
    const offlineBasic = !localTech ? findOfflineBasic(query) : null;
    const rawTokens = opts.skipSubLookup ? [] : splitIdentifier(query);
    const hasExplicitDelimiter = /[_\-./\s]/.test(query);
    // Avoid breaking known brand/product PascalCase names (e.g. ComfyUI, PyTorch, DeepGEMM) from encyclopedia lookup
    const isCodeCompound =
      rawTokens.length >= 2 &&
      (hasExplicitDelimiter || rawTokens.length >= 3 || (!localTech && !offlineBasic && !looksLikeTechTermOrAcronym(query)));
    const tokens = (localTech || offlineBasic) && !hasExplicitDelimiter ? [] : rawTokens;
    const isCompound = tokens.length >= 2 && (hasExplicitDelimiter || (!localTech && !offlineBasic));
    const spokenPhrase = isCodeCompound ? tokens.join(' ') : query;
    const cacheKey = query.toLowerCase();
    const fastMode = Boolean(opts.fast);

    let online = opts.skipCache ? null : storage.getCachedDict(cacheKey);
    let fromCache = Boolean(online);
    let enriching = false;
    const sources = [];
    if (localTech) {
      sources.push(localTech.source === 'custom' ? '自定义术语库' : '内置专业技术词库');
    } else if (offlineBasic) {
      sources.push('离线基础词库');
    }

    const queryForOnline = isCodeCompound ? spokenPhrase : query;
    const runEncyclopedia = !opts.skipSubLookup && (!isCodeCompound || (!hasExplicitDelimiter && tokens.length === 2));

    if (!online) {
      if (fastMode) {
        // Instant-First Fast Path:
        // 1) If hit in local tech glossary (474 terms) or offline basic dict (14.6k words), return in 0ms!
        //    Trigger full online enrichment (Wikipedia / GitHub / MDN / Youdao examples) in background.
        // 2) Otherwise fetch only the fastest Youdao endpoint (1.4s timeout) and trigger full enrichment in background.
        if ((localTech || offlineBasic) && !isCodeCompound) {
          enriching = !opts.skipSubLookup;
          if (enriching) {
            ensureEnrichJob(query, { queryForOnline, runEncyclopedia, localTech });
          }
          online = { yd: null, fd: null, wiki: null, mdn: null, github: null, wikidata: null };
        } else {
          let ydFast = null;
          try {
            ydFast = await fetchYoudao(queryForOnline, 1400);
          } catch {
            ydFast = null;
          }
          online = { yd: ydFast, fd: null, wiki: null, mdn: null, github: null, wikidata: null };
          if (runEncyclopedia) {
            enriching = true;
            ensureEnrichJob(query, { queryForOnline, runEncyclopedia, localTech, ydPre: ydFast });
          }
        }
      } else {
        online = await fetchOnlineBundle(query, { queryForOnline, runEncyclopedia, localTech });
      }
    }

    const yd = online?.yd || null;
    const fd = online?.fd || null;
    const wiki = online?.wiki || null;
    const mdn = online?.mdn || null;
    const github = online?.github || null;
    const wikidata = online?.wikidata || null;

    // For code compound identifiers (e.g. aux_pane, parseHttpHarnessConfig), look up sub-tokens in parallel and synthesize composite translation.
    // Skip noisy sub-token synthesis if an exact single-word GitHub project or Wikipedia page already explains a 2-part PascalCase name (e.g. DeepGEMM, ComfyUI).
    let subTokens = [];
    let compoundTranslation = null;
    const shouldSynthesizeCompound =
      isCompound &&
      (hasExplicitDelimiter || rawTokens.length >= 3 || (!enriching && !github && !wiki && !(yd?.basicDefs?.length)));

    if (shouldSynthesizeCompound) {
      const subResults = await Promise.all(
        tokens.slice(0, 6).map(async (tok) => {
          const r = await lookupWord(tok, {
            skipHistory: true,
            skipSubLookup: true,
            skipCache: Boolean(opts.skipCache),
            fast: fastMode,
          });
          const shortGloss = extractShortChineseGloss(r);
          return {
            token: tok,
            domain: r?.domain || '',
            summary: shortGloss || r?.summary || '',
            ukPhone: r?.ukPhone || '',
            usPhone: r?.usPhone || '',
          };
        })
      );

      subTokens = subResults;
      const glossParts = subResults
        .map((s) => s.summary)
        .filter((g) => g && g !== '暂无中文释义');

      const joinedGloss = glossParts.join(' · ');
      const naturalCombined = glossParts.length >= 2 && glossParts.length <= 4
        ? glossParts.map((g) => g.split(/[/／、]/)[0].trim()).join('')
        : joinedGloss;

      const phraseMeaning = yd?.fanyiTran || yd?.basicDefs?.[0] || yd?.webTrans?.[0] || '';
      const combinedUk = subResults.map((s) => s.ukPhone || s.usPhone).filter(Boolean).join(' ');
      const combinedUs = subResults.map((s) => s.usPhone || s.ukPhone).filter(Boolean).join(' ');

      if (glossParts.length > 0 || phraseMeaning) {
        compoundTranslation = {
          phrase: spokenPhrase,
          combined: phraseMeaning && phraseMeaning !== spokenPhrase
            ? `${phraseMeaning}${joinedGloss ? `（${joinedGloss}）` : ''}`
            : (naturalCombined && naturalCombined !== joinedGloss
              ? `${naturalCombined}（${joinedGloss}）`
              : joinedGloss),
          parts: subResults,
          ukPhone: combinedUk,
          usPhone: combinedUs,
        };
      }
    }

    if (yd && (yd.basicDefs.length || yd.domainDefs.length || yd.webTrans.length || yd.fanyiTran)) {
      sources.push(yd.domainDefs.length ? '有道学术专业词典' : '有道词典');
    }
    if (compoundTranslation) {
      sources.push('复合词智能合成');
    }
    if (fd && fd.enDefs.length) {
      sources.push('Free Dictionary');
    }
    if (github) {
      sources.push('GitHub 开源项目');
    }
    if (wiki) {
      sources.push('Wikipedia 百科');
    }
    if (wikidata) {
      sources.push('Wikidata 学术/实体库');
    }
    if (mdn) {
      sources.push('MDN 文档');
    }

    const rawUk = localTech?.uk || yd?.ukPhone || fd?.ukPhone || yd?.genericPhone || compoundTranslation?.ukPhone || '';
    const rawUs = localTech?.us || yd?.usPhone || fd?.usPhone || yd?.genericPhone || compoundTranslation?.usPhone || '';
    const ukPhone = rawUk || rawUs;
    const usPhone = rawUs || rawUk;
    const display = localTech?.display || query;

    const inferredFullName =
      localTech?.fullName ||
      github?.inferredFullName ||
      wiki?.inferredFullName ||
      wikidata?.inferredFullName ||
      (shouldSynthesizeCompound && spokenPhrase !== query ? spokenPhrase : '');

    const mergedBasicDefs =
      yd?.basicDefs?.length ? yd.basicDefs : (offlineBasic?.basicDefs || []);
    const mergedExamTags =
      yd?.examTags?.length ? yd.examTags : (offlineBasic?.examTags || []);

    const summary =
      localTech?.summary ||
      compoundTranslation?.combined ||
      (yd?.domainDefs?.[0] ? `[${yd.domainDefs[0].major}] ${yd.domainDefs[0].meanings.slice(0, 2).join('；')}` : '') ||
      mergedBasicDefs[0] ||
      github?.zhDescription ||
      wiki?.zhExtract?.slice(0, 120) ||
      wikidata?.zhDescription ||
      yd?.fanyiTran ||
      yd?.webTrans?.slice(0, 3).join('；') ||
      wiki?.extract?.slice(0, 100) ||
      (enriching ? '正在检索在线词库与百科...' : '暂无中文释义');

    const domain =
      localTech?.domain ||
      yd?.domainDefs?.[0]?.major ||
      (github ? 'GitHub 开源技术' : '') ||
      (wikidata ? '学术 / 百科术语' : '') ||
      (shouldSynthesizeCompound ? '复合代码术语' : '');

    // Filter out unrelated industrial/random Youdao examples when Youdao didn't even recognize the acronym
    // (e.g. "SDXL" matching a graphite nozzle part number) while tech/encyclopedia sources did recognize it.
    const ydRecognizedWord = Boolean(yd && (yd.basicDefs.length > 0 || yd.domainDefs.length > 0));
    const filteredExamples =
      !ydRecognizedWord && (localTech || github || wiki || wikidata)
        ? []
        : (yd?.examples || []);

    const result = {
      ok: true,
      word: query,
      spokenText: spokenPhrase,
      display,
      fullName: inferredFullName,
      domain,
      summary,
      ukPhone,
      usPhone,
      techEntry: localTech
        ? {
            source: localTech.source,
            domain: localTech.domain,
            fullName: localTech.fullName || '',
            summary: localTech.summary,
            details: localTech.details || [],
            examples: localTech.examples || [],
          }
        : null,
      compoundTranslation,
      basicDefs: mergedBasicDefs,
      domainDefs: yd?.domainDefs || [],
      webTrans: yd?.webTrans || [],
      wordForms: yd?.wordForms || [],
      examTags: mergedExamTags,
      phrases: yd?.phrases || [],
      examples: filteredExamples,
      etymology: yd?.etymology || '',
      enDefs: fd?.enDefs || [],
      synonyms: fd?.synonyms || [],
      wiki,
      github,
      wikidata,
      mdn,
      subTokens,
      sources,
      fromCache,
      enriching,
      saved: storage.isVocabSaved(query),
    };

    if (!opts.skipHistory) {
      storage.addHistory({
        word: query,
        display,
        summary,
        domain,
        uk: ukPhone,
        us: usPhone,
      });
    }

    // Speculative background audio prefetch: cache both UK & US MP3s while user reads definitions,
    // so clicking the pronunciation button plays in < 10ms (0.00s wait)!
    if (!opts.skipSubLookup) {
      prefetchAudio(query);
    }

    return result;
  }

  function detectAudioFormat(buf) {
    if (!buf || buf.length < 256) return null;
    // WAV header: "RIFF" .... "WAVE" (Youdao sometimes serves WAV with audio/mpeg Content-Type!)
    if (
      buf[0] === 0x52 && buf[1] === 0x49 && buf[2] === 0x46 && buf[3] === 0x46 &&
      buf[8] === 0x57 && buf[9] === 0x41 && buf[10] === 0x56 && buf[11] === 0x45
    ) {
      return { ext: 'wav', mimeType: 'audio/wav' };
    }
    // MP3 header: "ID3" tag or MPEG audio frame sync (0xFF 0xE0+)
    if (
      (buf[0] === 0x49 && buf[1] === 0x44 && buf[2] === 0x33) ||
      (buf[0] === 0xff && (buf[1] & 0xe0) === 0xe0)
    ) {
      return { ext: 'mp3', mimeType: 'audio/mpeg' };
    }
    return null;
  }

  async function downloadMp3(url, timeoutMs = 2400) {
    const res = await fetch(url, {
      headers: { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36' },
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!res.ok) return null;
    const ct = (res.headers.get('content-type') || '').toLowerCase();
    if (ct.includes('json') || ct.includes('text/html')) return null;
    const buf = Buffer.from(await res.arrayBuffer());
    const fmt = detectAudioFormat(buf);
    if (!fmt) return null;
    return { buf, ...fmt };
  }

  async function raceMp3Urls(urls, timeoutMs = 2400) {
    if (!urls.length) return null;
    try {
      return await Promise.any(
        urls.map(async (u) => {
          const item = await downloadMp3(u, timeoutMs);
          if (!item) throw new Error('empty');
          return item;
        })
      );
    } catch {
      return null;
    }
  }

  function formatSpokenForTts(word) {
    const tokens = splitIdentifier(word);
    if (tokens.length >= 2) return { spoken: tokens.join(' '), isCompoundOrPhrase: true };
    if (/\s/.test(word)) return { spoken: word, isCompoundOrPhrase: true };
    return { spoken: word, isCompoundOrPhrase: false };
  }

  async function fetchAudio(rawWord, accent = 'us') {
    const word = normalizeQuery(rawWord);
    const acc = accent === 'uk' ? 'uk' : 'us';
    if (!word) return { ok: false, error: 'Empty word' };

    const { spoken, isCompoundOrPhrase } = formatSpokenForTts(word);
    for (const ext of ['mp3', 'wav']) {
      const p = storage.audioCachePath(spoken, acc, ext);
      if (fs.existsSync(p) && fs.statSync(p).size > 256) {
        const buf = fs.readFileSync(p);
        const fmt = detectAudioFormat(buf) || { ext, mimeType: ext === 'wav' ? 'audio/wav' : 'audio/mpeg' };
        return {
          ok: true,
          word,
          spoken,
          accent: acc,
          cached: true,
          filePath: p,
          mimeType: fmt.mimeType,
          dataUri: `data:${fmt.mimeType};base64,${buf.toString('base64')}`,
        };
      }
    }

    const jobKey = `${acc}:${spoken.toLowerCase()}`;
    if (audioJobs.has(jobKey)) {
      return audioJobs.get(jobKey);
    }

    const job = (async () => {
      const typeParam = acc === 'uk' ? 1 : 2;
      const baiduLan = acc === 'uk' ? 'uk' : 'en';
      const tl = acc === 'uk' ? 'en-GB' : 'en-US';

      const ydUrl = `https://dict.youdao.com/dictvoice?audio=${encodeURIComponent(spoken)}&type=${typeParam}`;
      const baiduUrl = `https://fanyi.baidu.com/gettts?lan=${baiduLan}&text=${encodeURIComponent(spoken)}&spd=3&source=web`;
      const gttsUrl = `https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=${tl}&q=${encodeURIComponent(spoken)}`;

      const cached = storage.getCachedDict(word.toLowerCase());
      const fdUrl = acc === 'uk' ? cached?.fd?.ukAudioUrl : cached?.fd?.usAudioUrl;

      let audio = null;

      if (!isCompoundOrPhrase) {
        // Single words & acronyms (JSON, TCP, parse, harness, SDXL):
        // Concurrently fetch Youdao studio recording & Google 64kbps UK/US TTS (both have clean leading silence, never clip!).
        // Prefer Youdao true MP3 -> Google 64kbps UK/US MP3 -> Youdao lossless WAV -> Baidu TTS only as last-resort offline-proxy fallback.
        const [ydRes, gRes] = await Promise.allSettled([
          downloadMp3(ydUrl, 1800),
          downloadMp3(gttsUrl, 2400),
        ]);
        const ydAud = ydRes.status === 'fulfilled' ? ydRes.value : null;
        const gAud = gRes.status === 'fulfilled' ? gRes.value : null;
        audio = (ydAud && ydAud.ext === 'mp3' ? ydAud : null) || gAud || ydAud || null;
        if (!audio) {
          audio = await raceMp3Urls([baiduUrl, ...(fdUrl ? [fdUrl] : [])], 2400);
        }
      } else {
        // Compound identifiers & phrases (FreeDict, ComfyUI, aux_pane, parseHttpHarnessConfig):
        // Prefer Google 64kbps UK/US full-phrase MP3 (clean leading silence, crystal clear UK/US accent);
        // fall back to Baidu direct-CN TTS only if Google is unreachable.
        audio = await downloadMp3(gttsUrl, 2400).catch(() => null);
        if (!audio) {
          audio = await downloadMp3(baiduUrl, 2400).catch(() => null);
        }
      }

      if (audio) {
        const filePath = storage.audioCachePath(spoken, acc, audio.ext);
        fs.writeFileSync(filePath, audio.buf);
        storage.pruneAudioCache();
        return {
          ok: true,
          word,
          spoken,
          accent: acc,
          cached: false,
          filePath,
          mimeType: audio.mimeType,
          dataUri: `data:${audio.mimeType};base64,${audio.buf.toString('base64')}`,
        };
      }

      return { ok: false, word, spoken, accent: acc, error: '音频获取失败，请检查网络连接' };
    })().finally(() => {
      audioJobs.delete(jobKey);
    });

    audioJobs.set(jobKey, job);
    return job;
  }

  function prefetchAudio(rawWord) {
    const word = normalizeQuery(rawWord);
    if (!word) return;
    // Fire-and-forget warm-up of both UK & US audio into disk cache
    fetchAudio(word, 'us').catch(() => {});
    fetchAudio(word, 'uk').catch(() => {});
  }

  async function suggestWords(rawPrefix) {
    const prefix = normalizeQuery(rawPrefix).toLowerCase();
    if (!prefix) return [];

    const results = [];
    const seen = new Set();

    const merged = { ...BUILTIN_GLOSSARY, ...storage.getCustomGlossary() };
    for (const [k, v] of Object.entries(merged)) {
      if (k.startsWith(prefix) || String(v.display || '').toLowerCase().startsWith(prefix)) {
        seen.add(k);
        results.push({
          word: v.display || k,
          summary: v.summary || '',
          domain: v.domain || '专业词库',
          isTech: true,
        });
      }
    }

    if (results.length < 8) {
      const offline = getOfflineBasicDict();
      for (const [k, v] of Object.entries(offline)) {
        if (results.length >= 8) break;
        if (!seen.has(k) && k.startsWith(prefix)) {
          seen.add(k);
          const firstLine = String(v?.[0] || '').split('\n')[0] || '';
          results.push({
            word: k,
            summary: firstLine,
            domain: '',
            isTech: false,
          });
        }
      }
    }

    if (results.length < 6) {
      try {
        const url = `https://dict-mobile.iciba.com/interface/index.php?c=word&m=getsuggest&nums=6&is_need_mean=1&word=${encodeURIComponent(prefix)}`;
        const res = await fetch(url, { headers: FETCH_HEADERS, signal: AbortSignal.timeout(1200) });
        if (res.ok) {
          const j = await res.json();
          const items = Array.isArray(j?.message) ? j.message : [];
          for (const it of items) {
            const w = String(it?.key || '').trim();
            const lk = w.toLowerCase();
            if (!w || seen.has(lk)) continue;
            seen.add(lk);
            results.push({
              word: w,
              summary: String(it?.paraphrase || '').trim(),
              domain: '',
              isTech: false,
            });
          }
        }
      } catch {
        // offline fallback
      }
    }

    return results.slice(0, 8);
  }

  async function enrichWord(rawInput) {
    const query = normalizeQuery(rawInput);
    if (!query) return { ok: false, error: 'Empty word' };
    const key = query.toLowerCase();
    const pending = enrichJobs.get(key);
    if (pending) {
      await pending;
    }
    return lookupWord(query, { fast: false, skipHistory: true });
  }

  function listBuiltinGlossary() {
    return Object.entries(BUILTIN_GLOSSARY)
      .map(([key, v]) => ({ key, ...v }))
      .sort((a, b) => a.display.localeCompare(b.display));
  }

  return {
    lookupWord,
    enrichWord,
    fetchAudio,
    prefetchAudio,
    suggestWords,
    listBuiltinGlossary,
    builtinCount: Object.keys(BUILTIN_GLOSSARY).length,
  };
}
