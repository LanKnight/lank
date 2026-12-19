/* diagrams.js - 课程结构可视化（16 个图）
 * 纯原生 JS + SVG/HTML，无依赖。每个图输出统一结构：
 *   .diagram[data-diagram] > .diagram-canvas（[data-step] 节点）+ .diagram-controls + .dg-caption
 * 交互（点击步骤 / 播放流程）由 app.js 的 initDiagrams() 统一绑定。
 */
(function () {
  'use strict';

  var ARROW_DEFS = '<defs>' +
    '<marker id="dgArrow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">' +
    '<path d="M0,0 L10,5 L0,10 z" fill="#8a8175"></path></marker></defs>';

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch];
    });
  }

  function svg(w, h, body) {
    return '<svg class="dg-svg" viewBox="0 0 ' + w + ' ' + h + '" role="img" xmlns="http://www.w3.org/2000/svg">' +
      ARROW_DEFS + body + '</svg>';
  }

  /* 节点：data-step 用于高亮联动 */
  function box(x, y, w, h, label, sub, step, cls) {
    var gCls = 'dg-group' + (cls ? ' ' + cls : '');
    var attr = (step === undefined || step === null) ? '' : ' data-step="' + step + '"';
    var labelY = sub ? y + h / 2 - 2 : y + h / 2 + 4.5;
    return '<g class="' + gCls + '"' + attr + '>' +
      '<rect class="dg-node" x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="2"></rect>' +
      '<text class="dg-label" x="' + (x + w / 2) + '" y="' + labelY + '" text-anchor="middle">' + esc(label) + '</text>' +
      (sub ? '<text class="dg-sub" x="' + (x + w / 2) + '" y="' + (y + h / 2 + 14) + '" text-anchor="middle">' + esc(sub) + '</text>' : '') +
      '</g>';
  }

  function edge(d, step, cls) {
    var attr = (step === undefined || step === null) ? '' : ' data-step="' + step + '"';
    return '<path class="dg-edge' + (cls ? ' ' + cls : '') + '"' + attr + ' d="' + d + '" marker-end="url(#dgArrow)"></path>';
  }

  function hArrow(x1, y, x2, step, cls) {
    return edge('M' + x1 + ',' + y + ' L' + x2 + ',' + y, step, cls);
  }

  function vArrow(x, y1, y2, step, cls) {
    return edge('M' + x + ',' + y1 + ' L' + x + ',' + y2, step, cls);
  }

  function note(x, y, text, step, anchor) {
    var attr = (step === undefined || step === null) ? '' : ' data-step="' + step + '"';
    return '<text class="dg-note" x="' + x + '" y="' + y + '"' + attr +
      ' text-anchor="' + (anchor || 'start') + '">' + esc(text) + '</text>';
  }

  function shell(type, canvas, steps, canvasExtra) {
    var list = steps.map(function (s, i) {
      return '<button type="button" class="dg-step-btn' + (i === 0 ? ' active' : '') +
        '" data-dstep="' + i + '" data-label="' + esc(s.label) + '" data-desc="' + esc(s.desc) + '">' +
        (i + 1) + '. ' + esc(s.label) + '</button>';
    }).join('');
    return '<div class="diagram" data-diagram="' + esc(type) + '">' +
      '<div class="diagram-canvas' + (canvasExtra ? ' ' + canvasExtra : '') + '">' + canvas + '</div>' +
      '<div class="diagram-controls">' +
        '<button type="button" class="btn small dg-play-btn" data-dg-play>播放流程</button>' +
        '<div class="dg-step-list">' + list + '</div>' +
      '</div>' +
      '<div class="dg-caption" data-dg-caption><strong>' + esc(steps[0].label) + '</strong><span>' + esc(steps[0].desc) + '</span></div>' +
      '</div>';
  }

  /* ---------- 1. Workflow vs Agent ---------- */
  function workflowVsAgent() {
    var steps = [
      { label: 'Workflow：流程写死', desc: '输入 → 固定步骤 A → 步骤 B → 输出。可预测、便宜、好测，适合步骤稳定的任务。' },
      { label: 'Agent：模型决定下一步', desc: '模型根据上下文决定调用工具还是回答；观察回填后进入下一轮，灵活但更贵、更慢。' },
      { label: '判断标准', desc: '问一句：谁决定下一步？能用固定流程或规则解决的任务，就不要 Agent 化。' }
    ];
    var canvas = svg(900, 318, '' +
      '<rect class="dg-panel" x="16" y="14" width="420" height="224" rx="2"></rect>' +
      '<text class="dg-kicker" x="34" y="42">WORKFLOW · 固定流程</text>' +
      box(34, 120, 76, 46, '输入', '', 0) +
      box(140, 120, 76, 46, '步骤 A', '确定性', 0) +
      box(246, 120, 76, 46, '步骤 B', '确定性', 0) +
      box(352, 120, 68, 46, '输出', '', 0) +
      hArrow(110, 143, 138, 0) + hArrow(216, 143, 244, 0) + hArrow(322, 143, 350, 0) +
      note(34, 206, '代码控制流程 · 无循环决策', 0) +
      '<rect class="dg-panel" x="464" y="14" width="420" height="224" rx="2"></rect>' +
      '<text class="dg-kicker" x="482" y="42">AGENT · 动态决策</text>' +
      box(560, 60, 170, 52, '模型（Think）', '看上下文决定下一步', 1) +
      box(560, 158, 170, 52, '工具 / 环境（Act）', '执行并返回观察', 1) +
      box(748, 60, 116, 52, '最终回答', '或终止条件', 1) +
      edge('M645,112 L645,156', 1) +
      edge('M560,184 C498,184 498,196 498,168 C498,118 518,86 558,86', 1) +
      edge('M730,86 L746,86', 1) +
      note(724, 188, '观察回填', 1) +
      box(34, 252, 846, 48, '判断标准：谁决定下一步？固定流程能解决 → Workflow；开放、多步、需按观察调整 → Agent', '', 2)
    );
    return shell('workflow-vs-agent', canvas, steps);
  }

  /* ---------- 2. ReAct loop ---------- */
  function reactLoop() {
    var steps = [
      { label: '思考 Think', desc: '模型读取当前上下文，决定直接给出最终回答，还是发起一次工具调用。' },
      { label: '行动 Act', desc: '程序解析 tool_calls、校验审批后执行工具；模型不直接碰外部系统。' },
      { label: '观察 Observe', desc: '把工具结果写回上下文进入下一轮——这是 ReAct 的关键回填，没有它只是单次调用。' },
      { label: '循环必须会停', desc: '终止条件：final 回答、最大轮数/步数、任务预算、无进展早停、等待人工确认。' }
    ];
    var canvas = svg(900, 356, '' +
      box(330, 42, 240, 58, '模型（Think）', '读上下文 → 决定下一步', 0) +
      box(630, 152, 200, 54, '工具 / 环境（Act）', '执行动作 → 返回结果', 1) +
      box(330, 264, 240, 54, '观察（Observe）', 'tool 结果写回上下文', 2) +
      box(36, 152, 200, 54, '最终回答 / 终止', '不再调用工具即结束', 3) +
      edge('M570,62 C620,62 672,98 706,150', 1) +
      note(628, 102, 'tool_calls', 1) +
      edge('M668,206 C634,248 604,291 572,291', 2) +
      edge('M450,262 L450,102', 2) +
      note(458, 190, '观察回填', 2) +
      edge('M328,80 L286,80 L286,179 L238,179', 3) +
      note(286, 306, '终止：final / max_steps / 预算 / 无进展', 3)
    );
    return shell('react-loop', canvas, steps);
  }

  /* ---------- 3. PLAN → ACT → REVIEW 状态机 ---------- */
  function stateMachine() {
    var steps = [
      { label: '分类与分支', desc: '简单问答直接回答，不进入框架；复杂任务才走规划，避免为小事付费。' },
      { label: 'PLAN：验收标准前置', desc: '拆成步骤并写清每步 acceptance 与整体 review_criteria；执行前展示给用户确认（HITL）。' },
      { label: 'ACT：逐步执行', desc: '每步只带目标 + 当前步骤 + 上一步摘要的紧凑上下文；步骤失败进入审核或补步。' },
      { label: 'REVIEW：对照标准审核', desc: '达标 → 交付；不达标 → 给出 issues 与 new_steps 追加步骤再跑；无进展/超过轮数则早停。' },
      { label: '中止：保留已完成', desc: '预算超限、超时或用户取消：保留已完成步骤摘要，未完成步骤挂起，可 checkpoint 后恢复。' }
    ];
    var canvas = svg(900, 348, '' +
      box(18, 54, 108, 52, '分类', '简单 vs 复杂', 0) +
      box(18, 142, 108, 46, '直接回答', '', 0) +
      box(168, 54, 136, 52, 'PLAN', '步骤 + 验收标准', 1) +
      box(346, 54, 146, 52, 'ACT', '逐步 · 紧凑上下文', 2) +
      box(534, 54, 142, 52, 'REVIEW', '对照验收标准', 3) +
      box(718, 54, 160, 52, '交付 DONE', '总结 + 终审', 3) +
      box(534, 196, 160, 48, '中止 ABORT', '保留已完成步骤', 4, 'dg-warn') +
      hArrow(126, 80, 166, 0) +
      vArrow(72, 106, 140, 0) +
      hArrow(304, 80, 344, 1) +
      hArrow(492, 80, 532, 2) +
      hArrow(676, 80, 716, 3) +
      note(168, 40, '执行前确认 / HITL', 1) +
      edge('M600,106 C600,142 440,146 420,108', 3, 'dg-dashed') +
      note(452, 142, '未达标补 new_steps', 3) +
      vArrow(606, 106, 194, 4) +
      note(712, 224, '预算 / 超时 / 取消', 4)
    );
    return shell('state-machine', canvas, steps);
  }

  /* ---------- 4. 工具调用循环与护栏 ---------- */
  function toolLoop() {
    var steps = [
      { label: '模型提出工具调用', desc: '模型只输出 tool_calls：工具名 + JSON 参数，不直接执行任何操作。' },
      { label: '解析与参数校验', desc: '解析 JSON 参数，做必填/类型/多余字段校验；不合法就把错误回填让模型修正。' },
      { label: '确认门与安全护栏', desc: '需确认的操作 fail-closed（无回调=拒绝）；沙箱、白名单、超时、幂等元数据都在这一层。' },
      { label: '执行工具', desc: '调用注册函数或 MCP 工具；结果截断，并把外部内容按不可信数据标记后再回填。' },
      { label: '观察回填再请求', desc: 'tool 消息必须带 tool_call_id、排在 assistant(tool_calls) 之后，然后发起下一轮请求。' }
    ];
    var canvas = svg(900, 366, '' +
      box(16, 116, 148, 58, '模型', '决定调用工具或回答', 0) +
      box(200, 116, 148, 58, '解析 tool_calls', 'JSON 参数 / 校验', 1) +
      box(384, 116, 196, 58, '确认门 / 沙箱 / 元数据', 'fail-closed · timeout', 2) +
      box(622, 116, 200, 58, '执行工具', '注册函数 / MCP / 外部', 3) +
      box(384, 258, 196, 54, 'tool 结果回填', '带 tool_call_id · 截断', 4) +
      hArrow(164, 145, 198, 0) +
      hArrow(348, 145, 382, 1) +
      hArrow(580, 145, 620, 2) +
      edge('M722,174 L722,285 L582,285', 4) +
      edge('M384,285 L90,285 L90,176', 4) +
      note(370, 212, '拒绝 / 校验失败 → 结构化 code / hint 回填', 2) +
      note(638, 238, '超时 / 重试 / 幂等结果缓存', 3)
    );
    return shell('tool-loop', canvas, steps);
  }

  /* ---------- 5. 上下文与裁剪（HTML 条形图） ---------- */
  function contextBudget() {
    var steps = [
      { label: '上下文五件套', desc: 'System 提示词、工具 schema、对话历史、记忆注入、工具结果——工具结果通常是最大变量。' },
      { label: '优化前：固定开销是大头', desc: '早期 23 个工具全量下发：schema + 工具描述每次请求固定附带约 7,344 字符，还没开始干活就先付费。' },
      { label: '按阶段裁剪工具 schema', desc: 'PLAN 只给 submit_plan/ask_user → 665 字符；REVIEW 只给 submit_review → 395；ACT 排除计划控制工具 → 约 5,254。' },
      { label: '终结型工具与历史裁剪', desc: 'submit_plan/step_done/submit_review 成功后直接收尾，每步少一次 API 往返；规划历史按字符预算（8000）只留最近消息。' },
      { label: '截断与预算护栏', desc: '工具输出超限截断；单步累计上下文字符超限提前结束；记忆注入 Top-K + 总字符封顶。' }
    ];
    var canvas = '<div class="dg-html dg-budget">' +
      '<div class="dg-budget-row" data-step="0">' +
        '<div class="dg-budget-title">一次请求里到底装了什么</div>' +
        '<div class="dg-stack">' +
          '<span class="st-system">System 提示词</span>' +
          '<span class="st-tools">工具 schema</span>' +
          '<span class="st-history">对话历史</span>' +
          '<span class="st-memory">记忆注入</span>' +
          '<span class="st-results">工具结果</span>' +
        '</div>' +
      '</div>' +
      '<div class="dg-budget-row" data-step="1">' +
        '<div class="dg-budget-title">优化前 · 全量工具每次请求</div>' +
        '<div class="dg-bar"><span class="dg-bar-fill" style="width:100%">约 7,344 字符 / 每次请求（schema 6,183 + 描述 1,161）</span></div>' +
      '</div>' +
      '<div class="dg-budget-row" data-step="2">' +
        '<div class="dg-budget-title">优化后 · 按阶段裁剪工具集</div>' +
        '<div class="dg-mini-bars">' +
          '<div class="dg-mini"><span class="dg-mini-label">PLAN</span><div class="dg-bar"><span class="dg-bar-fill" style="width:9%"></span></div><b>665</b></div>' +
          '<div class="dg-mini"><span class="dg-mini-label">REVIEW</span><div class="dg-bar"><span class="dg-bar-fill" style="width:5.4%"></span></div><b>395</b></div>' +
          '<div class="dg-mini"><span class="dg-mini-label">ACT</span><div class="dg-bar"><span class="dg-bar-fill" style="width:71.5%"></span></div><b>约 5,254</b></div>' +
        '</div>' +
      '</div>' +
      '<div class="dg-budget-row" data-step="3">' +
        '<div class="dg-budget-title">再加一刀 · 终结型工具 + 历史裁剪</div>' +
        '<div class="dg-two">' +
          '<div class="dg-mini-card"><b>终结型工具提前收尾</b><span>submit_plan / step_done / submit_review 成功后不再多请求一轮收尾</span></div>' +
          '<div class="dg-mini-card"><b>历史字符预算</b><span>规划阶段只携带最近且不超预算的历史（默认 8000 字符）</span></div>' +
        '</div>' +
      '</div>' +
      '<div class="dg-budget-row" data-step="4">' +
        '<div class="dg-budget-title">最后上保险 · 截断 + 单步预算</div>' +
        '<div class="dg-two">' +
          '<div class="dg-mini-card"><b>工具输出截断</b><span>超长结果只留头尾关键部分（tool_output_limit）</span></div>' +
          '<div class="dg-mini-card"><b>单步上下文护栏</b><span>累计字符超 max_step_context_chars → 提前结束并提示简化</span></div>' +
        '</div>' +
      '</div>' +
      '</div>';
    return shell('context-budget', canvas, steps, 'dg-canvas-html');
  }

  /* ---------- 6. 四层记忆 ---------- */
  function memoryLayers() {
    var steps = [
      { label: '工作记忆', desc: '当前任务内的状态：计划、步骤、最近观察——就在上下文窗口里，任务结束即清空。' },
      { label: '情景 + 语义记忆', desc: '情景：会话摘要（滚动压缩历史）；语义：长期事实、用户画像与偏好。' },
      { label: '程序性记忆', desc: '任务成功交付后自动沉淀的可复用流程，规划阶段按相关性注入参考套路。' },
      { label: '加权检索与可解释', desc: 'score = 0.4×相关性 + 0.3×新鲜度 + 0.3×重要性；关键词精确可解释，向量补语义，混合更稳；每个分数都能解释。' },
      { label: '注入上限', desc: 'Top-K + memory_max_inject_chars 总字符封顶；重要偏好用显式事实提高权重，不能只靠向量。' }
    ];
    var canvas = svg(900, 386, '' +
      box(20, 38, 318, 54, '工作记忆', '任务状态 / 计划 / 当前上下文', 0) +
      box(20, 104, 318, 54, '情景记忆', '历史会话摘要（滚动压缩）', 1) +
      box(20, 170, 318, 54, '语义记忆', '长期事实 / 画像 / 偏好', 1) +
      box(20, 236, 318, 54, '程序性记忆', '成功任务沉淀的可复用流程', 2) +
      box(400, 46, 478, 86, '加权检索：score = 0.4×rel + 0.3×fresh + 0.3×imp', '关键词覆盖 · 向量语义 · 混合检索 · explain 可解释', 3) +
      box(400, 164, 478, 76, '注入上限：Top-K + 总字符封顶', 'memory_max_inject_chars · 不把记忆全灌进窗口', 4) +
      box(400, 272, 478, 62, '显式偏好权重更高，不能只靠向量召回', '精确、稳定、可审计；事实 / 摘要 / 流程分分区注入', 3) +
      edge('M340,65 L398,84', 3) +
      edge('M340,131 L398,120', 3) +
      vArrow(178, 292, 306, 2, 'dg-dashed') +
      note(24, 322, '写入 · 检索 · 更新 · 遗忘：四件事都要有策略', 2)
    );
    return shell('memory-layers', canvas, steps);
  }

  /* ---------- 7. RAG 流水线 ---------- */
  function ragPipeline() {
    var steps = [
      { label: '离线入库', desc: '加载 → 解析清洗 → 切块 → 建立索引并保存文本与元数据（doc_id / title / source / chunk_index）。' },
      { label: '切块与 overlap', desc: '块太大噪声多、太小丢上下文；相邻块重叠 overlap 降低关键句被切断的概率，但会增加索引体积。' },
      { label: '在线检索', desc: '查询 → 关键词（英文词 + 中文 2-gram）/ 向量 / 混合；可选 Rerank 精排，向量不可用时降级关键词。' },
      { label: '带引用生成', desc: '片段编号并保留来源，让模型引用 [1]《标题》；证据不足要拒答，检索内容按不可信外部数据处理。' },
      { label: '分开评估', desc: '检索侧 Hit@k / Recall@k / MRR / NDCG@k 与拒答准确率；生成侧忠实度 / 引用准确率（LLM-as-judge 或人工）。' }
    ];
    var canvas = svg(900, 400, '' +
      '<text class="dg-kicker" x="16" y="46">离线入库</text>' +
      box(104, 24, 150, 52, '文档 / 清洗', '过滤文本与二进制', 0) +
      box(282, 24, 150, 52, '切块', '滑窗 + overlap', 1) +
      box(470, 24, 190, 52, '索引 + 元数据', 'doc_id / title / source', 0) +
      hArrow(254, 50, 280, 0) +
      hArrow(432, 50, 468, 1) +
      note(282, 94, '块大小权衡 · overlap 降低边界切断', 1) +
      '<text class="dg-kicker" x="16" y="164">在线检索</text>' +
      box(104, 142, 120, 56, '查询', '关键词 / 问题', 2) +
      box(252, 142, 190, 56, '检索', '关键词 / 向量 / 混合', 2) +
      box(470, 142, 170, 56, '拼装上下文', '片段编号 + 来源', 3) +
      box(668, 142, 190, 56, '生成 / 拒答', '按 [1] 引用 · 证据不足拒答', 3) +
      hArrow(224, 170, 250, 2) +
      hArrow(442, 170, 468, 2) +
      hArrow(640, 170, 666, 3) +
      edge('M565,76 L565,112 L342,112 L342,140', 2, 'dg-dashed') +
      box(20, 278, 860, 92, '分开评估：检索侧 Hit@k / Recall@k / MRR / NDCG@k（+ 关键词覆盖 / 拒答准确率）', '生成侧 faithfulness / 引用准确率（LLM-as-judge 或人工）——只看最终回答无法定位问题', 4)
    );
    return shell('rag-pipeline', canvas, steps);
  }

  /* ---------- 8. 预算中止与断点恢复 ---------- */
  function budgetRecovery() {
    var steps = [
      { label: '拦截点与正常执行', desc: '每次 API 请求发起前、每步开始前、阶段边界都检查预算（token 增量 + 墙钟时间）。' },
      { label: '中止不是清空', desc: '超限时保留已完成步骤的汇总，标未完成步骤，写 run_aborted 事件，返回失败原因。' },
      { label: 'checkpoint 存档', desc: '运行时把计划快照、步骤状态、review_rounds_used、工作目录写入 state.json；中止时状态为 paused。' },
      { label: 'resume 续跑', desc: '新 run 接续旧 run：跳过规划和计划确认、in_progress 重置为 pending、只跑剩余步骤；旧 run 标记已接续。' }
    ];
    var canvas = svg(900, 380, '' +
      note(120, 22, '拦截点：每次请求前 / 每步前 / 阶段边界', 0) +
      box(116, 36, 118, 48, '步骤 1', 'done', 0) +
      box(252, 36, 118, 48, '步骤 2', 'done', 0) +
      box(388, 36, 126, 48, '步骤 3', '预算超限', 1, 'dg-warn') +
      box(540, 36, 204, 48, '保留已完成步骤', '写 run_aborted · 未完成挂起', 1) +
      hArrow(234, 60, 250, 0) +
      hArrow(370, 60, 386, 0) +
      hArrow(514, 60, 538, 1) +
      note(116, 108, '步骤 4 尚未开始 · 状态汇总随中止说明返回', 1) +
      edge('M642,84 L642,150 L608,162', 2) +
      box(300, 150, 310, 56, 'checkpoint 状态存档', 'state.json · status=paused / steps / rounds', 2) +
      box(50, 252, 250, 52, '新 run（跳过规划/确认）', '只接续，不重跑规划', 3) +
      box(360, 252, 170, 52, '只跑剩余步骤', '3 → 4（in_progress→pending）', 3) +
      box(590, 252, 160, 52, '审核 → 交付', '沿用 review 轮次', 3) +
      edge('M455,206 L455,228 L175,228 L175,250', 3) +
      hArrow(300, 278, 358, 3) +
      hArrow(530, 278, 588, 3) +
      note(540, 334, '旧 run 标记 resumed → 新 run id', 3) +
      note(50, 334, 'lank resume <run_id> [--cwd DIR]', 3)
    );
    return shell('budget-recovery', canvas, steps);
  }

  /* ---------- 9. 安全防线 ---------- */
  function securityLayers() {
    var steps = [
      { label: '外部内容不可信', desc: '间接注入藏在网页/文档/工具返回里：包裹不可信标记、转义伪造闭合标签，并在系统提示词声明只是数据。' },
      { label: '确认门 fail-closed', desc: '需要审批的操作，无回调、回调异常或用户拒绝 → 一律不执行；拒绝写 tool_denied 审计。' },
      { label: '工作区路径沙箱', desc: 'realpath 展开 ~、消解 .. 与符号链接，再用 commonpath 判断是否仍在工作区内（防前缀陷阱）。' },
      { label: '命令执行护栏', desc: '危险命令黑名单 + 超时 + 输出截断；白名单额外校验剩余参数不含 shell 元字符。' },
      { label: '兜底与诚实边界', desc: '最小权限、任务预算、审批与拒绝写 trace 审计；shell 命令本身没有 OS 级隔离，生产要靠容器/低权限用户。' }
    ];
    var rows = [
      { y: 28, threat: '用户输入 / 网页 / 文档', defense: '不可信内容标记 + 提示词声明', sub: '包裹标记 · 转义伪造闭合标签 · 只当数据', step: 0 },
      { y: 102, threat: '模型输出的 tool_calls', defense: '确认门 fail-closed', sub: '无回调 / 异常 / 拒绝 → 绝不执行', step: 1 },
      { y: 176, threat: '文件工具访问路径', defense: '工作区沙箱', sub: 'realpath 规范化 + commonpath 判边界', step: 2 },
      { y: 250, threat: '命令执行', defense: '黑名单 + 白名单元字符 + 超时', sub: '剩余参数不得含 ; | & > < $ 等', step: 3 }
    ];
    var body = rows.map(function (r) {
      return box(20, r.y, 232, 54, r.threat, '', r.step) +
        hArrow(252, r.y + 27, 344, r.step) +
        box(346, r.y, 534, 54, r.defense, r.sub, r.step);
    }).join('');
    body += box(20, 326, 860, 62, '兜底：最小权限 · 任务预算 · 审计 trace（approval / tool_denied / sandbox_denied）',
      '诚实边界：shell 命令没有 OS 级沙箱，生产环境靠容器 / 低权限用户 / 隔离网络', 4);
    return shell('security-layers', svg(900, 404, body), steps);
  }

  /* ---------- 10. API 工程韧性 ---------- */
  function apiResilience() {
    var steps = [
      { label: '正常链路', desc: '请求 → 限流/配额 → 熔断器 → 模型调用 → 响应；每一步拦截都写 trace（api_blocked / model_fallback）。' },
      { label: '限流与日配额', desc: '本地滑动窗口限制 RPM（api_rate_limit_rpm）；按 stats 当日 token 做配额（api_daily_token_quota），超限 fast-fail。' },
      { label: '熔断三态', desc: 'closed → 连续失败达到阈值变 open（冷却期间不打）→ 冷却后 half-open 只放一个探测请求。' },
      { label: '重试分类', desc: '只重试 429 限流、5xx、连接失败、超时；指数退避 + 次数上限。401 不重试，400 参数/结构错误直接失败。' },
      { label: '降级路由', desc: '主模型重试耗尽且错误可降级时，按 fallback_models 切换备用模型；成功后粘性使用，写 model_fallback。' },
      { label: '不该重试的错误', desc: '401 认证失败换模型也没用（不重试也不降级）；403/404/400 参数错误直接返回，不浪费重试时间。' },
      { label: '接入细节', desc: '结构化输出降级链（json_schema→json_object→提示词）；Prompt Caching 命中统计；流式 usage 兼容。' }
    ];
    var canvas = svg(900, 404, '' +
      box(16, 116, 96, 54, '请求', '', 0) +
      box(140, 116, 142, 54, '限流 / 配额', 'RPM · 日 token', 1) +
      box(312, 116, 150, 54, '熔断器', 'closed / open / half-open', 2) +
      box(492, 116, 140, 54, '模型调用', '请求发出前检查', 0) +
      box(700, 116, 180, 54, '响应', 'usage / cached tokens', 0) +
      hArrow(112, 143, 138, 0) +
      hArrow(282, 143, 310, 1) +
      hArrow(462, 143, 490, 2) +
      hArrow(632, 143, 698, 0) +
      edge('M562,170 L562,208 L398,208 L398,246', 3) +
      box(310, 248, 170, 52, '错误分类', '可重试 vs 直接失败', 3) +
      box(520, 248, 152, 52, '指数退避重试', '尝试次数上限', 3) +
      box(700, 248, 180, 52, 'fallback_models', '粘性切换 · model_fallback', 4) +
      box(118, 248, 160, 52, '401 / 400', '不重试也不降级', 5, 'dg-warn') +
      hArrow(480, 274, 518, 3) +
      hArrow(672, 274, 698, 4) +
      hArrow(310, 274, 280, 5) +
      box(20, 342, 860, 48, '接入细节：结构化输出降级链 · Prompt Caching 命中统计 · 流式 usage 兼容 · api_blocked trace', '', 6)
    );
    return shell('api-resilience', canvas, steps);
  }

  /* ---------- 11. 可观测与评测闭环 ---------- */
  function evalLoop() {
    var steps = [
      { label: '固定任务集', desc: 'evals/*.json：一类任务 + 可自动断言（file_exists / file_contains / command 退出码与 stdout）。' },
      { label: '隔离运行', desc: '每个任务在独立工作区跑完整 AgentLoop；AutoInteraction 自动确认，record_procedure=False 不写程序性记忆。' },
      { label: '断言与报告', desc: '逐条断言判分，输出通过率、耗时、token、分阶段用量与逐条详情。' },
      { label: '前后对比与迭代', desc: '与上次报告对比：通过率 pp、tokens 增减、耗时增减、新增通过/失败任务；改提示词或换模型前后各跑一次。' },
      { label: 'trace 回放定位', desc: 'run 事件流可回放：llm_request、tool_result、review、run_aborted——知道哪一步偏了、钱花在哪。' },
      { label: 'LLM-as-Judge 边界', desc: 'Judge 有位置/长度/自我偏好：打乱顺序、多评委、明确 rubric、人工校准；自动断言是硬底线，Judge 是软质量补充。' }
    ];
    var canvas = svg(900, 336, '' +
      box(20, 48, 180, 58, '固定任务集', 'evals/*.json + 断言', 0) +
      box(240, 48, 190, 58, '运行 Agent', '独立工作区 · 不改记忆', 1) +
      box(470, 48, 170, 58, '断言判分', 'file / contains / command', 2) +
      box(680, 48, 200, 58, '报告 + 对比上次', '通过率 · tokens · 耗时', 3) +
      hArrow(200, 77, 238, 0) +
      hArrow(430, 77, 468, 1) +
      hArrow(640, 77, 678, 2) +
      edge('M780,48 C780,16 112,16 112,46', 3, 'dg-dashed') +
      note(330, 22, '改提示词 / 换模型后重跑', 3) +
      box(60, 146, 380, 66, 'trace 回放定位', 'llm_request · tool_result · review · run_aborted', 4) +
      box(470, 146, 390, 66, 'LLM-as-Judge（补充）', '位置/长度/自我偏好 → 乱序多评委 + rubric', 5) +
      vArrow(335, 106, 144, 4, 'dg-dashed') +
      box(20, 248, 860, 52, '单测保证模块不回归，eval 保证任务成功率；RAG 另有检索侧评测（Hit@k / Recall / MRR / NDCG）', '', 3)
    );
    return shell('eval-loop', canvas, steps);
  }

  /* ---------- 12. MCP / Subagent / Skill ---------- */
  function protocolMap() {
    var steps = [
      { label: 'MCP：外部工具连接', desc: 'Host 持有 Client，连接外部 Server；stdio JSON-RPC 2.0：initialize → tools/list 分页 → tools/call；lank 注册为 mcp__<server>__<tool>，默认需确认、输出不可信。' },
      { label: 'Subagent：隔离委派', desc: '父上下文只把 task 交给子智能体；子智能体用独立上下文运行、只回传摘要与统计；护栏：递归深度、排除计划/提问工具、共享审批与预算。' },
      { label: 'Skill：渐进披露', desc: '系统提示词只放技能索引（名称 + 一句话）；模型调用 load_skill(name) 才读 SKILL.md 正文，需要细节再按需读 references（限字符、防穿越）。' },
      { label: '边界与组合', desc: 'FC=机制、MCP=连接、Skill=流程、Subagent=隔离执行、程序性记忆=自动沉淀；单 Agent 能做好就别急着多 Agent。' }
    ];
    var canvas = svg(900, 420, '' +
      '<rect class="dg-panel" x="16" y="12" width="276" height="322" rx="2"></rect>' +
      '<rect class="dg-panel" x="312" y="12" width="276" height="322" rx="2"></rect>' +
      '<rect class="dg-panel" x="608" y="12" width="276" height="322" rx="2"></rect>' +
      '<text class="dg-kicker" x="32" y="38">MCP · 外部工具连接</text>' +
      box(32, 56, 244, 48, 'Host（内含 Client）', '宿主应用 / 你的 Agent', 0) +
      box(32, 142, 244, 48, 'Server', '外部能力提供方', 0) +
      box(32, 228, 244, 50, 'Tools · Resources · Prompts', 'stdio JSON-RPC · tools/list 分页', 0) +
      vArrow(154, 104, 140, 0) + vArrow(154, 190, 226, 0) +
      note(44, 304, 'lank：mcp__<server>__<tool>', 0) +
      '<text class="dg-kicker" x="328" y="38">Subagent · 隔离委派</text>' +
      box(328, 56, 244, 48, '父 Agent 上下文', '只传 task，不共享历史', 1) +
      box(328, 142, 244, 48, '子智能体（独立上下文）', '只看 task 与自己的观察', 1) +
      box(328, 228, 244, 50, '只回传摘要 + 统计', 'tokens / 耗时 / 工具数', 1) +
      vArrow(450, 104, 140, 1) + vArrow(450, 190, 226, 1) +
      note(328, 304, '护栏：递归深度 · 工具集限制 · 共享审批预算', 1) +
      '<text class="dg-kicker" x="624" y="38">Skill · 渐进披露</text>' +
      box(624, 56, 244, 48, '系统提示词：只放技能索引', '名称 + 一句话描述', 2) +
      box(624, 142, 244, 48, 'load_skill(name)', '按需读取 SKILL.md 正文', 2) +
      box(624, 228, 244, 50, 'references 二级按需加载', '限字符 · 防路径穿越', 2) +
      vArrow(746, 104, 140, 2) + vArrow(746, 190, 226, 2) +
      note(624, 304, '索引常驻，正文与引用按需加载', 2) +
      box(16, 350, 868, 52, '边界速记：FC=机制 · MCP=连接 · Skill=流程 · Subagent=隔离执行 · 程序性记忆=自动沉淀', '多智能体收益是分工并行，代价是通信、成本与调试难度', 3)
    );
    return shell('protocol-map', canvas, steps);
  }

  /* ---------- 13. 框架对照（HTML） ---------- */
  function frameworkMap() {
    var rows = [
      ['状态流转', 'AgentLoop 阶段流转（分类→PLAN→ACT→REVIEW）', 'LangGraph StateGraph：节点 + 条件边'],
      ['断点恢复', 'checkpoint.py：state.json + resume 新 run', 'Checkpointer：每步快照，可恢复/回溯'],
      ['人工中断', 'interaction.py：确认 / 审批 / 提问 / 终审', 'interrupt：暂停后从该点继续'],
      ['步数上限', 'max_plan_steps / max_review_rounds / 无进展早停', 'recursion_limit：防图无限循环'],
      ['可观测', 'trace.py 事件流：可回放、可统计', 'LangSmith / 流式事件追踪'],
      ['多智能体', 'subagent：单层委派、隔离上下文、回传摘要', '子图 / CrewAI / AutoGen / OpenAI Agents SDK']
    ];
    var notes = [
      '用图显式描述下一步；lank 把阶段写死在状态机里，更轻、更可控。',
      'lank 只做“恢复剩余步骤”，没有做任意历史时间点回溯，面试要如实说明边界。',
      '都要求交互层可插拔、审批可审计（lank 写入 approval 事件）。',
      '上限不是可选项，是循环的刹车：没有它，Agent 会烧光预算或死循环。',
      '同一套事件数据同时服务调试、评测与网页回放。',
      '先问是否需要多角色分工，再选编排框架；单 Agent + 工具常常更稳。'
    ];
    var steps = rows.map(function (r, i) {
      return { label: r[0], desc: r[1] + ' ↔ ' + r[2] + '。' + notes[i] };
    });
    steps.push({ label: '选型判断', desc: '手写=机制透明可控；框架=状态/恢复/中断/追踪基础设施；低代码=快速验证与运营。判断标准：是否需要显式状态图、人工中断、断点恢复、编排与观测。' });
    var html = rows.map(function (r, i) {
      return '<div class="dg-map-row" data-step="' + i + '">' +
        '<span class="dg-map-key">' + esc(r[0]) + '</span>' +
        '<span class="dg-map-cell lank">' + esc(r[1]) + '</span>' +
        '<span class="dg-map-arrow">↔</span>' +
        '<span class="dg-map-cell fw">' + esc(r[2]) + '</span>' +
        '</div>';
    }).join('');
    var canvas = '<div class="dg-html dg-map">' +
      '<div class="dg-map-head"><span></span><span>lank 手写</span><span></span><span>LangGraph / 主流框架</span></div>' +
      html +
      '<div class="dg-map-note" data-step="' + rows.length + '">选型：先答判断标准（状态图 / 中断 / 恢复 / 编排 / 观测）→ 再讲取舍 → 最后落到自己的项目映射。</div>' +
      '</div>';
    return shell('framework-map', canvas, steps, 'dg-canvas-html');
  }

  /* ---------- 14. 全栈蓝图（Boss） ---------- */
  function systemBlueprint() {
    var steps = [
      { label: '编排层', desc: '分类 → PLAN（步骤 + 验收标准）→ ACT（逐步紧凑上下文）→ REVIEW（对照验收标准）→ 交付；审核不过定向补步。' },
      { label: '工具层', desc: '注册表 + 参数校验 + fail-closed 确认门 + 工作区沙箱 + 结构化错误 + 重试/幂等结果缓存。' },
      { label: '上下文与记忆', desc: '历史裁剪、四层记忆加权检索、RAG 切块/引用/拒答、llm_request 上下文构成、单步字符预算。' },
      { label: '模型接入层', desc: 'API 客户端、429/5xx 退避重试、fallback_models 降级、熔断三态、限流与日配额、结构化输出降级链、缓存统计。' },
      { label: '可靠与评测', desc: '任务预算与中止、checkpoint/resume、trace 事件流回放、固定任务集 eval 回归与对比、RAG 评测。' },
      { label: '扩展与边界', desc: 'MCP 接外部能力、Subagent 隔离委派、Skill 渐进披露；边界：shell 级隔离交给 OS/容器，别把提示词当安全边界。' }
    ];
    var body = '';
    // row 0 编排层
    body += '<text class="dg-layer" x="16" y="64">编排层</text>';
    body += box(96, 32, 148, 54, '分类', '简单问答直出', 0);
    body += box(256, 32, 150, 54, 'PLAN', '步骤 + 验收标准', 0);
    body += box(418, 32, 150, 54, 'ACT', '逐步 · 紧凑上下文', 0);
    body += box(580, 32, 150, 54, 'REVIEW', '对照验收标准', 0);
    body += box(742, 32, 142, 54, '交付', '总结 + 用户终审', 0);
    var r0 = [242, 404, 566, 728];
    r0.forEach(function (x) { body += hArrow(x, 59, x + 12, 0); });
    // row 1 工具层
    body += '<text class="dg-layer" x="16" y="152">工具层</text>';
    body += box(96, 122, 140, 56, '工具注册表', 'schema / 元数据', 1);
    body += box(250, 122, 140, 56, '参数校验', '必填 / 类型 / 多余', 1);
    body += box(404, 122, 140, 56, '确认门', 'fail-closed 审批', 1);
    body += box(558, 122, 140, 56, '工作区沙箱', 'realpath + commonpath', 1);
    body += box(712, 122, 172, 56, '错误 / 重试 / 幂等', '结构化 code · 结果缓存', 1);
    // row 2 上下文与记忆
    body += '<text class="dg-layer" x="16" y="240">上下文</text>';
    body += box(96, 210, 180, 56, '历史裁剪', '字符预算 · 只留最近', 2);
    body += box(290, 210, 180, 56, '四层记忆', '加权检索 · 可解释', 2);
    body += box(484, 210, 176, 56, 'RAG 知识库', '切块 / 引用 / 拒答', 2);
    body += box(674, 210, 210, 56, '上下文构成与预算', 'llm_request · 截断 · 护栏', 2);
    // row 3 模型接入层
    body += '<text class="dg-layer" x="16" y="328">模型 API</text>';
    body += box(96, 298, 148, 56, 'API 客户端', '请求 / 流式解析', 3);
    body += box(254, 298, 148, 56, '重试 + 降级', '429/5xx · fallback', 3);
    body += box(412, 298, 174, 56, '熔断 / 限流 / 配额', '三态 · 窗口 · 日 token', 3);
    body += box(596, 298, 146, 56, '结构化输出', 'schema → json → 提示', 3);
    body += box(752, 298, 132, 56, '缓存统计', 'cached tokens', 3);
    // row 4 可靠与评测
    body += '<text class="dg-layer" x="16" y="416">可靠评测</text>';
    body += box(96, 386, 148, 56, '任务预算', 'token / 墙钟超时', 4);
    body += box(254, 386, 148, 56, 'checkpoint', 'resume 续跑', 4);
    body += box(412, 386, 148, 56, 'trace 回放', 'runs list / show', 4);
    body += box(570, 386, 148, 56, 'eval 回归', '断言 + 前后对比', 4);
    body += box(728, 386, 156, 56, 'RAG 评测', 'Hit / Recall / MRR', 4);
    // bottom
    body += box(16, 466, 868, 46, '扩展：MCP 连接 · Subagent 隔离 · Skill 渐进披露   |   边界：shell 级隔离交给 OS / 容器，不把提示词当安全边界', '', 5);
    return shell('system-blueprint', svg(900, 526, body), steps);
  }

  /* ---------- 15. 项目骨架（mini-lank 全貌） ---------- */
  function projectSkeleton() {
    var steps = [
      { label: '入口与装配', desc: 'run.py 只负责调用 cli.main；cli.build_agent 读配置、建工具注册表、挂轨迹，返回绑定好依赖的 run 闭包。' },
      { label: '模型边界与契约', desc: 'llm.complete(messages, tools) 是模型唯一接口（离线用 MockLLM）；types.normalize_decision 把原始返回规范成 final / tool。' },
      { label: '上下文与工具', desc: 'context 拼 system + 裁剪后的历史 + task；ToolRegistry 做参数校验、审批、错误分类；builtin 提供计算器与工作区读写（路径沙箱）。' },
      { label: '记忆与知识', desc: 'memory.rank_memories 选 top_k 记忆拼成 memory_block；kb.chunk_text / retrieve 给出带分数的证据，没命中就拒答。' },
      { label: '守护模块', desc: 'trace 记录事件流；budget 每轮检查 token / 时间 / 工具次数；checkpoint 算出续跑步骤；resilience 负责重试与三态熔断。' },
      { label: '核心循环与验收', desc: 'loop.run_agent 把上下文、工具、预算、轨迹装进 Think → Act → Observe；cli 的 main 跑通离线 demo；eval 用固定任务集给出通过率。' }
    ];
    var body = '';
    body += '<text class="dg-kicker" x="14" y="20">mini-lank 项目骨架 · 骨架文件（骨架提供）与 ⑭ 个待补全模块</text>';
    // band 0
    body += '<text class="dg-layer" x="14" y="64">入口与装配</text>';
    body += box(100, 36, 130, 54, 'run.py', '骨架 · 入口', 0);
    body += box(244, 36, 330, 54, 'cli.py ⑬', 'build_agent：装配 + run 闭包', 0);
    body += box(588, 36, 286, 54, 'config.py ①', '默认值 ← env ← overrides', 0);
    body += hArrow(236, 63, 241, 0);
    body += hArrow(580, 63, 585, 0);
    // band 1
    body += '<text class="dg-layer" x="14" y="140">模型边界</text>';
    body += box(100, 112, 150, 54, 'llm.py', '骨架 · complete()', 1);
    body += box(266, 112, 320, 54, 'types.py ②', 'normalize_decision → final / tool', 1);
    body += box(606, 112, 268, 54, 'prompts.py', '骨架 · 系统提示词', 1);
    body += note(100, 186, '模型只被允许说两种话：给最终回答，或请求调用工具；脏数据在入口就被拦下。', 1);
    // band 2
    body += '<text class="dg-layer" x="14" y="242">上下文与工具</text>';
    body += box(100, 214, 176, 56, 'context.py ③', 'trim_history / build_messages', 2);
    body += box(288, 214, 196, 56, 'tools/__init__.py ④', 'validate + ToolRegistry', 2);
    body += box(496, 214, 220, 56, 'tools/builtin.py ⑤', '计算器 / 读写 / 路径沙箱', 2);
    body += box(728, 214, 146, 56, 'tools/errors.py', '骨架 · ToolError', 2);
    // band 3
    body += '<text class="dg-layer" x="14" y="344">记忆与知识</text>';
    body += box(100, 316, 300, 56, 'memory.py ⑥', 'rank_memories：0.4 / 0.3 / 0.3 加权', 3);
    body += box(420, 316, 300, 56, 'kb.py ⑦', 'chunk_text / extract_keywords / retrieve', 3);
    body += note(736, 340, '拼成 memory_block', 3);
    body += note(736, 362, '或带编号的证据上下文', 3);
    // band 4
    body += '<text class="dg-layer" x="14" y="446">守护模块</text>';
    body += box(100, 418, 180, 56, 'agent/trace.py ⑧', 'TraceRecorder / summarize', 4);
    body += box(294, 418, 180, 56, 'agent/budget.py ⑨', 'token / 时间 / 工具次数', 4);
    body += box(488, 418, 190, 56, 'agent/checkpoint.py ⑩', 'prepare_resume 续跑', 4);
    body += box(690, 418, 184, 56, 'resilience.py ⑪', '重试 + 三态熔断', 4);
    // band 5
    body += '<text class="dg-layer" x="14" y="542">核心与验收</text>';
    body += box(100, 514, 360, 58, 'agent/loop.py ⑫', 'run_agent：Think → Act → Observe', 5);
    body += box(476, 514, 186, 58, 'eval.py ⑭', '断言 + 通过率报告', 5);
    body += box(678, 514, 196, 58, 'python run.py --demo', '可运行的 mini-lank', 5);
    body += hArrow(462, 543, 474, 5);
    body += hArrow(664, 543, 676, 5);
    return shell('project-skeleton', svg(900, 592, body), steps);
  }

  /* ---------- 16. 轨迹事件流（trace-flow） ---------- */
  function traceFlow() {
    var steps = [
      { label: 'run_start', desc: '运行开始：记录任务文本，标记事件流的起点。' },
      { label: 'tool_call / tool_result', desc: '每次调用工具前发 tool_call（step、name、args），执行后发 tool_result（step、name、observation）——summarize 只数 tool_call。' },
      { label: 'step_end', desc: '模型给出最终回答时发 step_end(step, status="done")，表示有一个成功完成的步骤。' },
      { label: 'run_end / run_aborted', desc: '正常结束发 run_end(success=True, usage={total_tokens})；预算或步数中止时先发 run_aborted(reason)，再发 run_end(success=False)。' },
      { label: 'TraceRecorder 记录', desc: 'emit(type, **data) 追加 {"type", "ts", "data"} 到 events；clock 可注入假时钟，便于测试时间戳。' },
      { label: 'summarize_events 汇总', desc: '输出 tool_calls、steps_done、success、aborted_reason、total_tokens；最后一个 run_end / run_aborted 生效。' }
    ];
    var body = '';
    body += '<text class="dg-kicker" x="14" y="20">一次运行的轨迹：事件流 → 汇总 → 评测与排障</text>';
    // 主流程
    body += box(20, 44, 140, 54, 'run_start', 'task', 0);
    body += box(196, 44, 234, 54, 'tool_call', 'step / name / args', 1);
    body += box(196, 118, 234, 54, 'tool_result', 'step / name / observation', 1);
    body += box(466, 44, 170, 54, 'step_end', 'status = done', 2);
    body += box(466, 118, 170, 54, 'run_end', 'success + usage', 3);
    body += box(466, 192, 170, 54, 'run_aborted', 'reason', 3);
    body += hArrow(162, 71, 191, 0);
    body += hArrow(313, 100, 313, 113, 1);
    body += hArrow(430, 71, 460, 2);
    body += hArrow(430, 145, 460, 3);
    body += note(652, 78, '正常路径：done 后收尾', 2);
    body += note(652, 152, '中止路径：budget / max_steps', 3);
    body += note(652, 226, '1 个 tool_call = 1 次工具调用', 1);
    // 记录与汇总
    body += box(20, 276, 400, 64, 'TraceRecorder.emit(type, **data)', 'events = [{"type", "ts", "data"}, ...]', 4);
    body += box(480, 276, 400, 64, 'summarize_events(events)', 'tool_calls · steps_done · success · aborted_reason · total_tokens', 5);
    body += hArrow(422, 308, 476, 5);
    return shell('trace-flow', svg(900, 360, body), steps);
  }

  var BUILDERS = {
    'project-skeleton': projectSkeleton,
    'trace-flow': traceFlow,
    'workflow-vs-agent': workflowVsAgent,
    'react-loop': reactLoop,
    'state-machine': stateMachine,
    'tool-loop': toolLoop,
    'context-budget': contextBudget,
    'memory-layers': memoryLayers,
    'rag-pipeline': ragPipeline,
    'budget-recovery': budgetRecovery,
    'security-layers': securityLayers,
    'api-resilience': apiResilience,
    'eval-loop': evalLoop,
    'protocol-map': protocolMap,
    'framework-map': frameworkMap,
    'system-blueprint': systemBlueprint
  };

  window.LankDiagrams = {
    has: function (type) { return Object.prototype.hasOwnProperty.call(BUILDERS, type); },
    render: function (type) {
      var fn = BUILDERS[type];
      if (!fn) {
        return '<div class="empty">该可视化尚未实现：' + esc(type) + '</div>';
      }
      return fn();
    }
  };
})();
