/* ============ TMLScore — frontend logic ============ */
'use strict';

/* ---------- helpers ---------- */
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const fmtMoney = (v) => {
  const n = Number(v);
  if (!isFinite(n)) return '0';
  return n.toLocaleString('en-US').replace(/,/g, ' ') + " so'm";
};
const fmtNum = (v) => {
  const n = Number(v);
  if (!isFinite(n)) return '0';
  return n.toLocaleString('en-US').replace(/,/g, ' ');
};
const fmtDate = (s) => {
  const d = new Date(s);
  if (isNaN(d.getTime())) return String(s || '');
  return d.toLocaleDateString('uz-UZ', { day: '2-digit', month: 'short', year: 'numeric' });
};
const initials = (u) => ((u.first_name || 'A')[0] + (u.last_name || 'A')[0]).toUpperCase();
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

const RISK_LABELS = {
  low: 'Past xavf',
  medium: "O'rtacha xavf",
  high: 'Yuqori xavf',
  very_high: 'Juda yuqori xavf',
};
const EMPLOYMENT_LABELS = {
  employed: 'Ish bilan band',
  self_employed: 'Tadbirkor / o\'z biznesi',
  student: 'Talaba',
  unemployed: 'Ishsiz',
  retired: 'Nafaqada',
};

const scoreColor = (s) => {
  if (s >= 720) return '#34d399';
  if (s >= 640) return '#fbbf24';
  if (s >= 560) return '#fb923c';
  return '#f87171';
};

/* ---------- tokens + api ---------- */
const TOKENS = {
  get access() { return localStorage.getItem('tml_access'); },
  get refresh() { return localStorage.getItem('tml_refresh'); },
  set(p) { localStorage.setItem('tml_access', p.access_token); localStorage.setItem('tml_refresh', p.refresh_token); },
  clear() { localStorage.removeItem('tml_access'); localStorage.removeItem('tml_refresh'); },
};

let refreshPromise = null;
async function refreshSession() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const res = await fetch('/auth/refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: TOKENS.refresh }),
      });
      if (!res.ok) throw new Error('session_expired');
      TOKENS.set(await res.json());
    })().finally(() => { refreshPromise = null; });
  }
  return refreshPromise;
}

async function api(method, path, body) {
  const headers = { 'Content-Type': 'application/json' };
  if (TOKENS.access) headers['Authorization'] = 'Bearer ' + TOKENS.access;
  const opts = { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined };
  let res = await fetch(path, opts);
  if (res.status === 401 && TOKENS.refresh) {
    try {
      await refreshSession();
      opts.headers['Authorization'] = 'Bearer ' + TOKENS.access;
      res = await fetch(path, opts);
    } catch (_) {
      handleSessionExpired();
      throw new Error('Sessiya muddati tugagan. Qaytadan kiring.');
    }
  }
  let data = null;
  try { data = await res.json(); } catch (_) { /* no body */ }
  if (!res.ok) {
    let msg = `Xatolik (${res.status})`;
    if (data) {
      if (typeof data.detail === 'string') msg = data.detail;
      else if (Array.isArray(data.detail)) msg = data.detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
    }
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

const API = {
  get: (p) => api('GET', p),
  post: (p, b) => api('POST', p, b),
  put: (p, b) => api('PUT', p, b),
  patch: (p, b) => api('PATCH', p, b),
  del: (p) => api('DELETE', p),
};

/* ---------- theme (kun/tun rejimi) ---------- */
const THEME_KEY = 'tml_theme';
const THEME_LS = {
  get() { return localStorage.getItem(THEME_KEY) || 'system'; },
  set(v) { localStorage.setItem(THEME_KEY, v); },
};

const systemPrefersLight = () => !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches);

function resolvedTheme(pref) {
  const t = pref || THEME_LS.get();
  return t === 'system' ? (systemPrefersLight() ? 'light' : 'dark') : t;
}

function applyTheme(t) {
  const stored = t || THEME_LS.get();
  const resolved = resolvedTheme(stored);
  document.documentElement.setAttribute('data-theme', resolved);
  const isLight = resolved === 'light';
  ['theme-toggle', 'theme-toggle-auth', 'theme-toggle-profile'].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.setAttribute('aria-checked', String(isLight));
    el.setAttribute('aria-label', isLight ? "Tun rejimiga o'tish" : 'Kun rejimiga o\'tish');
    el.title = isLight ? "Tun rejimiga o'tish" : 'Kun rejimiga o\'tish';
  });
  $$('[data-theme-option]').forEach((b) => {
    b.classList.toggle('active', b.dataset.themeOption === stored);
  });
  applyChartTheme();
  refreshCharts();
}

function setTheme(t) {
  THEME_LS.set(t);
  applyTheme(t);
  if (CURRENT_USER) {
    API.put('/users/me/preferences', { theme: t }).catch(() => {});
  }
}

function toggleTheme() {
  setTheme(resolvedTheme() === 'dark' ? 'light' : 'dark');
}

/* ---------- toast ---------- */
function toast(msg, type = 'info', timeout = 4500) {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  const ico = { success: '✅', error: '❌', info: 'ℹ️' }[type] || 'ℹ️';
  el.innerHTML = `<span class="t-ico">${ico}</span><span>${esc(msg)}</span>`;
  $('#toasts').appendChild(el);
  setTimeout(() => {
    el.style.transition = 'opacity .35s ease';
    el.style.opacity = '0';
    setTimeout(() => el.remove(), 360);
  }, timeout);
}
/* ---------- auth / session ---------- */
let CURRENT_USER = null;

function handleSessionExpired() {
  TOKENS.clear();
  CURRENT_USER = null;
  $('#view-shell').classList.add('hidden');
  $('#view-auth').classList.remove('hidden');
  toast('Sessiya muddati tugadi — qaytadan kiring', 'info');
}

function renderUserChip(u) {
  CURRENT_USER = u;
  $('#user-avatar').textContent = initials(u);
  $('#user-name').textContent = `${u.first_name} ${u.last_name}`;
  $('#role-badge').textContent = u.role;
  $('#role-badge').classList.toggle('user', u.role !== 'admin');
  $('#profile-avatar').textContent = initials(u);
  $('#profile-name').textContent = `${u.first_name} ${u.last_name}`;
  $('#profile-email').textContent = u.email;
  $('#profile-role').textContent = u.role;
  $('#profile-email-verified').textContent = u.is_email_verified ? '✓' : '✗';
  $('#admin-ml-card').classList.toggle('hidden', u.role !== 'admin');
}

async function afterLogin() {
  try {
    const me = await API.get('/auth/me');
    renderUserChip(me);
    // Foydalanuvchining serverdagi ko'rinish (kun/tun) sozlamasini qo'llash
    try {
      const p = await API.get('/users/me/preferences');
      if (p && p.theme) {
        THEME_LS.set(p.theme);
        applyTheme(p.theme);
      }
    } catch (_) { /* offline yoki xato — lokal sozlama o'z kuchida qoladi */ }
    $('#view-auth').classList.add('hidden');
    $('#view-shell').classList.remove('hidden');
    switchView('dashboard');
  } catch (err) {
    handleSessionExpired();
  }
}

