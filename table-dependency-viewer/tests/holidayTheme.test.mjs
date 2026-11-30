import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveAppTheme } from '../src/utils/holidayTheme.js';

test('holiday is the default for all accounts, including without authentication', () => {
  for (const profile of [null, {}, { role: 'admin' }, { role: 'analyst' }, { email: 'other@rusal.com' }]) {
    for (const preference of [undefined, null, '', 'light', 'invalid', 'holiday']) {
      assert.equal(resolveAppTheme(preference, profile), 'holiday');
    }
  }
});

test('every user can retain an explicit dark theme choice', () => {
  for (const profile of [null, { role: 'admin' }, { role: 'analyst' }]) {
    assert.equal(resolveAppTheme('dark', profile), 'dark');
    assert.equal(resolveAppTheme('holiday', profile), 'holiday');
  }
});

test('greeting says upcoming before January and Happy New Year in January', async () => {
  const { holidayGreeting } = await import('../src/utils/holidayTheme.js');
  assert.equal(holidayGreeting(new Date(2026, 10, 30)), 'С наступающим!');
  assert.equal(holidayGreeting(new Date(2026, 11, 31)), 'С наступающим!');
  assert.equal(holidayGreeting(new Date(2027, 0, 1)), 'С Новым годом!');
});
