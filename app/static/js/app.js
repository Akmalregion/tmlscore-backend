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
/* API "recent transactions" lists newest-first; the UI shows them oldest → newest
   so the most recent transaction appears at the END of the list (statement style). */
const txnChronological = (items) => items.slice().reverse();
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

/* ---------- public-launch metadata (/meta) ---------- */
/* Phase 7: the SPA adapts itself to the deployment via the auth-free /meta
   endpoint instead of baking demo/collect-passport decisions into static
   assets. If the fetch fails (offline / proxy / older backend), the defaults
   match the closed-beta behaviour so nothing silently breaks. */
const META = {
  app_env: 'development',
  demo_mode: true,
  collect_passport: true,
  support_email: '',
};

async function loadMeta() {
  try {
    const m = await API.get('/meta');
    META.app_env = m.app_env || META.app_env;
    META.demo_mode = m.demo_mode !== false;
    META.collect_passport = m.collect_passport !== false;
    META.support_email = m.support_email || '';
  } catch (_) {
    /* defaults stand */
  }
  applyMetaUi();
}

function applyMetaUi() {
  // Demo chips are dev/eval only — hidden on public deployments.
  if (!META.demo_mode) {
    const demoHint = $('#demo-hint');
    if (demoHint) demoHint.classList.add('hidden');
  }
  // v1 public-launch PII policy: no passport collection -> hide the field.
  if (!META.collect_passport) {
    const passportField = $('#passport-field');
    if (passportField) passportField.classList.add('hidden');
  }
  // "Closed beta" wording is wrong on a public deployment.
  if (META.app_env === 'production') {
    const betaBanner = $('#beta-banner');
    if (betaBanner) betaBanner.classList.add('hidden');
    $$('.beta-note').forEach((n) => n.classList.add('hidden'));
  }
  // Support contact from config, shown in the auth legal footer.
  const supportEl = $('#auth-support-email');
  if (supportEl) supportEl.textContent = META.support_email ? ' · ' + META.support_email : '';
}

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
    refreshNotifBadge();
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
    passport_number: META.collect_passport ? data.get('passport_number').trim() : undefined,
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
    'financial-profile': 'Moliyaviy profil',
    health: 'Moliyaviy salomatlik',
    report: 'Moliyaviy hisobot',
    disputes: 'Nizolar',
    transactions: 'Tranzaksiyalar',
    cards: 'Mening kartalarim',
    budgets: 'Byudjetlar',
    loans: 'Kredit imkoniyati',
    debts: 'Qarzlar monitoringi',
    savings: 'Credit Builder & Jamg\'arma',
    sms: 'SMS Import',
    zakat: 'Zakot hisobi',
    islamic: 'Islomiy moliya',
    recommendations: 'Tavsiyalar',
    ml: 'AI tahlil',
    security: 'Xavfsizlik',
    profile: 'Profil',
  },
  ru: {
    dashboard: 'Главная страница',
    score: 'Кредитный балл',
    'financial-profile': 'Финансовый профиль',
    health: 'Финансовое здоровье',
    report: 'Финансовый отчёт',
    disputes: 'Споры',
    transactions: 'Транзакции',
    cards: 'Мои карты',
    budgets: 'Бюджеты',
    loans: 'Кредитная возможность',
    debts: 'Мониторинг долгов',
    savings: 'Credit Builder и Накопления',
    sms: 'SMS Импорт',
    zakat: 'Расчет Заката',
    islamic: 'Исламские финансы',
    recommendations: 'Рекомендации',
    ml: 'AI Аналитика',
    security: 'Безопасность',
    profile: 'Профиль',
  },
  en: {
    dashboard: 'Dashboard',
    score: 'Credit Score',
    'financial-profile': 'Financial Profile',
    health: 'Financial Health',
    report: 'Financial Report',
    disputes: 'Disputes',
    transactions: 'Transactions',
    cards: 'My Cards',
    budgets: 'Budgets',
    loans: 'Loan Eligibility',
    debts: 'Debt Tracker',
    savings: 'Credit Builder & Savings',
    sms: 'SMS Import',
    zakat: 'Zakat Calculator',
    islamic: 'Islamic Finance',
    recommendations: 'Recommendations',
    ml: 'AI Analytics',
    security: 'Security',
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
  'financial-profile': loadFinancialProfile,
  health: loadHealth,
  report: loadReport,
  disputes: loadDisputes,
  transactions: loadTransactions,
  cards: loadCards,
  budgets: loadBudgets,
  loans: loadLoans,
  debts: loadDebts,
  savings: loadSavings,
  sms: loadSMS,
  zakat: loadZakat,
  islamic: loadIslamic,
  recommendations: loadRecommendations,
  ml: loadML,
  security: loadSecurity,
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
  const [summary, monthly, cats, score, recs, tx, nw] = await Promise.allSettled([
    API.get('/dashboard/summary'),
    API.get('/dashboard/monthly?months=6'),
    API.get('/dashboard/categories?transaction_type=expense&limit=8'),
    API.get('/credit-scores/me'),
    API.get('/recommendations?limit=3'),
    API.get('/transactions?limit=5'),
    API.get('/net-worth'),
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

  if (nw.status === 'fulfilled') {
    const w = nw.value;
    $('#stat-nw').textContent = fmtMoney(w.net_worth);
    $('#stat-nw-sub').textContent = `${fmtNum(w.total_assets)} aktiv / ${fmtNum(w.total_liabilities)} qarz`;
  } else if (nw.reason && nw.reason.status !== 401) {
    $('#stat-nw').textContent = '—';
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
    setScoreEmpty(true);
  }

  if (tx.status === 'fulfilled') {
    renderMiniTransactions(txnChronological(tx.value.items || []));
  } else {
    $('#mini-transactions').innerHTML = '<div class="empty-state">Tranzaksiyalar yuklanmadi</div>';
  }

  if (recs.status === 'fulfilled') {
    renderMiniRecommendations(recs.value.items || []);
  } else {
    $('#mini-recommendations').innerHTML = '<div class="empty-state">Tavsiyalar yo\'q</div>';
  }

  maybeShowOnboarding(summary, score);
}

/* Phase 6: short checklist for a fresh user (no transactions AND/OR no score yet). */
function maybeShowOnboarding(summary, score) {
  const card = $('#onboarding-card');
  if (!card) return;
  const hasTx = summary.status === 'fulfilled' && summary.value && (summary.value.count || 0) > 0;
  const hasScore = score.status === 'fulfilled';
  card.classList.toggle('hidden', hasTx && hasScore);
}

function renderScore(s) {
  setScoreEmpty(!s || s.score == null);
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

/* Ball tarixidan qisqa trend izohi (P2 #1): so'nggi 3 ta o'lchov bo'yicha. */
function updateScoreTrend(items) {
  const note = $('#score-trend-note');
  if (!note) return;
  if (!items || items.length < 2) { note.classList.add('hidden'); note.textContent = ''; return; }
  const scores = items.slice().reverse().map((i) => Number(i.score)).filter((n) => isFinite(n));
  if (scores.length < 2) { note.classList.add('hidden'); note.textContent = ''; return; }
  const last = scores[scores.length - 1];
  const prev = scores[scores.length - 2];
  const first = scores[0];
  const delta = last - prev;
  const overall = last - first;
  const deltaText = delta > 0 ? `+${delta}` : String(delta);
  const overallText = overall > 0 ? `+${overall}` : String(overall);
  let trend = '';
  if (delta > 0) trend = `📈 Ball ${deltaText} ballga o'sdi (oxirgi o'lchov)`;
  else if (delta < 0) trend = `📉 Ball ${deltaText} ballga kamaydi (oxirgi o'lchov)`;
  else trend = '➡️ Ball o\'zgarmadi (oxirgi o\'lchov)';
  note.textContent = `${trend} · Oxirgi 3 o'lchov bo'yicha umumiy: ${overallText} ball.`;
  note.classList.remove('hidden');
}

/* Ball darajalari (300–850) — ta'lim bloki (P2 #1). */
const SCORE_BANDS = [
  { min: 720, max: 900, label: 'Eng yaxshi', color: '#34d399', desc: 'Kuchli kredit tarixi — ma\'qullash ehtimoli juda yuqori.' },
  { min: 640, max: 719, label: 'Yaxshi', color: '#a3e635', desc: 'Ishonchli qarz oluvchi — ko\'pchilik takliflar ochiq.' },
  { min: 560, max: 639, label: 'Qoniqarli', color: '#fbbf24', desc: 'O\'rta daraja — shartlar turlicha bo\'lishi mumkin.' },
  { min: 400, max: 559, label: 'Past', color: '#fb923c', desc: 'Xavf yuqoriroq — avval ballni oshirish tavsiya.' },
  { min: 300, max: 399, label: 'Juda past', color: '#f87171', desc: 'Qarz tarixi hali shakllanmagan — asosiy e\'tibor uni qurishga.' },
];

function renderScoreBands(score) {
  const box = $('#score-bands');
  if (!box) return;
  const hasScore = score != null;
  box.innerHTML = SCORE_BANDS.map((b) => {
    const inBand = hasScore && score >= b.min && score <= b.max;
    const mark = inBand ? '<span class="pill pill-ok">Sizning darajangiz</span>' : '';
    return `<div class="mini-row ${inBand ? 'band-active' : ''}" style="border-left:4px solid ${b.color}">
      <div>
        <div class="mr-t">${b.min}–${b.max} · ${b.label}</div>
        <div class="mr-s">${esc(b.desc)}</div>
      </div>
      ${mark}
    </div>`;
  }).join('');
}

function renderMiniTransactions(items) {
  const box = $('#mini-transactions');
  if (!items.length) {
    box.innerHTML = `<div class="empty-state">Tranzaksiyalar yo'q — <a href="#" onclick="switchView('transactions');return false;">birinchi tranzaksiyani qo'shing</a> (yoki CSV import).</div>`;
    return;
  }
  // items arrive via txnChronological() → newest at the END of the array, so we
  // take the LAST 5 (the most recent ones) and show them oldest → newest, with
  // the most recent transaction at the bottom of the list.
  box.innerHTML = items.slice(-5).map((t) => {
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
    renderScoreBands(score.score);
  } catch (err) {
    if (err.status === 404) {
      setGauge(null);
      setRisk(null, '#score-risk', '#score-risk-lg');
      $('#score-model').textContent = 'Ball hali hisoblanmagan';
      $('#score-model-lg').textContent = 'Ball hali hisoblanmagan';
      renderScoreBands(null);
    } else {
      toast(err.message, 'error');
    }
  }
  try {
    const hist = await API.get('/credit-scores/history?limit=12');
    const items = hist.items || [];
    updateScoreTrend(items);
    renderScoreHistory(items);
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
  loadScoreChange();
  loadScoreMLSecondary();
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

/* Phase 6: show/hide the "ball hali hisoblanmagan" empty-state in the score hero. */
function setScoreEmpty(show) {
  const el = $('#score-empty');
  if (el) el.classList.toggle('hidden', !show);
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
    // Weakest first, so the biggest opportunity is on top (P3 #1).
    const ordered = factors.slice().sort((a, b) => a.subscore - b.subscore);
    box.innerHTML = ordered.map((f) => `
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
    // Phase 3 explainability: summary paragraph + checklist + ranking.
    renderScoreSummary(data.summary, data.checklist);
    renderScoreChecklist(data.checklist || []);
    renderScoreRanking(data.weakest_to_strongest || [], factors);
  } catch (err) {
    box.innerHTML = '<div class="empty-state">Faktorlar yuklanmadi.</div>';
  }
}

/* One plain-language paragraph explaining the score (no LLM). */
function renderScoreSummary(summary, checklist) {
  const el = $('#score-summary');
  if (!el) return;
  if (!summary) { el.classList.add('hidden'); return; }
  el.classList.remove('hidden');
  const count = (checklist || []).length;
  el.textContent = summary + (count ? ` · ${count} ta tavsiya quyida.` : '');
}

/* Actionable "Nima qilish kerak?" checklist from the weak factors (P3 #1). */
function renderScoreChecklist(items) {
  const box = $('#score-checklist');
  if (!box) return;
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty-state">Barcha faktorlar yaxshi darajada 🎉 Rejali to\'lovlarni davom ettiring — ball o\'z-o\'zidan saqlanadi.</div>';
    return;
  }
  box.innerHTML = items.map((item) => `
    <div class="checklist-item">
      <div class="checklist-head">
        <span class="checklist-title">${esc(item.label)}</span>
        ${item.improvement_potential > 0
          ? `<span class="checklist-gain">+${item.improvement_potential} ball</span>`
          : '<span class="checklist-gain">tartibda</span>'}
      </div>
      <div class="checklist-tip">💡 ${esc(item.tip)}</div>
    </div>`).join('');
}

/* Weakest → strongest factor ranking (P3 #1). */
function renderScoreRanking(keys, factors) {
  const box = $('#score-ranking');
  if (!box) return;
  const byKey = {};
  (factors || []).forEach((f) => { byKey[f.key] = f; });
  if (!keys || !keys.length) {
    box.innerHTML = '<div class="empty-state">Reyting hali mavjud emas.</div>';
    return;
  }
  box.innerHTML = keys.map((key, idx) => {
    const f = byKey[key];
    if (!f) return '';
    const status = f.status || '';
    return `<div class="mini-row">
      <div class="rank-chip">
        <span class="rank-idx">${idx + 1}</span>
        <div>
          <div class="mr-t">${esc(f.label || key)}</div>
          <div class="mr-s">${f.subscore}/100</div>
        </div>
      </div>
      <span class="fcard-status fstatus-${esc(status)}">${FACTOR_STATUS_LABELS[status] || esc(status)}</span>
    </div>`;
  }).join('');
}

/* Ball tarixi ro'yxati: har bir o'lchov va oldingisiga nisbatan o'zgarish. */
function renderScoreHistory(items) {
  const box = $('#history-list');
  if (!box) return;
  if (!items || !items.length) { box.innerHTML = ''; return; }
  box.innerHTML = items.map((item, i) => {
    const older = items[i + 1];
    let delta;
    if (!older) {
      delta = '<span class="mr-a">boshlang\'ich</span>';
    } else {
      const d = item.score - older.score;
      delta = d > 0
        ? `<span class="mr-a in">▲ +${d}</span>`
        : d < 0
          ? `<span class="mr-a out">▼ ${d}</span>`
          : '<span class="mr-a">• 0</span>';
    }
    return `<div class="mini-row">
      <div>
        <div class="mr-t">${item.score} ball</div>
        <div class="mr-s">${item.score_date || fmtDate(item.calculated_at)}</div>
      </div>
      ${delta}
    </div>`;
  }).join('');
}

/* ---------- financial profile (Phase 2.2 — UI for GET /financial-profile) ---------- */
const INCOME_BASIS_LABELS = { observed: 'Kuzatilgan', declared: "E'lon qilingan", none: 'Aniqlanmagan' };

/* Decimal-as-string qiymatlarni % ga aylantirish (frontend fmtMoney kabi Number() orqali). */
function fmtPct(v) {
  if (v == null || !isFinite(Number(v))) return '—';
  return (Number(v) * 100).toFixed(1) + '%';
}

function fmtMoneyOrDash(v) {
  if (v == null) return '—';
  return fmtMoney(v);
}

/* [qiymat, kalit] juftliklari → .kv-row bloklari (report/hisobot uslubi). */
function fpKvRows(rows) {
  return rows.map(([v, k]) =>
    `<div class="kv-row"><span class="kv-key">${k}</span><span class="kv-val">${v}</span></div>`).join('');
}

function renderFinancialProfile(p) {
  /* Score snapshot chip + "Batafsil" havolasi. */
  const chip = $('#fp-score-snapshot');
  if (chip) {
    const s = p.score || {};
    if (s.score != null) {
      chip.innerHTML = `
        <span class="risk-badge risk-${esc(s.risk_level || 'none')}">${RISK_LABELS[s.risk_level] || 'n/a'}</span>
        <b class="fp-score-num">${s.score}</b>
        <span class="muted">${esc(s.model_version || 'rule-v1')}</span>
        <button class="btn btn-ghost btn-sm" data-goto="score">Batafsil</button>`;
    } else {
      chip.innerHTML = `<span class="muted">Ball hali hisoblanmagan</span>
        <button class="btn btn-ghost btn-sm" data-goto="score">Ballni hisoblash</button>`;
    }
    chip.querySelector('[data-goto]')?.addEventListener('click', () => switchView('score'));
  }

  const inc = p.income || {};
  $('#fp-income').innerHTML = fpKvRows([
    [`${fmtMoneyOrDash(inc.observed_monthly)} <span class="muted">/ oy</span>`, 'Kuzatilgan daromad (3 oy)'],
    [fmtMoneyOrDash(inc.declared_monthly), "E'lon qilingan daromad"],
    [INCOME_BASIS_LABELS[inc.basis] || inc.basis || '—', 'Asos'],
    [inc.volatility != null ? fmtPct(inc.volatility) : '—', 'Barqarorlik (CV)'],
    [inc.coverage != null ? fmtPct(inc.coverage) : '—', 'Daromad qamrovi'],
    [String(inc.months_with_income || 0), 'Daromadli oylar'],
  ]);

  const exp = p.expenses || {};
  const debt = p.debt || {};
  const dtiPill = debt.dti_status === 'comfortable' ? 'pill-ok'
    : debt.dti_status === 'tight' ? 'pill-warn' : 'pill-bad';
  $('#fp-debt').innerHTML = fpKvRows([
    [fmtMoneyOrDash(exp.monthly_avg), 'Oylik xarajat'],
    [exp.share_of_income != null ? fmtPct(exp.share_of_income) : '—', 'Xarajat / daromad'],
    [fmtMoneyOrDash(debt.total), 'Jami qarzlar'],
    [debt.annual_dti != null ? fmtPct(debt.annual_dti) : '—', 'Yillik DTI'],
    [`<span class="pill ${dtiPill}">${esc(debt.dti_status || 'no_income')}</span>`, 'DTI holati'],
  ]);

  const nw = p.net_worth || {};
  const nwVal = Number(nw.net_worth) || 0;
  $('#fp-net-worth').innerHTML = fpKvRows([
    [fmtMoney(nw.cash_balance), 'Naqd balans'],
    [fmtMoney(nw.savings_balance), 'Jamg\'arma balansi'],
    [fmtMoney(nw.total_assets), 'Jami aktivlar'],
    [fmtMoney(nw.total_liabilities), 'Jami passivlar'],
    [`<span class="fp-nw ${nwVal < 0 ? 'neg' : 'pos'}">${fmtMoney(nw.net_worth)}</span>`, 'Net worth'],
  ]);

  const sv = p.savings || {};
  $('#fp-savings').innerHTML = fpKvRows([
    [sv.rate_3m != null ? fmtPct(sv.rate_3m) : '—', 'Jamg\'arma darajasi (3 oy)'],
    [String(sv.goals_active || 0), 'Faol maqsadlar'],
    [String(sv.goals_completed || 0), 'Bajarilgan maqsadlar'],
    [sv.avg_progress != null ? fmtPct(sv.avg_progress) : '—', 'O\'rtacha bajarilish'],
  ]);

  const pd = p.payment_discipline || {};
  $('#fp-discipline').innerHTML = fpKvRows([
    [pd.on_time_ratio != null ? fmtPct(pd.on_time_ratio) : '—', "O'z vaqtida to'lov nisbati"],
    [String(pd.negative_months || 0), 'Salbiy oylar'],
    [String(pd.total_months || 0), 'Jami kuzatilgan oylar'],
  ]);

  const dd = p.data_depth || {};
  $('#fp-depth').innerHTML = fpKvRows([
    [String(dd.months_of_history || 0) + ' oy', 'Tarix chuqurligi'],
    [String(dd.txn_count || 0) + ' ta', 'Tranzaksiyalar soni'],
    [dd.enough_data ? '<span class="pill pill-ok">Yetarli</span>' : '<span class="pill pill-warn">Kam</span>', "Ma'lumot yetarliligi"],
  ]);

  const isl = p.islamic_factors || {};
  const z = isl.zakat || {};
  $('#fp-islamic').innerHTML = fpKvRows([
    [fmtMoneyOrDash(z.zakat_amount), 'Zakot (2.5%)'],
    [z.nisab_met ? '<span class="pill pill-ok">Nisob yetdi</span>' : '<span class="pill">Nisob yetmagan</span>', 'Nisob holati'],
    [z.nisab_amount != null ? fmtMoney(z.nisab_amount) : '—', 'Nisob miqdori'],
    [isl.riba_exposure ? '<span class="pill pill-warn">Riba (foiz) mavjud</span>' : '<span class="pill pill-ok">Riba topilmadi</span>', 'Riba (foiz)'],
    [`<span class="fp-note">${esc(isl.riba_note || '')}</span>`, 'Izoh'],
  ]);
}

async function loadFinancialProfile() {
  const targets = ['#fp-income', '#fp-debt', '#fp-net-worth', '#fp-savings', '#fp-discipline', '#fp-depth', '#fp-islamic'];
  try {
    const p = await API.get('/financial-profile?lang=' + encodeURIComponent(CURRENT_LANG || 'uz'));
    renderFinancialProfile(p);
  } catch (err) {
    targets.forEach((sel) => {
      const el = $(sel);
      if (el) el.innerHTML = '<div class="empty-state">Moliyaviy profil yuklanmadi.</div>';
    });
    const chip = $('#fp-score-snapshot');
    if (chip) chip.innerHTML = '<span class="muted">Yuklab bo\'lmadi</span>';
  }
}

/* ---------- score view: ML ikkinchi darajali readout (Phase 2.2) ----------
   Qoidaviy rule-v1 ball asosiy; ML faqat qo'shimcha (good/attention + confidence).
   Model o'qitilmagan bo'lsa (409/503) karta ko'rinmaydi — hech qanday xato emas. */
async function loadScoreMLSecondary() {
  const box = $('#score-ml-secondary');
  if (!box) return;
  box.classList.add('hidden');
  try {
    const p = await API.post('/ml/predict');
    renderScoreMLSecondary(box, p);
  } catch (_) { /* yashirin qoladi — rule-v1 asosiy */ }
}

function renderScoreMLSecondary(box, p) {
  if (!p || !p.prediction) return;
  const primary = PREDICTION_LABELS[p.prediction] || p.prediction;
  const lowRisk = ['good', 'low_risk', 'low'].includes(p.prediction);
  const secondary = predictionSecondary(p.confidence);
  box.classList.remove('hidden');
  box.innerHTML = `
    <div class="ml-secondary-inner">
      <div class="ml-secondary-main">
        <span class="ml-secondary-dot ${lowRisk ? 'ok' : 'warn'}"></span>
        <div>
          <div class="mr-t">ML qo'shimcha: ${esc(primary)}</div>
          <div class="mr-s">Model: ${esc(p.model_version || '—')} · ${esc(secondary.text)}</div>
        </div>
        <b class="ml-secondary-conf">${p.confidence != null ? p.confidence + '%' : '—'}</b>
      </div>
      <button class="btn btn-ghost btn-sm" data-goto="ml">AI tahlil bo'limi</button>
    </div>`;
  box.querySelector('[data-goto]')?.addEventListener('click', () => switchView('ml'));
}

/* ---------- financial health (P3 #2) ---------- */
/* ---------- financial health (P3 #2) ---------- */
async function loadHealth() {
  const overall = $('#health-overall');
  if (!overall) return;
  try {
    const h = await API.get('/financial-health');
    renderHealthOverall(overall, h.overall);
    renderHealthPillars(h.pillars || []);
  } catch (err) {
    overall.innerHTML = '<div class="empty-state">Moliyaviy salomatlik yuklanmadi.</div>';
  }
}

function renderHealthOverall(el, overall) {
  if (!overall) return;
  const band = overall.status === 'good' ? 'good' : (overall.status === 'attention' ? 'warn' : 'neg');
  const deg = Math.max(0, Math.min(100, overall.score || 0)) * 3.6;
  el.innerHTML = `
    <div class="health-ring ${band}" style="--score:${deg}deg">
      <div class="health-ring-inner"><b>${overall.score}</b><span>bal</span></div>
    </div>
    <div class="health-overall-text">
      <div class="health-band">${esc(overall.status_label)}</div>
      ${overall.band ? `<div class="health-band health-band-${esc(String(overall.band).replace(/_/g, '-'))}">${esc(overall.band_label || overall.band)}</div>` : ''}
      <p>${esc(overall.summary)}</p>
    </div>`;
}

function renderHealthPillars(pillars) {
  const box = $('#health-pillars');
  if (!box) return;
  if (!pillars.length) {
    box.innerHTML = '<div class="empty-state">Ustunlar hali mavjud emas.</div>';
    return;
  }
  box.innerHTML = pillars.map((p) => `
    <div class="health-pillar">
      <div class="health-pillar-main">
        <div class="health-pillar-title">${esc(p.label)}</div>
        <div class="health-pillar-tip">${esc(p.tip)}</div>
      </div>
      <div class="health-pillar-right">
        <span class="health-pillar-value">${esc(p.value)}</span>
        <span class="status-pill status-${esc(p.status)}">${esc(p.status_label)}</span>
        <button class="btn btn-ghost btn-sm" data-goto="${esc(p.link)}">Ko'rish</button>
      </div>
    </div>`).join('');
  box.querySelectorAll('[data-goto]').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.goto));
  });
}

/* ---------- score change explanation (P3 #1) ---------- */
function renderScoreChange(el, data) {
  if (!el) return;
  if (!data || !data.has_score) { el.classList.add('hidden'); return; }
  const dir = data.direction || 'none';
  const cls = dir === 'up' ? 'in' : dir === 'down' ? 'out' : '';
  const arrow = dir === 'up' ? '▲' : dir === 'down' ? '▼' : '•';
  const deltaTxt = dir === 'unchanged' || data.delta == null ? '' : (dir === 'down' && data.delta < 0 ? `${data.delta}` : `+${data.delta}`);
  const drivers = data.drivers || [];
  el.classList.remove('hidden');
  el.innerHTML = `
    <div class="rc-head">
      <span class="rc-delta ${cls}">${arrow} ${deltaTxt}</span>
      <span class="rc-label">${esc(data.explanation)}</span>
    </div>
    ${drivers.length ? `<div class="rc-drivers">${drivers.map((d) =>
      `<span class="rc-driver">${esc(d.label || d.key || d)}</span>`).join('')}</div>` : ''}`;
}

async function loadScoreChange() {
  const box = $('#score-change-box');
  if (!box) return;
  try {
    const data = await API.get('/credit-scores/change?lang=' + encodeURIComponent(CURRENT_LANG || 'uz'));
    renderScoreChange(box, data);
  } catch (_) {
    box.classList.add('hidden');
  }
}

/* ---------- financial report (P3 #4) ---------- */
const SOURCE_LABELS = {
  USER_PROVIDED: 'Foydalanuvchi kiritgan',
  IMPORTED: 'Import qilingan',
  CALCULATED: 'Hisoblangan',
  MODEL_DERIVED: 'Model asosida',
};

const kvRows = (rows) => rows.map(([v, k]) =>
  `<div class="kv-row"><span class="kv-key">${k}</span><span class="kv-val">${v}</span></div>`).join('');

const csvCell = (v) => '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"';

function downloadTextFile(name, content) {
  const blob = new Blob([content], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function loadReport() {
  const body = $('#report-body');
  const loading = $('#report-loading');
  if (!body) return;
  loading.classList.remove('hidden');
  body.classList.add('hidden');
  try {
    const r = await API.get('/financial-report?lang=' + encodeURIComponent(CURRENT_LANG || 'uz'));
    renderReport(r);
    loading.classList.add('hidden');
  } catch (err) {
    loading.innerHTML = `<div class="empty-state">Hisobot yuklanmadi: ${esc(err.message)}</div>`;
  }
}

function renderReport(r) {
  const body = $('#report-body');
  if (!body) return;

  const disc = $('#report-disclaimer');
  if (disc) {
    disc.textContent = r.disclaimer || '';
    disc.classList.toggle('hidden', !r.disclaimer);
  }

  /* profile */
  const p = r.profile || {};
  const fullName = esc(`${p.first_name || ''} ${p.last_name || ''}`.trim() || '—');
  const prof = $('#report-profile');
  if (prof) prof.innerHTML = kvRows([
    [fullName, 'F.I.Sh.'],
    [esc(EMPLOYMENT_LABELS[p.employment_status] || p.employment_status || '—'), 'Ish bilan bandlik'],
    [fmtMoney(p.declared_monthly_income), "E'lon qilingan oylik daromad"],
    [p.account_age_months != null ? `${p.account_age_months} oy` : '—', 'Hisob yoshi'],
    [p.member_since ? fmtDate(p.member_since) : '—', "A'zo bo'lgan"],
  ]);

  /* cashflow */
  const c = r.cashflow || {};
  const cf = $('#report-cashflow');
  if (cf) cf.innerHTML = kvRows([
    [fmtMoney(c.income_3m), 'Daromad (3 oy)'],
    [fmtMoney(c.expense_3m), 'Xarajat (3 oy)'],
    [fmtMoney(c.net_3m), 'Sof oqim (3 oy)'],
    [c.savings_rate_3m != null ? `${c.savings_rate_3m}%` : '—', 'Tejamkorlik darajasi'],
    [c.txn_count != null ? `${fmtNum(c.txn_count)} ta` : '—', 'Tranzaksiyalar'],
    [c.months_of_history != null ? `${c.months_of_history} oy` : '—', 'Tarix chuqurligi'],
  ]);

  /* savings */
  const s = r.savings || {};
  const sv = $('#report-savings');
  if (sv) sv.innerHTML = kvRows([
    [fmtMoney(s.total_saved), "Jamg'arilgan"],
    [fmtMoney(s.total_target), 'Maqsad'],
    [s.active_count != null ? `${s.active_count} ta` : '—', 'Faol maqsadlar'],
    [s.completed_count != null ? `${s.completed_count} ta` : '—', 'Yopilgan maqsadlar'],
    [s.overall_progress != null ? `${s.overall_progress}%` : '—', 'Umumiy bajarilish'],
  ]);

  /* debt */
  const d = r.debt || {};
  const db = $('#report-debt');
  if (db) db.innerHTML = kvRows([
    [fmtMoney(d.total_borrowed), 'Qarzga olingan'],
    [fmtMoney(d.total_payable), 'Qaytarilishi kerak'],
    [fmtMoney(d.total_lent), 'Berilgan qarz'],
    [fmtMoney(d.total_receivable), 'Qaytarilishi kerak (berilgan)'],
    [d.active_count != null ? `${d.active_count} ta` : '—', 'Faol qarzlar'],
    [d.overdue_count != null ? `${d.overdue_count} ta` : '—', "Muddati o'tgan"],
    [d.paid_count != null ? `${d.paid_count} ta` : '—', 'Yopilgan'],
  ]);

  /* score + change */
  const sc = r.score || {};
  const scoreBox = $('#report-score');
  if (scoreBox) {
    if (sc.present && sc.score != null) {
      scoreBox.innerHTML = `
        <div class="report-score-main">
          <div class="report-score-num" style="color:${scoreColor(sc.score)}">${sc.score}</div>
          <div class="report-score-meta">
            <span class="pill">${esc(RISK_LABELS[sc.risk_level] || sc.risk_level || '')}</span>
            <span class="muted">${esc(sc.model_version || '')}${sc.score_date ? ' · ' + fmtDate(sc.score_date) : ''}</span>
          </div>
        </div>
        ${sc.summary ? `<p class="ai-desc">${esc(sc.summary)}</p>` : ''}
        ${(sc.factors || []).length ? `<div class="report-factors">${sc.factors.map((f) => `
          <div class="mini-row">
            <div class="mr-t">${esc(f.label)}</div>
            <div class="factor-bar"><i style="width:${Math.min(100, f.subscore)}%"></i></div>
            <span class="mr-s">${f.subscore}/100</span>
          </div>`).join('')}</div>` : ''}`;
    } else {
      scoreBox.innerHTML = `<div class="empty-state">Ball hali hisoblanmagan. <a href="#" onclick="switchView('score');return false;">Kredit ball</a> bo'limida «Ballni yangilash» tugmasini bosing.</div>`;
    }
  }
  renderScoreChange($('#report-score-change'), sc.change);

  /* health */
  const h = r.health || {};
  const healthBox = $('#report-health');
  if (healthBox) {
    if (h.overall) {
      const oh = h.overall;
      const band = oh.status === 'good' ? 'good' : (oh.status === 'attention' ? 'warn' : 'neg');
      healthBox.innerHTML = `
        <div class="health-score">
          <div class="health-ring ${band}" style="--score:${Math.max(0, Math.min(100, oh.score || 0)) * 3.6}deg">
            <div class="health-ring-inner"><b>${oh.score}</b><span>bal</span></div>
          </div>
          <div class="health-overall-text">
            <div class="health-band">${esc(oh.status_label)}</div>
            ${oh.band ? `<div class="health-band health-band-${esc(String(oh.band).replace(/_/g, '-'))}">${esc(oh.band_label || oh.band)}</div>` : ''}
            <p>${esc(oh.summary)}</p>
          </div>
        </div>`;
    } else {
      healthBox.innerHTML = '<div class="empty-state">Salomatlik ko\'rsatkichlari mavjud emas.</div>';
    }
  }

  /* recommendations */
  const rec = r.recommendations || {};
  const recBox = $('#report-recommendations');
  if (recBox) {
    const items = rec.items || [];
    if (items.length) {
      recBox.innerHTML = items.slice(0, 5).map((it) => `
        <div class="mini-row">
          <div>
            <div class="mr-t">${esc(it.title)}</div>
            <div class="mr-s">${esc(it.description || '')}</div>
          </div>
          ${it.estimated_score_improvement ? `<span class="impact-pill">📈 +${it.estimated_score_improvement} ball</span>` : ''}
        </div>`).join('')
        + (rec.total > 5 ? `<div class="muted" style="margin-top:8px">Yana ${rec.total - 5} ta tavsiya — «Tavsiyalar» bo\'limida.</div>` : '');
    } else {
      recBox.innerHTML = '<div class="empty-state">Hozircha ochiq tavsiyalar yo\'q.</div>';
    }
  }

  /* financing readiness */
  const fr = r.financing_readiness || {};
  const readBox = $('#report-readiness');
  if (readBox) {
    let html = '';
    if (fr.disclaimer) html += `<p class="ai-desc">${esc(fr.disclaimer)}</p>`;
    const el = fr.eligibility || {};
    if (el.probability != null) {
      const pct = Number(el.probability);
      html += `<div class="readiness-line">
        <span class="mr-t">Ma'qullash ehtimoli</span>
        <span class="pill ${pct >= 60 ? 'pill-ok' : pct >= 40 ? 'pill-warn' : 'pill-bad'}">${pct}% · ${esc(el.grade || '')}</span>
      </div>`;
    }
    if (el.score != null) html += `<div class="mini-row"><span class="mr-t">Kredit ball</span><span class="mr-a">${el.score}</span></div>`;
    if (el.debt_to_income_ratio != null) html += `<div class="mini-row"><span class="mr-t">Qarz/daromad nisbati</span><span class="mr-a">${Math.round(Number(el.debt_to_income_ratio) * 100)}%</span></div>`;
    if (el.label) html += `<div class="mini-row"><span class="mr-t">Tavsiya</span><span class="mr-a" style="color:var(--green)">${esc(el.label)}</span></div>`;
    const af = fr.affordability || {};
    if (af.recommended_max_installment != null) {
      html += `<div class="mini-row" style="background:rgba(99,102,241,0.08);border-radius:10px">
        <span class="mr-t" style="font-weight:700">Barqaror oylik to'lov chegarasi</span>
        <span class="mr-a" style="color:var(--green);font-weight:800">${fmtMoney(af.recommended_max_installment)}</span>
      </div>`;
    }
    readBox.innerHTML = html || '<div class="empty-state">Ma\'lumot yetarli emas.</div>';
  }

  /* data sources */
  const ds = r.data_sources || {};
  const srcBox = $('#report-sources');
  if (srcBox) {
    srcBox.innerHTML = Object.keys(ds).length
      ? kvRows(Object.entries(ds).map(([k, v]) => [esc(SOURCE_LABELS[v] || v), k]))
      : '<div class="empty-state">Manbalar mavjud emas.</div>';
  }

  body.classList.remove('hidden');
  $('#report-loading').classList.add('hidden');
}

function exportReportCsv() {
  const body = $('#report-body');
  if (!body || body.classList.contains('hidden')) { toast('Avval hisobotni yuklang', 'info'); return; }
  const lines = ['TMLScore — Moliviy hisobot', 'Bo\'lim;Ko\'rsatkich;Qiymat'];
  ['report-profile', 'report-cashflow', 'report-savings', 'report-debt', 'report-sources'].forEach((id) => {
    const box = $('#' + id);
    if (!box) return;
    const sectionH3 = box.closest('.card') ? box.closest('.card').querySelector('h3') : null;
    const sectionLabel = sectionH3 ? sectionH3.textContent.replace(/^\S+\s*/, '') : id;
    box.querySelectorAll('.kv-row').forEach((row) => {
      const k = row.querySelector('.kv-key');
      const v = row.querySelector('.kv-val');
      lines.push(`${csvCell(sectionLabel)};${csvCell(k ? k.textContent : '')};${csvCell(v ? v.textContent : '')}`);
    });
  });
  const scoreNum = $('#report-score .report-score-num');
  if (scoreNum) lines.push(`TML Score;Joriy ball;${csvCell(scoreNum.textContent)}`);
  downloadTextFile('tml-score-hisobot.csv', lines.join('\n'));
  toast('Hisobot CSV sifatida yuklab olindi', 'success');
}

/* ---------- disputes (P3 #5) ---------- */
const DISPUTE_TYPE_LABELS = {
  incorrect_transaction: "Noto'g'ri tranzaksiya",
  incorrect_debt: "Noto'g'ri qarz",
  incorrect_financial_information: "Noto'g'ri moliyaviy ma'lumot",
  incorrect_score_factor: "Noto'g'ri ball faktori",
  unauthorized_activity: 'Ruxsatsiz faoliyat',
  other: 'Boshqa',
};
const DISPUTE_STATUS_LABELS = {
  open: 'Ochiq',
  under_review: 'Tekshiruvda',
  resolved: 'Hal qilingan',
  rejected: 'Rad etilgan',
};
const DISPUTE_STATUS_CLS = {
  open: 'pill-warn',
  under_review: '',
  resolved: 'pill-ok',
  rejected: 'pill-bad',
};

async function loadDisputes() {
  const box = $('#disputes-list');
  if (!box) return;
  box.innerHTML = '<div class="ai-placeholder">Yuklanmoqda...</div>';
  try {
    const data = await API.get('/disputes?limit=50');
    renderDisputes(box, (data && data.items) || []);
  } catch (err) {
    box.innerHTML = `<div class="empty-state">Nizolar yuklanmadi: ${esc(err.message)}</div>`;
  }
}

function renderDisputes(box, items) {
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty-state">Hozircha nizolar yo\'q.</div>';
    return;
  }
  box.innerHTML = items.map((d) => {
    // Backend statuses are uppercase (OPEN/UNDER_REVIEW/...); labels/classes are keyed by lowercase.
    const st = String(d.status || '').toLowerCase();
    return `
    <div class="dispute-card">
      <div class="dispute-head">
        <span class="mr-t">${esc(DISPUTE_TYPE_LABELS[d.type] || d.type)}</span>
        <span class="pill ${DISPUTE_STATUS_CLS[st] || ''}">${esc(DISPUTE_STATUS_LABELS[st] || d.status)}</span>
      </div>
      <div class="mr-s">${esc(d.description)}</div>
      <div class="mr-s muted">${d.created_at ? fmtDate(d.created_at) : ''}</div>
    </div>`;
  }).join('');
}

async function submitDispute(event) {
  event.preventDefault();
  const btn = $('#btn-dispute-submit');
  const type = $('#dispute-type').value;
  const description = $('#dispute-description').value.trim();
  const note = $('#dispute-note');
  if (!description) {
    note.textContent = 'Iltimos, nizo tavsifini kiriting.';
    note.classList.remove('hidden');
    return;
  }
  btn.disabled = true;
  try {
    await API.post('/disputes', { type, description });
    $('#dispute-description').value = '';
    note.textContent = "Nizo yuborildi. Status «Ochiq» — ma'lumot tekshiriladi.";
    note.classList.remove('hidden');
    toast('Nizo muvaffaqiyatli yuborildi', 'success');
    loadDisputes();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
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
    renderTransactions(txnChronological(data.items || []));
    loadCsvImportHistory();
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

/* ---------- CSV import (Phase 1 UI) ---------- */
async function loadCsvImportHistory() {
  const box = $('#csv-import-history');
  if (!box) return;
  try {
    const data = await API.get('/imports?limit=10');
    const items = data.items || [];
    if (!items.length) {
      box.innerHTML = '<div class="empty-state">Hali hech qanday import qilinmagan</div>';
      return;
    }
    box.innerHTML = items.map((f) => `
      <div class="mini-row">
        <span class="mr-t">${esc(f.original_filename)} · ${fmtDate(f.created_at)}</span>
        <span class="mr-a">+${f.imported_rows} import · xatolar ${f.error_rows}</span>
      </div>`).join('');
  } catch (_) {
    box.innerHTML = '<div class="empty-state">Import tarixi yuklanmadi</div>';
  }
}

async function uploadCsv() {
  const input = $('#csv-file-input');
  const file = input.files && input.files[0];
  if (!file) { toast('Avval CSV fayl tanlang', 'error'); return; }
  const box = $('#csv-import-result');
  box.innerHTML = '<div class="ai-placeholder">Yuklanmoqda…</div>';
  try {
    const fd = new FormData();
    fd.append('file', file);
    const headers = {};
    if (TOKENS.access) headers['Authorization'] = 'Bearer ' + TOKENS.access;
    let res = await fetch('/imports/csv', { method: 'POST', headers, body: fd });
    if (res.status === 401 && TOKENS.refresh) {
      try {
        await refreshSession();
        headers['Authorization'] = 'Bearer ' + TOKENS.access;
        res = await fetch('/imports/csv', { method: 'POST', headers, body: fd });
      } catch (_) {
        handleSessionExpired();
        throw new Error('Sessiya muddati tugagan. Qaytadan kiring.');
      }
    }
    let data = null;
    try { data = await res.json(); } catch (_) {}
    if (!res.ok) {
      let msg = `Xatolik (${res.status})`;
      if (data && typeof data.detail === 'string') msg = data.detail;
      throw new Error(msg);
    }
    box.innerHTML = `
      <div class="mini-row"><span class="mr-t">Umumiy qatorlar</span><span class="mr-a">${data.total_rows}</span></div>
      <div class="mini-row"><span class="mr-t">Import qilindi</span><span class="mr-a" style="color:var(--green)">${data.imported_rows}</span></div>
      <div class="mini-row"><span class="mr-t">Duplikatlar</span><span class="mr-a">${data.duplicate_rows}</span></div>
      <div class="mini-row"><span class="mr-t">Xatolar</span><span class="mr-a" style="color:var(--red)">${data.error_rows}</span></div>
      ${(data.errors || []).map((e) => `<div class="mini-row">• Qator ${e.row}: ${esc(e.message)}</div>`).join('') || ''}`;
    input.value = '';
    toast('Import yakunlandi 🎉', 'success');
    loadTransactions();
  } catch (err) {
    box.innerHTML = `<div class="ai-placeholder">${esc(err.message)}</div>`;
    toast(err.message, 'error');
  }
}

function renderTransactions(items) {
  const box = $('#transactions-list');
  if (!items.length) {
    box.innerHTML = `<div class="empty-state">Hech qanday tranzaksiya topilmadi.<br>
      <button type="button" class="btn btn-primary btn-sm mt" onclick="openTxModal()">+ Yangi tranzaksiya</button>
      <span class="muted"> yoki </span>
      <button type="button" class="btn btn-outline btn-sm mt" data-goto="transactions">CSV import</button>
    </div>`;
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
      <div class="mr-s muted" style="margin-top:8px;text-align:center">📌 Bashorat taxminiy / illustrative — aniq kafolat emas. Natija tavsiyalarga amal qilishga bog'liq.</div>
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
    box.innerHTML = `<div class="empty-state">Tavsiyalar yo'q. Avval <a href="#" onclick="switchView('score');return false;">Kredit ball</a> bo'limida ballingizni hisoblang, so'ng yaratish tugmasini bosing — tavsiyalar aynan ballga asoslanadi.</div>`;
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

/* Backend label ("good"/"attention") → frontend ko'rinishlari (P2 #4). */
const PREDICTION_LABELS = {
  good: 'Yaxshi / past risk',
  attention: 'E\'tibor talab / yuqori risk',
  low_risk: 'Past risk',
  high_risk: 'Yuqori risk',
};

/* confidence (P(low risk)) asosidagi ikkinchi darajali izoh. */
function predictionSecondary(conf) {
  if (conf == null) return { text: 'Ishonch darajasi aniqlanmagan', cls: '' };
  if (conf >= 70) return { text: 'Ishonchli — model ishonchi yuqori', cls: 'risk-low' };
  if (conf >= 50) return { text: 'Barqaror — o\'rtacha ishonch', cls: 'risk-medium' };
  return { text: 'Noaniq — model ishonchi past', cls: 'risk-high' };
}

function renderPrediction(p, boxId) {
  const box = $(boxId);
  const primary = PREDICTION_LABELS[p.prediction] || p.prediction || '—';
  const lowRisk = ['good', 'low_risk', 'low'].includes(p.prediction);
  const secondary = predictionSecondary(p.confidence);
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
    <div class="prediction-label">Asosiy: ${esc(primary)}</div>
    <div class="prediction-value">${p.confidence != null ? p.confidence + '<span>%</span>' : '—'}</div>
    <div class="prediction-meta">Model: ${esc(p.model_version || '—')} · ${fmtDate(p.created_at)}</div>
    <div class="prediction-secondary ${secondary.cls}">Ikkinchi darajali: ${esc(secondary.text)}</div>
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
  /* P2 #5: kuzatilgan vs e'lon qilingan daromad taqqoslamasi. */
  const incomeBox = $('#profile-income-box');
  if (incomeBox) {
    try {
      const a = await API.get('/tools/affordability');
      incomeBox.innerHTML = `
        <div class="pf-item"><span>Kuzatilgan oylik daromad (3 oy)</span><b>${fmtMoney(a.observed_monthly_income)}</b></div>
        <div class="pf-item"><span>E'lon qilingan oylik daromad</span><b>${fmtMoney(a.declared_monthly_income)}</b></div>`;
    } catch (_) {
      incomeBox.innerHTML = '<p class="muted">Daromad ma\'lumoti yuklanmadi.</p>';
    }
  }
}

/* ---------- security center (P2 #3) ---------- */
const AUDIT_ACTION_LABELS = {
  login: 'Kirish',
  logout: 'Chiqish',
  logout_all: 'Barcha qurilmalardan chiqish',
  password_changed: 'Parol almashtirildi',
  password_reset: 'Parol tiklandi',
  refresh: 'Sessiya yangilandi',
  session_revoked: 'Sessiya bekor qilindi',
  register: "Ro'yxatdan o'tish",
  failed_login: 'Muvaffaqiyatsiz kirish',
};
const AUDIT_ICONS = {
  login: '🔓',
  logout: '🔒',
  logout_all: '🔒',
  password_changed: '🔑',
  password_reset: '🔑',
  refresh: '🔄',
  session_revoked: '🚫',
  register: '✨',
  failed_login: '⚠️',
};

function userAgentShort(ua) {
  if (!ua) return 'Noma\'lum qurilma';
  if (/iPhone|Android|Mobile/i.test(ua)) return '📱 Mobil qurilma';
  if (/Windows/i.test(ua)) return '💻 Windows';
  if (/Macintosh|Mac OS/i.test(ua)) return '💻 macOS';
  if (/Linux/i.test(ua)) return '💻 Linux';
  return '💻 ' + ua.split(/[()]/).slice(0, 2).join(' ').slice(0, 40);
}

async function loadSecurity() {
  await Promise.all([loadSessions(), loadAudit()]);
}

async function loadSessions() {
  const list = $('#sessions-list');
  if (!list) return;
  try {
    const res = await API.get('/users/me/sessions?limit=20');
    const items = res.items || [];
    if (!items.length) {
      list.innerHTML = '<div class="empty-state">Faol sessiyalar yo\'q</div>';
      return;
    }
    list.innerHTML = items.map((s) => `
      <div class="mini-row">
        <div>
          <div class="mr-t">${userAgentShort(s.user_agent)} ${s.is_active ? '<span class="pill pill-ok">Faol</span>' : '<span class="pill">Bekor qilingan</span>'}</div>
          <div class="mr-s">${s.ip_address ? 'IP: ' + esc(s.ip_address) + ' · ' : ''}Ochilgan: ${s.created_at ? fmtDate(s.created_at) : '—'}</div>
        </div>
        ${s.is_active ? `<button class="btn btn-outline btn-sm" onclick="revokeSession(${s.id}, this)">Yopish</button>` : ''}
      </div>`).join('');
  } catch (err) {
    list.innerHTML = `<div class="empty-state">Sessiyalarni yuklab bo'lmadi: ${esc(err.message)}</div>`;
  }
}

async function revokeSession(id, btn) {
  if (!confirm('Bu qurilma sessiyasini bekor qilasizmi?')) return;
  if (btn) btn.disabled = true;
  try {
    await API.post(`/users/me/sessions/${id}/revoke`, {});
    toast('Sessiya bekor qilindi', 'success');
    loadSessions();
  } catch (err) {
    toast(err.message, 'error');
    if (btn) btn.disabled = false;
  }
}

async function loadAudit() {
  const list = $('#audit-list');
  if (!list) return;
  try {
    const res = await API.get('/users/me/audit?limit=20');
    const items = res.items || [];
    if (!items.length) {
      list.innerHTML = '<div class="empty-state">Xavfsizlik hodisalari yo\'q</div>';
      return;
    }
    list.innerHTML = items.map((a) => `
      <div class="mini-row">
        <div>
          <div class="mr-t">${AUDIT_ICONS[a.action] || '•'} ${AUDIT_ACTION_LABELS[a.action] || esc(a.action)}</div>
          <div class="mr-s">${a.created_at ? new Date(a.created_at).toLocaleString() : ''}${a.ip_address ? ' · IP: ' + esc(a.ip_address) : ''}</div>
        </div>
      </div>`).join('');
  } catch (err) {
    list.innerHTML = `<div class="empty-state">Audit tarixini yuklab bo'lmadi: ${esc(err.message)}</div>`;
  }
}

async function logoutAll() {
  if (!confirm('Barcha qurilmalardan chiqasizmi? Bu sessiya ham yopiladi.')) return;
  try {
    await API.post('/auth/logout-all', {});
    TOKENS.clear();
    CURRENT_USER = null;
    $('#view-shell').classList.add('hidden');
    $('#view-auth').classList.remove('hidden');
    toast('Barcha qurilmalardan chiqdingiz. Qayta kiring.', 'info');
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function submitChangePassword(e) {
  e.preventDefault();
  const btn = $('#btn-change-password');
  btn.disabled = true;
  btn.textContent = 'Yangilanmoqda...';
  try {
    await API.post('/users/me/change-password', {
      current_password: $('#cp-current').value,
      new_password: $('#cp-new').value,
    });
    toast('Parol yangilandi — barcha qurilmalardan chiqdingiz. Qayta kiring.', 'success');
    e.target.reset();
    setTimeout(() => {
      TOKENS.clear();
      CURRENT_USER = null;
      $('#view-shell').classList.add('hidden');
      $('#view-auth').classList.remove('hidden');
    }, 1500);
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Parolni yangilash';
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
    if (!META.demo_mode) return;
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

  /* Phase 2.2 + Phase 6: quick-link tugmalari ([data-goto]) — delegated so
     statik VA dinamik render qilingan tugmalar ham ishlaydi. */
  document.addEventListener('click', (e) => {
    const goto = e.target.closest('[data-goto]');
    if (goto) switchView(goto.dataset.goto);
  });

  /* Phase 6: dismissible closed-beta banner. */
  const betaBanner = $('#beta-banner');
  if (betaBanner) {
    const BETA_BANNER_LS = 'tml_beta_banner_dismissed';
    if (localStorage.getItem(BETA_BANNER_LS) === '1') betaBanner.classList.add('hidden');
    const betaDismiss = $('#beta-banner-dismiss');
    if (betaDismiss) betaDismiss.addEventListener('click', () => {
      localStorage.setItem(BETA_BANNER_LS, '1');
      betaBanner.classList.add('hidden');
    });
  }

  $('#btn-recalc').addEventListener('click', recalculate);
  $('#btn-recalc-lg').addEventListener('click', recalculate);
  $('#btn-predict').addEventListener('click', () => doPredict('#ai-result'));
  $('#btn-predict-lg').addEventListener('click', () => doPredict('#ai-result-lg'));
  $('#btn-gen-reco').addEventListener('click', generateRecommendations);

  /* Security center (P2 #3) */
  const btnLogoutAll = $('#btn-logout-all');
  if (btnLogoutAll) btnLogoutAll.addEventListener('click', logoutAll);
  const formChangePassword = $('#form-change-password');
  if (formChangePassword) formChangePassword.addEventListener('submit', submitChangePassword);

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

  const btnCsvUpload = $('#btn-csv-upload');
  if (btnCsvUpload) btnCsvUpload.addEventListener('click', uploadCsv);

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

  /* Islamic Finance (Phase 5) */
  const btnIslamicRefresh = $('#btn-islamic-refresh');
  if (btnIslamicRefresh) btnIslamicRefresh.addEventListener('click', loadIslamic);
  const murabahaForm = $('#murabaha-form');
  if (murabahaForm) murabahaForm.addEventListener('submit', runMurabahaQuote);
  const ijaraForm = $('#ijara-form');
  if (ijaraForm) ijaraForm.addEventListener('submit', runIjaraQuote);
  const btnMurabahaSave = $('#btn-murabaha-save');
  if (btnMurabahaSave) btnMurabahaSave.addEventListener('click', saveMurabahaDraft);
  const btnIjaraSave = $('#btn-ijara-save');
  if (btnIjaraSave) btnIjaraSave.addEventListener('click', saveIjaraDraft);
  const islamicZakatForm = $('#islamic-zakat-form');
  if (islamicZakatForm) islamicZakatForm.addEventListener('submit', submitZakatPayment);
  const contractsAdminFilter = $('#contracts-admin-filter');
  if (contractsAdminFilter) contractsAdminFilter.addEventListener('change', loadIslamicContracts);
  /* Phase 5 governance: delegated clicks for dynamically rendered contract rows. */
  document.addEventListener('click', (e) => {
    const submitBtn = e.target.closest('[data-contract-submit]');
    if (submitBtn) { submitContract(Number(submitBtn.dataset.contractSubmit)); return; }
    const cancelBtn = e.target.closest('[data-contract-cancel]');
    if (cancelBtn) { cancelContract(Number(cancelBtn.dataset.contractCancel)); return; }
    const adminBtn = e.target.closest('[data-contract-admin]');
    if (adminBtn) { adminTransitionContract(Number(adminBtn.dataset.contractId), adminBtn.dataset.contractAdmin); return; }
    const histBtn = e.target.closest('[data-contract-history]');
    if (histBtn) { loadContractHistory(Number(histBtn.dataset.contractHistory)); return; }
  });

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

  /* Cards: list + modals */
  const btnAddCard = $('#btn-add-card');
  if (btnAddCard) btnAddCard.addEventListener('click', openCardModal);
  $('#card-modal-close').addEventListener('click', closeCardModal);
  $('#card-modal-cancel').addEventListener('click', closeCardModal);
  $('#card-form').addEventListener('submit', submitCard);
  $('#card-modal-backdrop').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeCardModal(); });
  $('#card-settings-modal-backdrop').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeCardSettings(); });
  $('#card-settings-close').addEventListener('click', closeCardSettings);

  /* Budgets: create/edit modal + alerts (P1 #9) */
  const btnAddBudget = $('#btn-add-budget');
  if (btnAddBudget) btnAddBudget.addEventListener('click', () => openBudgetModal(null));
  $('#budget-modal-close').addEventListener('click', closeBudgetModal);
  $('#budget-modal-cancel').addEventListener('click', closeBudgetModal);
  $('#budget-form').addEventListener('submit', submitBudget);
  $('#budget-modal-backdrop').addEventListener('click', (e) => { if (e.target === e.currentTarget) closeBudgetModal(); });
  const btnCheckBudgets = $('#btn-check-budgets');
  if (btnCheckBudgets) btnCheckBudgets.addEventListener('click', checkBudgetAlerts);

  /* Exports (P1 #3) */
  const btnExportTx = $('#btn-export-tx');
  if (btnExportTx) btnExportTx.addEventListener('click', () => downloadExport('/exports/transactions.csv', 'transactions.csv'));
  const btnExportScoreCsv = $('#btn-export-score-csv');
  if (btnExportScoreCsv) btnExportScoreCsv.addEventListener('click', () => downloadExport('/exports/score-history.csv', 'score-history.csv'));
  const btnExportScoreReport = $('#btn-export-score-report');
  if (btnExportScoreReport) btnExportScoreReport.addEventListener('click', () => downloadExport('/exports/report.html', 'credit-report.html'));

  /* Financial report (P3 #4) */
  const btnExportReportCsv = $('#btn-export-report-csv');
  if (btnExportReportCsv) btnExportReportCsv.addEventListener('click', exportReportCsv);

  /* Disputes (P3 #5) */
  const formDispute = $('#dispute-form');
  if (formDispute) formDispute.addEventListener('submit', submitDispute);

  /* Notifications bell (P0 #4) */
  $('#notif-bell').addEventListener('click', (e) => { e.stopPropagation(); toggleNotifPanel(); });
  $('#notif-read-all').addEventListener('click', (e) => { e.stopPropagation(); markAllNotifsRead(); });
  document.addEventListener('click', (e) => {
    const panel = $('#notif-panel');
    if (panel && !panel.classList.contains('hidden') && !$('#notif-wrap').contains(e.target)) {
      panel.classList.add('hidden');
    }
  });

  $('#card-settings-cancel').addEventListener('click', closeCardSettings);
  $('#card-settings-form').addEventListener('submit', submitCardSettings);
  const btnCardsBack = $('#btn-cards-back');
  if (btnCardsBack) btnCardsBack.addEventListener('click', loadCards);
  const cardTxType = $('#card-tx-type');
  if (cardTxType) cardTxType.addEventListener('change', (e) => { CARDS_STATE.type = e.target.value; CARDS_STATE.page = 1; loadCardTransactions(); });
  const cardTxSearch = $('#card-tx-search');
  if (cardTxSearch) cardTxSearch.addEventListener('input', debounce((e) => { CARDS_STATE.search = e.target.value.trim(); CARDS_STATE.page = 1; loadCardTransactions(); }, 350));
  const btnCardNotify = $('#btn-card-notify');
  if (btnCardNotify) btnCardNotify.addEventListener('click', sendCardNotifications);
  const btnCardAdopt = $('#btn-card-adopt');
  if (btnCardAdopt) btnCardAdopt.addEventListener('click', adoptCardTransactions);
  $$('#card-color-picker .color-dot').forEach((dot) => {
    dot.addEventListener('click', () => {
      $$('#card-color-picker .color-dot').forEach((d) => d.classList.remove('active'));
      dot.classList.add('active');
      $('#card-color').value = dot.dataset.color;
    });
  });

  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', () => {
      if (THEME_LS.get() === 'system') applyTheme('system');
    });
  }

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { closeTxModal(); closeDebtModal(); closeGoalModal(); closeCardModal(); closeCardSettings(); }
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
/* ---------- budgets (P1 #9) ---------- */
let BUDGET_CATEGORIES = [];

const BUDGET_STATUS_LABELS = {
  ok: 'Me\'yorda',
  approaching: 'Yaqinlashmoqda',
  exceeded: 'Limit oshdi',
};

function budgetBar(status, pct) {
  const width = Math.min(Number(pct) || 0, 100);
  const color = status === 'exceeded' ? 'var(--red)'
    : status === 'approaching' ? 'var(--amber)' : 'var(--green)';
  return `<div class="budget-bar"><div class="budget-bar-fill" style="width:${width}%;background:${color}"></div></div>`;
}

function budgetPill(status) {
  const cls = status === 'ok' ? 'pill-ok' : status === 'approaching' ? 'pill-warn' : 'pill-bad';
  return `<span class="pill ${cls}">${BUDGET_STATUS_LABELS[status] || status}</span>`;
}

async function loadBudgets() {
  try {
    const [summary, list] = await Promise.all([
      API.get('/budgets/summary').catch(() => null),
      API.get('/budgets'),
    ]);
    window.__budgetsList = (list && list.items) || [];
    renderBudgetsSummary(summary);
    renderBudgetsList(window.__budgetsList);
  } catch (err) {
    toast(err.message, 'error');
  }
}

function renderBudgetsSummary(s) {
  const box = $('#budgets-summary-box');
  if (!box) return;
  if (!s) { box.innerHTML = '<div class="empty-state">Byudjet ma\'lumoti yo\'q</div>'; return; }
  box.innerHTML = `
    <div class="mini-row"><span class="mr-t">Jami byudjetlar</span><span class="mr-a">${s.total_budgets}</span></div>
    <div class="mini-row"><span class="mr-t">Faol byudjetlar</span><span class="mr-a">${s.active_budgets}</span></div>
    <div class="mini-row"><span class="mr-t">Joriy oy sarflangan</span><span class="mr-a">${fmtMoney(s.total_spent)}</span></div>
    <div class="mini-row"><span class="mr-t">Qolgan mablag\'</span><span class="mr-a" style="color:var(--green)">${s.total_remaining != null ? fmtMoney(s.total_remaining) : '—'}</span></div>
    <div class="mini-row"><span class="mr-t">Limitga yaqin</span><span class="mr-a" style="color:var(--amber)">${s.approaching_count}</span></div>
    <div class="mini-row"><span class="mr-t">Limit oshgan</span><span class="mr-a" style="color:var(--red)">${s.exceeded_count}</span></div>`;
}

function renderBudgetsList(items) {
  const box = $('#budgets-list');
  if (!box) return;
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty-state">Byudjetlar yo\'q — «+ Yangi byudjet» tugmasini bosing.</div>';
    return;
  }
  box.innerHTML = items.map((b) => `
    <div class="budget-item">
      <div class="budget-head">
        <div>
          <strong>${esc(b.name || 'Byudjet')}</strong>
          ${b.category_name ? `<span class="muted"> · ${esc(b.category_name)}</span>` : ''}
        </div>
        ${budgetPill(b.status)}
      </div>
      ${budgetBar(b.status, b.utilisation_pct)}
      <div class="budget-meta">
        <span>${fmtMoney(b.spent)} / ${fmtMoney(b.monthly_limit)}</span>
        <span>${Number(b.utilisation_pct).toFixed(0)}%</span>
      </div>
      <div class="budget-actions">
        <button class="btn btn-ghost btn-sm" onclick="openBudgetModal(${b.id})">✏️ Tahrirlash</button>
        <button class="btn btn-ghost btn-sm" onclick="deleteBudget(${b.id})">🗑️ O\'chirish</button>
      </div>
    </div>`).join('');
}

async function loadBudgetCategories() {
  try {
    const res = await API.get('/categories');
    BUDGET_CATEGORIES = (res.items || []).filter((c) => c.category_type === 'expense');
    const sel = $('#budget-category');
    if (!sel) return;
    const current = sel.value;
    sel.innerHTML = '<option value="">Umumiy byudjet (barcha xarajatlar)</option>'
      + BUDGET_CATEGORIES.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join('');
    sel.value = current;
  } catch (err) { /* categories are optional in the form */ }
}

function openBudgetModal(budgetId) {
  loadBudgetCategories().then(() => {
    const existing = budgetId
      ? (window.__budgetsList || []).find((b) => b.id === budgetId)
      : null;
    $('#budget-modal-title').textContent = existing
      ? 'Tahrirlash: ' + (existing.name || existing.category_name || 'Byudjet')
      : 'Yangi byudjet';
    $('#budget-id').value = existing ? existing.id : '';
    $('#budget-category').value = existing && existing.category_id ? String(existing.category_id) : '';
    $('#budget-category').disabled = !!existing;
    $('#budget-limit').value = existing ? Number(existing.monthly_limit) : '';
    $('#budget-threshold').value = existing ? existing.alert_threshold_pct : 80;
    $('#budget-name').value = existing && existing.name ? existing.name : '';
    $('#budget-notes').value = existing && existing.notes ? existing.notes : '';
    $('#budget-modal-backdrop').classList.remove('hidden');
  });
}

function closeBudgetModal() {
  $('#budget-modal-backdrop').classList.add('hidden');
}

async function submitBudget(e) {
  e.preventDefault();
  const id = $('#budget-id').value;
  const payload = {
    category_id: $('#budget-category').value ? Number($('#budget-category').value) : null,
    monthly_limit: Number($('#budget-limit').value),
    alert_threshold_pct: Number($('#budget-threshold').value || 80),
    name: $('#budget-name').value.trim() || null,
    notes: $('#budget-notes').value.trim() || null,
  };
  try {
    if (id) {
      await API.patch('/budgets/' + id, {
        monthly_limit: payload.monthly_limit,
        alert_threshold_pct: payload.alert_threshold_pct,
        name: payload.name,
        notes: payload.notes,
      });
      toast('Byudjet yangilandi', 'success');
    } else {
      await API.post('/budgets', payload);
      toast('Byudjet yaratildi', 'success');
    }
    closeBudgetModal();
    loadBudgets();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function deleteBudget(id) {
  if (!confirm('Bu byudjetni o\'chirmoqchimisiz?')) return;
  try {
    await API.del('/budgets/' + id);
    toast('Byudjet o\'chirildi', 'success');
    loadBudgets();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function checkBudgetAlerts() {
  try {
    const res = await API.post('/budgets/check-alerts', {});
    if (res.sent > 0) {
      toast(`🔔 ${res.sent} ta ogohlantirish yuborildi`, 'info');
      refreshNotifBadge();
    } else {
      toast('Yangi ogohlantirishlar yo\'q — hammasi me\'yorida ✅', 'success');
    }
    loadBudgets();
  } catch (err) {
    toast(err.message, 'error');
  }
}


/* ---------- loans / approval odds (P1 #5) ---------- */
const LOAN_GRADE_LABELS = {
  high: 'Yuqori ehtimollik',
  medium: "O'rtacha ehtimollik",
  low: 'Past ehtimollik',
};

function loanPill(grade) {
  const cls = grade === 'high' ? 'pill-ok' : grade === 'medium' ? 'pill-warn' : 'pill-bad';
  return `<span class="pill ${cls}">${LOAN_GRADE_LABELS[grade] || grade}</span>`;
}

async function loadLoans() {
  try {
    const r = await API.get('/loans/eligibility');
    const box = $('#loans-gauge-box');
    if (!box) return;
    box.innerHTML = `
      <div class="loan-gauge">
        <div class="loan-prob">${r.probability}<small>%</small></div>
        <div class="loan-grade">${loanPill(r.grade)}</div>
        ${r.score != null ? `<div class="mini-row"><span class="mr-t">Kredit ball</span><span class="mr-a">${r.score}</span></div>` : ''}
        <div class="mini-row"><span class="mr-t">Xavf darajasi</span><span class="mr-a">${esc(r.risk_level || '—')}</span></div>
        <div class="mini-row"><span class="mr-t">Oylik daromad</span><span class="mr-a">${fmtMoney(r.monthly_income)}</span></div>
        <div class="mini-row"><span class="mr-t">Oylik qarz to\'lovi</span><span class="mr-a">${fmtMoney(r.monthly_debt_payment)}</span></div>
        ${r.label ? `<div class="mini-row"><span class="mr-t">Tavsiya</span><span class="mr-a" style="color:var(--green)">${esc(r.label)}</span></div>` : ''}
      </div>`;
    $('#loans-factors').innerHTML = (r.factors || []).map((f) => `
      <div class="mini-row">
        <div class="loan-factor-text">
          <span class="mr-t">${esc(f.label)}</span>
          <span class="mr-s">${esc(f.description)}</span>
        </div>
        <span class="pill ${f.status === 'good' ? 'pill-ok' : f.status === 'fair' ? 'pill-warn' : 'pill-bad'}">${esc(f.status)}</span>
      </div>`).join('') || '<div class="empty-state">Faktorlar yo\'q</div>';
    $('#loans-reasons').innerHTML = (r.reasons || []).map((x) => `<div class="mini-row">• ${esc(x)}</div>`).join('')
      || '<div class="empty-state">Sabablar yo\'q</div>';
    $('#loans-next').innerHTML = (r.next_steps || []).map((x) => `<div class="mini-row">→ ${esc(x)}</div>`).join('')
      || '<div class="empty-state">Tavsiyalar yo\'q</div>';
  } catch (err) {
    toast(err.message, 'error');
  }
  loadAffordability();
}

/* To'lov qobiliyati (P2 #4) — /tools/affordability. */
const AFFORD_STATUS_LABELS = {
  comfortable: 'Keng imkoniyat',
  tight: 'Cheklangan',
  limited: 'Qiyin',
  no_income: 'Daromad yo\'q',
  declared_only: 'Faqat e\'lon qilingan',
};
const AFFORD_STATUS_CLS = {
  comfortable: 'pill-ok',
  tight: 'pill-warn',
  limited: 'pill-bad',
  no_income: '',
  declared_only: 'pill-warn',
};

async function loadAffordability() {
  const box = $('#affordability-box');
  if (!box) return;
  try {
    const a = await API.get('/tools/affordability');
    const cls = AFFORD_STATUS_CLS[a.status] || '';
    const pill = `<span class="pill ${cls}">${AFFORD_STATUS_LABELS[a.status] || esc(a.status)}</span>`;
    box.innerHTML = `
      <div class="mini-row"><span class="mr-t">Holat</span><span class="mr-a">${pill}</span></div>
      <div class="mini-row"><span class="mr-t">Kuzatilgan oylik daromad (3 oy)</span><span class="mr-a">${fmtMoney(a.observed_monthly_income)}</span></div>
      <div class="mini-row"><span class="mr-t">E'lon qilingan oylik daromad</span><span class="mr-a">${fmtMoney(a.declared_monthly_income)}</span></div>
      <div class="mini-row"><span class="mr-t">Jami qarz qoldig'i</span><span class="mr-a">${fmtMoney(a.total_debt)}</span></div>
      <div class="mini-row"><span class="mr-t">Hisobiy oylik qarz yuki</span><span class="mr-a">${fmtMoney(a.estimated_monthly_debt_burden)}</span></div>
      <div class="mini-row" style="background:rgba(99,102,241,0.08);border-radius:10px">
        <span class="mr-t" style="font-weight:700">Barqaror oylik to'lov chegarasi</span>
        <span class="mr-a" style="color:var(--green);font-weight:800">${fmtMoney(a.recommended_max_installment)}</span>
      </div>
      <div class="mr-s mt">${esc(a.status_label)}</div>
      ${a.explanation ? a.explanation.map((x) => `<div class="mr-s">· ${esc(x)}</div>`).join('') : ''}
      <div class="mr-s muted mt">${esc(a.disclaimer)}</div>`;
  } catch (err) {
    box.innerHTML = `<div class="empty-state">To'lov qobiliyatini hisoblab bo'lmadi: ${esc(err.message)}</div>`;
  }
}

/* ---------- notifications bell (P0 #4) ---------- */
async function refreshNotifBadge() {
  try {
    const res = await API.get('/users/me/notifications/unread-count');
    const count = res.unread_count || 0;
    const badge = $('#notif-badge');
    if (!badge) return;
    badge.textContent = count > 99 ? '99+' : String(count);
    badge.classList.toggle('hidden', count === 0);
  } catch (err) { /* silent */ }
}

async function loadNotifications() {
  const list = $('#notif-list');
  if (!list) return;
  try {
    const res = await API.get('/users/me/notifications?limit=15');
    const items = res.items || [];
    if (!items.length) {
      list.innerHTML = '<div class="empty-state">Bildirishnomalar yo\'q</div>';
      return;
    }
    const icons = { score: '📊', budget: '💰', general: 'ℹ️', system: '⚙️' };
    list.innerHTML = items.map((n) => `
      <div class="notif-item ${n.is_read ? '' : 'unread'}" onclick="markNotifRead(${n.id})">
        <div class="notif-icon">${icons[n.type] || '🔔'}</div>
        <div class="notif-body">
          <div class="notif-title">${esc(n.title)}</div>
          <div class="notif-text">${esc(n.body)}</div>
          <div class="notif-time">${n.created_at ? new Date(n.created_at).toLocaleString() : ''}</div>
        </div>
      </div>`).join('');
  } catch (err) {
    list.innerHTML = '<div class="empty-state">Bildirishnomalarni yuklab bo\'lmadi</div>';
  }
}

async function markNotifRead(id) {
  try { await API.patch(`/users/me/notifications/${id}/read`, {}); refreshNotifBadge(); loadNotifications(); } catch (err) { /* silent */ }
}

async function markAllNotifsRead() {
  try { await API.patch('/users/me/notifications/read-all', {}); refreshNotifBadge(); loadNotifications(); } catch (err) { toast(err.message, 'error'); }
}

function toggleNotifPanel() {
  const panel = $('#notif-panel');
  if (!panel) return;
  const opening = panel.classList.contains('hidden');
  panel.classList.toggle('hidden', !opening);
  if (opening) {
    loadNotifications();
    markAllNotifsRead();
  }
}

/* ---------- exports (P1 #3) ---------- */
async function downloadExport(path, filename) {
  try {
    const res = await fetch(path, { headers: { Authorization: 'Bearer ' + TOKENS.access } });
    if (!res.ok) throw new Error('Yuklab olishda xatolik (' + res.status + ')');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast('Fayl yuklab olindi: ' + filename, 'success');
  } catch (err) {
    toast(err.message, 'error');
  }
}

/* SMS view is interactive (preview/parse buttons) — no auto-load data.
   Kept as a single no-op loader for the VIEW_LOADERS map. */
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

/* ---------- ISLAMIC FINANCE (Phase 5 — UI for /islamic + /zakat) ---------- */
const ISLAMIC_STATE = { murabaha: null, ijara: null };

function islamicLang() { return CURRENT_LANG || 'uz'; }

async function loadIslamic() {
  await Promise.allSettled([
    loadShariahStatus(),
    loadIslamicZakat(),
    loadIslamicProducts(),
    loadIslamicContracts(),
  ]);
}

async function loadShariahStatus() {
  const box = $('#islamic-status');
  if (!box) return;
  try {
    const s = await API.get('/islamic/shariah-status?lang=' + encodeURIComponent(islamicLang()));
    const scoreClass = s.compliance_score >= 80 ? 'pill-ok' : (s.compliance_score >= 50 ? 'pill-warn' : 'pill-bad');
    box.innerHTML = `
      <div class="islamic-score-row">
        <div class="islamic-score">
          <span class="islamic-score-num">${s.compliance_score}</span>
          <span class="islamic-score-max">/ 100</span>
        </div>
        <div class="islamic-score-meta">
          <div><span class="pill ${scoreClass}">${esc(s.compliance_label)}</span></div>
          <div class="mr-s">Ta'limiy indikator — diniy hukm (fatvo) emas</div>
        </div>
      </div>
      <div class="mini-list">
        <div class="mini-row">
          <span>Riba (foiz) ta'siri:</span>
          <b>${s.riba_exposure ? '<span class="pill pill-bad">Mavjud</span>' : '<span class="pill pill-ok">Yo\'q</span>'} · ${esc(s.riba_note)}</b>
        </div>
        <div class="mini-row"><span>Haram-flag xarajatlar:</span><b>${s.haram_spend_count} ta · ${fmtMoney(s.haram_spend_total)}</b></div>
        <div class="mini-row"><span>Halal ulush (xarajatlar):</span><b>${s.halal_ratio != null ? fmtPct(s.halal_ratio) : '—'}</b></div>
        <div class="mini-row"><span>Zakot — to'langan / qolgan:</span><b>${fmtMoney(s.zakat_paid)} / ${fmtMoney(s.zakat_remaining)}</b></div>
        <div class="mini-row"><span>Izoh:</span><b style="font-weight:500;color:var(--muted)">${esc(s.note)}</b></div>
      </div>`;
  } catch (err) {
    box.innerHTML = '<div class="empty-state">Shariah status yuklanmadi: ' + esc(err.message) + '</div>';
  }
}

async function loadIslamicZakat() {
  const calcEl = $('#islamic-zakat-calc');
  const annualEl = $('#islamic-zakat-annual');
  const year = new Date().getFullYear();
  const yearInput = $('#islamic-zakat-year');
  if (yearInput && !yearInput.value) yearInput.value = year;
  if (calcEl) {
    try {
      const z = await API.get('/zakat/calculate');
      calcEl.innerHTML = `
        <div class="mini-row"><span>Jami aktivlar:</span><b>${fmtMoney(z.total_assets)}</b></div>
        <div class="mini-row"><span>Jami qarzlar:</span><b style="color:var(--red)">${fmtMoney(z.total_debts)}</b></div>
        <div class="mini-row"><span>Sof aktivlar:</span><b style="color:var(--accent)">${fmtMoney(z.net_assets)}</b></div>
        <div class="mini-row"><span>Nisob miqdori (85g oltin):</span><b>${fmtMoney(z.nisab_amount)}</b></div>
        <div class="mini-row"><span>Nisobga yetdimi:</span><b>${z.nisab_met ? '<span class="pill pill-ok">Ha</span>' : '<span class="pill">Yo\'q</span>'}</b></div>
        <div class="mini-row" style="background:rgba(52,211,153,0.12)"><span>To'lanadigan Zakot (2.5%):</span><b style="font-size:16px;color:var(--green)">${fmtMoney(z.zakat_amount)}</b></div>`;
    } catch (err) {
      calcEl.innerHTML = '<div class="empty-state">Zakot hisobi yuklanmadi.</div>';
    }
  }
  if (annualEl) {
    try {
      const a = await API.get('/zakat/annual?period_year=' + year);
      annualEl.innerHTML = `
        <div class="mini-row"><span>Davr yili:</span><b>${a.period_year}</b></div>
        <div class="mini-row"><span>To'lanadigan (due):</span><b>${fmtMoney(a.zakat_due)}</b></div>
        <div class="mini-row"><span>To'langan:</span><b style="color:var(--green)">${fmtMoney(a.zakat_paid)}</b></div>
        <div class="mini-row"><span>Qolgan:</span><b style="color:var(--amber)">${fmtMoney(a.zakat_remaining)}</b></div>
        <div class="mini-row"><span>Kambag'al (asnaf) ulushi:</span><b>${fmtMoney(a.poor_share)}</b></div>
        <div class="mini-row"><span>Nisob:</span><b>${a.nisab_met ? '<span class="pill pill-ok">Yetdi</span>' : '<span class="pill">Yetmagan</span>'}</b></div>`;
    } catch (err) {
      annualEl.innerHTML = '<div class="empty-state">Yillik xulosa yuklanmadi.</div>';
    }
  }
  await loadIslamicZakatPayments();
}

async function loadIslamicZakatPayments() {
  const box = $('#islamic-zakat-payments');
  if (!box) return;
  try {
    const r = await API.get('/zakat/records');
    if (!r.items.length) {
      box.innerHTML = '<div class="empty-state">To\'lovlar tarixi bo\'sh.</div>';
      return;
    }
    box.innerHTML = r.items.map((p) => `
      <div class="mini-row">
        <span>${p.period_year} · ${fmtDate(p.paid_at)}${p.notes ? ' — ' + esc(p.notes) : ''}</span>
        <b style="color:var(--green)">${fmtMoney(p.amount)}</b>
      </div>`).join('');
  } catch (err) {
    box.innerHTML = '<div class="empty-state">To\'lovlar tarixi yuklanmadi.</div>';
  }
}

async function submitZakatPayment(e) {
  e.preventDefault();
  const amount = $('#islamic-zakat-amount').value;
  const year = $('#islamic-zakat-year').value;
  const notes = $('#islamic-zakat-notes').value.trim() || null;
  if (!amount || Number(amount) <= 0) { toast('Summani kiriting', 'error'); return; }
  const btn = $('#btn-islamic-zakat-save');
  if (btn) btn.disabled = true;
  try {
    await API.post('/zakat/records', { amount, period_year: Number(year), notes });
    toast('Zakot to\'lovi belgilandi ✅', 'success');
    $('#islamic-zakat-form').reset();
    await loadIslamicZakat();
    await loadShariahStatus();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function loadIslamicProducts() {
  const box = $('#islamic-products');
  if (!box) return;
  try {
    const items = await API.get('/islamic/products?lang=' + encodeURIComponent(islamicLang()));
    if (!items.length) {
      box.innerHTML = '<div class="empty-state">Katalog bo\'sh.</div>';
      return;
    }
    box.innerHTML = items.map((p) => `
      <div class="mini-row">
        <span>
          <b>${esc(p.name)}</b>
          ${p.available ? '<span class="pill pill-ok">faol</span>' : '<span class="pill pill-warn">loyiha</span>'}
          <span class="mr-s"> · ${esc(p.shariah_basis)}</span>
        </span>
      </div>
      <div class="mini-row" style="padding-left:12px"><span class="mr-s">${esc(p.description)}</span></div>`).join('');
  } catch (err) {
    box.innerHTML = '<div class="empty-state">Katalog yuklanmadi.</div>';
  }
}

async function runMurabahaQuote(e) {
  e.preventDefault();
  const result = $('#murabaha-result');
  if (!result) return;
  const asset = $('#murabaha-asset').value;
  if (!asset || Number(asset) <= 0) { toast('Aktiv qiymatini kiriting', 'error'); return; }
  const markup = $('#murabaha-markup').value || 0;
  const term = $('#murabaha-term').value || 12;
  result.innerHTML = '<div class="ai-placeholder">Hisoblanmoqda...</div>';
  try {
    const q = await API.get('/islamic/murabaha/calculator?asset_value=' + encodeURIComponent(asset)
      + '&markup_pct=' + encodeURIComponent(markup)
      + '&installments=' + encodeURIComponent(term));
    ISLAMIC_STATE.murabaha = q;
    result.innerHTML = renderMurabahaQuote(q);
    const saveBox = $('#murabaha-save-box');
    if (saveBox) saveBox.classList.remove('hidden');
  } catch (err) {
    result.innerHTML = '<div class="empty-state">' + esc(err.message) + '</div>';
  }
}

function renderMurabahaQuote(q) {
  const rows = (q.schedule || []).map((r) => `
    <tr><td>${r.month}</td><td>${fmtMoney(r.installment)}</td><td>${fmtMoney(r.balance)}</td></tr>`).join('');
  return `
    <div class="mini-list">
      <div class="mini-row"><span>Aktiv tannarxi (cost):</span><b>${fmtMoney(q.asset_value)}</b></div>
      <div class="mini-row"><span>Ochiq ustama (profit):</span><b>${fmtMoney(q.markup_amount)} <span class="mr-s">(${q.markup_pct}%)</span></b></div>
      <div class="mini-row"><span>Jami to'lov:</span><b style="color:var(--accent)">${fmtMoney(q.total_amount)}</b></div>
      <div class="mini-row" style="background:rgba(99,102,241,0.12)"><span>Oylik to'lov (${q.installments} oy):</span><b style="font-size:16px;color:var(--accent)">${fmtMoney(q.installment_amount)}</b></div>
    </div>
    <p class="ai-desc mt">${esc(q.disclaimer)}</p>
    <details class="islamic-schedule">
      <summary>To'lov jadvalini ko'rish</summary>
      <table class="islamic-table">
        <thead><tr><th>Oy</th><th>To'lov</th><th>Qoldiq</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </details>`;
}

async function runIjaraQuote(e) {
  e.preventDefault();
  const result = $('#ijara-result');
  if (!result) return;
  const asset = $('#ijara-asset').value;
  const rental = $('#ijara-rental').value;
  if (!asset || Number(asset) <= 0) { toast('Aktiv qiymatini kiriting', 'error'); return; }
  if (!rental || Number(rental) <= 0) { toast('Oylik ijara summasini kiriting', 'error'); return; }
  const term = $('#ijara-term').value || 12;
  const feePct = Number($('#ijara-ownership-pct').value || 0) / 100; // API: 0-1 (1% = 0.01)
  result.innerHTML = '<div class="ai-placeholder">Hisoblanmoqda...</div>';
  try {
    const q = await API.get('/islamic/ijara/calculator?asset_value=' + encodeURIComponent(asset)
      + '&lease_term_months=' + encodeURIComponent(term)
      + '&rental_monthly=' + encodeURIComponent(rental)
      + '&ownership_fee_pct=' + encodeURIComponent(feePct));
    ISLAMIC_STATE.ijara = q;
    result.innerHTML = renderIjaraQuote(q);
    const saveBox = $('#ijara-save-box');
    if (saveBox) saveBox.classList.remove('hidden');
  } catch (err) {
    result.innerHTML = '<div class="empty-state">' + esc(err.message) + '</div>';
  }
}

function renderIjaraQuote(q) {
  const rows = (q.schedule || []).map((r) => `
    <tr><td>${r.month}</td><td>${fmtMoney(r.rental)}</td><td>${fmtMoney(r.ownership_fee)}</td><td>${fmtMoney(r.total_period)}</td></tr>`).join('');
  return `
    <div class="mini-list">
      <div class="mini-row"><span>Aktiv qiymati:</span><b>${fmtMoney(q.asset_value)}</b></div>
      <div class="mini-row"><span>Ijara muddati:</span><b>${q.lease_term_months} oy</b></div>
      <div class="mini-row"><span>Oylik ijara:</span><b>${fmtMoney(q.rental_monthly)}</b></div>
      <div class="mini-row"><span>Mulk o'tkazish to'lovi:</span><b>${fmtMoney(q.ownership_fee)}</b></div>
      <div class="mini-row" style="background:rgba(34,211,238,0.12)"><span>Jami to'lov:</span><b style="font-size:16px;color:var(--accent-2)">${fmtMoney(q.total_amount)}</b></div>
    </div>
    <p class="ai-desc mt">${esc(q.disclaimer)}</p>
    <details class="islamic-schedule">
      <summary>Ijara jadvalini ko'rish</summary>
      <table class="islamic-table">
        <thead><tr><th>Oy</th><th>Ijara</th><th>Mulk to'lovi</th><th>Davr jami</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </details>`;
}

async function saveMurabahaDraft() {
  const q = ISLAMIC_STATE.murabaha;
  if (!q) { toast('Avval Murabaha hisobini bajaring', 'error'); return; }
  const name = $('#murabaha-save-name').value.trim();
  if (!name) { toast('Aktiv nomini kiriting', 'error'); return; }
  const advance = $('#murabaha-save-advance').value || 0;
  const btn = $('#btn-murabaha-save');
  if (btn) btn.disabled = true;
  try {
    await API.post('/islamic/contracts', {
      product_type: 'murabaha',
      asset_name: name,
      asset_value: q.asset_value,
      markup_pct: q.markup_pct,
      installments: q.installments,
      advance_payment: advance,
    });
    toast('Murabaha loyihasi saqlandi ✅', 'success');
    $('#murabaha-save-name').value = '';
    $('#murabaha-save-advance').value = '0';
    const saveBox = $('#murabaha-save-box');
    if (saveBox) saveBox.classList.add('hidden');
    await loadIslamicContracts();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function saveIjaraDraft() {
  const q = ISLAMIC_STATE.ijara;
  if (!q) { toast('Avval Ijara hisobini bajaring', 'error'); return; }
  const name = $('#ijara-save-name').value.trim();
  if (!name) { toast('Aktiv nomini kiriting', 'error'); return; }
  const advance = $('#ijara-save-advance').value || 0;
  const btn = $('#btn-ijara-save');
  if (btn) btn.disabled = true;
  try {
    await API.post('/islamic/contracts', {
      product_type: 'ijara',
      asset_name: name,
      asset_value: q.asset_value,
      rental_monthly: q.rental_monthly,
      lease_term_months: q.lease_term_months,
      advance_payment: advance,
    });
    toast('Ijara loyihasi saqlandi ✅', 'success');
    $('#ijara-save-name').value = '';
    $('#ijara-save-advance').value = '0';
    const saveBox = $('#ijara-save-box');
    if (saveBox) saveBox.classList.add('hidden');
    await loadIslamicContracts();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

const CONTRACT_STATUS_META = {
  draft: { label: 'Draft', cls: 'pill' },
  submitted: { label: 'Taqdim etilgan', cls: 'pill-warn' },
  under_review: { label: "Ko'rib chiqilmoqda", cls: 'pill-warn' },
  approved_sim: { label: 'Tasdiqlandi (sim)', cls: 'pill-ok' },
  rejected: { label: 'Rad etildi', cls: 'pill-bad' },
  cancelled: { label: 'Bekor qilindi', cls: 'pill' },
};

function contractStatusMeta(status) {
  return CONTRACT_STATUS_META[status] || { label: status, cls: 'pill' };
}

function renderIslamicContractRow(c, isAdmin) {
  const isMura = c.product_type === 'murabaha';
  const meta = isMura
    ? c.installments + ' oy · oyiga ' + fmtMoney(c.installment_amount)
    : c.lease_term_months + ' oy · ijara ' + fmtMoney(c.rental_monthly);
  const status = contractStatusMeta(c.status);
  const owner = isAdmin ? ` · ${esc(c.owner_email)}` : '';
  let actions = '';
  if (!isAdmin) {
    if (c.status === 'draft') {
      actions = `
        <button class="btn btn-primary btn-sm" data-contract-submit="${c.id}" type="button">Taqdim etish</button>
        <button class="btn btn-outline btn-sm" data-contract-cancel="${c.id}" type="button">Bekor qilish</button>`;
    } else if (c.status === 'submitted') {
      actions = `<button class="btn btn-outline btn-sm" data-contract-cancel="${c.id}" type="button">Bekor qilish</button>`;
    }
  } else if (c.status === 'submitted') {
    actions = `<button class="btn btn-outline btn-sm" data-contract-admin="under_review" data-contract-id="${c.id}" type="button">Ko'rib chiqish</button>`;
  } else if (c.status === 'under_review') {
    actions = `
      <button class="btn btn-outline btn-sm" data-contract-admin="approved_sim" data-contract-id="${c.id}" type="button">Tasdiqlash (sim)</button>
      <button class="btn btn-outline btn-sm" data-contract-admin="rejected" data-contract-id="${c.id}" type="button">Rad etish</button>`;
  }
  const reviewNote = c.review_note
    ? `<div class="mini-row" style="padding-left:12px"><span>Ko'rib chiqish izohi:</span><b style="font-weight:500;color:var(--muted)">${esc(c.review_note)}</b></div>`
    : '';
  return `
    <div class="islamic-contract">
      <div class="mini-row">
        <span>#${c.id} · <b>${esc(c.asset_name)}</b> <span class="pill ${status.cls}">${status.label}</span>${owner}</span>
        <b>${fmtMoney(c.total_amount != null ? c.total_amount : c.asset_value)}</b>
      </div>
      <div class="mini-row" style="padding-left:12px">
        <span class="mr-s">${isMura ? 'Murabaha' : 'Ijara'} · ${meta} · qoldiq ${fmtMoney(c.remaining_balance)}</span>
      </div>
      ${reviewNote}
      <div class="contract-actions">
        ${actions}
        <button class="btn btn-outline btn-sm" data-contract-history="${c.id}" type="button">Tarix</button>
      </div>
      <div id="contract-history-${c.id}" class="contract-history hidden"></div>
    </div>`;
}

async function loadIslamicContracts() {
  const box = $('#islamic-contracts');
  if (!box) return;
  const isAdmin = !!(CURRENT_USER && CURRENT_USER.role === 'admin');
  const filter = $('#contracts-admin-filter');
  if (filter) filter.classList.toggle('hidden', !isAdmin);
  const url = isAdmin
    ? '/islamic/admin/contracts' + (filter && filter.value ? '?status=' + encodeURIComponent(filter.value) : '')
    : '/islamic/contracts';
  try {
    const r = await API.get(url);
    if (!r.items.length) {
      box.innerHTML = `<div class="empty-state">Hozircha shartnoma loyihasi yo'q. Kalkulyatorda hisoblab, «Loyiha sifatida saqlash» tugmasini bosing.<br>
        <button type="button" class="btn btn-outline btn-sm mt" onclick="document.getElementById('murabaha-calculator').scrollIntoView({behavior:'smooth'})">🧮 Murabaha kalkulyatori</button>
      </div>`;
      return;
    }
    box.innerHTML = r.items.map((c) => renderIslamicContractRow(c, isAdmin)).join('');
  } catch (err) {
    box.innerHTML = '<div class="empty-state">Shartnomalar yuklanmadi.</div>';
  }
}

async function submitContract(id) {
  if (!confirm('Shartnomani ichki ko\'rib chiqishga taqdim etishni tasdiqlaysizmi?')) return;
  try {
    await API.post(`/islamic/contracts/${id}/submit`);
    toast('Shartnoma taqdim etildi ✅', 'success');
    await loadIslamicContracts();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function cancelContract(id) {
  if (!confirm('Shartnomani bekor qilishni tasdiqlaysizmi?')) return;
  try {
    await API.post(`/islamic/contracts/${id}/cancel`);
    toast('Shartnoma bekor qilindi', 'success');
    await loadIslamicContracts();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function adminTransitionContract(id, action) {
  const labels = { under_review: "Ko'rib chiqish", approved_sim: 'Tasdiqlash (sim)', rejected: 'Rad etish' };
  let note = null;
  if (action === 'rejected') {
    note = prompt('Rad etish sababini kiriting (majburiy):');
    if (note === null) return;
    if (!note.trim()) { toast('Rad etish uchun izoh majburiy', 'error'); return; }
  } else if (!confirm(`${labels[action]} amalini tasdiqlaysizmi? (Simulyatsiya — bank qarori emas)`)) {
    return;
  }
  try {
    await API.post(`/islamic/admin/contracts/${id}/transition`, { action, note });
    toast(`${labels[action]} bajarildi ✅`, 'success');
    await loadIslamicContracts();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function loadContractHistory(id) {
  const panel = $('#contract-history-' + id);
  if (!panel) return;
  if (!panel.classList.contains('hidden')) { panel.classList.add('hidden'); return; }
  panel.classList.remove('hidden');
  panel.innerHTML = '<div class="ai-placeholder">Yuklanmoqda...</div>';
  try {
    const r = await API.get(`/islamic/contracts/${id}/history`);
    panel.innerHTML = r.items.length
      ? r.items.map((e) => `
          <div class="mini-row" style="padding-left:12px">
            <span>${esc(e.action)}</span>
            <b style="font-weight:500">${esc(e.from_status || '—')} → ${esc(e.to_status || '—')}${e.note ? ' · ' + esc(e.note) : ''}</b>
          </div>`).join('')
      : '<div class="empty-state">Audit tarixi bo\'sh.</div>';
  } catch (err) {
    panel.innerHTML = '<div class="empty-state">Tarix yuklanmadi: ' + esc(err.message) + '</div>';
  }
}


document.addEventListener('DOMContentLoaded', () => {
  applyTheme(THEME_LS.get());
  setLanguage(LANG_LS.get());
  init();
  loadMeta(); // Phase 7: adapt UI to /meta (demo/passport flags) — non-blocking.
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







/* ---------- CARDS (Mening kartalarim) ---------- */
const CARDS_STATE = { current: null, type: '', search: '', page: 1, perPage: 10, total: 0, list: [] };

const CARD_STATUS_LABELS = { active: 'Faol', frozen: 'Muzlatilgan', locked: 'Qulflangan', closed: 'Yopilgan' };
const CARD_TYPE_LABELS = { debit: 'Debit', credit: 'Kredit' };
const NETWORK_LABELS = { humo: 'Humo', uzcard: 'Uzcard', visa: 'Visa', mastercard: 'Mastercard' };
const HEALTH_BAND_LABELS = { excellent: "A'lo", good: 'Yaxshi', average: "O'rtacha", needs_improvement: 'Yaxshilash kerak' };

const CARD_ICON_CHIP =
  '<svg viewBox="0 0 24 24" width="22" height="18" fill="none" aria-hidden="true">' +
  '<rect x="2" y="4" width="20" height="16" rx="3" fill="rgba(255,255,255,0.92)"/>' +
  '<rect x="7" y="8" width="10" height="8" rx="1.5" fill="none" stroke="rgba(0,0,0,0.6)" stroke-width="1.2"/>' +
  '<path d="M9 8v8M12 8v8M15 8v8M7 11h10M7 14h10" stroke="rgba(0,0,0,0.45)" stroke-width="1"/></svg>';
const CARD_ICON_CONTACTLESS =
  '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true">' +
  '<path d="M7.5 9.5a4.5 4.5 0 0 1 0 5"/><path d="M11 7a9 9 0 0 1 0 10"/><path d="M14.5 4.5a13 13 0 0 1 0 15"/></svg>';

function cardMasked(c) {
  return c.masked_number || '\u2022\u2022\u2022\u2022 \u2022\u2022\u2022\u2022 \u2022\u2022\u2022\u2022 ' + c.last4;
}

async function loadCards() {
  CARDS_STATE.current = null;
  CARDS_STATE.page = 1;
  const listView = $('#cards-list-view');
  const detailView = $('#card-detail-view');
  if (listView) listView.classList.remove('hidden');
  if (detailView) detailView.classList.add('hidden');
  try {
    const data = await API.get('/cards');
    CARDS_STATE.list = data.items || [];
    renderCardsGrid();
  } catch (err) {
    toast(err.message || 'Kartalarni yuklashda xatolik', 'error');
  }
}

function cardFaceHTML(c) {
  const statusBadge = c.status !== 'active'
    ? `<span class="cf-status cf-status-${c.status}">${CARD_STATUS_LABELS[c.status] || c.status}</span>`
    : '';
  const defaultBadge = c.is_default ? '<span class="cf-default">★ Asosiy</span>' : '';
  return `<div class="card-face ${c.color}${c.status !== 'active' ? ' cf-dimmed' : ''}" onclick="openCard(${c.id})" role="button" tabindex="0">
      <div class="cf-top">
        <span class="cf-network">${NETWORK_LABELS[c.network] || (c.network || 'CARD').toUpperCase()}</span>
        <span class="cf-chip-svg">${CARD_ICON_CONTACTLESS}</span>
      </div>
      <div class="cf-chip">${CARD_ICON_CHIP}</div>
      <div class="cf-number">${cardMasked(c)}</div>
      <div class="cf-bottom">
        <div class="cf-col">
          <div class="cf-label">Karta egasi</div>
          <div class="cf-holder">${c.card_holder || '—'}</div>
        </div>
        <div class="cf-col">
          <div class="cf-label">Bank</div>
          <div class="cf-bank">${c.bank_name || '—'}</div>
        </div>
      </div>
      ${statusBadge}${defaultBadge}
      <div class="cf-actions">
        <button class="cf-btn" title="Sozlamalar" onclick="event.stopPropagation();openCardSettings(${c.id})">⚙</button>
        <button class="cf-btn" title="O'chirish" onclick="event.stopPropagation();deleteCard(${c.id})">🗑</button>
        ${c.is_default ? '' : `<button class="cf-btn" title="Asosiy karta qilish" onclick="event.stopPropagation();setDefaultCard(${c.id})">★</button>`}
      </div>
      <div class="cf-tx-count">${c.linked_transaction_count || 0} tranzaksiya</div>
    </div>`;
}

function renderCardsGrid() {
  const grid = $('#cards-grid');
  if (!grid) return;
  const cards = CARDS_STATE.list;
  if (!cards.length) {
    grid.innerHTML = '<div class="empty-state card">Hozircha karta yo\'q. Birinchi kartangizni qo\'shing — AI tahlil darhol boshlanadi. 💳</div>';
    return;
  }
  grid.innerHTML = cards.map(cardFaceHTML).join('');
}

async function openCard(id) {
  CARDS_STATE.current = id;
  CARDS_STATE.type = '';
  CARDS_STATE.search = '';
  CARDS_STATE.page = 1;
  const searchEl = $('#card-tx-search');
  if (searchEl) searchEl.value = '';
  const typeEl = $('#card-tx-type');
  if (typeEl) typeEl.value = '';
  const listView = $('#cards-list-view');
  const detailView = $('#card-detail-view');
  if (listView) listView.classList.add('hidden');
  if (detailView) detailView.classList.remove('hidden');
  const card = CARDS_STATE.list.find((c) => c.id === id);
  if (card) {
    renderCardHero(card);
    renderCardSecurity(card);
  }
  if (detailView) detailView.scrollIntoView({ block: 'start', behavior: 'smooth' });
  await Promise.all([loadCardAnalytics(), loadCardTransactions()]);
}


function renderCardHero(card) {
  const hero = $('#card-detail-hero');
  if (!hero) return;
  const statusBadge = card.status !== 'active'
    ? `<span class="cf-status cf-status-${card.status}">${CARD_STATUS_LABELS[card.status]}</span>`
    : '';
  hero.innerHTML = `
    <div class="card-detail-grid">
      <div class="card-face lg ${card.color}${card.status !== 'active' ? ' cf-dimmed' : ''}">
        <div class="cf-top">
          <span class="cf-network">${NETWORK_LABELS[card.network] || (card.network || 'CARD').toUpperCase()}</span>
          <span class="cf-chip-svg">${CARD_ICON_CONTACTLESS}</span>
        </div>
        <div class="cf-chip">${CARD_ICON_CHIP}</div>
        <div class="cf-number">${cardMasked(card)}</div>
        <div class="cf-bottom">
          <div class="cf-col">
            <div class="cf-label">Karta egasi</div>
            <div class="cf-holder">${card.card_holder || '—'}</div>
          </div>
          <div class="cf-col">
            <div class="cf-label">Bank</div>
            <div class="cf-bank">${card.bank_name || '—'}</div>
          </div>
        </div>
        ${statusBadge}
      </div>
      <div class="card-detail-meta">
        <div class="card-head-row">
          <h3>${card.name}</h3>
          ${card.is_default
            ? '<span class="badge badge-primary">★ Asosiy</span>'
            : `<button class="btn btn-outline btn-sm" onclick="setDefaultCard(${card.id})">Asosiy qilish</button>`}
        </div>
        <p class="muted">${CARD_TYPE_LABELS[card.card_type] || card.card_type} · ${card.currency} · ${card.bank_name || 'Bank noma\'lum'}</p>
        <div id="card-stats-tiles" class="card-detail-stats"></div>
        <div class="btn-row">
          <button class="btn btn-outline btn-sm" onclick="openCardSettings(${card.id})">⚙️ Sozlamalar</button>
          <button class="btn btn-outline btn-sm" onclick="deleteCard(${card.id})">🗑 O'chirish</button>
        </div>
      </div>
    </div>`;
}

function renderCardStats(s) {
  const tilesEl = $('#card-stats-tiles');
  if (!tilesEl) return;
  const tiles = [
    { label: 'Joriy balans', value: fmtMoney(s.current_balance), hint: 'Simulyatsiya', tone: s.current_balance >= 0 ? 'pos' : 'neg' },
    { label: 'Bugungi xarajat', value: fmtMoney(s.today_spending) },
    { label: 'Haftalik xarajat', value: fmtMoney(s.weekly_spending) },
    { label: 'Oylik xarajat', value: fmtMoney(s.monthly_spending) },
    { label: "O'rtacha tranzaksiya", value: fmtMoney(s.average_transaction) },
    { label: 'Tranzaksiyalar soni', value: String(s.transaction_count) },
  ];
  tilesEl.innerHTML = tiles.map((t) => `
    <div class="stat-tile">
      <div class="stat-label">${t.label}</div>
      <div class="stat-value ${t.tone || ''}">${t.value}</div>
      ${t.hint ? `<div class="stat-hint">${t.hint}</div>` : ''}
    </div>`).join('');
}

async function loadCardAnalytics() {
  const id = CARDS_STATE.current;
  if (!id) return;
  try {
    const a = await API.get(`/cards/${id}/analytics`);
    renderCardStats(a.spending);
    renderCardHealth(a.health);
    renderCardInsights(a.insights);
    renderCardCategories(a.categories);
    renderCardTrend(a.monthly_trend);
  } catch (err) {
    toast(err.message || "Karta tahlilini yuklashda xatolik", 'error');
  }
}


function renderCardHealth(h) {
  const box = $('#card-health-box');
  if (!box) return;
  const tone = h.band === 'excellent' ? 'pos' : h.band === 'good' ? 'good' : h.band === 'average' ? 'warn' : 'neg';
  const factors = (h.factors || []).map((f) => `
    <div class="health-factor">
      <div class="health-factor-head"><span>${esc(f.label)}</span><b>${f.value}</b></div>
      <div class="health-bar"><i class="health-bar-fill level-${f.status}" style="width:${f.value}%"></i></div>
    </div>`).join('');
  box.innerHTML = `
    <div class="health-score">
      <div class="health-ring ${tone}" style="--score:${Math.round(h.score * 3.6)}deg">
        <div class="health-ring-inner"><b>${h.score}</b><span>/100</span></div>
      </div>
      <div>
        <div class="health-band">${HEALTH_BAND_LABELS[h.band] || h.band}</div>
        <p class="muted">AI 6 omil bo'yicha hisoblaydi: daromad barqarorligi, sarflash xulq-atvori, limitga rioya, qarz nisbati, tejamkorlik va to'lov izchilligi.</p>
      </div>
    </div>
    <div class="health-factors">${factors}</div>`;
}

function renderCardInsights(list) {
  const box = $('#card-insights');
  if (!box) return;
  if (!list || !list.length) {
    box.innerHTML = '<div class="empty-state">Insight\'lar yo\'q — karta bo\'yicha tranzaksiyalar qo\'shing.</div>';
    return;
  }
  box.innerHTML = list.map((i) => `
    <div class="insight-card ${i.kind}">
      <div class="insight-icon">${i.icon}</div>
      <div class="insight-body">
        <div class="insight-title">${esc(i.title)}</div>
        <div class="insight-desc">${esc(i.description)}</div>
      </div>
    </div>`).join('');
}

function renderCardCategories(items) {
  const bars = $('#card-categories-bars');
  if (!bars) return;
  if (!items || !items.length) {
    bars.innerHTML = '<div class="empty-state">Bu oy kategoriya bo\'yicha xarajatlar yo\'q.</div>';
    if (window.Chart && charts['chart-card-categories']) charts['chart-card-categories'].destroy();
    return;
  }
  const top = items.slice(0, 8);
  bars.innerHTML = top.map((c) => `
    <div class="cat-bar">
      <div class="cat-bar-head"><span>${esc(c.category_name)}</span><b>${fmtMoney(c.amount)}</b></div>
      <div class="cat-bar-track"><i class="cat-bar-fill" style="width:${Math.min(100, Number(c.percentage))}%"></i></div>
    </div>`).join('');
  if (window.Chart) {
    makeChart('chart-card-categories', () => {
      const palette = CAT_PALETTE || ['#6366f1', '#8b5cf6', '#10b981', '#f59e0b', '#06b6d4', '#ef4444', '#84cc16', '#ec4899'];
      return {
        type: 'doughnut',
        data: {
          labels: top.map((c) => c.category_name),
          datasets: [{ data: top.map((c) => Number(c.amount)), backgroundColor: palette, borderWidth: 0 }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: '64%',
          plugins: {
            legend: { display: true, position: 'bottom', labels: { boxWidth: 10, usePointStyle: true } },
          },
        },
      };
    });
  }
}

function renderCardTrend(trend) {
  if (!window.Chart) return;
  makeChart('chart-card-trend', () => ({
    type: 'bar',
    data: {
      labels: trend.months || [],
      datasets: [
        { label: 'Kirim', data: (trend.income || []).map(Number), backgroundColor: 'rgba(16,185,129,0.75)', borderRadius: 4 },
        { label: 'Chiqim', data: (trend.expense || []).map(Number), backgroundColor: 'rgba(99,102,241,0.75)', borderRadius: 4 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: { beginAtZero: true, ticks: { callback: (v) => (Math.abs(v) >= 1000000 ? (v / 1000000).toFixed(1) + 'M' : Math.abs(v) >= 1000 ? (v / 1000).toFixed(0) + 'K' : v) } },
      },
      plugins: { legend: { display: true, position: 'bottom' } },
    },
  }));
}


async function loadCardTransactions() {
  const id = CARDS_STATE.current;
  const listEl = $('#card-transactions');
  if (!id || !listEl) return;
  const params = new URLSearchParams({ skip: (CARDS_STATE.page - 1) * CARDS_STATE.perPage, limit: CARDS_STATE.perPage });
  if (CARDS_STATE.type) params.set('transaction_type', CARDS_STATE.type);
  if (CARDS_STATE.search) params.set('search', CARDS_STATE.search);
  try {
    const data = await API.get(`/cards/${id}/transactions?${params.toString()}`);
    CARDS_STATE.total = data.total || 0;
    renderCardTransactions(data.items || []);
  } catch (err) {
    listEl.innerHTML = `<div class="empty-state">${esc(err.message || 'Xatolik')}</div>`;
  }
}

function renderCardTransactions(items) {
  const listEl = $('#card-transactions');
  if (!listEl) return;
  if (!items.length) {
    listEl.innerHTML = '<div class="empty-state">Karta bo\'yicha tranzaksiyalar yo\'q.</div>';
  } else {
    listEl.innerHTML = items.map((t) => `
      <div class="tx-row">
        <div class="tx-cat">${esc(t.category || '—')}</div>
        <div class="tx-main">
          <div class="tx-merchant">${esc(t.merchant_name || '—')}</div>
          <div class="tx-sub">${fmtDate(t.transaction_date)}${t.source === 'csv' ? ' · CSV' : ''}</div>
        </div>
        <div class="tx-amount ${t.transaction_type === 'income' ? 'income' : 'expense'}">
          ${t.transaction_type === 'income' ? '+' : '−'}${fmtMoney(t.amount)}
        </div>
      </div>`).join('');
  }
  const totalPages = Math.max(1, Math.ceil(CARDS_STATE.total / CARDS_STATE.perPage));
  const pagEl = $('#card-tx-pagination');
  if (pagEl) {
    pagEl.innerHTML = `
      <button class="btn btn-ghost btn-sm" ${CARDS_STATE.page <= 1 ? 'disabled' : ''} onclick="cardTxPage(${CARDS_STATE.page - 1})">←</button>
      <span class="pagination-info">${CARDS_STATE.page} / ${totalPages}</span>
      <button class="btn btn-ghost btn-sm" ${CARDS_STATE.page >= totalPages ? 'disabled' : ''} onclick="cardTxPage(${CARDS_STATE.page + 1})">→</button>`;
  }
}

function cardTxPage(page) {
  if (page < 1) return;
  CARDS_STATE.page = page;
  loadCardTransactions();
}


function renderCardSecurity(card) {
  const panel = $('#card-security-panel');
  if (!panel) return;
  const isActive = card.status === 'active';
  const isFrozen = card.status === 'frozen';
  const isLocked = card.status === 'locked';
  panel.innerHTML = `
    <div class="security-row">
      <div class="security-info">
        <b>${isFrozen ? '❄️ Muzlatilgan' : isLocked ? '🔒 Qulflangan' : '🟢 Faol'}</b>
        <span class="muted">Karta holati: ${CARD_STATUS_LABELS[card.status] || card.status}</span>
      </div>
      <div class="btn-row">
        ${isActive ? `<button class="btn btn-outline btn-sm" onclick="cardStatusAction(${card.id},'freeze')">❄️ Muzlatish</button>` : ''}
        ${isFrozen ? `<button class="btn btn-outline btn-sm" onclick="cardStatusAction(${card.id},'unfreeze')">☀️ Muzdan tushirish</button>` : ''}
        ${!isLocked ? `<button class="btn btn-outline btn-sm" onclick="cardStatusAction(${card.id},'lock')">🔒 Qulflash</button>` : ''}
        ${isLocked ? `<button class="btn btn-outline btn-sm" onclick="cardStatusAction(${card.id},'unlock')">🔓 Qulfni ochish</button>` : ''}
      </div>
    </div>
    <div class="security-grid">
      <div class="security-item">
        <span class="muted">Kunlik limit</span>
        <b>${card.daily_spending_limit != null ? fmtMoney(card.daily_spending_limit) : 'Limit yo\'q'}</b>
      </div>
      <div class="security-item">
        <span class="muted">Oylik limit</span>
        <b>${card.monthly_spending_limit != null ? fmtMoney(card.monthly_spending_limit) : 'Limit yo\'q'}</b>
      </div>
      <div class="security-item">
        <span class="muted">Onlayn to'lovlar</span>
        <b>${card.allow_online ? 'Ruxsat berilgan' : 'Taqiqlangan'}</b>
      </div>
    </div>
    <p class="muted">⚠️ Freeze/lock/limit holatlari bank API integratsiyasigacha TMLScore tomonidan simulyatsiya qilinadi.</p>`;
}

async function setDefaultCard(id) {
  try {
    await API.post(`/cards/${id}/set-default`);
    toast('Karta asosiy qilindi', 'success');
    await loadCards();
    if (CARDS_STATE.current === id) {
      const data = await API.get('/cards');
      CARDS_STATE.list = data.items || [];
      const card = CARDS_STATE.list.find((c) => c.id === id);
      if (card) renderCardHero(card);
    }
  } catch (err) { toast(err.message || 'Xatolik', 'error'); }
}

async function deleteCard(id) {
  if (!confirm(`"${(CARDS_STATE.list.find((c) => c.id === id) || {}).name || 'Karta'}" o'chirilsinmi? Tranzaksiyalar saqlanadi.`)) return;
  try {
    await API.del(`/cards/${id}`);
    toast('Karta o\'chirildi', 'success');
    await loadCards();
  } catch (err) { toast(err.message || 'Xatolik', 'error'); }
}

async function cardStatusAction(id, action) {
  try {
    const updated = await API.post(`/cards/${id}/${action}`);
    toast('Holat yangilandi', 'success');
    const idx = CARDS_STATE.list.findIndex((c) => c.id === id);
    if (idx >= 0) CARDS_STATE.list[idx] = updated;
    if (CARDS_STATE.current === id) {
      renderCardHero(updated);
      renderCardSecurity(updated);
    } else {
      renderCardsGrid();
    }
  } catch (err) { toast(err.message || 'Xatolik', 'error'); }
}

async function adoptCardTransactions() {
  const id = CARDS_STATE.current;
  if (!id) return;
  try {
    const res = await API.post(`/cards/${id}/adopt`);
    toast(`${res.linked_count} ta tranzaksiya kartaga ulandi`, 'success');
    await Promise.all([loadCardAnalytics(), loadCardTransactions()]);
  } catch (err) { toast(err.message || 'Xatolik', 'error'); }
}

async function sendCardNotifications() {
  const id = CARDS_STATE.current;
  if (!id) return;
  try {
    const res = await API.post(`/cards/${id}/send-notifications`);
    if (res.sent_count > 0) toast(`${res.sent_count} ta smart-bildirishnoma yuborildi`, 'success');
    else toast('Yangi bildirishnomalar yo\'q (7 kun ichida allaqachon yuborilgan)', 'info');
  } catch (err) { toast(err.message || 'Xatolik', 'error'); }
}


function openCardModal() {
  $('#card-modal-backdrop').classList.remove('hidden');
  const form = $('#card-form');
  form.reset();
  $('#card-name').value = `Karta ${(CARDS_STATE.list.length || 0) + 1}`;
  $('#card-color').value = 'indigo';
  $$('#card-color-picker .color-dot').forEach((d, i) => d.classList.toggle('active', i === 0));
  setTimeout(() => $('#card-last4').focus(), 50);
}

function closeCardModal() {
  $('#card-modal-backdrop').classList.add('hidden');
}

async function submitCard(e) {
  e.preventDefault();
  const last4 = $('#card-last4').value.trim();
  if (!/^\d{4}$/.test(last4)) {
    toast('Oxirgi 4 ta raqam faqat raqamlardan iborat bo\'lishi kerak (masalan: 1234)', 'error');
    return;
  }
  const payload = {
    name: $('#card-name').value.trim(),
    card_type: $('#card-type').value,
    network: $('#card-network').value || null,
    bank_name: $('#card-bank').value.trim() || null,
    last4,
    card_holder: $('#card-holder').value.trim() || null,
    currency: $('#card-currency').value,
    color: $('#card-color').value,
    is_default: $('#card-default').checked,
    adopt_unlinked: $('#card-adopt').checked,
  };
  try {
    await API.post('/cards', payload);
    closeCardModal();
    toast('Karta muvaffaqiyatli qo\'shildi', 'success');
    await loadCards();
  } catch (err) { toast(err.message || 'Karta qo\'shishda xatolik', 'error'); }
}

async function openCardSettings(id) {
  const card = CARDS_STATE.list.find((c) => c.id === id);
  if (!card) return;
  $('#settings-card-name').value = card.name || '';
  $('#settings-daily-limit').value = card.daily_spending_limit != null ? card.daily_spending_limit : '';
  $('#settings-monthly-limit').value = card.monthly_spending_limit != null ? card.monthly_spending_limit : '';
  $('#settings-online').checked = !!card.allow_online;
  $('#settings-default').checked = !!card.is_default;
  $('#card-settings-form').dataset.cardId = String(id);
  $('#card-settings-modal-backdrop').classList.remove('hidden');
}

function closeCardSettings() {
  $('#card-settings-modal-backdrop').classList.add('hidden');
}

async function submitCardSettings(e) {
  e.preventDefault();
  const id = Number($('#card-settings-form').dataset.cardId);
  const payload = {
    name: $('#settings-card-name').value.trim(),
    daily_spending_limit: $('#settings-daily-limit').value === '' ? null : Number($('#settings-daily-limit').value),
    monthly_spending_limit: $('#settings-monthly-limit').value === '' ? null : Number($('#settings-monthly-limit').value),
    allow_online: $('#settings-online').checked,
    is_default: $('#settings-default').checked,
  };
  try {
    const updated = await API.patch(`/cards/${id}`, payload);
    closeCardSettings();
    toast('Sozlamalar saqlandi', 'success');
    const idx = CARDS_STATE.list.findIndex((c) => c.id === id);
    if (idx >= 0) CARDS_STATE.list[idx] = updated;
    if (CARDS_STATE.current === id) {
      renderCardHero(updated);
      renderCardSecurity(updated);
    } else {
      renderCardsGrid();
    }
  } catch (err) { toast(err.message || 'Saqlashda xatolik', 'error'); }
}

