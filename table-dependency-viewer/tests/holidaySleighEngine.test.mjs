import test from 'node:test';
import assert from 'node:assert/strict';
import { createSleighRun, advanceSleigh, jumpSleigh, dashSleigh, resizeSleighRun, sleighPace } from '../src/utils/holidaySleighEngine.js';
const tick = (run, seconds) => { for (let i = 0; i < Math.ceil(seconds * 120); i++) advanceSleigh(run, 1 / 120); };
const obstacle = run => run.entities.push({id:run.nextId++,kind:'snowman',x:run.playerX+16,y:0,width:32,height:40});
test('first ten seconds keep the starting pace and later difficulty is capped', () => {
  assert.equal(sleighPace(10).speed,sleighPace(0).speed);
  assert.ok(sleighPace(30).speed < sleighPace(0).speed * 1.1);
  assert.ok(sleighPace(300).speed <= 265);
  assert.ok(sleighPace(300).gapSeconds >= 1.6);
});
test('warmup starts with reachable gifts and no obstacles', () => {
  const run=createSleighRun(360);assert.ok(run.entities.every(e=>e.kind==='gift'));
  tick(run,5);assert.equal(run.lives,3);assert.equal(run.over,false);assert.ok(run.gifts>0);
});
test('double jump is bounded and lands; extra keypresses do not give infinite flight', () => {
  const run=createSleighRun();jumpSleigh(run);tick(run,.15);const first=run.y;
  jumpSleigh(run);assert.equal(run.jumps,2);for(let i=0;i<20;i++)jumpSleigh(run);
  tick(run,.15);assert.ok(run.y>first);assert.ok(run.y<=135);tick(run,3);assert.equal(run.y,0);assert.equal(run.jumps,0);
});
test('three spaced hits end the run, overlapping hazards do not consume all lives', () => {
  const run=createSleighRun(1000);obstacle(run);advanceSleigh(run,1/120);assert.equal(run.lives,2);
  obstacle(run);advanceSleigh(run,1/120);assert.equal(run.lives,2);
  tick(run,2.3);obstacle(run);advanceSleigh(run,1/120);assert.equal(run.lives,1);
  tick(run,2.3);obstacle(run);advanceSleigh(run,1/120);assert.equal(run.lives,0);assert.equal(run.over,true);
  const elapsed=run.elapsed;advanceSleigh(run,1);assert.equal(run.elapsed,elapsed);
});
test('shield absorbs a collision and gives time to recover', () => {
  const run=createSleighRun();run.entities=[{id:1,kind:'shield',x:run.playerX+15,y:10,width:24,height:24}];
  advanceSleigh(run,1/120);assert.ok(run.shieldUntil>run.elapsed);
  obstacle(run);advanceSleigh(run,1/120);assert.equal(run.lives,3);assert.equal(run.shieldUntil,0);
  obstacle(run);advanceSleigh(run,1/120);assert.equal(run.lives,3);
});
test('magnet collects high gifts and gold rewards a larger score', () => {
  const run=createSleighRun();run.entities=[{id:1,kind:'magnet',x:run.playerX+15,y:10,width:24,height:24}];
  advanceSleigh(run,1/120);assert.ok(run.magnetUntil>run.elapsed);
  run.entities=[{id:2,kind:'gold',x:run.playerX+115,y:95,width:24,height:24}];
  advanceSleigh(run,1/120);assert.equal(run.gifts,1);assert.ok(run.score>=50);
});
test('dash has a cooldown and resizing preserves the order of approaching gifts', () => {
  const run=createSleighRun(900);dashSleigh(run);const until=run.dashUntil;dashSleigh(run);assert.equal(run.dashUntil,until);
  const ids=run.entities.map(e=>e.id);resizeSleighRun(run,320);assert.deepEqual(run.entities.map(e=>e.id),ids);
  assert.ok(run.entities.every(e=>e.x>run.playerX));assert.ok(run.playerX+68<320);
});
test('one minute at different frame rates keeps bounded work and the same pace', () => {
  const runs=[createSleighRun(700),createSleighRun(700)];
  for(const [index,dt] of [1/30,1/120].entries()) {
    const run=runs[index];run.hitUntil=Infinity;
    for(let i=0;i<60/dt;i++){advanceSleigh(run,dt);assert.ok(run.entities.length<30);assert.ok(Number.isFinite(run.y));}
    assert.ok(Math.abs(run.elapsed-60)<.01);assert.equal(run.over,false);
  }
  assert.ok(Math.abs(runs[0].speed-runs[1].speed)<.1);assert.ok(Math.abs(runs[0].wave-runs[1].wave)<=1);
});
