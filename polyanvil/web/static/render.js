const names = {
  poly: '标准多项式', degree: '次数', nonzero_terms: '非零项数',
  sum: '和', difference: '差', product: '积', quotient: '商', remainder: '余式',
  steps: '过程证据', identity: '除法恒等式成立', remainder_bound: '余式次数符合约束',
  gcd: '首一公因式', u: '线性组合系数 U', v: '线性组合系数 V',
  combination: '线性组合成立', divides: '整除成立', rows: '求值记录',
  degree_bound: '次数上界', matches: '输入约束符合', derivative: '形式导数',
  common: '公因式', status: '重数判定', residue: '标准余式', modulus: '合并模',
  chain: '共享平方链证据', items: '各指数完成记录', base: '归约底数',
  budget: '乘法预算', multiplications_used: '实际余式环乘法数',
  budget_remaining: '剩余预算', completed: '已完成指数数',
  required_total: '必需指数总数', required_completed: '已完成必需指数数'
};
const states = {
  zero: '零多项式', constant: '非零常数', inseparable: '导数为零',
  squarefree: '无重因子', repeated: '有重因子'
};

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
      content.textContent = typeof value === 'boolean' ? (value ? '成立' : '不成立') :
        (typeof value === 'string' && states[value]) || JSON.stringify(value);
      box.append(content);
    }
    host.append(box);
  }
}
