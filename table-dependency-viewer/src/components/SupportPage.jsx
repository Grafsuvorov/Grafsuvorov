import { useEffect, useRef, useState } from 'react';
import { supportApi, supportOperationId } from '../api/maintenance.js';
import '../style/maintenance.css';
const labels = { ad_user: 'Пользователь AD', role: 'Роль BI', role_descr: 'Описание', timestamp: 'Дата', is_deleted: 'Удалён' };
const shown = (v) => v == null ? '—' : typeof v === 'boolean' ? (v ? 'Да' : 'Нет') : String(v);
const fresh = () => ({ ad_user: '', role: '', role_descr: '', timestamp: new Date().toLocaleDateString('sv-SE'), is_deleted: false });
const storageKey='tdv:support:pending';
function store(value){try{if(value)sessionStorage.setItem(storageKey,JSON.stringify(value));else sessionStorage.removeItem(storageKey);}catch{}}
function pending(owner) { try { const v=JSON.parse(sessionStorage.getItem(storageKey));return v?.owner===owner?v.edit:null; } catch{return null;} }
export default function SupportPage({ userProfile }) {
  const [tables,setTables]=useState([]),[table,setTable]=useState('bi-users');
  const [rows,setRows]=useState([]),[history,setHistory]=useState([]),[tab,setTab]=useState('rows');
  const [search,setSearch]=useState(''),[query,setQuery]=useState(''),[offset,setOffset]=useState(0),[more,setMore]=useState(false);
  const [savedPending]=useState(()=>pending(userProfile?.email));
  const [edit,setEdit]=useState(savedPending),[preview,setPreview]=useState(null),[confirmation,setConfirmation]=useState('');
  const [loading,setLoading]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[version,setVersion]=useState(0);
  const sequence=useRef(0);
  useEffect(()=>{supportApi.tables().then(v=>setTables(v.items||[])).catch(e=>setError(e.message));},[]);
  useEffect(()=>{const id=++sequence.current;setLoading(true);setError('');
    const request=tab==='history'?supportApi.history(table):supportApi.rows(table,{search:query,offset});
    request.then(v=>{if(id!==sequence.current)return;if(tab==='history')setHistory(v.items||[]);else{setRows(v.items||[]);setMore(v.has_more);}})
      .catch(e=>{if(id===sequence.current)setError(e.message);}).finally(()=>{if(id===sequence.current)setLoading(false);});
    return()=>{sequence.current++;};
  },[table,query,offset,tab,version]);
  const open=(row=null,deleted)=>{setEdit({action:row?'update':'insert',before:row,after:row?{...row,is_deleted:row.is_deleted??false,...(deleted===undefined?{}:{is_deleted:deleted})}:fresh(),reason:'',operation_id:supportOperationId()});setPreview(null);setConfirmation('');setError('');setNotice('');};
  const change=(name,value)=>{setEdit(v=>({...v,after:{...v.after,[name]:value},operation_id:supportOperationId()}));setPreview(null);setConfirmation('');};
  const check=async()=>{setBusy(true);setError('');try{setPreview(await supportApi.preview(table,edit));}catch(e){setError(e.message);}finally{setBusy(false);}};
  const save=async()=>{setBusy(true);setError('');const body={...edit,confirmation};
    store({owner:userProfile?.email,edit});
    try{const response=await supportApi.apply(table,body);setNotice(`Изменение сохранено${response.replayed?' ранее':''}. Операция: ${response.operation_id}`);store(null);setEdit(null);setPreview(null);setVersion(v=>v+1);}
    catch(e){setError(e.message+' При повторе сохраните этот номер операции: '+edit.operation_id);}finally{setBusy(false);}};
  return <div className="maintenance-page">
    <header className="maintenance-heading"><div><div className="maintenance-eyebrow">ПОДДЕРЖКА · DEV GREENPLUM</div><h1>Работа со справочниками</h1><p>Выберите таблицу, проверьте изменение и подтвердите сохранение. Каждое изменение попадёт в журнал.</p></div><span className="maintenance-env">Только DEV</span></header>
    <div className="maintenance-catalog">{tables.map(t=><button type="button" className={`maintenance-table-card ${table===t.id?'selected':''}`} disabled={busy} key={t.id} onClick={()=>{setTable(t.id);setEdit(null);setPreview(null);setOffset(0);}}><strong>{t.title}</strong><span>{t.name}</span><small>{t.description}</small></button>)}</div>
    <div className="maintenance-toolbar"><div className="maintenance-tabs"><button className={tab==='rows'?'active':''} onClick={()=>setTab('rows')}>Записи</button><button className={tab==='history'?'active':''} onClick={()=>setTab('history')}>История изменений</button></div><button className="btn btn-primary" disabled={busy} onClick={()=>open()}>+ Добавить запись</button></div>
    {notice&&<p className="maintenance-success" role="status">{notice}</p>}{error&&<p className="page-error" role="alert">{error}</p>}
    {edit&&<section className="cc-surface maintenance-editor" aria-label="Редактирование записи"><div className="maintenance-toolbar"><h2>{edit.action==='insert'?'Новая запись':'Изменение записи'}</h2><button className="btn btn-ghost" disabled={busy} onClick={()=>{setEdit(null);setPreview(null);}}>Закрыть</button></div>
      {savedPending&&<p className="muted">Сохранение могло завершиться до обновления страницы. Проверьте историю по номеру операции перед новым изменением.</p>}
      <fieldset disabled={busy} className="maintenance-fields">
        {Object.entries(labels).map(([key,label])=><label key={key}><span>{label}</span>{key==='is_deleted'?<select value={String(edit.after[key]??false)} onChange={e=>change(key,e.target.value==='true')}><option value="false">Нет · активен</option><option value="true">Да · отключён</option></select>:<input disabled={key==='ad_user'&&edit.action==='update'} type={key==='timestamp'?'date':'text'} maxLength={500} list={key==='role'?'support-role-options':undefined} value={edit.after[key]??''} onChange={e=>change(key,e.target.value||null)}/> }</label>)}
        <datalist id="support-role-options">{[...new Set(rows.map(r=>r.role).filter(Boolean))].map(role=><option key={role} value={role}/>)}</datalist>
        <label className="maintenance-wide"><span>Причина изменения *</span><textarea maxLength={500} value={edit.reason} placeholder="Номер обращения и что требуется изменить" onChange={e=>{setEdit(v=>({...v,reason:e.target.value,operation_id:supportOperationId()}));setPreview(null);setConfirmation('');}}/></label>
      </fieldset>
      {edit.action==='update'&&<p className="muted">Логин этой записи фиксирован. Чтобы выдать доступ другому пользователю, добавьте новую запись.</p>}
      <p className="muted">Перед сохранением создадим полную резервную копию таблицы. Хранится одна копия — состояние перед последним успешным изменением. При ошибке данные и предыдущая копия сохранятся.</p>
      {!preview?<button className="btn btn-primary" disabled={busy||!edit.after.ad_user?.trim()||!edit.after.role?.trim()||edit.reason.trim().length<5} onClick={check}>{busy?'Проверяем…':'Проверить изменения'}</button>:<>
        <h3>Проверьте перед сохранением</h3><div className="maintenance-scroll"><table className="maintenance-table"><thead><tr><th>Поле</th><th>Было</th><th>Станет</th></tr></thead><tbody>{Object.entries(labels).map(([key,label])=><tr key={key} className={preview.before?.[key]!==preview.after[key]?'maintenance-changed':''}><th>{label}</th><td>{shown(preview.before?.[key])}</td><td>{shown(preview.after[key])}</td></tr>)}</tbody></table></div>
        <label className="maintenance-confirm"><span>Для подтверждения введите <strong>{preview.after.ad_user}</strong></span><input value={confirmation} disabled={busy} onChange={e=>setConfirmation(e.target.value)} autoComplete="off"/></label>
        <button className="btn btn-primary" disabled={busy||confirmation!==preview.after.ad_user} onClick={save}>{busy?'Сохраняем и записываем журнал…':'Подтвердить изменение в DEV'}</button>
      </>}
      <small className="muted">Операция: {edit.operation_id}. Обновление затронет ровно одну запись.</small>
    </section>}
    {tab==='rows'?<section className="cc-surface"><form className="maintenance-toolbar" onSubmit={e=>{e.preventDefault();setOffset(0);setQuery(search);setVersion(v=>v+1);}}><input aria-label="Поиск пользователей и ролей" placeholder="Пользователь, роль или описание" maxLength={150} value={search} onChange={e=>setSearch(e.target.value)}/><button className="btn btn-ghost" disabled={loading}>Найти</button><button type="button" className="btn btn-ghost" disabled={loading} onClick={()=>setVersion(v=>v+1)}>Обновить</button></form>
      {loading?<p role="status">Загружаем записи…</p>:<><div className="maintenance-scroll"><table className="maintenance-table"><thead><tr>{Object.entries(labels).map(([k,v])=><th key={k}>{v}</th>)}<th>Действия</th></tr></thead><tbody>{rows.map((row,index)=><tr key={index}>{Object.keys(labels).map(k=><td key={k}>{k==='is_deleted'?<span className={`maintenance-badge ${row[k]?'muted':''}`}>{row[k]?'Отключён':'Активен'}</span>:shown(row[k])}</td>)}<td><div className="maintenance-row-actions"><button className="btn btn-ghost" disabled={busy} onClick={()=>open(row)}>Изменить</button><button className="btn btn-ghost" disabled={busy} onClick={()=>open(row,!row.is_deleted)}>{row.is_deleted?'Восстановить':'Отключить'}</button></div></td></tr>)}</tbody></table></div>{!rows.length&&<p className="muted">Записей не найдено</p>}</>}
      <div className="maintenance-toolbar"><button className="btn btn-ghost" disabled={offset===0||loading} onClick={()=>setOffset(v=>Math.max(0,v-100))}>Назад</button><span>Записи {offset+1}–{offset+rows.length}</span><button className="btn btn-ghost" disabled={!more||loading} onClick={()=>setOffset(v=>v+100)}>Далее</button></div>
    </section>:<section className="cc-surface"><h2>Последние 100 изменений</h2>{loading?<p role="status">Загружаем журнал…</p>:history.map(item=><details className="maintenance-history" key={item.operation_id}><summary><strong>{item.actor_email}</strong> · {item.action==='insert'?'Добавление':'Изменение'} · {new Date(item.created_at).toLocaleString('ru-RU')} · {item.after?.ad_user} / {item.after?.role}</summary><p>{item.reason}</p><div className="maintenance-scroll"><table className="maintenance-table"><thead><tr><th>Поле</th><th>Было</th><th>Стало</th></tr></thead><tbody>{Object.entries(labels).map(([k,label])=><tr key={k}><th>{label}</th><td>{shown(item.before?.[k])}</td><td>{shown(item.after?.[k])}</td></tr>)}</tbody></table></div><small>{item.operation_id}</small></details>)}{!loading&&!history.length&&<p className="muted">Изменений через этот инструмент пока нет</p>}</section>}
  </div>;
}