async function submitLogin(e) {
  e.preventDefault();
  const btn = $('#login-btn');
  btn.disabled = true;
  try {
    const data = await API.post('/auth/login', {
      email: $('#login-email').value.trim(),
      password: $('#login-password').value,
    });
    TOKENS.set(data);
    toast('Muvaffaqiyatli kirdingiz!', 'success');
    await afterLogin();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function submitRegister(e) {
  e.preventDefault();
  const f = e.target;
  const data = new FormData(f);
  if (data.get('password') !== data.get('password2')) {
    toast('Parollar mos kelmadi', 'error');
    return;
  }
  const btn = $('#register-btn');
  btn.disabled = true;
  btn.textContent = 'Yaratilmoqda...';
  const payload = {
    first_name: data.get('first_name'),
    last_name: data.get('last_name'),
    email: data.get('email').trim(),
    phone: data.get('phone').trim(),
    birth_date: data.get('birth_date'),
    passport_number: data.get('passport_number').trim(),
    monthly_income: Number(data.get('monthly_income')),
    employment_status: data.get('employment_status'),
    password: data.get('password'),
  };
  try {
    const created = await API.post('/auth/register', payload);
    // Dev qulayligi: qaytgan token bilan emailni avtomatik tasdiqlaymiz.
    try { await API.get(`/auth/verify-email?token=${encodeURIComponent(created.verification_token)}`); } catch (_) {}
    const login = await API.post('/auth/login', { email: payload.email, password: payload.password });
    TOKENS.set(login);
    toast('Hisob yaratildi! Xush kelibsiz 🎉', 'success');
    await afterLogin();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = "Ro'yxatdan o'tish";
  }
}

async function logout() {
  try { await API.post('/auth/logout', { refresh_token: TOKENS.refresh }); } catch (_) {}
  TOKENS.clear();
  CURRENT_USER = null;
  $('#view-shell').classList.add('hidden');
  $('#view-auth').classList.remove('hidden');
  toast('Chiqdingiz. Xayr! 👋', 'info');
}

/* ---------- multilingual (i18n) ---------- */
const LANG_LS = {
  get() { return localStorage.getItem('tml_lang') || 'uz'; },
  set(l) { localStorage.setItem('tml_lang', l); },
};

let CURRENT_LANG = LANG_LS.get();

const I18N_TITLES = {
  uz: {
    dashboard: 'Bosh sahifa',
    score: 'Kredit ball',
    transactions: 'Tranzaksiyalar',
    debts: 'Qarzlar monitoringi',
    savings: 'Credit Builder & Jamg\'arma',
    sms: 'SMS Import',
    zakat: 'Zakot hisobi',
    recommendations: 'Tavsiyalar',
    ml: 'AI tahlil',
    profile: 'Profil',
  },
  ru: {
    dashboard: 'Главная страница',
    score: 'Кредитный балл',
    transactions: 'Транзакции',
    debts: 'Мониторинг долгов',
    savings: 'Credit Builder и Накопления',
    sms: 'SMS Импорт',
    zakat: 'Расчет Заката',
    recommendations: 'Рекомендации',
    ml: 'AI Аналитика',
    profile: 'Профиль',
  },
  en: {
    dashboard: 'Dashboard',
    score: 'Credit Score',
    transactions: 'Transactions',
    debts: 'Debt Tracker',
    savings: 'Credit Builder & Savings',
    sms: 'SMS Import',
    zakat: 'Zakat Calculator',
    recommendations: 'Recommendations',
    ml: 'AI Analytics',
    profile: 'Profile',
  },
};

function setLanguage(lang) {
  if (!['uz', 'ru', 'en'].includes(lang)) lang = 'uz';
  CURRENT_LANG = lang;
  LANG_LS.set(lang);
  
  // Highlight active language button
  $$('[data-lang-option]').forEach((b) => b.classList.toggle('active', b.dataset.langOption === lang));
  
  // Update sidebar navigation text
  const titles = I18N_TITLES[lang] || I18N_TITLES.uz;
  $$('.nav-item[data-view]').forEach((item) => {
    const view = item.dataset.view;
    const span = item.querySelector('span');
    if (span && titles[view]) span.textContent = titles[view];
  });
  
  // Update current page title
  const activeNav = $('.nav-item.active');
  const activeView = activeNav ? activeNav.dataset.view : 'dashboard';
  $('#page-title').textContent = titles[activeView] || activeView;
  
  // Persist preference to server if logged in
  if (TOKENS.access) {
    API.put('/users/me/preferences', { language: lang }).catch(() => null);
  }
}

/* ---------- navigation ---------- */
function switchView(name) {
  $$('.view').forEach((v) => v.classList.add('hidden'));
  $('#view-' + name).classList.remove('hidden');
  $$('.nav-item').forEach((n) => n.classList.toggle('active', n.dataset.view === name));
  const titles = I18N_TITLES[CURRENT_LANG] || I18N_TITLES.uz;
  $('#page-title').textContent = titles[name] || name;
  (VIEW_LOADERS[name] || (() => {}))();
}

const VIEW_LOADERS = {
  dashboard: loadDashboard,
  score: loadScore,
  transactions: loadTransactions,
  debts: loadDebts,
  savings: loadSavings,
  sms: loadSMS,
  zakat: loadZakat,
  recommendations: loadRecommendations,
  ml: loadML,
  profile: loadProfile,
};
/* ---------- charts ---------- */
const charts = {};
const chartConfigs = {};
const GAUGE_LEN = 251.33;

function setGauge(score) {
  const frac = score == null ? 0 : Math.min(1, Math.max(0, (score - 300) / 550));
  ['#gauge-fill', '#gauge-fill-lg'].forEach((id) => {
    const el = $(id);
    if (!el) return;
    el.setAttribute('stroke-dasharray', GAUGE_LEN);
    el.setAttribute('stroke-dashoffset', (GAUGE_LEN * (1 - frac)).toFixed(1));
    el.style.stroke = score == null ? 'var(--accent)' : scoreColor(score);
  });
  ['#gauge-score', '#gauge-score-lg'].forEach((id) => {
    const el = $(id);
    if (el) el.textContent = score == null ? '—' : String(score);
  });
}

function setRisk(riskLevel, smallElId, lgElId) {
  const lbl = RISK_LABELS[riskLevel] || 'n/a';
  const cls = riskLevel ? 'risk-' + riskLevel : 'risk-none';
  [{ id: smallElId }, { id: lgElId }].forEach(({ id }) => {
    const el = $(id);
    if (!el) return;
    el.className = 'risk-badge ' + cls;
    el.textContent = lbl;
  });
}

function makeChart(id, cfgFactory) {
  const canvas = document.getElementById(id);
  if (!canvas) return;
  chartConfigs[id] = cfgFactory;
  const cfg = typeof cfgFactory === 'function' ? cfgFactory() : cfgFactory;
  if (window.Chart) {
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(canvas, cfg);
    return;
  }
  renderFallback(id, cfg);
}

/* Chart.js bo'lmasa — oddiy CSS-barlar fallback */
function renderFallback(id, cfg) {
  const canvas = document.getElementById(id);
  const wrap = canvas.parentElement;
  const labels = cfg.data.labels || [];
  const ds = (cfg.data.datasets || [])[0] || {};
  const values = ds.data || [];
  const colors = ds.backgroundColor || '#6366f1';
  let html = '<div class="fallback-chart">';
  labels.forEach((lab, i) => {
    const v = Number(values[i]) || 0;
    const max = Math.max(1, ...values.map(Number));
    const h = Math.max(4, (v / max) * 140);
    const c = Array.isArray(colors) ? colors[i % colors.length] : colors;
    html += `<div class="fb-row"><span class="fb-label">${esc(lab)}</span>
      <div class="fb-bar"><i style="height:${h}px;background:${c}"></i></div>
      <span class="fb-val">${fmtMoney(v)}</span></div>`;
  });
  html += '</div>';
  wrap.innerHTML = html;
}

/* Rejim (kun/tun) uchun Chart.js ranglari */
function chartPalette() {
  const light = document.documentElement.getAttribute('data-theme') === 'light';
  return {
    grid: light ? 'rgba(15,23,42,0.08)' : 'rgba(255,255,255,0.05)',
    border: light ? 'rgba(15,23,42,0.10)' : 'rgba(255,255,255,0.06)',
    doughnut: light ? '#ffffff' : '#0d1330',
    text: light ? '#5b6b83' : '#97a3b8',
  };
}

function applyChartTheme() {
  if (!window.Chart) return;
  const p = chartPalette();
  Chart.defaults.color = p.text;
  Chart.defaults.borderColor = p.border;
}

function refreshCharts() {
  Object.keys(chartConfigs).forEach((id) => makeChart(id, chartConfigs[id]));
}

if (window.Chart) {
  Chart.defaults.font.family = "'Inter', -apple-system, sans-serif";
  applyChartTheme();
}

const CAT_PALETTE = ['#6366f1', '#22d3ee', '#34d399', '#fbbf24', '#fb923c', '#f87171', '#a78bfa', '#f472b6', '#4ade80', '#38bdf8'];

function chartBase(opts = {}) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: Object.assign(
        { display: false, labels: { usePointStyle: true, pointStyleWidth: 9 } },
        opts.legend ? { display: true, position: 'top' } : {}
      ),
      tooltip: {
        callbacks: {
          label: (c) => (opts.format === 'money' ? ` ${fmtMoney(c.raw)}` : ` ${c.raw}`),
        },
      },
    },
    scales: {
      x: { grid: { display: false } },
      y: {
        grid: { color: chartPalette().grid },
        ticks: { callback: (v) => (opts.format === 'money' ? fmtNum(v / 1000000) + ' mln' : v) },
      },
    },
  };
}
/* ---------- dashboard ---------- */
async function loadDashboard() {
  const [summary, monthly, cats, score, recs, tx] = await Promise.allSettled([
    API.get('/dashboard/summary'),
    API.get('/dashboard/monthly?months=6'),
    API.get('/dashboard/categories?transaction_type=expense&limit=8'),
    API.get('/credit-scores/me'),
    API.get('/recommendations?limit=3'),
    API.get('/transactions?limit=5'),
  ]);

  if (summary.status === 'fulfilled') {
    const s = summary.value;
    $('#stat-net').textContent = fmtMoney(s.net);
    $('#stat-income').textContent = fmtMoney(s.total_income);
    $('#stat-expense').textContent = fmtMoney(s.total_expense);
    $('#stat-savings').textContent = s.savings_rate != null ? s.savings_rate + '%' : '—';
    $('#stat-net-sub').textContent = `${s.count} ta tranzaksiya`;
  } else if (summary.reason && summary.reason.status !== 401) {
    toast(summary.reason.message, 'error');
  }

  if (monthly.status === 'fulfilled') {
    const pts = monthly.value.points || [];
    makeChart('chart-monthly', () => ({
      type: 'bar',
      data: {
        labels: pts.map((p) => p.month),
        datasets: [
          { label: 'Kirim', data: pts.map((p) => Number(p.income)), backgroundColor: 'rgba(52,211,153,0.75)', borderRadius: 6 },
          { label: 'Chiqim', data: pts.map((p) => Number(p.expense)), backgroundColor: 'rgba(248,113,113,0.75)', borderRadius: 6 },
        ],
      },
      options: chartBase({ legend: true, format: 'money' }),
    }));
  }

  if (cats.status === 'fulfilled') {
    const items = cats.value.items || [];
    if (items.length) {
      makeChart('chart-categories', () => ({
        type: 'doughnut',
        data: {
          labels: items.map((i) => i.category_name),
          datasets: [{ data: items.map((i) => Number(i.amount)), backgroundColor: CAT_PALETTE, borderColor: chartPalette().doughnut, borderWidth: 2 }],
        },
        options: {
          cutout: '62%',
          plugins: {
            legend: { position: 'bottom', labels: { boxWidth: 12, padding: 12 } },
            tooltip: { callbacks: { label: (c) => ` ${fmtMoney(c.raw)}` } },
          },
        },
      }));
    }
  }

  if (score.status === 'fulfilled') {
    renderScore(score.value);
  } else {
    setGauge(null);
    setRisk(null, '#score-risk', '#score-risk-lg');
    $('#score-model').textContent = 'Ball hali hisoblanmagan';
    $('#score-model-lg').textContent = 'Ball hali hisoblanmagan';
    $('#score-explanation').classList.add('hidden');
  }

  if (tx.status === 'fulfilled') {
    renderMiniTransactions(tx.value.items || []);
  } else {
    $('#mini-transactions').innerHTML = '<div class="empty-state">Tranzaksiyalar yuklanmadi</div>';
  }

  if (recs.status === 'fulfilled') {
    renderMiniRecommendations(recs.value.items || []);
  } else {
    $('#mini-recommendations').innerHTML = '<div class="empty-state">Tavsiyalar yo\'q</div>';
  }
}

