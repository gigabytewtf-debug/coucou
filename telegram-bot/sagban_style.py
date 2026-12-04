# -*- coding: utf-8 -*-
"""Sagban Sales Radar — ягона PDF дизайни («Брендлар бўйича савдо» ҳисоботи услуби).
Шрифт Onest (kit/fonts), оч кулранг фон, оқ юмалоқ карточкалар, тўқ рангли KPI плиткалар, чиплар.
Ишлатиш:  from sagban_style import *   →  html_doc(title, body, portrait=True), kpi(), card(), chip(), donut(), hbars(), table_css...
"""
import os, json, base64, html

KIT = os.path.dirname(os.path.abspath(__file__))
E = lambda s: html.escape(str(s if s is not None else ''))

# ---- палитра (Брендлар ҳисоботи билан бир хил)
C = dict(bg='#f5f6f8', card='#ffffff', ink='#2b2e3a', ink2='#5c6070', muted='#8b8f9e', line='#e8e9ee', track='#f0f1f5',
         blue='#5b8bd6', green='#4ea67d', orange='#e0a042', red='#e58a93', navy='#2f6690', navy2='#24506f', purple='#8b74c9', teal='#4fa3a8',
         good='#378763', good_bg='#e0f2e9', bad='#b8485a', bad_bg='#f9e3e5', warn='#b77a1f', warn_bg='#fbeedb')
# категориялар учун тартибли ранглар (бренд нуқталари каби)
SERIES = ['#5b8bd6', '#4ea67d', '#e0a042', '#e58a93', '#8b74c9', '#4fa3a8', '#d98cc0', '#a9b94a', '#c98a96', '#7f8aa3']


def fonts_css():
    css = ''
    for w in (400, 500, 600, 700):
        for sub in ('cyrillic', 'latin'):
            fp = os.path.join(KIT, 'fonts', f'onest-{sub}-{w}-normal.woff2')
            if os.path.exists(fp):
                css += "@font-face{font-family:'Onest';font-weight:%d;font-display:block;src:url(data:font/woff2;base64,%s) format('woff2')}\n" % (w, base64.b64encode(open(fp, 'rb').read()).decode())
    return css


