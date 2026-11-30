import test from 'node:test';
import assert from 'node:assert/strict';
import { canPreviewHolidayTheme, resolveAppTheme } from '../src/utils/holidayTheme.js';
const owner = { email: 'Nikita.Suvorov@rusal.com', role: 'admin' };
test('holiday preview belongs to the exact owner account, not other admins or similar emails', () => {
  assert.equal(canPreviewHolidayTheme(owner), true);
  for (const profile of [null, {}, { role: 'admin', email: 'other@rusal.com' },
    { email: 'nikita.suvorov@rusal.com.example' }, { email: 'other+nikita.suvorov@rusal.com' },
    { username: 'Nikita.Suvorov', role: 'admin' }]) assert.equal(canPreviewHolidayTheme(profile), false);
});
test('owner can switch between dark and holiday; the light option maps to the preview', () => {
  assert.equal(resolveAppTheme('holiday', owner), 'holiday');
  assert.equal(resolveAppTheme('dark', owner), 'dark');
  assert.equal(resolveAppTheme('light', owner), 'holiday');
});
test('holiday preference never carries over to another account or logged out page', () => {
  assert.equal(resolveAppTheme('holiday', null), 'dark');
  assert.equal(resolveAppTheme('holiday', { role: 'admin', email: 'other@rusal.com' }), 'dark');
  assert.equal(resolveAppTheme('light', { role: 'admin', email: 'other@rusal.com' }), 'light');
  assert.equal(resolveAppTheme('light', { role: 'analyst' }), 'dark');
});

test('greeting says upcoming before January and Happy New Year in January', async () => {
  const { holidayGreeting } = await import('../src/utils/holidayTheme.js');
  assert.equal(holidayGreeting(new Date(2026, 10, 30)), 'С наступающим!');
  assert.equal(holidayGreeting(new Date(2026, 11, 31)), 'С наступающим!');
  assert.equal(holidayGreeting(new Date(2027, 0, 1)), 'С Новым годом!');
});