function renderScore(s) {
  setGauge(s.score);
  setRisk(s.risk_level, '#score-risk', '#score-risk-lg');
  const model = s.model_version ? `Model: ${s.model_version}` : 'Qoidaviy (rule-based) reyting';
  $('#score-model').textContent = model;
  $('#score-model-lg').textContent = `${model} · ${s.score_date || ''}`;
  const points = s.explanation_points && s.explanation_points.length
    ? s.explanation_points
    : (s.explanation ? [s.explanation] : []);
  ['#score-explanation', '#score-explanation-lg'].forEach((id) => {
    const el = $(id);
    if (points.length) {
      el.innerHTML = `<h4>Nega aynan bu ball?</h4><ul>${points.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>`;
      el.classList.remove('hidden');
    } else {
      el.classList.add('hidden');
    }
  });
}

function renderMiniTransactions(items) {
  const box = $('#mini-transactions');
  if (!items.length) {
    box.innerHTML = '<div class="empty-state">Tranzaksiyalar yo\'q</div>';
    return;
  }
  box.innerHTML = items.slice(0, 5).map((t) => {
    const cls = t.transaction_type === 'income' ? 'in' : 'out';
    const sign = t.transaction_type === 'income' ? '+' : '−';
    return `<div class="mini-row">
      <div><div class="mr-t">${esc(t.merchant_name || t.category || 'Tranzaksiya')}</div>
      <div class="mr-s">${fmtDate(t.transaction_date)}</div></div>
      <div class="mr-a ${cls}">${sign} ${fmtMoney(t.amount)}</div>
    </div>`;
  }).join('');
}

function renderMiniRecommendations(items) {
  const box = $('#mini-recommendations');
  if (!items.length) {
    box.innerHTML = '<div class="empty-state">Hali tavsiyalar yo\'q — "Tavsiyalar" bo\'limida yarating.</div>';
    return;
  }
  box.innerHTML = items.slice(0, 3).map((r) => `
    <div class="mini-row">
      <div><div class="mr-t">${esc(r.title)}</div>
      <div class="mr-s">${r.potential_impact != null ? '+' + fmtMoney(r.potential_impact) + '/oy' : ''}</div></div>
      <span class="prio prio-${esc(r.priority)}">${esc(r.priority)}</span>
    </div>`).join('');
}
/* ---------- score view ---------- */
async function loadScore() {
  try {
    const score = await API.get('/credit-scores/me');
    renderScore(score);
  } catch (err) {
    if (err.status === 404) {
      setGauge(null);
      setRisk(null, '#score-risk', '#score-risk-lg');
      $('#score-model').textContent = 'Ball hali hisoblanmagan';
      $('#score-model-lg').textContent = 'Ball hali hisoblanmagan';
    } else {
      toast(err.message, 'error');
    }
  }
  try {
    const hist = await API.get('/credit-scores/history?limit=12');
    const items = hist.items || [];
    $('#history-empty').classList.toggle('hidden', items.length > 0);
    if (items.length > 1) {
      makeChart('chart-history', {
        type: 'line',
        data: {
          labels: items.slice().reverse().map((i) => i.score_date || fmtDate(i.calculated_at)),
          datasets: [{
            label: 'Kredit ball',
            data: items.slice().reverse().map((i) => i.score),
            borderColor: '#6366f1',
            backgroundColor: 'rgba(99,102,241,0.15)',
            fill: true, tension: 0.35, pointBackgroundColor: '#8b5cf6', pointRadius: 4,
          }],
        },
        options: { ...chartBase(), scales: { x: { grid: { display: false } }, y: { min: 300, max: 850, grid: { color: 'rgba(255,255,255,0.05)' } } } },
      });
    }
  } catch (_) {}
  loadForecast('#forecast-box');
  loadScoreFactors();
  loadSimulator();
}