CSS = """
:root{--bg:#f5f6f8;--card:#fff;--ink:#2b2e3a;--ink2:#5c6070;--muted:#8b8f9e;--line:#e8e9ee;--track:#f0f1f5;
--blue:#5b8bd6;--green:#4ea67d;--orange:#e0a042;--red:#e58a93;--navy:#2f6690;--navy2:#24506f;--purple:#8b74c9;--teal:#4fa3a8;
--good:#378763;--good-bg:#e0f2e9;--bad:#b8485a;--bad-bg:#f9e3e5;--warn:#b77a1f;--warn-bg:#fbeedb;--sans:"Onest",system-ui,Calibri,sans-serif}
*{box-sizing:border-box}html,body{background:var(--bg)}body{color:var(--ink);font-family:var(--sans);font-size:13px;line-height:1.4;font-variant-numeric:tabular-nums;margin:0;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.wrap{padding:14px 14px 18px;display:flex;flex-direction:column;gap:12px}
header{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:8px}
.eyebrow{font-size:11px;letter-spacing:.09em;text-transform:uppercase;color:var(--blue);font-weight:600}
h1{margin:2px 0 0;font-size:22px;font-weight:700;line-height:1.15}.stamp{font-size:11.5px;color:var(--muted);text-align:right;line-height:1.35}
.kpis{display:grid;gap:10px}.kpis.c2{grid-template-columns:1fr 1fr}.kpis.c3{grid-template-columns:1fr 1fr 1fr}.kpis.c4{grid-template-columns:repeat(4,1fr)}.kpis.c5{grid-template-columns:repeat(5,1fr)}
.kpi{border-radius:14px;padding:11px 13px;color:#fff;background:var(--c,var(--blue));min-width:0;page-break-inside:avoid}
.kpi .l{font-size:11.5px;opacity:.92}.kpi .v{font-size:24px;font-weight:700;margin-top:1px;line-height:1.1}.kpi .v small{font-size:12px;font-weight:500;opacity:.9;margin-left:3px}.kpi .d{font-size:11px;opacity:.92;margin-top:3px}
.kpi.light{background:var(--card);color:var(--ink);border:1px solid var(--line);border-top:4px solid var(--c,var(--blue))}.kpi.light .l,.kpi.light .d{color:var(--ink2);opacity:1}
.hero{background:var(--navy);color:#fff;border-radius:16px;text-align:center;padding:0 0 12px;overflow:hidden;page-break-inside:avoid}
.hero .t{font-weight:700;font-size:14px;background:var(--navy2);padding:8px}.hero .v{font-size:30px;font-weight:700;margin-top:8px}.hero .v small{font-size:13px;font-weight:500;opacity:.9}.hero .d{font-size:12px;opacity:.92;margin-top:4px;line-height:1.5}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:13px 15px;display:flex;flex-direction:column;gap:9px;min-width:0;page-break-inside:avoid}
.card h2{margin:0;font-size:15px;font-weight:700}.sub{margin:0;font-size:11.5px;color:var(--muted)}
.g2{display:grid;grid-template-columns:1fr 1fr;gap:12px}.g3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}.g21{display:grid;grid-template-columns:1.4fr 1fr;gap:12px}
.legend{display:flex;gap:6px 14px;flex-wrap:wrap;font-size:11.5px;color:var(--ink2)}.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px}
svg{display:block;max-width:100%;height:auto}svg text{font-family:var(--sans);fill:var(--muted);font-size:10.5px}
table.t{width:100%;border-collapse:collapse;font-size:12.3px}.t th{font-size:10.8px;font-weight:600;color:var(--muted);text-align:right;padding:5px 6px;border-bottom:1px solid var(--line);white-space:nowrap;line-height:1.2}
.t th:first-child,.t td:first-child,.t .l{text-align:left}.t td{padding:5px 6px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
.t td.nm{max-width:260px;overflow:hidden;text-overflow:ellipsis}.t td.wrap{white-space:normal;text-align:left;color:var(--ink2);font-size:11.5px}
.t tr.tot td{font-weight:700;background:var(--track);border-top:2px solid var(--line)}.t tr.cur td{background:#fff8e6}.t tr.grp td{background:var(--track);font-weight:700;text-align:left}
.dot{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.chip{display:inline-block;font-size:11px;font-weight:600;border-radius:999px;padding:1px 8px;white-space:nowrap}
.chip.good{background:var(--good-bg);color:var(--good)}.chip.bad{background:var(--bad-bg);color:var(--bad)}.chip.warn{background:var(--warn-bg);color:var(--warn)}.chip.mut{background:var(--track);color:var(--muted)}
.verdict{border-radius:14px;padding:11px 15px;font-size:13px;line-height:1.5;page-break-inside:avoid}.verdict b{font-size:14.5px}
.verdict.bad{background:var(--bad-bg)}.verdict.good{background:var(--good-bg)}.verdict.warn{background:var(--warn-bg)}.verdict.info{background:#e3ecfa}
.hb{display:grid;grid-template-columns:var(--lw,130px) 1fr var(--rw,86px);gap:8px;align-items:center;font-size:12px}.hb .bar{display:flex;height:13px;border-radius:4px;overflow:hidden;background:var(--track)}
.hb .r{text-align:right;font-weight:600}.rows{display:flex;flex-direction:column;gap:7px}.foot{font-size:11px;color:var(--muted);line-height:1.5}
ul.rec{margin:0;padding-left:18px;display:flex;flex-direction:column;gap:5px;font-size:12.8px}
.sec{font-size:17px;font-weight:700;margin:2px 0 0;padding-left:9px;border-left:5px solid var(--blue)}
.pg{page-break-before:always;height:0;margin:0}
"""


def html_doc(title, body, portrait=True, margin='9mm'):
    size = 'A4 portrait' if portrait else 'A4 landscape'
    return (f'<!doctype html><html lang="uz"><head><meta charset="utf-8"><title>{E(title)}</title>'
            f'<style>{fonts_css()}{CSS}@page{{size:{size};margin:{margin}}}</style></head><body><div class="wrap">{body}</div></body></html>')


def header(eyebrow, title, stamp):
    return f'<header><div><div class="eyebrow">{E(eyebrow)}</div><h1>{E(title)}</h1></div><div class="stamp">{stamp}</div></header>'


def kpi(label, value, detail='', color='var(--blue)', unit='', light=False):
    u = f'<small>{E(unit)}</small>' if unit else ''
    return f'<div class="kpi{" light" if light else ""}" style="--c:{color}"><div class="l">{E(label)}</div><div class="v">{value}{u}</div><div class="d">{detail}</div></div>'


