import { useEffect, useId, useRef, useState } from 'react';

export function HolidayTree({ className = '' }) {
  const id = useId().replaceAll(':', '');
  const ornaments = [[130,89,'#ff526d'],[110,127,'#ffd76b'],[160,139,'#8bdfff'],[85,178,'#ff526d'],[139,186,'#ffd76b'],[182,204,'#fa6ab2'],[66,237,'#ffd76b'],[118,248,'#ff526d'],[171,253,'#8bdfff'],[215,259,'#ffd76b']];
  return <svg className={className} viewBox="0 0 280 320" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id={`${id}-fir`} x1="40" y1="150" x2="235" y2="160" gradientUnits="userSpaceOnUse"><stop stopColor="#087656"/><stop offset=".48" stopColor="#25c77d"/><stop offset="1" stopColor="#075743"/></linearGradient>
      <linearGradient id={`${id}-gold`} x2="1" y2="1"><stop stopColor="#fff4b0"/><stop offset=".5" stopColor="#ffce55"/><stop offset="1" stopColor="#f39529"/></linearGradient>
    </defs>
    <ellipse cx="140" cy="300" rx="119" ry="12" fill="#050e35" opacity=".4"/>
    <path d="M128 268H151V300H128Z" fill="#ab6335"/>
    <path d="M140 125C122 164 69 220 23 272Q140 304 257 272C212 226 163 165 140 125Z" fill={`url(#${id}-fir)`}/>
    <path d="M140 87C121 123 83 166 48 211Q140 244 232 211C199 172 158 119 140 87Z" fill={`url(#${id}-fir)`}/>
    <path d="M140 42C119 83 99 112 76 143Q140 168 204 143C182 112 160 80 140 42Z" fill={`url(#${id}-fir)`}/>
    <path d="M77 142Q140 166 203 142M49 211Q140 243 231 211M25 272Q140 303 255 272" stroke="#75f3ae" strokeOpacity=".45" strokeWidth="3" strokeLinecap="round"/>
    <path d="M104 100Q135 128 179 111M85 155Q127 203 211 186M53 225Q123 278 231 244" stroke={`url(#${id}-gold)`} strokeWidth="3.5" strokeLinecap="round"/>
    <path d="m140 16 7.3 15 16.6 2.4-12 11.7 2.8 16.5-14.7-7.8-14.7 7.8 2.8-16.5-12-11.7 16.6-2.4L140 16Z" fill={`url(#${id}-gold)`} className="holiday-star"/>
    {ornaments.map(([x,y,color],i)=><g key={i} className="holiday-ornament" style={{animationDelay:`${i*.3}s`}}><path d={`M${x} ${y-12}v7`} stroke="#ffe6ad" strokeWidth="1.5"/><circle cx={x} cy={y} r="8" fill={color}/><circle cx={x-2.5} cy={y-2.5} r="2" fill="white" opacity=".7"/></g>)}
    {[[121,116],[153,125],[107,176],[145,191],[186,190],[84,247],[154,261],[208,251]].map(([x,y],i)=><circle key={i} cx={x} cy={y} r="2.7" fill="#fff9c8" className="holiday-tree-light" style={{animationDelay:`${i*.4}s`}}/>)}
    <path d="M31 284H73V313H31Z" fill="#f04873"/><path d="M27 279H77V289H27Z" fill="#ff7491"/><path d="M49 279H56V313H49Z" fill="#ffe17f"/>
    <path d="M188 281H230V312H188Z" fill="#6465e9"/><path d="M183 275H235V286H183Z" fill="#9591ff"/><path d="M205 275H213V312H205Z" fill="#ffdf77"/>
    <path d="M48 278c-23-15 5-21 5-1 0-20 27-14 3 1M205 274c-22-15 6-22 5-1 0-20 27-13 4 1" stroke="#ffe8a0" strokeWidth="3" strokeLinecap="round"/>
  </svg>;
}

