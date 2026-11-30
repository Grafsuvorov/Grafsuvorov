// Personal visual preview, separate from the existing admin light theme.
export const HOLIDAY_THEME_OWNER = 'nikita.suvorov@rusal.com';
export const HOLIDAY_THEME_KEY = `tdv_theme:${HOLIDAY_THEME_OWNER}`;

export function canPreviewHolidayTheme(profile) {
  return String(profile?.email || '').trim().toLowerCase() === HOLIDAY_THEME_OWNER;
}

export function resolveAppTheme(preference, profile) {
  if (canPreviewHolidayTheme(profile)) return preference === 'holiday' || preference === 'light' ? 'holiday' : 'dark';
  return profile?.role === 'admin' && preference === 'light' ? 'light' : 'dark';
}

export function holidayGreeting(date = new Date()) {
  return date.getMonth() === 0 ? 'С Новым годом!' : 'С наступающим!';
}