def hero(title, value, unit, detail):
    return f'<div class="hero"><div class="t">{E(title)}</div><div class="v">{value} <small>{E(unit)}</small></div><div class="d">{detail}</div></div>'


def card(title, inner, sub=''):
    return f'<div class="card"><h2>{E(title)}</h2>' + (f'<p class="sub">{sub}</p>' if sub else '') + inner + '</div>'


def chip(text, kind='good'):
    return f'<span class="chip {kind}">{text}</span>'


def dot(color): return f'<i class="dot" style="background:{color}"></i>'


# Жадвал саҳифага сиғмаса: шрифт ва падингни 0,5 px дан кичрайтирамиз (энг кам 9 px), кейин сарлавҳаларни икки қаторга ўтказамиз.
FIT_JS = """() => {
  const out = {shrunk: [], overflow: 0};
  const cw = el => { const cs = getComputedStyle(el); return el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight); };
  document.querySelectorAll('table').forEach((t, i) => {
    const box = t.parentElement; if (!box) return;
    let n = 0;
    const fits = () => t.getBoundingClientRect().width <= cw(box) + 1.5;
    while (!fits() && n < 10) {
      t.querySelectorAll('th,td').forEach(c => {
        const cs = getComputedStyle(c); const fs = parseFloat(cs.fontSize);
        if (fs > 9) c.style.fontSize = (fs - 0.5) + 'px';
        const pl = parseFloat(cs.paddingLeft); if (pl > 3) { c.style.paddingLeft = (pl - 0.5) + 'px'; c.style.paddingRight = (pl - 0.5) + 'px'; }
      });
      n++;
    }
    if (!fits()) { t.querySelectorAll('th').forEach(h => h.style.whiteSpace = 'normal'); n++; }
    if (!fits()) { t.querySelectorAll('td.nm').forEach(c => c.style.maxWidth = '120px'); n++; }
    if (n) out.shrunk.push({i, steps: n, fits: fits()});
  });
  const de = document.documentElement; out.overflow = Math.max(0, de.scrollWidth - de.clientWidth);
  return out;
}"""

# Саҳифалаш: ҳар бир блок (карточка, KPI қатори, сарлавҳа, grid) бутунлигича бир саҳифада туради — карточка сарлавҳаси
# бир саҳифада, жадвали кейингисида қолиб кетмайди. Саҳифага сиғмайдиган узун жадвалли карточка қаторлар бўйича
# бир нечта карточкага бўлинади (давоми — ўз сарлавҳаси ва жадвал боши билан). Chromium кейин ҳар блокни ўзи жойлайди.
PAGE_JS = """(PH) => {
  const wrap = document.querySelector('.wrap'); if (!wrap) return {};
  const GAP = 12, TOP = 14, SAFE = 10, MINFIRST = 150, rep = {split: 0, pages: 1};
  const H = el => el.getBoundingClientRect().height;
  const atomic = el => { const big = H(el) > PH - SAFE; el.style.breakInside = big ? 'auto' : 'avoid'; el.style.pageBreakInside = big ? 'auto' : 'avoid'; };   // бетдан узун блок — бўлинишига рухсат (бўш бет қолмасин)
  [...wrap.children].forEach(atomic); wrap.querySelectorAll('.card').forEach(atomic);
  let y = TOP;
  const place = h => { if (h > PH - SAFE) { const yy = (y > 0 ? y + GAP : 0) + h; rep.pages += Math.floor(yy / PH); y = yy % PH; return; } if (y > 0 && y + GAP + h > PH - SAFE) { y = h; rep.pages++; } else y = (y > 0 ? y + GAP : 0) + h; };
  const splitCard = (card, rem) => {
    const tbl = card.querySelector('table.t'); if (!tbl || tbl.closest('.card') !== card) return false;
    const tb = tbl.tBodies[0]; if (!tb) return false;
    const rows = [...tb.rows]; if (rows.length < 4) return false;
    const headH = H(card) - H(tb) + 2;                       // сарлавҳа + изоҳ + thead + ҳошиялар
    const rh = rows.map(r => H(r));
    let fit0 = 0, acc = 0; for (const h of rh) { if (acc + h > rem - headH) break; acc += h; fit0++; }
    if (fit0 < 4) rem = PH - SAFE;                          // бетнинг пастида 1–3 қатор қолиб кетмасин — карточка янги бетдан
    const chunks = []; let cur = [], used = 0, cap = (rem >= MINFIRST ? rem : PH - SAFE) - headH;
    rows.forEach((r, i) => {
      if (cur.length && used + rh[i] > cap) { chunks.push(cur); cur = []; used = 0; cap = PH - SAFE - headH; }
      cur.push(i); used += rh[i];
    });
    if (cur.length) chunks.push(cur);
    if (chunks.length < 2) return false;
    const last = chunks[chunks.length - 1], prev = chunks[chunks.length - 2];   // охирги бўлак 1–2 қатор бўлиб қолмасин («Жами» ёлғиз қолмасин)
    while (last.length < 3 && prev.length > 5) last.unshift(prev.pop());
    let after = card;
    chunks.slice(1).forEach(idx => {
      const c = card.cloneNode(true); const h2 = c.querySelector('h2'); if (h2) h2.textContent = h2.textContent + ' (давоми)';
      const sub = c.querySelector(':scope > .sub'); if (sub) sub.remove();
      const t2 = c.querySelector('table.t'); const b2 = t2.tBodies[0]; b2.innerHTML = '';
      idx.forEach(i => b2.appendChild(rows[i].cloneNode(true)));
      after.insertAdjacentElement('afterend', c); atomic(c); after = c;
    });
    [...tb.rows].forEach((r, i) => { if (!chunks[0].includes(i)) r.remove(); });
    rep.split++;
    return true;
  };
  const blocks = [...wrap.children];
  for (let i = 0; i < blocks.length; i++) {
    const el = blocks[i];
    if (el.tagName === 'STYLE' || el.tagName === 'SCRIPT') continue;
    if (el.classList.contains('pg')) { y = 0; rep.pages++; continue; }
    let h = H(el);
    const rem = PH - SAFE - (y > 0 ? y + GAP : 0);
    if (h > rem && el.classList.contains('card') && splitCard(el, rem)) {
      place(H(el));                                           // биринчи бўлак
      let n = el.nextElementSibling;
      while (n && n !== blocks[i + 1]) { place(H(n)); n = n.nextElementSibling; }
      continue;
    }
    place(h);
  }
  return rep;
}"""


