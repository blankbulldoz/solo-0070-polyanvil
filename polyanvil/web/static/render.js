const names = {
  poly: '标准多项式', degree: '次数', nonzero_terms: '非零项数',
  sum: '和', difference: '差', product: '积', quotient: '商', remainder: '余式',
  steps: '过程证据', identity: '除法恒等式成立', remainder_bound: '余式次数符合约束',
  gcd: '首一公因式', u: '线性组合系数 U', v: '线性组合系数 V',
  combination: '线性组合成立', divides: '整除成立', rows: '求值记录',
  degree_bound: '次数上界', matches: '输入约束符合', derivative: '形式导数',
  common: '公因式', status: '重数判定', residue: '标准余式', modulus: '合并模',
  groups: '分组交付', delivery_order: '交付顺序', counts: '分组计数',
  coordinates: '坐标归约', budget: '预算', work: '工作量与中间存量'
};
const states = {
  zero: '零多项式', constant: '非零常数', inseparable: '导数为零',
  squarefree: '无重因子', repeated: '有重因子',
  delivered: '整组已交付', invalid: '非法输入', insufficient_budget: '预算已证实不够',
  incomplete: '当前未完成'
};
export function render(result, host) {
  if (Array.isArray(result.groups)) return renderBatch(result, host);
  host.className = 'result-grid';
  host.replaceChildren();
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

function renderBatch(result, host) {
  host.className = 'result-grid';
  host.replaceChildren();
  const summary = document.createElement('section');
  summary.className = 'result-item';
  const heading = document.createElement('h3');
  heading.textContent = names.groups;
  const list = document.createElement('div');
  list.className = 'value';
  for (const group of result.groups) {
    const line = document.createElement('p');
    line.textContent = group.status === 'delivered'
      ? `#${group.index} ${group.label} · ${states.delivered} · ${group.rows.length} 行`
      : `#${group.index} ${group.label ?? ''} · ${states[group.status] || group.status}`;
    list.append(line);
  }
  const totals = document.createElement('p');
  totals.textContent =
    `请求 ${result.counts?.requested} 组，已交付 ${result.counts?.delivered} 组，` +
    `非法 ${result.counts?.invalid} 组，预算不够 ${result.counts?.insufficient_budget} 组，` +
    `未完成 ${result.counts?.incomplete} 组`;
  list.append(totals);
  summary.append(heading, list);
  host.append(summary);
  for (const group of result.groups) {
    if (group.status !== 'delivered') continue;
    const box = document.createElement('section');
    box.className = 'result-item';
    const title = document.createElement('h3');
    title.textContent = `#${group.index} ${group.label} · 整组点值`;
    const details = document.createElement('details');
    const label = document.createElement('summary');
    label.textContent = `查看 ${group.rows.length} 行，凭证 ${group.evidence_id.slice(0, 12)}`;
    const pre = document.createElement('pre');
    pre.textContent = JSON.stringify({ xs: group.xs, polynomials: group.polynomials,
                                       rows: group.rows, work: group.work }, null, 2);
    details.append(label, pre);
    box.append(title, details);
    host.append(box);
  }
  const work = document.createElement('section');
  work.className = 'result-item';
  const title = document.createElement('h3');
  title.textContent = names.work;
  const value = document.createElement('div');
  value.className = 'value';
  value.textContent =
    `乘加已用 ${result.work.mul_add_used} / ${result.budget.mul_add}，` +
    `中间系数峰值 ${result.work.retained_peak} / ${result.budget.retained}，` +
    `坐标 ${result.coordinates.requested} 项归约为 ${result.coordinates.distinct} 点`;
  work.append(title, value);
  host.append(work);
}

