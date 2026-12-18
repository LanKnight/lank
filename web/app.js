/* LANK 学习中心 —— 单页应用（无构建、无外部依赖） */
'use strict';

/* ============ 基础工具 ============ */

const $ = (sel, root) => (root || document).querySelector(sel);
const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

function escapeHtml(value) {
  return String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

async function api(path, options) {
  let res;
  try {
    res = await fetch(path, options);
  } catch (e) {
    const err = new Error('无法连接本地服务，请确认 lank web 仍在运行');
    err.status = 0;
    throw err;
  }
  let data = null;
  try { data = await res.json(); } catch (_e) { data = null; }
  if (!res.ok) {
    const msg = (data && data.error) ? data.error : ('请求失败（HTTP ' + res.status + '）');
    const err = new Error(msg);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

function toast(message, type) {
  const root = $('#toastRoot');
  if (!root) return;
  const el = document.createElement('div');
  el.className = 'toast ' + (type || '');
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity .25s';
    setTimeout(() => el.remove(), 280);
  }, 2400);
}

async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      toast('已复制', 'ok');
      return;
    }
    throw new Error('clipboard unavailable');
  } catch (_e) {
    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand('copy');
      ta.remove();
      toast(ok ? '已复制' : '复制失败，请手动选择', ok ? 'ok' : 'bad');
    } catch (_e2) {
      toast('复制失败，请手动选择', 'bad');
    }
  }
}

function fmtDuration(ms) {
  if (ms == null || isNaN(Number(ms))) return '-';
  const n = Number(ms);
  if (n < 1000) return n + 'ms';
  if (n < 60000) return (n / 1000).toFixed(1) + 's';
  const m = Math.floor(n / 60000);
  const s = Math.round((n % 60000) / 1000);
  return m + 'm ' + s + 's';
}

function shortId(id) {
  const s = String(id || '');
  if (s.length <= 26) return s;
  return s.slice(0, 14) + '…' + s.slice(-8);
}

function formatTime(ts) {
  const n = Number(ts);
  if (!isFinite(n) || n <= 0) return '--:--:--';
  const d = new Date(n * 1000);
  const pad = (x) => String(x).padStart(2, '0');
  return pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
}

/* ============ Markdown 渲染（够用、安全、无依赖） ============ */

function inlineMd(text) {
  let s = escapeHtml(text);
  s = s.replace(/^\[ \]\s+/, '☐ ').replace(/^\[[xX]\]\s+/, '☑ ');
  const codes = [];
  s = s.replace(/`([^`]+)`/g, (_m, p1) => {
    codes.push(p1);
    return '\u0000' + (codes.length - 1) + '\u0000';
  });
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,
    '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  s = s.replace(/\u0000(\d+)\u0000/g, (_m, i) => '<code>' + codes[Number(i)] + '</code>');
  return s;
}

function renderListBlock(lines) {
  const items = [];
  for (const line of lines) {
    const m = line.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
    if (!m) continue;
    items.push({
      indent: m[1].replace(/\t/g, '  ').length,
      ordered: /\d/.test(m[2]),
      text: m[3],
    });
  }
  if (!items.length) return '';

  function build(pos, indent) {
    const ordered = items[pos].ordered;
    let html = ordered ? '<ol>' : '<ul>';
    while (pos < items.length) {
      const it = items[pos];
      if (it.indent < indent) break;
      if (it.indent === indent && it.ordered !== ordered) break;
      if (it.indent > indent) {
        const nested = build(pos, it.indent);
        html += nested.html;
        pos = nested.pos;
        continue;
      }
      html += '<li>' + inlineMd(it.text);
      pos++;
      if (pos < items.length && items[pos].indent > indent) {
        const nested = build(pos, items[pos].indent);
        html += nested.html;
        pos = nested.pos;
      }
      html += '</li>';
    }
    html += ordered ? '</ol>' : '</ul>';
    return { html, pos };
  }

  let html = '';
  let pos = 0;
  while (pos < items.length) {
    const res = build(pos, items[pos].indent);
    html += res.html;
    if (res.pos <= pos) break; // 防御：绝不无限循环
    pos = res.pos;
  }
  return html;
}

function renderMarkdown(md, opts) {
  opts = opts || {};
  const lines = String(md == null ? '' : md).replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let para = [];
  let i = 0;
  let skippedH1 = false;
  let skippedMeta = false;

  const flushPara = () => {
    if (para.length) {
      out.push('<p>' + para.map(inlineMd).join('<br>') + '</p>');
      para = [];
    }
  };

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (trimmed.startsWith('```')) {
      flushPara();
      const buf = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        buf.push(lines[i]);
        i++;
      }
      i++;
      out.push('<pre><code>' + escapeHtml(buf.join('\n')) + '</code></pre>');
      continue;
    }

    if (!trimmed) { flushPara(); i++; continue; }

    const hm = trimmed.match(/^(#{1,4})\s+(.*)$/);
    if (hm) {
      flushPara();
      const level = hm[1].length;
      if (level === 1 && opts.skipFirstH1 && !skippedH1) {
        skippedH1 = true;
        i++;
        continue;
      }
      out.push('<h' + level + '>' + inlineMd(hm[2]) + '</h' + level + '>');
      i++;
      continue;
    }

    if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
      flushPara();
      out.push('<hr>');
      i++;
      continue;
    }

    if (trimmed.startsWith('>')) {
      if (opts.skipFirstH1 && !skippedMeta) {
        skippedMeta = true;
        i++;
        continue;
      }
      flushPara();
      const buf = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        buf.push(lines[i].trim().replace(/^>\s?/, ''));
        i++;
      }
      out.push('<blockquote>' + buf.map(inlineMd).join('<br>') + '</blockquote>');
      continue;
    }

    if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
      flushPara();
      const buf = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        buf.push(lines[i]);
        i++;
      }
      out.push(renderListBlock(buf));
      continue;
    }

    para.push(trimmed);
    i++;
  }
  flushPara();
  return out.join('\n');
}

/* ============ 状态 ============ */

const QUIZ_STORAGE_KEY = 'lank.quiz.progress.v1';

function loadQuizProgress() {
  try {
    const raw = localStorage.getItem(QUIZ_STORAGE_KEY);
    const obj = raw ? JSON.parse(raw) : {};
    return (obj && typeof obj === 'object') ? obj : {};
  } catch (_e) { return {}; }
}
function saveQuizProgress() {
  try { localStorage.setItem(QUIZ_STORAGE_KEY, JSON.stringify(state.quizProgress)); } catch (_e) { /* 隐私模式忽略 */ }
}

const state = {
  route: { name: 'overview', param: '', query: {} },
  overview: null,
  concepts: null,
  conceptsList: null,
  conceptCache: new Map(),
  quiz: null,
  sources: null,
  quizProgress: loadQuizProgress(),
  quizRevealed: new Set(),
  quizConceptFilter: 'all',
  quizStatusFilter: 'all',
  runs: [],
  job: null,
  runsDir: '',
  currentRunId: null,
  runDetail: null,
  runFilter: '',
  expandedEvents: new Set(),
  runPollTimer: null,
  jobPollTimer: null,
  passivePolls: 0,
  passivePollRunId: null,
  memory: { query: '', topK: 5, data: null },
  evalData: null,
  career: null,
  codeModal: null,
};

function stopTimers() {
  clearTimeout(state.runPollTimer);
  clearTimeout(state.jobPollTimer);
  state.runPollTimer = null;
  state.jobPollTimer = null;
}

/* ============ 路由 ============ */

const VIEWS = {
  overview: viewOverview,
  concepts: viewConcepts,
  quiz: viewQuiz,
  runs: viewRuns,
  memory: viewMemory,
  eval: viewEval,
  career: viewCareer,
};

