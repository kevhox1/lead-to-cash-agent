{
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const usd0 = n => (n < 0 ? '-$' : '$') + Math.round(Math.abs(n)).toLocaleString('en-US');
const usd2 = n => '$' + (+n).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const usdM = n => n >= 1e6 ? '$' + (n / 1e6).toFixed(2) + 'M' : '$' + Math.round(n / 1e3) + 'k';
const pct = (a, b) => b ? (a / b * 100).toFixed(1) + '%' : '';
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const dt = s => { if (!s) return ''; const [y, m, d] = s.split('-').map(Number); return `${MON[m - 1]} ${d}, ${y}`; };
const ymNum = s => { const [y, m] = s.split('-').map(Number); return y * 12 + m - 1; };
const monthsText = arr => {
  if (!arr || !arr.length) return '';
  const ns = [...new Set(arr.map(ymNum))].sort((a, b) => a - b);
  const runs = []; let a = ns[0], p = ns[0];
  for (const n of ns.slice(1)) { if (n === p + 1) { p = n; continue; } runs.push([a, p]); a = p = n; }
  runs.push([a, p]);
  const lab = n => MON[n % 12], yr = n => Math.floor(n / 12);
  return runs.map(([s, e]) => s === e ? `${lab(s)} ${yr(s)}` : yr(s) === yr(e) ? `${lab(s)}–${lab(e)} ${yr(e)}` : `${lab(s)} ${yr(s)}–${lab(e)} ${yr(e)}`).join(', ');
};
const folderName = f => (f || '').replace(/^\d+_/, '').replace(/_/g, ' ');
const fileName = f => (f || '').split('/').pop().replace(/\.pdf$/, '').replace(/_/g, ' ');
const LABEL = {
  ramp_step_not_billed: 'Ramp price step never billed', renewal_increase_not_billed: 'Renewal increase never billed',
  addon_never_invoiced: 'Add-on never invoiced', setup_fee_never_invoiced: 'Setup fee never invoiced',
  discount_past_end: 'Discount kept after its end date', quantity_below_contract: 'Billed fewer users than contracted',
  price_below_contract: 'Billed below the contract price', billed_above_contract: 'Billed above the contract price',
  contract_never_billed: 'Signed contract never billed', short_payment: 'Short payment never followed up',
  deposit_never_applied: 'Deposit received but never applied', invoice_unpaid: 'Invoice unpaid past due',
  crm_arr_above_contract: 'CRM ARR above what contracts support', crm_arr_below_contract: 'CRM ARR below what contracts support',
  crm_counts_churned_customer: 'CRM counts a customer that did not renew'
};
const BUCKET = {revenue: 'Revenue', cash: 'Cash', arr: 'ARR'};
const VIEWS = ['overview', 'findings', 'customers', 'review', 'questions', 'method'];
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} }
};
const cache = {};
const S = {set: null, D: null, index: null, sel: null, bucket: 'all', q: '', cust: null};

const statusOf = id => store.get('l2c-status-' + S.set, {})[id] || 'draft';
const setStatus = (id, v) => { const m = store.get('l2c-status-' + S.set, {}); if (v === 'draft') delete m[id]; else m[id] = v; store.set('l2c-status-' + S.set, m); };
const decisionOf = id => store.get('l2c-review-' + S.set, {})[id];
const setDecision = (id, v) => { const m = store.get('l2c-review-' + S.set, {}); if (v) m[id] = v; else delete m[id]; store.set('l2c-review-' + S.set, m); };
const pill = st => `<span class="pill ${st}">${st === 'confirmed' ? 'Confirmed' : st === 'dismissed' ? 'Dismissed' : 'Draft'}</span>`;
const pdf = (folder, file, page) => ['data', S.set, 'contracts', ...(folder ? [folder] : []), ...file.split('/')].map(encodeURIComponent).join('/') + (page ? '#page=' + page : '');
const cluster = id => S.D.clusters.find(c => c.id === id);
const cname = c => c.contract_folder ? folderName(c.contract_folder) : (c.crm_accounts[0] || c.billing_names[0] || c.bank_payers[0] || c.id);
const markNums = s => esc(s).replace(/(\$[\d,]+(?:\.\d+)?|\b\d+(?:\.\d+)?%|\b\d[\d,]*\s+Users?\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}|\b\d{4}-\d{2}-\d{2}\b)/g, '<mark>$1</mark>');

