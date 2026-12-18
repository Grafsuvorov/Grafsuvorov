import { useEffect, useRef, useState } from 'react';
import { supportApi, supportOperationId } from '../api/maintenance.js';
import '../style/maintenance.css';
import SuggestionInput from './ui/SuggestionInput.jsx';
const userLabels = { ad_user: 'Пользователь AD', role: 'Роль BI', role_descr: 'Описание', timestamp: 'Дата', is_deleted: 'Удалён' };
const shown = (v) => v == null ? '—' : typeof v === 'boolean' ? (v ? 'Да' : 'Нет') : String(v);
const fresh = (roles=false) => roles?({role:'',unit_id:'',rls_type:'',dt_created:new Date().toLocaleDateString('sv-SE'),source_system:'0'}):({ ad_user: '', role: '', role_descr: '', timestamp: new Date().toLocaleDateString('sv-SE'), is_deleted: false });
const storageKey='tdv:support:pending';
const restoreStorageKey='tdv:support:restore';
function storedRestore(owner){try{const value=JSON.parse(sessionStorage.getItem(restoreStorageKey));return value?.owner===owner&&value.environment==='PROD'?value.plan:null;}catch{return null;}}
function storeRestore(owner,plan){try{if(plan)sessionStorage.setItem(restoreStorageKey,JSON.stringify({owner,plan,environment:'PROD'}));else sessionStorage.removeItem(restoreStorageKey);}catch{}}
function store(value){try{if(value)sessionStorage.setItem(storageKey,JSON.stringify(value));else sessionStorage.removeItem(storageKey);}catch{}}
function pending(owner) { try { const v=JSON.parse(sessionStorage.getItem(storageKey));return v?.owner===owner&&v.environment==='PROD'?{edit:v.edit,table:v.table||'bi-users'}:null; } catch{return null;} }
export default function SupportPage({ userProfile }) {
  const [tables,setTables]=useState([]),[table,setTable]=useState(()=>pending(userProfile?.email)?.table||storedRestore(userProfile?.email)?.table_id||'bi-users');
  const [rows,setRows]=useState([]),[history,setHistory]=useState([]),[tab,setTab]=useState('rows');
  const [search,setSearch]=useState(''),[query,setQuery]=useState(''),[offset,setOffset]=useState(0),[more,setMore]=useState(false);
  const [savedPending]=useState(()=>pending(userProfile?.email));
  const [edit,setEdit]=useState(savedPending?.edit||null),[preview,setPreview]=useState(null),[confirmation,setConfirmation]=useState('');
  const [loading,setLoading]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[version,setVersion]=useState(0);
  const [backup,setBackup]=useState(null),[restorePlan,setRestorePlan]=useState(()=>storedRestore(userProfile?.email)),[restoreConfirmation,setRestoreConfirmation]=useState('');
  const [checkAttempted,setCheckAttempted]=useState(false);
  const editFields=useRef(null);
  const config=tables.find(item=>item.id===table);
  const isRoles=config?.kind==='roles';
  const labels=config?.fields||userLabels;
  const fixed=isRoles?'role':'ad_user';
  const required=isRoles?['role','source_system']:['ad_user','role'];

  const editIssues=edit?[
    !isRoles&&!edit.after.ad_user?.trim()&&{field:'ad_user',message:'Укажите пользователя AD.'},
    !edit.after.role?.trim()&&{field:'role',message:'Укажите роль BI: выберите подсказку или введите вручную.'},
    (edit.additional_roles || []).some(role=>!role.trim())&&{field:'additional-role-0',message:'Заполните дополнительные роли или удалите пустые строки.'},
    new Set([edit.after.role, ...(edit.additional_roles || [])].map(role=>(role||'').trim())).size < 1+(edit.additional_roles || []).length&&{field:'role',message:'Одна роль указана несколько раз.'},
    isRoles&&!edit.after.source_system?.trim()&&{field:'source_system',message:'Укажите систему-источник.'},
    edit.reason.trim().length<5&&{field:'reason',message:'Укажите причину изменения — минимум 5 символов без пробелов по краям.'},
  ].filter(Boolean):[];
  const sequence=useRef(0);
  useEffect(()=>{supportApi.tables().then(v=>setTables(v.items||[])).catch(e=>setError(e.message));},[]);
  useEffect(()=>{const id=++sequence.current;setLoading(true);setError('');
    const request=tab==='backup'?supportApi.backup(table):tab==='history'?supportApi.history(table):supportApi.rows(table,{search:query,offset});
    request.then(v=>{if(id!==sequence.current)return;if(tab==='backup')setBackup(v);else if(tab==='history')setHistory(v.items||[]);else{setRows(v.items||[]);setMore(v.has_more);}})
      .catch(e=>{if(id===sequence.current)setError(e.message);}).finally(()=>{if(id===sequence.current)setLoading(false);});
    return()=>{sequence.current++;};
  },[table,query,offset,tab,version]);
  const open=(row=null,deleted,addRoles=false)=>{setCheckAttempted(false);setTab('rows');setEdit({action:row&&!addRoles?'update':'insert',before:addRoles?null:row,additional_roles:[],after:addRoles?{...fresh(),ad_user:row.ad_user,role_descr:row.role_descr||''}:row?{...row,...(isRoles?{}:{is_deleted:row.is_deleted??false,...(deleted===undefined?{}:{is_deleted:deleted})})}:fresh(isRoles),reason:'',operation_id:supportOperationId()});setPreview(null);setConfirmation('');setError('');setNotice('');};
  const change=(name,value)=>{setEdit(v=>({...v,after:{...v.after,[name]:value},operation_id:supportOperationId()}));setPreview(null);setConfirmation('');};
  const changeRoles=(roles)=>{setEdit(v=>({...v,additional_roles:roles,operation_id:supportOperationId()}));setPreview(null);setConfirmation('');};
  const check=async()=>{setCheckAttempted(true);setError('');if(editIssues.length){editFields.current?.querySelector(`[name="${editIssues[0].field}"]`)?.focus();return;}setBusy(true);try{setPreview(await supportApi.preview(table,edit));}catch(e){setError(e.message);}finally{setBusy(false);}};
  const save=async()=>{setBusy(true);setError('');const body={...edit,confirmation};
    store({owner:userProfile?.email,edit,table,environment:'PROD'});
    try{const response=await supportApi.apply(table,body);setNotice(`Изменение сохранено${response.replayed?' ранее':''}. Операция: ${response.operation_id}`);store(null);setEdit(null);setPreview(null);setVersion(v=>v+1);}
    catch(e){setError(e.message+' При повторе сохраните этот номер операции: '+edit.operation_id);}finally{setBusy(false);}};
  const restoreBackup=async()=>{
    const plan={...restorePlan,attempted:true};setRestorePlan(plan);storeRestore(userProfile?.email,plan);setBusy(true);setError('');
    try{const response=await supportApi.restore(table,{operation_id:plan.operation_id,backup_hash:plan.backup_hash,current_hash:plan.current_hash,reason:plan.reason,confirmation:restoreConfirmation});
      setNotice(`Таблица восстановлена${response.replayed?' ранее':''}. Операция: ${response.operation_id}. Состояние до восстановления сохранено в бэкап.`);
      setRestorePlan(null);storeRestore(userProfile?.email,null);setRestoreConfirmation('');setVersion(v=>v+1);
    }catch(e){setError(e.message+' Номер операции восстановления: '+plan.operation_id);}finally{setBusy(false);}
  };
  return <div className="maintenance-page">
    <header className="maintenance-heading"><div><div className="maintenance-eyebrow">ПОДДЕРЖКА · PROD GREENPLUM</div><h1>Работа со справочниками</h1><p>Выберите таблицу, проверьте изменение и подтвердите сохранение. Каждое изменение попадёт в журнал.</p></div><span className="maintenance-env">PROD</span></header>
    <div className="maintenance-catalog">{tables.map(t=><button type="button" className={`maintenance-table-card ${table===t.id?'selected':''}`} disabled={busy} key={t.id} onClick={()=>{setTable(t.id);setEdit(null);setPreview(null);setOffset(0);setRows([]);setHistory([]);setBackup(null);setRestorePlan(null);setError('');setNotice('');}}><strong>{t.title}</strong><span>{t.name}</span><small>{t.description}</small></button>)}</div>
    <div className="maintenance-toolbar"><div className="maintenance-tabs"><button disabled={busy} className={tab==='rows'?'active':''} onClick={()=>setTab('rows')}>Записи</button><button disabled={busy} className={tab==='history'?'active':''} onClick={()=>setTab('history')}>История изменений</button><button disabled={busy} className={tab==='backup'?'active':''} onClick={()=>{setTab('backup');setEdit(null);setPreview(null);}}>Бэкап и восстановление</button></div><button className="btn btn-primary" disabled={busy||!config} onClick={()=>open()}>+ Добавить запись</button></div>
    {notice&&<p className="maintenance-success" role="status">{notice}</p>}{error&&<p className="page-error" role="alert">{error}</p>}
    {edit&&<section className="cc-surface maintenance-editor" aria-label="Редактирование записи"><div className="maintenance-toolbar"><h2>{edit.action==='insert'?(isRoles?'Новая запись роли':'Добавление ролей пользователю'):'Изменение записи'}</h2><button className="btn btn-ghost" disabled={busy} onClick={()=>{setEdit(null);setPreview(null);}}>Закрыть</button></div>
      {savedPending&&<p className="muted">Сохранение могло завершиться до обновления страницы. Проверьте историю по номеру операции перед новым изменением.</p>}
      <fieldset ref={editFields} disabled={busy} className="maintenance-fields">
        {Object.entries(labels).map(([key,label])=><label key={key}><span>{label}{required.includes(key)?' *':''}</span>{key==='is_deleted'?<select value={String(edit.after[key]??false)} onChange={e=>change(key,e.target.value==='true')}><option value="false">Нет · активен</option><option value="true">Да · отключён</option></select>:key==='role'?<SuggestionInput disabled={busy||(isRoles&&edit.action==='update')} name={key} aria-label={label} options={[...new Set(rows.map(row=>row.role).filter(Boolean))]} value={edit.after[key]??''} maxLength={500} aria-invalid={checkAttempted&&editIssues.some(issue=>issue.field===key)} onValueChange={value=>change(key,value||null)}/>:<input name={key} aria-invalid={checkAttempted&&editIssues.some(issue=>issue.field===key)} aria-describedby={checkAttempted&&editIssues.some(issue=>issue.field===key)?'support-edit-validation':undefined} disabled={key===fixed&&edit.action==='update'} type={['timestamp','dt_created'].includes(key)?'date':'text'} maxLength={500} value={edit.after[key]??''} onChange={e=>change(key,e.target.value||null)}/> }</label>)}
        {edit.action==='insert'&&!isRoles&&<div className="maintenance-wide support-extra-roles">
          {(edit.additional_roles||[]).map((role,index)=><div className="support-role-row" key={index}>
            <label><span>Роль BI {index+2} *</span><SuggestionInput name={`additional-role-${index}`} aria-label={`Роль BI ${index+2}`} disabled={busy} options={[...new Set(rows.map(row=>row.role).filter(Boolean))]} value={role} maxLength={500} onValueChange={value=>changeRoles(edit.additional_roles.map((old,i)=>i===index?value:old))}/></label>
            <button type="button" className="btn btn-ghost" aria-label={`Удалить роль ${index+2}`} onClick={()=>changeRoles(edit.additional_roles.filter((_,i)=>i!==index))}>Убрать</button>
          </div>)}
          <button type="button" className="btn btn-ghost" disabled={(edit.additional_roles||[]).length>=19} onClick={()=>changeRoles([...(edit.additional_roles||[]),''])}>+ Ещё роль</button>
          <small>Каждая роль сохранится отдельной строкой. Описание, дата и признак удаления общие для выбранных ролей.</small>
        </div>}
        <label className="maintenance-wide"><span>Причина изменения *</span><textarea name="reason" aria-invalid={checkAttempted&&editIssues.some(issue=>issue.field==='reason')} aria-describedby="support-reason-hint" maxLength={500} value={edit.reason} placeholder="Например: заявка 123 — выдать доступ BI" onChange={e=>{setEdit(v=>({...v,reason:e.target.value,operation_id:supportOperationId()}));setPreview(null);setConfirmation('');}}/><small id="support-reason-hint">Обязательное поле, минимум 5 символов без пробелов по краям.</small></label>
      </fieldset>
      {edit.action==='update'&&<p className="muted">Поле «{labels[fixed]}» фиксировано. Для другого значения добавьте новую запись.</p>}
      <p className="muted">Перед сохранением создадим полную резервную копию таблицы. Хранится одна копия — состояние перед последним успешным изменением. При ошибке данные и предыдущая копия сохранятся.</p>
      {!preview?<>
        {checkAttempted&&editIssues.length>0&&<div className="page-error" id="support-edit-validation" role="alert">{editIssues.map(issue=><p key={issue.field}>{issue.message}</p>)}</div>}
        <button className="btn btn-primary" disabled={busy} onClick={check}>{busy?'Проверяем…':'Проверить изменения'}</button>
      </>:<>
        <h3>Проверьте перед сохранением{preview.row_count>1?` · записей: ${preview.row_count}`:''}</h3>{preview.row_count>1?<div className="maintenance-scroll"><table className="maintenance-table"><thead><tr>{Object.values(labels).map(label=><th key={label}>{label}</th>)}</tr></thead><tbody>{preview.rows.map(row=><tr key={row.role}>{Object.keys(labels).map(key=><td key={key}>{shown(row[key])}</td>)}</tr>)}</tbody></table></div>:<div className="maintenance-scroll"><table className="maintenance-table"><thead><tr><th>Поле</th><th>Было</th><th>Станет</th></tr></thead><tbody>{Object.entries(labels).map(([key,label])=><tr key={key} className={preview.before?.[key]!==preview.after[key]?'maintenance-changed':''}><th>{label}</th><td>{shown(preview.before?.[key])}</td><td>{shown(preview.after[key])}</td></tr>)}</tbody></table></div>}
        <label className="maintenance-confirm"><span>Для подтверждения введите <strong>{preview.after[fixed]}</strong></span><input value={confirmation} disabled={busy} onChange={e=>setConfirmation(e.target.value)} autoComplete="off"/></label>
        <button className="btn btn-primary" disabled={busy||confirmation!==preview.after[fixed]} onClick={save}>{busy?'Сохраняем и записываем журнал…':'Подтвердить изменение в PROD'}</button>
      </>}
      <small className="muted">Операция: {edit.operation_id}. {edit.action==='insert'?`Записей к добавлению: ${1+(edit.additional_roles||[]).length}. Сохраним одной операцией.`:'Обновление затронет ровно одну запись.'}</small>
    </section>}
    {tab==='backup'?<section className="cc-surface"><h2>Бэкап таблицы</h2>
      <p>Восстановление полностью заменит записи таблицы {config?.name||'rls.rls_bi_users'}. Изменения после создания выбранной копии будут отменены. Текущее состояние сохранится в новый бэкап.</p>
      <button className="btn btn-ghost" disabled={loading||busy} onClick={()=>setVersion(v=>v+1)}>Обновить бэкап</button>
      {loading?<p role="status">Читаем бэкап…</p>:backup?.available?<><p>Копия от {new Date(backup.created_at).toLocaleString('ru-RU')} · {backup.actor_email}</p><p>Сейчас: <strong>{backup.current_count}</strong> записей. В копии: <strong>{backup.backup_count}</strong>.</p><details className="maintenance-history"><summary>Текущие записи (первые 20)</summary><div className="maintenance-scroll"><table className="maintenance-table"><thead><tr>{Object.entries(labels).map(([k,label])=><th key={k}>{label}</th>)}</tr></thead><tbody>{backup.current_sample.map((row,i)=><tr key={i}>{Object.keys(labels).map(k=><td key={k}>{shown(row[k])}</td>)}</tr>)}</tbody></table></div></details><h3>Записи из копии</h3><div className="maintenance-scroll"><table className="maintenance-table"><thead><tr>{Object.entries(labels).map(([k,label])=><th key={k}>{label}</th>)}</tr></thead><tbody>{backup.backup_sample.map((row,i)=><tr key={i}>{Object.keys(labels).map(k=><td key={k}>{shown(row[k])}</td>)}</tr>)}</tbody></table></div><small>Показаны первые 20 записей копии. Восстановится вся таблица, включая пустую копию.</small>
      {!restorePlan&&<p><button className="btn btn-primary" disabled={busy} onClick={()=>{setRestorePlan({...backup,table_id:table,operation_id:supportOperationId(),reason:''});setRestoreConfirmation('');setNotice('');setError('');}}>Подготовить восстановление</button></p>}</>:<p>Бэкап пока не создан. Он появится после первого успешного изменения через поддержку.</p>}
      {restorePlan&&<div className="maintenance-editor"><h3>Подтверждение восстановления</h3><p>Заменим {restorePlan.current_count} записей на {restorePlan.backup_count} из выбранной копии.</p><label className="maintenance-confirm"><span>Причина восстановления *</span><textarea maxLength={500} disabled={busy||restorePlan.attempted} value={restorePlan.reason} onChange={e=>setRestorePlan(v=>({...v,reason:e.target.value}))}/></label><label className="maintenance-confirm"><span>Введите <strong>{config?.name||'rls.rls_bi_users'}</strong> для подтверждения замены всей таблицы</span><input disabled={busy} value={restoreConfirmation} onChange={e=>setRestoreConfirmation(e.target.value)}/></label>
      <div className="maintenance-row-actions"><button className="btn btn-primary" disabled={busy||restorePlan.reason.trim().length<5||restoreConfirmation!==config?.name} onClick={restoreBackup}>{busy?'Восстанавливаем и записываем журнал…':restorePlan.attempted?'Повторить ту же операцию':'Восстановить всю таблицу'}</button><button className="btn btn-ghost" disabled={busy} onClick={()=>{setRestorePlan(null);storeRestore(userProfile?.email,null);setRestoreConfirmation('');}}>Закрыть</button></div><small>Операция: {restorePlan.operation_id}. При сетевой ошибке повторите с тем же номером; перед новой операцией проверьте историю.</small></div>}
    </section>:tab==='rows'?<section className="cc-surface"><form className="maintenance-toolbar" onSubmit={e=>{e.preventDefault();setOffset(0);setQuery(search);setVersion(v=>v+1);}}><input aria-label="Поиск пользователей и ролей" placeholder="Пользователь, роль или описание" maxLength={150} value={search} onChange={e=>setSearch(e.target.value)}/><button className="btn btn-ghost" disabled={loading}>Найти</button><button type="button" className="btn btn-ghost" disabled={loading} onClick={()=>setVersion(v=>v+1)}>Обновить</button></form>
      {loading?<p role="status">Загружаем записи…</p>:<><div className="maintenance-scroll"><table className="maintenance-table"><thead><tr>{Object.entries(labels).map(([k,v])=><th key={k}>{v}</th>)}<th>Действия</th></tr></thead><tbody>{rows.map((row,index)=><tr key={index}>{Object.keys(labels).map(k=><td key={k}>{k==='is_deleted'?<span className={`maintenance-badge ${row[k]?'muted':''}`}>{row[k]?'Отключён':'Активен'}</span>:shown(row[k])}</td>)}<td><div className="maintenance-row-actions"><button className="btn btn-ghost" disabled={busy} onClick={()=>open(row)}>Изменить</button>{!isRoles&&<button className="btn btn-ghost" disabled={busy} onClick={()=>open(row,undefined,true)}>+ Роли</button>}{!isRoles&&<button className="btn btn-ghost" disabled={busy} onClick={()=>open(row,!row.is_deleted)}>{row.is_deleted?'Восстановить':'Отключить'}</button>}</div></td></tr>)}</tbody></table></div>{!rows.length&&<p className="muted">Записей не найдено</p>}</>}
      <div className="maintenance-toolbar"><button className="btn btn-ghost" disabled={offset===0||loading} onClick={()=>setOffset(v=>Math.max(0,v-100))}>Назад</button><span>Записи {offset+1}–{offset+rows.length}</span><button className="btn btn-ghost" disabled={!more||loading} onClick={()=>setOffset(v=>v+100)}>Далее</button></div>
    </section>:<section className="cc-surface"><h2>Последние 100 изменений</h2>{loading?<p role="status">Загружаем журнал…</p>:history.map(item=><details className="maintenance-history" key={item.operation_id}><summary><strong>{item.actor_email}</strong> · {item.action==='restore'?'Восстановление таблицы':item.action==='insert'?'Добавление':'Изменение'} · {new Date(item.created_at).toLocaleString('ru-RU')} · {item.after?.ad_user||item.after?.unit_id} / {item.after?.rows?item.after.rows.map(row=>row.role).join(', '):item.after?.role}</summary><p>{item.reason}</p>{item.action==='restore'?<p>Записей до восстановления: {item.before?.row_count}; после: {item.after?.row_count}. Копия операции: {item.after?.restored_backup_operation_id}</p>:item.after?.rows?<div className="maintenance-scroll"><table className="maintenance-table"><thead><tr>{Object.values(labels).map(label=><th key={label}>{label}</th>)}</tr></thead><tbody>{item.after.rows.map(row=><tr key={row.role}>{Object.keys(labels).map(key=><td key={key}>{shown(row[key])}</td>)}</tr>)}</tbody></table></div>:<div className="maintenance-scroll"><table className="maintenance-table"><thead><tr><th>Поле</th><th>Было</th><th>Стало</th></tr></thead><tbody>{Object.entries(labels).map(([k,label])=><tr key={k}><th>{label}</th><td>{shown(item.before?.[k])}</td><td>{shown(item.after?.[k])}</td></tr>)}</tbody></table></div>}<small>{item.operation_id}</small></details>)}{!loading&&!history.length&&<p className="muted">Изменений через этот инструмент пока нет</p>}</section>}
  </div>;
}