function setActiveNav(name) {
  const target = VIEWS[name] ? name : 'overview';
  $$('#nav a').forEach((a) => {
    const active = a.dataset.nav === target;
    a.classList.toggle('active', active);
    if (active) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
}

function navigate() {
  const raw = (location.hash || '#/overview').replace(/^#\/?/, '');
  const [pathPart, queryPart] = raw.split('?');
  const segs = pathPart.split('/').filter(Boolean).map((s) => {
    try { return decodeURIComponent(s); } catch (_e) { return s; }
  });
  const query = {};
  new URLSearchParams(queryPart || '').forEach((v, k) => { query[k] = v; });
  const name = segs[0] || 'overview';
  const param = segs[1] || '';
  stopTimers();
  state.route = { name, param, query };
  const viewName = VIEWS[name] ? name : 'overview';
  document.body.dataset.view = viewName;
  setActiveNav(name);
  const root = $('#view');
  root.classList.remove('view-enter');
  root.innerHTML = '<div class="loading">加载中…</div>';
  window.scrollTo(0, 0);
  root.classList.add('view-enter');
  const view = VIEWS[name] || VIEWS.overview;
  Promise.resolve(view(param, query)).catch((e) => {
    root.innerHTML = '<div class="error-box"><strong>加载失败：</strong>' + escapeHtml(e && e.message ? e.message : String(e)) + '</div>';
  });
}

/* ============ 视图：学习总览 ============ */

async function viewOverview() {
  const root = $('#view');
  if (!state.overview) state.overview = await api('/api/overview');
  const ov = state.overview;
  state.concepts = ov.concepts || [];
  const foot = $('#footerMeta');
  if (foot) {
    foot.textContent = ov.stats.concepts + ' 张概念卡 · ' + ov.stats.questions + ' 道自测题 · ' +
      ov.stats.sources + ' 个参考来源 · ' + ov.stats.suites + ' 个评测集';
  }
  const verPill = $('#versionPill');
  if (verPill) verPill.textContent = 'v' + ov.project.version;
  const bySlug = {};
  for (const c of state.concepts) bySlug[c.slug] = c;

  const statCards = [
    [ov.stats.concepts, '概念卡'],
    [ov.stats.questions, '八股自测题'],
    [ov.stats.sources, '参考来源'],
    [ov.stats.runs, '历史任务'],
    [ov.stats.suites, '评测集'],
  ].map(([num, lbl]) => `<div class="stat-card"><div class="num">${escapeHtml(num)}</div><div class="lbl">${escapeHtml(lbl)}</div></div>`).join('');

  const stages = (ov.stages || []).map((st) => {
    const chips = (st.concepts || []).map((slug) => {
      const c = bySlug[slug];
      return c ? `<a class="pill accent" href="#/concepts/${encodeURIComponent(slug)}">${escapeHtml(c.title)}</a>` : '';
    }).join('');
    return `<div class="stage">
      <div class="stage-n">${escapeHtml(st.n)}</div>
      <div>
        <div class="stage-title">${escapeHtml(st.title)}</div>
        <div class="stage-desc">${escapeHtml(st.desc)}</div>
        <div class="chip-row">${chips}</div>
        <div class="stage-practice">动手：${escapeHtml(st.practice)}</div>
      </div>
    </div>`;
  }).join('');

  const cmds = (ov.commands || []).map((c) => `<div class="cmd-item">
    <code>${escapeHtml(c.cmd)}</code>
    <button class="btn small ghost" data-copy="${escapeHtml(c.cmd)}">复制</button>
    <div class="cmd-desc">${escapeHtml(c.desc)}</div>
  </div>`).join('');

  root.innerHTML = `
    <section class="hero">
      <div class="hero-kicker">INTERACTIVE LEARNING · AGENT ENGINEERING</div>
      <h1>搭一个 Agent，<span class="grad">并真正看懂它</span></h1>
      <p class="hero-desc">LANK 是一个从零手写 ReAct 框架的终端 Agent。这个页面把它的机制、源码、任务轨迹和八股知识放在一起：先读概念卡，再对照真实代码；刷自测题巩固；回放或发起一次任务，亲眼看到规划、工具调用、审核、预算与记忆检索是怎么发生的。</p>
      <div class="hero-actions">
        <a class="btn primary" href="#/concepts">浏览 ${ov.stats.concepts} 张概念卡</a>
        <a class="btn ghost" href="#/runs">看任务轨迹</a>
        <a class="btn ghost" href="#/quiz">刷自测题（${ov.stats.questions}）</a>
        ${ov.project.has_career ? '<a class="btn ghost" href="#/career">求职指南</a>' : ''}
      </div>
      <span class="hero-seal" aria-hidden="true">学</span>
    </section>

    <section class="stat-grid">${statCards}</section>

    <section class="section">
      <div class="section-head"><h2>学习路径</h2><p>从机制到面试：每阶段对应概念卡与一个可以亲手做的动作</p></div>
      <div class="stage-list">${stages}</div>
    </section>

    <section class="section two-col">
      <div class="panel">
        <h2>这个站点怎么用</h2>
        <ol class="steps">
          <li><strong>读概念卡</strong>：每张卡有「一句话 → 核心要点 → lank 代码对照 → 常见误区」。点击关联源码可直接看仓库里的真实片段。</li>
          <li><strong>刷八股自测</strong>：先自己口述答案，再展开对照得分点与源码；「我会了 / 需复习」只保存在本机浏览器。</li>
          <li><strong>看任务轨迹</strong>：回放历史 run 的事件流，或直接发起一个实验任务，观察 llm_request、tool_result、审批与审核事件。</li>
          <li><strong>看记忆与评测</strong>：在「记忆解释」里问为什么这条记忆被召回；在「评测报告」查看任务级回归与前后对比。</li>
          <li><strong>准备面试</strong>：读完「求职指南」，把项目讲成能承受三层追问的经历。</li>
        </ol>
      </div>
      <div class="panel">
        <h2>常用命令</h2>
        <div class="cmd-list">${cmds}</div>
      </div>
    </section>
  `;
}

/* ============ 视图：概念卡 ============ */

async function ensureConcepts() {
  if (!state.conceptsList) {
    const data = await api('/api/concepts');
    state.conceptsList = data.concepts || [];
    state.concepts = state.conceptsList;
  }
  return state.conceptsList;
}

async function loadConcept(slug) {
  if (state.conceptCache.has(slug)) return state.conceptCache.get(slug);
  const data = await api('/api/concepts/' + encodeURIComponent(slug));
  state.conceptCache.set(slug, data);
  return data;
}

function conceptCard(c) {
  const refs = (c.code_refs || []).length;
  return `<a class="concept-card" href="#/concepts/${encodeURIComponent(c.slug)}">
    <div class="meta">
      <span class="pill accent">${escapeHtml(c.topic || '未分类')}</span>
      ${c.difficulty ? `<span class="pill">${escapeHtml(c.difficulty)}</span>` : ''}
    </div>
    <h3>${escapeHtml(c.title)}</h3>
    <div class="summary">${escapeHtml(c.summary || '')}</div>
    <div class="foot">
      <span>${refs ? refs + ' 处源码对照' : '概念与方法'}</span>
      <span class="go">阅读 →</span>
    </div>
  </a>`;
}

async function viewConcepts(param) {
  const root = $('#view');
  const concepts = await ensureConcepts();
  if (!param) {
    root.innerHTML = `
      <div class="page-head">
        <div class="head-row">
          <div>
            <h1>概念卡</h1>
            <p>每张卡是一块可讲、可追问的知识：一句话、核心要点、lank 代码对照、常见误区。点击关联代码可以直接查看真实源码片段。</p>
          </div>
        </div>
      </div>
      <div class="card-grid">${concepts.map(conceptCard).join('')}</div>
    `;
    return;
  }
  const concept = await loadConcept(param);
  const idx = concepts.findIndex((c) => c.slug === param);
  const prev = idx > 0 ? concepts[idx - 1] : null;
  const next = (idx >= 0 && idx < concepts.length - 1) ? concepts[idx + 1] : null;
  const refs = concept.code_refs || [];

  root.innerHTML = `
    <div class="concept-head">
      <div class="crumb"><a href="#/concepts">概念卡</a> / ${escapeHtml(concept.topic || concept.slug)}</div>
      <h1 class="concept-title">${escapeHtml(concept.title)}</h1>
      <div class="concept-meta">
        ${concept.topic ? `<span class="pill accent">${escapeHtml(concept.topic)}</span>` : ''}
        ${concept.difficulty ? `<span class="pill">${escapeHtml(concept.difficulty)}</span>` : ''}
        ${concept.updated ? `<span class="pill">更新 ${escapeHtml(concept.updated)}</span>` : ''}
        <a class="btn small ghost" href="#/quiz?concept=${encodeURIComponent(concept.slug)}">做相关自测题</a>
      </div>
      ${refs.length ? `<div class="concept-refs">
        <div class="hint" style="margin-bottom:5px">关联源码（点击查看片段）：</div>
        <div class="chip-row">${refs.map((p) => `<button class="code-chip" data-code-path="${escapeHtml(p)}">${escapeHtml(p)}</button>`).join('')}</div>
      </div>` : ''}
    </div>
    <article class="md">${renderMarkdown(concept.markdown, { skipFirstH1: true })}</article>
    <div class="concept-nav">
      ${prev ? `<a class="btn ghost" href="#/concepts/${encodeURIComponent(prev.slug)}">← ${escapeHtml(prev.title)}</a>` : '<span></span>'}
      ${next ? `<a class="btn ghost" href="#/concepts/${encodeURIComponent(next.slug)}">${escapeHtml(next.title)} →</a>` : '<span></span>'}
    </div>
  `;
}

/* ============ 视图：八股自测 ============ */

function allQuestions() {
  const items = [];
  const groups = (state.quiz && state.quiz.groups) || [];
  for (const g of groups) {
    for (const q of (g.questions || [])) {
      items.push(Object.assign({}, q, { groupId: g.id, groupTitle: g.title }));
    }
  }
  return items;
}

function quizSourceChip(id, sourceById) {
  const s = sourceById[id];
  const title = s && s.title ? s.title : id;
  return `<span class="source-chip" title="${escapeHtml(s && s.url ? s.url : '')}">${escapeHtml(title)}</span>`;
}

function quizCard(q, sourceById) {
  const status = state.quizProgress[q.id] || '';
  const revealed = state.quizRevealed.has(q.id);
  const diff = { basic: '基础', intermediate: '进阶', advanced: '高级' }[q.difficulty] || q.difficulty || '';
  const conceptTitle = (state.quiz.concepts || {})[q.concept] || q.concept;
  const refs = (q.code_refs || []).map((p) => `<button class="code-chip" data-code-path="${escapeHtml(p)}">${escapeHtml(p)}</button>`).join('');
  const sources = (q.source_ids || []).map((sid) => quizSourceChip(sid, sourceById)).join('');
  const statusPill = status === 'known' ? '<span class="pill ok">已掌握</span>' : (status === 'review' ? '<span class="pill warn">需复习</span>' : '');

  return `<article class="q-card ${status ? 'mark-' + status : ''}" data-qid="${escapeHtml(q.id)}">
    <div class="q-meta">
      <span class="pill">${escapeHtml(q.groupTitle || '')}</span>
      <span class="pill accent">${escapeHtml(conceptTitle)}</span>
      <span class="pill">${escapeHtml(diff)}</span>
      ${statusPill}
      <span class="pill mono">${escapeHtml(q.id)}</span>
    </div>
    <div class="q-text">${escapeHtml(q.question)}</div>
    <div class="q-actions">
      <button class="btn small" data-quiz-toggle="${escapeHtml(q.id)}">${revealed ? '收起答案' : '显示答案'}</button>
      <button class="btn small ok" data-quiz-mark="${escapeHtml(q.id)}" data-mark="known">我会了</button>
      <button class="btn small warn" data-quiz-mark="${escapeHtml(q.id)}" data-mark="review">需复习</button>
    </div>
    <div class="q-answer ${revealed ? 'open' : ''}" id="ans-${escapeHtml(q.id)}">
      <p class="answer-text">${escapeHtml(q.answer)}</p>
      <div class="q-kp-label">得分点</div>
      <div class="kp">${(q.key_points || []).map((k) => `<span class="pill">${escapeHtml(k)}</span>`).join('')}</div>
      ${(refs || sources) ? `<div class="refs">
        ${refs ? `<div><div class="q-kp-label">关联源码</div><div class="chip-row">${refs}</div></div>` : ''}
        ${sources ? `<div><div class="q-kp-label">参考来源</div><div class="sources">${sources}</div></div>` : ''}
      </div>` : ''}
    </div>
  </article>`;
}

function updateQuizStats(all) {
  const el = $('#quizStats');
  if (!el) return;
  let known = 0;
  let review = 0;
  for (const q of all) {
    const st = state.quizProgress[q.id];
    if (st === 'known') known++;
    else if (st === 'review') review++;
  }
  const unanswered = all.length - known - review;
  el.innerHTML = `<span>共 <b>${all.length}</b> 题</span>
    <span class="known">已掌握 <b>${known}</b></span>
    <span class="review">需复习 <b>${review}</b></span>
    <span>未作答 <b>${unanswered}</b></span>`;
}

function filteredQuestions(all) {
  return all.filter((q) => {
    if (state.quizConceptFilter !== 'all' && q.concept !== state.quizConceptFilter) return false;
    const st = state.quizProgress[q.id] || '';
    if (state.quizStatusFilter === 'unanswered' && st) return false;
    if (state.quizStatusFilter === 'known' && st !== 'known') return false;
    if (state.quizStatusFilter === 'review' && st !== 'review') return false;
    return true;
  });
}

async function viewQuiz(_param, query) {
  if (!state.quiz) state.quiz = await api('/api/quiz');
  if (!state.sources) {
    try {
      const s = await api('/api/sources');
      state.sources = s.sources || [];
    } catch (_e) { state.sources = []; }
  }
  if (query && query.concept) state.quizConceptFilter = query.concept;

  const root = $('#view');
  const all = allQuestions();
  const conceptKeys = [];
  for (const q of all) if (!conceptKeys.includes(q.concept)) conceptKeys.push(q.concept);
  if (state.quizConceptFilter !== 'all' && !conceptKeys.includes(state.quizConceptFilter)) {
    state.quizConceptFilter = 'all';
  }
  const conceptTitle = state.quiz.concepts || {};
  const options = ['<option value="all">全部概念</option>'].concat(
    conceptKeys.map((k) => `<option value="${escapeHtml(k)}">${escapeHtml(conceptTitle[k] || k)}</option>`)
  ).join('');

  root.innerHTML = `
    <div class="page-head">
      <div class="head-row">
        <div>
          <h1>八股自测</h1>
          <p>共 ${all.length} 道问答卡，覆盖全部概念卡主题。先自己口述答案，再展开对照得分点与源码；用「我会了 / 需复习」记录掌握度（只保存在本机浏览器，不会上传）。</p>
        </div>
        <button class="btn small ghost" id="resetQuizBtn">重置进度</button>
      </div>
    </div>
    <div class="quiz-toolbar">
      <div class="quiz-stats" id="quizStats"></div>
      <div class="quiz-filters">
        <select id="quizConceptSelect" aria-label="按概念筛选">${options}</select>
        <div class="seg" id="quizStatusSeg" role="group" aria-label="按状态筛选">
          <button type="button" data-status="all">全部</button>
          <button type="button" data-status="unanswered">未作答</button>
          <button type="button" data-status="review">需复习</button>
          <button type="button" data-status="known">已掌握</button>
        </div>
      </div>
    </div>
    <div class="q-list" id="quizList"></div>
  `;

  const select = $('#quizConceptSelect');
  select.value = state.quizConceptFilter;
  select.onchange = () => {
    state.quizConceptFilter = select.value;
    renderQuizList();
  };

  const seg = $('#quizStatusSeg');
  $$('button', seg).forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.status === state.quizStatusFilter);
    btn.onclick = () => {
      state.quizStatusFilter = btn.dataset.status;
      $$('button', seg).forEach((b) => b.classList.toggle('active', b === btn));
      renderQuizList();
    };
  });

  $('#resetQuizBtn').onclick = () => {
    if (!window.confirm('确定清空本机保存的八股自测进度吗？')) return;
    state.quizProgress = {};
    state.quizRevealed = new Set();
    saveQuizProgress();
    renderQuizList();
  };

  renderQuizList();
}

