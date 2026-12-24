export const entityText = value => String(value || '').toUpperCase();
export function entityMoveError(item) {
  if (!item.move_from_entity && !item.move_to_entity) return '';
  const from = entityText(item.move_from_entity).trim(), to = entityText(item.move_to_entity).trim();
  if (!from || !to) return 'Укажите исходную и новую сущность';
  if (/[,;\n/\\]/.test(to)) return 'Для переноса укажите одну новую сущность';
  if (from === to) return 'Исходная и новая сущности совпадают';
  if ((item.original_entity_names || []).some(name => entityText(name).trim() === to)) return 'Объект уже есть в новой сущности';
  return '';
}
