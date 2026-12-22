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

    // 表格：| a | b | / | --- | --- |
    if (trimmed.startsWith('|') && i + 1 < lines.length &&
        /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])) {
      flushPara();
      const splitRow = (row) => row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
      const headers = splitRow(trimmed);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(splitRow(lines[i]));
        i++;
      }
      const thead = '<thead><tr>' + headers.map((c) => '<th>' + inlineMd(c) + '</th>').join('') + '</tr></thead>';
      const tbody = '<tbody>' + rows.map((r) => '<tr>' + headers.map((_h, ci) => '<td>' + inlineMd(r[ci] || '') + '</td>').join('') + '</tr>').join('') + '</tbody>';
      out.push('<div class="md-table-wrap"><table class="md-table">' + thead + tbody + '</table></div>');
      continue;
    }

    if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
      flushPara();
      out.push('<hr>');
      i++;
      continue;
    }

    if (trimmed.startsWith('>')) {
      if (opts.skipFirstH1 && !opts.keepFirstQuote && !skippedMeta) {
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

/* ============ 项目进度与代码草稿（localStorage） ============ */

const COURSE_STORAGE_KEY = 'lank.course.progress.v2';
const DRAFT_STORAGE_KEY = 'lank.course.drafts.v2';

function emptyProgress() {
  return { steps: {}, code: {}, previewAll: false };
}

function loadCourseProgress() {
  try {
    const raw = localStorage.getItem(COURSE_STORAGE_KEY);
    const obj = raw ? JSON.parse(raw) : {};
    if (!obj || typeof obj !== 'object') return emptyProgress();
    return {
      steps: (obj.steps && typeof obj.steps === 'object') ? obj.steps : {},
      code: (obj.code && typeof obj.code === 'object') ? obj.code : {},
      previewAll: !!obj.previewAll,
    };
  } catch (_e) { return emptyProgress(); }
}
function saveCourseProgress() {
  try { localStorage.setItem(COURSE_STORAGE_KEY, JSON.stringify(state.courseProgress)); } catch (_e) { /* ignore */ }
}
function loadCodeDrafts() {
  try {
    const obj = JSON.parse(localStorage.getItem(DRAFT_STORAGE_KEY) || '{}');
    return (obj && typeof obj === 'object') ? obj : {};
  } catch (_e) { return {}; }
}
function saveCodeDrafts() {
  try { localStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(state.codeDrafts)); } catch (_e) { /* ignore */ }
}
function clearCodeDrafts() {
  try { localStorage.removeItem(DRAFT_STORAGE_KEY); } catch (_e) { /* ignore */ }
}

const state = {
  route: { name: 'learn', param: '', query: {} },
  course: null,
  courseProgress: loadCourseProgress(),
  step: null,
  codeDrafts: loadCodeDrafts(),
  codeRun: null,
  diagramTimer: null,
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
  ideCollapsed: new Set(),
};

function stopTimers() {
  clearTimeout(state.runPollTimer);
  clearTimeout(state.jobPollTimer);
  state.runPollTimer = null;
  state.jobPollTimer = null;
  if (state.diagramTimer) {
    clearInterval(state.diagramTimer);
    state.diagramTimer = null;
  }
}

/* ============ 路由 ============ */

const VIEWS = {
  learn: viewLearn,
  overview: (param) => {
    try { history.replaceState(null, '', '#/learn'); } catch (_e) { /* ignore */ }
    return viewLearn(param);
  },
  concepts: viewConcepts,
  quiz: viewQuiz,
  runs: viewRuns,
  memory: viewMemory,
  eval: viewEval,
  career: viewCareer,
};

function setActiveNav(name) {
  const target = (name === 'overview' || !VIEWS[name]) ? 'learn' : name;
  $$('#nav a').forEach((a) => {
    const active = a.dataset.nav === target;
    a.classList.toggle('active', active);
    if (active) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
}

function navigate() {
  const raw = (location.hash || '#/learn').replace(/^#\/?/, '');
  const [pathPart, queryPart] = raw.split('?');
  const segs = pathPart.split('/').filter(Boolean).map((s) => {
    try { return decodeURIComponent(s); } catch (_e) { return s; }
  });
  const query = {};
  new URLSearchParams(queryPart || '').forEach((v, k) => { query[k] = v; });
  const name = segs[0] || 'learn';
  const param = segs[1] || '';
  stopTimers();
  const strayIde = document.querySelector('body > .ide.ide-fullscreen');
  if (strayIde) strayIde.remove();
  document.body.style.overflow = '';
  state.route = { name, param, query };
  const viewName = name === 'overview' ? 'learn' : (VIEWS[name] ? name : 'learn');
  document.body.dataset.view = viewName;
  setActiveNav(name);
  const root = $('#view');
  root.classList.remove('view-enter');
  root.innerHTML = '<div class="loading">加载中…</div>';
  window.scrollTo(0, 0);
  root.classList.add('view-enter');
  const view = VIEWS[name] || VIEWS.learn;
  Promise.resolve(view(param, query)).catch((e) => {
    root.innerHTML = '<div class="error-box"><strong>加载失败：</strong>' + escapeHtml(e && e.message ? e.message : String(e)) + '</div>';
  });
}

/* ============ 视图：从零搭建 mini-lank ============ */

async function viewLearn(param) {
  await ensureCourse();
  if (param) return viewStepPage(param);
  renderCourseMap();
}

async function ensureCourse() {
  if (!state.course) state.course = await api('/api/course');
  const c = state.course;
  const st = c.stats || {};
  const foot = $('#footerMeta');
  if (foot) {
    foot.textContent = st.steps + ' 步 · ' + st.stages + ' 个阶段 · ' + st.modules + ' 个代码模块 · ' +
      st.tests + ' 条隐藏断言 · ' + st.questions + ' 道八股';
  }
  const pill = $('#versionPill');
  if (pill && c.lank && c.lank.version) pill.textContent = 'v' + c.lank.version;
}

function stepCompleted(id) {
  return !!(state.courseProgress.steps[id] && state.courseProgress.steps[id].completed);
}

function stepUnlocked(index) {
  if (state.courseProgress.previewAll) return true;
  if (index <= 0) return true;
  const steps = (state.course && state.course.steps) || [];
  const prev = steps[index - 1];
  return !!(prev && stepCompleted(prev.id));
}

function computeProgress() {
  const steps = (state.course && state.course.steps) || [];
  let done = 0;
  for (const s of steps) {
    if (stepCompleted(s.id)) done++;
  }
  const total = steps.length;
  return { done, total, pct: total ? Math.round((done / total) * 100) : 0 };
}

/* 收集「已完成步骤」的代码草稿：{目标文件路径: 代码}，让后续步骤的测试跑在你自己的实现上 */
function collectUserFiles() {
  const files = {};
  const steps = (state.course && state.course.steps) || [];
  for (const s of steps) {
    if (!s.exercise_id || !s.file) continue;
    if (!stepCompleted(s.id)) continue;
    if (Object.prototype.hasOwnProperty.call(state.codeDrafts, s.exercise_id)) {
      files[s.file] = state.codeDrafts[s.exercise_id];
    }
  }
  return files;
}

function stepRequirements(step) {
  const ex = step.exercise;
  const codeDone = !ex || !!state.courseProgress.code[ex.id];
  return { hasCode: !!ex, codeDone, satisfied: codeDone };
}

function projectTreeHtml(c) {
  const files = (c.project && c.project.files) || [];
  const steps = c.steps || [];
  const stepById = {};
  const stepIndex = {};
  steps.forEach((s, i) => { stepById[s.id] = s; stepIndex[s.id] = i; });
  const nextStep = steps.find((s) => !stepCompleted(s.id)) || null;

  const groups = [];
  const groupMap = {};
  for (const f of files) {
    const parts = f.path.split('/');
    const dir = parts.length > 1 ? parts.slice(0, -1).join('/') + '/' : './';
    if (!groupMap[dir]) { groupMap[dir] = []; groups.push(dir); }
    groupMap[dir].push(f);
  }

  return groups.map((dir) => {
    const rows = groupMap[dir].map((f) => {
      const step = f.step ? stepById[f.step] : null;
      const idx = step ? stepIndex[f.step] : -1;
      const done = step ? stepCompleted(f.step) : true;
      const unlocked = step ? stepUnlocked(idx) : true;
      const isNext = !!(step && nextStep && step.id === nextStep.id);
      const cls = f.provided ? 'provided' : (done ? 'done' : (isNext ? 'current' : (unlocked ? 'open' : 'todo')));
      const base = f.path.split('/').pop();
      const mark = f.provided ? '·' : (done ? '✓' : (step ? String(step.order) : ''));
      const badge = f.provided ? '骨架' : (done ? '你已写' : (step ? '第 ' + step.order + ' 步' : ''));
      const title = step ? ('第 ' + step.order + ' 步 · ' + step.title) : f.role;
      const attrs = step
        ? ` data-tree-step="${escapeHtml(f.step)}" data-tree-idx="${idx}" data-tree-title="${escapeHtml(step.title)}"`
        : ` data-scaffold-path="${escapeHtml(f.path)}"`;
      return `<button type="button" class="tree-file ${cls}" title="${escapeHtml(title)} · ${escapeHtml(f.role)}"${attrs}>
        <span class="tree-mark">${mark}</span>
        <span class="tree-name">${escapeHtml(base)}</span>
        <span class="tree-role">${escapeHtml(f.role)}</span>
        <span class="tree-badge">${escapeHtml(badge)}</span>
      </button>`;
    }).join('');
    return `<div class="tree-group">
      <div class="tree-dir">${escapeHtml(dir)}</div>
      <div class="tree-files">${rows}</div>
    </div>`;
  }).join('');
}

function renderCourseMap() {
  const c = state.course;
  const root = $('#view');
  const prog = computeProgress();
  const steps = c.steps || [];
  const stepById = {};
  const stepIdx = {};
  steps.forEach((s, i) => { stepById[s.id] = s; stepIdx[s.id] = i; });
  const nextStep = steps.find((s) => !stepCompleted(s.id)) || null;
  const allDone = prog.total > 0 && prog.done === prog.total;

  const stagesHtml = (c.stages || []).map((stage) => {
    const doneCount = stage.step_ids.filter((sid) => stepCompleted(sid)).length;
    const stepsHtml = stage.step_ids.map((sid) => {
      const st = stepById[sid];
      if (!st) return '';
      const idx = stepIdx[sid];
      const done = stepCompleted(sid);
      const unlocked = stepUnlocked(idx);
      const isNext = !!(nextStep && nextStep.id === sid);
      const statusCls = done ? 'done' : (unlocked ? 'open' : 'locked');
      const statusText = done ? '已完成' : (isNext ? '当前步骤' : (unlocked ? '可开始' : '未解锁'));
      const fileChip = st.file
        ? `<code class="path-file">${escapeHtml(st.file)}</code>`
        : '<span class="path-file readonly">收尾 · 无代码</span>';
      const tags = (st.tags || []).map((t) => `<span class="pill">${escapeHtml(t)}</span>`).join('');
      return `<div class="path-level ${statusCls}${isNext ? ' current' : ''}">
        <button type="button" class="path-step ${statusCls}" data-step-id="${escapeHtml(sid)}" ${unlocked ? '' : 'aria-disabled="true"'}>
          <span class="path-no">${done ? '✓' : String(st.order).padStart(2, '0')}</span>
          <span class="path-main">
            <span class="path-meta">
              <span class="path-status ${statusCls}">${statusText}</span>
              ${fileChip}
              ${st.duration ? `<span class="path-dur">${escapeHtml(st.duration)}</span>` : ''}
            </span>
            <span class="path-title">${escapeHtml(st.title)}</span>
            <span class="path-sub">${escapeHtml(st.subtitle)}</span>
            <span class="chip-row path-tags">${tags}</span>
          </span>
        </button>
      </div>`;
    }).join('');
    return `<section class="path-chapter">
      <div class="path-chapter-head">
        <div class="path-chapter-no">${escapeHtml(stage.no)}</div>
        <div class="path-chapter-info">
          <h2>${escapeHtml(stage.title)}<span>${escapeHtml(stage.subtitle || '')}</span></h2>
          <p>${escapeHtml(stage.desc || '')}</p>
        </div>
        <div class="path-chapter-prog">${doneCount}/${stage.step_ids.length}</div>
      </div>
      <div class="path-levels">${stepsHtml}</div>
    </section>`;
  }).join('');

  const blueprintHtml = `<section class="blueprint-card">
    <div class="blueprint-head">
      <div>
        <div class="blueprint-kicker">PROJECT BLUEPRINT · 目标项目结构</div>
        <h2>${escapeHtml((c.project && c.project.name) || 'mini-lank')}<span class="blueprint-root">/</span></h2>
        <p>${escapeHtml((c.project && c.project.desc) || '')}</p>
      </div>
      <div class="blueprint-legend">
        <span class="lg provided"><i></i>骨架提供（点击看内容）</span>
        <span class="lg done"><i></i>你已写</span>
        <span class="lg current"><i></i>下一步要写</span>
        <span class="lg todo"><i></i>待写</span>
      </div>
    </div>
    <div class="tree">${projectTreeHtml(c)}</div>
    <div class="blueprint-tip">文件名前的数字 = 它在第几步被补全；点击骨架文件查看源码，点击模块文件直接进入对应步骤。所有模块完成后，项目就能离线跑通 <code>python run.py --demo</code>。</div>
  </section>`;

  root.innerHTML = `
    <section class="quest-hero">
      <div class="hero-kicker">PROJECT BUILD · AGENT ENGINEERING</div>
      <h1>从零搭建 <span class="grad">mini-lank</span></h1>
      <p class="hero-desc">${escapeHtml(c.intro || c.subtitle || '')}</p>
      <div class="quest-progress-card">
        <div class="quest-progress-top">
          <div class="quest-rank">
            <span class="quest-rank-label">项目进度</span>
            <strong>已完成 ${prog.done} / ${prog.total} 步</strong>
            <span class="quest-rank-desc">${nextStep
              ? '下一步：第 ' + nextStep.order + ' 步 · ' + escapeHtml(nextStep.title) + (nextStep.file ? '（补全 ' + escapeHtml(nextStep.file) + '）' : '')
              : '全部步骤已完成 —— 下载项目 zip，在本地跑 python run.py --demo'}</span>
          </div>
          <div class="quest-nums">
            <span><b>${prog.done}</b> / ${prog.total} 步</span>
            <span><b>${prog.pct}%</b></span>
          </div>
        </div>
        <div class="quest-bar"><span style="width:${prog.pct}%"></span></div>
        <div class="quest-actions">
          ${nextStep
            ? `<a class="btn primary" href="#/learn/${encodeURIComponent(nextStep.id)}">${prog.done ? '继续搭建' : '开始第 1 步'}：${escapeHtml(nextStep.title)}</a>`
            : '<span class="pill ok">全部步骤已完成</span>'}
          <button type="button" class="btn small ghost" id="exportProjectBtn">下载项目 zip</button>
          <button type="button" class="btn small ghost" id="previewToggle">${state.courseProgress.previewAll ? '关闭预览模式' : '预览全部步骤'}</button>
          <button type="button" class="btn small ghost" id="resetCourseBtn">重置项目进度</button>
        </div>
        ${allDone ? `<div class="quest-complete-pill">mini-lank 的 ${prog.total} 步全部完成 —— 下载 zip 后在本地运行 <code>python run.py --demo</code>，再去 <a href="#/career">求职指南</a> 准备项目讲述 →</div>` : ''}
      </div>
    </section>
    <div class="path-tip">怎么走：每一步先读「施工说明」看清这块在框架里的位置，再补全目标文件并点「运行测试」；隐藏测试全部通过后点「完成这一步」解锁下一步。测试时会组装整个项目，优先使用你已完成的模块实现。进度与草稿只保存在本机浏览器。</div>
    ${blueprintHtml}
    <div class="path-map">${stagesHtml}</div>
    <div class="blueprint-foot">
      <a class="btn ghost" href="#/concepts">概念卡速查</a>
      <a class="btn ghost" href="#/quiz">八股题库（59 题）</a>
      <a class="btn ghost" href="#/career">求职指南</a>
    </div>
  `;

  const pv = $('#previewToggle');
  if (pv) pv.onclick = () => {
    state.courseProgress.previewAll = !state.courseProgress.previewAll;
    saveCourseProgress();
    renderCourseMap();
  };
  const resetBtn = $('#resetCourseBtn');
  if (resetBtn) resetBtn.onclick = () => {
    if (!window.confirm('确定重置项目进度与代码草稿吗？（本机浏览器保存，不可恢复）')) return;
    state.courseProgress = emptyProgress();
    state.quizProgress = {};
    state.quizRevealed = new Set();
    state.codeDrafts = {};
    state.codeRun = null;
    clearCodeDrafts();
    saveCourseProgress();
    saveQuizProgress();
    renderCourseMap();
  };
  const exportBtn = $('#exportProjectBtn');
  if (exportBtn) exportBtn.onclick = downloadProject;

  $$('[data-step-id]', root).forEach((btn) => {
    btn.onclick = () => {
      const sid = btn.dataset.stepId;
      const idx = stepIdx[sid];
      if (!stepUnlocked(idx)) {
        const prev = steps[idx - 1];
        toast('先完成上一步：' + (prev ? prev.title : ''), 'warn');
        return;
      }
      location.hash = '#/learn/' + encodeURIComponent(sid);
    };
  });
  $$('[data-tree-step]', root).forEach((btn) => {
    btn.onclick = () => {
      const sid = btn.dataset.treeStep;
      const idx = Number(btn.dataset.treeIdx);
      if (!stepUnlocked(idx)) {
        const prev = steps[idx - 1];
        toast('第 ' + (idx + 1) + ' 步还没解锁：先完成' + (prev ? '「' + prev.title + '」' : '上一步'), 'warn');
        return;
      }
      location.hash = '#/learn/' + encodeURIComponent(sid);
    };
  });
  $$('[data-scaffold-path]', root).forEach((btn) => {
    btn.onclick = () => {
      // 骨架文件本身就在仓库 content/course/project/ 下，直接用源码查看弹窗读取
      openCodeModal('content/course/project/' + btn.dataset.scaffoldPath, 1);
    };
  });
}

async function downloadProject() {
  const btn = $('#exportProjectBtn');
  if (btn) { btn.disabled = true; btn.textContent = '正在打包…'; }
  try {
    const files = collectUserFiles();
    const resp = await fetch('/api/project/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ files }),
    });
    if (!resp.ok) {
      let msg = '导出失败（HTTP ' + resp.status + '）';
      try { const j = await resp.json(); if (j && j.error) msg = j.error; } catch (_e) { /* ignore */ }
      throw new Error(msg);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'mini-lank.zip';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    toast('已下载 mini-lank.zip（你的实现 ' + Object.keys(files).length + ' 个模块，其余由参考实现补齐）', 'ok');
  } catch (e) {
    toast('导出失败：' + e.message, 'bad');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '下载项目 zip'; }
  }
}

async function viewStepPage(id) {
  const root = $('#view');
  if (!state.sources) {
    try {
      const s = await api('/api/sources');
      state.sources = s.sources || [];
    } catch (_e) { state.sources = []; }
  }
  let step;
  try {
    step = await api('/api/course/steps/' + encodeURIComponent(id));
  } catch (e) {
    root.innerHTML = `<div class="error-box">加载步骤失败：${escapeHtml(e.message)}</div>
      <p style="text-align:center;margin-top:18px"><a class="btn ghost" href="#/learn">返回搭建路线</a></p>`;
    return;
  }
  state.step = step;
  state.codeRun = null;
  renderStepView(step, { justCompleted: false });
  window.scrollTo(0, 0);
}

/* ============ 代码编辑器（VS Code 风格 IDE）：语法高亮 / 资源管理器 / 缩略图 ============ */

const IDE_KEYWORDS = new Set([
  'False', 'None', 'True', 'and', 'as', 'assert', 'async', 'await', 'break', 'class', 'continue',
  'def', 'del', 'elif', 'else', 'except', 'finally', 'for', 'from', 'global', 'if', 'import', 'in',
  'is', 'lambda', 'nonlocal', 'not', 'or', 'pass', 'raise', 'return', 'try', 'while', 'with', 'yield',
  'match', 'case',
]);
const IDE_CONTROL = new Set([
  'and', 'as', 'assert', 'async', 'await', 'break', 'continue', 'del', 'elif', 'else', 'except',
  'finally', 'for', 'if', 'in', 'is', 'lambda', 'match', 'case', 'not', 'or', 'pass', 'raise',
  'return', 'try', 'while', 'with', 'yield',
]);
const IDE_BUILTINS = new Set([
  'print', 'len', 'range', 'str', 'int', 'float', 'bool', 'list', 'dict', 'set', 'tuple', 'frozenset',
  'open', 'enumerate', 'zip', 'map', 'filter', 'sorted', 'reversed', 'sum', 'min', 'max', 'abs',
  'round', 'type', 'isinstance', 'issubclass', 'hasattr', 'getattr', 'setattr', 'delattr', 'super',
  'property', 'staticmethod', 'classmethod', 'object', 'bytes', 'bytearray', 'any', 'all', 'repr',
  'hash', 'id', 'iter', 'next', 'input', 'divmod', 'pow', 'ord', 'chr', 'format', 'callable', 'vars',
  'dir', 'globals', 'locals', 'Exception', 'BaseException', 'ValueError', 'TypeError', 'KeyError',
  'IndexError', 'AttributeError', 'RuntimeError', 'TimeoutError', 'ConnectionError', 'StopIteration',
  'NotImplementedError', 'ZeroDivisionError', 'FileNotFoundError', 'OSError', 'ImportError',
  'ModuleNotFoundError',
]);
const IDE_MINIMAP_COLORS = {
  kw: '#569cd6', ctrl: '#c586c0', str: '#ce9178', com: '#6a9955', num: '#b5cea8',
  def: '#dcdcaa', cls: '#4ec9b0', bi: '#4ec9b0', dec: '#dcdcaa', id: '#9cdcfe',
  op: '#c8c8c8', br: '#c8c8c8', punc: '#a8a8a8',
};

function ideTokenizeLine(line, state) {
  const tokens = [];
  const n = line.length;
  let i = 0;
  let prevWord = '';
  while (i < n) {
    if (state.triple) {
      const end = line.indexOf(state.triple, i);
      if (end === -1) {
        tokens.push({ t: 'str', s: line.slice(i) });
        i = n;
      } else {
        tokens.push({ t: 'str', s: line.slice(i, end + 3) });
        i = end + 3;
        state.triple = null;
      }
      continue;
    }
    const ch = line[i];
    if (ch === ' ' || ch === '\t') {
      let j = i;
      while (j < n && (line[j] === ' ' || line[j] === '\t')) j++;
      tokens.push({ t: 'ws', s: line.slice(i, j) });
      i = j;
      continue;
    }
    if (ch === '#') {
      tokens.push({ t: 'com', s: line.slice(i) });
      break;
    }
    if (line.startsWith('"""', i) || line.startsWith("'''", i)) {
      const q = line.slice(i, i + 3);
      const end = line.indexOf(q, i + 3);
      if (end === -1) {
        tokens.push({ t: 'str', s: line.slice(i) });
        state.triple = q;
        i = n;
      } else {
        tokens.push({ t: 'str', s: line.slice(i, end + 3) });
        i = end + 3;
      }
      continue;
    }
    if (ch === '"' || ch === "'") {
      let j = i + 1;
      while (j < n) {
        if (line[j] === '\\') { j += 2; continue; }
        if (line[j] === ch) { j++; break; }
        j++;
      }
      tokens.push({ t: 'str', s: line.slice(i, j) });
      i = j;
      continue;
    }
    if (ch === '@' && /[A-Za-z_]/.test(line[i + 1] || '')) {
      let j = i + 1;
      while (j < n && /[\w.]/.test(line[j])) j++;
      tokens.push({ t: 'dec', s: line.slice(i, j) });
      i = j;
      continue;
    }
    if (/[0-9]/.test(ch)) {
      let j = i;
      while (j < n && /[0-9a-fA-FxXoObB_.]/.test(line[j])) j++;
      tokens.push({ t: 'num', s: line.slice(i, j) });
      i = j;
      continue;
    }
    if (/[A-Za-z_\u4e00-\u9fff]/.test(ch)) {
      let j = i + 1;
      while (j < n && /[A-Za-z0-9_\u4e00-\u9fff]/.test(line[j])) j++;
      const word = line.slice(i, j);
      let t = 'id';
      if (IDE_CONTROL.has(word)) {
        t = 'ctrl';
        prevWord = '';
      } else if (IDE_KEYWORDS.has(word)) {
        t = 'kw';
        prevWord = (word === 'def' || word === 'class') ? word : '';
      } else if (prevWord === 'def') {
        t = 'def';
        prevWord = '';
      } else if (prevWord === 'class') {
        t = 'cls';
        prevWord = '';
      } else {
        prevWord = '';
        if (IDE_BUILTINS.has(word)) t = 'bi';
        else if (word === 'self' || word === 'cls') t = 'kw';
      }
      if (t === 'id') {
        let k = j;
        while (k < n && line[k] === ' ') k++;
        if (line[k] === '(') t = 'def';
      }
      tokens.push({ t, s: word });
      i = j;
      continue;
    }
    if ('+-*/%=<>!&|^~:'.indexOf(ch) >= 0) { tokens.push({ t: 'op', s: ch }); i++; continue; }
    if ('()[]{}'.indexOf(ch) >= 0) { tokens.push({ t: 'br', s: ch }); i++; continue; }
    if (ch === ',' || ch === '.' || ch === ';') { tokens.push({ t: 'punc', s: ch }); i++; continue; }
    tokens.push({ t: 'id', s: ch });
    i++;
  }
  return tokens;
}

function ideParseCode(code) {
  const lines = String(code == null ? '' : code).split('\n');
  const state = { triple: null };
  return lines.map((line) => ideTokenizeLine(line, state));
}

function ideHighlightHtml(parsed) {
  return parsed.map((tokens) => {
    const inner = tokens.map((tk) => (tk.t === 'ws' || tk.t === 'punc')
      ? escapeHtml(tk.s)
      : '<span class="tk-' + tk.t + '">' + escapeHtml(tk.s) + '</span>').join('');
    return '<div class="hl-line">' + (inner || ' ') + '</div>';
  }).join('');
}

function ideBreadcrumbHtml(file) {
  const parts = ['mini-lank'].concat(String(file || '').split('/').filter(Boolean));
  return parts.map((p, i) => (i === parts.length - 1)
    ? '<span class="ide-crumb-file">' + escapeHtml(p) + '</span>'
    : '<span>' + escapeHtml(p) + '</span><span class="ide-crumb-sep">›</span>').join('');
}

function ideTreeHtml(step) {
  const files = ((state.course && state.course.project && state.course.project.files) || []);
  const steps = (state.course && state.course.steps) || [];
  const stepIdx = {};
  const stepById = {};
  steps.forEach((st, i) => { stepIdx[st.id] = i; stepById[st.id] = st; });
  const root = { dirs: {}, files: [] };
  for (const f of files) {
    const parts = f.path.split('/');
    let node = root;
    for (let i = 0; i < parts.length - 1; i++) {
      const d = parts[i];
      if (!node.dirs[d]) node.dirs[d] = { dirs: {}, files: [] };
      node = node.dirs[d];
    }
    node.files.push(f);
  }
  function renderNode(node, prefix) {
    let html = '';
    const dirNames = Object.keys(node.dirs).sort();
    for (const d of dirNames) {
      const full = prefix ? prefix + '/' + d : d;
      const collapsed = !!(state.ideCollapsed && state.ideCollapsed.has(full));
      html += `<div class="ide-folder${collapsed ? ' collapsed' : ''}">
        <button type="button" class="ide-row ide-folder-row" data-ide-folder="${escapeHtml(full)}" title="${escapeHtml(full)}/">
          <span class="ide-chev">▾</span><span class="ide-folder-name">${escapeHtml(d)}</span>
        </button>
        <div class="ide-children">${renderNode(node.dirs[d], full)}</div>
      </div>`;
    }
    const sortedFiles = node.files.slice().sort((a, b) => a.path.split('/').pop().localeCompare(b.path.split('/').pop()));
    for (const f of sortedFiles) {
      const base = f.path.split('/').pop();
      const isActive = !!(step.file && f.path === step.file);
      const st = f.step ? stepById[f.step] : null;
      const idx = f.step ? stepIdx[f.step] : -1;
      let cls = 'ide-file-row';
      let attrs = '';
      let mark = '';
      if (isActive) {
        cls += ' active';
        mark = '<span class="ide-mark active-mark" title="当前步骤的目标文件">●</span>';
      } else if (f.provided) {
        cls += ' provided';
        attrs = ` data-ide-scaffold="${escapeHtml(f.path)}"`;
        mark = '<span class="ide-mark lock-mark" title="骨架提供 · 点击只读查看">◇</span>';
      } else if (st) {
        const done = stepCompleted(f.step);
        const unlocked = stepUnlocked(idx);
        cls += done ? ' done' : (unlocked ? ' open' : ' locked');
        attrs = ` data-ide-step="${escapeHtml(f.step)}" data-ide-idx="${idx}"`;
        if (done) mark = '<span class="ide-mark done-mark" title="已完成">✓</span>';
      }
      const title = st ? ('第 ' + st.order + ' 步 · ' + st.title) : f.role;
      const ext = base.endsWith('.py') ? 'py' : (base.endsWith('.md') ? 'md' : '');
      html += `<button type="button" class="${cls}" title="${escapeHtml(title)}"${attrs}>
        <span class="ide-fi ${ext}">${ext || '·'}</span><span class="ide-fname">${escapeHtml(base)}</span>${mark}
      </button>`;
    }
    return html;
  }
  return '<div class="ide-root-row"><span class="ide-chev">▾</span><span>mini-lank</span></div>' + renderNode(root, '');
}

function setIdeFullscreen(force) {
  const shell = document.querySelector('.ide');
  if (!shell) return;
  const isOn = shell.classList.contains('ide-fullscreen');
  const on = typeof force === 'boolean' ? force : !isOn;
  if (on === isOn) return;
  const block = document.querySelector('#levelCodeBlock');
  const resultEl = document.querySelector('#codeResult');
  if (on) {
    shell.classList.add('ide-fullscreen');
    document.body.appendChild(shell);
    // 全屏时把测试结果面板收进 IDE 底部（编辑器与状态栏之间），像 VS Code 的底部面板
    const statusEl = shell.querySelector('.ide-status');
    if (resultEl && statusEl && statusEl.parentNode) statusEl.parentNode.insertBefore(resultEl, statusEl);
    document.body.style.overflow = 'hidden';
  } else {
    shell.classList.remove('ide-fullscreen');
    if (block && resultEl) block.appendChild(resultEl);
    if (block && resultEl && resultEl.parentNode === block) block.insertBefore(shell, resultEl);
    else if (block) block.appendChild(shell);
    document.body.style.overflow = '';
  }
  const fsLabel = $('#ideFullscreenLabel');
  if (fsLabel) fsLabel.textContent = on ? '退出全屏' : '全屏';
  const fsBtn = $('#ideFullscreenBtn');
  if (fsBtn) fsBtn.setAttribute('title', on ? '退出全屏（Esc）' : '全屏（Esc 退出）');
  setTimeout(() => { if (state.ideRefresh) state.ideRefresh(); }, 90);
}

function bindIdeEditor(step, editor) {
  const ex = step.exercise;
  const scope = $('#view');
  const shell = $('#ideShell');
  const highlight = $('#codeHighlight');
  const gutter = $('#codeGutterInner');
  const activeLineEl = $('#codeActiveLine');
  const cursorEl = $('#codeCursor');
  const minimap = $('#codeMinimap');
  const dirtyEl = $('#codeDirty');
  if (!highlight || !gutter || !activeLineEl) return;
  const LINE_H = 21;
  const PAD_TOP = 12;
  let parsed = [];
  let caretLine = -1;

  editor.value = state.codeDrafts[ex.id] !== undefined
    ? state.codeDrafts[ex.id] : ex.starter_code;

  function drawMinimap() {
    if (!minimap) return;
    const rect = minimap.getBoundingClientRect();
    const w = Math.round(rect.width), h = Math.round(rect.height);
    if (!w || !h) return;
    const dpr = window.devicePixelRatio || 1;
    if (minimap.width !== Math.round(w * dpr) || minimap.height !== Math.round(h * dpr)) {
      minimap.width = Math.round(w * dpr);
      minimap.height = Math.round(h * dpr);
    }
    const ctx = minimap.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const total = Math.max(parsed.length, 1);
    const padY = 6;
    const availH = Math.max(10, h - padY * 2);
    const rowH = Math.max(1, Math.min(3, availH / total));
    const charW = Math.max(0.55, Math.min(0.85, (w - 16) / 92));
    ctx.globalAlpha = 0.62;
    for (let i = 0; i < parsed.length; i++) {
      const y = padY + i * rowH;
      if (y > h) break;
      let x = 6;
      for (const tk of parsed[i]) {
        if (tk.t === 'ws') { x += tk.s.length * charW; continue; }
        const cw = Math.max(1, tk.s.length * charW);
        ctx.fillStyle = IDE_MINIMAP_COLORS[tk.t] || '#9a9a9a';
        ctx.fillRect(x, y, cw, Math.max(1, rowH - 0.7));
        x += cw;
        if (x > w - 4) break;
      }
    }
    ctx.globalAlpha = 1;
    const scrollH = Math.max(editor.scrollHeight, 1);
    const viewH = Math.max(14, Math.min(availH, (editor.clientHeight / scrollH) * availH));
    const maxScroll = Math.max(1, scrollH - editor.clientHeight);
    const ratio = Math.min(1, Math.max(0, editor.scrollTop / maxScroll));
    const viewTop = padY + ratio * (availH - viewH);
    ctx.fillStyle = 'rgba(255, 255, 255, 0.07)';
    ctx.fillRect(0, viewTop, w, viewH);
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
    ctx.strokeRect(0.5, viewTop + 0.5, w - 1, viewH - 1);
  }

  function updateActiveLineTrack() {
    activeLineEl.style.transform = 'translateY(' + (PAD_TOP + Math.max(caretLine, 0) * LINE_H - editor.scrollTop) + 'px)';
  }

  function updateCaret() {
    const pos = editor.selectionStart || 0;
    const before = editor.value.slice(0, pos);
    const lines = before.split('\n');
    const lineIdx = lines.length - 1;
    const col = lines[lines.length - 1].length + 1;
    if (cursorEl) {
      const selLen = Math.abs((editor.selectionEnd || 0) - pos);
      cursorEl.textContent = selLen > 0
        ? '行 ' + (lineIdx + 1) + ', 列 ' + col + '（已选 ' + selLen + ' 个字符）'
        : '行 ' + (lineIdx + 1) + ', 列 ' + col;
    }
    if (lineIdx !== caretLine) {
      caretLine = lineIdx;
      if (gutter.children.length) {
        Array.prototype.forEach.call(gutter.children, (el, i) => el.classList.toggle('active', i === caretLine));
      }
      updateActiveLineTrack();
    }
  }

  function syncScroll() {
    highlight.scrollTop = editor.scrollTop;
    highlight.scrollLeft = editor.scrollLeft;
    gutter.style.transform = 'translateY(' + (-editor.scrollTop) + 'px)';
    updateActiveLineTrack();
    drawMinimap();
  }

  function refresh() {
    parsed = ideParseCode(editor.value);
    highlight.innerHTML = ideHighlightHtml(parsed);
    if (gutter.children.length !== parsed.length) {
      let gut = '';
      for (let i = 0; i < parsed.length; i++) gut += '<div class="ide-ln">' + (i + 1) + '</div>';
      gutter.innerHTML = gut;
      caretLine = -1;
    }
    if (dirtyEl) dirtyEl.classList.toggle('on', editor.value !== ex.starter_code);
    syncScroll();
    updateCaret();
    if (caretLine >= 0 && gutter.children.length) {
      Array.prototype.forEach.call(gutter.children, (el, i) => el.classList.toggle('active', i === caretLine));
    }
    drawMinimap();
  }

  function replaceRange(start, end, text) {
    editor.setRangeText(text, start, end, 'end');
    state.codeDrafts[ex.id] = editor.value;
    saveCodeDrafts();
    refresh();
  }

  function indentSelection() {
    const v = editor.value;
    const sPos = editor.selectionStart;
    const ePos = editor.selectionEnd;
    if (sPos !== ePos && v.slice(sPos, ePos).indexOf('\n') >= 0) {
      const lineStart = v.lastIndexOf('\n', sPos - 1) + 1;
      let lineEnd = v.indexOf('\n', ePos - 1);
      if (lineEnd === -1) lineEnd = v.length;
      const block = v.slice(lineStart, lineEnd).split('\n').map((l) => '    ' + l).join('\n');
      editor.setRangeText(block, lineStart, lineEnd, 'select');
      editor.setSelectionRange(lineStart, lineStart + block.length);
      state.codeDrafts[ex.id] = editor.value;
      saveCodeDrafts();
      refresh();
      return;
    }
    replaceRange(sPos, ePos, '    ');
  }

  function toggleComment() {
    const v = editor.value;
    const sPos = editor.selectionStart;
    const ePos = editor.selectionEnd;
    const lineStart = v.lastIndexOf('\n', sPos - 1) + 1;
    let probe = ePos;
    if (ePos > sPos && v[ePos - 1] === '\n') probe = ePos - 1;
    let lineEnd = v.indexOf('\n', probe);
    if (lineEnd === -1) lineEnd = v.length;
    const lines = v.slice(lineStart, lineEnd).split('\n');
    const nonEmpty = lines.filter((l) => l.trim().length);
    if (!nonEmpty.length) return;
    const allCommented = nonEmpty.every((l) => /^\s*#/.test(l));
    const next = lines.map((l) => {
      if (!l.trim().length) return l;
      return allCommented ? l.replace(/^(\s*)#\s?/, '$1') : l.replace(/^(\s*)/, '$1# ');
    }).join('\n');
    editor.setRangeText(next, lineStart, lineEnd, 'select');
    editor.setSelectionRange(lineStart, lineStart + next.length);
    state.codeDrafts[ex.id] = editor.value;
    saveCodeDrafts();
    refresh();
  }

  editor.addEventListener('input', () => {
    state.codeDrafts[ex.id] = editor.value;
    saveCodeDrafts();
    refresh();
  });
  editor.addEventListener('scroll', syncScroll);
  editor.addEventListener('click', updateCaret);
  editor.addEventListener('keyup', updateCaret);
  editor.addEventListener('select', updateCaret);
  editor.addEventListener('focus', updateCaret);
  editor.addEventListener('keydown', (e) => {
    if (e.key === 'Tab') {
      e.preventDefault();
      indentSelection();
    } else if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      runStepExercise();
    } else if ((e.ctrlKey || e.metaKey) && (e.key === '/' || e.key === '?')) {
      e.preventDefault();
      toggleComment();
    } else if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) {
      e.preventDefault();
      state.codeDrafts[ex.id] = editor.value;
      saveCodeDrafts();
      toast('草稿已自动保存', 'ok');
    } else if (e.key === 'Enter' && !e.isComposing && !e.ctrlKey && !e.metaKey && !e.altKey
               && editor.selectionStart === editor.selectionEnd) {
      const v = editor.value;
      const pos = editor.selectionStart;
      const lineStart = v.lastIndexOf('\n', pos - 1) + 1;
      const line = v.slice(lineStart, pos);
      let indent = (line.match(/^[ \t]*/) || [''])[0];
      if (/:\s*$/.test(line)) indent += '    ';
      e.preventDefault();
      replaceRange(pos, pos, '\n' + indent);
    }
  });

  if (minimap) {
    minimap.addEventListener('mousedown', (e) => {
      const rect = minimap.getBoundingClientRect();
      const ratio = Math.min(1, Math.max(0, (e.clientY - rect.top) / Math.max(1, rect.height)));
      const maxScroll = Math.max(0, editor.scrollHeight - editor.clientHeight);
      editor.scrollTop = ratio * maxScroll;
      syncScroll();
      editor.focus();
    });
  }

  const runBtn = $('#runCodeBtn');
  if (runBtn) runBtn.onclick = runStepExercise;
  const resetBtn = $('#resetCodeBtn');
  if (resetBtn) resetBtn.onclick = () => {
    editor.value = ex.starter_code;
    state.codeDrafts[ex.id] = editor.value;
    saveCodeDrafts();
    state.codeRun = null;
    renderCodeResult(null);
    refresh();
    editor.focus();
    toast('已重置为初始代码', 'info');
  };
  const solBtn = $('#showSolutionBtn');
  let refRendered = false;
  function toggleReference(force) {
    const box = $('#solutionBox');
    if (!box || !shell) return;
    const isOpen = shell.classList.contains('ref-open');
    const open = typeof force === 'boolean' ? force : !isOpen;
    if (open === isOpen) return;
    shell.classList.toggle('ref-open', open);
    if (solBtn) {
      solBtn.textContent = open ? '收起参考' : '参考实现';
      solBtn.classList.toggle('on', open);
      solBtn.setAttribute('title', open ? '收起参考实现' : '在编辑器右侧查看参考实现');
    }
    if (!open) {
      setTimeout(() => { syncScroll(); drawMinimap(); }, 30);
      return;
    }
    if (refRendered) {
      setTimeout(() => { syncScroll(); }, 30);
      return;
    }
    box.innerHTML = '<div class="ide-ref-head"><span class="ide-ref-title">参考实现</span><span class="ide-ref-file">加载中…</span></div>';
    api('/api/exercises/' + encodeURIComponent(ex.id) + '/solution').then((data) => {
      const parsedRef = ideParseCode(data.solution || '');
      let nums = '';
      for (let i = 0; i < parsedRef.length; i++) nums += '<div class="ide-ln">' + (i + 1) + '</div>';
      box.innerHTML = '<div class="ide-ref-head"><span class="ide-ref-title">参考实现</span><span class="ide-ref-file">' + escapeHtml(ex.target_file) + '</span><button type="button" class="ide-ref-close" id="refCloseBtn" title="关闭参考实现">×</button></div>'
        + '<div class="ide-ref-body"><div class="ide-ref-gutter">' + nums + '</div><pre class="ide-ref-code"><code>' + ideHighlightHtml(parsedRef) + '</code></pre></div>'
        + '<div class="ide-ref-foot">先自己写出来再看，收获更大；参考实现只读，不会改动你的代码。</div>';
      refRendered = true;
      const closeBtn = $('#refCloseBtn');
      if (closeBtn) closeBtn.onclick = () => toggleReference(false);
      setTimeout(() => { syncScroll(); }, 40);
    }).catch((e) => {
      box.innerHTML = '<div class="ide-ref-head"><span class="ide-ref-title">参考实现</span><span class="ide-ref-file">加载失败</span></div>'
        + '<div class="ide-ref-foot">' + escapeHtml(e.message || '加载失败') + '</div>';
      toast('加载参考实现失败：' + e.message, 'bad');
    });
  }
  if (solBtn) solBtn.onclick = () => toggleReference();

  const fsBtn = $('#ideFullscreenBtn');
  if (fsBtn) fsBtn.onclick = () => setIdeFullscreen();

  if (scope) {
    $$('[data-ide-folder]', scope).forEach((btn) => {
      btn.onclick = () => {
        const full = btn.dataset.ideFolder;
        const folder = btn.closest('.ide-folder');
        if (!folder) return;
        const collapsed = folder.classList.toggle('collapsed');
        if (collapsed) state.ideCollapsed.add(full);
        else state.ideCollapsed.delete(full);
      };
    });
    $$('[data-ide-scaffold]', scope).forEach((btn) => {
      btn.onclick = () => openCodeModal('content/course/project/' + btn.dataset.ideScaffold, 1);
    });
    $$('[data-ide-step]', scope).forEach((btn) => {
      btn.onclick = () => {
        const sid = btn.dataset.ideStep;
        if (sid === step.id) return;
        const idx = Number(btn.dataset.ideIdx);
        if (!stepUnlocked(idx)) {
          const steps = (state.course && state.course.steps) || [];
          const prev = steps[idx - 1];
          toast('第 ' + (idx + 1) + ' 步还没解锁：先完成' + (prev ? '「' + prev.title + '」' : '上一步'), 'warn');
          return;
        }
        location.hash = '#/learn/' + encodeURIComponent(sid);
      };
    });
    const expToggle = $('#ideExplorerToggle');
    if (expToggle) expToggle.onclick = () => {
      const shell = $('#ideShell');
      if (shell) shell.classList.toggle('sidebar-collapsed');
    };
  }

  state.ideRefresh = refresh;
  refresh();
}

function renderStepView(step, opts) {
  opts = opts || {};
  const root = $('#view');
  const steps = state.course.steps || [];
  const idx = steps.findIndex((s) => s.id === step.id);
  if (!stepUnlocked(idx)) {
    const prev = steps[idx - 1];
    root.innerHTML = `<div class="locked-view">
      <div class="locked-seal">锁</div>
      <h1>这一步还没解锁</h1>
      <p>先完成上一步：<strong>${escapeHtml(prev ? prev.title : '')}</strong>，再来做「${escapeHtml(step.title)}」。</p>
      <p class="hint">只想先看看内容？可以回路线首页点「预览全部步骤」。</p>
      <div class="quest-actions" style="justify-content:center">
        <a class="btn primary" href="#/learn">返回搭建路线</a>
        ${prev ? `<a class="btn ghost" href="#/learn/${encodeURIComponent(prev.id)}">去上一步</a>` : ''}
      </div>
    </div>`;
    return;
  }

  const completed = stepCompleted(step.id);
  const req = stepRequirements(step);
  const sourceById = {};
  for (const s of (state.sources || [])) sourceById[s.id] = s;
  const nextStep = step.next_id ? steps.find((s) => s.id === step.next_id) : null;
  const diagTypes = [step.diagram].concat(step.extra_diagrams || []).filter(Boolean);
  const diagramsHtml = diagTypes.map((t) => (window.LankDiagrams && window.LankDiagrams.has(t))
    ? window.LankDiagrams.render(t) : '').join('');
  const outputsHtml = (step.outputs || []).map((g) => `<li>${escapeHtml(g)}</li>`).join('');
  const readFilesHtml = (step.read_files || []).length ? `<details class="read-files">
      <summary>这一步会用到的骨架文件（只读 · ${step.read_files.length} 个，建议先扫一眼接口）</summary>
      ${step.read_files.map((f) => `<div class="read-file">
        <div class="read-file-head"><code>${escapeHtml(f.path)}</code><span class="hint">骨架提供 · 不需要修改</span></div>
        <pre class="code-ref"><code>${escapeHtml(f.content)}</code></pre>
      </div>`).join('')}
    </details>` : '';

  const quizHtml = step.quiz.length ? `<details class="quiz-fold"${step.is_code ? '' : ' open'}>
      <summary>本步对应的八股题（${step.quiz.length} 道 · 展开可自测，进度与八股题库互通）</summary>
      <div class="hint block-hint">先自己口述答案，再展开核对得分点；「我会了 / 需复习」会同步到八股题库，但不影响本步完成。</div>
      <div class="q-list" id="levelQuizList">${step.quiz.map((q) => quizCard(q, sourceById)).join('')}</div>
    </details>` : '';

  const exInfo = step.exercise;
  const baseName = exInfo ? String(exInfo.target_file || '').split('/').pop() : '';
  const codeHtml = exInfo ? `<section class="level-block" id="levelCodeBlock">
      <div class="block-head"><span class="block-no">03</span><h2>动手补全代码</h2><span class="pill mono">${escapeHtml(exInfo.target_file)}</span></div>
      <div class="hint block-hint">在骨架里补全这个文件（写完删掉占位的 <code>raise NotImplementedError</code>），点「运行测试」验收：系统会把整个 mini-lank 组装到临时目录，导入你写的模块跑隐藏测试（其他模块优先用你已完成步骤的代码，没完成的用参考实现补齐）。</div>
      <div class="md code-prompt">${renderMarkdown(exInfo.prompt)}</div>
      <div class="code-criteria">
        <div class="hint" style="margin-bottom:6px">隐藏测试（全部通过才算完成这一步）：</div>
        <div class="chip-row">${(exInfo.test_names || []).map((n, i) => `<span class="pill">${i + 1}. ${escapeHtml(n)}</span>`).join('')}</div>
      </div>
      ${(exInfo.hints || []).length ? `<details class="code-hints"><summary>提示（${exInfo.hints.length} 条，卡住再看）</summary><ul>${exInfo.hints.map((h) => `<li>${escapeHtml(h)}</li>`).join('')}</ul></details>` : ''}
      <div class="ide" id="ideShell">
        <div class="ide-titlebar">
          <span class="ide-dots"><i></i><i></i><i></i></span>
          <span class="ide-title">mini-lank — ${escapeHtml(exInfo.target_file)}</span>
          <span class="ide-title-right">离线运行 · 隐藏测试</span>
        </div>
        <div class="ide-body">
          <div class="ide-activity">
            <button type="button" class="ide-act active" id="ideExplorerToggle" title="资源管理器（点击展开/折叠）" aria-label="切换资源管理器">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M7 3h7l4 4v10H7z"/><path d="M4 7v12h10"/></svg>
            </button>
            <span class="ide-act" title="搜索（界面演示）">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="10.5" cy="10.5" r="5.5"/><path d="M15 15l4.5 4.5"/></svg>
            </span>
            <span class="ide-act" title="源代码管理（界面演示）">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="7" r="2"/><path d="M6 7v10M9 15c5 0 7-2 7-6"/></svg>
            </span>
            <span class="ide-act" title="运行和调试（界面演示）">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M7 4l11 8-11 8z"/></svg>
            </span>
            <span class="ide-act" title="扩展（界面演示）">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="4" y="4" width="6" height="6"/><rect x="15" y="4" width="6" height="6"/><rect x="4" y="15" width="6" height="6"/><rect x="15" y="15" width="6" height="6"/></svg>
            </span>
          </div>
          <aside class="ide-sidebar" id="ideSidebar" aria-label="资源管理器">
            <div class="ide-side-head"><span>资源管理器</span><span class="ide-side-more">···</span></div>
            <div class="ide-tree" id="ideTree">${ideTreeHtml(step)}</div>
          </aside>
          <div class="ide-main">
            <div class="ide-tabs">
              <div class="ide-tab active"><span class="ide-py">PY</span><span class="ide-tab-name">${escapeHtml(baseName)}</span><span class="ide-dirty" id="codeDirty" title="有未重置的修改">●</span></div>
              <div class="ide-tab-actions">
                <span class="ide-kbd" title="Ctrl/⌘ + Enter 运行测试 · Ctrl/⌘ + / 切换注释 · Ctrl/⌘ + S 保存草稿">Ctrl/⌘ + Enter 运行</span>
                <button type="button" class="ide-action" id="showSolutionBtn" title="在编辑器右侧查看参考实现">参考实现</button>
                <button type="button" class="ide-action" id="resetCodeBtn" title="恢复为初始代码">重置</button>
                <button type="button" class="ide-action" id="ideFullscreenBtn" title="全屏（Esc 退出）"><svg class="ide-fs-ico" viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10"/></svg><span id="ideFullscreenLabel">全屏</span></button>
                <button type="button" class="ide-action primary" id="runCodeBtn" title="运行隐藏测试（Ctrl/⌘ + Enter）"><span class="ide-play"></span><span id="runCodeLabel">运行测试</span></button>
              </div>
            </div>
            <div class="ide-breadcrumb" id="ideBreadcrumb">${ideBreadcrumbHtml(exInfo.target_file)}</div>
            <div class="ide-editor">
              <div class="ide-gutter" aria-hidden="true"><div class="ide-gutter-inner" id="codeGutterInner"></div></div>
              <div class="ide-code">
                <div class="ide-active-line" id="codeActiveLine" aria-hidden="true"></div>
                <pre class="ide-highlight" id="codeHighlight" aria-hidden="true"></pre>
                <textarea id="codeEditor" class="code-editor" spellcheck="false" autocomplete="off" autocapitalize="off" autocorrect="off" wrap="off" aria-label="代码编辑器"></textarea>
              </div>
              <canvas class="ide-minimap" id="codeMinimap" aria-hidden="true" title="代码缩略图：点击跳转"></canvas>
              <div class="ide-ref" id="solutionBox" aria-label="参考实现"></div>
            </div>
            <div class="ide-status">
              <div class="ide-status-left">
                <span class="ide-status-item"><svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="4" cy="3.5" r="1.6"/><circle cx="4" cy="12.5" r="1.6"/><circle cx="12" cy="5" r="1.6"/><path d="M4 5.1v5.8M12 6.6c0 3-3.5 3-7.8 3.2"/></svg>main</span>
                <span class="ide-status-item"><svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="8" cy="8" r="6"/><path d="M5.5 5.5l5 5M10.5 5.5l-5 5"/></svg>0</span>
                <span class="ide-status-item"><svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M8 2.2l6 11.3H2z"/><path d="M8 6.2v3.6M8 11.8v.2"/></svg>0</span>
              </div>
              <div class="ide-status-right">
                <span id="codeCursor">行 1, 列 1</span>
                <span>空格: 4</span>
                <span>UTF-8</span>
                <span>LF</span>
                <span>Python</span>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div id="codeResult" class="code-result"></div>
    </section>` : '';

  const conceptHtml = step.concept ? `<div class="ext-block"><h3>概念卡延伸</h3><a class="chip-link" href="#/concepts/${encodeURIComponent(step.concept.slug)}">${escapeHtml(step.concept.title)} →</a></div>` : '';
  const refsHtml = (step.lank_refs || []).length ? `<div class="ext-block"><h3>对照 lank 源码</h3><div class="chip-row">${step.lank_refs.map((p) => `<button type="button" class="code-chip" data-code-path="${escapeHtml(p)}">${escapeHtml(p)}</button>`).join('')}</div></div>` : '';
  const sourcesHtml = (step.sources || []).length ? `<div class="ext-block"><h3>参考资料</h3><div class="source-list">${step.sources.map((s) => `<a href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.title)}<span>${escapeHtml(s.author || '')}</span></a>`).join('')}</div></div>` : '';

  const fileBadge = step.file
    ? `<span class="pill mono">${escapeHtml(step.file)}</span>`
    : '<span class="pill">收尾步骤</span>';

  root.innerHTML = `
    ${opts.justCompleted ? `<div class="clear-banner">
      <div class="clear-seal">成</div>
      <div class="clear-text">
        <strong>这一步完成！${step.file ? '已把 <code>' + escapeHtml(step.file) + '</code> 写进项目' : 'mini-lank 全部步骤走完'}</strong>
        <span>${nextStep ? '下一步已解锁：' + escapeHtml(nextStep.title) : '全部步骤完成 —— 去首页下载项目 zip，在本地运行 python run.py --demo。'}</span>
      </div>
      ${nextStep ? `<a class="btn primary" href="#/learn/${encodeURIComponent(nextStep.id)}">下一步 →</a>` : '<a class="btn primary" href="#/career">求职指南 →</a>'}
    </div>` : ''}
    <div class="level-head">
      <div class="crumb"><a href="#/learn">← 返回搭建路线</a> · 第 ${step.order} 步 / 共 ${step.total_steps} 步</div>
      <div class="level-chapter">${escapeHtml(step.stage.no)} · ${escapeHtml(step.stage.title)}</div>
      <h1 class="concept-title">${escapeHtml(step.title)}</h1>
      <p class="level-subtitle">${escapeHtml(step.subtitle)}</p>
      <div class="concept-meta">
        <span class="pill ${completed ? 'ok' : 'accent'}">${completed ? '已完成' : '进行中'}</span>
        ${fileBadge}
        ${step.duration ? `<span class="pill">${escapeHtml(step.duration)}</span>` : ''}
        ${step.quiz.length ? `<span class="pill">八股 x${step.quiz.length}</span>` : ''}
        ${step.exercise ? '<span class="pill">代码</span>' : '<span class="pill">阅读收尾</span>'}
        <span class="pill">结构可视化</span>
      </div>
    </div>
    <div class="level-layout">
      <div class="level-main">
        <section class="level-block">
          <div class="block-head"><span class="block-no">01</span><h2>施工说明</h2><span class="hint">先看清这块在框架里的位置和职责，再动手</span></div>
          <div class="step-output">
            <div class="step-output-label">本步产出${step.file_action ? ' · ' + escapeHtml(step.file_action) : ''}</div>
            <ul class="goal-list">${outputsHtml}</ul>
            ${readFilesHtml}
          </div>
          <div class="md">${renderMarkdown(step.lesson_markdown, { skipFirstH1: true, keepFirstQuote: true })}</div>
        </section>
        <section class="level-block" id="diagramBlock">
          <div class="block-head"><span class="block-no">02</span><h2>它在项目里的位置</h2><span class="hint">点击步骤或点「播放流程」看高亮联动</span></div>
          ${diagramsHtml || '<div class="empty">本步暂无结构图</div>'}
        </section>
        ${codeHtml}
        <section class="level-block level-ext">
          <div class="block-head"><span class="block-no">${step.exercise ? '04' : '03'}</span><h2>面试怎么问</h2><span class="hint">先自己口述，再核对要点</span></div>
          <blockquote class="interview-tip"><strong>面试这样答：</strong>${escapeHtml(step.interview_tip || '')}</blockquote>
          ${quizHtml}
          ${conceptHtml}
          ${refsHtml}
          ${sourcesHtml}
          <div class="level-foot-nav">
            ${step.prev_id ? `<a class="btn ghost" href="#/learn/${encodeURIComponent(step.prev_id)}">← 上一步</a>` : '<span></span>'}
            ${step.next_id && completed ? `<a class="btn primary" href="#/learn/${encodeURIComponent(step.next_id)}">下一步 →</a>` : ''}
          </div>
        </section>
      </div>
      <aside class="level-aside">
        <div class="req-card">
          <div class="req-head"><span class="req-kicker">本步目标</span><span class="pill ${completed ? 'ok' : ''}">${completed ? '已完成' : '进行中'}</span></div>
          <div class="req-title">${escapeHtml(step.title)}</div>
          <ul class="req-list">
            ${step.file
              ? `<li class="done"><span class="req-dot"></span><span>目标文件 <code>${escapeHtml(step.file)}</code></span></li>`
              : '<li class="done"><span class="req-dot"></span><span>读完收尾与面试串讲</span></li>'}
            ${step.exercise ? `<li class="${req.codeDone ? 'done' : ''}" id="reqCode"><span class="req-dot"></span><span>隐藏测试 <b id="reqCodeState">${req.codeDone ? '全部通过' : '待通过'}</b></span></li>` : ''}
            <li class="done"><span class="req-dot"></span><span>读完施工说明 + 看懂位置图</span></li>
          </ul>
          <button type="button" class="btn primary req-complete-btn" id="completeLevelBtn" ${(!req.satisfied || completed) ? 'disabled' : ''}>${completed ? '已完成这一步' : '完成这一步'}</button>
          <div class="hint" id="reqHint">${completed ? '下一步已解锁，可以继续。' : (req.satisfied
            ? (step.exercise ? '测试全部通过，点击完成这一步。' : '读完后点击完成这一步。')
            : (step.exercise ? '补全代码并让隐藏测试全部通过后即可完成。' : '读完本步内容后即可完成。'))}</div>
          ${completed && nextStep ? `<a class="btn ghost req-next" href="#/learn/${encodeURIComponent(nextStep.id)}">下一步：${escapeHtml(nextStep.title)} →</a>` : ''}
          <div class="req-nav">
            ${step.prev_id ? `<a href="#/learn/${encodeURIComponent(step.prev_id)}">← 上一步</a>` : '<span></span>'}
            <a href="#/learn">返回路线图</a>
          </div>
        </div>
      </aside>
    </div>
  `;
  afterStepRender(step);
}

function afterStepRender(step) {
  const root = $('#view');
  initDiagrams(root);
  updateStepRequirementsUI(step);

  const qlist = $('#levelQuizList');
  if (qlist) {
    qlist.onclick = (e) => {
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
      if (markBtn) {
        markQuizQuestion(markBtn.dataset.quizMark, markBtn.dataset.mark, {
          card: markBtn.closest('.q-card'),
        });
      }
    };
  }

  const editor = $('#codeEditor');
  if (editor && step.exercise) {
    bindIdeEditor(step, editor);
    if (state.codeRun && state.codeRun.result) renderCodeResult(state.codeRun.result);
  }

  const completeBtn = $('#completeLevelBtn');
  if (completeBtn) {
    completeBtn.onclick = () => {
      const req = stepRequirements(step);
      if (!req.satisfied) {
        toast(step.exercise ? '先让隐藏测试全部通过，再完成这一步' : '先读完本步内容', 'warn');
        return;
      }
      if (stepCompleted(step.id)) return;
      state.courseProgress.steps[step.id] = { completed: true, at: Date.now() };
      saveCourseProgress();
      toast('已完成这一步，下一步已解锁', 'ok');
      renderStepView(step, { justCompleted: true });
      window.scrollTo({ top: 0, behavior: 'smooth' });
    };
  }
}

function updateStepRequirementsUI(step) {
  const req = stepRequirements(step);
  const completed = stepCompleted(step.id);
  const cState = $('#reqCodeState');
  if (cState) cState.textContent = req.codeDone ? '全部通过' : '待通过';
  const cLi = $('#reqCode');
  if (cLi) cLi.classList.toggle('done', req.codeDone);
  const btn = $('#completeLevelBtn');
  if (btn && !completed) btn.disabled = !req.satisfied;
  const hint = $('#reqHint');
  if (hint && !completed) {
    hint.textContent = req.satisfied
      ? (step.exercise ? '测试全部通过，点击完成这一步。' : '读完后点击完成这一步。')
      : (step.exercise ? '补全代码并让隐藏测试全部通过后即可完成。' : '读完本步内容后即可完成。');
  }
}

async function runStepExercise() {
  const step = state.step;
  const ex = step && step.exercise;
  const editor = $('#codeEditor');
  if (!ex || !editor) return;
  const code = editor.value;
  state.codeDrafts[ex.id] = code;
  saveCodeDrafts();
  const btn = $('#runCodeBtn');
  const runLabel = $('#runCodeLabel');
  if (btn) btn.disabled = true;
  if (runLabel) runLabel.textContent = '运行中…';
  const box = $('#codeResult');
  if (box) box.innerHTML = '<div class="code-running">正在组装项目并运行隐藏测试…</div>';
  state.codeRun = { running: true, result: null };
  try {
    const files = collectUserFiles();
    delete files[ex.target_file];
    const result = await api('/api/code/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ exercise_id: ex.id, code, files }),
    });
    state.codeRun = { running: false, result };
    if (result.passed) {
      state.courseProgress.code[ex.id] = true;
      saveCourseProgress();
      toast('隐藏测试全部通过！', 'ok');
    }
    if (state.step && state.step.id === step.id) {
      renderCodeResult(result);
      updateStepRequirementsUI(step);
      if (state.ideRefresh) setTimeout(state.ideRefresh, 40);
    }
  } catch (e) {
    const result = { passed: false, error: e.message, results: [], expected_tests: 0 };
    state.codeRun = { running: false, result };
    if (state.step && state.step.id === step.id) {
      renderCodeResult(result);
      updateStepRequirementsUI(step);
      if (state.ideRefresh) setTimeout(state.ideRefresh, 40);
    }
  } finally {
    const liveBtn = $('#runCodeBtn');
    const liveLabel = $('#runCodeLabel');
    if (liveBtn) liveBtn.disabled = false;
    if (liveLabel) liveLabel.textContent = '运行测试';
  }
}

