import { useEffect, useRef, useState } from 'react';
import { HolidaySleigh } from './HolidayCharacters.jsx';
import { createSleighRun, advanceSleigh, jumpSleigh, dashSleigh, resizeSleighRun } from '../utils/holidaySleighEngine.js';

const BEST_KEY = 'tdv_holiday_sleigh_best';
const HEIGHT = 220;
function readBest() { try { return Number(localStorage.getItem(BEST_KEY)) || 0; } catch { return 0; } }
function snapshot(run) {
  return { score: Math.floor(run.score), gifts: run.gifts, lives: run.lives, best: run.best, over: run.over,
    airborne: run.y > 3, shield: run.elapsed < run.shieldUntil, magnet: run.elapsed < run.magnetUntil,
    dashReady: run.elapsed >= run.dashReadyAt, message: run.elapsed < run.messageUntil ? run.message : '↑ — прыжок · → — рывок со щитом' };
}
function paint(ctx, run, width, height) {
  const ground = height - 26;
  const sky = ctx.createLinearGradient(0, 0, 0, height);
  sky.addColorStop(0, '#10254b'); sky.addColorStop(1, '#3e537f');
  ctx.fillStyle = sky; ctx.fillRect(0, 0, width, height);
  ctx.fillStyle = '#fff2bb'; ctx.beginPath(); ctx.arc(width - 60, 38, 16, 0, Math.PI * 2); ctx.fill();
  for (let i = 0; i < 18; i++) {
    ctx.fillStyle = i % 3 ? '#c7e9ff80' : '#fff1b9';
    ctx.fillRect((i * 89 + 21) % width, 14 + (i * 31) % 85, i % 3 ? 1.3 : 2, i % 3 ? 1.3 : 2);
  }
  for (let layer = 0; layer < 2; layer++) {
    const gap = layer ? 135 : 175;
    const offset = (run.elapsed * (layer ? 18 : 9)) % gap;
    ctx.fillStyle = layer ? '#194454' : '#1f3d5a';
    for (let x = -gap - offset; x < width + gap; x += gap) {
      const h = (layer ? 60 : 80) + (Math.floor((x + offset) / gap) % 3) * 8;
      ctx.beginPath(); ctx.moveTo(x, ground - h); ctx.lineTo(x - 30, ground + 4); ctx.lineTo(x + 30, ground + 4); ctx.closePath(); ctx.fill();
    }
  }
  ctx.fillStyle = '#d7eaf7'; ctx.beginPath(); ctx.moveTo(0, ground + 4);
  for (let x = 0; x <= width + 16; x += 16) ctx.lineTo(x, ground + 3 + Math.sin(x / 90 + run.elapsed * .5) * 3);
  ctx.lineTo(width, height); ctx.lineTo(0, height); ctx.fill();
  ctx.fillStyle = '#f7fcff'; ctx.fillRect(0, ground + 10, width, height - ground - 10);
  for (const entity of run.entities) {
    const x = entity.x, y = ground - entity.y - entity.height, w = entity.width, h = entity.height;
    ctx.save();
    if (entity.kind === 'gift' || entity.kind === 'gold') {
      ctx.fillStyle = entity.kind === 'gold' ? '#ffcf55' : ['#fa577b', '#8b8afb', '#3ccbab'][entity.id % 3];
      ctx.fillRect(x, y + 4, w, h - 4); ctx.fillRect(x - 2, y + 1, w + 4, 6);
      ctx.fillStyle = entity.kind === 'gold' ? '#fff4be' : '#ffe4a0'; ctx.fillRect(x + 9, y + 1, 5, h - 1);
      ctx.strokeStyle = '#ffe4a0'; ctx.lineWidth = 2; ctx.beginPath(); ctx.ellipse(x + 8, y, 5, 3, .5, 0, Math.PI * 2); ctx.ellipse(x + 16, y, 5, 3, -.5, 0, Math.PI * 2); ctx.stroke();
    } else if (entity.kind === 'snowman') {
      ctx.fillStyle = '#f2fbff'; ctx.beginPath(); ctx.arc(x + 16, y + 27, 14, 0, Math.PI * 2); ctx.arc(x + 16, y + 9, 10, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#ed5274'; ctx.fillRect(x + 6, y + 15, 20, 5); ctx.fillRect(x + 23, y + 18, 5, 10);
      ctx.fillStyle = '#20354d'; ctx.fillRect(x + 11, y + 6, 2, 2); ctx.fillRect(x + 20, y + 6, 2, 2); ctx.fillRect(x + 15, y + 24, 3, 3);
      ctx.fillStyle = '#ffb554'; ctx.beginPath(); ctx.moveTo(x + 16, y + 9); ctx.lineTo(x + 28, y + 11); ctx.lineTo(x + 16, y + 13); ctx.fill();
    } else if (entity.kind === 'fir') {
      ctx.fillStyle = '#2bc78d'; ctx.beginPath(); ctx.moveTo(x + w / 2, y); ctx.lineTo(x, y + h); ctx.lineTo(x + w, y + h); ctx.closePath(); ctx.fill();
      ctx.fillStyle = '#e6f9ff'; ctx.beginPath(); ctx.moveTo(x + w / 2, y); ctx.lineTo(x + 8, y + 14); ctx.lineTo(x + 20, y + 10); ctx.fill();
    } else if (entity.kind === 'ice') {
      ctx.fillStyle = '#a9e7ff'; ctx.beginPath(); ctx.moveTo(x + 4, y + h); ctx.lineTo(x, y + 10); ctx.lineTo(x + 14, y); ctx.lineTo(x + w, y + 5); ctx.lineTo(x + w - 2, y + h); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = '#eefaff'; ctx.beginPath(); ctx.moveTo(x + 14, y + 3); ctx.lineTo(x + 19, y + 22); ctx.stroke();
    } else {
      ctx.fillStyle = entity.kind === 'shield' ? '#64d8fa' : '#ffdc73'; ctx.beginPath(); ctx.arc(x + 12, y + 12, 14, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#1e3554'; ctx.font = 'bold 18px sans-serif'; ctx.textAlign = 'center'; ctx.fillText(entity.kind === 'shield' ? '❄' : '★', x + 12, y + 18);
    }
    ctx.restore();
  }
  if (run.elapsed < run.shieldUntil || run.elapsed < run.dashUntil) {
    ctx.strokeStyle = '#8eeaff'; ctx.fillStyle = '#8eeaff20'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(run.playerX + 32, ground - run.y - 21, 37, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  }
  if (run.elapsed < run.magnetUntil) {
    ctx.setLineDash([3, 8]); ctx.strokeStyle = '#ffe4a04d'; ctx.beginPath(); ctx.ellipse(run.playerX + 30, ground - run.y - 20, 110, 65, 0, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
  }
}

export default function HolidaySleighGame({ active }) {
  const canvas = useRef(null), player = useRef(null), commands = useRef({}), pausedRef = useRef(false);
  const best = useRef(null);
  if (best.current === null) best.current = readBest();
  const [round, setRound] = useState(0), [paused, setPaused] = useState(false);
  const [hud, setHud] = useState(() => snapshot(createSleighRun(600, best.current)));
  useEffect(() => {
    if (!active || !canvas.current) return;
    const element = canvas.current, ctx = element.getContext('2d');
    if (!ctx) return;
    const run = createSleighRun(600, best.current);
    let width = 600, dpr = 1, frame = null, previous = 0, accumulated = 0, lastHud = 0, inView = true, disposed = false;
    pausedRef.current = false; setPaused(false);
    const saveBest = () => { best.current = Math.max(best.current, run.best); try { localStorage.setItem(BEST_KEY, String(best.current)); } catch { /* optional preference */ } };
    const render = () => {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      paint(ctx, run, width, HEIGHT);
      if (player.current) {
        player.current.style.transform = `translate3d(${run.playerX}px,${HEIGHT - 26 - run.y - 43}px,0) rotate(${run.vy > 0 ? -7 : 0}deg)`;
        player.current.style.opacity = run.elapsed < run.hitUntil && Math.floor(run.elapsed * 10) % 2 ? '.4' : '1';
      }
    };
    const publish = () => setHud(snapshot(run));
    const tick = timestamp => {
      frame = null;
      if (disposed || document.hidden || !inView || pausedRef.current || run.over) return;
      if (previous) accumulated += Math.min(.05, (timestamp - previous) / 1000);
      previous = timestamp;
      while (accumulated >= 1 / 120 && !run.over) { advanceSleigh(run, 1 / 120); accumulated -= 1 / 120; }
      render();
      if (timestamp - lastHud >= 200 || run.over) { publish(); lastHud = timestamp; }
      if (run.over) { saveBest(); return; }
      frame = requestAnimationFrame(tick);
    };
    const wake = () => {
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null; previous = 0; accumulated = 0;
      if (!disposed && !document.hidden && inView && !pausedRef.current && !run.over) frame = requestAnimationFrame(tick);
    };
    const resize = () => {
      width = Math.max(240, element.getBoundingClientRect().width);
      dpr = Math.min(2, window.devicePixelRatio || 1);
      element.width = Math.round(width * dpr); element.height = Math.round(HEIGHT * dpr);
      resizeSleighRun(run, width); render();
    };
    const jump = () => { if (!pausedRef.current && !document.hidden) jumpSleigh(run); };
    const dash = () => { if (!pausedRef.current && !document.hidden) dashSleigh(run); };
    commands.current = { jump, dash, pause: () => { pausedRef.current = !pausedRef.current; setPaused(pausedRef.current); wake(); } };
    const key = event => {
      if (run.over || pausedRef.current) return;
      if (event.target?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(event.target?.tagName || '')) return;
      const headerEdge = Math.max(0, document.querySelector('.topnav')?.getBoundingClientRect().bottom || 0);
      const fields = [...document.querySelectorAll('[data-holiday-game]')].filter(field => { const rect = field.getBoundingClientRect(); return rect.width > 0 && rect.bottom > headerEdge + 15 && rect.top < innerHeight; });
      const selected = fields.find(field => field === document.activeElement) || fields[0];
      if (selected !== element || event.code === 'Space' && document.activeElement !== element) return;
      if (['Space', 'ArrowUp', 'ArrowRight'].includes(event.code)) {
        event.preventDefault();
        if (event.repeat) return;
        if (event.code === 'ArrowRight') dash(); else jump();
      }
    };
    const sizeObserver = new ResizeObserver(resize); sizeObserver.observe(element);
    const viewObserver = new IntersectionObserver(entries => { inView = entries[0].isIntersecting; wake(); }); viewObserver.observe(element);
    window.addEventListener('keydown', key); document.addEventListener('visibilitychange', wake);
    resize(); publish(); wake();
    return () => {
      disposed = true; if (frame !== null) cancelAnimationFrame(frame); saveBest(); commands.current = {};
      sizeObserver.disconnect(); viewObserver.disconnect(); window.removeEventListener('keydown', key); document.removeEventListener('visibilitychange', wake);
    };
  }, [active, round]);
  if (!active) return null;
  return <section className="holiday-run-game" aria-label="Заезд на санях">
    <div className="holiday-run-head"><div><strong>Подарочный экспресс</strong><p>↑ или тап — двойной прыжок · → — рывок со щитом</p></div><div className="holiday-run-stats"><span aria-label={`Осталось жизней: ${hud.lives}`}>{'♥'.repeat(hud.lives)}<i>{'♡'.repeat(3 - hud.lives)}</i></span><span>🎁 {hud.gifts}</span><span>{hud.score} очков</span><span>Рекорд {hud.best}</span></div></div>
    <div className="holiday-run-field">
      <canvas ref={canvas} data-holiday-game data-airborne={hud.airborne} tabIndex={0} aria-label="Поле игры. Стрелка вверх — прыжок, вправо — рывок." onPointerDown={() => { canvas.current?.focus(); commands.current.jump?.(); }} />
      <div ref={player} className="holiday-run-player" aria-hidden="true"><HolidaySleigh /></div>
      {(paused || hud.over) && <div className="holiday-run-overlay"><strong>{hud.over ? 'Мешок собран!' : 'Небольшая передышка'}</strong><span>{hud.over ? `${hud.gifts} подарков · ${hud.score} очков. Загрузка продолжается.` : 'Загрузка продолжает работать.'}</span><button type="button" onClick={() => hud.over ? setRound(value => value + 1) : commands.current.pause?.()}>{hud.over ? 'Ещё заезд' : 'Продолжить'}</button></div>}
    </div>
    <div className="holiday-run-footer"><div className="holiday-run-controls"><button type="button" disabled={hud.over || paused} onClick={() => commands.current.jump?.()}>Прыжок ↑</button><button type="button" disabled={hud.over || paused || !hud.dashReady} onClick={() => commands.current.dash?.()}>Рывок →</button><button type="button" disabled={hud.over} onClick={() => commands.current.pause?.()}>{paused ? 'Продолжить' : 'Пауза'}</button></div><span role="status">{hud.shield ? '❄ Щит активен' : hud.magnet ? '★ Магнит активен' : hud.message}</span></div>
  </section>;
}