function renderQuizList() {
  const list = $('#quizList');
  if (!list) return;
  const all = allQuestions();
  updateQuizStats(all);
  const sourceById = {};
  for (const s of (state.sources || [])) sourceById[s.id] = s;
  const filtered = filteredQuestions(all);
  if (!filtered.length) {
    list.innerHTML = '<div class="empty">当前筛选条件下没有题目。换一个概念或把状态切回「全部」。</div>';
  } else {
    list.innerHTML = filtered.map((q) => quizCard(q, sourceById)).join('');
  }
}

function markQuizQuestion(qid, mark) {
  const cur = state.quizProgress[qid];
  if (cur === mark) delete state.quizProgress[qid];
  else state.quizProgress[qid] = mark;
  saveQuizProgress();
  const all = allQuestions();
  updateQuizStats(all);
  if (state.quizStatusFilter !== 'all') {
    renderQuizList();
    return;
  }
  const cards = $$('.q-card');
  const card = cards.find((c) => c.dataset.qid === qid);
  if (!card) return;
  card.classList.toggle('mark-known', state.quizProgress[qid] === 'known');
  card.classList.toggle('mark-review', state.quizProgress[qid] === 'review');
  const meta = card.querySelector('.q-meta');
  if (!meta) return;
  $$('.pill.ok, .pill.warn', meta).forEach((p) => { if (p.textContent === '已掌握' || p.textContent === '需复习') p.remove(); });
  const st = state.quizProgress[qid];
  if (st === 'known') meta.insertAdjacentHTML('beforeend', '<span class="pill ok">已掌握</span>');
  if (st === 'review') meta.insertAdjacentHTML('beforeend', '<span class="pill warn">需复习</span>');
}

