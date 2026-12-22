/* Draws every figure from data/results.json and data/grid.json. No libraries. */
{
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const num = (v, d = 0) => (v == null ? '–' : v.toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d }).replace('-', '−'));
const sgn = (v, d = 0) => (v == null ? '–' : (+v.toFixed(d) > 0 ? '+' : '') + num(v, d));
const usd = (v) => (v == null ? '–' : v < 5e4 ? '$0' : `$${num(v / 1e6, 1)}M`);
const day = (s) => (s.length === 7 ? new Date(s + '-15T12:00').toLocaleDateString('en-GB', { month: 'short', year: 'numeric' }) : new Date(s + 'T12:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }));
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const ORDER = [8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 6, 7];
const LABEL = { drought: 'Funded as drought', related: 'Drought-related', none: 'Not mentioned', nothing: 'No allocation', unknown: 'No description', nofeed: 'Not in feed', before: 'Before CERF' };
const chip = (c, t) => `<span class="chip c-${c}">${esc(t ?? LABEL[c])}</span>`;

const tip = $('tip');
const showTip = (e) => {
  const t = e.target.closest?.('[data-tip]');
  tip.style.display = t ? 'block' : 'none';
  if (!t) return;
  tip.textContent = t.dataset.tip;
  tip.style.left = Math.max(8, Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8)) + 'px';
  tip.style.top = (e.clientY + 18 + tip.offsetHeight > innerHeight ? e.clientY - tip.offsetHeight - 12 : e.clientY + 18) + 'px';
};
for (const type of ['pointermove', 'pointerdown']) addEventListener(type, showTip);
const redraw = [], wide = matchMedia('(min-width:861px)');
const chart = (svg, draw) => { redraw.push(new ResizeObserver(() => draw(svg.clientWidth))); redraw.at(-1).observe(svg); };
const table = (id, head, rows) => {
  $(id).innerHTML = `<thead><tr>${head.map((h) => `<th scope="col"${h[1] ? ' class="l"' : ''}>${esc(h[0])}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => `<td data-l="${esc(head[i][0])}"${head[i][1] ? ' class="l"' : ''}>${c}</td>`).join('')}</tr>`).join('')}</tbody>`;
};
const rpClass = (v) => (v == null ? null : v >= 10 ? 'd4' : v >= 5 ? 'd3' : v >= 3 ? 'd2' : 'n0');