async function recalculate(event) {
  const btn = event && event.target ? event.target : $('#btn-recalc');
  btn.disabled = true;
  try {
    const score = await API.post('/credit-scores/recalculate');
    renderScore(score);
    toast(`Ball yangilandi: ${score.score} (${RISK_LABELS[score.risk_level] || score.risk_level})`, 'success');
    loadScore();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

/* ---------- score factors + what-if simulator ---------- */
const FACTOR_STATUS_LABELS = { ideal: 'Ideal', good: 'Yaxshi', fair: 'Qoniqarli', poor: 'Past' };

async function loadScoreFactors() {
  const box = $('#factors-list');
  if (!box) return;
  try {
    const data = await API.get('/credit-scores/factors');
    const factors = (data && data.factors) || [];
    if (!factors.length) {
      box.innerHTML = '<div class="empty-state">Faktorlar mavjud emas.</div>';
      return;
    }
    box.innerHTML = factors.map((f) => `
      <div class="fcard-row">
        <div class="fcard-head">
          <span class="fcard-name">${esc(f.label)}</span>
          <span class="fcard-status fstatus-${esc(f.status)}">${FACTOR_STATUS_LABELS[f.status] || esc(f.status)}</span>
        </div>
        <div class="factor-bar"><i style="width:${Math.min(100, f.subscore)}%"></i></div>
        <div class="fcard-desc">${esc(f.description)}</div>
        <div class="fcard-foot">
          <span class="fcard-sub">${f.subscore}/100 · og'irlik ${Math.round(f.weight * 100)}%</span>
          ${f.improvement_potential > 0
            ? `<span class="impact-pill">📈 +${f.improvement_potential} ball</span>`
            : '<span class="pill pill-ok">✅ Yuqori daraja</span>'}
        </div>
        ${f.improvement_potential > 0 ? `<div class="fcard-tip">💡 ${esc(f.tip)}</div>` : ''}
      </div>`).join('');
  } catch (err) {
    box.innerHTML = '<div class="empty-state">Faktorlar yuklanmadi.</div>';
  }
}

let simTimer = null;
async function loadSimulator() {
  const box = $('#sim-controls');
  const result = $('#sim-result');
  if (!box) return;
  try {
    const base = await API.get('/credit-scores/simulate');
    if (base.current_score == null) throw new Error('no-score');
    box.innerHTML = `
      <label class="sim-row">
        <span class="sim-label">Xarajatni kamaytirish</span>
        <input type="range" id="sim-expense" min="-50" max="50" step="5" value="0">
        <span class="sim-val" id="sim-expense-val">0%</span>
      </label>
      <label class="sim-row">
        <span class="sim-label">Daromadni oshirish</span>
        <input type="range" id="sim-income" min="0" max="100" step="5" value="0">
        <span class="sim-val" id="sim-income-val">0%</span>
      </label>
      <label class="sim-row">
        <span class="sim-label">Tejamkorlik darajasi</span>
        <input type="range" id="sim-savings" min="0" max="40" step="5" value="0">
        <span class="sim-val" id="sim-savings-val">0%</span>
      </label>
      <label class="sim-row">
        <span class="sim-label">Jamg'arma maqsad bajarilishi</span>
        <input type="range" id="sim-goal" min="0" max="100" step="5" value="0">
        <span class="sim-val" id="sim-goal-val">0%</span>
      </label>
      <label class="sim-row">
        <span class="sim-label">Tarix chuqurligi (qo'shimcha oy)</span>
        <input type="range" id="sim-history" min="0" max="12" step="1" value="0">
        <span class="sim-val" id="sim-history-val">0 oy</span>
      </label>`;
    ['sim-expense', 'sim-income', 'sim-savings', 'sim-goal', 'sim-history'].forEach((id) => {
      document.getElementById(id).addEventListener('input', onSimInput);
    });
    runSimulator();
  } catch (err) {
    box.innerHTML = '<div class="ai-placeholder">Simulyator yuklanmadi.</div>';
    if (result) result.classList.add('hidden');
  }
}

function onSimInput() {
  const valIds = { 'sim-expense': 'sim-expense-val', 'sim-income': 'sim-income-val', 'sim-savings': 'sim-savings-val', 'sim-goal': 'sim-goal-val', 'sim-history': 'sim-history-val' };
  const valEl = document.getElementById(valIds[this.id]);
  if (valEl) valEl.textContent = this.id === 'sim-history' ? this.value + ' oy' : this.value + '%';
  clearTimeout(simTimer);
  simTimer = setTimeout(runSimulator, 180);
}

async function runSimulator() {
  const result = $('#sim-result');
  if (!result) return;
  const expenseEl = $('#sim-expense');
  const incomeEl = $('#sim-income');
  const savingsEl = $('#sim-savings');
  const goalEl = $('#sim-goal');
  const historyEl = $('#sim-history');
  if (!expenseEl || !incomeEl || !savingsEl || !goalEl || !historyEl) return;
  const q = new URLSearchParams();
  if (Number(expenseEl.value) !== 0) q.set('expense_change_pct', expenseEl.value);
  if (Number(incomeEl.value) !== 0) q.set('income_change_pct', incomeEl.value);
  if (Number(savingsEl.value) !== 0) q.set('savings_rate_pct', savingsEl.value);
  if (Number(goalEl.value) !== 0) q.set('savings_goal_progress_pct', goalEl.value);
  if (Number(historyEl.value) !== 0) q.set('history_months', historyEl.value);
  try {
    const s = await API.get('/credit-scores/simulate' + (q.toString() ? '?' + q.toString() : ''));
    const up = s.estimated_change >= 0;
    result.classList.remove('hidden');
    result.innerHTML = `
      <div class="sim-main">
        <div class="sim-col">
          <div class="sim-label">Hozir</div>
          <div class="sim-score">${s.current_score}</div>
        </div>
        <div class="sim-arrow ${up ? 'sim-up' : 'sim-down'}">${up ? '▲' : '▼'}</div>
        <div class="sim-col">
          <div class="sim-label">Keyin</div>
          <div class="sim-score ${up ? 'sim-up' : 'sim-down'}">${s.simulated_score}</div>
        </div>
      </div>
      <div class="sim-delta ${up ? 'sim-up' : 'sim-down'}">${up ? '+' : ''}${s.estimated_change} ball</div>
      <div class="sim-risk">${RISK_LABELS[s.simulated_risk_level] || s.simulated_risk_level}</div>`;
  } catch (_) {}
}

/* ---------- transactions ---------- */
const TX_STATE = { type: '', search: '' };
let CATEGORIES_CACHE = [];

async function loadTransactions() {
  const q = new URLSearchParams({ limit: '50' });
  if (TX_STATE.type) q.set('transaction_type', TX_STATE.type);
  if (TX_STATE.search) q.set('search', TX_STATE.search);
  try {
    const data = await API.get('/transactions?' + q.toString());
    renderTransactions(data.items || []);
  } catch (err) {
    $('#transactions-list').innerHTML = '<div class="empty-state">Tranzaksiyalar yuklanmadi</div>';
    toast(err.message, 'error');
  }
  if (!CATEGORIES_CACHE.length) loadCategories();
}

async function loadCategories() {
  try {
    const data = await API.get('/categories?limit=200');
    CATEGORIES_CACHE = data.items || [];
    const sel = $('#tx-category');
    CATEGORIES_CACHE.forEach((c) => {
      const opt = document.createElement('option');
      opt.value = c.id;
      opt.textContent = c.name;
      opt.dataset.type = c.category_type;
      sel.appendChild(opt);
    });
  } catch (_) {}
}

function renderTransactions(items) {
  const box = $('#transactions-list');
  if (!items.length) {
    box.innerHTML = '<div class="empty-state">Hech qanday tranzaksiya topilmadi</div>';
    return;
  }
  box.innerHTML = items.map((t) => {
    const cls = t.transaction_type === 'income' ? 'in' : 'out';
    const sign = t.transaction_type === 'income' ? '+' : '−';
    const cat = t.category || (CATEGORIES_CACHE.find((c) => c.id === t.category_id) || {}).name || 'Boshqa';
    return `<div class="tx-row">
      <div class="tx-ico ${cls}">${t.transaction_type === 'income' ? '↑' : '↓'}</div>
      <div class="tx-main">
        <div class="tx-merchant">${esc(t.merchant_name || 'Tranzaksiya')}</div>
        <div class="tx-sub">${fmtDate(t.transaction_date)} · ${esc(cat)}${t.source === 'csv' ? ' · CSV' : ''}</div>
      </div>
      <div class="tx-amount ${cls}">${sign} ${fmtMoney(t.amount)}</div>
      <button class="btn-icon tx-del" title="O'chirish" onclick="deleteTransaction(${t.id})">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/></svg>
      </button>
    </div>`;
  }).join('');
}

async function deleteTransaction(id) {
  if (!confirm('Bu tranzaksiyani o\'chirasizmi?')) return;
  try {
    await API.del('/transactions/' + id);
    toast('Tranzaksiya o\'chirildi', 'success');
    loadTransactions();
  } catch (err) {
    toast(err.message, 'error');
  }
}

function openTxModal() {
  const sel = $('#tx-category');
  const type = $('#tx-type').value;
  sel.innerHTML = '<option value="">(Kategoriyasiz)</option>';
  CATEGORIES_CACHE.filter((c) => c.category_type === type).forEach((c) => {
    const opt = document.createElement('option');
    opt.value = c.id;
    opt.textContent = c.name;
    sel.appendChild(opt);
  });
  $('#tx-form').reset();
  $('#tx-form input[name="transaction_date"]').value = new Date().toISOString().slice(0, 10);
  $('#modal-backdrop').classList.remove('hidden');
}

function closeTxModal() {
  $('#modal-backdrop').classList.add('hidden');
}

async function submitTx(e) {
  e.preventDefault();
  const f = e.target;
  const data = new FormData(f);
  const payload = {
    amount: Number(data.get('amount')),
    transaction_type: data.get('transaction_type'),
    transaction_date: data.get('transaction_date') || new Date().toISOString(),
    merchant_name: data.get('merchant_name'),
    category_id: data.get('category_id') ? Number(data.get('category_id')) : null,
    description: data.get('description') || undefined,
    source: 'manual',
  };
  const btn = $('#tx-submit');
  btn.disabled = true;
  try {
    await API.post('/transactions', payload);
    toast('Tranzaksiya saqlandi ✅', 'success');
    closeTxModal();
    loadTransactions();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}
/* ---------- recommendations ---------- */
async function loadForecast(boxId) {
  const box = $(boxId);
  if (!box) return;
  try {
    const f = await API.get('/recommendations/score-forecast');
    if (!f || f.estimated_improvement == null || f.current_score == null) {
      box.innerHTML = '<div class="ai-placeholder">Bashorat uchun ma\'lumot yetarli emas.</div>';
      return;
    }
    const gains = (f.factor_gains || []).filter((g) => g.points_gain > 0);
    const maxGain = Math.max(1, ...gains.map((g) => g.points_gain));
    box.innerHTML = `
      <div class="forecast-main">
        <div class="fc-col"><div class="fc-label">Hozirgi ball</div>
          <div class="fc-value" style="color:${scoreColor(f.current_score)}">${f.current_score}</div>
          <div class="fc-label">${RISK_LABELS[f.current_risk_level] || esc(f.current_risk_level)}</div></div>
        <div class="fc-arrow">→</div>
        <div class="fc-col"><div class="fc-label">Bashorat ball</div>
          <div class="fc-value" style="color:${scoreColor(f.forecast_score)}">${f.forecast_score}</div>
          <div class="fc-label">${RISK_LABELS[f.forecast_risk_level] || esc(f.forecast_risk_level)}</div></div>
      </div>
      <div style="text-align:center;color:var(--green);font-weight:800;font-size:15px">+${f.estimated_improvement} ball o'sishi kutilmoqda</div>
      ${gains.length ? `<div class="factor-gains">${gains.map((g) => `
        <div class="factor-row"><span class="factor-name">${esc(g.factor)}</span>
          <div class="factor-bar"><i style="width:${Math.max(4, (g.points_gain / maxGain) * 100)}%"></i></div>
          <span class="factor-pts">+${g.points_gain}</span></div>`).join('')}</div>` : ''}`;
  } catch (_) {
    box.innerHTML = '<div class="ai-placeholder">Bashorat hozircha mavjud emas. Avval kredit ballni hisoblang.</div>';
  }
}

async function loadRecommendations() {
  try {
    const data = await API.get('/recommendations?limit=20');
    renderRecommendations(data.items || []);
    (data.items || []).filter((r) => !r.is_read).forEach((r) => {
      API.patch('/recommendations/' + r.id, { is_read: true }).catch(() => {});
    });
  } catch (err) {
    $('#recommendations-list').innerHTML = '<div class="empty-state">Tavsiyalar yuklanmadi</div>';
  }
  loadForecast('#forecast-box-reco');
}

function renderRecommendations(items) {
  const box = $('#recommendations-list');
  if (!items.length) {
    box.innerHTML = '<div class="empty-state">Tavsiyalar yo\'q — yaratish tugmasini bosing.</div>';
    return;
  }
  box.innerHTML = items.map((r) => `
    <div class="reco-item ${r.is_applied ? 'applied' : ''}">
      <div class="reco-head">
        <span class="reco-title">${esc(r.title)}</span>
        <span class="type-tag">${esc(r.recommendation_type)}</span>
        <span class="prio prio-${esc(r.priority)}">${esc(r.priority)}</span>
        ${r.is_applied ? '<span class="type-tag" style="color:var(--green)">✓ bajarildi</span>' : ''}
      </div>
      <p class="reco-desc">${esc(r.description)}</p>
      ${r.potential_impact != null || r.estimated_score_improvement != null ? `<div class="reco-impact">
        ${r.potential_impact != null ? `<span class="impact-pill">💰 +${fmtMoney(r.potential_impact)} /oy</span>` : ''}
        ${r.estimated_score_improvement != null ? `<span class="impact-pill">📈 +${r.estimated_score_improvement} ball</span>` : ''}
      </div>` : ''}
      ${!r.is_applied ? `<div class="reco-foot"><button class="btn btn-ghost" onclick="markApplied(${r.id})">Bajarildi ✓</button></div>` : ''}
    </div>`).join('');
}

async function generateRecommendations() {
  const btn = $('#btn-gen-reco');
  btn.disabled = true;
  try {
    const r = await API.post('/recommendations/generate');
    renderRecommendations(r.items || []);
    loadForecast('#forecast-box-reco');
    toast(`${r.total} ta tavsiya yaratildi`, 'success');
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function markApplied(id) {
  try {
    await API.patch('/recommendations/' + id, { is_applied: true });
    toast('Tavsiya bajarilgan deb belgilandi 🎉', 'success');
    loadRecommendations();
  } catch (err) {
    toast(err.message, 'error');
  }
}
/* ---------- ML / AI ---------- */
async function loadML() {
  try {
    const data = await API.get('/ml/predictions?limit=10');
    const items = data.items || [];
    const box = $('#predictions-list');
    if (!items.length) {
      box.innerHTML = '<div class="empty-state">Bashorat tarixi bo\'sh</div>';
    } else {
      box.innerHTML = items.map((p) => {
        const lowRisk = p.prediction === 'low_risk';
        return `<div class="mini-row">
          <div><div class="mr-t">${lowRisk ? '🟢 Past risk' : '🔴 Yuqori risk'}</div>
          <div class="mr-s">${esc(p.model_version || '—')} · ${fmtDate(p.created_at)}</div></div>
          <div class="mr-a">${p.confidence != null ? p.confidence + '%' : '—'}</div>
        </div>`;
      }).join('');
    }
  } catch (_) {}
  if (CURRENT_USER && CURRENT_USER.role === 'admin') loadModels();
}

function renderPrediction(p, boxId) {
  const box = $(boxId);
  const lowRisk = p.prediction === 'low_risk';
  let pointsHtml = '';
  if (p.scorecard_points) {
    const sp = p.scorecard_points;
    const items = sp.items.map((it) =>
      `<div class="sc-item ${it.points >= 0 ? 'pos' : 'neg'}">
        <span>${esc(it.label || it.feature)}</span><b>${it.points > 0 ? '+' : ''}${it.points}</b>
      </div>`).join('');
    pointsHtml = `<div class="sc-points">
      <div class="sc-title">Nega aynan bu ehtimol? (bazaviy ball ${sp.constant} + omillar)</div>
      <div class="sc-items">${items}</div>
    </div>`;
  }
  box.innerHTML = `<div class="prediction-result ${lowRisk ? '' : 'high-risk'}">
    <div class="prediction-label">${lowRisk ? 'Past risk ehtimoli' : 'Yuqori risk ehtimoli'}</div>
    <div class="prediction-value">${p.confidence != null ? p.confidence + '<span>%</span>' : '—'}</div>
    <div class="prediction-meta">Model: ${esc(p.model_version || '—')} · ${fmtDate(p.created_at)}</div>
    ${pointsHtml}
  </div>`;
}

async function doPredict(boxId) {
  try {
    const p = await API.post('/ml/predict');
    renderPrediction(p, boxId);
    toast('AI bashorat tayyor 🤖', 'success');
    if (boxId === '#ai-result') loadML();
  } catch (err) {
    if (err.status === 409) {
      toast('Hali model o\'qitilmagan — admin "AI tahlil" bo\'limida trening o\'tkazsin', 'info');
    } else {
      toast(err.message, 'error');
    }
  }
}

async function loadModels() {
  try {
    const models = await API.get('/ml/models');
    const box = $('#models-list');
    if (!models.length) {
      box.innerHTML = '<div class="empty-state">Registry bo\'sh — birinchi modelni o\'qiting</div>';
      return;
    }
    const pct = (v) => (v != null ? (Math.round(v * 1000) / 10) + '%' : '—');
    box.innerHTML = models.map((m) => {
      const met = m.metrics || {};
      return `<div class="model-row">
        <div><div class="mv">${esc(m.version)} <span class="type-tag">${esc(m.model_type)}</span></div>
        <div class="mt2">${m.training_rows || 0} satr · ${fmtDate(m.trained_at)}</div></div>
        <div class="metrics">
          <span class="metric-pill">acc ${pct(met.accuracy)}</span>
          <span class="metric-pill">f1 ${pct(met.f1)}</span>
          ${met.roc_auc != null ? `<span class="metric-pill">auc ${pct(met.roc_auc)}</span>` : ''}
          ${met.ks != null ? `<span class="metric-pill">ks ${(Math.round(met.ks * 1000) / 1000)}</span>` : ''}
          ${met.iv && met.iv.length ? `<span class="metric-pill">iv ${met.iv[0].iv}</span>` : ''}
        </div>
      </div>`;
    }).join('');
  } catch (_) {}
}

async function loadDrift() {
  const box = $('#drift-result');
  const btn = $('#btn-drift');
  btn.disabled = true;
  btn.textContent = 'Hisoblanmoqda...';
  try {
    const d = await API.get('/ml/drift');
    const badge = { good: ['✅', 'drift-good'], monitor: ['⚠️', 'drift-monitor'], action: ['🔴', 'drift-action'] }[d.status] || ['—', ''];
    box.innerHTML = `<div class="drift-box">
      <div>${badge[0]} <b class="${badge[1]}">PSI ${d.psi}</b> — holat: <b class="${badge[1]}">${d.status}</b>
      <span class="mt2" style="display:inline-block;margin-left:8px">(${esc(d.version)} · ${d.scored_rows} foydalanuvchi, bazaviy ${d.training_rows} satr)</span></div>
      <div class="sc-items" style="margin-top:10px">
        ${d.bins.map((b) => `<div class="sc-item"><span>band ${b.min != null ? Math.round(b.min * 1000) / 1000 : '—'}…${b.max != null ? Math.round(b.max * 1000) / 1000 : '—'}</span><b>${Math.round(b.actual * 1000) / 10}%</b></div>`).join('')}
      </div>
    </div>`;
  } catch (err) {
    box.innerHTML = `<div class="drift-box" style="color:var(--red)">${esc(err.message || 'Drift hisoblab bo\u2019lmadi')}</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = '📉 Drift tekshirish (PSI)';
  }
}

async function doTrain(type) {
  if (!confirm(`"${type}" modelini o'qitishni boshlaysizmi? Bir necha soniya vaqt olishi mumkin.`)) return;
  const btn = document.querySelector(`[data-train="${type}"]`);
  btn.disabled = true;
  btn.textContent = "O'qitilmoqda...";
  try {
    const r = await API.post('/ml/train?model_type=' + type);
    const m = r.metrics || {};
    $('#train-result').innerHTML = `<div style="color:var(--green);font-weight:700">✅ ${r.version} (${esc(r.model_type)}) tayyor — acc ${m.accuracy != null ? Math.round(m.accuracy * 1000) / 10 : '—'}%, f1 ${m.f1 != null ? Math.round(m.f1 * 1000) / 10 : '—'}%, ${r.training_rows} satr.</div>`;
    toast(`${r.version} o'qitildi va registryga qo'shildi`, 'success');
    loadModels();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = type;
  }
}
/* ---------- profile ---------- */
async function loadProfile() {
  try {
    const u = await API.get('/users/me');
    $('#profile-details').innerHTML = `
      <div class="pf-item"><span>Telefon</span><b>${esc(u.phone)}</b></div>
      <div class="pf-item"><span>Email</span><b>${esc(u.email)}</b></div>
      <div class="pf-item"><span>Tug'ilgan sana</span><b>${esc(u.birth_date)}</b></div>
      <div class="pf-item"><span>Pasport</span><b>${esc(u.passport_number)}</b></div>
      <div class="pf-item"><span>Oylik daromad</span><b>${fmtMoney(u.monthly_income)}</b></div>
      <div class="pf-item"><span>Ish holati</span><b>${EMPLOYMENT_LABELS[u.employment_status] || esc(u.employment_status)}</b></div>
      <div class="pf-item"><span>Rol</span><b>${esc(u.role)}</b></div>
      <div class="pf-item"><span>Ro'yxatdan o'tgan</span><b>${fmtDate(u.created_at)}</b></div>`;
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ---------- events + boot ---------- */
function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

function init() {
  $$('.auth-tabs .tab').forEach((tab) => tab.addEventListener('click', () => {
    $$('.auth-tabs .tab').forEach((x) => x.classList.remove('active'));
    tab.classList.add('active');
    $('#login-form').classList.toggle('hidden', tab.dataset.authTab !== 'login');
    $('#register-form').classList.toggle('hidden', tab.dataset.authTab !== 'register');
  }));

  $$('.chip[data-demo]').forEach((chip) => chip.addEventListener('click', () => {
    $('#login-email').value = chip.dataset.demo;
    $('#login-password').value = 'Demo1234!';
    toast('Demo hisob to\'ldirildi — "Kirish" tugmasini bosing', 'info');
  }));

  $('#login-form').addEventListener('submit', submitLogin);
  $('#register-form').addEventListener('submit', submitRegister);
  $('#logout-btn').addEventListener('click', logout);

  $$('.nav-item').forEach((n) => n.addEventListener('click', (e) => {
    e.preventDefault();
    switchView(n.dataset.view);
  }));

  $('#btn-recalc').addEventListener('click', recalculate);
  $('#btn-recalc-lg').addEventListener('click', recalculate);
  $('#btn-predict').addEventListener('click', () => doPredict('#ai-result'));
  $('#btn-predict-lg').addEventListener('click', () => doPredict('#ai-result-lg'));
  $('#btn-gen-reco').addEventListener('click', generateRecommendations);

  $('#btn-add-tx').addEventListener('click', openTxModal);
  $('#modal-close').addEventListener('click', closeTxModal);
  $('#modal-cancel').addEventListener('click', closeTxModal);
  $('#modal-backdrop').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeTxModal(); });
  $('#tx-form').addEventListener('submit', submitTx);
  $('#tx-type').addEventListener('change', () => {
    const sel = $('#tx-category');
    sel.innerHTML = '<option value="">(Kategoriyasiz)</option>';
    CATEGORIES_CACHE.filter((c) => c.category_type === $('#tx-type').value).forEach((c) => {
      const opt = document.createElement('option');
      opt.value = c.id;
      opt.textContent = c.name;
      sel.appendChild(opt);
    });
  });
  $('#tx-type-filter').addEventListener('change', (e) => { TX_STATE.type = e.target.value; loadTransactions(); });
  $('#tx-search').addEventListener('input', debounce((e) => { TX_STATE.search = e.target.value.trim(); loadTransactions(); }, 350));

  $$('[data-train]').forEach((b) => b.addEventListener('click', () => doTrain(b.dataset.train)));
  const driftBtn = $('#btn-drift');
  if (driftBtn) driftBtn.addEventListener('click', loadDrift);

  const themeToggle = $('#theme-toggle');
  if (themeToggle) themeToggle.addEventListener('click', toggleTheme);
  const themeToggleAuth = $('#theme-toggle-auth');
  if (themeToggleAuth) themeToggleAuth.addEventListener('click', toggleTheme);
  const themeToggleProfile = $('#theme-toggle-profile');
  if (themeToggleProfile) themeToggleProfile.addEventListener('click', toggleTheme);
  $$('[data-theme-option]').forEach((b) => b.addEventListener('click', () => setTheme(b.dataset.themeOption)));

  const btnSmsPreview = $('#btn-sms-preview');
  if (btnSmsPreview) btnSmsPreview.addEventListener('click', previewSMS);
  const btnSmsParse = $('#btn-sms-parse');
  if (btnSmsParse) btnSmsParse.addEventListener('click', parseSMS);
  const btnCalcZakat = $('#btn-calc-zakat');
  if (btnCalcZakat) btnCalcZakat.addEventListener('click', loadZakat);

  /* Debts: create modal + filters */
  const btnAddDebt = $('#btn-add-debt');
  if (btnAddDebt) btnAddDebt.addEventListener('click', openDebtModal);
  $('#debt-modal-close').addEventListener('click', closeDebtModal);
  $('#debt-modal-cancel').addEventListener('click', closeDebtModal);
  $('#debt-form').addEventListener('submit', submitDebt);
  $('#debt-modal-backdrop').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeDebtModal(); });
  const debtDirFilter = $('#debt-direction-filter');
  if (debtDirFilter) debtDirFilter.addEventListener('change', (e) => { DEBT_STATE.direction = e.target.value; loadDebts(); });
  const debtStatusFilter = $('#debt-status-filter');
  if (debtStatusFilter) debtStatusFilter.addEventListener('change', (e) => { DEBT_STATE.status = e.target.value; loadDebts(); });

  /* Savings goals: create modal */
  const btnAddSavings = $('#btn-add-savings');
  if (btnAddSavings) btnAddSavings.addEventListener('click', openGoalModal);
  $('#goal-modal-close').addEventListener('click', closeGoalModal);
  $('#goal-modal-cancel').addEventListener('click', closeGoalModal);
  $('#goal-form').addEventListener('submit', submitGoal);
  $('#goal-modal-backdrop').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeGoalModal(); });

  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => {
      if (THEME_LS.get() === 'system') applyTheme('system');
    });
  }

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { closeTxModal(); closeDebtModal(); closeGoalModal(); }
  });
}

