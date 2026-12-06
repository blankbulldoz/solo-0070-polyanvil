const names = {
  poly: '标准多项式', degree: '次数', nonzero_terms: '非零项数',
  sum: '和', difference: '差', product: '积', quotient: '商', remainder: '余式',
  steps: '过程证据', identity: '除法恒等式成立', remainder_bound: '余式次数符合约束',
  gcd: '首一公因式', u: '线性组合系数 U', v: '线性组合系数 V',
  combination: '线性组合成立', divides: '整除成立', rows: '求值记录',
  degree_bound: '次数上界', matches: '输入约束符合', derivative: '形式导数',
  common: '公因式', status: '判定状态', residue: '标准余式', modulus: '合并模',
  schema: '结果模式', p: '域特征 p', analysis_state: '候选分析状态',
  min_order: '最低阶（最终判定）', train_min_order: '训练前缀最低阶',
  train_length: '训练前缀长度', holdout_length: '留出段长度',
  observed_length: '已观测样本总数', max_order: '允许最大阶数',
  scanned_max_order: '实际扫描最大阶', train_scan: '逐阶扫描与消元证据',
  holdout_screen: '留出样本候选筛选', escalation: '最低阶全被排除后的升阶记录',
  candidate_space: '留出后相容候选空间', candidates: '物化的相容关系',
  candidate_count: '相容候选总数', candidate_budget: '候选分析预算台账',
  prediction: '指定远处位置预测', summary: '结论说明'
};
const states = {
  zero: '零多项式', constant: '非零常数', inseparable: '导数为零',
  squarefree: '无重因子', repeated: '有重因子',
  no_relation: '不存在界内关系', unique: '最低阶关系唯一',
  multiple: '同一最低阶存在多组关系', complete: '候选已穷尽（complete）',
  undetermined: '预算不足，未判定（undetermined）'
};

function complexBlock(value) {
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  if (Array.isArray(value)) {
    summary.textContent = `查看 ${value.length} 条记录`;
  } else {
    summary.textContent = '查看结构化证据';
  }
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
    box.append(title);
    const isRecordArray = Array.isArray(value) && value.some(x => typeof x === 'object' && x !== null);
    const isObject = value !== null && typeof value === 'object';
    if (isRecordArray || (isObject && !Array.isArray(value))) {
      box.append(complexBlock(value));
    } else {
      const content = document.createElement('div');
      content.className = 'value';
      if (typeof value === 'boolean') {
        content.textContent = value ? '成立' : '不成立';
      } else if (typeof value === 'string') {
        content.textContent = states[value] || value;
      } else if (value === null || value === undefined) {
        content.textContent = '—';
      } else {
        content.textContent = JSON.stringify(value);
      }
      box.append(content);
    }
    host.append(box);
  }
}
