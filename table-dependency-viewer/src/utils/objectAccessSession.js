const key='tdv:object-grants:pending';
export function pendingOperation(storage,owner){
  try{
    const saved=JSON.parse(storage.getItem(key));
    if(saved?.owner!==owner)return null;
    const operation_id=saved.operation_id||saved.preview?.operation_id;
    return operation_id?{operation_id,submitted:Boolean(saved.operation_id)}:null;
  }catch{return null;}
}
export function rememberOperation(storage,owner,operation_id){
  try{storage.setItem(key,JSON.stringify({owner,operation_id}));}catch{}
}
export function forgetOperation(storage,owner){
  try{if(JSON.parse(storage.getItem(key))?.owner===owner)storage.removeItem(key);}catch{}
}
export function operationRecovery(status,submitted=false){
  if(status.state==='previewed')return submitted?{...status,state:'ready'}:null;
  if(status.state==='done'&&!status.task_pending&&!status.links_pending)return null;
  if(status.state==='invalid'&&!status.result?.issue&&!status.result?.merge_requests?.length)return null;
  return {...status,state:status.task_pending?'task_pending':status.links_pending?'links_pending':status.state};
}
