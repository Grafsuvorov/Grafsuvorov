import {useEffect,useRef,useState} from 'react';
import {objectGrantsApi as api} from '../api/maintenance.js';
import SuggestionInput from './ui/SuggestionInput.jsx';
import '../style/maintenance.css';

export default function ObjectGrantsPage(){
  const [objects,setObjects]=useState([]),[search,setSearch]=useState(''),[suggestions,setSuggestions]=useState([]);
  const [grantee,setGrantee]=useState(''),[roles,setRoles]=useState([]),[action,setAction]=useState('grant');
  const [reason,setReason]=useState(''),[direction,setDirection]=useState('');
  const [preview,setPreview]=useState(null),[result,setResult]=useState(null),[state,setState]=useState('');
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  const submitting=useRef(false);
  // Old drafts must never reopen or block a fresh request.
  useEffect(()=>{try{sessionStorage.removeItem('tdv:object-grants:pending');}catch{}},[]);
  const invalidate=()=>{setPreview(null);setResult(null);setState('');setError('');};
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.objects(search).then(value=>{if(active)setSuggestions(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[search]);
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.roles(grantee).then(value=>{if(active)setRoles(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[grantee]);
  const add=()=>{
    const object=suggestions.find(item=>`${item.schema_name}.${item.table_name}`===search);
    if(!object){setError('Выберите таблицу или представление из списка');return;}
    if(!objects.some(item=>item.schema_name===object.schema_name&&item.table_name===object.table_name))setObjects([...objects,object]);
    setSearch('');invalidate();
  };
  const check=async()=>{if(submitting.current)return;submitting.current=true;setBusy(true);setError('');
    try{setPreview(await api.preview({objects,grantee,action,reason,direction}));setState('previewed');setResult(null);}
    catch(err){setError(err.message);}finally{submitting.current=false;setBusy(false);}
  };
  const create=async()=>{if(submitting.current||!preview)return;submitting.current=true;setBusy(true);setError('');
    try{const value=await api.apply(preview.operation_id);setResult(value);setState(value.state||(value.error?'partial':'done'));if(!value.error&&!value.issue_update_error)setPreview(null);}
    catch(err){setError(err.message);}finally{submitting.current=false;setBusy(false);}
  };
  return <div className="maintenance-page">
    <header className="maintenance-heading"><div><h1>Доступ к данным</h1><p>Выберите объекты, получателя и действие. Проверьте изменения YAML и создайте задачу.</p></div></header>
    {error&&<p className="page-error" role="alert">{error}</p>}
    <section className="cc-surface"><fieldset className="maintenance-fields" disabled={busy}>
      <label className="maintenance-wide"><span>Для каких объектов изменить права</span><div className="maintenance-row-actions"><SuggestionInput aria-label="Объект PROD" disabled={busy} value={search} options={suggestions.map(item=>`${item.schema_name}.${item.table_name}`)} onValueChange={setSearch} placeholder="Начните вводить schema.table"/><button type="button" className="btn btn-ghost" disabled={!search||objects.length>=30} onClick={add}>Выбрать</button></div></label>
      <div className="maintenance-wide">{objects.map((item,index)=><div className="maintenance-toolbar" key={item.schema_name+'.'+item.table_name}><code>{item.schema_name}.{item.table_name}</code><button type="button" className="btn btn-ghost" onClick={()=>{setObjects(objects.filter((_,i)=>i!==index));invalidate();}}>Убрать</button></div>)}</div>
      <label><span>Пользователь или роль *</span><SuggestionInput aria-label="Получатель SELECT" disabled={busy} value={grantee} options={roles} onValueChange={value=>{setGrantee(value);invalidate();}}/></label>
      <label><span>Действие</span><select value={action} onChange={e=>{setAction(e.target.value);invalidate();}}><option value="grant">Предоставить доступ на чтение</option><option value="revoke">Отозвать доступ на чтение</option></select></label>
      <label className="maintenance-wide"><span>Дашборд КХД/Направление *</span><input value={direction} maxLength={500} onChange={e=>{setDirection(e.target.value);invalidate();}}/></label>
      <label className="maintenance-wide"><span>Описание / причина *</span><textarea maxLength={500} value={reason} onChange={e=>{setReason(e.target.value);invalidate();}}/></label>
    </fieldset><button className="btn btn-primary" disabled={busy||!objects.length||!grantee.trim()||!direction.trim()||reason.trim().length<5} onClick={check}>{busy?'Проверяем…':'Проверить изменения'}</button></section>
    {preview&&<section className="cc-surface"><h2>Изменения YAML</h2>{preview.files.map(file=><details className="maintenance-history" open key={file.repository+file.path}><summary>{file.repository} · {file.path}</summary><pre className="maintenance-diff">{file.diff}</pre></details>)}<button className="btn btn-primary" disabled={busy||['processing','creating_issue','uncertain','done','invalid'].includes(state)} onClick={create}>{busy?'Создаём задачу и MR…':state==='partial'?'Повторить публикацию MR':state==='links_pending'?'Обновить ссылки в задаче':'Создать задачу'}</button></section>}
    {result&&<section className="cc-surface"><h2>Результат</h2>{result.issue?.issue_id&&<p><a href={result.issue.link} target="_blank" rel="noreferrer">{result.issue.issue_id}</a></p>}{result.merge_requests?.map(mr=><p key={mr.project}>{mr.mr_url?<a href={mr.mr_url} target="_blank" rel="noreferrer">{mr.project} → {mr.target_branch||'основная ветка'}</a>:<span>{mr.project}: изменения уже внесены</span>}</p>)}{result.error&&<p className="page-error">{result.error}</p>}{result.issue_update_error&&<p className="page-error">{result.issue_update_error}</p>}</section>}
  </div>;
}
