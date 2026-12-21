import {useEffect,useRef,useState} from 'react';
import {objectGrantsApi as api} from '../api/maintenance.js';
import SuggestionInput from './ui/SuggestionInput.jsx';
import '../style/maintenance.css';

function RecipientInput({value,onChange,disabled,label}){
  const [options,setOptions]=useState([]);
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.roles(value).then(data=>{if(active)setOptions(data.items||[]);}).catch(()=>{if(active)setOptions([]);}),250);return()=>{active=false;clearTimeout(timer);};},[value]);
  return <SuggestionInput aria-label={label} disabled={disabled} value={value} options={options} onValueChange={onChange}/>;
}

export default function ObjectGrantsPage(){
  const [rows,setRows]=useState([]),[search,setSearch]=useState(''),[suggestions,setSuggestions]=useState([]);
  const nextRow=useRef(1);
  const [reason,setReason]=useState(''),[direction,setDirection]=useState('');
  const [preview,setPreview]=useState(null),[result,setResult]=useState(null),[state,setState]=useState('');
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  const submitting=useRef(false);
  useEffect(()=>{try{sessionStorage.removeItem('tdv:object-grants:pending');}catch{}},[]);
  const invalidate=()=>{setPreview(null);setResult(null);setState('');setError('');};
  useEffect(()=>{let active=true;const timer=setTimeout(()=>api.objects(search).then(value=>{if(active)setSuggestions(value.items||[]);}).catch(err=>{if(active)setError(err.message);}),250);return()=>{active=false;clearTimeout(timer);};},[search]);
  const add=()=>{
    const object=suggestions.find(item=>`${item.schema_name}.${item.table_name}`===search);
    if(!object){setError('Выберите таблицу или представление из списка');return;}
    setRows(previous=>[...previous,{schema_name:object.schema_name,table_name:object.table_name,id:nextRow.current++,grantee:'',action:'grant'}]);
    setSearch('');invalidate();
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
    <header className="maintenance-heading"><div><h1>Доступ к данным</h1><p>Для каждого объекта укажите получателя и действие. Проверьте изменения YAML и создайте задачу.</p></div></header>
    {error&&<p className="page-error" role="alert">{error}</p>}
    <section className="cc-surface"><fieldset className="maintenance-fields" disabled={busy}>
      <label className="maintenance-wide"><span>Для каких объектов изменить права</span><div className="maintenance-row-actions"><SuggestionInput aria-label="Объект PROD" disabled={busy} value={search} options={suggestions.map(item=>`${item.schema_name}.${item.table_name}`)} onValueChange={setSearch} placeholder="Начните вводить schema.table"/><button type="button" className="btn btn-ghost" disabled={!search||rows.length>=60} onClick={add}>Выбрать</button></div></label>
      <div className="maintenance-wide">{rows.map((row,index)=><section className="cc-surface" key={row.id} style={{marginTop:12,padding:16}}>
        <div className="maintenance-toolbar"><strong>Объект {index+1} · <code>{row.schema_name}.{row.table_name}</code></strong><button type="button" className="btn btn-ghost" onClick={()=>{setRows(previous=>previous.filter(item=>item.id!==row.id));invalidate();}}>Убрать строку</button></div>
        <div className="maintenance-fields">
          <label><span>Пользователь или роль *</span><RecipientInput label={`Получатель объекта ${index+1}`} disabled={busy} value={row.grantee} onChange={value=>{setRows(previous=>previous.map(item=>item.id===row.id?{...item,grantee:value}:item));invalidate();}}/></label>
          <label><span>Действие</span><select aria-label={`Действие объекта ${index+1}`} value={row.action} onChange={event=>{const value=event.target.value;setRows(previous=>previous.map(item=>item.id===row.id?{...item,action:value}:item));invalidate();}}><option value="grant">Предоставить доступ на чтение</option><option value="revoke">Отозвать доступ на чтение</option></select></label>
        </div><button type="button" className="btn btn-ghost" disabled={rows.length>=60} onClick={()=>{setRows(previous=>[...previous,{...row,id:nextRow.current++,grantee:''}]);invalidate();}}>Ещё получатель для этого объекта</button>
      </section>)}</div>
      <label className="maintenance-wide"><span>Дашборд КХД/Направление *</span><input value={direction} maxLength={500} onChange={e=>{setDirection(e.target.value);invalidate();}}/></label>
      <label className="maintenance-wide"><span>Описание / причина *</span><textarea maxLength={500} value={reason} onChange={e=>{setReason(e.target.value);invalidate();}}/></label>
    </fieldset><button className="btn btn-primary" disabled={busy||!rows.length||rows.some(row=>!row.grantee.trim())||!direction.trim()||reason.trim().length<5} onClick={check}>{busy?'Проверяем…':'Проверить изменения'}</button></section>
    {preview&&<section className="cc-surface"><h2>Изменения YAML</h2>{preview.files.map(file=><details className="maintenance-history" open key={file.repository+file.path}><summary>{file.repository} · {file.path}</summary><pre className="maintenance-diff">{file.diff}</pre></details>)}<button className="btn btn-primary" disabled={busy||['processing','creating_issue','uncertain','done','invalid'].includes(state)} onClick={create}>{busy?'Создаём задачу и MR…':state==='partial'?'Повторить публикацию MR':state==='links_pending'?'Обновить ссылки в задаче':'Создать задачу'}</button></section>}
    {result&&<section className="cc-surface"><h2>Результат</h2>{result.issue?.issue_id&&<p><a href={result.issue.link} target="_blank" rel="noreferrer">{result.issue.issue_id}</a></p>}{result.merge_requests?.map(mr=><p key={mr.project}>{mr.mr_url?<a href={mr.mr_url} target="_blank" rel="noreferrer">{mr.project} → {mr.target_branch||'основная ветка'}</a>:<span>{mr.project}: изменения уже внесены</span>}</p>)}{result.error&&<p className="page-error">{result.error}</p>}{result.issue_update_error&&<p className="page-error">{result.issue_update_error}</p>}</section>}
  </div>;
}
