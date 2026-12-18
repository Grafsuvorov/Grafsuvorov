import {useEffect,useRef,useState} from 'react';
import {objectGrantsApi as api} from '../api/maintenance.js';
import SuggestionInput from './ui/SuggestionInput.jsx';
import '../style/maintenance.css';
import {pendingOperation,rememberOperation,forgetOperation,operationRecovery} from '../utils/objectAccessSession.js';
const statusLabels={ready:'Можно продолжить',partial:'Публикация не завершена',uncertain:'Создание задачи не подтверждено',processing:'Выполняется',creating_issue:'Создаётся задача',links_pending:'Нужно обновить ссылки',task_pending:'Нужно создать задачу',invalid:'Нужен новый предпросмотр',unknown:'Статус пока неизвестен',issue_rejected:'YouTrack отклонил создание задачи'};
function OperationLinks({result}){
  return <>{result?.issue?.issue_id&&<p><a href={result.issue.link} target="_blank" rel="noreferrer">{result.issue.issue_id}</a></p>}{result?.merge_requests?.map(mr=><p key={mr.project}>{mr.mr_url?<a href={mr.mr_url} target="_blank" rel="noreferrer">{mr.project} → {mr.target_branch||'основная ветка'}</a>:<span>{mr.project}: изменения уже в {mr.target_branch||'основной ветке'}</span>}</p>)}{result?.error&&<p className="page-error">{result.error}</p>}{result?.issue_update_error&&<p className="page-error">{result.issue_update_error}</p>}</>;
}
export default function ObjectGrantsPage({userProfile}){
  const [objects,setObjects]=useState([]),[search,setSearch]=useState(''),[suggestions,setSuggestions]=useState([]);
  const [grantee,setGrantee]=useState(''),[roles,setRoles]=useState([]),[action,setAction]=useState('grant'),[reason,setReason]=useState('');
  const [preview,setPreview]=useState(null),[result,setResult]=useState(null),[state,setState]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [confirmedAbsent,setConfirmedAbsent]=useState(false);
  const [recovery,setRecovery]=useState(null),[checkingStatus,setCheckingStatus]=useState(false);
  const owner=useRef(userProfile?.email);owner.current=userProfile?.email;
  const invalidate=()=>{setPreview(null);setResult(null);setState('');setError('');};
  const refreshRecovery=async(operation_id)=>{
    const requestedOwner=userProfile?.email;setCheckingStatus(true);
    try{
      const status=await api.status(operation_id);
      if(owner.current!==requestedOwner)return;
      const pending=operationRecovery(status,pendingOperation(sessionStorage,requestedOwner)?.submitted);setRecovery(pending);
      if(!pending)forgetOperation(sessionStorage,requestedOwner);
    }catch(err){if(owner.current===requestedOwner){setRecovery({operation_id,state:'unknown'});setError(err.message);}}
    finally{if(owner.current===requestedOwner)setCheckingStatus(false);}
  };
  useEffect(()=>{const pending=pendingOperation(sessionStorage,userProfile?.email);if(pending)refreshRecovery(pending.operation_id);},[userProfile?.email]);
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.objects(search).then(value=>{if(active)setSuggestions(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[search]);
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.roles(grantee).then(value=>{if(active)setRoles(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[grantee]);
  const add=()=>{const object=suggestions.find(item=>`${item.schema_name}.${item.table_name}`===search);if(!object){setError('Выберите таблицу или представление из списка PROD');return;}
    if(!objects.some(item=>item.schema_name===object.schema_name&&item.table_name===object.table_name))setObjects([...objects,object]);setSearch('');invalidate();};
  const check=async()=>{setBusy(true);setError('');try{const value=await api.preview({objects,grantee,action,reason});setPreview(value);setState('previewed');}catch(err){setError(err.message);}finally{setBusy(false);}};
  const reconcile=async(confirm=false)=>{
    setBusy(true);setError('');
    try{const status=await api.reconcile(recovery.operation_id,confirm);setRecovery(operationRecovery(status,true));setConfirmedAbsent(false);}
    catch(err){setError(err.message);}finally{setBusy(false);}
  };
  const runOperation=async(operation_id,recovering=false)=>{
    if(!operation_id)return;
    setBusy(true);setError('');rememberOperation(sessionStorage,userProfile?.email,operation_id);
    try{
      const value=await api.apply(operation_id);
      const next=value.state||(value.error?'partial':'done');
      if(next==='done'){
        forgetOperation(sessionStorage,userProfile?.email);setRecovery(null);setResult(value);setState('done');setPreview(null);
      }else if(recovering){setRecovery({operation_id,state:next,result:value});}
      else{setRecovery({operation_id,state:next,result:value});setPreview(null);setResult(null);setState('');}
    }catch(err){setRecovery({operation_id,state:'unknown'});setPreview(null);setError(err.message+' Операция: '+operation_id);}
    finally{setBusy(false);}
  };
  const apply=()=>{
    if(checkingStatus){setError('Дождитесь проверки статуса предыдущей операции');return;}
    if(recovery&&recovery.state!=='invalid'){setError('Сначала проверьте незавершённую операцию '+recovery.operation_id);return;}
    return runOperation(preview?.operation_id);
  };
  return <div className="maintenance-page"><header className="maintenance-heading"><div><div className="maintenance-eyebrow">ПРАВА ОБЪЕКТОВ · КХД</div><h1>Доступ к данным</h1><p>Выберите объекты и получателя доступа. Приложение создаст задачу с описанием прав и ссылками на MR в основные ветки проектов ETL/dbt.</p></div><span className="maintenance-env">Через MR</span></header>
    {error&&<p className="page-error" role="alert">{error}</p>}
    {recovery&&<section className="cc-surface"><h2>Незавершённая операция</h2><p>Номер: <code>{recovery.operation_id}</code> · Статус: {statusLabels[recovery.state]||'Проверяем'}</p><OperationLinks result={recovery.result}/>{recovery.state==='uncertain'&&<><button type="button" className="btn btn-ghost" disabled={busy||checkingStatus} onClick={()=>reconcile(false)}>{busy?'Проверяем YouTrack…':'Найти задачу в YouTrack'}</button>{recovery.result?.reconciliation?.outcome==='not_found'&&<div><label className="maintenance-confirm"><span><input type="checkbox" checked={confirmedAbsent} disabled={busy} onChange={e=>setConfirmedAbsent(e.target.checked)}/> Проверил YouTrack: задача по этой операции не создана</span></label><button type="button" className="btn btn-ghost" disabled={busy||!confirmedAbsent} onClick={()=>reconcile(true)}>Разрешить повтор создания</button></div>}</>}<div className="maintenance-row-actions">{['ready','partial','task_pending','links_pending','issue_rejected'].includes(recovery.state)&&<button className="btn btn-primary" disabled={busy||checkingStatus} onClick={()=>runOperation(recovery.operation_id,true)}>Продолжить эту операцию</button>}<button className="btn btn-ghost" disabled={busy||checkingStatus} onClick={()=>refreshRecovery(recovery.operation_id)}>{checkingStatus?'Проверяем…':'Обновить статус'}</button></div></section>}

    <section className="cc-surface"><fieldset className="maintenance-fields" disabled={busy}>
      <label className="maintenance-wide"><span>Для каких объектов изменить права</span><div className="maintenance-row-actions"><SuggestionInput aria-label="Объект PROD" disabled={busy} value={search} options={suggestions.map(item=>`${item.schema_name}.${item.table_name}`)} onValueChange={setSearch} placeholder="Начните вводить schema.table"/><button type="button" className="btn btn-ghost" disabled={!search||objects.length>=30} onClick={add}>Выбрать для изменения прав</button></div></label>
      <div className="maintenance-wide">{objects.map((item,index)=><div className="maintenance-toolbar" key={item.schema_name+'.'+item.table_name}><code>{item.schema_name}.{item.table_name}</code><button type="button" className="btn btn-ghost" onClick={()=>{setObjects(objects.filter((_,i)=>i!==index));invalidate();}}>Убрать из запроса</button></div>)}</div>
      <label><span>Пользователь или роль Greenplum *</span><SuggestionInput aria-label="Получатель SELECT" disabled={busy} value={grantee} options={roles} onValueChange={value=>{setGrantee(value);invalidate();}}/></label>
      <label><span>Действие</span><select value={action} onChange={e=>{setAction(e.target.value);invalidate();}}><option value="grant">Выдать SELECT</option><option value="revoke">Забрать SELECT</option></select></label>
      <label className="maintenance-wide"><span>Причина / номер обращения *</span><textarea maxLength={500} value={reason} onChange={e=>{setReason(e.target.value);invalidate();}}/></label>
    </fieldset><p className="muted">Меняется только SELECT для указанного получателя. Прочие права сохраняются. Отзыв удаляет прямое назначение из YAML; применение REVOKE на существующем объекте выполняет релизный процесс.</p>
    <button className="btn btn-primary" disabled={busy||!objects.length||!grantee.trim()||reason.trim().length<5} onClick={check}>{busy?'Проверяем…':'Показать diff прав'}</button></section>
    {preview&&<section className="cc-surface"><h2>Изменения grants · {preview.files.length} файлов</h2>{preview.files.map(file=><details className="maintenance-history" open key={file.repository+file.path}><summary>{file.repository} · {file.path}</summary><pre className="maintenance-diff">{file.diff}</pre></details>)}<button className="btn btn-primary" disabled={busy||checkingStatus||['processing','creating_issue','uncertain','done','invalid'].includes(state)} onClick={apply}>{busy?'Создаём MR и задачу…':state==='done'?'Задача и MR созданы':state==='uncertain'||state==='creating_issue'?'Проверьте создание задачи':state==='links_pending'?'Обновить ссылки в задаче':state==='task_pending'?'Создать задачу для готовых MR':state==='partial'?'Продолжить создание задачи и MR':'Создать задачу и MR'}</button><p className="muted">Операция: {preview.operation_id}</p></section>}
    {result&&<section className="cc-surface"><h2>Задача и merge requests</h2><OperationLinks result={result}/></section>}

  </div>;
}