function clause(q, folder) {
  return `<blockquote class="clause">${markNums(q.quote)}<footer><span>${esc(fileName(q.file))}, page ${esc(q.page)}</span><a href="${esc(pdf(folder, q.file, q.page))}" target="_blank" rel="noopener">Open PDF</a></footer></blockquote>`;
}

async function load(set) {
  $('#loading').hidden = false;
  try {
    if (!cache[set]) cache[set] = await (await fetch(`app/data/${set}.json`)).json();
    if (!S.index) S.index = await (await fetch('app/data/index.json')).json();
  } catch (e) {
    $('#loading').textContent = 'Could not load the run data. Reload the page to try again.';
    return;
  }
  S.set = set; S.D = cache[set]; S.sel = null; S.cust = null;
  store.set('l2c-set', set);
  $('#set').value = set;
  $('#loading').hidden = true;
  $('#n-review').textContent = S.D.review.length || '';
  $('#n-questions').textContent = S.D.questions.length || '';
  $('#ft-model').textContent = S.D.model;
  for (const [v, fn] of [['overview', renderOverview], ['findings', renderFindings], ['customers', renderCustomers], ['review', renderReview], ['questions', renderQuestions], ['method', renderMethod]]) {
    try { fn(); } catch (e) { console.error(e); const n = document.createElement('p'); n.className = 'note'; n.textContent = `This view could not be drawn: ${e.message}`; $('#v-' + v).prepend(n); }
  }
  route();
}

/* overview */
function renderOverview() {
  const D = S.D, T = D.totals, B = D.bases;
  const nCust = new Set(D.findings.map(f => f.cluster)).size;
  const mins = Math.floor(D.seconds / 60), secs = D.seconds % 60;
  const kick = {
    blind2: 'Blind test 2: a data room the agent had never seen, run once.',
    dev: 'Development set: the data room the agent was built against.',
    blind: 'Blind test 1: the first unseen data room. This run failed one check.'
  }[S.set];
  $('#o-kicker').textContent = 'Corvane Software, fiscal 2025. ' + kick;
  $('#o-title').textContent = `${usd0(T.revenue)} of 2025 revenue went unbilled`;
  $('#o-sub').textContent = `The agent found ${D.findings.length} issues across ${nCust} customers in ${mins}m ${secs}s, for about $${D.cost.toFixed(2)} of model use. Every finding cites the contract page and the records behind it.`;
  const heads = [
    ['Revenue underbilled', T.revenue, `${pct(T.revenue, B.billed_2025)} of ${usdM(B.billed_2025)} billed for 2025`],
    ['Cash not applied or short paid', T.cash, `${pct(T.cash, B.deposits_2025)} of ${usdM(B.deposits_2025)} deposited in 2025`],
    ['CRM ARR above what contracts support', T.arr, `${pct(T.arr, B.crm_arr)} of ${usdM(B.crm_arr)} CRM ARR at Dec 31`]
  ];
  $('#o-heads').innerHTML = heads.map(([l, v, s]) => `<div class="lk"><dt>${esc(l)}</dt><dd class="money">${usd0(v)}</dd><dt><small>${esc(s)}</small></dt></div>`).join('');

  const max = Math.max(T.revenue, T.cash, T.arr) || 1;
  const rows = ['revenue', 'cash', 'arr'].map(b => {
    const fs = D.findings.filter(f => f.bucket === b).sort((x, y) => y.dollar - x.dollar);
    const tot = fs.reduce((a, f) => a + f.dollar, 0);
    const lab = {revenue: ['Revenue', 'Contract vs invoice'], cash: ['Cash', 'Invoice vs bank'], arr: ['ARR', 'CRM vs contract']}[b];
    const blocks = fs.map(f => `<button type="button" class="blk" data-f="${esc(f.id)}" style="width:calc(${(f.dollar / tot * 100).toFixed(3)}% - 2px)" title="${esc(`${f.id} ${f.customer}: ${f.label}, ${usd0(f.dollar)}`)}"><b>${esc(f.customer)}</b><i>${usd0(f.dollar)}</i></button>`).join('');
    return `<div class="lrow"><div class="lab"><b>${lab[0]}</b><span>${lab[1]}, ${fs.length} findings</span></div><div class="trackbox"><div class="track" style="width:${Math.max(tot / max * 100, 1.5).toFixed(2)}%">${blocks}</div></div><div class="tot">${usd0(tot)}</div></div>`;
  }).join('');
  $('#o-leaks').innerHTML = rows;
  fitBlocks();
  const held = D.clusters.filter(c => c.needs_review).length;
  $('#o-held').innerHTML = held ? `${held} ${held === 1 ? 'customer is' : 'customers are'} held for <a href="#review">review</a> and not in these totals.` : '';

  $('#o-summary').innerHTML = esc(D.summary).replace(/\[(F\d+)(?: to (F\d+))?\]/g, (m, a, b) => b
    ? `<a class="chip" href="#findings">${a}–${b}</a>`
    : `<button type="button" class="chip" data-f="${a}">${a}</button>`);
  const C = D.coverage;
  const items = [
    [C.documents, `contract PDFs read, in ${C.folders} customer folders`],
    [C.customers, 'customers matched across contracts, CRM, billing and bank'],
    [C.invoice_lines, `invoice lines, ${C.deposits} bank deposits and ${C.crm_opportunities} CRM opportunities reconciled`],
    [D.review.length, '<a href="#review">items waiting for review</a>'],
    [D.questions.length, '<a href="#questions">questions for the client</a>']
  ];
  $('#o-cover').innerHTML = items.map(([n, t]) => `<li><b>${esc(n)}</b><span>${t}</span></li>`).join('');
}
function fitBlocks() {
  for (const b of document.querySelectorAll('.blk')) {
    const w = b.offsetWidth;
    b.classList.toggle('tiny', w < 26);
    b.classList.toggle('narrow', w < 92);
  }
}
const leakObs = new ResizeObserver(fitBlocks);
leakObs.observe($('#o-leaks'));

