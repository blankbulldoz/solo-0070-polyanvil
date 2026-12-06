const names = {
  poly: '标准多项式', degree: '次数', nonzero_terms: '非零项数',
  sum: '和', difference: '差', product: '积', quotient: '商', remainder: '余式',
  steps: '过程证据', identity: '除法恒等式成立', remainder_bound: '余式次数符合约束',
  gcd: '首一公因式', u: '线性组合系数 U', v: '线性组合系数 V',
  combination: '线性组合成立', divides: '整除成立', rows: '求值记录',
  degree_bound: '次数上界', matches: '输入约束符合', derivative: '形式导数',
  common: '公因式', status: '重数判定', residue: '标准余式', modulus: '合并模',
  // 广义模综合 crt_union
  reason: '判定原因', message: '说明', least_degree: '最低次余式次数',
  least_residue: '最低次标准余式', common_modulus: '首一公共模',
  solution_space: '全部解的范围', congruences: '逐项同余证据（可核对）',
  all_matches: '每项同余均成立', merge_steps: '增量综合过程证据',
  conflict: '冲突凭据（直接回到两项原始约束）', conflict_pair: '冲突的两项原始下标',
  aggregate_stage: '合并批次中的失败点', budget: '除法预算执行情况',
  partial: '预算用尽时的部分进展', work: '实际计算量计量',
  capacity: '容量边界核对', input_summary: '输入规模摘要'
};
const states = {
  zero: '零多项式', constant: '非零常数', inseparable: '导数为零',
  squarefree: '无重因子', repeated: '有重因子',
  solved: '有解：已给出最低次余式与首一公共模',
  conflict: '矛盾：两项原始约束冲突，已证实无解',
  budget_exhausted: '预算用尽：尚未判明，不等于无解'
};

function structuredBox(value) {
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = '查看结构化内容';
  const pre = document.createElement('pre');
  pre.textContent = JSON.stringify(value, null, 2);
  details.append(summary, pre);
  return details;
}

export function render(result, host) {
  host.className = 'result-grid';
  host.replaceChildren();
  for (const [key, value] of Object.entries(result)) {
    const box = document.createElement('section');
    box.className = 'result-item';
    const title = document.createElement('h3');
    title.textContent = names[key] || key;
    if (key === 'status' && value === 'solved') title.textContent = '综合判定：有解';
    if (key === 'status' && value === 'conflict') title.textContent = '综合判定：矛盾无解';
    if (key === 'status' && value === 'budget_exhausted') title.textContent = '综合判定：预算用尽未判明';
    box.append(title);
    if (Array.isArray(value) && value.some(x => x !== null && typeof x === 'object')) {
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = `查看 ${value.length} 条记录`;
      const pre = document.createElement('pre');
      pre.textContent = JSON.stringify(value, null, 2);
      details.append(summary, pre);
      box.append(details);
    } else if (value !== null && typeof value === 'object') {
      box.append(structuredBox(value));
    } else {
      const content = document.createElement('div');
      content.className = 'value';
      const translated = typeof value === 'string' ? states[value] : undefined;
      content.textContent = typeof value === 'boolean' ? (value ? '成立' : '不成立') :
        (translated || JSON.stringify(value));
      box.append(content);
    }
    host.append(box);
  }
}
