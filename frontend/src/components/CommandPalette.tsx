import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Search, Film, FileText, Plus } from 'lucide-react';
import { useJobs } from '../api/client';

type Item = { id: string; label: string; hint: string; group: 'Go to' | 'Videos' | 'Actions'; path: string; keywords?: string };

const PAGES: Item[] = [
  { id: 'p-overview', label: 'Overview', hint: 'Your videos and what needs attention', group: 'Go to', path: '/' },
  { id: 'p-create', label: 'Create', hint: 'Start a video from a topic or script', group: 'Go to', path: '/create', keywords: 'new make' },
  { id: 'p-niche', label: 'Niche scorer', hint: 'Score a topic before making it', group: 'Go to', path: '/niche-scorer' },
  { id: 'p-pipeline', label: 'Pipeline', hint: 'Every video by step', group: 'Go to', path: '/pipeline', keywords: 'jobs queue render' },
  { id: 'p-vault', label: 'Vault', hint: 'Finished videos and learned rules', group: 'Go to', path: '/vault', keywords: 'library rules' },
  { id: 'p-training', label: 'Training', hint: 'Examples collected for the local model', group: 'Go to', path: '/training', keywords: 'harvester dataset' },
  { id: 'p-settings', label: 'Settings', hint: 'Engines, voices and keys', group: 'Go to', path: '/settings' },
];
const ACTIONS: Item[] = [
  { id: 'a-new', label: 'New video', hint: 'Open Create', group: 'Actions', path: '/create', keywords: 'start make render' },
];

/**
 * Ctrl+K: jump to any page, video or action from the keyboard (after shadcn/ui's
 * Command). A native modal dialog, so focus stays inside and Escape closes it; the
 * input is a combobox driving a listbox, so screen readers follow the highlighted row.
 */
export function CommandPalette({ onNavigate }: { onNavigate: (path: string) => void }) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const listId = useId();
  const { data: jobs = [] } = useJobs();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    const d = dialogRef.current;
    if (!d) return;
    if (open && !d.open) {
      setQuery('');
      setActive(0);
      d.showModal();
      inputRef.current?.focus();
    } else if (!open && d.open) {
      d.close();
    }
  }, [open]);

  const items = useMemo(() => {
    const videos: Item[] = (jobs as any[]).slice(0, 30).map((j) => ({
      id: `v-${j.id}`,
      label: `${j.niche || 'Untitled'} #${j.id}`,
      hint: `${String(j.current_stage || '').toUpperCase() === 'QC1' ? 'Needs review' : String(j.status || '').toLowerCase()}`,
      group: 'Videos',
      path: `/review/${j.id}`,
      keywords: `video review ${j.id}`,
    }));
    const all = [...PAGES, ...ACTIONS, ...videos];
    const q = query.trim().toLowerCase();
    if (!q) return [...PAGES, ...ACTIONS, ...videos.slice(0, 6)];
    return all.filter((it) => `${it.label} ${it.hint} ${it.keywords ?? ''}`.toLowerCase().includes(q));
  }, [jobs, query]);

  const run = (it: Item | undefined) => {
    if (!it) return;
    setOpen(false);
    onNavigate(it.path);
  };

  const onInputKey = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((a) => Math.min(items.length - 1, a + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((a) => Math.max(0, a - 1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      run(items[active]);
    }
  };

  useEffect(() => {
    document.getElementById(`${listId}-${active}`)?.scrollIntoView({ block: 'nearest' });
  }, [active, listId]);

  let lastGroup = '';
  return (
    <dialog
      ref={dialogRef}
      aria-label="Go to a page, video or action"
      onClose={() => setOpen(false)}
      onClick={(e) => {
        if (e.target === dialogRef.current) setOpen(false); // click on the backdrop
      }}
      className="command-palette m-auto mt-[12vh] w-[560px] max-w-[calc(100vw-2rem)] glass-chrome rounded-[12px] border border-[var(--glass-border)] p-0 text-[var(--tx)] shadow-[0_24px_64px_rgba(0,0,0,0.45)]"
    >
      <div className="flex items-center gap-2 border-b border-[var(--ln)] px-3.5">
        <Search size={15} className="shrink-0 text-[var(--faint)]" aria-hidden="true" />
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
          }}
          onKeyDown={onInputKey}
          role="combobox"
          aria-expanded="true"
          aria-controls={listId}
          aria-activedescendant={items[active] ? `${listId}-${active}` : undefined}
          aria-autocomplete="list"
          placeholder="Go to a page, video or action"
          className="h-12 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[var(--faint)]"
        />
        <kbd className="rounded border border-[var(--ln)] bg-[var(--gl2)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--faint)]">Esc</kbd>
      </div>
      <ul id={listId} role="listbox" aria-label="Results" className="max-h-[360px] overflow-y-auto p-1.5">
        {items.length === 0 && <li className="px-3 py-6 text-center text-[13px] text-[var(--mu)]">Nothing matches &ldquo;{query}&rdquo;</li>}
        {items.map((it, i) => {
          const header = it.group !== lastGroup ? it.group : null;
          lastGroup = it.group;
          const Icon = it.group === 'Videos' ? Film : it.group === 'Actions' ? Plus : FileText;
          return (
            <li key={it.id} role="presentation">
              {header && <div className="px-2.5 pb-1 pt-2 text-[11px] text-[var(--faint)]">{header}</div>}
              <div
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseMove={() => setActive(i)}
                onClick={() => run(it)}
                className={`flex h-10 cursor-pointer items-center gap-2.5 rounded-md px-2.5 text-[13px] ${i === active ? 'bg-[var(--row-hover)]' : ''}`}
              >
                <Icon size={15} className="shrink-0 text-[var(--mu)]" aria-hidden="true" />
                <span className="truncate">{it.label}</span>
                <span className="ml-auto truncate text-[12px] text-[var(--faint)]">{it.hint}</span>
              </div>
            </li>
          );
        })}
      </ul>
    </dialog>
  );
}
