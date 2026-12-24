import {entityMoveError,entityText} from '../utils/prototypeEntityMove.js';

export default function PrototypeEntityMove({item,onChange,disabled}) {
  const names=item.original_entity_names || [];
  if (item.is_new || item.is_clickhouse_view || !names.length) return null;
  const enabled=Boolean(item.move_from_entity), error=entityMoveError(item);
  return <div className="prototype-entity-move">
    <label className="prototype-checkbox"><input type="checkbox" disabled={disabled} checked={enabled}
      onChange={event=>onChange({move_from_entity:event.target.checked?names[0]:'',move_to_entity:'',
        ...(event.target.checked?{entity_name:names.join(', '),entity_names:names,entity_names_label:names.join(', ')}:{})})}/><span>Перенести объект в другую сущность</span></label>
    {enabled&&<div className="prototype-entity-move-fields">
      <label className="prototype-step-field"><span className="slow-select-label">Из сущности</span><select className="slow-entity-select" disabled={disabled} value={item.move_from_entity} onChange={event=>onChange({move_from_entity:event.target.value})}>{names.map(name=><option key={name}>{name}</option>)}</select></label>
      <label className="prototype-step-field"><span className="slow-select-label">В сущность</span><input className="slow-entity-select" disabled={disabled} value={item.move_to_entity || ''} placeholder="НОВАЯ_СУЩНОСТЬ" onChange={event=>onChange({move_to_entity:entityText(event.target.value)})}/></label>
      <p className={error?'page-error':'muted'} role={error?'status':undefined}>{error || `${item.move_from_entity} → ${item.move_to_entity}. В MR переместятся YAML и SQL выбранного объекта. Остальные объекты останутся в исходной сущности.`}</p>
    </div>}
  </div>;
}