/* findings */
function visibleFindings() {
  const q = S.q.trim().toLowerCase();
  return S.D.findings.filter(f => (S.bucket === 'all' || f.bucket === S.bucket) &&
    (!q || `${f.id} ${f.customer} ${f.label} ${f.detail}`.toLowerCase().includes(q)));
}
function renderFindings() {
  const fs = visibleFindings();
  if (!S.sel || !fs.some(f => f.id === S.sel)) S.sel = fs[0]?.id || null;
  $('#f-table tbody').innerHTML = fs.length ? fs.map(f => `<tr data-f="${esc(f.id)}" aria-selected="${f.id === S.sel}"><td class="id">${esc(f.id)}</td><td>${esc(f.customer)}</td><td>${esc(f.label)}</td><td>${esc(monthsText(f.months))}</td><td class="num amt">${usd0(f.dollar)}</td><td>${pill(statusOf(f.id))}</td></tr>`).join('')
    : `<tr><td colspan="6" class="note">No findings match. Clear the search or pick All.</td></tr>`;
  renderPanel();
}
function selectFinding(id, scroll) {
  S.sel = id;
  for (const tr of document.querySelectorAll('#f-table tbody tr')) tr.setAttribute('aria-selected', tr.dataset.f === id);
  renderPanel(true);
  if (scroll) document.querySelector(`#f-table tr[data-f="${id}"]`)?.scrollIntoView({block: 'nearest'});
}
function renderPanel(anim) {
  const el = $('#f-panel');
  const f = S.D.findings.find(x => x.id === S.sel);
  if (!f) { el.innerHTML = '<p class="note">Select a finding to see its evidence.</p>'; return; }
  const c = cluster(f.cluster) || {};
  const st = statusOf(f.id);
  const recs = f.records.map(r => {
    if (r.kind === 'invoice') {
      const det = r.lines.map(l => `${l.qty.toLocaleString('en-US')} × ${usd2(l.rate)}${l.months > 1 ? ` × ${l.months} mo` : ''}, ${dt(l.from)} to ${dt(l.to)}`).join('<br>');
      const short = r.amount - r.paid > 0.5;
      return `<tr><td class="id">${esc(r.id)}</td><td>${dt(r.date)}</td><td>${det}</td><td class="num">${usd2(r.amount)}</td><td class="num ${short ? 'bad' : ''}">${r.paid ? usd2(r.paid) + ' paid' : 'Unpaid'}</td></tr>`;
    }
    if (r.kind === 'deposit') {
      const ap = r.applied.reduce((a, x) => a + x.amount, 0);
      return `<tr><td class="id">${esc(r.id)}</td><td>${dt(r.date)}</td><td>${esc(r.payer)}<br><span class="note">Memo: ${esc(r.memo)}</span></td><td class="num">${usd2(r.amount)}</td><td class="num ${ap < r.amount - 0.5 ? 'bad' : ''}">${ap ? usd2(ap) + ' applied' : 'Not applied'}</td></tr>`;
    }
    return `<tr><td class="id">${esc(r.id)}</td><td>${dt(r.date)}</td><td>${esc(r.account)}: ${esc(r.type)}, ${esc(r.stage)}<br><span class="note">Term ${dt(r.from)} to ${dt(r.to)}</span></td><td class="num">${usd2(r.amount)} ARR</td><td></td></tr>`;
  }).join('');
  const noRec = {contract_never_billed: 'No invoices exist for this contract in 2025.', addon_never_invoiced: 'No invoice line exists for this add-on.', setup_fee_never_invoiced: 'No invoice line exists for this fee.'}[f.type] || '';
  const ms = f.monthly.filter(m => m.month.startsWith('2025') && (m.expected > 0 || m.billed > 0));
  const mmax = Math.max(1, ...ms.map(m => Math.max(m.expected, m.billed)));
  const bars = ms.map(m => { const g = m.expected - m.billed; return `<div class="mb"><span>${MON[+m.month.slice(5) - 1]}</span><span class="t"><i class="e" style="width:${(m.expected / mmax * 100).toFixed(1)}%"></i><i class="b" style="width:calc(${(m.billed / mmax * 100).toFixed(1)}% - 6px)"></i></span><span class="g">${g > 0.5 ? '-' + usd0(g) : ''}</span></div>`; }).join('');
  const why = [];
  if (c.id) why.push(`Customer matched across ${[c.contract_folder ? 1 : 0, c.crm_accounts.length ? 1 : 0, c.billing_customer_ids.length ? 1 : 0, c.bank_payers.length ? 1 : 0].reduce((a, b) => a + b)} systems at ${Math.round(c.confidence * 100)}% confidence. ${esc(c.reason)}`);
  if (f.quotes.length) why.push(`${f.quotes.length === 1 ? 'The contract quote was' : `All ${f.quotes.length} contract quotes were`} checked word for word against the page cited, with the number inside the quote.`);
  if (f.bucket === 'cash') why.push('Deposits are tied to invoices by the invoice numbers in the bank memo, not by payer name.');
  if (f.bucket === 'arr') why.push('CRM ARR counts Closed Won opportunities active on Dec 31, 2025. Contract ARR uses signed list prices before temporary discounts.');
  why.push('The dollar amount was computed by code from the verified contract terms and the records. The model did no math.');
  el.innerHTML = `
    <div class="ph"><div><span class="id">${esc(f.id)}</span> <span class="pill leak">${BUCKET[f.bucket]}</span> ${pill(st)}<h2>${esc(f.label)}</h2><p class="note">${esc(f.customer)}, ${esc(monthsText(f.months))}</p></div><div class="money">${usd0(f.dollar)}</div></div>
    <p class="what">${esc(f.detail)}.</p>
    ${f.quotes.length ? `<h3>Contract language</h3>${f.quotes.map(q => clause(q, f.folder)).join('')}` : ''}
    <h3>Records</h3>${recs ? `<div class="scroll"><table class="ledger"><thead><tr><th>Record</th><th>Date</th><th>Detail</th><th class="num">Amount</th><th class="num">Status</th></tr></thead><tbody>${recs}</tbody></table></div>` : `<p class="note">${noRec}</p>`}
    ${bars ? `<h3>Expected vs billed by month, 2025</h3><div class="mkey"><span><i style="border:1px solid var(--soft)"></i>Contract says</span><span><i style="background:var(--ink)"></i>Billed</span><span style="color:var(--leak)">Gap</span></div><div class="mbars">${bars}</div>` : ''}
    <h3>Why the agent believes this</h3><ul class="why">${why.map(w => `<li>${w}</li>`).join('')}</ul>
    <div class="acts">
      <button type="button" class="btn ${st === 'confirmed' ? 'on' : ''}" data-st="confirmed" id="st-confirm">Mark confirmed</button>
      <button type="button" class="btn ghost ${st === 'dismissed' ? 'on' : ''}" data-st="dismissed" id="st-dismiss">Dismiss</button>
      ${st !== 'draft' ? '<button type="button" class="btn ghost" data-st="draft" id="st-reset">Back to draft</button>' : ''}
      <button type="button" class="btn ghost" data-cust="${esc(f.cluster)}" id="go-cust">See customer timeline</button>
    </div>
    <p class="note" style="margin-top:8px">Status changes stay in this browser.</p>`;
  if (anim) { el.classList.remove('slide'); void el.offsetWidth; el.classList.add('slide'); }
}

