import {request, download} from './client.js';
import {render} from './render.js';

const byId = id => document.getElementById(id);
const labels = {
  normalize: '标准化', arithmetic: '加减乘', divide: '带余除法',
  gcd: '扩展公因式', evaluate: '多点求值', evaluate_batch: '分组批次求值',
  interpolate: '点值插值',
  multiplicity: '重因子判定', power: '余式幂', crt: '互素模合并'
};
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

function select(operation) {
  selected = operation;
  for (const button of byId('operations').children) {
    button.classList.toggle('active', button.dataset.operation === operation);
  }
  const item = samples[operation];
  byId('prime').value = item.p;
  byId('arguments').value = JSON.stringify(item.arguments, null, 2);
  status('样例已载入');
}

function show(receipt) {
  current = receipt;
  byId('identity').textContent = '凭证 ' + receipt.receipt_id.slice(0, 14);
  render(receipt.result, byId('result'));
  controls();
}

async function execute() {
  if (running || !samples) return;
  running = true;
  byId('run').disabled = true;
  try {
    const sample = samples[selected];
    const receipt = await request('run', {
      p: Number(byId('prime').value), operation: sample.operation,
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
