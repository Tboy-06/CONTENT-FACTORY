import { useEffect, useState } from 'react';
import { CheckCircle2, AlertTriangle, X } from 'lucide-react';

/**
 * Short messages when an action finishes or fails (after shadcn/ui's Toast/Sonner).
 * Review used to swallow failed re-rolls, uploads and re-voicing into the console;
 * now every action that declares messages (see `meta` in api/client.ts) reports here.
 * Successes are polite status messages; failures are alerts and stay longer.
 */
export type ToastTone = 'ok' | 'error';
type ToastItem = { id: number; tone: ToastTone; title: string; detail?: string };

let nextId = 1;
let items: ToastItem[] = [];
const listeners = new Set<(list: ToastItem[]) => void>();

function emit() {
  for (const l of listeners) l(items);
}

export function dismissToast(id: number) {
  items = items.filter((t) => t.id !== id);
  emit();
}

export function toast(title: string, opts: { tone?: ToastTone; detail?: string } = {}) {
  const item: ToastItem = { id: nextId++, tone: opts.tone ?? 'ok', title, detail: opts.detail };
  items = [...items.slice(-3), item]; // at most four on screen
  emit();
  window.setTimeout(() => dismissToast(item.id), item.tone === 'error' ? 9000 : 4500);
}

export function Toaster() {
  const [list, setList] = useState<ToastItem[]>(items);
  useEffect(() => {
    listeners.add(setList);
    return () => {
      listeners.delete(setList);
    };
  }, []);

  return (
    <section aria-label="Notifications" className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[340px] max-w-[calc(100vw-2rem)] flex-col gap-2">
      {list.map((t) => (
        <div
          key={t.id}
          role={t.tone === 'error' ? 'alert' : 'status'}
          className="toast pointer-events-auto flex items-start gap-2.5 glass-chrome rounded-[10px] border border-[var(--glass-border)] px-3.5 py-3 text-[13px] text-[var(--tx)] shadow-[0_12px_32px_rgba(0,0,0,0.35)]"
        >
          {t.tone === 'error' ? (
            <AlertTriangle size={16} className="mt-0.5 shrink-0 text-[var(--er)]" aria-hidden="true" />
          ) : (
            <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-[var(--ok)]" aria-hidden="true" />
          )}
          <div className="min-w-0 flex-1">
            <p className="font-medium">{t.title}</p>
            {t.detail && <p className="mt-0.5 break-words text-[12px] text-[var(--mu)]">{t.detail}</p>}
          </div>
          <button
            type="button"
            onClick={() => dismissToast(t.id)}
            aria-label="Dismiss notification"
            className="-mr-1 -mt-0.5 inline-flex h-6 w-6 shrink-0 cursor-pointer items-center justify-center rounded-md text-[var(--mu)] hover:bg-[var(--gl2)] hover:text-[var(--tx)]"
          >
            <X size={14} aria-hidden="true" />
          </button>
        </div>
      ))}
    </section>
  );
}