function renderCodeResult(result) {
  const box = $('#codeResult');
  if (!box) return;
  if (!result) { box.innerHTML = ''; return; }
  let html = '';
  if (result.error) html += '<div class="code-error">' + escapeHtml(result.error) + '</div>';
  if (result.results && result.results.length) {
    html += '<div class="test-list">' + result.results.map((r) => `<div class="test-row ${r.ok ? 'ok' : 'fail'}">
      <span class="test-mark">${r.ok ? '通过' : '未过'}</span>
      <span class="test-name">${escapeHtml(r.name)}</span>
      ${r.detail ? `<span class="test-detail">${escapeHtml(r.detail)}</span>` : ''}
      ${(!r.ok && r.hint) ? `<span class="test-hint"><b>怎么改</b>${escapeHtml(r.hint)}</span>` : ''}
    </div>`).join('') + '</div>';
  }
  if (result.passed) {
    html += `<div class="code-pass">隐藏测试全部通过（${result.results.length}/${result.expected_tests}）· 现在可以点右侧「完成这一步」</div>`;
  } else if (!result.error) {
    html += '<div class="hint" style="margin-top:8px">还有测试未通过，修改代码后再运行；卡住可以展开上面的「提示」。</div>';
  }
  if (result.stdout && !result.passed) {
    html += `<details class="code-output"><summary>程序输出</summary><pre>${escapeHtml(result.stdout)}</pre></details>`;
  }
  if (result.stderr && !result.passed) {
    html += `<details class="code-output"><summary>错误输出</summary><pre>${escapeHtml(result.stderr)}</pre></details>`;
  }
  if (result.duration_ms != null) {
    html += `<div class="hint" style="margin-top:6px">运行耗时 ${Number(result.duration_ms)}ms</div>`;
  }
  box.innerHTML = html;
}