function bindQuizList() {
  const list = $('#quizList');
  if (!list) return;
  list.onclick = (e) => {
    const toggle = e.target.closest('[data-quiz-toggle]');
    if (toggle) {
      const id = toggle.dataset.quizToggle;
      const card = toggle.closest('.q-card');
      if (!card) return;
      const answer = card.querySelector('.q-answer');
      if (state.quizRevealed.has(id)) state.quizRevealed.delete(id);
      else state.quizRevealed.add(id);
      if (answer) answer.classList.toggle('open');
      toggle.textContent = state.quizRevealed.has(id) ? '收起答案' : '显示答案';
      return;
    }
    const markBtn = e.target.closest('[data-quiz-mark]');
    if (markBtn) markQuizQuestion(markBtn.dataset.quizMark, markBtn.dataset.mark);
  };
}

/* ============ 视图：任务轨迹 ============ */

function runStatusInfo(r) {
  if (r.success === true) return { label: '成功', cls: 'ok', pill: 'ok' };
  if (r.aborted_reason) return { label: '中止 · ' + r.aborted_reason, cls: 'warn', pill: 'warn' };
  if (r.success === false) return { label: '失败', cls: 'bad', pill: 'bad' };
  return { label: '运行中', cls: 'running', pill: '' };
}

async function viewRuns(param) {
  const root = $('#view');
  state.expandedEvents = new Set();
  state.currentRunId = param || null;
  state.runDetail = null;
  state.runFilter = '';
  state.passivePolls = 0;
  state.passivePollRunId = null;

  root.innerHTML = `
    <div class="page-head">
      <div class="head-row">
        <div>
          <h1>任务轨迹</h1>
          <p>一次任务（run）从开始到结束的每个关键节点都会写成结构化事件：阶段切换、计划与审批、步骤耗时、工具调用与结果、记忆检索、上下文构成、审核判定与 token 用量。点击事件行展开原始数据，输入关键词过滤。</p>
        </div>
      </div>
    </div>
    <div class="runs-layout">
      <aside class="runs-side">
        <div class="panel run-launcher">
          <h3>发起一次实验任务</h3>
          <p class="hint">任务在独立实验目录 <span class="mono">~/.lank/web_workspaces/&lt;run_id&gt;</span> 执行：自动确认工具调用、不改你的工作目录、不写程序性记忆。需要已配置 API Key；未配置时会快速失败并在轨迹里说明原因。</p>
          <textarea id="taskInput" placeholder="例如：创建 hello.txt，内容写 Hello LANK，然后读回确认"></textarea>
          <div class="launch-row">
            <button class="btn primary" id="startRunBtn" type="button">开始运行</button>
            <span class="hint" id="launchHint"></span>
          </div>
          <div class="run-examples">
            <button type="button" data-example="创建 hello.txt，内容写 Hello LANK，然后读回确认">写文件示例</button>
            <button type="button" data-example="列出当前目录的文件，并说明每个文件的作用">列目录示例</button>
            <button type="button" data-example="在当前目录生成 add.py（打印 2+3），再生成 output.txt 写入计算结果">多步示例</button>
          </div>
          <div class="job-box" id="jobBox"></div>
        </div>
        <div class="panel runs-list-panel">
          <div class="panel-head">
            <h3>历史任务</h3>
            <button class="btn small ghost" id="refreshRunsBtn" type="button">刷新</button>
          </div>
          <div class="runs-list" id="runsList"><div class="hint">加载中…</div></div>
          <div class="hint" id="runsDirHint" style="margin-top:8px"></div>
        </div>
      </aside>
      <section class="run-detail" id="runDetail"><div class="panel loading">加载轨迹中…</div></section>
    </div>
  `;

  await refreshRuns();

  const first = state.currentRunId || (state.runs[0] && state.runs[0].run_id);
  if (first) {
    selectRun(first, { updateHash: !!state.currentRunId });
  } else {
    const detail = $('#runDetail');
    if (detail) detail.innerHTML = '<div class="panel empty">还没有任务轨迹。在左侧填入一个示例任务运行，或先在终端执行 <code>lank run "..."</code>。</div>';
  }

  const startBtn = $('#startRunBtn');
  if (startBtn) startBtn.onclick = startRunFromWeb;
  $$('.run-examples [data-example]').forEach((b) => {
    b.onclick = () => {
      const ta = $('#taskInput');
      if (ta) { ta.value = b.dataset.example; ta.focus(); }
    };
  });
  const refreshBtn = $('#refreshRunsBtn');
  if (refreshBtn) refreshBtn.onclick = () => refreshRuns();
  const taskInput = $('#taskInput');
  if (taskInput) {
    taskInput.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') startRunFromWeb();
    });
  }
  scheduleJobPoll();
}