/* ---------- DEBTS ---------- */
const DEBT_STATE = { direction: '', status: '' };

async function loadDebts() {
  try {
    const params = new URLSearchParams();
    if (DEBT_STATE.direction) params.set('direction', DEBT_STATE.direction);
    if (DEBT_STATE.status) params.set('status', DEBT_STATE.status);
    const qs = params.toString();
    const [summary, debts] = await Promise.all([
      API.get('/debts/summary').catch(() => null),
      API.get('/debts' + (qs ? '?' + qs : '')).catch(() => []),
    ]);
    renderDebtsSummary(summary);
    renderDebtsList((debts && debts.items) || []);
  } catch (err) {
    toast(err.message, 'error');
  }
}

function renderDebtsSummary(s) {
  const box = $('#debts-summary-box');
  if (!box) return;
  if (!s) { box.innerHTML = '<div class="empty-state">Qarzlar ma\'lumoti yo\'q</div>'; return; }
  box.innerHTML = `
    <div class="mini-row"><span>Men olgan qarzlar:</span><b style="color:var(--red)">${fmtMoney(s.total_borrowed)}</b></div>
    <div class="mini-row"><span>Men bergan qarzlar:</span><b style="color:var(--green)">${fmtMoney(s.total_lent)}</b></div>
    <div class="mini-row"><span>To'lashim kerak (qoldiq):</span><b style="color:var(--red)">${fmtMoney(s.total_payable)}</b></div>
    <div class="mini-row"><span>Olishim kerak (qoldiq):</span><b style="color:var(--green)">${fmtMoney(s.total_receivable)}</b></div>
    <div class="mini-row"><span>Faol / Muddati o'tgan / To'langan:</span><b>${s.active_count} / ${s.overdue_count} / ${s.paid_count}</b></div>
  `;
}

