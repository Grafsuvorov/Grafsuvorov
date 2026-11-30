import { useId } from 'react';

export function Grinch() {
  const id = useId().replaceAll(':', '');
  return <svg viewBox="0 0 220 240" fill="none" aria-hidden="true" className="holiday-grinch">
    <defs><linearGradient id={`${id}-fur`} x1="55" y1="72" x2="163" y2="192" gradientUnits="userSpaceOnUse"><stop stopColor="#c5ed68"/><stop offset=".5" stopColor="#91ce40"/><stop offset="1" stopColor="#60a62e"/></linearGradient><linearGradient id={`${id}-hat`} x1="70" y1="10" x2="167" y2="91" gradientUnits="userSpaceOnUse"><stop stopColor="#ff6680"/><stop offset="1" stopColor="#c72148"/></linearGradient></defs>
    <path d="M46 217q16-32 63-34 48 2 66 34l8 23H36Z" fill="#ce2d4d"/>
    <path d="M82 179q28-14 53 0l-2 22q-24 22-48-1Z" fill="#79b836"/>
    <path d="m55 207 11-9 10 11 10-9 12 14 12-12 12 12 11-14 10 8 10-10 12 9" stroke="#fff5db" strokeWidth="16" strokeLinecap="round" strokeLinejoin="round"/>
    <path d="M57 86 39 77l5 17-19 1 15 14-16 10 16 8-8 13 15 4q3 34 30 50l8-8 6 14 9-9 11 13 10-12 10 9 6-13 9 7q29-15 32-50l16-5-10-12 17-9-15-12 14-12-18-2 5-18-19 10Q111 63 57 86Z" fill={`url(#${id}-fur)`}/>
    <path d="M44 129q2 32 33 42-13-12-14-29M176 127q-2 30-32 43 12-12 12-28" fill="#74b83b"/>
    <path d="M57 85q-1-59 42-68 48-15 71 30l-20 32Z" fill={`url(#${id}-hat)`}/>
    <path d="M123 18q34-9 54 22l4 22" stroke="#e43b5a" strokeWidth="21" strokeLinecap="round"/>
    <path d="M75 43q23-25 53-19M77 57q28-28 53-26" stroke="#ff9ca7" strokeOpacity=".4" strokeWidth="3" strokeLinecap="round"/>
    <circle cx="183" cy="65" r="16" fill="#fff5df"/><circle cx="188" cy="61" r="8" fill="#fffbed"/>
    <path d="M51 89q58-28 112-1" stroke="#fff4dc" strokeWidth="23" strokeLinecap="round"/>
    <path d="M55 83q51-22 104-1" stroke="#fffdf1" strokeWidth="9" strokeLinecap="round"/>
    <path d="M56 111q11-13 32 5l-3 4q-16-7-29-9M163 110q-10-13-32 7l4 4q15-9 28-11" fill="#315f27"/>
    <path d="M59 124q18-13 33 4-8 18-25 9Z" fill="#f7df79"/><path d="M128 129q15-19 32-6l-4 14q-17 12-28-8Z" fill="#f7df79"/>
    <ellipse cx="82" cy="129" rx="3.5" ry="6" fill="#303f24"/><ellipse cx="139" cy="129" rx="3.5" ry="6" fill="#303f24"/>
    <path d="M102 140q9-9 18 0-3 8-9 8-6-1-9-8Z" fill="#5b9b2d"/>
    <path d="M58 148q51 38 105-6-15 42-54 42-31-2-51-36Z" fill="#477f2e"/>
    <path d="M65 151q47 24 90-2-19 19-44 20-26-2-46-18Z" fill="#fff2c9"/>
    <path d="m50 143 8 10 11-6M153 144l11 4 8-12" stroke="#3d782b" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>
    <path d="M88 180q22 12 45-2M50 131l9 2M165 132l8-3" stroke="#b8e759" strokeWidth="3" strokeLinecap="round"/>
  </svg>;
}

export function HolidayBranch() {
  return <svg viewBox="0 0 120 86" fill="none" aria-hidden="true">
    <path d="M5 10q46 5 105 19" stroke="#b38b55" strokeWidth="3" strokeLinecap="round"/>
    <path d="m14 12-5-9m12 11-2-12m10 14 3-12m5 14 6-13m-9 12-6 10m16-8-4 11m13-9 7-13m-4 14-1 12m9-10 11-12m-7 13 2 12m8-10 12-9m-8 11 4 11m8-8 10-7" stroke="#358d69" strokeWidth="4" strokeLinecap="round"/>
    <path d="m10 8 18 4m13 3 18 4m15 3 18 4" stroke="#d5efdf" strokeWidth="3" strokeLinecap="round"/>
    <g className="holiday-sprig-ornament"><path d="M52 20v22" stroke="#efd69b"/><path d="M47 41h10v5H47Z" fill="#e8ca80"/><circle cx="52" cy="60" r="16" fill="#d74664"/><path d="M42 50q-6 8-2 15" stroke="#ffb9c7" strokeWidth="3" strokeLinecap="round"/><path d="M52 50v20m-9-15 18 10m-18 0 18-10m-12-8 3 3 3-3m-3 26-3-3-3 3" stroke="#fff3dc" strokeWidth="1.3" strokeLinecap="round"/></g>
    <g className="holiday-sprig-ornament"><path d="M93 27v16" stroke="#efd69b"/><path d="m93 41 4 9 10 1-8 6 3 10-9-5-9 5 3-10-8-6 10-1Z" fill="#ffe0a0" stroke="#f5c46f"/><path d="m93 46-2 7-6 1" stroke="#fff9dc" strokeWidth="2" strokeLinecap="round"/></g>
    <circle cx="24" cy="24" r="3" fill="#e75c72"/><circle cx="31" cy="26" r="3" fill="#d33b59"/>
  </svg>;
}

export function HolidaySleigh({ className = '' }) {
  return <svg className={className} viewBox="0 0 110 70" fill="none" aria-hidden="true">
    <path d="M18 25h22v29H18Z" fill="#ef4265"/><path d="M16 24h27v8H16Z" fill="#ff7790"/><path d="M27 24h6v29h-6Z" fill="#ffdf78"/>
    <path d="M44 21q4-17 17-11 12 5 8 18Z" fill="#ef4265"/><circle cx="70" cy="25" r="5" fill="#fff5df"/>
    <circle cx="55" cy="28" r="12" fill="#ffcca1"/><path d="M43 28q12 17 25 0-1 25-14 24-12-3-11-24Z" fill="#fff5df"/>
    <path d="M40 43q14-9 29 0l5 15H36Z" fill="#ef4265"/>
    <path d="M12 44q33 13 62-2l9-12h15q-2 26-28 29H26Z" fill="#d9294f"/><path d="M11 44q34 15 63-2l9-12h15" stroke="#ffdc73" strokeWidth="4" strokeLinecap="round"/>
    <path d="M25 59v5m43-5v5M9 64h77q14 0 15-10" stroke="#ffdc73" strokeWidth="4" strokeLinecap="round"/>
    <path d="M91 12v8m-4-4h8" stroke="#fff5df" strokeWidth="2" strokeLinecap="round"/>
  </svg>;
}
