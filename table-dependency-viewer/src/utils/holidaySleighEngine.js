export function createSleighRun(width = 600, best = 0) {
  const playerX = Math.min(78, Math.max(38, width * .12));
  const welcome = [8, 35, 60, 35].map((y, i) => ({ id: i + 1, kind: 'gift', x: playerX + 150 + i * 65, y, width: 24, height: 24 }));
  return { width, playerX, y: 0, vy: 0, jumps: 0,
    elapsed: 0, score: 0, gifts: 0, combo: 0, lives: 3, best, speed: 180, entities: welcome, wave: 0,
    nextWave: .8, nextId: 5, hitUntil: 0, shieldUntil: 0, magnetUntil: 0, dashUntil: 0,
    dashReadyAt: 0, jumpBufferUntil: 0, message: 'Собери первые подарки', messageUntil: 5, over: false };
}

export function sleighPace(seconds) {
  return { speed: Math.min(265, 180 + Math.max(0, seconds - 15) * .6),
    gapSeconds: Math.max(1.6, 2.1 - seconds / 300) };
}

export function resizeSleighRun(run, width) {
  const nextX = Math.min(78, Math.max(38, width * .12));
  const scale = Math.max(1, width - nextX) / Math.max(1, run.width - run.playerX);
  run.entities.forEach(entity => { entity.x = nextX + (entity.x - run.playerX) * scale; });
  run.width = width; run.playerX = nextX;
}

export function jumpSleigh(run) {
  if (run.over) return;
  if (run.jumps >= 2) { run.jumpBufferUntil = run.elapsed + .12; return; }
  run.vy = run.jumps === 0 ? 440 : 385;
  run.jumps += 1;
}

export function dashSleigh(run) {
  if (run.over || run.elapsed < run.dashReadyAt) return;
  run.dashUntil = run.elapsed + .65;
  run.dashReadyAt = run.elapsed + 5;
}

function addWave(run) {
  const base = run.width + 30;
  const add = (kind, dx, y = 0) => {
    const hazard = ['snowman', 'ice', 'fir'].includes(kind);
    run.entities.push({ id: run.nextId++, kind, x: base + dx, y, width: hazard ? 32 : 24,
      height: kind === 'snowman' ? 40 : kind === 'fir' ? 44 : hazard ? 25 : 24 });
  };
  const variant = run.elapsed < 7 ? 0 : run.wave % 5;
  let tail = 240;
  if (variant === 0) [0, 60, 120, 180, 240].forEach((dx, i) => add('gift', dx, i < 3 ? 6 + i * 26 : 6 + (4 - i) * 26));
  if (variant === 1) { add('snowman', 80); add('gift', 60, 68); add('gift', 130, 100); add('gift', 220, 46); }
  if (variant === 2) { add('shield', 0, 14); add('ice', 150); add('gift', 215, 60); tail = 215; }
  if (variant === 3) { add('magnet', 0, 34); [70, 130, 190, 250].forEach((dx, i) => add('gift', dx, 20 + i * 16)); tail = 250; }
  if (variant === 4) { add('fir', 90); add('gold', 100, 88); add('gift', 180, 42); tail = 180; }
  run.wave += 1;
  run.nextWave = run.elapsed + tail / run.speed + sleighPace(run.elapsed).gapSeconds;
}

export function advanceSleigh(run, seconds) {
  if (run.over) return;
  const dt = Math.min(Math.max(seconds, 0), 1 / 30);
  run.elapsed += dt;
  run.speed = sleighPace(run.elapsed).speed;
  run.vy -= 1250 * dt;
  run.y = Math.max(0, Math.min(135, run.y + run.vy * dt));
  if (run.y === 135) run.vy = Math.min(0, run.vy);
  if (run.y === 0) {
    run.vy = 0; run.jumps = 0;
    if (run.jumpBufferUntil > run.elapsed) { run.jumpBufferUntil = 0; jumpSleigh(run); }
  }
  if (run.elapsed >= run.nextWave) addWave(run);
  const travel = run.speed * dt * (run.elapsed < run.dashUntil ? 1.18 : 1);
  const remaining = [];
  for (const entity of run.entities) {
    entity.x -= travel;
    if (entity.x + entity.width < -10) continue;
    const hazard = ['snowman', 'ice', 'fir'].includes(entity.kind);
    const overlap = run.playerX + 9 < entity.x + entity.width - 3 && run.playerX + 53 > entity.x + 3
      && run.y + 5 < entity.y + entity.height && run.y + 34 > entity.y;
    const attracted = !hazard && run.elapsed < run.magnetUntil && Math.abs(entity.x - run.playerX - 30) < 130;
    if (!overlap && !attracted) { remaining.push(entity); continue; }
    if (!hazard) {
      if (entity.kind === 'shield') { run.shieldUntil = run.elapsed + 8; run.message = 'Щит на 8 секунд'; }
      else if (entity.kind === 'magnet') { run.magnetUntil = run.elapsed + 10; run.message = 'Магнит! Подарки летят сами'; }
      else { run.gifts += 1; run.combo += 1; run.score += (entity.kind === 'gold' ? 50 : 10) * Math.min(4, 1 + Math.floor(run.combo / 5)); run.message = run.combo % 5 === 0 ? `Серия: ${run.combo} подарков!` : 'Подарок в мешке'; }
      run.messageUntil = run.elapsed + 2;
    } else if (run.elapsed >= run.hitUntil) {
      if (run.elapsed < run.shieldUntil || run.elapsed < run.dashUntil) { run.message = 'Щит сработал!'; run.shieldUntil = 0; }
      else { run.lives -= 1; run.combo = 0; run.message = run.lives > 0 ? 'Ничего, едем дальше!' : 'Заезд окончен'; }
      run.hitUntil = run.elapsed + 2.2;
      run.messageUntil = run.elapsed + 2;
      run.over = run.lives <= 0;
    }
  }
  run.entities = remaining;
  run.score += dt * 2;
  run.best = Math.max(run.best, Math.floor(run.score));
}