async function refreshRuns() {
  if (state.route.name !== 'runs') return;
  try {
    const data = await api('/api/runs?limit=50');
    state.runs = data.runs || [];
    state.job = data.job || null;
    state.runsDir = data.runs_dir || '';
    renderRunsList();
    renderJobBox();
    const dirEl = $('#runsDirHint');
    if (dirEl) dirEl.innerHTML = '轨迹目录：<span class="mono">' + escapeHtml(state.runsDir) + '</span>';
  } catch (e) {
    toast('刷新任务列表失败：' + e.message, 'bad');
  }
}

function renderRunsList() {
  const el = $('#runsList');
  if (!el) return;
  if (!state.runs.length) {
    el.innerHTML = '<div class="hint">暂无任务记录</div>';
    return;
  }
  el.innerHTML = state.runs.map((r) => {
    const st = runStatusInfo(r);
    const goal = r.goal || r.input || '(无标题)';
    const badges = [];
    if (r.resumable) badges.push('<span class="pill accent">可恢复</span>');
    if (r.resumed_by) badges.push('<span class="pill purple">已接续</span>');
    return `<button type="button" class="run-item ${r.run_id === state.currentRunId ? 'active' : ''}" data-run-id="${escapeHtml(r.run_id)}">
      <span class="top">
        <span class="dot ${st.cls}"></span>
        <span class="pill ${st.pill}">${escapeHtml(st.label)}</span>
        <span class="rid">${escapeHtml(shortId(r.run_id))}</span>
        ${badges.join('')}
      </span>
      <span class="goal">${escapeHtml(goal)}</span>
      <span class="nums">
        <span>${Number(r.duration_s || 0).toFixed(1)}s</span>
        <span>${Number(r.total_tokens || 0)} tok</span>
        <span>${Number(r.steps_done || 0)}/${Number(r.steps_total || 0)} 步</span>
        <span>${Number(r.tool_calls || 0)} 工具</span>
      </span>
    </button>`;
  }).join('');
  el.onclick = (e) => {
    const item = e.target.closest('[data-run-id]');
    if (!item) return;
    selectRun(item.dataset.runId, { updateHash: true });
  };
}

function renderJobBox() {
  const el = $('#jobBox');
  const btn = $('#startRunBtn');
  const hint = $('#launchHint');
  if (!el) return;
  const job = state.job;
  if (!job) {
    el.innerHTML = '';
    if (btn) btn.disabled = false;
    if (hint) hint.textContent = '';
    return;
  }
  const cls = job.status === 'running' ? '' : (job.status === 'done' ? 'done' : 'failed');
  const label = job.status === 'running' ? '运行中' : (job.status === 'done' ? '已完成' : '失败');
  el.innerHTML = `<div class="job-card ${cls}">
    <div><strong>最近一次网页任务：${label}</strong> <span class="mono">${escapeHtml(shortId(job.run_id))}</span></div>
    <div class="hint" style="margin-top:4px">目录：<span class="mono">${escapeHtml(job.workspace || '')}</span></div>
    ${job.error ? `<div class="hint" style="margin-top:6px;color:#fca5a5">${escapeHtml(job.error)}</div>` : ''}
  </div>`;
  if (btn) btn.disabled = job.status === 'running';
  if (hint) hint.textContent = job.status === 'running' ? '后台运行中，右侧轨迹会自动刷新…' : '';
}

function selectRun(id, opts) {
  opts = opts || {};
  state.currentRunId = id;
  state.expandedEvents = new Set();
  state.runFilter = '';
  state.passivePolls = 0;
  state.passivePollRunId = id;
  if (opts.updateHash) {
    try { history.replaceState(null, '', '#/runs/' + encodeURIComponent(id)); } catch (_e) { /* ignore */ }
  }
  $$('.run-item').forEach((el) => el.classList.toggle('active', el.dataset.runId === id));
  const container = $('#runDetail');
  if (container) container.innerHTML = '<div class="panel loading">加载轨迹中…</div>';
  loadRunDetail(id);
}

function jobIsActive(runId) {
  return !!(state.job && state.job.run_id === runId && state.job.status === 'running');
}

async function loadRunDetail(id) {
  if (state.route.name !== 'runs' || state.currentRunId !== id) return;
  let detail;
  try {
    detail = await api('/api/runs/' + encodeURIComponent(id));
  } catch (e) {
    if (e.status === 404 && jobIsActive(id) && state.passivePolls < 15) {
      state.passivePolls++;
      clearTimeout(state.runPollTimer);
      state.runPollTimer = setTimeout(() => loadRunDetail(id), 800);
      return;
    }
    const el = $('#runDetail');
    if (el) el.innerHTML = '<div class="error-box">加载轨迹失败：' + escapeHtml(e.message) + '</div>';
    return;
  }
  if (state.route.name !== 'runs' || state.currentRunId !== id) return;
  state.runDetail = detail;
  const el = $('#runDetail');
  if (!el) return;
  el.innerHTML = renderRunDetail(detail);
  applyRunFilter();
  bindRunDetailControls();

  if (!detail.finished) {
    clearTimeout(state.runPollTimer);
    if (jobIsActive(id)) {
      state.passivePolls = 0;
      state.runPollTimer = setTimeout(() => loadRunDetail(id), 1100);
    } else if (state.passivePollRunId !== id || state.passivePolls < 4) {
      if (state.passivePollRunId !== id) { state.passivePollRunId = id; state.passivePolls = 0; }
      state.passivePolls++;
      state.runPollTimer = setTimeout(() => loadRunDetail(id), 1500);
    }
  } else if (state.job && state.job.run_id === id && state.job.status === 'running') {
    refreshRuns();
  }
}

function eventClass(ev) {
  const phase = String(ev.phase || '');
  const type = String(ev.type || '?');
  const data = ev.data || {};
  const parts = [];
  if (phase) parts.push('phase-' + phase);
  const isBad = type === 'run_aborted' || type === 'tool_denied' || type === 'sandbox_denied'
    || (type === 'tool_result' && data.ok === false)
    || (type === 'run_end' && data.success === false)
    || type === 'api_blocked';
  const isWarn = !isBad && /approval|tool_retry|truncated|fallback|degraded|idempotent_hit|tool_truncated/.test(type);
  if (isBad) parts.push('type-bad');
  else if (isWarn) parts.push('type-warn');
  return parts.join(' ');
}

function eventRow(ev, idx) {
  const type = String(ev.type || '?');
  const key = state.currentRunId + ':' + idx;
  const open = state.expandedEvents.has(key);
  const raw = JSON.stringify(ev.data == null ? {} : ev.data, null, 2);
  const search = (type + ' ' + (ev.line || '')).toLowerCase();
  return `<div class="ev-row ${open ? 'open' : ''}" data-ev-idx="${idx}" data-search="${escapeHtml(search)}">
    <span class="ev-time">${escapeHtml(formatTime(ev.ts))}</span>
    <span class="ev-type ${eventClass(ev)}">${escapeHtml(type)}</span>
    <span class="ev-line">${escapeHtml(ev.line || '')}<span class="ev-expand-hint">${open ? '收起' : '详情'}</span></span>
    <pre class="ev-raw">${escapeHtml(raw)}</pre>
  </div>`;
}