def pdf_from_html(htm, out_pdf, html_path=None, portrait=True):
    """Playwright билан PDF; muvaffaqiyatda йўлни қайтаради."""
    import pathlib
    hp = html_path or (os.path.splitext(out_pdf)[0] + '.html')
    open(hp, 'w', encoding='utf-8').write(htm)
    from playwright.sync_api import sync_playwright
    # A4, 9 мм ҳошия: контент эни 192 мм (китоб) / 279 мм (альбом) = 726 / 1055 px (96 dpi).
    # Саҳифани айнан шу энда жойлаштирамиз — экрандаги ва PDF даги ўлчамлар бир хил бўлади.
    vw = 726 if portrait else 1055
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True); pg = br.new_page(viewport={'width': vw, 'height': 1100})
        pg.goto(pathlib.Path(hp).resolve().as_uri(), wait_until='load', timeout=60000); pg.wait_for_timeout(500)
        pg.emulate_media(media='print')
        try: rep = pg.evaluate(FIT_JS)   # сиғмаган жадвалларни автоматик кичрайтириш
        except Exception as e: rep = {'error': repr(e)}
        try: rep['page'] = pg.evaluate(PAGE_JS, 1055 if portrait else 726)   # блоклар бўлинмасин, узун жадваллар саҳифа-саҳифа
        except Exception as e: rep['page_error'] = repr(e)
        pg.pdf(path=out_pdf, format='A4', landscape=not portrait, print_background=True, prefer_css_page_size=True,
               margin=dict(top='9mm', bottom='9mm', left='9mm', right='9mm'))
        br.close()
    try:
        fj = os.path.splitext(out_pdf)[0] + '.fit.json'
        if rep and (rep.get('shrunk') or rep.get('overflow') or rep.get('error') or rep.get('page_error') or (rep.get('page') or {}).get('split')): open(fj, 'w', encoding='utf-8').write(json.dumps(rep, ensure_ascii=False))
        elif os.path.exists(fj): os.remove(fj)   # эски ҳисобот қолиб кетмасин
    except Exception: pass
    if not os.path.exists(out_pdf) or os.path.getsize(out_pdf) < 1000: raise RuntimeError('PDF файли яратилмади')
    return out_pdf


