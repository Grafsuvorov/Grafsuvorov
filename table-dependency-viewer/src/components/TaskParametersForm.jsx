import { useEffect, useRef, useState } from 'react';
import { adminApi } from '../api/admin.js';

export const emptyTaskParameters = () => ({ summary: '', description: '', release_date: '', release_slot: '', parent_issue: '', linked_issues_text: '' });
export const taskParametersPayload = value => ({ summary: value.summary.trim(), description: value.description.trim(),
  release_date: value.release_date || null, release_slot: value.release_slot || '', parent_issue: value.parent_issue.trim().toUpperCase(),
  linked_issues: [...new Set(value.linked_issues_text.split(/[,;\s]+/).filter(Boolean).map(id=>id.toUpperCase()))] });

export default function TaskParametersForm({ value, onChange, direction, onDirectionChange, mode, disabled }) {
  const [slots,setSlots]=useState([]),[loading,setLoading]=useState(false),[error,setError]=useState('');
  const [parentLoading,setParentLoading]=useState(false);
  const parentRequest=useRef(0);
  const parentValue=useRef(value.parent_issue);parentValue.current=value.parent_issue;
  useEffect(()=>{parentRequest.current++;setParentLoading(false);setError('');},[mode]);
  useEffect(()=>{let active=true;setSlots([]);setError('');setLoading(false);
    if(value.release_date&&mode==='khd'){
      setLoading(true);adminApi.prototypeReviewReleaseSlots(value.release_date).then(result=>{if(active)setSlots(result.items||[]);})
        .catch(err=>{if(active)setError(err.message);}).finally(()=>{if(active)setLoading(false);});
    }
    return()=>{active=false;};
  },[value.release_date,mode]);
  const change=(key,next)=>onChange({...value,[key]:next,...(key==='release_date'?{release_slot:''}:{})});
  const lookup=async()=>{const id=value.parent_issue.trim().toUpperCase();if(!id)return;
    const request=++parentRequest.current;setParentLoading(true);setError('');
    try{const result=await adminApi.prototypeReviewParentIssue(id,mode);
      if(request===parentRequest.current&&parentValue.current.trim().toUpperCase()===id){
        if(result.direction)onDirectionChange(result.direction);else setError('В родительской задаче не заполнено направление');
      }
    }catch(err){if(request===parentRequest.current)setError(err.message);}finally{if(request===parentRequest.current)setParentLoading(false);}
  };
  return <fieldset disabled={disabled} className="maintenance-fields key-task-fields"><legend>Общие параметры задачи</legend>
    <label><span>Название задачи</span><input maxLength={500} value={value.summary} placeholder="Изменение ключа таблицы…" onChange={e=>change('summary',e.target.value)}/></label>
    <label><span>Связанные тикеты</span><input maxLength={2000} value={value.linked_issues_text} placeholder="DWH-15089, DWH-15539" onChange={e=>change('linked_issues_text',e.target.value)}/></label>
    <label><span>Дата релиза</span><input type="date" value={value.release_date} onChange={e=>change('release_date',e.target.value)}/></label>
    {value.release_date&&mode==='khd'&&<label><span>Release Slot</span><select disabled={loading||!slots.length} value={value.release_slot} onChange={e=>change('release_slot',e.target.value)}><option value="">{loading?'Загружаем слоты…':slots.length?'Выберите слот':'На эту дату слотов нет'}</option>{slots.map(slot=><option key={slot.issue_id} value={slot.issue_id}>{slot.issue_id}{slot.summary?` — ${slot.summary}`:''}</option>)}</select></label>}
    <label><span>Родительская задача</span><div className="maintenance-row-actions"><input maxLength={64} value={value.parent_issue} placeholder={mode==='ohd'?'SDS-123':'DWH-12345'} onBlur={lookup} onChange={e=>{parentRequest.current++;setParentLoading(false);change('parent_issue',e.target.value.toUpperCase());}}/><button type="button" className="btn btn-ghost" disabled={parentLoading||!value.parent_issue.trim()} onClick={lookup}>{parentLoading?'Загружаем…':'Подтянуть'}</button></div></label>
    <label><span>Дашборд КХД/Направление *</span><input maxLength={500} value={direction} onChange={e=>onDirectionChange(e.target.value)}/></label>
    <label><span>Комментарий к задаче</span><textarea rows={3} maxLength={5000} value={value.description} onChange={e=>change('description',e.target.value)}/></label>
    {error&&<p className="page-error" role="alert">{error}</p>}
  </fieldset>;
}