function renderRunDetail(detail) {
  if (!detail) return '<div class="panel empty">从左侧选择一次任务，或发起新任务查看完整事件流。</div>';
  const s = detail.summary || {};
  const st = runStatusInfo(s);
  const events = detail.events || [];
  const stateMeta = detail.state;
  const durationMs = s.started_at && s.ended_at
    ? Math.round((s.ended_at - s.started_at) * 1000)
    : null;
  const kv = [
    ['耗时', durationMs != null ? fmtDuration(durationMs) : '-'],
    ['tokens', Number(s.total_tokens || 0).toLocaleString()],
    ['输入 / 输出', Number(s.prompt_tokens || 0) + ' / ' + Number(s.completion_tokens || 0)],
    ['步骤', Number(s.steps_done || 0) + '/' + Number(s.steps_total || 0)],
    ['工具调用', Number(s.tool_calls || 0)],
    ['事件数', Number(s.events_count || events.length)],
  ].map(([k, v]) => `<div class="kv"><div class="k">${escapeHtml(k)}</div><div class="v">${escapeHtml(v)}</div></div>`).join('');

  const badges = [];
  if (s.resumed_from) badges.push(`<span class="pill purple">接续自 ${escapeHtml(shortId(s.resumed_from))}</span>`);
  if (stateMeta && stateMeta.resumable) badges.push('<span class="pill accent">可恢复（lank resume）</span>');
  if (stateMeta && stateMeta.resumed_by) badges.push(`<span class="pill purple">已接续 → ${escapeHtml(shortId(stateMeta.resumed_by))}</span>`);
  if (stateMeta && stateMeta.status) badges.push(`<span class="pill">状态 ${escapeHtml(stateMeta.status)}</span>`);

  return `<div class="panel run-detail-panel">
    <div class="run-summary-head">
      <div>
        <div class="rid">${escapeHtml(s.run_id || state.currentRunId || '')}</div>
        <div class="chip-row" style="margin-top:6px">
          <span class="pill ${st.pill}">${escapeHtml(st.label)}</span>
          ${s.phase ? `<span class="pill">阶段 ${escapeHtml(s.phase)}</span>` : ''}
          ${badges.join('')}
        </div>
      </div>
      <div class="hint">${detail.finished ? '已结束' : '运行中，自动刷新'}</div>
    </div>
    <div class="hint" style="margin:8px 0 2px">${escapeHtml((s.input || '').slice(0, 400) || '（未记录任务输入）')}</div>
    <div class="run-kv">${kv}</div>
    ${s.aborted_reason ? `<div class="hint" style="color:#fbbf24;margin-bottom:8px">中止原因：${escapeHtml(s.aborted_reason)}</div>` : ''}
    <div class="run-detail-bar">
      <input type="text" id="runFilter" placeholder="按事件类型/内容过滤，如 tool_result、approval、error" value="${escapeHtml(state.runFilter)}">
      <span class="hint" id="evVisibleCount">${events.length} 条事件</span>
    </div>
    <div class="timeline" id="timeline">${events.length ? events.map(eventRow).join('') : '<div class="empty">等待第一个事件…</div>'}</div>
  </div>`;
}

function applyRunFilter() {
  const q = (state.runFilter || '').trim().toLowerCase();
  const rows = $$('#timeline .ev-row');
  let visible = 0;
  rows.forEach((row) => {
    const show = !q || (row.dataset.search || '').includes(q);
    row.classList.toggle('hidden', !show);
    if (show) visible++;
  });
  const countEl = $('#evVisibleCount');
  if (countEl) {
    countEl.textContent = q ? (visible + ' / ' + rows.length + ' 条事件') : (rows.length + ' 条事件');
  }
}

function bindRunDetailControls() {
  const filter = $('#runFilter');
  if (filter) {
    filter.oninput = () => {
      state.runFilter = filter.value;
      applyRunFilter();
    };
  }
  const timeline = $('#timeline');
  if (timeline) {
    timeline.onclick = (e) => {
      const row = e.target.closest('.ev-row');
      if (!row) return;
      const idx = row.dataset.evIdx;
      const key = state.currentRunId + ':' + idx;
      if (state.expandedEvents.has(key)) state.expandedEvents.delete(key);
      else state.expandedEvents.add(key);
      row.classList.toggle('open');
      const hint = row.querySelector('.ev-expand-hint');
      if (hint) hint.textContent = state.expandedEvents.has(key) ? '收起' : '详情';
    };
  }
}

async function startRunFromWeb() {
  const input = $('#taskInput');
  const btn = $('#startRunBtn');
  const task = ((input && input.value) || '').trim();
  if (!task) { toast('请先填写任务内容', 'warn'); return; }
  if (btn) btn.disabled = true;
  const hint = $('#launchHint');
  if (hint) hint.textContent = '提交中…';
  try {
    const res = await api('/api/runs/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ task }),
    });
    toast('任务已开始：' + shortId(res.run_id), 'ok');
    state.currentRunId = res.run_id;
    state.runDetail = null;
    state.passivePolls = 0;
    if (input) input.value = '';
    try { history.replaceState(null, '', '#/runs/' + encodeURIComponent(res.run_id)); } catch (_e) { /* ignore */ }
    await refreshRuns();
    selectRun(res.run_id, { updateHash: false });
    scheduleJobPoll();
  } catch (e) {
    toast('发起失败：' + e.message, 'bad');
    if (hint) hint.textContent = '';
    if (btn) btn.disabled = false;
  }
}

function scheduleJobPoll() {
  clearTimeout(state.jobPollTimer);
  if (state.route.name !== 'runs') return;
  const active = state.job && state.job.status === 'running';
  if (!active) return;
  state.jobPollTimer = setTimeout(async () => {
    if (state.route.name !== 'runs') return;
    const prev = state.job ? state.job.status : '';
    await refreshRuns();
    if (state.job && state.job.status !== 'running') {
      if (state.currentRunId === state.job.run_id) loadRunDetail(state.currentRunId);
    } else {
      scheduleJobPoll();
    }
  }, 1400);
}

/* ============ 视图：记忆解释 ============ */

async function viewMemory() {
  const root = $('#view');
  root.innerHTML = `
    <div class="page-head">
      <div class="head-row">
        <div>
          <h1>记忆解释</h1>
          <p>记忆不是「全都塞进提示词」：系统按 相关性 × 新鲜度 × 重要性 给候选打分，取 Top-K 并受总字符上限约束。输入查询，查看每个候选的分数构成、入选原因，以及最终注入模型的文本。</p>
        </div>
      </div>
    </div>
    <div class="panel">
      <form class="mem-form" id="memForm">
        <input type="text" id="memQuery" maxlength="200" placeholder="输入查询（留空 = 看看默认会注入什么）" value="${escapeHtml(state.memory.query)}">
        <input type="number" id="memTopK" min="1" max="20" value="${escapeHtml(state.memory.topK)}" title="top_k">
        <button class="btn primary" type="submit" id="memSubmit">解释检索</button>
      </form>
      <div id="memResult"><div class="loading">正在读取记忆…</div></div>
    </div>
  `;
  $('#memForm').onsubmit = (e) => {
    e.preventDefault();
    state.memory.query = ($('#memQuery').value || '').trim();
    const k = parseInt($('#memTopK').value, 10);
    state.memory.topK = (isFinite(k) && k >= 1) ? Math.min(k, 20) : 5;
    loadMemoryExplain();
  };
  await loadMemoryExplain();
}

async function loadMemoryExplain() {
  const box = $('#memResult');
  if (!box) return;
  box.innerHTML = '<div class="loading">正在检索并解释…</div>';
  try {
    const q = state.memory.query || '';
    const k = state.memory.topK || 5;
    const data = await api('/api/memory/explain?q=' + encodeURIComponent(q) + '&top_k=' + encodeURIComponent(k));
    state.memory.data = data;
    if (state.route.name !== 'memory' || !$('#memResult')) return;
    box.innerHTML = renderMemoryResult(data);
  } catch (e) {
    box.innerHTML = '<div class="error-box">解释失败：' + escapeHtml(e.message) + '</div>';
  }
}