# ---- оддий SVG чизмалар
def donut(items, size=180, hole=0.62, center_label='', center_sub=''):
    """items: [(label, value, color)] — ҳалқа диаграмма (брендлар улуши каби)."""
    import math
    tot = sum(v for _, v, _ in items) or 1; r = size / 2; R = r - 4; ri = R * hole
    s = f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}">'; a0 = -math.pi / 2
    for lab, v, col in items:
        a1 = a0 + 2 * math.pi * v / tot
        if v <= 0: continue
        x0, y0 = r + R * math.cos(a0), r + R * math.sin(a0); x1, y1 = r + R * math.cos(a1), r + R * math.sin(a1)
        xi0, yi0 = r + ri * math.cos(a0), r + ri * math.sin(a0); xi1, yi1 = r + ri * math.cos(a1), r + ri * math.sin(a1)
        big = 1 if a1 - a0 > math.pi else 0
        s += f'<path d="M{x0:.1f},{y0:.1f} A{R},{R} 0 {big} 1 {x1:.1f},{y1:.1f} L{xi1:.1f},{yi1:.1f} A{ri},{ri} 0 {big} 0 {xi0:.1f},{yi0:.1f} Z" fill="{col}" stroke="#fff" stroke-width="1.5"/>'
        a0 = a1
    s += f'<text x="{r}" y="{r-2}" text-anchor="middle" font-size="18" font-weight="700" fill="#2b2e3a">{E(center_label)}</text><text x="{r}" y="{r+14}" text-anchor="middle" font-size="10.5">{E(center_sub)}</text></svg>'
    return s


def hbars(items, fmt=lambda v: f'{v:,.0f}'.replace(',', ' '), lw=130, rw=86, color='var(--blue)'):
    """items: [(label, value[, color])] — горизонтал чизиқлар (CSS .hb)."""
    mx = max([it[1] for it in items] + [1]); out = '<div class="rows">'
    for it in items:
        lab, v = it[0], it[1]; col = it[2] if len(it) > 2 else color
        out += f'<div class="hb" style="--lw:{lw}px;--rw:{rw}px"><div class="l" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{E(lab)}</div><div class="bar"><span style="width:{v/mx*100:.1f}%;background:{col}"></span></div><div class="r">{fmt(v)}</div></div>'
    return out + '</div>'


def vbars(groups, W=560, H=170, fmt=lambda v: f'{v:,.0f}'.replace(',', ' '), gap=14):
    """groups: [(label, [(series_label, value, color)])] — вертикал устунлар, режа/факт учун."""
    mx = max([v for _, ser in groups for _, v, _ in ser] + [1]) * 1.18; n = len(groups); gw = W / n
    s = f'<svg viewBox="0 0 {W} {H+34}" width="{W}" height="{H+34}">'
    for gy in range(4):
        y = H - H * gy / 3; s += f'<line x1="0" x2="{W}" y1="{y:.1f}" y2="{y:.1f}" stroke="#eef0f6"/>'
    for i, (lab, ser) in enumerate(groups):
        k = len(ser); bw = min(40, (gw - gap) / k); x0 = i * gw + (gw - bw * k) / 2
        for j, (sl, v, c) in enumerate(ser):
            h = H * v / mx; x = x0 + j * bw
            s += f'<rect x="{x+1:.1f}" y="{H-h:.1f}" width="{bw-2:.1f}" height="{max(h,1):.1f}" rx="4" fill="{c}"/>'
            s += f'<text x="{x+bw/2:.1f}" y="{H-h-4:.1f}" text-anchor="middle" font-size="10" font-weight="600" fill="#2b2e3a">{fmt(v)}</text>'
        s += f'<text x="{i*gw+gw/2:.1f}" y="{H+14}" text-anchor="middle" font-size="10.5" fill="#5c6070" font-weight="600">{E(lab)}</text>'
    return s + f'<line x1="0" x2="{W}" y1="{H}" y2="{H}" stroke="#d9dde8"/></svg>'


