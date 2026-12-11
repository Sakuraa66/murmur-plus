import { pinyin } from 'pinyin-pro';

const _cache = new Map<string, { lower: string; initials: string; full: string }>();

function getIndex(text: string) {
  let entry = _cache.get(text);
  if (entry) return entry;
  const lower = text.toLowerCase();
  const initials = pinyin(text, { pattern: 'first', toneType: 'none', separator: '' }).toLowerCase();
  const full = pinyin(text, { toneType: 'none', separator: '' }).toLowerCase();
  entry = { lower, initials, full };
  if (_cache.size > 4000) _cache.clear();
  _cache.set(text, entry);
  return entry;
}

/** Match Chinese/English text against keyword by substring, pinyin initials (e.g. zm -> 张明), or full pinyin. */
export function matchesPinyin(text: string | undefined | null, query: string): boolean {
  const kw = query.trim().toLowerCase();
  if (!kw) return true;
  if (!text) return false;
  const idx = getIndex(text);
  return idx.lower.includes(kw) || idx.initials.includes(kw) || idx.full.includes(kw);
}