/* customers */
function renderCustomers() {
  const cs = [...S.D.clusters].sort((a, b) => cname(a).localeCompare(cname(b)));
  if (!S.cust) S.cust = (S.D.findings[0] && S.D.findings[0].cluster) || cs[0]?.id;
  $('#c-list').innerHTML = cs.map(c => {
    const n = S.D.findings.filter(f => f.cluster === c.id).length;
    const q = S.D.questions.some(x => x.cluster === c.id);
    return `<button type="button" role="option" data-c="${esc(c.id)}" aria-selected="${c.id === S.cust}"><span>${esc(cname(c))}</span><span class="flags">${n ? `<span class="pill leak">${n}</span>` : ''}${c.needs_review ? '<span class="pill wait">Review</span>' : ''}${q ? '<span class="pill wait">Question</span>' : ''}</span></button>`;
  }).join('');
  renderCustomer();
}
function renderCustomer() {
  const c = cluster(S.cust); if (!c) return;
  for (const b of document.querySelectorAll('#c-list button')) b.setAttribute('aria-selected', b.dataset.c === c.id);
  const fs = S.D.findings.filter(f => f.cluster === c.id);
  const T = S.D.timelines[c.id];
  const names = [['Contract folder', c.contract_folder ? folderName(c.contract_folder) : 'None found'], ['CRM account', c.crm_accounts.join(', ') || 'None'], ['Billing customer', c.billing_names.join(', ') || 'None'], ['Bank payer', c.bank_payers.join(', ') || 'None']];
  const terms = T.terms.map(t => `<tr><td>${esc(t.item)}</td><td>${esc(t.kind.replace(/_/g, ' '))}</td><td>${dt(t.from)}</td><td>${dt(t.to)}</td><td class="num">${t.qty.toLocaleString('en-US')}</td><td class="num">${usd2(t.price)}</td><td>${[t.increase ? `+${t.increase}% increase` : '', t.discount ? `${t.discount}% off until ${dt(t.discount_end)}` : '', t.signed ? '' : 'Unsigned, kept out'].filter(Boolean).join('; ')}</td></tr>`).join('');
  $('#c-detail').innerHTML = `
    <h2>${esc(cname(c))}</h2>
    <p class="note">${fs.length} ${fs.length === 1 ? 'finding' : 'findings'}. Matched at ${Math.round(c.confidence * 100)}% confidence${c.needs_review ? ', held for review' : ''}.</p>
    <div class="names">${names.map(([k, v]) => `<div><small>${k}</small><span>${esc(v)}</span></div>`).join('')}</div>
    <svg class="tl" id="tl" role="img" aria-label="Timeline of CRM deals, contract terms, invoices and payments"></svg>
    <div class="tlkey"><span><i style="background:var(--ink)"></i>Signed term or paid</span><span><i style="border:1.5px dashed var(--leak)"></i>Unsigned</span><span><i style="background:var(--leak)"></i>Unpaid or not applied</span><span><i style="background:var(--leak-bg)"></i>Months with a finding</span></div>
    ${fs.length ? `<h3 style="margin-top:24px">Findings</h3><ul class="why">${fs.map(f => `<li><button type="button" class="chip" data-f="${esc(f.id)}">${esc(f.id)}</button> ${esc(f.label)}, ${usd0(f.dollar)}</li>`).join('')}</ul>` : ''}
    ${terms ? `<h3 style="margin-top:24px">Contract terms the agent read</h3><div class="scroll"><table class="grid stack"><thead><tr><th>Item</th><th>Kind</th><th>From</th><th>To</th><th class="num">Users</th><th class="num">Price</th><th>Notes</th></tr></thead><tbody>${terms}</tbody></table></div>` : ''}`;
  drawTimeline();
}
function drawTimeline() {
  const svg = $('#tl'); if (!svg || !S.cust) return;
  const T = S.D.timelines[S.cust]; const fs = S.D.findings.filter(f => f.cluster === S.cust);
  const W = svg.clientWidth || 700; const L = W < 520 ? 70 : 92; const lanes = ['CRM', 'Contract', 'Invoices', 'Payments']; const LH = 52, top = 26, H = top + lanes.length * LH + 8;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H);
  const dates = [...T.crm.map(o => o.date), ...T.terms.map(t => t.from), ...T.invoices.map(i => i.date), ...T.deposits.map(x => x.date)].filter(Boolean).map(s => new Date(s + 'T00:00'));
  const t0 = new Date(Math.min(...dates, new Date('2025-01-01T00:00')) - 20 * 864e5), t1 = new Date('2026-03-01T00:00');
  const x = d => L + (Math.min(Math.max(new Date(d + 'T00:00'), t0), t1) - t0) / (t1 - t0) * (W - L - 8);
  const y = i => top + i * LH;
  let s = '';
  for (const f of fs) for (const m of f.months) {
    const a = x(m + '-01'); const [yy, mm] = m.split('-').map(Number); const e = x(`${mm === 12 ? yy + 1 : yy}-${String(mm === 12 ? 1 : mm + 1).padStart(2, '0')}-01`);
    s += `<rect x="${a}" y="${top - 4}" width="${Math.max(e - a, 2)}" height="${lanes.length * LH}" fill="var(--leak-bg)"/>`;
  }
  for (let yr = t0.getFullYear() + 1; yr <= 2026; yr++) { const xx = x(`${yr}-01-01`); s += `<line x1="${xx}" x2="${xx}" y1="${top - 8}" y2="${H - 6}" stroke="var(--rule)"/><text x="${xx + 4}" y="14">${yr}</text>`; }
  lanes.forEach((l, i) => { s += `<line x1="${L}" x2="${W - 8}" y1="${y(i) + LH - 6}" y2="${y(i) + LH - 6}" stroke="var(--hair)"/><text class="ln" x="0" y="${y(i) + 26}">${l}</text>`; });
  T.crm.forEach((o, k) => { const a = x(o.from), b = x(o.to), yy = y(0) + 12 + (k % 2) * 16; s += `<g><title>${esc(`${o.type}, ${o.stage}: ${usd0(o.arr)} ARR, ${dt(o.from)} to ${dt(o.to)}`)}</title><line x1="${a}" x2="${b}" y1="${yy}" y2="${yy}" stroke="var(--soft)" stroke-width="5" stroke-linecap="round" ${o.stage === 'Closed Won' ? '' : 'stroke-dasharray="3 4"'}/><circle cx="${x(o.date)}" cy="${yy}" r="3.5" fill="var(--ink)"/>${b - a > 120 ? `<text class="lbl" x="${a + 4}" y="${yy - 6}">${esc(o.type)} ${usd0(o.arr)}</text>` : ''}</g>`; });
  T.terms.forEach((t, k) => { const a = x(t.from), b = x(t.to), yy = y(1) + 12 + (k % 3) * 12; s += `<g><title>${esc(`${t.item} ${t.kind.replace(/_/g, ' ')}: ${t.qty} users at ${usd2(t.price)}, ${dt(t.from)} to ${dt(t.to)}${t.signed ? '' : ' (unsigned)'}`)}</title>${t.signed ? `<rect x="${a}" y="${yy - 4}" width="${Math.max(b - a, 2)}" height="8" rx="2" fill="var(--ink)"/>` : `<rect x="${a}" y="${yy - 4}" width="${Math.max(b - a, 2)}" height="8" rx="2" fill="none" stroke="var(--leak)" stroke-dasharray="4 3"/>`}${b - a > 110 ? `<text class="lbl" x="${a + 4}" y="${yy - 7}">${t.qty} × ${usd2(t.price)}</text>` : ''}</g>`; });
  const imax = Math.max(1, ...T.invoices.map(i => i.amount), ...T.deposits.map(d => d.amount));
  T.invoices.forEach(i => { const h = 6 + Math.sqrt(i.amount / imax) * 30, xx = x(i.date), bad = i.amount - i.paid > 0.5; s += `<rect x="${xx - 1.5}" y="${y(2) + LH - 6 - h}" width="3" height="${h}" fill="${bad ? 'var(--leak)' : 'var(--ink)'}"><title>${esc(`${i.id}, ${dt(i.date)}: ${usd2(i.amount)}, ${i.paid ? usd2(i.paid) + ' paid' : 'unpaid'}`)}</title></rect>`; });
  T.deposits.forEach(d => { const h = 6 + Math.sqrt(d.amount / imax) * 30, xx = x(d.date), bad = d.amount - d.applied > 0.5; s += `<rect x="${xx - 1.5}" y="${y(3) + LH - 6 - h}" width="3" height="${h}" fill="${bad ? 'var(--leak)' : 'var(--soft)'}"><title>${esc(`${d.id}, ${dt(d.date)}: ${usd2(d.amount)} from ${d.payer}, ${d.applied ? usd2(d.applied) + ' applied' : 'not applied'}`)}</title></rect>`; });
  svg.innerHTML = s;
}
const tlObs = new ResizeObserver(() => drawTimeline());
tlObs.observe($('#c-detail'));