function Grinch() {
  return <svg viewBox="0 0 180 190" fill="none" aria-hidden="true" className="holiday-grinch">
    <path d="M37 89 23 79 41 77 36 62 56 69Q91 49 130 69L149 62 144 79 159 85 146 96Q147 145 93 161 39 145 37 89Z" fill="#8cd438"/>
    <path d="M53 73Q87 44 133 73L153 43Q130 9 78 19 59 23 53 73Z" fill="#eb3755"/>
    <path d="M133 22q21 0 23 25" stroke="#eb3755" strokeWidth="14" strokeLinecap="round"/>
    <circle cx="157" cy="48" r="11" fill="#fff6e5"/>
    <path d="M51 71Q93 52 135 72" stroke="#fff6e5" strokeWidth="14" strokeLinecap="round"/>
    <path d="m51 91 26 7-18 5M128 91l-27 7 19 5" stroke="#255628" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round"/>
    <path d="M54 106q12-9 24 0-7 16-20 6M102 106q12-9 24 0-8 16-20 5" fill="#ffe880"/>
    <ellipse cx="70" cy="108" rx="3" ry="5" fill="#274128"/><ellipse cx="112" cy="108" rx="3" ry="5" fill="#274128"/>
    <path d="M86 118q6-5 12 0l-6 5Z" fill="#4c9b2b"/>
    <path d="M54 124q38 31 75-4-17 37-54 17" stroke="#336e2a" strokeWidth="3" strokeLinecap="round"/>
    <path d="m49 119 5 7 7-5M125 118l6 4 5-8" stroke="#336e2a" strokeWidth="2.5" strokeLinecap="round"/>
    <path d="M54 171q37-29 75 0l9 19H45Z" fill="#eb3755"/><path d="m60 165 9 9 9-11 14 13 13-13 10 10 10-8" stroke="#fff6e5" strokeWidth="9" strokeLinecap="round"/>
  </svg>;
}

export default function HolidayPreview({ home = false }) {
  const [snow, setSnow] = useState(() => localStorage.getItem('tdv_holiday_snow') !== 'off');
  const [grinchOpen, setGrinchOpen] = useState(false);
  const [returned, setReturned] = useState(false);
  const giftRef = useRef(null);
  useEffect(() => {
    if (!grinchOpen) return;
    const close = (event) => { if (event.key === 'Escape') { setGrinchOpen(false); giftRef.current?.focus(); } };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [grinchOpen]);
  return <>
    {snow && <div className="holiday-snow" aria-hidden="true">{Array.from({length:90},(_,i)=><i key={i} className={i%7===0?'holiday-snowflake':''} style={{'--x':`${(i*37+3)%100}%`,'--rest':`${(i*23)%100}%`,'--delay':`${-i*1.7}s`,'--duration':`${10+i%14}s`,'--size':`${2+i%5}px`,'--drift':`${i%2===0?45:-65}px`}}>{i%7===0?'❄':null}</i>)}</div>}
    <section className={`holiday-preview ${home?'holiday-preview-home':''}`} aria-label="Новогоднее оформление">
      <div className="holiday-preview-copy">
        <span className="holiday-preview-year">✦ {new Date().getMonth()===0?new Date().getFullYear():new Date().getFullYear()+1}</span>
        <h2>С Новым годом!</h2>
        <div className="holiday-preview-controls">
          <button type="button" className="holiday-snow-toggle" aria-pressed={snow} onClick={()=>setSnow(value=>{localStorage.setItem('tdv_holiday_snow',value?'off':'on');return !value;})}>❄ Снег {snow?'вкл':'выкл'}</button>
          <button type="button" ref={giftRef} className="holiday-gift-button" aria-label="Открыть подарок" aria-expanded={grinchOpen} onClick={()=>{setReturned(false);setGrinchOpen(true);}}>🎁 <span>Это тебе</span></button>
        </div>
      </div>
      <div className="holiday-preview-art"><span className="holiday-scene-halo"/><HolidayTree className="holiday-tree"/><span className="holiday-scene-spark holiday-spark-one">✧</span><span className="holiday-scene-spark holiday-spark-two">✦</span></div>
      <div className="holiday-hanging-bauble holiday-bauble-red" aria-hidden="true"/><div className="holiday-hanging-bauble holiday-bauble-gold" aria-hidden="true"/>
    </section>
    {grinchOpen&&<aside className="holiday-grinch-card" aria-label="Гринч и подарки">
      <button type="button" className="holiday-grinch-close" aria-label="Закрыть Гринча" onClick={()=>{setGrinchOpen(false);giftRef.current?.focus();}}>×</button>
      <Grinch/>
      <div className="holiday-grinch-copy"><strong>{returned?'Ладно, забирай.':'Подарки? Какие подарки?'}</strong><p role="status">{returned?'Но печенье оставь мне. 🍪':'Я тут просто мимо проходил…'}</p>
        {!returned?<button type="button" className="holiday-return-gifts" onClick={()=>setReturned(true)}>Верни подарки!</button>:<span className="holiday-returned-gifts" aria-label="Подарки возвращены">🎁 🎁 🎁</span>}
      </div>
    </aside>}
  </>;
}
