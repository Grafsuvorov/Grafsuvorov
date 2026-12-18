import { useEffect, useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';
import '../style/app.css';
import '../style/navigation.css';
import '../style/suggestion-input.css';

const paths = {
  menu: 'M4 6h16M4 12h16M4 18h16', chevron: 'm14 7-5 5 5 5', close: 'm6 6 12 12M6 18 18 6',
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  table: 'M3 4h18v16H3zM3 9h18M9 9v11M15 9v11',
  chart: 'M4 4v16h16M8 16v-5M13 16V7M18 16v-8',
  size: 'M4 4h16v16H4zM4 9h4M4 14h3M9 4v4M14 4v3',
  activity: 'M2 12h5l3-8 4 16 3-8h5',
  layers: 'm12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  calendar: 'M4 5h16v16H4zM8 3v4M16 3v4M4 11h16',
  code: 'm8 7-5 5 5 5M16 7l5 5-5 5M14 3l-4 18',
  key: 'M14 10a5 5 0 1 0-3 4l-7 7H1v-3l7-7M15 6h.01',
  database: 'M20 6c0 2-4 3-8 3S4 8 4 6s4-3 8-3 8 1 8 3ZM4 6v12c0 2 4 3 8 3s8-1 8-3V6M4 12c0 2 4 3 8 3s8-1 8-3',
  copy: 'M9 9h12v12H9zM5 15H3V3h12v2',
  report: 'M5 3h10l4 4v14H5zM14 3v5h5M8 12h8M8 16h6',
  shield: 'm12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6zM8 12l3 3 5-6',
  users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M18 4a4 4 0 0 1 0 7M22 21v-2a4 4 0 0 0-3-4',
  message: 'M3 3h18v14H9l-6 4zM7 8h10M7 12h6',
  help: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20M9 8a3 3 0 0 1 6 0c0 2-3 2-3 5M12 17h.01',
  user: 'M20 21v-2a7 7 0 0 0-14 0v2M13 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8',
};
function Icon({ name }) {
  return <svg className="shell-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name] || paths.grid}/></svg>;
}
function initialCollapsed() { try { return localStorage.getItem('tdv:sidebar:collapsed') === 'true'; } catch { return false; } }

export default function Sidebar({ currentPath, onChangeView, authEnabled, userProfile, currentTheme = 'holiday', onThemeChange, onLogout }) {
  const [collapsed, setCollapsed] = useState(initialCollapsed);
  const [mobile, setMobile] = useState(() => window.matchMedia('(max-width: 900px)').matches);
  const [mobileOpen, setMobileOpen] = useState(false);
  const menuButton = useRef(null), panel = useRef(null), profile = useRef(null);
  const signedIn = authEnabled && Boolean(userProfile);
  const admin = signedIn && userProfile.role === 'admin';
  const support = signedIn && ['support', 'admin'].includes(userProfile.role);
  const engineer = signedIn && ['engineer', 'admin'].includes(userProfile.role);
  const festive = currentTheme === 'holiday';
  const roleLabel = { admin: 'Администратор', engineer: 'Инженер', analyst: 'Аналитик', support: 'Поддержка' }[userProfile?.role] || userProfile?.role;
  const userName = userProfile?.username || userProfile?.email || 'Пользователь';
  const groups = [
    { label: 'Данные', items: [
      ['/', 'Обзор', 'grid'], ['/tables', 'Каталог', 'table'], ['/entities', 'Сущности', 'layers'], ['/releases', 'Релизы', 'calendar'],
    ] },
    { label: 'Мониторинг', items: [
      ['/night-ops', 'Мониторинг', 'activity'], ['/slow-tables', 'Производительность', 'chart'], ['/table-sizes', 'Размеры таблиц', 'size'],
    ] },
    { label: 'Разработка', items: signedIn ? [
      ['/admin/prototype-review', 'Prototype Review', 'code'], ['/key-changes', 'Изменить ключ', 'key'], ['/object-grants', 'Доступ к данным', 'shield'],
      ['/admin/dev-meta', 'DEV Meta', 'database'], ...(engineer ? [['/admin/meta-workspace', 'Meta Workspace', 'layers']] : []),
      ['/admin/dev-copy', 'DEV Copy', 'copy'], ['/admin/engineering', 'Репорты', 'report'],
    ] : [] },
    { label: 'Поддержка', items: support ? [['/support', 'Поддержка', 'shield']] : [] },
    { label: 'Администрирование', items: admin ? [
      ['/admin/users', 'Пользователи', 'users'], ['/admin/feedback/inbox', 'Отзывы', 'message'], ['/admin/architecture', 'Архитектура', 'layers'],
    ] : [] },
  ].filter(group => group.items.length);
  const allItems = groups.flatMap(group => group.items);
  const selected = allItems.filter(([path]) => path === '/' ? currentPath === path : currentPath === path || currentPath.startsWith(path + '/'))
    .sort((a, b) => b[0].length - a[0].length)[0];
  const pageTitle = selected?.[1] || (currentPath === '/account' ? 'Профиль' : currentPath === '/onboarding' ? 'Гид' : currentPath.startsWith('/table/') ? 'Таблица' : currentPath === '/dependencies' ? 'Зависимости' : currentPath === '/login' ? 'Вход' : currentPath.includes('/feedback') ? 'Обратная связь' : 'DWH Контроль');

  useEffect(() => {
    try { localStorage.setItem('tdv:sidebar:collapsed', String(collapsed)); } catch {}
  }, [collapsed]);
  useEffect(() => {
    const media = window.matchMedia('(max-width: 900px)');
    const update = () => { setMobile(media.matches); setMobileOpen(false); };
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  useEffect(() => { setMobileOpen(false); if (profile.current) profile.current.open = false; }, [currentPath]);
  useEffect(() => {
    const outside = event => { if (profile.current && !profile.current.contains(event.target)) profile.current.open = false; };
    const escape = event => { if (event.key === 'Escape' && profile.current?.open) { profile.current.open = false; profile.current.querySelector('summary')?.focus(); } };
    document.addEventListener('pointerdown', outside); document.addEventListener('keydown', escape);
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape); };
  }, []);
  useEffect(() => {
    if (!mobile || !mobileOpen) return;
    const oldOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const focusable = () => [...panel.current.querySelectorAll('a,button')];
    focusable()[0]?.focus();
    const keyboard = event => {
      if (event.key === 'Escape') { setMobileOpen(false); menuButton.current?.focus(); }
      if (event.key === 'Tab') {
        const items = focusable(), first = items[0], last = items.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    document.addEventListener('keydown', keyboard);
    return () => { document.body.style.overflow = oldOverflow; document.removeEventListener('keydown', keyboard); };
  }, [mobile, mobileOpen]);
  const closeDrawer = () => { setMobileOpen(false); if (mobile) menuButton.current?.focus(); };
  const navigateFromSidebar = () => { closeDrawer(); if (profile.current) profile.current.open = false; };
  const navigationItem = ([path, label, icon]) => <NavLink key={path} to={path} end={path === '/'} aria-label={label} title={collapsed && !mobile ? label : undefined} onClick={navigateFromSidebar} className={({ isActive }) => `shell-nav-item${isActive ? ' active' : ''}`}>
    <Icon name={icon}/><span className="shell-nav-label">{label}</span>
  </NavLink>;

  return <>
    <header className="shell-header">
      <div className="shell-header-left">
        <button ref={menuButton} type="button" className="shell-icon-button" aria-label={mobile ? (mobileOpen ? 'Закрыть меню' : 'Открыть меню') : (collapsed ? 'Развернуть меню' : 'Свернуть меню')} aria-controls="application-navigation" aria-expanded={mobile ? mobileOpen : !collapsed} onClick={() => mobile ? setMobileOpen(value => !value) : setCollapsed(value => !value)}><Icon name="menu"/></button>
        <NavLink to="/" className="shell-brand" aria-label="DWH Контроль — главная"><span className="shell-brand-mark" aria-hidden="true"><svg viewBox="0 0 28 28" fill="none"><path d="m14 3 10 5.5L14 14 4 8.5 14 3Z" fill="currentColor" opacity=".85"/><path d="m4 13 10 5.5L24 13M4 18l10 5.5L24 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg></span><span className="shell-brand-name">DWH <span>Контроль</span></span></NavLink>
        <span className="shell-header-divider" aria-hidden="true"/>
        <span className="shell-page-title" title={pageTitle}>{pageTitle}</span>
      </div>
      <details className="shell-profile" ref={profile}>
        <summary aria-label={signedIn ? 'Меню профиля' : 'Оформление'}><span className="shell-avatar" aria-hidden="true">{signedIn ? userName.slice(0, 1).toUpperCase() : <Icon name="user"/>}</span><span className="shell-profile-name">{signedIn ? userName.split('@')[0] : 'Оформление'}</span><span className="shell-profile-arrow" aria-hidden="true">⌄</span></summary>
        <div className="shell-profile-popover">
          {signedIn && <div className="shell-profile-info"><strong>{userName}</strong><span>{roleLabel}</span></div>}
          {signedIn && <NavLink to="/account" onClick={navigateFromSidebar}><Icon name="user"/>Мой профиль</NavLink>}
          <div className="shell-theme"><span>Оформление</span><div><button type="button" aria-pressed={festive} onClick={() => onThemeChange?.('holiday')}>✦ Новогодняя</button><button type="button" aria-pressed={currentTheme === 'dark'} onClick={() => onThemeChange?.('dark')}>Тёмная</button></div></div>
          {festive&&<div id="shell-season-controls" className="shell-season-controls"/>}
          {signedIn ? <button type="button" className="shell-logout" onClick={() => { profile.current.open = false; onLogout?.(); }}>Выйти из аккаунта</button> : authEnabled && <NavLink to="/login" onClick={navigateFromSidebar}>Войти</NavLink>}
        </div>
      </details>
    </header>
    {mobile && mobileOpen && <button type="button" className="shell-backdrop" tabIndex={-1} aria-label="Закрыть боковое меню" onClick={closeDrawer}/>}
    <aside ref={panel} id="application-navigation" className="shell-sidebar" data-collapsed={collapsed} data-open={mobileOpen} inert={mobile && !mobileOpen ? true : undefined} aria-label="Разделы приложения" role={mobile && mobileOpen ? 'dialog' : undefined} aria-modal={mobile && mobileOpen ? true : undefined}>
      <div className="shell-sidebar-heading"><span>Рабочее пространство</span><button type="button" className="shell-icon-button" aria-label={mobile ? 'Закрыть боковое меню' : 'Свернуть меню'} onClick={() => mobile ? closeDrawer() : setCollapsed(true)}><Icon name={mobile ? 'close' : 'chevron'}/></button></div>
      <nav className="shell-nav" aria-label="Основная навигация">{groups.map(group => <section className="shell-nav-group" key={group.label}><h2>{group.label}</h2>{group.items.map(navigationItem)}</section>)}</nav>
      <div className="shell-sidebar-footer">
        {navigationItem(['/onboarding', 'Гид по приложению', 'help'])}
        {signedIn && <button type="button" className="shell-nav-item" aria-label="Обратная связь" title={collapsed && !mobile ? 'Обратная связь' : undefined} onClick={() => { navigateFromSidebar(); onChangeView('/admin/feedback'); }}><Icon name="message"/><span className="shell-nav-label">Обратная связь</span></button>}
      </div>
    </aside>
  </>;
}
