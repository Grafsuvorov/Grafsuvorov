import {useEffect,useRef,useState} from 'react';
import {objectGrantsApi as api} from '../api/maintenance.js';
import SuggestionInput from './ui/SuggestionInput.jsx';
import '../style/maintenance.css';

function RecipientInput({value,onChange,disabled,label}){
  const [options,setOptions]=useState([]);
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.roles(value).then(data=>{if(active)setOptions(data.items||[]);}).catch(()=>{if(active)setOptions([]);}),250);return()=>{active=false;clearTimeout(timer);};},[value]);
  return <SuggestionInput aria-label={label} disabled={disabled} value={value} options={options} onValueChange={onChange}/>;
}

function CurrentGrants({schema,table,disabled,pending,onRevoke}){
  const [data,setData]=useState(null),[error,setError]=useState(''),[revision,setRevision]=useState(0);
  useEffect(()=>{let active=true;setData(null);setError('');
    api.current({schema_name:schema,table_name:table}).then(value=>{if(active)setData(value);}).catch(err=>{if(active)setError(err.message);});
    return()=>{active=false;};
  },[schema,table,revision]);
  return <div className="access-current"><div className="maintenance-toolbar"><strong>Текущие права в YAML</strong><button type="button" className="btn btn-ghost" disabled={disabled} onClick={()=>setRevision(value=>value+1)}>Обновить права</button></div>
    <p className="access-current-note">Основные ветки ETL/dbt. Фактические права в базе могут отличаться до deploy.</p>
    {error?<p role="alert" className="page-error">{error}</p>:!data?<p role="status">Загружаем права…</p>:!data.items.length?<p>Права в YAML не указаны</p>:<ul className="access-current-list">{data.items.map(item=><li key={item.grantee}><div><code>{item.grantee}</code><span>{item.privileges.join(', ')} · {item.repositories.join(', ')}</span></div>{item.privileges.includes('SELECT')&&<button type="button" className="btn btn-ghost" disabled={disabled||pending.includes(item.grantee)} onClick={()=>onRevoke(item.grantee)}>{pending.includes(item.grantee)?'Отзыв добавлен':'Отозвать'}</button>}</li>)}</ul>}
  </div>;
}