/* review */
function renderReview() {
  const items = S.D.review;
  $('#r-list').innerHTML = items.length ? items.map(r => {
    const dec = decisionOf(r.id);
    const done = dec ? `<span class="done">${esc(dec)} in this browser.</span> <button type="button" class="btn ghost" data-rv="${esc(r.id)}" data-d="">Undo</button>` : '';
    if (r.type === 'customer_match') {
      const c = cluster(r.cluster) || {billing_names: []};
      const p = Math.round(r.confidence * 100);
      const cols = [['Contract folder', folderName(r.names.contract)], ['CRM account', r.names.crm.join(', ')], ['Billing customer', `${r.names.billing.join(', ')} ${c.billing_names.join(', ')}`], ['Bank payer', r.names.bank.join(', ')]];
      return `<li><div class="rhead"><h3>${esc(r.customer)}: is this one customer?</h3><div class="conf">${p}% confident <span class="t" title="85% is the line for automatic matching"><i style="width:${p}%"></i><s></s></span></div></div>
        <div class="names">${cols.map(([k, v]) => `<div><small>${k}</small><span>${esc(v.trim() || 'None')}</span></div>`).join('')}</div>
        <p class="reason">${esc(r.reason)}</p>
        <div class="acts">${dec ? done : `<button type="button" class="btn" data-rv="${esc(r.id)}" data-d="Accepted">Accept match</button><button type="button" class="btn ghost" data-rv="${esc(r.id)}" data-d="Split">Split into separate customers</button>`}</div></li>`;
    }
    const title = {unsigned_document: 'Unsigned document', unverified_term: 'Contract term could not be verified', shared_bank_payer: 'Bank payer shared by more than one customer'}[r.type] || r.type;
    const reason = r.type === 'unverified_term' ? 'A discount in this contract could not be matched word for word to its page, so it was left out of the contract terms. Check it by hand.' : r.reason;
    const file = r.file ? `<p class="note" style="margin-top:6px">${esc(fileName(r.file))} <a href="${esc(pdf('', r.file))}" target="_blank" rel="noopener">Open PDF</a></p>` : '';
    return `<li><div class="rhead"><h3>${esc(title)}: ${esc(r.customer)}</h3><span class="pill wait">Not in totals</span></div>${file}<p class="reason">${esc(reason)}</p>
      <div class="acts">${dec ? done : `<button type="button" class="btn" data-rv="${esc(r.id)}" data-d="Marked reviewed">Mark reviewed</button>`}</div></li>`;
  }).join('') : '<li class="note">Nothing is waiting for review in this run.</li>';
}

