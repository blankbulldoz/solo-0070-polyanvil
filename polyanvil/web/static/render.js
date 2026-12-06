const names = {
  poly: '标准多项式', degree: '次数', nonzero_terms: '非零项数',
  sum: '和', difference: '差', product: '积', quotient: '商', remainder: '余式',
  steps: '过程证据', identity: '除法恒等式成立', remainder_bound: '余式次数符合约束',
  gcd: '首一公因式', u: '线性组合系数 U', v: '线性组合系数 V',
  combination: '线性组合成立', divides: '整除成立', rows: '求值记录',
  degree_bound: '次数上界', matches: '输入约束符合', derivative: '形式导数',
  common: '公因式', status: '重数判定', residue: '标准余式', modulus: '合并模'
};
const states = {
  zero: '零多项式', constant: '非零常数', inseparable: '导数为零',
  squarefree: '无重因子', repeated: '有重因子'
};

const ROBUST_STATUS = {
  unique: {text: '唯一候选：限制内只有一个满足条件的多项式', cls: 'st-unique'},
  multiple: {text: '多解：枚举到两组以上不同候选，已给出其中不同结果', cls: 'st-multiple'},
  none: {text: '无解：覆盖性枚举已穷尽，不存在满足限制的多项式', cls: 'st-none'},
  budget_limited: {text: '预算受限：未能证明唯一或无解，已保留已找到的候选', cls: 'st-budget'}
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function polyExpression(poly) {
  if (!poly || poly.length === 0) return '0';
  const terms = [];
  for (let i = poly.length - 1; i >= 0; i--) {
    const c = poly[i];
    if (c === 0) continue;
    let coefficient;
    if (i === 0) {
      coefficient = String(c);
    } else if (c === 1) {
      coefficient = '';
    } else {
      coefficient = String(c);
    }
    const power = i === 0 ? '' : (i === 1 ? 'x' : `x^${i}`);
    terms.push((coefficient || '1') + power);
  }
  return terms.length ? terms.join(' + ') : '0';
}

function chip(label, value, title) {
  const box = el('div', 'chip');
  box.append(el('span', 'chip-label', label), el('span', 'chip-value', String(value)));
  if (title) box.title = title;
  return box;
}

function mismatchTable(candidate) {
  const table = el('table', 'mm-table');
  const head = el('thead');
  const headRow = el('tr');
  for (const h of ['点序号', '横坐标 x', '观测值 y', '候选期望 P(x)', '核对']) {
    headRow.append(el('th', null, h));
  }
  head.append(headRow);
  table.append(head);
  const body = el('tbody');
  for (const m of candidate.mismatch_points) {
    const row = el('tr', 'mm-row');
    row.append(el('td', null, String(m.index)));
    row.append(el('td', null, String(m.x)));
    row.append(el('td', null, String(m.observed_y)));
    row.append(el('td', null, String(m.expected_y)));
    row.append(el('td', 'mm-bad', '不一致'));
    body.append(row);
  }
  table.append(body);
  return table;
}

function fullCheckTable(result, candidate) {
  const mismatchMap = new Map(candidate.mismatch_points.map(m => [m.index, m]));
  const table = el('table', 'mm-table full-table');
  const head = el('thead');
  const headRow = el('tr');
  for (const h of ['#', 'x', 'y（观测）', 'P(x)', '判定']) headRow.append(el('th', null, h));
  head.append(headRow);
  table.append(head);
  const body = el('tbody');
  result.points.forEach(([x, y], index) => {
    const m = mismatchMap.get(index);
    const expected = m ? m.expected_y : y;
    const row = el('tr', m ? 'mm-row' : 'mm-ok-row');
    row.append(el('td', null, String(index)));
    row.append(el('td', null, String(x)));
    row.append(el('td', null, String(y)));
    row.append(el('td', null, String(expected)));
    row.append(el('td', m ? 'mm-bad' : 'mm-ok', m ? '不一致' : '一致'));
    body.append(row);
  });
  table.append(body);
  return table;
}

function candidateCard(result, candidate, ordinal, p) {
  const card = el('section', 'cand-card');
  const header = el('div', 'cand-head');
  header.append(el('h4', null, `候选 ${ordinal}（第 ${ordinal} 组结果）`));
  const badges = el('div', 'cand-badges');
  badges.append(el('span', 'badge', `次数 ${candidate.degree}`));
  badges.append(el('span', candidate.mismatch_count > 0 ? 'badge badge-warn' : 'badge badge-ok',
    `不一致 ${candidate.mismatch_count} 点`));
  badges.append(el('span', candidate.cross_verified ? 'badge badge-ok' : 'badge badge-warn',
    candidate.cross_verified ? '独立核对通过' : '独立核对未通过'));
  header.append(badges);
  card.append(header);

  const polyLine = el('div', 'poly-line');
  polyLine.append(el('span', 'poly-eq', 'P(x) ='));
  polyLine.append(el('code', 'poly-array', '[' + candidate.poly.join(', ') + ']'));
  polyLine.append(el('span', 'poly-expr', '= ' + polyExpression(candidate.poly) + (p ? `（mod ${p}）` : '')));
  card.append(polyLine);

  const checkLine = el('p', 'cand-check');
  checkLine.textContent = `逐项核对：${candidate.match_count} 个点与观测一致，` +
    `${candidate.mismatch_count} 个点不一致（限制允许 ${result.constraints.max_errors} 个）。`;
  card.append(checkLine);

  if (candidate.mismatch_points.length) {
    card.append(el('h5', 'mm-title', '实际不一致的点'));
    card.append(mismatchTable(candidate));
  } else {
    card.append(el('p', 'mm-all-ok', '该候选与全部归约坐标上的观测值一致。'));
  }

  const details = el('details', 'full-check');
  const summary = el('summary', null, `查看全部 ${result.point_count} 个点的逐点核对`);
  details.append(summary);
  details.append(fullCheckTable(result, candidate));
  card.append(details);
  return card;
}

function renderRobust(result, host, receipt) {
  const p = receipt && receipt.request ? receipt.request.p : null;
  const meta = ROBUST_STATUS[result.status] || {text: result.status, cls: ''};
  const view = el('div', 'robust-view');

  const banner = el('div', 'robust-banner ' + meta.cls);
  banner.append(el('div', 'robust-status-text', meta.text));
  const tags = el('div', 'robust-tags');
  tags.append(el('span', 'chip', result.proven ? '结论已证明' : '结论未证明'));
  tags.append(el('span', 'chip', result.search_exhausted ? '枚举已走完' : '枚举未走完'));
  if (result.candidate_count_exact) {
    tags.append(el('span', 'chip', `不同候选总数 ${result.candidate_count}`));
  } else if (result.candidate_count) {
    tags.append(el('span', 'chip', `已找到候选 ${result.candidate_count} 个（未穷尽）`));
  }
  banner.append(tags);
  view.append(banner);

  const chips = el('div', 'chip-row');
  chips.append(chip('观测点数 n', result.point_count));
  chips.append(chip('最高次数', result.constraints.max_degree));
  chips.append(chip('允许错误点', result.constraints.max_errors));
  chips.append(chip('搜索策略', result.strategy || '-'));
  chips.append(chip('tick 用量', `${result.budget.ticks_used} / ${result.budget.tick_limit}`));
  chips.append(chip('生成假设', result.budget.hypotheses_generated));
  view.append(chips);

  if (result.conclusion) view.append(el('p', 'robust-conclusion', result.conclusion));

  if (result.status === 'budget_limited' && result.candidates.length === 0) {
    view.append(el('div', 'robust-empty', '预算内尚未找到合格候选；可提高 budget_ticks 后重试，或收窄限制。'));
  }

  const list = el('div', 'cand-list');
  result.candidates.forEach((candidate, i) => list.append(candidateCard(result, candidate, i + 1, p)));
  view.append(list);

  if (result.status === 'multiple' && result.candidate_count > result.candidates.length) {
    view.append(el('p', 'robust-note',
      `完备枚举共 ${result.candidate_count} 个不同候选，工作面保留按枚举顺序发现的前 ${result.candidates.length} 组；每组均满足限制并通过核对。`));
  }

  const evidence = el('details', 'evidence-details');
  evidence.append(el('summary', null, '判定依据、覆盖论证与预算证据（可导出凭证复算）'));
  const pre = el('pre');
  pre.textContent = JSON.stringify({proof: result.proof, budget: result.budget}, null, 2);
  evidence.append(pre);
  view.append(evidence);

  host.append(view);
}

export function render(result, host, receipt) {
  host.className = 'result-grid';
  host.replaceChildren();
  if (result && result.mode === 'bounded_interpolation') {
    renderRobust(result, host, receipt);
    return;
  }
  for (const [key, value] of Object.entries(result)) {
    const box = document.createElement('section');
    box.className = 'result-item';
    const title = document.createElement('h3');
    title.textContent = names[key] || key;
    box.append(title);
    if (Array.isArray(value) && value.some(x => typeof x === 'object')) {
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = `查看 ${value.length} 条记录`;
      const pre = document.createElement('pre');
      pre.textContent = JSON.stringify(value, null, 2);
      details.append(summary, pre);
      box.append(details);
    } else {
      const content = document.createElement('div');
      content.className = 'value';
      content.textContent = typeof value === 'boolean' ? (value ? '成立' : '不成立') :
        (typeof value === 'string' && states[value]) || JSON.stringify(value);
      box.append(content);
    }
    host.append(box);
  }
}