export default function ObjectGrantsPage(){
  const [rows,setRows]=useState([]),[search,setSearch]=useState(''),[suggestions,setSuggestions]=useState([]);
  const nextRow=useRef(1);
  const [reason,setReason]=useState(''),[direction,setDirection]=useState('');
  const [preview,setPreview]=useState(null),[result,setResult]=useState(null),[state,setState]=useState('');
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  const submitting=useRef(false);
  const deliveryStage=result?.delivery?.stage;
  const deliveryActive=Boolean(deliveryStage&&!['done','failed','paused'].includes(deliveryStage));
  useEffect(()=>{
    if(!deliveryActive||!result?.operation_id)return;
    let active=true,timer;
    const poll=async()=>{try{const value=await api.status(result.operation_id);if(active){setResult(value.result);setError('');}}catch(err){if(active)setError(err.message);}finally{if(active)timer=setTimeout(poll,3000);}};
    timer=setTimeout(poll,1500);return()=>{active=false;clearTimeout(timer);};
  },[deliveryActive,result?.operation_id]);
  const locked=busy||deliveryActive;
  useEffect(()=>{try{sessionStorage.removeItem('tdv:object-grants:pending');}catch{}},[]);
  const invalidate=()=>{setPreview(null);setResult(null);setState('');setError('');};
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.objects(search).then(value=>{if(active)setSuggestions(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[search]);
  const add=()=>{
    const object=suggestions.find(item=>`${item.schema_name}.${item.table_name}`===search);
    if(!object){setError('Выберите таблицу или представление из списка');return;}
    setRows(previous=>[...previous,{schema_name:object.schema_name,table_name:object.table_name,id:nextRow.current++,grantee:'',action:'grant'}]);
    setSearch('');invalidate();
  };
  const revoke=(row,grantee)=>{
    setRows(previous=>{
      const existing=previous.find(item=>item.schema_name===row.schema_name&&item.table_name===row.table_name&&item.grantee===grantee);
      if(existing)return previous.map(item=>item.id===existing.id?{...item,action:'revoke'}:item);
      if(!row.grantee)return previous.map(item=>item.id===row.id?{...item,grantee,action:'revoke'}:item);
      return [...previous,{schema_name:row.schema_name,table_name:row.table_name,id:nextRow.current++,grantee,action:'revoke'}];
    });invalidate();
  };
  const resume=async()=>{if(submitting.current||!result?.operation_id)return;submitting.current=true;setBusy(true);setError('');
    try{await api.deliver(result.operation_id);setResult(previous=>({...previous,delivery:{...previous.delivery,stage:'queued',message:'Продолжаем применение прав'}}));}
    catch(err){setError(err.message);}finally{submitting.current=false;setBusy(false);}
  };
  const check=async()=>{if(submitting.current)return;submitting.current=true;setBusy(true);setError('');
    try{setPreview(await api.preview({changes:rows.map(({id,...row})=>row),reason,direction}));setState('previewed');setResult(null);}
    catch(err){setError(err.message);}finally{submitting.current=false;setBusy(false);}
  };
  const create=async()=>{if(submitting.current||!preview)return;submitting.current=true;setBusy(true);setError('');
    try{const value=await api.apply(preview.operation_id);setResult(value);setState(value.state||(value.error?'partial':'done'));if(!value.error&&!value.issue_update_error)setPreview(null);}
    catch(err){setError(err.message);}finally{submitting.current=false;setBusy(false);}
  };
  return <div className="maintenance-page">
    <header className="maintenance-heading"><div><h1>Доступ к данным</h1><p>Выберите получателей или отзовите текущий доступ. После создания задачи приложение примет MR в ETL, выполнит deploy ETL и запустит применение прав. В dbt создаётся MR для ручного мерджа.</p></div></header>
    {error&&<p className="page-error" role="alert">{error}</p>}
    <section className="cc-surface"><fieldset className="maintenance-fields" disabled={locked}>
      <label className="maintenance-wide"><span>Для каких объектов изменить права</span><div className="maintenance-row-actions"><SuggestionInput aria-label="Объект PROD" disabled={busy} value={search} options={suggestions.map(item=>`${item.schema_name}.${item.table_name}`)} onValueChange={setSearch} placeholder="Начните вводить schema.table"/><button type="button" className="btn btn-ghost" disabled={!search||rows.length>=60} onClick={add}>Выбрать</button></div></label>
      <div className="maintenance-wide">{rows.map((row,index)=><section className="cc-surface" key={row.id} style={{marginTop:12,padding:16}}>
        <div className="maintenance-toolbar"><strong>Объект {index+1} · <code>{row.schema_name}.{row.table_name}</code></strong><button type="button" className="btn btn-ghost" onClick={()=>{setRows(previous=>previous.filter(item=>item.id!==row.id));invalidate();}}>Убрать строку</button></div>
        <div className="maintenance-fields">
          <label><span>Пользователь или роль *</span><RecipientInput label={`Получатель объекта ${index+1}`} disabled={busy} value={row.grantee} onChange={value=>{setRows(previous=>previous.map(item=>item.id===row.id?{...item,grantee:value}:item));invalidate();}}/></label>
          <label><span>Действие</span><select aria-label={`Действие объекта ${index+1}`} value={row.action} onChange={event=>{const value=event.target.value;setRows(previous=>previous.map(item=>item.id===row.id?{...item,action:value}:item));invalidate();}}><option value="grant">Предоставить доступ на чтение</option><option value="revoke">Отозвать доступ на чтение</option></select></label>
        </div><button type="button" className="btn btn-ghost" disabled={rows.length>=60} onClick={()=>{setRows(previous=>[...previous,{...row,id:nextRow.current++,grantee:''}]);invalidate();}}>Ещё получатель для этого объекта</button>
        {rows.findIndex(item=>item.schema_name===row.schema_name&&item.table_name===row.table_name)===index&&<CurrentGrants schema={row.schema_name} table={row.table_name} disabled={locked||rows.length>=60} pending={rows.filter(item=>item.schema_name===row.schema_name&&item.table_name===row.table_name&&item.action==='revoke').map(item=>item.grantee)} onRevoke={grantee=>revoke(row,grantee)}/>}
      </section>)}</div>
      <label className="maintenance-wide"><span>Дашборд КХД/Направление *</span><input value={direction} maxLength={500} onChange={e=>{setDirection(e.target.value);invalidate();}}/></label>
      <label className="maintenance-wide"><span>Описание / причина *</span><textarea maxLength={500} value={reason} onChange={e=>{setReason(e.target.value);invalidate();}}/></label>
    </fieldset><button className="btn btn-primary" disabled={locked||!rows.length||rows.some(row=>!row.grantee.trim())||!direction.trim()||reason.trim().length<5} onClick={check}>{busy?'Проверяем…':'Проверить изменения'}</button></section>
    {preview&&<section className="cc-surface"><h2>Изменения YAML</h2>{preview.files.map(file=><details className="maintenance-history" open key={file.repository+file.path}><summary>{file.repository} · {file.path}</summary><pre className="maintenance-diff">{file.diff}</pre></details>)}<button className="btn btn-primary" disabled={busy||['processing','creating_issue','uncertain','done','invalid'].includes(state)} onClick={create}>{busy?'Создаём задачу и MR…':state==='partial'?'Повторить публикацию MR':state==='links_pending'?'Обновить ссылки в задаче':'Создать задачу'}</button></section>}
    {result&&<section className="cc-surface"><h2>Результат</h2>{result.issue?.issue_id&&<p><a href={result.issue.link} target="_blank" rel="noreferrer">{result.issue.issue_id}</a></p>}{result.merge_requests?.map(mr=><p key={mr.project}>{mr.mr_url?<a href={mr.mr_url} target="_blank" rel="noreferrer">{mr.project} → {mr.target_branch||'основная ветка'}</a>:<span>{mr.project}: изменения уже внесены</span>}</p>)}{result.error&&<p className="page-error">{result.error}</p>}{result.issue_update_error&&<p className="page-error">{result.issue_update_error}</p>}</section>}
    {result?.delivery&&<section className="cc-surface" aria-live="polite"><h2>Применение прав</h2><p role="status">{deliveryActive?'⏳ ':deliveryStage==='done'?'✓ ':''}{result.delivery.message}</p>
      {result.delivery.pipeline_url&&<p><a href={result.delivery.pipeline_url} target="_blank" rel="noreferrer">Pipeline ETL</a></p>}
      {result.delivery.dag_run_id&&<p><a href={result.delivery.dag_url} target="_blank" rel="noreferrer">{result.delivery.dag_id}</a> · {result.delivery.dag_state}</p>}
      {['failed','paused'].includes(deliveryStage)&&<button type="button" className="btn btn-ghost" disabled={busy} onClick={resume}>Продолжить применение</button>}
    </section>}
  </div>;
}