function renderDebtsList(items) {
  const box = $('#debts-list');
  if (!box) return;
  if (!items || !items.length) { box.innerHTML = '<div class="empty-state">Qarzlar yo\'q</div>'; return; }
  box.innerHTML = items.map((d) => {
    const dir = d.direction === 'borrowed' ? 'Men olgan' : 'Men bergan';
    const badge = d.status === 'paid'
      ? '<span class="pill pill-ok">To\'langan</span>'
      : d.status === 'overdue'
        ? '<span class="pill pill-bad">Muddati o\'tgan</span>'
        : '<span class="pill">Faol</span>';
    return `
      <div class="mini-row">
        <div>
          <div class="mr-t">${esc(d.counterparty)} <span class="muted">(${dir})</span></div>
          <div class="mr-s">${d.due_date ? 'Muddat: ' + esc(d.due_date) : 'Muddatsiz'} · ${badge}</div>
        </div>
        <div class="mr-a" style="text-align:right">
          <div>${fmtMoney(d.remaining)}</div>
          ${d.status !== 'paid' ? `<button class="btn btn-outline btn-sm" onclick="payDebt(${d.id})">To'lash</button>` : ''}
        </div>
      </div>
    `;
  }).join('');
}

function openDebtModal() {
  $('#debt-form').reset();
  $('#debt-modal-backdrop').classList.remove('hidden');
}

function closeDebtModal() {
  $('#debt-modal-backdrop').classList.add('hidden');
}

async function submitDebt(e) {
  e.preventDefault();
  const data = new FormData(e.target);
  const payload = {
    direction: data.get('direction'),
    counterparty: data.get('counterparty'),
    amount: Number(data.get('amount')),
    due_date: data.get('due_date') || undefined,
    description: data.get('description') || undefined,
  };
  const btn = $('#debt-submit');
  btn.disabled = true;
  try {
    await API.post('/debts', payload);
    toast('Qarz saqlandi ✅', 'success');
    closeDebtModal();
    loadDebts();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function payDebt(id) {
  const raw = prompt('To\'lov summasi (so\'m):');
  if (raw === null || raw.trim() === '') return;
  const amount = Number(raw);
  if (!isFinite(amount) || amount <= 0) { toast('To\'g\'ri summa kiriting', 'error'); return; }
  try {
    await API.post(`/debts/${id}/pay`, { amount });
    toast('To\'lov qabul qilindi ✅', 'success');
    loadDebts();
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ---------- SAVINGS / CREDIT BUILDER ---------- */
async function loadSavings() {
  try {
    const [summary, goals] = await Promise.all([
      API.get('/savings/goals/summary').catch(() => null),
      API.get('/savings/goals').catch(() => []),
    ]);
    renderSavingsSummary(summary);
    renderSavingsGoals((goals && goals.items) || []);
  } catch (err) {
    toast(err.message, 'error');
  }
}

function renderSavingsSummary(s) {
  const box = $('#savings-summary-box');
  if (!box) return;
  if (!s) { box.innerHTML = '<div class="empty-state">Jamg\'arma ma\'lumoti yo\'q</div>'; return; }
  box.innerHTML = `
    <div class="mini-row"><span>Jami yig'ilgan:</span><b style="color:var(--green)">${fmtMoney(s.total_saved)}</b></div>
    <div class="mini-row"><span>Jami maqsad summasi:</span><b>${fmtMoney(s.total_target)}</b></div>
    <div class="mini-row"><span>O'rtacha bajarilish:</span><b>${Math.round((s.overall_progress || 0) * 100)}%</b></div>
  `;
}

function renderSavingsGoals(items) {
  const box = $('#savings-list');
  if (!box) return;
  if (!items || !items.length) { box.innerHTML = '<div class="empty-state">Maqsadlar yo\'q</div>'; return; }
  box.innerHTML = items.map((g) => {
    const pct = Math.min(100, Math.round((g.current_amount / g.target_amount) * 100));
    const badge = g.status === 'completed'
      ? '<span class="pill pill-ok">Yakunlangan</span>'
      : g.status === 'paused'
        ? '<span class="pill">Pauza</span>'
        : '<span class="pill">Faol</span>';
    return `
      <div class="mini-row" style="flex-direction:column;align-items:stretch">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span class="mr-t">${esc(g.title)} ${badge}</span>
          <div style="text-align:right">
            <b class="mr-a">${fmtMoney(g.current_amount)} / ${fmtMoney(g.target_amount)}</b>
            ${g.status !== 'completed' ? `<button class="btn btn-outline btn-sm" style="margin-left:8px" onclick="contributeGoal(${g.id})">To'ldirish</button>` : ''}
          </div>
        </div>
        <div style="background:var(--surface-2);height:6px;border-radius:4px;overflow:hidden;margin-top:6px">
          <div style="background:var(--accent);height:100%;width:${pct}%"></div>
        </div>
      </div>
    `;
  }).join('');
}

function openGoalModal() {
  $('#goal-form').reset();
  $('#goal-modal-backdrop').classList.remove('hidden');
}

function closeGoalModal() {
  $('#goal-modal-backdrop').classList.add('hidden');
}

async function submitGoal(e) {
  e.preventDefault();
  const data = new FormData(e.target);
  const payload = {
    title: data.get('title'),
    target_amount: Number(data.get('target_amount')),
    monthly_target: data.get('monthly_target') ? Number(data.get('monthly_target')) : undefined,
    deadline: data.get('deadline') || undefined,
  };
  const btn = $('#goal-submit');
  btn.disabled = true;
  try {
    await API.post('/savings/goals', payload);
    toast('Jamg\'arma maqsadi saqlandi ✅', 'success');
    closeGoalModal();
    loadSavings();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

async function contributeGoal(id) {
  const raw = prompt('Maqsadga qancha qo\'shasiz (so\'m):');
  if (raw === null || raw.trim() === '') return;
  const amount = Number(raw);
  if (!isFinite(amount) || amount <= 0) { toast('To\'g\'ri summa kiriting', 'error'); return; }
  try {
    await API.post(`/savings/goals/${id}/contribute`, { amount });
    toast('Maqsad to\'ldirildi ✅', 'success');
    loadSavings();
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ---------- SMS IMPORT ---------- */
async function loadSMS() {}

async function previewSMS() {
  const input = $('#sms-text-input');
  if (!input) return;
  const text = input.value.trim();
  if (!text) { toast('SMS matnini kiriting', 'info'); return; }
  try {
    const res = await API.post('/sms/parse-preview', { text });
    const box = $('#sms-parse-result');
    if (!res.parsed) { box.innerHTML = `<div class="empty-state" style="color:var(--red)">${esc(res.message || 'Parse qilib bo\'lmadi')}</div>`; return; }
    const p = res.parsed;
    box.innerHTML = `
      <div class="mini-list">
        <div class="mini-row"><span>Summa:</span><b>${fmtMoney(p.amount)} ${esc(p.currency)}</b></div>
        <div class="mini-row"><span>Tur:</span><b>${p.transaction_type === 'income' ? 'Kirim' : 'Chiqim'}</b></div>
        <div class="mini-row"><span>Merchant:</span><b>${esc(p.merchant_name || '—')}</b></div>
        <div class="mini-row"><span>Provayder:</span><b>${esc(p.provider || '—')}</b></div>
      </div>
    `;
    toast('SMS mos keldi ✨', 'success');
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function parseSMS() {
  const input = $('#sms-text-input');
  if (!input) return;
  const text = input.value.trim();
  if (!text) { toast('SMS matnini kiriting', 'info'); return; }
  try {
    const res = await API.post('/sms/parse', { text });
    if (res.success) {
      toast('Tranzaksiya muvaffaqiyatli saqlandi! 🎉', 'success');
      input.value = '';
      $('#sms-parse-result').innerHTML = '<div class="ai-placeholder">SMS saqlandi! Yangi SMS kiritishingiz mumkin</div>';
    } else {
      toast(res.message || 'Xatolik', 'error');
    }
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* ---------- ZAKAT CALCULATOR ---------- */
async function loadZakat() {
  try {
    const res = await API.get('/zakat/calculate');
    const box = $('#zakat-result-box');
    if (!box) return;
    box.innerHTML = `
      <div class="mini-list">
        <div class="mini-row"><span>Jami aktivlar:</span><b>${fmtMoney(res.total_assets)}</b></div>
        <div class="mini-row"><span>Jami qarzlar:</span><b style="color:var(--red)">${fmtMoney(res.total_debts)}</b></div>
        <div class="mini-row"><span>Sof aktivlar:</span><b style="color:var(--accent)">${fmtMoney(res.net_assets)}</b></div>
        <div class="mini-row"><span>Nisob miqdori (85g oltin):</span><b>${fmtMoney(res.nisab_amount)}</b></div>
        <div class="mini-row"><span>Nisobga yetdimi?:</span><b>${res.nisab_met ? 'Ha ✅' : 'Yo\'q ❌'}</b></div>
        <div class="mini-row" style="background:rgba(52,211,153,0.12)">
          <span>To'lanadigan Zakot (2.5%):</span>
          <b style="font-size:16px;color:var(--green)">${fmtMoney(res.zakat_amount)}</b>
        </div>
        ${res.nisab_met ? '' : '<div class="mini-row"><span>Izoh:</span><b style="font-weight:500;color:var(--muted)">Nisobga yetilmagan — 2.5% miqdori faqat ma\'lumot uchun ko\'rsatilmoqda</b></div>'}
      </div>
    `;
  } catch (err) {
    toast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  applyTheme(THEME_LS.get());
  setLanguage(LANG_LS.get());
  init();
  if (!TOKENS.access) return;
  API.get('/auth/me')
    .then((me) => {
      renderUserChip(me);
      return API.get('/users/me/preferences').catch(() => null);
    })
    .then((prefs) => {
      if (prefs) {
        if (prefs.theme) {
          THEME_LS.set(prefs.theme);
          applyTheme(prefs.theme);
        }
        if (prefs.language) {
          LANG_LS.set(prefs.language);
          setLanguage(prefs.language);
        }
      }
      $('#view-auth').classList.add('hidden');
      $('#view-shell').classList.remove('hidden');
      switchView('dashboard');
    })
    .catch(() => handleSessionExpired());
});