def lines(labels, series, W=560, H=190, fmt=lambda v: f'{v:,.0f}'.replace(',', ' '), annotate_last=True):
    """series: [(name, color, values(list, None=йўқ), dash)] — чизиқли график, умумий x лейблар."""
    pl, pr, pt, pb = 46, (48 if annotate_last else 14), 14, 26; n = len(labels)
    vals = [v for _, _, vs, _ in series for v in vs if v is not None]; vmax = max(vals + [1]) * 1.1
    vmin = min(vals + [0]); vmin = vmin * 1.1 if vmin < 0 else 0   # манфий қийматлар (масалан фарқ) ҳам кўринади
    X = lambda j: pl + (W - pl - pr) * j / max(1, n - 1); Y = lambda v: pt + (H - pt - pb) * (1 - (v - vmin) / (vmax - vmin))
    s = f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
    for t in range(5):
        v = vmin + (vmax - vmin) * t / 4; y = Y(v); s += f'<line x1="{pl}" x2="{W-pr}" y1="{y:.1f}" y2="{y:.1f}" stroke="#eef0f6"/><text x="{pl-5}" y="{y+4:.1f}" font-size="10" text-anchor="end">{fmt(v)}</text>'
    if vmin < 0: s += f'<line x1="{pl}" x2="{W-pr}" y1="{Y(0):.1f}" y2="{Y(0):.1f}" stroke="#b8bcc8" stroke-dasharray="3 3"/><text x="{pl-5}" y="{Y(0)+4:.1f}" font-size="10" text-anchor="end" font-weight="700">0</text>'
    for j, l in enumerate(labels): s += f'<text x="{X(j):.1f}" y="{H-8}" font-size="10" text-anchor="middle">{E(l)}</text>'
    for name, col, vs, dash in series:
        seg = []; segs = []
        for j, v in enumerate(vs):
            if v is None:
                if seg: segs.append(seg); seg = []
            else: seg.append(f'{X(j):.1f},{Y(v):.1f}')
        if seg: segs.append(seg)
        for sg in segs: s += f'<polyline points="{" ".join(sg)}" fill="none" stroke="{col}" stroke-width="{2.2 if dash else 3}" stroke-linecap="round" {"stroke-dasharray=\"7 5\"" if dash else ""}/>'
        if not dash:
            pts = [(j, v) for j, v in enumerate(vs) if v is not None]
            for j, v in pts: s += f'<circle cx="{X(j):.1f}" cy="{Y(v):.1f}" r="4" fill="{col}" stroke="#fff" stroke-width="2"/>'
            if annotate_last and pts:
                j, v = pts[-1]; s += f'<text x="{X(j)+7:.1f}" y="{Y(v)-7:.1f}" font-size="12" font-weight="700" fill="{col}">{fmt(v)}</text>'
    return s + '</svg>'


A4_EXTRA = ('@page{size:A4 landscape;margin:9mm}html,body{background:#f5f6f8!important}.wrap{max-width:none!important;width:auto!important;margin:0!important}'
            '.card,section,.kpis,.c{break-inside:avoid;page-break-inside:avoid}table thead{display:table-header-group}tr{page-break-inside:avoid}')


def a4_from_html_file(html_path, out_pdf, width=1055):
    """Тайёр HTML ҳисоботни (шаблон: брендлар, ойлик ҳисобот ва ҳ.к.) A4 альбом бетларга бўлиб PDF қилади.
    width=1055 — 1:1 (шрифт sagban_style билан бир хил); width=1440 — асл макет сақланади, A4 га масштабланади (1055/1440).
    Бетлаш — FIT_JS + PAGE_JS (блоклар бўлинмайди, узун жадваллар «давоми» билан)."""
    import pathlib
    from playwright.sync_api import sync_playwright
    sc = 1055 / width
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True); pg = br.new_page(viewport={'width': width, 'height': 900})
        pg.goto(pathlib.Path(html_path).resolve().as_uri(), wait_until='load', timeout=60000); pg.wait_for_timeout(1200)
        pg.add_style_tag(content=A4_EXTRA); pg.emulate_media(media='print')
        try: rep = pg.evaluate(FIT_JS)
        except Exception as e: rep = {'error': repr(e)}
        try: rep['page'] = pg.evaluate(PAGE_JS, 726 / sc)
        except Exception as e: rep['page_error'] = repr(e)
        pg.pdf(path=out_pdf, format='A4', landscape=True, print_background=True, scale=sc, prefer_css_page_size=True,
               margin=dict(top='9mm', bottom='9mm', left='9mm', right='9mm'))
        br.close()
    if not os.path.exists(out_pdf) or os.path.getsize(out_pdf) < 1000: raise RuntimeError('PDF файли яратилмади')
    return out_pdf
