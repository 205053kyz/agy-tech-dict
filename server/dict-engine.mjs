import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BUILTIN_GLOSSARY_PATH = path.resolve(__dirname, '../data/tech-glossary.json');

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
  'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AGY-TechDict/1.1',
  'Accept': 'application/json, text/plain, */*',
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

async function fetchYoudao(word) {
  const url = `https://dict.youdao.com/jsonapi?q=${encodeURIComponent(word)}`;
  const res = await fetch(url, {
    headers: FETCH_HEADERS,
    signal: AbortSignal.timeout(5000),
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

const TECH_DESC_RE = /\b(software|programming|computing|computer|protocol|network|framework|library|database|language|algorithm|api|ai|artificial intelligence|platform|operating system|browser|hardware|processor|cloud|cryptograph|web|server|tool|ide|developer|model|neural|google|microsoft|meta|amazon|linux|windows|apple|open[- ]source)\b/i;

async function translateEnToZh(text) {
  const src = String(text || '').trim().slice(0, 360);
  if (!src) return '';
  try {
    const url = `https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=zh-CN&dt=t&q=${encodeURIComponent(src)}`;
    const res = await fetch(url, {
      headers: { 'User-Agent': 'Mozilla/5.0' },
      signal: AbortSignal.timeout(2600),
    });
    if (!res.ok) return '';
    const j = await res.json();
    if (!Array.isArray(j?.[0])) return '';
    return j[0].map((seg) => (Array.isArray(seg) ? seg[0] : '')).join('').trim();
  } catch {
    return '';
  }
}

async function fetchEnWikiPage(title) {
  try {
    const url = `https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title.replace(/\s+/g, '_'))}`;
    const res = await fetch(url, {
      headers: { 'User-Agent': 'AGY-TechDict/1.2' },
      signal: AbortSignal.timeout(2600),
    });
    if (!res.ok) return null;
    const j = await res.json();
    if (!j?.extract || j.type === 'disambiguation') return null;
    return {
      title: j.title || title,
      description: j.description || '',
      extract: String(j.extract).slice(0, 340),
      url: j?.content_urls?.desktop?.page || '',
    };
  } catch {
    return null;
  }
}

async function searchTechWikiTitle(word) {
  try {
    const q = `${word} software OR computing OR technology OR AI OR protocol`;
    const url = `https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(q)}&format=json&srlimit=3`;
    const res = await fetch(url, {
      headers: { 'User-Agent': 'AGY-TechDict/1.2' },
      signal: AbortSignal.timeout(2400),
    });
    if (!res.ok) return null;
    const j = await res.json();
    const hits = Array.isArray(j?.query?.search) ? j.query.search : [];
    const lw = word.toLowerCase();
    for (const hit of hits) {
      const t = String(hit?.title || '');
      const lt = t.toLowerCase();
      const snip = stripHtmlTags(hit?.snippet || '');
      if (lt.includes(lw) && (TECH_DESC_RE.test(t) || TECH_DESC_RE.test(snip))) {
        return t;
      }
    }
    return null;
  } catch {
    return null;
  }
}

async function fetchWikiSummary(word) {
  // Fetch direct English Wikipedia summary and tech-disambiguated search concurrently
  const [directRes, techTitleRes] = await Promise.allSettled([
    fetchEnWikiPage(word),
    searchTechWikiTitle(word),
  ]);

  const direct = directRes.status === 'fulfilled' ? directRes.value : null;
  const techTitle = techTitleRes.status === 'fulfilled' ? techTitleRes.value : null;

  let chosen = direct;
  const directIsTech = Boolean(
    direct && (TECH_DESC_RE.test(direct.description) || TECH_DESC_RE.test(direct.extract))
  );

  // If direct page is missing or non-tech (e.g. Antigravity -> physics) and a tech Wikipedia page exists (e.g. Google Antigravity), prefer the tech page!
  if ((!chosen || !directIsTech) && techTitle && techTitle.toLowerCase() !== (direct?.title || '').toLowerCase()) {
    const techPage = await fetchEnWikiPage(techTitle);
    if (techPage) chosen = techPage;
  }

  if (!chosen) return null;

  // Translate English encyclopedia abstract into concise Chinese for fast reading
  const zhExtract = await translateEnToZh(chosen.extract);
  return {
    title: chosen.title,
    description: chosen.description,
    extract: chosen.extract,
    zhExtract,
    url: chosen.url,
  };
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

  async function lookupWord(rawInput, opts = {}) {
    const query = normalizeQuery(rawInput);
    if (!query) {
      return { ok: false, error: '请输入要查询的英文单词或专业术语' };
    }

    const tokens = opts.skipSubLookup ? [] : splitIdentifier(query);
    const isCompound = tokens.length >= 2;
    const spokenPhrase = isCompound ? tokens.join(' ') : query;
    const localTech = findLocalTerm(query);
    const cacheKey = query.toLowerCase();

    let online = opts.skipCache ? null : storage.getCachedDict(cacheKey);
    let fromCache = Boolean(online);
    const sources = [];
    if (localTech) {
      sources.push(localTech.source === 'custom' ? '自定义术语库' : '内置专业技术词库');
    }

    if (!online) {
      const queryForOnline = isCompound ? spokenPhrase : query;
      const runEncyclopedia = !opts.skipSubLookup && !isCompound;
      const [ydRes, fdRes, wikiRes, mdnRes] = await Promise.allSettled([
        fetchYoudao(queryForOnline),
        fetchFreeDict(query),
        runEncyclopedia ? fetchWikiSummary(query) : Promise.resolve(null),
        runEncyclopedia ? fetchMdnDocs(query) : Promise.resolve(null),
      ]);

      const yd = ydRes.status === 'fulfilled' ? ydRes.value : null;
      const fd = fdRes.status === 'fulfilled' ? fdRes.value : null;
      let wiki = wikiRes.status === 'fulfilled' ? wikiRes.value : null;
      const mdn = mdnRes.status === 'fulfilled' ? mdnRes.value : null;

      if (!wiki && yd?.ydWikiSummary) {
        wiki = {
          title: query,
          description: '',
          extract: yd.ydWikiSummary,
          zhExtract: yd.ydWikiSummary,
          url: '',
        };
      }

      online = { yd, fd, wiki, mdn };
      if (yd || fd || wiki || mdn) {
        storage.setCachedDict(cacheKey, online);
      }
    }

    const yd = online?.yd || null;
    const fd = online?.fd || null;
    const wiki = online?.wiki || null;
    const mdn = online?.mdn || null;

    // For compound identifiers (e.g. aux_pane, parseHttpHarnessConfig), look up sub-tokens in parallel and synthesize composite translation!
    let subTokens = [];
    let compoundTranslation = null;

    if (isCompound) {
      const subResults = await Promise.all(
        tokens.slice(0, 6).map(async (tok) => {
          const r = await lookupWord(tok, {
            skipHistory: true,
            skipSubLookup: true,
            skipCache: Boolean(opts.skipCache),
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
    if (wiki) {
      sources.push('Wikipedia 百科');
    }
    if (mdn) {
      sources.push('MDN 文档');
    }

    const rawUk = localTech?.uk || yd?.ukPhone || fd?.ukPhone || yd?.genericPhone || compoundTranslation?.ukPhone || '';
    const rawUs = localTech?.us || yd?.usPhone || fd?.usPhone || yd?.genericPhone || compoundTranslation?.usPhone || '';
    const ukPhone = rawUk || rawUs;
    const usPhone = rawUs || rawUk;
    const display = localTech?.display || query;

    const summary =
      localTech?.summary ||
      compoundTranslation?.combined ||
      (yd?.domainDefs?.[0] ? `[${yd.domainDefs[0].major}] ${yd.domainDefs[0].meanings.slice(0, 2).join('；')}` : '') ||
      yd?.basicDefs?.[0] ||
      yd?.fanyiTran ||
      yd?.webTrans?.slice(0, 3).join('；') ||
      wiki?.extract?.slice(0, 80) ||
      '暂无中文释义';

    const domain =
      localTech?.domain ||
      yd?.domainDefs?.[0]?.major ||
      (isCompound ? '复合代码术语' : '');

    const result = {
      ok: true,
      word: query,
      spokenText: spokenPhrase,
      display,
      fullName: localTech?.fullName || (isCompound && spokenPhrase !== query ? spokenPhrase : ''),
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
      basicDefs: yd?.basicDefs || [],
      domainDefs: yd?.domainDefs || [],
      webTrans: yd?.webTrans || [],
      wordForms: yd?.wordForms || [],
      examTags: yd?.examTags || [],
      phrases: yd?.phrases || [],
      examples: yd?.examples || [],
      etymology: yd?.etymology || '',
      enDefs: fd?.enDefs || [],
      synonyms: fd?.synonyms || [],
      wiki,
      mdn,
      subTokens,
      sources,
      fromCache,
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

    return result;
  }

  async function downloadMp3(url) {
    const res = await fetch(url, {
      headers: { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36' },
      signal: AbortSignal.timeout(5500),
    });
    if (!res.ok) return null;
    const ct = (res.headers.get('content-type') || '').toLowerCase();
    if (ct.includes('json') || ct.includes('text/html')) return null;
    const buf = Buffer.from(await res.arrayBuffer());
    if (buf.length < 256) return null;
    return buf;
  }

  async function fetchAudio(rawWord, accent = 'us') {
    const word = normalizeQuery(rawWord);
    const acc = accent === 'uk' ? 'uk' : 'us';
    if (!word) return { ok: false, error: 'Empty word' };

    const tokens = splitIdentifier(word);
    const isCompoundOrPhrase = tokens.length >= 2 || /\s/.test(word);
    const spoken = tokens.length >= 2 ? tokens.join(' ') : word;

    const filePath = storage.audioCachePath(spoken, acc);
    if (fs.existsSync(filePath) && fs.statSync(filePath).size > 256) {
      const buf = fs.readFileSync(filePath);
      return {
        ok: true,
        word,
        spoken,
        accent: acc,
        cached: true,
        filePath,
        mimeType: 'audio/mpeg',
        dataUri: `data:audio/mpeg;base64,${buf.toString('base64')}`,
      };
    }

    const typeParam = acc === 'uk' ? 1 : 2;
    const tl = acc === 'uk' ? 'en-GB' : 'en-US';
    const gttsUrl = `https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=${tl}&q=${encodeURIComponent(spoken)}`;
    const ydUrl = `https://dict.youdao.com/dictvoice?audio=${encodeURIComponent(spoken)}&type=${typeParam}`;

    // Single words prefer Youdao studio audio first; compound/phrases prefer Google TTS UK/US first!
    const urls = isCompoundOrPhrase ? [gttsUrl, ydUrl] : [ydUrl, gttsUrl];

    const cached = storage.getCachedDict(word.toLowerCase());
    const fdUrl = acc === 'uk' ? cached?.fd?.ukAudioUrl : cached?.fd?.usAudioUrl;
    if (fdUrl) urls.push(fdUrl);

    for (const url of urls) {
      try {
        const buf = await downloadMp3(url);
        if (!buf) continue;
        fs.writeFileSync(filePath, buf);
        storage.pruneAudioCache();
        return {
          ok: true,
          word,
          spoken,
          accent: acc,
          cached: false,
          filePath,
          mimeType: 'audio/mpeg',
          dataUri: `data:audio/mpeg;base64,${buf.toString('base64')}`,
        };
      } catch {
        // try next source
      }
    }

    // Ultimate fallback for compound words: fetch individual sub-word MP3s from Youdao and concatenate!
    if (tokens.length >= 2) {
      const parts = [];
      for (const tok of tokens.slice(0, 5)) {
        try {
          const b = await downloadMp3(`https://dict.youdao.com/dictvoice?audio=${encodeURIComponent(tok)}&type=${typeParam}`);
          if (b) parts.push(b);
        } catch {}
      }
      if (parts.length > 0) {
        const merged = Buffer.concat(parts);
        fs.writeFileSync(filePath, merged);
        storage.pruneAudioCache();
        return {
          ok: true,
          word,
          spoken,
          accent: acc,
          cached: false,
          filePath,
          mimeType: 'audio/mpeg',
          dataUri: `data:audio/mpeg;base64,${merged.toString('base64')}`,
        };
      }
    }

    return { ok: false, word, spoken, accent: acc, error: '音频获取失败，请检查网络连接' };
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

    try {
      const url = `https://dict-mobile.iciba.com/interface/index.php?c=word&m=getsuggest&nums=6&is_need_mean=1&word=${encodeURIComponent(prefix)}`;
      const res = await fetch(url, { headers: FETCH_HEADERS, signal: AbortSignal.timeout(2200) });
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

    return results.slice(0, 8);
  }

  function listBuiltinGlossary() {
    return Object.entries(BUILTIN_GLOSSARY)
      .map(([key, v]) => ({ key, ...v }))
      .sort((a, b) => a.display.localeCompare(b.display));
  }

  return {
    lookupWord,
    fetchAudio,
    suggestWords,
    listBuiltinGlossary,
    builtinCount: Object.keys(BUILTIN_GLOSSARY).length,
  };
}