/* ---------- 结构可视化通用交互 ---------- */

function initDiagrams(scope) {
  if (state.diagramTimer) {
    clearInterval(state.diagramTimer);
    state.diagramTimer = null;
  }
  const diagrams = $$('.diagram', scope);
  function stopAllPlay() {
    if (state.diagramTimer) {
      clearInterval(state.diagramTimer);
      state.diagramTimer = null;
    }
    diagrams.forEach((dg) => {
      dg.dataset.playing = '0';
      const b = $('[data-dg-play]', dg);
      if (b) b.textContent = '播放流程';
    });
  }
  diagrams.forEach((dg) => {
    const nodes = $$('[data-step]', dg.querySelector('.diagram-canvas') || dg);
    const stepBtns = $$('.dg-step-btn', dg);
    const caption = $('.dg-caption', dg);
    const playBtn = $('[data-dg-play]', dg);
    function activate(rawIndex) {
      const step = String(rawIndex);
      nodes.forEach((n) => n.classList.toggle('active', n.getAttribute('data-step') === step));
      stepBtns.forEach((b) => b.classList.toggle('active', b.dataset.dstep === step));
      const btn = stepBtns.find((b) => b.dataset.dstep === step);
      if (caption && btn) {
        caption.innerHTML = '<strong>' + escapeHtml(btn.dataset.label || '') + '</strong><span>' + escapeHtml(btn.dataset.desc || '') + '</span>';
      }
    }
    stepBtns.forEach((b) => {
      b.onclick = () => {
        stopAllPlay();
        activate(b.dataset.dstep);
      };
    });
    if (playBtn && stepBtns.length) {
      playBtn.onclick = () => {
        if (dg.dataset.playing === '1') {
          stopAllPlay();
          return;
        }
        stopAllPlay();
        dg.dataset.playing = '1';
        playBtn.textContent = '暂停';
        let i = 0;
        activate(0);
        state.diagramTimer = setInterval(() => {
          i = (i + 1) % stepBtns.length;
          activate(i);
        }, 1400);
      };
    }
    activate(stepBtns.length ? stepBtns[0].dataset.dstep : '0');
  });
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
  const conceptTitle = q.conceptTitle || (state.quiz && state.quiz.concepts && state.quiz.concepts[q.concept]) || q.concept;
  const refs = (q.code_refs || []).map((p) => `<button class="code-chip" data-code-path="${escapeHtml(p)}">${escapeHtml(p)}</button>`).join('');
  const sources = (q.source_ids || []).map((sid) => quizSourceChip(sid, sourceById)).join('');
  const statusPill = status === 'known' ? '<span class="pill ok" data-qstatus="1">已掌握</span>' : (status === 'review' ? '<span class="pill warn" data-qstatus="1">需复习</span>' : '');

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

function updateQuizCardMark(card, qid) {
  if (!card) return;
  const st = state.quizProgress[qid];
  card.classList.toggle('mark-known', st === 'known');
  card.classList.toggle('mark-review', st === 'review');
  const meta = card.querySelector('.q-meta');
  if (!meta) return;
  $$('[data-qstatus]', meta).forEach((p) => p.remove());
  if (st === 'known') meta.insertAdjacentHTML('beforeend', '<span class="pill ok" data-qstatus="1">已掌握</span>');
  if (st === 'review') meta.insertAdjacentHTML('beforeend', '<span class="pill warn" data-qstatus="1">需复习</span>');
}

function markQuizQuestion(qid, mark, opts) {
  opts = opts || {};
  const cur = state.quizProgress[qid];
  if (cur === mark) delete state.quizProgress[qid];
  else state.quizProgress[qid] = mark;
  saveQuizProgress();
  const card = opts.card || $$('.q-card').find((c) => c.dataset.qid === qid);
  updateQuizCardMark(card, qid);
  const quizList = $('#quizList');
  if (quizList) {
    updateQuizStats(allQuestions());
    if (state.quizStatusFilter !== 'all') renderQuizList();
  }
  if (opts.onChange) opts.onChange();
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
  if (e.key !== 'Escape') return;
  if (state.codeModal) { closeCodeModal(); return; }
  if (document.querySelector('.ide.ide-fullscreen')) setIdeFullscreen(false);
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
  try { history.replaceState(null, '', '#/learn'); } catch (_e) { /* ignore */ }
}
navigate();