function memItemHtml(kind, item) {
  const m = Object.assign({}, item, item.explain || {});
  const scoreText = typeof m.score === 'number' ? m.score.toFixed(4) : '按最近会话';
  const comps = [];
  if (typeof m.relevance === 'number') comps.push(['rel', m.relevance]);
  if (typeof m.keyword_relevance === 'number') comps.push(['kw', m.keyword_relevance]);
  if (typeof m.semantic === 'number') comps.push(['sem', m.semantic]);
  if (typeof m.freshness === 'number') comps.push(['fresh', m.freshness]);
  if (typeof m.importance === 'number') comps.push(['imp', m.importance]);
  if (m.source) comps.push(['source', m.source]);
  if (m.use_count != null) comps.push(['用过', m.use_count + ' 次']);
  if (m.selected_by === 'recency') comps.push(['入选', '最近会话']);
  const compHtml = comps.map(([k, v]) => `<span class="pill">${escapeHtml(k)} ${escapeHtml(String(v))}</span>`).join('');
  const body = kind === 'procedures'
    ? `<div class="mem-text">目标：${escapeHtml(m.goal || '')}</div>`
    : `<div class="mem-text">${escapeHtml(m.text || '')}</div>`;
  const time = (kind === 'summaries' && m.timestamp)
    ? `<span class="pill">${escapeHtml(String(m.timestamp).slice(0, 19))}</span>` : '';
  return `<div class="mem-item">
    <div class="mem-item-head">
      <span class="mem-score">score ${escapeHtml(scoreText)}</span>
      <span><span class="pill mono">${escapeHtml(m.id || '')}</span> ${time}</span>
    </div>
    ${body}
    <div class="mem-scores">${compHtml}</div>
  </div>`;
}

function renderMemoryResult(data) {
  const ex = (data && data.explain) || {};
  if (ex.enabled === false) {
    return '<div class="empty" style="margin-top:14px">记忆功能已关闭（<code>memory_enabled=false</code>），不会注入任何记忆。</div>';
  }
  const w = ex.weights || {};
  const sections = ex.sections || {};
  const meta = {
    facts: { title: '长期事实 / 用户画像', empty: '暂无长期事实（可通过对话自动抽取，或在 TUI 用 /memory 管理）' },
    summaries: { title: '历史会话摘要', empty: '暂无历史摘要（有查询时按相关性检索；空查询时取最近 2 条）' },
    procedures: { title: '可复用流程（程序性记忆）', empty: '暂无召回流程（仅在有查询且开启 memory_procedural_enabled 时注入）' },
  };
  let html = `<div class="mem-weights">
    <span class="pill accent">相关性权重 ${escapeHtml(w.relevance == null ? '-' : w.relevance)}</span>
    <span class="pill">新鲜度权重 ${escapeHtml(w.freshness == null ? '-' : w.freshness)}</span>
    <span class="pill">重要性权重 ${escapeHtml(w.importance == null ? '-' : w.importance)}</span>
    <span class="pill">查询：${escapeHtml(ex.query || '（空）')}</span>
  </div>`;

  for (const key of ['facts', 'summaries', 'procedures']) {
    const sec = sections[key] || { total: 0, kept: 0, items: [] };
    const items = sec.items || [];
    html += `<div class="mem-section">
      <h3>${escapeHtml(meta[key].title)} <span class="count">候选 ${Number(sec.total || 0)} · 入选 ${Number(sec.kept || 0)}</span></h3>`;
    if (!items.length) {
      html += `<div class="empty" style="padding:14px">${escapeHtml(meta[key].empty)}</div>`;
    } else {
      html += '<div class="mem-items">' + items.map((it) => memItemHtml(key, it)).join('') + '</div>';
    }
    html += '</div>';
  }

  const ctx = ex.context || {};
  html += `<div class="mem-context">
    <h3 style="margin:0;font-size:14.5px">最终注入上下文
      <span class="count" style="color:var(--muted);font-family:var(--mono);font-size:11.5px;font-weight:400">${Number(ctx.chars || 0)} / ${Number(ctx.max_chars || 0)} 字符${ctx.truncated ? ' · 已按上限截断' : ''}</span>
    </h3>`;
  if (ctx.text) html += `<pre>${escapeHtml(ctx.text)}</pre>`;
  else html += '<div class="empty" style="margin-top:8px">当前不会注入任何记忆（没有命中 / 未开启）。</div>';
  html += '</div>';
  return html;
}

/* ============ 视图：评测报告 ============ */

async function viewEval() {
  const root = $('#view');
  const data = await api('/api/eval/reports');
  state.evalData = data;
  const suites = data.suites || [];
  const reports = data.reports || [];

  let html = `
    <div class="page-head">
      <div class="head-row">
        <div>
          <h1>评测报告</h1>
          <p>单测保证模块回归，任务级评测用固定任务集 + 可自动断言跑完整 Agent，输出通过率 / 耗时 / token，并与上次报告对比。在终端执行 <code>lank eval smoke</code>（需要 API Key）后刷新本页即可看到报告。</p>
        </div>
        <button class="btn small ghost" id="refreshEvalBtn" type="button">刷新</button>
      </div>
    </div>
    <div class="section">
      <div class="section-head"><h2>可用评测集</h2><p>evals/*.json（任务 + 自动断言）</p></div>`;

  if (!suites.length) {
    html += '<div class="empty">未找到评测集（evals/*.json）</div>';
  } else {
    html += '<div class="eval-grid">' + suites.map((s) => `<div class="panel">
      <div class="panel-head"><h3>${escapeHtml(s.name)}</h3><span class="pill">${Number(s.task_count || 0)} 个任务</span></div>
      <div class="hint">文件：<span class="mono">evals/${escapeHtml(s.file)}</span></div>
      <div class="task-results">${(s.tasks || []).map((t) => `<div class="task-result">
        <div class="tr-head"><span class="tr-id">${escapeHtml(t.id)}</span><span class="pill">${Number(t.assertions || 0)} 条断言</span></div>
        <div class="assert">${escapeHtml(t.prompt)}</div>
      </div>`).join('')}</div>
      <div class="hint" style="margin-top:10px">运行：<span class="mono">lank eval ${escapeHtml(s.name)}</span></div>
    </div>`).join('') + '</div>';
  }
  html += '</div>';

  html += '<div class="section"><div class="section-head"><h2>历史报告</h2><p>最近一次保存于 ~/.lank/evals/</p></div>';
  if (!reports.length) {
    html += '<div class="empty"><strong>还没有评测报告。</strong><br>在终端运行 <code>lank eval smoke</code> 后会写入报告（需要 API Key）；没有有效报告时这里为空。</div>';
  } else {
    html += reports.map(renderEvalReport).join('');
  }
  html += '</div>';

  root.innerHTML = html;
  const btn = $('#refreshEvalBtn');
  if (btn) btn.onclick = () => viewEval();
}

