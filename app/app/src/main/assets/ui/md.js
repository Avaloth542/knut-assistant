// Markdown to elements. Text only ever becomes text, so nothing in it can run.
const el = (tag, ...kids) => { const e = document.createElement(tag); e.append(...kids); return e; };
function inline(s) {
  const out = [], re = /(`[^`]+`)|\*\*(.+?)\*\*|(?<![\w*])\*([^*\s][^*]*)\*|\[([^\]]+)\]\((https?:[^)\s]+)\)|(https?:\/\/[^\s<>)]+)/g;
  let at = 0, m;
  while ((m = re.exec(s))) {
    out.push(s.slice(at, m.index)); at = re.lastIndex;
    if (m[1]) out.push(el('code', m[1].slice(1, -1)));
    else if (m[2]) out.push(el('strong', ...inline(m[2])));
    else if (m[3]) out.push(el('span', ...inline(m[3])));
    else { const a = el('a', m[4] || m[6]); a.href = m[5] || m[6]; out.push(a); }
  }
  out.push(s.slice(at));
  return out.filter(x => x !== '');
}
const cells = l => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|'));
export function markdown(text) {
  const box = el('div'); box.className = 'md';
  const L = String(text).replace(/\r/g, '').split('\n');
  const special = /^\s*(#{1,6}\s|[-*+]\s|\d+[.)]\s|>|```|\|)/;
  for (let i = 0; i < L.length;) {
    const l = L[i]; let m;
    if (!l.trim() || /^\s*([-*_]\s*){3,}$/.test(l)) { i++; continue; }
    if (/^\s*```/.test(l)) { const c = []; i++; while (i < L.length && !/^\s*```/.test(L[i])) c.push(L[i++]); i++; box.append(el('pre', c.join('\n'))); continue; }
    if ((m = /^\s*(#{1,6})\s+(.*)/.exec(l))) { box.append(el('h' + Math.min(3, m[1].length), ...inline(m[2].replace(/\s#+$/, '')))); i++; continue; }
    if (/^\s*\|/.test(l) && /^\s*\|?[\s:|-]+$/.test(L[i + 1] || '') && L[i + 1].includes('-')) {
      const t = el('table', el('tr', ...cells(l).map(c => el('th', ...inline(c))))); i += 2;
      while (i < L.length && /\|/.test(L[i]) && L[i].trim()) t.append(el('tr', ...cells(L[i++]).map(c => el('td', ...inline(c)))));
      box.append(t); continue;
    }
    if ((m = /^\s*([-*+]|\d+[.)])\s+/.exec(l))) {
      const list = el(/\d/.test(m[1]) ? 'ol' : 'ul');
      while (i < L.length && (m = /^(\s*)([-*+]|\d+[.)])\s+(.*)/.exec(L[i]))) { const li = el('li', ...inline(m[3].replace(/^\[ \]/, '☐').replace(/^\[x\]/i, '☑'))); li.style.marginLeft = m[1].length * 8 + 'px'; list.append(li); i++; }
      box.append(list); continue;
    }
    if (/^\s*>/.test(l)) { const q = []; while (i < L.length && /^\s*>/.test(L[i])) q.push(L[i++].replace(/^\s*>\s?/, '')); box.append(el('blockquote', ...inline(q.join(' ')))); continue; }
    const p = []; do p.push(L[i++].trim()); while (i < L.length && L[i].trim() && !special.test(L[i]));
    box.append(el('p', ...inline(p.join(' '))));
  }
  return box;
}