/* questions */
function renderQuestions() {
  $('#q-list').innerHTML = S.D.questions.map((q, i) => `<li><span class="n">${i + 1}</span><p class="q">${esc(q.question)}</p><div class="stake"><b>${usd0(q.dollar_at_risk)}</b><span>at stake</span></div><div class="ev">${(q.quotes || []).map(x => clause(x, q.folder)).join('')}</div></li>`).join('') || '<li class="note">No open questions in this run.</li>';
}

/* method */
function renderMethod() {
  const n = v => Array.isArray(v) ? v.length : (v ?? 0);
  const sets = ['dev', 'blind', 'blind2'].map(k => S.index.sets.find(s => s.set === k)).filter(Boolean);
  const rows = [
    ['Planted issues caught, exact dollars (of 16)', s => n(s.score.caught) - n(s.score.caught_wrong_amount)],
    ['Decoys wrongly flagged (of 7)', s => n(s.score.decoy_flags)],
    ['Other false findings', s => n(s.score.false_flags)],
    ['Wrong customer merges', s => n(s.score.wrong_merges)],
    ['Client questions found (of 2)', s => n(s.score.questions_found)],
    ['Customers held for review', s => s.held],
    ['Run time', s => `${Math.floor(s.seconds / 60)}m ${s.seconds % 60}s`],
    ['Model cost', s => '$' + s.cost.toFixed(2)],
    ['All checks passed', s => s.gate.passed ? '<span class="pass">Yes</span>' : '<span class="fail">No</span>']
  ];
  const names = {dev: 'Development set', blind: 'Blind test 1', blind2: 'Blind test 2'};
  $('#m-res').innerHTML = `<thead><tr><th></th>${sets.map(s => `<th class="num">${names[s.set]}${s.set === 'dev' ? '<br><span class="note">built against</span>' : '<br><span class="note">run once</span>'}</th>`).join('')}</tr></thead><tbody>${rows.map(([l, f]) => `<tr><td class="k">${l}</td>${sets.map(s => `<td class="num">${f(s)}</td>`).join('')}</tr>`).join('')}</tbody>`;
  const b2 = S.index.sets.find(s => s.set === 'blind2');
  const missed = (b2?.missed || []).map(m => `${folderName(m.folder)}, ${LABEL[m.type].toLowerCase()} (${usd0(m.dollar)})`).join(' and ');
  $('#m-notes').innerHTML = `
    <article><h3>Blind test 1 found a real failure</h3><p>The bank feed cut two different clinics down to the same 24 characters, SUMMIT RIDGE VETERINARY. The agent put that payer with one of them and held the match for review, so no dollars were wrong. It still counts as a failed check.</p><p>The fix: when a bank name could belong to more than one customer, the agent leaves it unassigned and ties each deposit to invoices by the invoice numbers in its memo.</p></article>
    <article><h3>Blind test 2 was new data, run once after the fix</h3><p>It caught 14 of 16 planted issues with exact dollars, flagged 0 of 7 decoys and made 0 wrong merges. The 2 it missed were ${esc(missed)}. Both customers' contracts said Inc. while billing said LLC, so the agent held them for review instead of guessing. Their dollars stay out of the totals until a person confirms the match.</p></article>
    <article><h3>What these tests do not prove</h3><p>All 3 data rooms come from one generator, written alongside the agent. Real data rooms are messier: scanned PDFs, more systems, more exceptions. These results show the method works and fails safely. They are not an accuracy rate.</p></article>`;
}

