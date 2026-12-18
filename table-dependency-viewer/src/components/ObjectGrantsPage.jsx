import {useEffect,useState} from 'react';
import {objectGrantsApi as api} from '../api/maintenance.js';
import SuggestionInput from './ui/SuggestionInput.jsx';
import '../style/maintenance.css';
const storage='tdv:object-grants:pending';
function saved(owner){try{const value=JSON.parse(sessionStorage.getItem(storage));return value?.owner===owner?value:null;}catch{return null;}}
export default function ObjectGrantsPage({userProfile}){
  const [initial]=useState(()=>saved(userProfile?.email));
  const [objects,setObjects]=useState(initial?.objects||[]),[search,setSearch]=useState(''),[suggestions,setSuggestions]=useState([]);
  const [grantee,setGrantee]=useState(initial?.grantee||''),[roles,setRoles]=useState([]),[action,setAction]=useState(initial?.action||'grant'),[reason,setReason]=useState(initial?.reason||'');
  const [preview,setPreview]=useState(initial?.preview||null),[result,setResult]=useState(null),[state,setState]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const invalidate=()=>{setPreview(null);setResult(null);setState('');setError('');try{sessionStorage.removeItem(storage);}catch{}};
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.objects(search).then(value=>{if(active)setSuggestions(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[search]);
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.roles(grantee).then(value=>{if(active)setRoles(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[grantee]);
  useEffect(()=>{if(initial?.preview?.operation_id)api.status(initial.preview.operation_id).then(value=>{setState(value.task_pending?'task_pending':value.state);setResult(value.result);}).catch(err=>setError(err.message));},[initial]);
  const add=()=>{const object=suggestions.find(item=>`${item.schema_name}.${item.table_name}`===search);if(!object){setError('Выберите таблицу или представление из списка PROD');return;}
    if(!objects.some(item=>item.schema_name===object.schema_name&&item.table_name===object.table_name))setObjects([...objects,object]);setSearch('');invalidate();};
  const check=async()=>{setBusy(true);setError('');try{const value=await api.preview({objects,grantee,action,reason});setPreview(value);setState('previewed');try{sessionStorage.setItem(storage,JSON.stringify({owner:userProfile?.email,objects,grantee,action,reason,preview:value}));}catch{}}catch(err){setError(err.message);}finally{setBusy(false);}};
  const apply=async()=>{setBusy(true);setError('');try{const value=await api.apply(preview.operation_id);setResult(value);setState(value.state||(value.error?'partial':'done'));}catch(err){setError(err.message+' Операция: '+preview.operation_id);}finally{setBusy(false);}};
  return <div className="maintenance-page"><header className="maintenance-heading"><div><div className="maintenance-eyebrow">ПРАВА ОБЪЕКТОВ · КХД</div><h1>Доступ к данным</h1><p>Выберите объекты и получателя доступа. Приложение создаст задачу с описанием прав и ссылками на MR в master проектов ETL/dbt.</p></div><span className="maintenance-env">Через MR</span></header>
    {error&&<p className="page-error" role="alert">{error}</p>}
    <section className="cc-surface"><fieldset className="maintenance-fields" disabled={busy}>
      <label className="maintenance-wide"><span>Для каких объектов изменить права</span><div className="maintenance-row-actions"><SuggestionInput aria-label="Объект PROD" disabled={busy} value={search} options={suggestions.map(item=>`${item.schema_name}.${item.table_name}`)} onValueChange={setSearch} placeholder="Начните вводить schema.table"/><button type="button" className="btn btn-ghost" disabled={!search||objects.length>=30} onClick={add}>Выбрать для изменения прав</button></div></label>
      <div className="maintenance-wide">{objects.map((item,index)=><div className="maintenance-toolbar" key={item.schema_name+'.'+item.table_name}><code>{item.schema_name}.{item.table_name}</code><button type="button" className="btn btn-ghost" onClick={()=>{setObjects(objects.filter((_,i)=>i!==index));invalidate();}}>Убрать из запроса</button></div>)}</div>
      <label><span>Пользователь или роль Greenplum *</span><SuggestionInput aria-label="Получатель SELECT" disabled={busy} value={grantee} options={roles} onValueChange={value=>{setGrantee(value);invalidate();}}/></label>
      <label><span>Действие</span><select value={action} onChange={e=>{setAction(e.target.value);invalidate();}}><option value="grant">Выдать SELECT</option><option value="revoke">Забрать SELECT</option></select></label>
      <label className="maintenance-wide"><span>Причина / номер обращения *</span><textarea maxLength={500} value={reason} onChange={e=>{setReason(e.target.value);invalidate();}}/></label>
    </fieldset><p className="muted">Меняется только SELECT для указанного получателя. Прочие права сохраняются. Отзыв удаляет прямое назначение из YAML; применение REVOKE на существующем объекте выполняет релизный процесс.</p>
    <button className="btn btn-primary" disabled={busy||!objects.length||!grantee.trim()||reason.trim().length<5} onClick={check}>{busy?'Проверяем…':'Показать diff прав'}</button></section>
    {preview&&<section className="cc-surface"><h2>Изменения grants · {preview.files.length} файлов</h2>{preview.files.map(file=><details className="maintenance-history" open key={file.repository+file.path}><summary>{file.repository} · {file.path}</summary><pre className="maintenance-diff">{file.diff}</pre></details>)}<button className="btn btn-primary" disabled={busy||['processing','creating_issue','uncertain','done','invalid'].includes(state)} onClick={apply}>{busy?'Создаём MR и задачу…':state==='done'?'Задача и MR созданы':state==='uncertain'||state==='creating_issue'?'Проверьте создание задачи':state==='task_pending'?'Создать задачу для готовых MR':state==='partial'?'Продолжить создание задачи и MR':'Создать задачу и MR'}</button><p className="muted">Операция: {preview.operation_id}</p></section>}
    {result&&<section className="cc-surface"><h2>Задача и merge requests</h2>{result.issue?.issue_id&&<p><a href={result.issue.link} target="_blank" rel="noreferrer">{result.issue.issue_id}</a></p>}{result.merge_requests?.map(mr=><p key={mr.project}>{mr.mr_url?<a href={mr.mr_url} target="_blank" rel="noreferrer">{mr.project} → master</a>:<span>{mr.project}: изменения уже в master</span>}</p>)}{result.error&&<p className="page-error">{result.error}</p>}</section>}
  </div>;
}
