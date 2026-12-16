import { forwardRef, useEffect, useId, useImperativeHandle, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import '../../style/suggestion-input.css';

/** Editable combobox. Unknown values are allowed, as with an ordinary text input. */
const SuggestionInput = forwardRef(function SuggestionInput({ options = [], value = '', onValueChange,
  loading = false, emptyMessage = 'Совпадений нет — можно ввести значение вручную', className = '', disabled = false, ...props }, ref) {
  const id = useId(), input = useRef(null), root = useRef(null), menu = useRef(null);
  const [open, setOpen] = useState(false), [active, setActive] = useState(-1), [showAll, setShowAll] = useState(false), [position, setPosition] = useState(null);
  useImperativeHandle(ref, () => input.current);
  const unique = new Map();
  for (const option of options) {
    const item = typeof option === 'string' ? { value: option, label: option } : option;
    if (item && !unique.has(item.value)) unique.set(item.value, item);
  }
  const query = String(value).toLocaleLowerCase();
  const items = [...unique.values()].filter(item => showAll || !query || `${item.value} ${item.label || ''} ${item.description || ''}`.toLocaleLowerCase().includes(query));
  const expanded = open && !disabled;
  const choose = item => { onValueChange(item.value); setOpen(false); setActive(-1); input.current?.focus(); };
  useEffect(() => { setActive(-1); }, [value, options]);
  useEffect(() => {
    if (!expanded) return;
    const place = () => {
      if (!root.current) return;
      const bounds = root.current.getBoundingClientRect(), roomBelow = innerHeight - bounds.bottom - 12;
      const above = roomBelow < 120 && bounds.top > roomBelow;
      setPosition({ left: Math.max(8, Math.min(bounds.left, innerWidth - bounds.width - 8)), width: Math.min(bounds.width, innerWidth - 16),
        ...(above ? { bottom: innerHeight - bounds.top + 6 } : { top: bounds.bottom + 6 }),
        maxHeight: Math.max(64, Math.min(280, above ? bounds.top - 16 : roomBelow)) });
    };
    const outside = event => { if (!root.current?.contains(event.target) && !menu.current?.contains(event.target)) setOpen(false); };
    place(); window.addEventListener('resize', place); window.addEventListener('scroll', place, true); document.addEventListener('pointerdown', outside);
    return () => { window.removeEventListener('resize', place); window.removeEventListener('scroll', place, true); document.removeEventListener('pointerdown', outside); };
  }, [expanded]);
  useEffect(() => { if (active >= 0) menu.current?.querySelector(`[data-option-index="${active}"]`)?.scrollIntoView({ block: 'nearest' }); }, [active]);
  return <div className="suggestion-input" ref={root}>
    <input {...props} className={className} ref={input} value={value ?? ''} disabled={disabled} autoComplete="off" role="combobox"
      aria-autocomplete="list" aria-expanded={expanded} aria-controls={expanded ? id : undefined} aria-activedescendant={expanded && active >= 0 && items[active] ? `${id}-${active}` : undefined}
      onFocus={() => { setOpen(true); setShowAll(false); }} onBlur={event => { if (!root.current?.contains(event.relatedTarget) && !menu.current?.contains(event.relatedTarget)) setOpen(false); }}
      onClick={() => setOpen(true)}
      onChange={event => { onValueChange(event.target.value); setShowAll(false); setOpen(true); setActive(-1); }}
      onKeyDown={event => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); setOpen(true); setActive(index => items.length ? index < 0 ? (event.key === 'ArrowDown' ? 0 : items.length - 1) : (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length : -1); }
        else if (event.key === 'Enter' && expanded && active >= 0 && items[active]) { event.preventDefault(); choose(items[active]); }
        else if (event.key === 'Escape' && expanded) { event.preventDefault(); event.stopPropagation(); setOpen(false); }
        else if (event.key === 'Tab') setOpen(false);
      }}/>
    <button type="button" className="suggestion-toggle" disabled={disabled} aria-label="Показать варианты" aria-expanded={expanded}
      onPointerDown={event => event.preventDefault()} onClick={() => { input.current?.focus(); setShowAll(true); setOpen(!expanded); }} tabIndex={-1}>
      <svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="m6 8 4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
    </button>
    {expanded && position && createPortal(<div className="suggestion-menu" id={id} ref={menu} role="listbox" aria-label={props['aria-label'] ? `${props['aria-label']}: варианты` : 'Варианты'} style={position}>
      {loading && <div className="suggestion-message" role="status">Ищем варианты…</div>}
      {!loading && !items.length && <div className="suggestion-message">{emptyMessage}</div>}
      {items.map((item, index) => <div role="option" id={`${id}-${index}`} data-option-index={index} key={item.value} aria-selected={active === index}
        className={`suggestion-option${active === index ? ' is-active' : ''}`} onPointerDown={event => event.preventDefault()} onClick={() => choose(item)} onPointerMove={() => setActive(index)}>
        <span>{item.label || item.value}</span>{item.description && <small>{item.description}</small>}
      </div>)}
    </div>, document.body)}
  </div>;
});
export default SuggestionInput;
