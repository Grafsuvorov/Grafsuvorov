// A new key gives existing users the festive default on first visit after rollout.
// Explicit choices made with the public switch persist across reloads.
export const HOLIDAY_THEME_KEY = 'tdv_theme:holiday-public-v1';

export function resolveAppTheme(preference) {
  return preference === 'dark' ? 'dark' : 'holiday';
}

export function holidayGreeting(date = new Date()) {
  return date.getMonth() === 0 ? 'С Новым годом!' : 'С наступающим!';
}