/* routing and events */
function route() {
  const v = VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview';
  for (const k of VIEWS) $('#v-' + k).hidden = k !== v || !S.D;
  for (const a of document.querySelectorAll('#tabs a')) { if (a.getAttribute('href') === '#' + v) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); }
  if (v === 'overview') requestAnimationFrame(fitBlocks);
  if (v === 'customers') requestAnimationFrame(drawTimeline);
}
function openFinding(id) {
  S.bucket = 'all'; S.q = ''; $('#f-search').value = '';
  for (const b of document.querySelectorAll('#f-bucket button')) b.setAttribute('aria-pressed', b.dataset.b === 'all');
  S.sel = id; renderFindings();
  if (location.hash !== '#findings') location.hash = 'findings'; else route();
  requestAnimationFrame(() => document.querySelector(`#f-table tr[data-f="${id}"]`)?.scrollIntoView({block: 'nearest'}));
}
window.addEventListener('hashchange', () => { route(); window.scrollTo(0, 0); });
$('#set').addEventListener('change', e => load(e.target.value));
document.addEventListener('click', e => {
  const t = e.target.closest('[data-f],[data-st],[data-cust],[data-c],[data-rv],[data-b]');
  if (!t) return;
  if (t.matches('#f-table tr[data-f]')) return selectFinding(t.dataset.f);
  if (t.dataset.f) return openFinding(t.dataset.f);
  if (t.dataset.st) { setStatus(S.sel, t.dataset.st); renderFindings(); return; }
  if (t.dataset.cust) { S.cust = t.dataset.cust; renderCustomers(); location.hash = 'customers'; return; }
  if (t.dataset.c) { S.cust = t.dataset.c; renderCustomer(); return; }
  if (t.dataset.rv) { setDecision(t.dataset.rv, t.dataset.d); renderReview(); return; }
  if (t.dataset.b) {
    S.bucket = t.dataset.b;
    for (const b of document.querySelectorAll('#f-bucket button')) b.setAttribute('aria-pressed', b === t);
    renderFindings();
  }
});
$('#f-search').addEventListener('input', e => { S.q = e.target.value; renderFindings(); });
document.addEventListener('keydown', e => {
  if ($('#v-findings').hidden || e.target.matches('input,select,textarea')) return;
  const dir = {ArrowDown: 1, j: 1, ArrowUp: -1, k: -1}[e.key];
  if (!dir) return;
  const fs = visibleFindings(); const i = fs.findIndex(f => f.id === S.sel);
  const nx = fs[Math.min(Math.max(i + dir, 0), fs.length - 1)];
  if (nx) { e.preventDefault(); selectFinding(nx.id, true); }
});
$('#q-copy').addEventListener('click', async () => {
  const txt = S.D.questions.map((q, i) => `${i + 1}. ${q.question} (At stake: ${usd0(q.dollar_at_risk)})`).join('\n\n');
  try { await navigator.clipboard.writeText(txt); $('#q-copied').textContent = 'Copied.'; }
  catch { $('#q-copied').textContent = 'Copy is blocked here. Select the text and copy it instead.'; }
});

const start = store.get('l2c-set', 'blind2');
load(['blind2', 'dev', 'blind'].includes(start) ? start : 'blind2');
}
