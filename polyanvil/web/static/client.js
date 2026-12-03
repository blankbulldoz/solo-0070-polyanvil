export async function request(path, data) {
  const response = await fetch('/anvil/v1/' + path, data === undefined ? {} : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || '请求失败');
  return body;
}
export function download(receipt) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:'application/json'}));
  const link = document.createElement('a');
  link.href=url; link.download='anvil-'+receipt.receipt_id.slice(0,12)+'.json'; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
