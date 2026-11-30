import { useState } from 'react';

export function HolidayTree({ className = '' }) {
  const nodes = [[120,42],[86,87],[154,87],[52,132],[120,132],[188,132],[18,177],[86,177],[154,177],[222,177]];
  return <svg className={className} viewBox="0 0 240 230" fill="none" aria-hidden="true">
    <path d="M120 42 86 87 52 132 18 177H222L188 132 154 87 120 42ZM86 87H154M52 132H188M120 42V207M86 87 120 132 86 177M154 87 120 132 154 177" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" />
    {nodes.map(([x,y],i) => <g key={i}><circle cx={x} cy={y} r="12" fill={i % 3 === 0 ? '#ffba72' : '#76e5cd'} opacity=".12" /><circle cx={x} cy={y} r="4.5" fill={i % 3 === 0 ? '#ffba72' : '#9af2df'} /></g>)}
    <path d="m120 9 3.4 9.6 10.1.3-8 6.2 2.8 9.7-8.3-5.7-8.3 5.7 2.8-9.7-8-6.2 10.1-.3L120 9Z" fill="#ffce8a" />
    <path d="M104 208H136" stroke="#ffba72" strokeWidth="3" strokeLinecap="round" />
    <circle cx="204" cy="55" r="2" fill="#d3ebff" /><path d="M30 77v10m-5-5h10M210 113v10m-5-5h10" stroke="#d3ebff" strokeLinecap="round" />
  </svg>;
}

export default function HolidayPreview() {
  const [snow, setSnow] = useState(() => localStorage.getItem('tdv_holiday_snow') !== 'off');
  const [found, setFound] = useState(false);
  return <section className="holiday-preview" aria-label="Новогодняя тема — личный предпросмотр">
    <div className="holiday-preview-glow" aria-hidden="true" />
    {snow && <div className="holiday-snow" aria-hidden="true">{Array.from({ length: 18 }, (_, i) => <i key={i} style={{ '--x': `${(i * 37 + 3) % 100}%`, '--delay': `${-i * 1.7}s`, '--duration': `${12 + i % 7}s`, '--size': `${2 + i % 3}px` }} />)}</div>}
    <div className="holiday-preview-copy">
      <div className="holiday-preview-eyebrow"><span /> НОВОГОДНЯЯ СМЕНА · {new Date().getFullYear() + 1}</div>
      <h2>Пусть всё сойдётся.<br /><em>И данные, и желания.</em></h2>
      <p>Чуть больше сияния. Чуть меньше ручных загрузок.</p>
      <div className="holiday-preview-controls">
        <span className="holiday-private-badge">Только для вас</span>
        <button type="button" className="holiday-snow-toggle" aria-pressed={snow} onClick={() => setSnow((value) => { localStorage.setItem('tdv_holiday_snow', value ? 'off' : 'on'); return !value; })}>Снег {snow ? 'вкл' : 'выкл'}</button>
      </div>
    </div>
    <div className="holiday-preview-art">
      <span className="holiday-orbit holiday-orbit-one" /><span className="holiday-orbit holiday-orbit-two" />
      <HolidayTree className="holiday-tree" />
      <span className="holiday-tree-caption">связаны праздничным настроением</span>
    </div>
    <button type="button" className="holiday-tangerine" aria-label="Найти мандарин" onClick={() => setFound((value) => !value)}>🍊</button>
    {found && <div className="holiday-secret" role="status">Мандарин найден. Витамины загружены 🍊</div>}
  </section>;
}