function renderEvalReport(r) {
  const latest = r.latest || {};
  const cmp = r.compare;
  const total = Number(latest.tasks_total || 0);
  const passed = Number(latest.tasks_passed || 0);
  const allOk = total > 0 && passed === total;

  let html = `<div class="panel eval-report">
    <div class="panel-head">
      <div>
        <h3 style="display:inline">${escapeHtml(r.suite)}</h3>
        <span class="pill">${escapeHtml(latest.model || '未知模型')}</span>
        <span class="pill">历史 ${Number(r.history_count || 1)} 次</span>
      </div>
      <div class="hint">${escapeHtml(latest.started_at || '')}</div>
    </div>
    <div style="display:flex;gap:18px;flex-wrap:wrap;align-items:center">
      <div><span class="pass-big ${allOk ? 'ok' : 'bad'}">${passed}/${total}</span><div class="hint">任务通过</div></div>
      <div class="kv"><div class="k">通过率</div><div class="v">${Math.round(Number(latest.pass_rate || 0) * 1000) / 10}%</div></div>
      <div class="kv"><div class="k">总 tokens</div><div class="v">${Number(latest.total_tokens || 0).toLocaleString()}</div></div>
      <div class="kv"><div class="k">耗时</div><div class="v">${Number(latest.duration_s || 0).toFixed(1)}s</div></div>
    </div>`;

  if (cmp) {
    const dPass = Math.round(Number(cmp.pass_rate_delta || 0) * 1000) / 10;
    const dTok = Number(cmp.tokens_delta || 0);
    const dDur = Number(cmp.duration_delta_s || 0);
    const nPass = cmp.newly_passed || [];
    const nFail = cmp.newly_failed || [];
    html += `<div class="compare-row">
      <span class="pill ${dPass > 0 ? 'ok' : (dPass < 0 ? 'bad' : '')}">通过率 ${dPass >= 0 ? '+' : ''}${dPass} pp</span>
      <span class="pill ${dTok < 0 ? 'ok' : (dTok > 0 ? 'warn' : '')}">tokens ${dTok >= 0 ? '+' : ''}${dTok}</span>
      <span class="pill ${dDur < 0 ? 'ok' : (dDur > 0 ? 'warn' : '')}">耗时 ${dDur >= 0 ? '+' : ''}${dDur}s</span>
      ${nPass.length ? `<span class="pill ok">新增通过：${escapeHtml(nPass.join(', '))}</span>` : ''}
      ${nFail.length ? `<span class="pill bad">新增失败：${escapeHtml(nFail.join(', '))}</span>` : ''}
      <span class="hint">对比上次（${escapeHtml(cmp.prev_started_at || '')}）</span>
    </div>`;
  }

  html += '<div class="task-results">' + (latest.results || []).map((res) => {
    const ok = !!res.passed;
    const asserts = (res.assertions || []).map((a) => `<div class="assert ${a.ok ? '' : 'fail'}">${a.ok ? '✓' : '✗'} ${escapeHtml(a.type || '')} · ${escapeHtml(a.detail || '')}</div>`).join('');
    const tk = res.tokens || {};
    return `<div class="task-result">
      <div class="tr-head">
        <span class="dot ${ok ? 'ok' : 'bad'}"></span>
        <span class="pill ${ok ? 'ok' : 'bad'}">${ok ? '通过' : '未通过'}</span>
        <span class="tr-id">${escapeHtml(res.id || '')}</span>
        <span class="hint">${escapeHtml(fmtDuration(res.duration_ms))} · ${Number(tk.total_tokens || 0)} tok${res.run_id ? ' · run ' + escapeHtml(shortId(res.run_id)) : ''}</span>
      </div>
      ${asserts}
      ${res.error ? `<div class="assert fail">执行异常：${escapeHtml(res.error)}</div>` : ''}
    </div>`;
  }).join('') + '</div>';
  html += '</div>';
  return html;
}

/* ============ 视图：求职指南 ============ */

async function viewCareer() {
  const root = $('#view');
  if (!state.career) state.career = await api('/api/career');
  const md = state.career.markdown || '';
  const outline = [];
  md.split(/\r?\n/).forEach((line) => {
    const m = line.match(/^##\s+(.*)$/);
    if (m) outline.push(m[1].trim());
  });

  root.innerHTML = `
    <div class="page-head">
      <div class="head-row">
        <div>
          <h1>求职指南</h1>
          <p>把 lank 讲成一段经得起追问的项目经历：简历怎么写、60 秒介绍、高频追问、模拟面试流程与投递前自检。所有说法都能在本仓库找到代码与测试证据。</p>
        </div>
        <button class="btn small ghost" id="copyCareerBtn" type="button">复制全文</button>
      </div>
    </div>
    <div class="career-layout">
      <aside class="panel career-toc">
        <h3>目录</h3>
        <div class="career-toc-links">${outline.map((t, i) => `<button type="button" data-career-jump="${i}">${escapeHtml(t)}</button>`).join('')}</div>
      </aside>
      <article class="md" id="careerMd">${renderMarkdown(md, { skipFirstH1: false })}</article>
    </div>
  `;

  const copyBtn = $('#copyCareerBtn');
  if (copyBtn) copyBtn.onclick = () => copyText(md);
  const heads = $$('#careerMd h2');
  $$('[data-career-jump]').forEach((b) => {
    b.onclick = () => {
      const h = heads[Number(b.dataset.careerJump)];
      if (h) h.scrollIntoView({ behavior: 'smooth', block: 'start' });
    };
  });
}

/* ============ 代码片段弹窗 ============ */

async function openCodeModal(path, start) {
  state.codeModal = { path, start: start || 1, data: null, error: '' };
  renderCodeModal();
  try {
    const data = await api('/api/code?path=' + encodeURIComponent(path) + '&start=' + encodeURIComponent(start || 1));
    if (state.codeModal && state.codeModal.path === path) state.codeModal.data = data;
  } catch (e) {
    if (state.codeModal && state.codeModal.path === path) state.codeModal.error = e.message;
  }
  renderCodeModal();
}

function closeCodeModal() {
  state.codeModal = null;
  renderCodeModal();
}

function renderCodeModal() {
  const root = $('#modalRoot');
  if (!root) return;
  const m = state.codeModal;
  if (!m) {
    root.innerHTML = '';
    document.body.style.overflow = '';
    return;
  }
  document.body.style.overflow = 'hidden';

  let body;
  if (m.error) {
    body = '<div class="error-box" style="margin:16px">无法查看源码：' + escapeHtml(m.error) + '</div>';
  } else if (!m.data) {
    body = '<div class="code-loading">加载源码中…</div>';
  } else {
    const lines = String(m.data.content || '').split('\n');
    const startLine = Number(m.data.start || 1);
    body = '<div class="code-table">' + lines.map((ln, i) =>
      `<div class="code-line"><span class="ln">${startLine + i}</span><span class="lc">${escapeHtml(ln)}</span></div>`
    ).join('') + '</div>';
  }
  const range = m.data
    ? `第 ${m.data.start}-${m.data.end} 行 / 共 ${m.data.total_lines} 行${m.data.truncated ? '（仅显示片段）' : ''}`
    : '';

  root.innerHTML = `<div class="modal-backdrop" id="codeBackdrop">
    <div class="modal" role="dialog" aria-modal="true" aria-label="${escapeHtml(m.path)}">
      <div class="modal-head">
        <span class="path">${escapeHtml(m.path)}</span>
        <span class="range">${escapeHtml(range)}</span>
        ${m.data ? `<button class="btn small ghost" type="button" data-copy="${escapeHtml(m.data.content)}">复制代码</button>` : ''}
        <button class="btn small ghost" type="button" id="codeCloseBtn">关闭</button>
      </div>
      <div class="code-body">${body}</div>
    </div>
  </div>`;
  const closeBtn = $('#codeCloseBtn');
  if (closeBtn) closeBtn.onclick = closeCodeModal;
  const backdrop = $('#codeBackdrop');
  if (backdrop) backdrop.onclick = (e) => { if (e.target.id === 'codeBackdrop') closeCodeModal(); };
}

/* ============ 全局事件与启动 ============ */

document.addEventListener('click', (e) => {
  const copyEl = e.target.closest('[data-copy]');
  if (copyEl) {
    copyText(copyEl.dataset.copy || '');
    return;
  }
  const refEl = e.target.closest('[data-code-path]');
  if (refEl) {
    e.preventDefault();
    openCodeModal(refEl.dataset.codePath, 1);
  }
});

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && state.codeModal) closeCodeModal();
});

// 题库列表委托（在 viewQuiz 之后常驻）
const _origViewQuiz = viewQuiz;
async function viewQuizWrapped(param, query) {
  await _origViewQuiz(param, query);
  bindQuizList();
}
VIEWS.quiz = viewQuizWrapped;

window.addEventListener('hashchange', navigate);

if (!location.hash) {
  try { history.replaceState(null, '', '#/overview'); } catch (_e) { /* ignore */ }
}
navigate();