Promise.all(['results', 'grid'].map((f) => fetch(`data/${f}.json`).then((r) => { if (!r.ok) throw Error(f); return r.json(); }))).then(([R, G]) => {
  const sources = (keys) => 'Source: ' + keys.split(' ').map((k) => { const s = R.sources[k]; return `${esc(s.name)} (<a href="${esc(s.url)}">data</a>, downloaded ${day(s.date)})`; }).join('; ') + '. Analysis: OCHA Centre for Humanitarian Data.';
  document.querySelectorAll('[data-src]').forEach((e) => { e.innerHTML = sources(e.dataset.src); });
  const place = Object.fromEntries(R.places.map((p) => [p.code, p]));
  const S = Object.fromEntries(R.seasons.map((s) => [s.season, s]));
  const opts = (el, list) => { el.innerHTML = list.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join(''); };

  /* overview */
  const seasonTip = (s) => `${s.season - 1}/${String(s.season).slice(2)}: ${{ drought: 'severe drought', near: 'moderate drought', none: 'no drought' }[s.status]}\nSeverity: 1 in ${num(s.severity, 1)} years\nSPI (rainfall): 1 in ${num(s.rp_rain)} (${sgn(s.rain_pct - 100)}%)\nTemperature: 1 in ${num(s.rp_temp)} (${sgn(s.temp, 1)}°C)\nSoil moisture: 1 in ${num(s.rp_soil)}\nCrops (NDVI and ASI): 1 in ${num(s.rp_crop)}\nWheat yield ${s.wheat == null ? 'not available' : sgn(s.wheat) + '% against trend'}`;
  chart($('hero'), (w) => {
    const h = Math.min(330, w * 0.5 + 70), l = 52, b = 26, t = 20, bw = (w - l) / R.years.length, y = (v) => h - b - (v / 15) * (h - b - t);
    $('hero').setAttribute('height', h);
    $('hero').innerHTML = [5, 10, 15].map((v) => `<line x1="${l}" x2="${w}" y1="${y(v)}" y2="${y(v)}" stroke="var(--${v === 5 ? 'mute' : 'line'})"/><text class="m" x="0" y="${y(v) + 4}">1 in ${v}</text>`).join('') +
      R.seasons.map((s, i) => { const x = l + i * bw, big = s.status === 'drought'; return `<rect x="${x + 1}" y="${y(s.severity)}" width="${bw - 2}" height="${h - b - y(s.severity)}" rx="2" fill="var(--${big ? 'd4' : s.status === 'near' ? 'd2' : 'n0'})"/>${big ? `<text x="${Math.min(x + bw / 2, w - 16)}" y="${y(s.severity) - 6}" text-anchor="middle" font-weight="700">${bw < 12 ? '’' + String(s.season).slice(2) : s.season}</text>` : ''}<rect x="${x}" y="${t}" width="${bw}" height="${h - b - t}" fill="transparent" data-tip="${esc(seasonTip(s))}"/>`; }).join('') +
      [1985, 1995, 2005, 2015, 2025].map((v) => `<text class="m" x="${Math.min(l + (v - R.years[0] + 0.5) * bw, w - 16)}" y="${h - 6}" text-anchor="middle">${v}</text>`).join('');
  });

  /* map */
  const X = (lon, w) => ((lon - 35.55) / 6.9) * w, H = (w) => (w * 5.2) / (6.9 * Math.cos(0.61)), Y = (lat, w) => ((37.4 - lat) / 5.2) * H(w);
  const path = (c, w) => R.shapes[c].rings.map((r) => 'M' + r.map(([a, b]) => X(a, w).toFixed(1) + ' ' + Y(b, w).toFixed(1)).join('L') + 'Z').join('');
  const LAYERS = {
    zones: ['Rainfall zones', 'chirps cod', (i) => ['b4', 'b3', 'b1', 'd1'][G.band[i]], R.bands.map((b, i) => [['b4', 'b3', 'b1', 'd1'][i], b + ' a year'])],
    crop: ['Cropland', 'worldcover cod', (i) => (G.crop[i] >= 60 ? 'd4' : G.crop[i] >= 30 ? 'd3' : G.crop[i] >= 10 ? 'd2' : 'n0'), [['n0', 'Under 10% of land'], ['d2', '10–30%'], ['d3', '30–60%'], ['d4', 'Over 60%']]],
    rng: ['Grass and shrubs', 'worldcover cod', (i) => (G.rng[i] >= 60 ? 'd4' : G.rng[i] >= 30 ? 'd3' : G.rng[i] >= 10 ? 'd2' : 'n0'), [['n0', 'Under 10% of land'], ['d2', '10–30%'], ['d3', '30–60%'], ['d4', 'Over 60%']]],
    pop: ['People', 'worldpop cod', (i) => (G.pop[i] >= 10000 ? 'b4' : G.pop[i] >= 2500 ? 'b3' : G.pop[i] >= 500 ? 'b2' : 'n0'), [['n0', 'Under 500 people per cell of about 25 km²'], ['b2', '500–2,500'], ['b3', '2,500–10,000'], ['b4', 'Over 10,000']]],
  };
  let layer = 'zones', gov = 'SY08';
  const colour = (() => { const p = document.createElement('span'); p.hidden = true; document.body.append(p); return (v) => { p.style.color = `var(--${v})`; return getComputedStyle(p).color; }; })();
  const mapSvg = document.querySelector('#map svg'), canvas = document.querySelector('#map canvas');
  const drawSeason = (w = $('season').clientWidth) => {
    if (!w) return;
    const m = R.calendar[gov], d = R.calendar_dry[gov], h = wide.matches ? Math.max(200, Math.round($('map').getBoundingClientRect().bottom - $('mapkey').getBoundingClientRect().top - $('facts').getBoundingClientRect().height)) : 220, top = Math.max(60, ...m), bw = w / 12, y = (v) => h - 24 - (v / top) * (h - 76);
    $('season').setAttribute('height', h);
    $('season').innerHTML = '<text x="0" y="24" font-weight="700">Average rainfall by month, mm</text>' + ORDER.map((k, i) => `<rect x="${i * bw + 2}" width="${bw - 4}" y="${y(m[k])}" height="${h - 24 - y(m[k])}" rx="2" fill="var(--b3)"/>${m[k] >= 5 ? `<line x1="${i * bw + 2}" x2="${(i + 1) * bw - 2}" y1="${y(d[k])}" y2="${y(d[k])}" stroke="var(--ink)" stroke-width="2"/>` : ''}<text x="${(i + 0.5) * bw}" y="${y(m[k]) - 5}" text-anchor="middle">${num(m[k])}</text><text class="m" x="${(i + 0.5) * bw}" y="${h - 6}" text-anchor="middle">${bw < 30 ? MONTHS[k][0] : MONTHS[k]}</text><rect x="${i * bw}" y="0" width="${bw}" height="${h}" fill="transparent" data-tip="${MONTHS[k]}: ${num(m[k])} mm on average, below ${num(d[k])} mm in one year in five"/>`).join('');
  };
  const drawMap = (w = mapSvg.clientWidth) => {
    if (!w) return;
    const h = H(w), px = devicePixelRatio || 1; mapSvg.setAttribute('height', h); canvas.width = w * px; canvas.height = h * px;
    const g = canvas.getContext('2d'), fill = LAYERS[layer][2], cache = {}; g.scale(px, px);
    G.i.forEach((c, i) => { const k = fill(i); g.fillStyle = cache[k] ??= colour(k); const lon = G.w + (c % G.nx) * G.step, lat = G.n - Math.floor(c / G.nx) * G.step; g.fillRect(X(lon, w), Y(lat, w), X(lon + G.step, w) - X(lon, w) + 0.6, Y(lat - G.step, w) - Y(lat, w) + 0.6); });
    mapSvg.innerHTML = R.codes.map((c) => `<path class="gov${c === gov ? ' on' : ''}" d="${path(c, w)}" data-g="${c}" data-tip="${esc(place[c].name)}: ${num(place[c].rain_mm)} mm of rain a year"/>`).join('') + (w > 430 ? R.codes.filter((c) => !['SY01', 'SY14', 'SY10', 'SY06'].includes(c)).map((c) => `<text class="halo" text-anchor="middle" x="${X(R.shapes[c].label[0], w)}" y="${Y(R.shapes[c].label[1], w)}">${esc(place[c].name)}</text>`).join('') : '');
    $('mapkey').innerHTML = LAYERS[layer][3].map(([c, t]) => `<span><i style="background:var(--${c})"></i>${esc(t)}</span>`).join('');
    $('mapsrc').innerHTML = sources(LAYERS[layer][1]);
    drawSeason();
  };
  chart(mapSvg, drawMap);
  new MutationObserver(() => drawMap()).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => drawMap());
  $('layers').innerHTML = Object.entries(LAYERS).map(([k, v]) => `<button data-k="${k}" aria-pressed="${k === layer}">${v[0]}</button>`).join('');
  $('layers').onclick = (e) => { const k = e.target.dataset.k; if (!k) return; layer = k; $('layers').querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.k === k)); drawMap(); };
  const byRain = [...R.places].sort((a, b) => b.rain_mm - a.rain_mm);
  opts($('gov'), [...R.places].sort((a, b) => a.name.localeCompare(b.name)).map((p) => [p.code, p.name]));
  const total = R.places.reduce((a, p) => ({ crop: a.crop + p.crop_km2, pop: a.pop + p.pop }), { crop: 0, pop: 0 });
  const WHEAT = { 'Al-Hassake': 'SY08', Aleppo: 'SY02', 'Ar Raqqah': 'SY11', 'As-Suwayda': 'SY13', 'Dayr az Zawr': 'SY09', Hama: 'SY05', Homs: 'SY04', Idleb: 'SY07', Latakia: 'SY06', Quneitra: 'SY14', 'Rural Damascus': 'SY03', Tartous: 'SY10' };
  chart($('season'), drawSeason);
  const setGov = (c) => {
    gov = c; $('gov').value = c; const p = place[c], sev = R.severity_adm[c], hits = R.years.filter((_, i) => sev[i] >= 5);
    const a = R.wheat_area.find((r) => WHEAT[r.admin_1] === c), rf = a?.['Rainfed (PS)'] ?? 0, ir = a?.irrigated ?? 0;
    $('facts').innerHTML = `<dl><dt>Rainfall</dt><dd>${num(p.rain_mm)} mm a year</dd><dt>Cropland</dt><dd>${num(p.crop_km2)} km², ${num((100 * p.crop_km2) / total.crop, p.crop_km2 / total.crop < 0.01 ? 1 : 0)}% of Syria’s total</dd><dt>People, 2020</dt><dd>${num(p.pop / 1e6, 1)} million</dd>${a ? `<dt>Irrigated wheat, 2013</dt><dd>${num((100 * ir) / (ir + rf))}% of wheat area</dd>` : ''}<dt>Severe droughts</dt><dd>${hits.length ? hits.join(', ') : 'none'}${p.crop_km2 < 100 ? ' (very little cropland, so not reliable)' : ''}</dd></dl>`;
    $('factsrc').innerHTML = sources('worldcover worldpop' + (a ? ' fews' : '') + ' rain power asi ndvi');
    drawMap();
  };
  $('gov').onchange = (e) => setGov(e.target.value);
  mapSvg.onclick = (e) => { if (e.target.dataset.g) setGov(e.target.dataset.g); };
  setGov(gov);

  $('cal').innerHTML = `<thead><tr><th scope="col">Governorate</th>${ORDER.map((k) => `<th scope="col">${MONTHS[k]}</th>`).join('')}<th scope="col">Year</th></tr></thead><tbody>${byRain.map((p) => { const m = R.calendar[p.code]; return `<tr><td>${esc(p.name)}</td>${ORDER.map((k) => { const c = m[k] >= 100 ? 'b4' : m[k] >= 50 ? 'b3' : m[k] >= 25 ? 'b2' : m[k] >= 10 ? 'b1' : 'n0'; return `<td style="background:var(--${c});color:var(--${c === 'b4' || c === 'b3' ? 'on' : 'ink'})">${num(m[k])}</td>`; }).join('')}<td><strong>${num(m.reduce((a, b) => a + b))}</strong></td></tr>`; }).join('')}</tbody>`;


  /* droughts */
  const list = (a) => (a.length > 1 ? a.slice(0, -1).join(', ') + ' and ' + a.at(-1) : a.join(''));
  const S0 = R.droughts, at = (y) => S[y];
  $('found').innerHTML = `<strong>${{ 5: 'Five', 6: 'Six', 7: 'Seven' }[S0.length] ?? S0.length} of ${R.years.length} seasons can be categorised as severe droughts: ${list(S0)}.</strong> The worst were ${list([...S0].sort((a, b) => at(b).severity - at(a).severity).slice(0, 3).sort())}. Rain alone would miss some of them: in 2018 rainfall was ${num(at(2018).rain_pct)}% of average, but it was the second-hottest season and wheat yields were ${num(-at(2018).wheat)}% below trend.`;
  const IND = { rain: ['SPI (rainfall)', 'rain'], temp: ['Temperature', 'power'], balance: ['SPEI (rain and heat)', 'rain power'], soil: ['Soil moisture', 'power'], ndvi: ['NDVI (crop greenness)', 'ndvi'], asi: ['ASI (crop stress)', 'asi'], all: ['Severity (average)', 'rain power asi ndvi'] };
  const rpOf = (k, s) => (k === 'all' ? s.severity : s['rp_' + k]);
  opts($('hsel'), [['nat', 'Syria, all indicators'], ...Object.entries(IND).map(([k, v]) => [k, 'By governorate: ' + v[0]])]);
  $('rpkey').innerHTML = [['n0', 'Not unusual'], ['d2', 'Worst 1 in 3 years'], ['d3', 'Worst 1 in 5'], ['d4', 'Worst 1 in 10']].map(([c, t]) => `<span><i style="background:var(--${c})"></i>${t}</span>`).join('') + '<span>Blank: no data</span>';
  const drawHeat = (w = $('heat').clientWidth) => {
    if (!w) return;
    const k = $('hsel').value, nat = k === 'nat', rows = nat ? Object.entries(IND).map(([i, v]) => [v[0], R.seasons.map((s) => rpOf(i, s))]) : byRain.map((p) => [p.name, (k === 'all' ? R.severity_adm : R.rp_adm[k])[p.code] ?? []]);
    const l = nat ? 190 : 112, rh = 28, last = (j) => nat && j === rows.length - 1, bw = (w - l) / R.years.length, h = rows.length * rh + 24; $('heat').setAttribute('height', h);
    $('heat').innerHTML = rows.map(([n, v], j) => `<text x="0" y="${j * rh + 18}"${last(j) ? ' font-weight="700"' : ''}>${esc(n)}</text>` + R.years.map((yr, i) => { const c = rpClass(v[i]); return c ? `<rect x="${l + i * bw + 1}" y="${j * rh + 1}" width="${bw - 2}" height="${rh - 2}" rx="2" fill="var(--${c})" data-tip="${esc(`${n}, ${yr - 1}/${String(yr).slice(2)}\nReturn period ${num(v[i], 1)} years`)}"/>` : ''; }).join('')).join('') + R.years.filter((v) => v % 5 === 0 || S[v].status === 'drought').filter((v) => ![1990, 2015].includes(v)).map((v) => `<text class="${S[v].status === 'drought' ? '' : 'm'}" ${S[v].status === 'drought' ? 'font-weight="700"' : ''} x="${l + (v - R.years[0] + 0.5) * bw}" y="${h - 4}" text-anchor="middle">’${String(v).slice(2)}</text>`).join('');
    $('heatsrc').innerHTML = sources(nat ? 'rain power asi ndvi worldcover' : IND[k][1]) + ' Return periods over 1984–2025. Bold years are severe droughts.';
  };
  $('hsel').onchange = () => drawHeat(); chart($('heat'), drawHeat);
  const listed = R.seasons.filter((s) => s.status !== 'none');
  const rank = (key) => {
    const v = [...listed].sort((a, b) => (key === 'severity' ? b.severity - a.severity : (a.wheat ?? 999) - (b.wheat ?? 999)));
    table('rank', [['Season', 1], ['Result', 1], ['Severity'], ['Rainfall vs average'], ['Temperature vs average'], ['Cropland stressed'], ['Wheat yield vs trend'], ['Cropland in severe drought']], v.map((s) => [`<strong>${s.season}</strong>`, s.status === 'drought' ? 'Severe drought' : 'Moderate drought', '1 in ' + num(s.severity, 1), sgn(s.rain_pct - 100) + '%', sgn(s.temp, 1) + '°C', num(s.asi) + '%', s.wheat == null ? 'no data' : sgn(s.wheat) + '%', num(100 * s.area) + '%']));
    $('bysev').setAttribute('aria-pressed', key === 'severity'); $('bywheat').setAttribute('aria-pressed', key !== 'severity');
  };
  $('bysev').onclick = () => rank('severity'); $('bywheat').onclick = () => rank('wheat'); rank('severity');

  /* El Nino */
  const PC = { 'El Niño': 'd3', 'La Niña': 'b3', Neutral: 'mute' };
  chart($('scat'), (w) => {
    const h = Math.min(480, w * 0.78 + 90), l = 44, b = 68, t = 34, x = (v) => l + ((v + 2.1) / 5) * (w - l - 6), y = (v) => h - b - ((v - 55) / 110) * (h - b - t); $('scat').setAttribute('height', h);
    const now = R.enso.latest.SON, tag = { 1999: [-26, 4], 2018: [24, 4], 1989: [-4, -13], 2008: [10, 22], 2016: [0, 18], 2025: [0, 18], 2014: [0, 18], 1988: [-24, 4], 2019: [28, 4] };
    $('scat').innerHTML = `<text x="0" y="14" font-weight="700">Season rainfall, % of average</text><text x="${(l + w) / 2}" y="${h - 24}" text-anchor="middle" font-weight="700">Pacific sea temperature, difference from normal</text><text class="m" x="${l}" y="${h - 5}">← Cooler (La Niña)</text><text class="m" x="${w}" y="${h - 5}" text-anchor="end">Warmer (El Niño) →</text>` + [60, 80, 100, 120, 140, 160].map((v) => `<line x1="${l}" x2="${w}" y1="${y(v)}" y2="${y(v)}" stroke="var(--${v === 100 ? 'mute' : 'line'})"/><text class="m" x="0" y="${y(v) + 4}">${v}%</text>`).join('') + [-2, -1, 0, 1, 2].map((v) => `<text class="m" x="${x(v)}" y="${h - b + 18}" text-anchor="middle">${sgn(v)}°C</text>`).join('') +
      `<line x1="${x(now)}" x2="${x(now)}" y1="${t}" y2="${h - b}" stroke="var(--red)" stroke-width="2" stroke-dasharray="5 4"/><text x="${x(now) - 6}" y="${t + 10}" text-anchor="end">Sep–Nov 2026: ${sgn(now, 1)}°C</text>` +
      R.enso.years.map((e) => `<circle cx="${x(e.oni)}" cy="${y(e.rain_pct)}" r="${e.status === 'drought' ? 7 : 5}" fill="var(--${PC[e.phase]})" stroke="var(--${e.status === 'drought' ? 'ink' : 'bg'})" stroke-width="2" data-tip="${e.season - 1}/${String(e.season).slice(2)}: ${e.phase}, ${sgn(e.oni, 1)}°C\nRain ${num(e.rain_pct)}% of average${e.status === 'drought' ? '\nSevere drought' : ''}"/>${tag[e.season] ? `<text class="halo" x="${x(e.oni) + tag[e.season][0]}" y="${y(e.rain_pct) + tag[e.season][1]}" text-anchor="middle">${e.season}</text>` : ''}`).join('');
  });
  table('phase', [['Season', 1], ['Seasons'], ['Average rain'], ['Dry seasons'], ['Severe droughts since 1984']], ['La Niña', 'Neutral', 'El Niño'].map((p) => { const r = R.enso.phase.find((q) => q.phase === p); return [p, r.n, num(r.rain_pct) + '%', `${r.dry_third} of ${r.n}`, `${r.droughts} of ${r.n_ranked}`]; }));

  /* funding */
  const PLAN = { drought: 'Drought appeal', related: 'Water crisis plan' };
  const cell = (f, fund) => { const v = f[fund]; return chip(v.cls) + (v.n ? `<br><span class="src">${v.n} allocation${v.n > 1 ? 's' : ''}, ${usd(v.usd)} in all</span>` : ''); };
  const order = listed.filter((s) => s.season >= 2006).sort((a, b) => (a.status === b.status ? b.severity - a.severity : a.status === 'drought' ? -1 : 1));
  table('miss', [['Season', 1], ['Result', 1], ['Wheat yield'], ['CERF', 1], ['Pooled funds', 1], ['UN appeal or plan', 1]], order.map((s) => [`<strong>${s.season}</strong>`, s.status === 'drought' ? 'Severe drought' : 'Moderate drought', s.wheat == null ? 'no data' : sgn(s.wheat) + '%', cell(s.funding, 'CERF'), cell(s.funding, 'Pooled fund'), s.funding.appeal.map((a) => `<a href="${esc(a.url)}" target="_blank" rel="noopener">${PLAN[a.cls]}</a><br><span class="src">${usd(a.usd)} requested</span>`).join('<br>') || 'None found']));
  const AH = [['Date', 1], ['Allocation or appeal', 1], ['Amount'], ['Class', 1], ['Evidence', 1]], row = (f) => [day(f.date), f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.title)}</a>` : esc(f.title), usd(f.usd) + (f.fund === 'UN appeal' ? ' requested' : ''), f.fund === 'UN appeal' ? chip(f.cls, PLAN[f.cls]) : chip(f.cls), esc(f.why || 'No drought wording found.')];
  const MARK = { drought: ['b4', 'Labelled drought'], related: ['b3', 'Drought-related, inside a wider allocation or plan'], none: ['mute', 'No drought wording'], unknown: ['', 'No description in the data feed'] };
  const dot = (c) => (MARK[c][0] ? `fill="var(--${MARK[c][0]})" stroke="var(--bg)" stroke-width="1"` : 'fill="var(--bg)" stroke="var(--mute)" stroke-width="1.5"');
  $('timekey').innerHTML = [['d4', 'Severe drought season'], ['d2', 'Moderate drought season']].map(([c, t]) => `<span><i style="background:var(--${c})"></i>${t}</span>`).join('') + Object.keys(MARK).map((c) => `<span><svg width="14" height="14" style="display:inline-block;width:14px;vertical-align:-2px;margin-right:5px"><circle cx="7" cy="7" r="5.5" ${dot(c)}/></svg>${MARK[c][1]}</span>`).join('');
  chart($('timeline'), (w) => {
    const narrow = w < 640, rad = narrow ? 4 : 6, l = narrow ? 0 : 96, t0 = +new Date('2006-01-01'), t1 = +new Date('2027-01-01');
    const x = (d) => l + ((+new Date(d) - t0) / (t1 - t0)) * (w - l), step = rad * 2 + 1;
    let top = 48; const parts = [];
    for (const [fund, name] of [['CERF', 'CERF'], ['Pooled fund', 'Pooled funds'], ['UN appeal', 'UN appeals']]) {
      const placed = [];
      for (const f of R.funding.filter((r) => r.fund === fund)) { const px = Math.min(x(f.date), w - rad); let k = 0; while (placed.some((q) => q.k === k && Math.abs(q.px - px) < step)) k++; placed.push({ f, px, k }); }
      const rows = Math.max(...placed.map((q) => q.k)) + 1, head = narrow ? 20 : 0, hgt = head + rows * step + 18, base = top + hgt - 9;
      parts.push(`<line x1="0" x2="${w}" y1="${top}" y2="${top}" stroke="var(--line)"/><text x="0" y="${narrow ? top + 16 : base - rad + 5}" font-weight="700"${narrow ? ' class="halo"' : ''}>${name}</text>` + placed.map(({ f, px, k }) => { const c = `<circle cx="${px.toFixed(1)}" cy="${base - rad - k * step}" r="${rad}" ${dot(f.cls)} data-tip="${esc(`${f.title}\n${day(f.date)}, ${usd(f.usd)}${f.fund === 'UN appeal' ? ' requested' : ''}\n${f.fund === 'UN appeal' ? PLAN[f.cls] : MARK[f.cls][1]}${f.url && !narrow ? '\nSelect to open' : ''}`)}"/>`; return f.url && !narrow ? `<a href="${esc(f.url)}" target="_blank" rel="noopener" aria-label="${esc(f.title)}, ${day(f.date)}">${c}</a>` : c; }).join(''));
      top += hgt;
    }
    const seasons = R.seasons.filter((s) => s.season >= 2006 && s.status !== 'none').map((s) => { const a = Math.max(l, x(`${s.season - 1}-11-01`)), b = x(`${s.season}-04-30`), big = s.status === 'drought', m = (a + b) / 2; return (big ? `<rect x="${a}" y="24" width="${b - a}" height="${top - 24}" fill="var(--d2)" opacity=".28"/>` : '') + `<rect x="${a}" y="24" width="${b - a}" height="14" rx="2" fill="var(--${big ? 'd4' : 'd2'})" data-tip="${esc(seasonTip(s))}"/>` + (big || !narrow ? `<text x="${Math.min(m, w - 14)}" y="16" text-anchor="middle"${big ? ' font-weight="700"' : ' class="m"'}>${narrow ? '’' + String(s.season).slice(2) : s.season}</text>` : ''); }).join('');
    const years = (narrow ? [2006, 2010, 2014, 2018, 2022, 2026] : [2006, 2008, 2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024, 2026]).map((v) => `<text class="m" x="${Math.max(l + 14, x(`${v}-01-01`))}" y="${top + 18}" text-anchor="middle">${v}</text>`).join('');
    $('timeline').setAttribute('height', top + 24);
    $('timeline').innerHTML = (narrow ? '' : '<text x="0" y="36" font-weight="700">Dry seasons</text>') + seasons + parts.join('') + `<line x1="0" x2="${w}" y1="${top}" y2="${top}" stroke="var(--line)"/>` + years;
  });
  table('named', AH, R.funding.filter((f) => ['drought', 'related'].includes(f.cls)).map(row));
  $('allsum').textContent = `All ${R.funding.length} Syria allocations, drought appeals and plans reviewed`;
  table('all', AH, R.funding.map(row));

  /* early warning */
  opts($('fsel'), [['SY', 'Syria'], ...R.codes.map((c) => [c, place[c].name]).sort((a, b) => a[1].localeCompare(b[1]))]);
  const PER = { OND: 'Oct–Dec', NDJ: 'Nov–Jan', DJF: 'Dec–Feb', JFM: 'Jan–Mar', FMA: 'Feb–Apr', MAM: 'Mar–May' };
  const drawSkill = () => {
    const c = $('fsel').value, m = c === 'SY' ? R.seas5.national : R.seas5.adm[c].map((r) => r.map((v) => v / 100));
    $('skill').innerHTML = `<thead><tr><th scope="col">Lead</th>${R.seas5.periods.map((p) => `<th scope="col">${PER[p]}</th>`).join('')}</tr></thead><tbody>${m.map((r, i) => `<tr><td>${i ? `${i} month${i > 1 ? 's' : ''}` : 'Same month'}</td>${r.map((v) => { const k = v >= 0.5 ? 'b4' : v >= 0.3 ? 'b3' : v >= 0.15 ? 'b1' : 'n0'; return `<td style="background:var(--${k});color:var(--${k === 'b4' || k === 'b3' ? 'on' : 'ink'});padding:10px 4px">${num(v, 2)}</td>`; }).join('')}</tr>`).join('')}</tbody>`;
  };
  $('fsel').onchange = drawSkill; drawSkill();

  const WHY = { 'crop stress only': 'with ASI as the only crop measure', 'greenness only': 'with NDVI as the only crop measure', 'trends removed': 'with long-term trends removed' };
  const runs = [...Object.values(R.sensitivity), R.crosscheck.droughts], firm = R.droughts.filter((y) => runs.every((v) => v.includes(y)));
  $('sens').innerHTML = `<strong>${list(firm)} are the firmest severe droughts.</strong> They stay on the list whichever factor is left out, with long-term trends removed, with ASI or NDVI used alone, and with a second rainfall record (ERA5). ${R.droughts.filter((y) => !firm.includes(y)).map((y) => `${y} drops out ${list(Object.keys(R.sensitivity).filter((k) => !R.sensitivity[k].includes(y)).map((k) => WHY[k] ?? k))}`).join('. ')}.`;
  table('sources', [['Dataset', 1], ['Downloaded', 1], ['From', 1]], Object.values(R.sources).map((s) => [esc(s.name), day(s.date), `<a href="${esc(s.url)}">${esc(new URL(s.url).hostname)}</a>`]));
}).catch((e) => { console.error(e); document.querySelector('main').insertAdjacentHTML('afterbegin', '<p class="wrap" style="padding-block:24px">The data for this page could not be loaded. Reload to try again.</p>'); });

/* menu: mark the section being read */
const links = [...document.querySelectorAll('nav a')], bar = document.querySelector('nav .wrap');
let current;
const spy = () => {
  const end = scrollY > 0 && innerHeight + scrollY >= document.documentElement.scrollHeight - 4;
  const now = end ? links.at(-1) : links.findLast((a) => document.querySelector(a.hash).getBoundingClientRect().top <= Math.max(90, innerHeight * 0.3));
  if (now === current) return;
  current?.removeAttribute('aria-current'); current = now;
  if (now) { now.setAttribute('aria-current', 'true'); bar.scrollTo({ left: now.offsetLeft - bar.offsetLeft - (bar.clientWidth - now.offsetWidth) / 2, behavior: 'smooth' }); }
};
for (const type of ['scroll', 'resize']) addEventListener(type, spy, { passive: true });
new ResizeObserver(spy).observe(document.body);
spy();
}
