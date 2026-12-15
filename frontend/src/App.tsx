import { useState, useEffect, useRef, useCallback, lazy, Suspense } from 'react';
import { Routes, Route, useNavigate, useLocation, useParams, Navigate } from 'react-router-dom';
import { Button } from './components/ui';
import { Toaster } from './components/Toaster';
import { CommandPalette } from './components/CommandPalette';
import {
  LayoutDashboard,
  PlusCircle,
  AlignEndHorizontal,
  Vault as VaultIcon,
  Database,
  Settings as SettingsIcon,
  PanelLeftClose,
  Search,
  Sun,
  Moon,
  Target,
  Plus,
  X
} from 'lucide-react';
import { useConnectivity } from './lib/connectivity';
import { useJobs } from './api/client';
// Each page is loaded on first visit instead of all in one 560 KB bundle.
const Create = lazy(() => import('./pages/Create'));
const Copilot = lazy(() => import('./pages/Copilot'));
const Pipeline = lazy(() => import('./pages/Pipeline'));
const QC1 = lazy(() => import('./pages/QC1'));
const Vault = lazy(() => import('./pages/Vault'));
const Settings = lazy(() => import('./pages/Settings'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Training = lazy(() => import('./pages/Training'));
const Privacy = lazy(() => import('./pages/Privacy'));
const Terms = lazy(() => import('./pages/Terms'));

export type StudioTheme = 'light-glass' | 'dark-glass';

const STAGE_STEP_NUMBER: Record<string, string> = {
  IDEA: '1/4',
  RESEARCH: '1/4',
  SCRIPT: '1/4',
  AUDIO: '2/4',
  PLATES: '3/4',
  VIDEO: '4/4',
  FFMPEG: '4/4'
};

/** An address the studio has no page for used to render an empty main area. */
const PageNotFound = ({ onHome }: { onHome: () => void }) => {
  const location = useLocation();
  return (
    <div className="glass-panel p-8 flex flex-col items-start gap-3 max-w-[560px]">
      <h1 className="page-title">Page not found</h1>
      <p className="text-[13px] text-[var(--mu)]">
        The studio has no page at <span className="timecode text-[var(--tx)]">{location.pathname}</span>
      </p>
      <Button type="button" variant="secondary" onClick={onHome}>
        Go to Overview
      </Button>
    </div>
  );
};

const NavItem = ({ to, icon: Icon, label, badgeCount, isCollapsed, onNavigate }: any) => {
  const location = useLocation();
  const isActive =
    to === '/'
      ? location.pathname === '/'
      : location.pathname === to || location.pathname.startsWith(`${to}/`);
  return (
    <button
      type="button"
      aria-current={isActive ? 'page' : undefined}
      onClick={() => onNavigate(to)}
      title={isCollapsed ? label : undefined}
      className={`w-full text-left flex items-center justify-between gap-2 px-2.5 h-8 rounded-md cursor-pointer transition-colors ${
        isActive
          ? 'nav-active text-[var(--tx)] font-medium'
          : 'text-[var(--mu)] hover:text-[var(--tx)] hover:bg-[var(--glass-btn)]'
      }`}
    >
      <span className="flex items-center gap-2.5 min-w-0">
        <Icon size={16} strokeWidth={1.5} className={`shrink-0 ${isActive ? 'text-[var(--tx)]' : ''}`} />
        {!isCollapsed && <span className="whitespace-nowrap text-[13px] truncate">{label}</span>}
      </span>
      {!isCollapsed && badgeCount !== undefined && badgeCount > 0 && (
        <span className="font-mono text-[11px] text-[var(--mu)] shrink-0">{badgeCount}</span>
      )}
    </button>
  );
};

function syncColorSchemeMeta(activeTheme: StudioTheme) {
  const scheme = activeTheme === 'light-glass' ? 'light' : 'dark';
  let meta = document.querySelector('meta[name="color-scheme"]') as HTMLMetaElement | null;
  if (!meta) {
    meta = document.createElement('meta');
    meta.name = 'color-scheme';
    document.head.appendChild(meta);
  }
  meta.content = scheme;
  document.documentElement.dataset.studioMode = activeTheme;
  try {
    localStorage.setItem('cf_studio_theme', activeTheme);
    localStorage.setItem('color-scheme', scheme);
  } catch {}
}

export default function App() {
  const [isCollapsed, setIsCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem('cf_sidebar_collapsed') === '1';
    } catch {
      return false;
    }
  });
  const toggleSidebar = useCallback(() => {
    setIsCollapsed((c) => {
      try {
        localStorage.setItem('cf_sidebar_collapsed', c ? '0' : '1');
      } catch {}
      return !c;
    });
  }, []);
  const [theme, setTheme] = useState<StudioTheme>(() => {
    try {
      const saved = localStorage.getItem('cf_studio_theme');
      return saved === 'light-glass' ? 'light-glass' : 'dark-glass';
    } catch {
      return 'dark-glass';
    }
  });
  const [globalSearch, setGlobalSearch] = useState('');
  const mainWorkspaceRef = useRef<HTMLElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const navigate = useNavigate();
  const location = useLocation();
  const isOnline = useConnectivity();
  const { data: navJobs = [] } = useJobs();

  const activeRenderJobs = navJobs.filter(
    (j: any) =>
      (j.status === 'RUNNING' || j.status === 'PENDING' || j.status === 'QUEUED') &&
      j.current_stage !== 'QC1' &&
      j.current_stage !== 'READY_TO_PUBLISH' &&
      j.current_stage !== 'PUBLISHED' &&
      j.current_stage !== 'COMPLETED'
  );
  const activeRenderJob = activeRenderJobs[0] || null;

  const pipelineAlertCount = navJobs.filter(
    (j: any) =>
      j.current_stage === 'QC1' ||
      j.status === 'AWAITING_APPROVAL' ||
      (j.status === 'RUNNING' && j.current_stage !== 'PUBLISHED')
  ).length;

  const activeRoomName = location.pathname.startsWith('/create')
    ? 'Create'
    : location.pathname.startsWith('/niche-scorer')
    ? 'Niche scorer'
    : location.pathname.startsWith('/pipeline')
    ? 'Pipeline'
    : location.pathname.startsWith('/review')
    ? 'Review'
    : location.pathname.startsWith('/vault')
    ? 'Vault'
    : location.pathname.startsWith('/training')
    ? 'Training'
    : location.pathname.startsWith('/settings')
    ? 'Settings'
    : location.pathname.startsWith('/privacy')
    ? 'Privacy'
    : location.pathname.startsWith('/terms')
    ? 'Terms'
    : location.pathname === '/'
    ? 'Overview'
    : 'Page not found';

  useEffect(() => {
    syncColorSchemeMeta(theme);
  }, [theme]);

  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === 'cf_studio_theme' && e.newValue) {
        const next: StudioTheme = e.newValue === 'light-glass' ? 'light-glass' : 'dark-glass';
        setTheme(next);
        syncColorSchemeMeta(next);
      }
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        toggleSidebar();
        return;
      }
      // "/" searches the page (Ctrl+K opens the palette, see CommandPalette)
      const t = e.target as HTMLElement | null;
      const typing = !!t && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName));
      if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        searchInputRef.current?.focus();
        searchInputRef.current?.select();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Glass catches the light where the pointer rests (React Bits' Spotlight Card): one
  // listener for the whole studio sets --mx/--my on the panel under the pointer.
  useEffect(() => {
    if (window.matchMedia?.('(hover: none)').matches) return;
    let lit: HTMLElement | null = null;
    let frame = 0;
    const onMove = (e: PointerEvent) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const panel = (e.target as Element | null)?.closest?.('.glass-panel') as HTMLElement | null;
        if (lit && lit !== panel) {
          lit.style.removeProperty('--mx');
          lit.style.removeProperty('--my');
        }
        lit = panel;
        if (!panel) return;
        const r = panel.getBoundingClientRect();
        panel.style.setProperty('--mx', `${Math.round(e.clientX - r.left)}px`);
        panel.style.setProperty('--my', `${Math.round(e.clientY - r.top)}px`);
      });
    };
    document.addEventListener('pointermove', onMove, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener('pointermove', onMove);
    };
  }, []);

  const transitionNavigate = useCallback(
    (to: string) => {
      if (location.pathname === to) return;
      const doc = document as Document & {
        startViewTransition?: (cb: () => void) => { finished: Promise<void> };
      };
      if (!doc.startViewTransition) {
        navigate(to);
        mainWorkspaceRef.current?.focus({ preventScroll: true });
        return;
      }
      const transition = doc.startViewTransition(() => {
        navigate(to);
      });
      transition.finished.finally(() => {
        mainWorkspaceRef.current?.focus({ preventScroll: true });
      });
    },
    [location.pathname, navigate]
  );

  const handleThemeSwitch = useCallback((nextTheme: StudioTheme) => {
    const doc = document as Document & {
      startViewTransition?: (cb: () => void) => { finished: Promise<void> };
    };
    if (!doc.startViewTransition) {
      setTheme(nextTheme);
      return;
    }
    doc.startViewTransition(() => {
      syncColorSchemeMeta(nextTheme);
      setTheme(nextTheme);
    });
  }, []);

  const isLightGlass = theme === 'light-glass';

  useEffect(() => {
    document.title = `${activeRoomName} | Content Factory`;
  }, [activeRoomName]);

  return (
    <div
      className="grid h-screen w-full overflow-hidden"
      style={{ gridTemplateColumns: isCollapsed ? '56px 1fr' : '232px 1fr' }}
    >
      <aside className="glass-chrome flex flex-col h-full overflow-y-auto z-20 border-r border-[var(--glass-border)]">
        {/* Brand row shares the header's height so the two hairlines meet in one line */}
        {/* The brand opens and closes the sidebar (Ctrl+B too), so it is always under the pointer. */}
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!isCollapsed}
          title={isCollapsed ? 'Expand sidebar (Ctrl+B)' : 'Collapse sidebar (Ctrl+B)'}
          className="brand-toggle flex items-center gap-2.5 px-4 h-13 shrink-0 w-full text-left border-b border-[var(--glass-border)] cursor-pointer"
        >
          <span className="brand-mark" aria-hidden="true">
            <span className="tally" data-state="live" />
          </span>
          {!isCollapsed && (
            <span className="flex-1 text-[14px] font-medium tracking-[-0.005em] text-[var(--tx)] whitespace-nowrap">
              Content Factory
            </span>
          )}
          {!isCollapsed && <PanelLeftClose size={15} strokeWidth={1.5} className="brand-toggle-icon text-[var(--faint)]" aria-hidden="true" />}
        </button>

        <nav aria-label="Studio" className="flex flex-col gap-0.5 px-2 pt-3">

        <NavItem to="/" icon={LayoutDashboard} label="Overview" isCollapsed={isCollapsed} onNavigate={transitionNavigate} />
        <NavItem to="/create" icon={PlusCircle} label="Create" isCollapsed={isCollapsed} onNavigate={transitionNavigate} />
        <NavItem to="/niche-scorer" icon={Target} label="Niche scorer" isCollapsed={isCollapsed} onNavigate={transitionNavigate} />
        <NavItem to="/pipeline" icon={AlignEndHorizontal} label="Pipeline" badgeCount={pipelineAlertCount} isCollapsed={isCollapsed} onNavigate={transitionNavigate} />
        <NavItem to="/vault" icon={VaultIcon} label="Vault" isCollapsed={isCollapsed} onNavigate={transitionNavigate} />
        <NavItem to="/training" icon={Database} label="Training" isCollapsed={isCollapsed} onNavigate={transitionNavigate} />
        </nav>

        <div className="mt-auto flex flex-col gap-0.5 px-2 pb-3">
          <NavItem to="/settings" icon={SettingsIcon} label="Settings" isCollapsed={isCollapsed} onNavigate={transitionNavigate} />
        </div>
      </aside>

      <div className="flex flex-col min-w-0 h-full overflow-hidden relative">
        <header className="glass-chrome flex items-center justify-between gap-4 px-8 h-13 z-20 shrink-0 border-b border-[var(--glass-border)]">
          <div className="flex items-center gap-2 text-[13px] text-[var(--mu)] whitespace-nowrap">
            <span>Studio</span>
            <span className="text-[var(--faint)]" aria-hidden="true">/</span>
            <span className="text-[var(--tx)] font-medium">{activeRoomName}</span>
          </div>

          <search aria-label="Search the studio" className="flex-1 max-w-md mx-2">
            <div className="flex items-center gap-2 px-3 h-8 rounded-md border border-[var(--input-border)] bg-[var(--input-bg)] text-[var(--tx)] focus-within:border-[var(--ac)] transition-colors">
              <Search size={14} className="text-[var(--faint)] shrink-0" />
              <input
                ref={searchInputRef}
                type="search"
                value={globalSearch}
                onChange={(e) => {
                  setGlobalSearch(e.target.value);
                  window.dispatchEvent(new CustomEvent('cf-global-search', { detail: e.target.value }));
                  if (location.pathname !== '/') navigate('/');
                }}
                placeholder="Search jobs, assets, and rules"
                aria-label="Search jobs, assets, and rules"
                className="w-full bg-transparent text-[13px] outline-none placeholder:text-[var(--faint)]"
              />
              {globalSearch ? (
                <button
                  type="button"
                  onClick={() => {
                    setGlobalSearch('');
                    window.dispatchEvent(new CustomEvent('cf-global-search', { detail: '' }));
                  }}
                  className="grid place-items-center w-6 h-6 -mr-1.5 rounded text-[var(--faint)] hover:text-[var(--tx)] cursor-pointer"
                  aria-label="Clear search"
                >
                  <X size={13} />
                </button>
              ) : (
                <kbd
                  title="Press / to search this page, Ctrl+K to go anywhere"
                  className="hidden sm:inline-block px-1.5 py-0.5 rounded bg-[var(--gl2)] border border-[var(--ln)] font-mono text-[11px] text-[var(--faint)] leading-none shrink-0"
                >
                  /
                </kbd>
              )}
            </div>
          </search>

          <div className="flex items-center gap-3 text-[12px] text-[var(--mu)]">
            {activeRenderJob && (
              <button
                type="button"
                onClick={() => transitionNavigate('/pipeline')}
                title={`Encoding "${activeRenderJob.niche}". Open pipeline`}
                className="inline-flex items-center gap-2 px-2.5 h-7 rounded-md bg-[var(--gl)] border border-[var(--ln)] hover:border-[var(--ac)] text-[var(--tx)] cursor-pointer transition-colors"
              >
                <span className="tally" data-state="live" aria-hidden="true" />
                <span className="timecode text-[12px]">
                  Rendering #{activeRenderJob.id}
                </span>
                <span className="timecode text-[11px] text-[var(--mu)]">
                  Stage {STAGE_STEP_NUMBER[String(activeRenderJob.current_stage || '').toUpperCase()] || '1/4'}
                </span>
              </button>
            )}

            <span className="flex items-center gap-2" title={isOnline ? 'Cloud services reachable' : 'Offline: jobs run on local engines'}>
              <span className="tally" data-state={isOnline ? 'ok' : 'warn'} aria-hidden="true" />
              {isOnline ? 'Online' : 'Offline'}
            </span>

            <div role="group" aria-label="Theme" className="flex items-center rounded-md border border-[var(--ln)] p-0.5">
              <button
                type="button"
                onClick={() => handleThemeSwitch('dark-glass')}
                aria-pressed={!isLightGlass}
                aria-label="Dark theme"
                className={`grid place-items-center w-7 h-6 rounded cursor-pointer transition-colors ${
                  !isLightGlass ? 'bg-[var(--gl2)] text-[var(--tx)]' : 'hover:text-[var(--tx)]'
                }`}
              >
                <Moon size={13} />
              </button>
              <button
                type="button"
                onClick={() => handleThemeSwitch('light-glass')}
                aria-pressed={isLightGlass}
                aria-label="Light theme"
                className={`grid place-items-center w-7 h-6 rounded cursor-pointer transition-colors ${
                  isLightGlass ? 'bg-[var(--gl2)] text-[var(--tx)]' : 'hover:text-[var(--tx)]'
                }`}
              >
                <Sun size={13} />
              </button>
            </div>

            {!location.pathname.startsWith('/create') && (
              <button
                type="button"
                onClick={() => transitionNavigate('/create')}
                className="btn-fx inline-flex items-center gap-1.5 px-2.5 h-7 shrink-0 whitespace-nowrap rounded-md bg-[var(--glass-btn)] hover:bg-[var(--glass-btn-hover)] text-[var(--tx)] border border-[var(--glass-border)] font-medium text-[12px] cursor-pointer"
              >
                <Plus size={13} />
                <span>New video</span>
              </button>
            )}
          </div>
        </header>

        {!isOnline && (
          <div className="px-6 py-2 border-b border-[var(--ln)] text-[var(--wa)] text-[13px] shrink-0">
            You're offline. Cloud requests are paused and jobs run on local engines.
          </div>
        )}

        <main
          id="main-workspace-container"
          ref={mainWorkspaceRef}
          tabIndex={-1}
          className="flex-1 overflow-y-auto outline-none px-8 pt-8 pb-12 relative bg-transparent"
        >
          <div className="acrylic-shell min-h-full max-w-[1480px] mx-auto">
            <Suspense
              fallback={
                <div role="status" aria-live="polite" className="p-6 text-[13px] text-[var(--mu)]">
                  Loading…
                </div>
              }
            >
            <Routes>
              <Route path="/" element={<Dashboard globalSearch={globalSearch} />} />
              <Route path="/create" element={<Create />} />
              <Route path="/niche-scorer" element={<Copilot />} />
              <Route path="/niche-scorer/:mode" element={<Copilot />} />
              <Route path="/pipeline" element={<Pipeline />} />
              <Route path="/review/:id" element={<QC1 />} />
              <Route path="/vault" element={<Vault />} />
              <Route path="/training" element={<Training />} />
              {/* Old addresses, kept so bookmarks and saved links still work */}
              <Route path="/copilot" element={<Navigate to="/niche-scorer" replace />} />
              <Route path="/copilot/:mode" element={<LegacyRedirect to="/niche-scorer" param="mode" />} />
              <Route path="/qc1/:id" element={<LegacyRedirect to="/review" param="id" />} />
              <Route path="/agents" element={<Navigate to="/settings?tab=system" replace />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="/privacy" element={<Privacy />} />
              <Route path="/terms" element={<Terms />} />
              <Route path="*" element={<PageNotFound onHome={() => transitionNavigate('/')} />} />
            </Routes>
            </Suspense>
          </div>
        </main>
      </div>
      <Toaster />
      <CommandPalette onNavigate={transitionNavigate} />
    </div>
  );
}

function LegacyRedirect({ to, param }: { to: string; param: string }) {
  const params = useParams();
  return <Navigate to={`${to}/${params[param] ?? ''}`} replace />;
}
