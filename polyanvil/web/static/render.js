const names = {
  poly: '标准多项式', degree: '次数', nonzero_terms: '非零项数',
  sum: '和', difference: '差', product: '积', quotient: '商', remainder: '余式',
  steps: '过程证据', identity: '除法恒等式成立', remainder_bound: '余式次数符合约束',
  gcd: '首一公因式', u: '线性组合系数 U', v: '线性组合系数 V',
  combination: '线性组合成立', divides: '整除成立', rows: '求值记录',
  degree_bound: '次数上限', matches: '全部观测成立', derivative: '形式导数',
  common: '公因式', status: '状态', residue: '标准余式', modulus: '合并模',
  rank: '约束秩', dimension: '自由度', checks: '逐条校验',
  freedom: '自由度证据', weights: '矛盾权重', functional: '合并系数行',
  support: '涉及记录', terms: '矛盾记录', partner: '偏移对照'
};
const states = {
  zero: '零多项式', constant: '非零常数', inseparable: '导数为零',
  squarefree: '无重因子', repeated: '有重因子',
  unique: '唯一解', multiple: '多解', inconsistent: '无解'
};

function display(key, value) {
  if (typeof value === 'string' && states[value]) return states[value];
  if (typeof value === 'string' && key === 'status') return value;
  return JSON.stringify(value);
}

export function render(result, host) {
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
      const text = typeof value === 'boolean' ? (value ? '成立' : '不成立') : display(key, value);
      content.textContent = text;
      box.append(content);
    }
    host.append(box);
  }
}
