import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Grinch } from './HolidayCharacters.jsx';
import HolidayLoadFeedback from './HolidayLoadFeedback.jsx';
import { holidayGreeting } from '../utils/holidayTheme.js';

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

function HolidayGrinchPeek({ suppressed, onOpenGift }) {
  const [visible, setVisible] = useState(false);
  const shown = useRef(false);
  const controls = useRef({});
  const holding = useRef({ pointer: false, focus: false });
  useEffect(() => {
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let appearTimer, hideTimer, disposed = false, appeared = false;
    const clear = () => { window.clearTimeout(appearTimer); window.clearTimeout(hideTimer); };
    const conceal = () => { shown.current = false; holding.current = { pointer: false, focus: false }; setVisible(false); };
    const later = () => {
      clear();
      if (disposed || suppressed || motion.matches || document.hidden) return;
      appearTimer = window.setTimeout(() => {
        if (disposed || document.hidden || motion.matches) return;
        appeared = true; shown.current = true; setVisible(true); autoHide();
      }, appeared ? 90000 + Math.random() * 60000 : 35000 + Math.random() * 20000);
    };
    const hide = () => { if (shown.current) { conceal(); later(); } };
    const autoHide = () => {
      window.clearTimeout(hideTimer);
      if (shown.current && !holding.current.pointer && !holding.current.focus) hideTimer = window.setTimeout(hide, 10000);
    };
    controls.current = { hide, autoHide };
    const escape = event => { if (event.key === 'Escape') hide(); };
    const restart = () => { clear(); conceal(); later(); };
    conceal(); later();
    window.addEventListener('keydown', escape); document.addEventListener('visibilitychange', restart); motion.addEventListener('change', restart);
    return () => {
      disposed = true; shown.current = false; clear(); controls.current = {};
      window.removeEventListener('keydown', escape); document.removeEventListener('visibilitychange', restart); motion.removeEventListener('change', restart);
    };
  }, [suppressed]);
  if (!visible) return null;
  const hold = (type, value) => { holding.current[type] = value; controls.current.autoHide?.(); };
  return <aside className="holiday-grinch-visit" aria-label="Пасхалка с Гринчем"
    onPointerEnter={() => hold('pointer', true)} onPointerLeave={() => hold('pointer', false)}
    onFocusCapture={() => hold('focus', true)} onBlurCapture={event => { if (!event.currentTarget.contains(event.relatedTarget)) hold('focus', false); }}>
    <Grinch /><div><strong>Пс-с…</strong><p>Только не открывай подарок.</p><button type="button" className="holiday-visit-gift" onClick={onOpenGift}>А я открою 🎁</button></div>
    <button type="button" className="holiday-visit-close" aria-label="Спрятать Гринча" onClick={() => controls.current.hide?.()}>×</button>
  </aside>;
}

export default function HolidayPreview({ home = false }) {
  const [controlsTarget,setControlsTarget] = useState(null);
  useEffect(()=>{setControlsTarget(document.getElementById('shell-season-controls'));},[home]);
  const [pageHidden, setPageHidden] = useState(() => document.hidden);
  useEffect(() => {
    const update = () => setPageHidden(document.hidden);
    document.addEventListener('visibilitychange', update);
    return () => document.removeEventListener('visibilitychange', update);
  }, []);
  const [snow, setSnow] = useState(() => localStorage.getItem('tdv_holiday_snow') !== 'off');
  const [grinchOpen, setGrinchOpen] = useState(false);
  const [returned, setReturned] = useState(false);
  const giftRef = useRef(null);
  const focusGift = () => { const details = giftRef.current?.closest('details'); (details && !details.open ? details.querySelector('summary') : giftRef.current)?.focus(); };
  useEffect(() => {
    if (!grinchOpen) return;
    const close = (event) => { if (event.key === 'Escape') { setGrinchOpen(false); focusGift(); } };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [grinchOpen]);
  return <>
    <HolidayLoadFeedback />
    <HolidayGrinchPeek suppressed={grinchOpen} onOpenGift={() => { setReturned(false); setGrinchOpen(true); }} />
    {snow && <div className="holiday-snow" data-paused={pageHidden ? "true" : "false"} aria-hidden="true">{Array.from({length:36},(_,i)=><i key={i} className={i%7===0?'holiday-snowflake':''} style={{'--x':`${(i*37+3)%100}%`,'--rest':`${(i*23)%100}%`,'--delay':`${-i*1.7}s`,'--duration':`${10+i%14}s`,'--size':`${2+i%5}px`,'--drift':`${i%2===0?45:-65}px`}}>{i%7===0?'❄':null}</i>)}</div>}
    {home&&<section className="holiday-preview holiday-preview-home" aria-label="Новогоднее оформление">
      <div className="holiday-preview-copy">
        <span className="holiday-preview-year">✦ {new Date().getMonth()===0?new Date().getFullYear():new Date().getFullYear()+1}</span>
        <h2>{holidayGreeting()}</h2>
        <div className="holiday-preview-controls">
          <button type="button" className="holiday-snow-toggle" aria-pressed={snow} onClick={()=>setSnow(value=>{localStorage.setItem('tdv_holiday_snow',value?'off':'on');return !value;})}>❄ Снег {snow?'вкл':'выкл'}</button>
          <button type="button" ref={giftRef} className="holiday-gift-button" aria-label="Открыть подарок" aria-expanded={grinchOpen} onClick={()=>{setReturned(false);setGrinchOpen(true);}}>🎁 <span>Это тебе</span></button>
        </div>
      </div>
      <div className="holiday-preview-art"><span className="holiday-scene-halo"/><HolidayTree className="holiday-tree"/><span className="holiday-scene-spark holiday-spark-one">✧</span><span className="holiday-scene-spark holiday-spark-two">✦</span></div>
      <div className="holiday-hanging-bauble holiday-bauble-red" aria-hidden="true"/><div className="holiday-hanging-bauble holiday-bauble-gold" aria-hidden="true"/>
    </section>}
    {!home&&controlsTarget&&createPortal(<div className="holiday-profile-controls"><span>Праздничные эффекты</span><div>
      <button type="button" className="holiday-snow-toggle" aria-pressed={snow} onClick={()=>setSnow(value=>{localStorage.setItem('tdv_holiday_snow',value?'off':'on');return !value;})}>❄ Снег {snow?'вкл':'выкл'}</button>
      <button type="button" ref={giftRef} className="holiday-gift-button" aria-label="Открыть подарок" aria-expanded={grinchOpen} onClick={()=>{setReturned(false);setGrinchOpen(true);const details=controlsTarget.closest('details');if(details)details.open=false;}}>🎁 <span>Подарок</span></button>
    </div></div>,controlsTarget)}
    {grinchOpen&&<aside className="holiday-grinch-card" aria-label="Гринч и подарки">
      <button type="button" className="holiday-grinch-close" aria-label="Закрыть Гринча" onClick={()=>{setGrinchOpen(false);focusGift();}}>×</button>
      <Grinch/>
      <div className="holiday-grinch-copy"><strong>{returned?'Ладно, забирай.':'Подарки? Какие подарки?'}</strong><p role="status">{returned?'Но печенье оставь мне. 🍪':'Я тут просто мимо проходил…'}</p>
        {!returned?<button type="button" className="holiday-return-gifts" onClick={()=>setReturned(true)}>Верни подарки!</button>:<span className="holiday-returned-gifts" aria-label="Подарки возвращены">🎁 🎁 🎁</span>}
      </div>
    </aside>}
  </>;
}
