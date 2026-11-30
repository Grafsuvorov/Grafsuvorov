import { useEffect, useState } from 'react';
import { observeHolidayLoads } from '../utils/holidayLoadFeedback.js';
import { Grinch, HolidaySleigh } from './HolidayCharacters.jsx';

export default function HolidayLoadFeedback() {
  const [result, setResult] = useState(null);
  useEffect(() => observeHolidayLoads(kind => setResult({ kind, id: Date.now() })), []);
  useEffect(() => {
    if (!result) return;
    const timer = window.setTimeout(() => setResult(null), 5000);
    return () => window.clearTimeout(timer);
  }, [result]);
  if (!result) return null;
  const failed = result.kind === 'error';
  return <aside className={`holiday-load-feedback ${failed ? 'holiday-load-failed' : ''}`} aria-label="Новогодняя реакция на загрузку">
    {failed ? <Grinch /> : <HolidaySleigh className="holiday-feedback-sleigh" />}
    <div role="status" aria-live="polite"><strong>{failed ? 'Кажется, тут был Гринч.' : 'Подарки доставлены!'}</strong><span>{failed ? 'Не всё доехало. Проверь сообщение об ошибке.' : 'Готово. Можно распаковывать 🎁'}</span></div>
    <button type="button" aria-label="Закрыть реакцию на загрузку" onClick={() => setResult(null)}>×</button>
  </aside>;
}
