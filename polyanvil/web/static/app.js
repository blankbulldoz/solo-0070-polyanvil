import {request, download} from './client.js';
import {render} from './render.js';

const byId = id => document.getElementById(id);
const labels = {
  normalize: '标准化', arithmetic: '加减乘', divide: '带余除法',
  gcd: '扩展公因式', evaluate: '多点求值', interpolate: '点值插值',
  multiplicity: '重因子判定', power: '余式幂', crt: '互素模合并'
};
// 含错插值的工作面场景，键对应 /anvil/v1/samples 中的样例。
const INTERP_PRESETS = [
  {key: 'interpolate', label: '经典三点（不填限制）'},
  {key: 'interpolate_ambiguous', label: 'GF7 点数不足·多解'},
  {key: 'interpolate_noisy_gf7', label: 'GF7 七点一错·唯一'},
  {key: 'interpolate_noisy', label: 'GF11 八点两错·唯一'},
  {key: 'interpolate_many_low_errors', label: '多样本·低错误预算'},
  {key: 'interpolate_few_many_errors', label: '少样本·高错误预算'},
  {key: 'interpolate_none', label: '无解·覆盖判定'},
  {key: 'interpolate_budget', label: '预算受限·保留候选'}
];
const LIMIT_FIELDS = [
  ['max-degree', 'max_degree'],
  ['max-errors', 'max_errors'],
  ['budget-ticks', 'budget_ticks']
];
let samples, selected = 'gcd', current, baseline, running = false;

function parseArguments(text) {
  return JSON.parse(text, (_key, value) => {
    if (typeof value === 'number' && !Number.isSafeInteger(value)) {
      throw new Error('浏览器暂只支持安全整数');
    }
    return value;
  });
}

function status(message, error = false) {
  byId('status').textContent = message;
  byId('status').classList.toggle('error', error);
}

function controls() {
  byId('pin').disabled = !current;
  byId('download').disabled = !current;
  byId('compare').disabled = !(current && baseline);
}

function syncLimitFields() {
  let args;
  try {
    args = JSON.parse(byId('arguments').value);
  } catch {
    return;
  }
  if (!args || typeof args !== 'object') return;
  for (const [inputId, key] of LIMIT_FIELDS) {
    byId(inputId).value = Number.isInteger(args[key]) ? args[key] : '';
  }
}

function syncArgumentsFromLimits() {
  let args;
  try {
    args = JSON.parse(byId('arguments').value);
  } catch {
    status('参数 JSON 格式错误，限制未写入', true);
    return;
  }
  if (!args || typeof args !== 'object' || Array.isArray(args)) {
    status('参数必须是 JSON 对象', true);
    return;
  }
  for (const [inputId, key] of LIMIT_FIELDS) {
    const raw = byId(inputId).value.trim();
    if (raw === '') {
      delete args[key];
      continue;
    }
    const value = Number(raw);
    if (!Number.isInteger(value)) {
      status(`限制 ${key} 必须是整数`, true);
      return;
    }
    args[key] = value;
  }
  byId('arguments').value = JSON.stringify(args, null, 2);
}

function showInterpOptions(visible) {
  byId('interp-options').hidden = !visible;
}

function select(operation) {
  selected = operation;
  for (const button of byId('operations').children) {
    button.classList.toggle('active', button.dataset.operation === operation);
  }
  const item = samples[operation];
  byId('prime').value = item.p;
  byId('arguments').value = JSON.stringify(item.arguments, null, 2);
  showInterpOptions(operation === 'interpolate');
  syncLimitFields();
  status('样例已载入');
}

function loadSampleKey(key) {
  const item = samples[key];
  if (!item) {
    status('未知样例：' + key, true);
    return;
  }
  selected = item.operation;
  for (const button of byId('operations').children) {
    button.classList.toggle('active', button.dataset.operation === selected);
  }
  byId('prime').value = item.p;
  byId('arguments').value = JSON.stringify(item.arguments, null, 2);
  showInterpOptions(selected === 'interpolate');
  syncLimitFields();
  status('场景已载入：' + key);
  execute();
}

function show(receipt) {
  current = receipt;
  byId('identity').textContent = '凭证 ' + receipt.receipt_id.slice(0, 14);
  render(receipt.result, byId('result'), receipt);
  controls();
}

async function execute() {
  if (running || !samples) return;
  running = true;
  byId('run').disabled = true;
  try {
    const receipt = await request('run', {
      p: Number(byId('prime').value), operation: selected,
      arguments: parseArguments(byId('arguments').value)
    });
    show(receipt);
    status('计算完成');
  } catch (error) {
    status(error instanceof SyntaxError ? '参数 JSON 格式错误' : error.message, true);
  } finally {
    running = false;
    byId('run').disabled = false;
  }
}

async function boot() {
  try {
    samples = await request('samples');
    for (const [key, label] of Object.entries(labels)) {
      const button = document.createElement('button');
      button.textContent = label;
      button.dataset.operation = key;
      button.onclick = () => select(key);
      byId('operations').append(button);
    }
    const presetHost = byId('interp-presets');
    for (const preset of INTERP_PRESETS) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'preset-btn';
      button.textContent = preset.label;
      button.title = '载入样例 ' + preset.key;
      button.onclick = () => loadSampleKey(preset.key);
      presetHost.append(button);
    }
    for (const [inputId] of LIMIT_FIELDS) {
      byId(inputId).addEventListener('input', syncArgumentsFromLimits);
    }
    byId('arguments').addEventListener('input', syncLimitFields);
    select(selected);
    await execute();
  } catch (error) {
    status(error.message, true);
  }
}

byId('run').onclick = execute;
byId('sample').onclick = () => { if (samples) select(selected); };
byId('pin').onclick = () => {
  baseline = current;
  byId('baseline').textContent = '基准 ' + baseline.receipt_id.slice(0, 14);
  controls();
};
byId('download').onclick = () => download(current);
byId('upload').onchange = async event => {
  try {
    const file = event.target.files[0];
    if (!file) return;
    if (file.size > 2000000) throw new Error('凭证超过 2 MB');
    baseline = await request('verify', parseArguments(await file.text()));
    byId('baseline').textContent = '已复算 ' + baseline.receipt_id.slice(0, 14);
    byId('comparison').textContent = '凭证复算通过，可与当前结果对照。';
    controls();
  } catch (error) {
    byId('comparison').textContent = error.message;
  } finally {
    event.target.value = '';
  }
};
byId('compare').onclick = async () => {
  try {
    const data = await request('compare', {left: baseline, right: current});
    byId('comparison').textContent = JSON.stringify(data, null, 2);
  } catch (error) {
    byId('comparison').textContent = error.message;
  }
};
boot();
