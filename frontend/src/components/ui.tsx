import React, { useEffect, useId, useRef } from 'react';

/**
 * Attaches the mandatory light-dismiss fallback for browsers without native
 * HTMLDialogElement.prototype.closedBy support (e.g. Safari).
 */
export function useDialogLightDismissFallback(
  dialogRef: React.RefObject<HTMLDialogElement | null>,
  enabled: boolean = true
) {
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || !enabled) return;
    if ('closedBy' in HTMLDialogElement.prototype) return;

    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return (
        e.clientX < r.left ||
        e.clientX > r.right ||
        e.clientY < r.top ||
        e.clientY > r.bottom
      );
    };

    let pressedOutside = false;
    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = e.target === dialog && isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && e.target === dialog && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };

    dialog.addEventListener('pointerdown', onPointerDown);
    dialog.addEventListener('pointerup', onPointerUp);
    return () => {
      dialog.removeEventListener('pointerdown', onPointerDown);
      dialog.removeEventListener('pointerup', onPointerUp);
    };
  }, [dialogRef, enabled]);
}

export const Card = ({ children, className = '', ...props }: any) => (
  <div className={`glass-panel p-5 ${className}`} {...props}>
    {children}
  </div>
);

export const Button = ({ children, variant = 'primary', className = '', ...props }: any) => {
  const base =
    'rounded-md font-medium px-3.5 h-8 text-[13px] transition-[color,background-color,border-color,transform] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] active:scale-[0.98] border disabled:opacity-40 disabled:cursor-not-allowed disabled:active:scale-100 cursor-pointer inline-flex items-center justify-center gap-1.5 whitespace-nowrap';
  const variants: Record<string, string> = {
    // A faint top highlight gives the fill depth without a glow.
    primary:
      'bg-[var(--ac)] hover:bg-[var(--ac2)] text-white border-transparent shadow-[inset_0_1px_0_rgba(255,255,255,0.16)]',
    secondary:
      'bg-[var(--gl2)] hover:bg-[var(--row-hover)] text-[var(--tx)] border-[var(--input-border)] shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]',
    danger: 'bg-transparent hover:bg-red-500/10 text-[var(--er)] border-red-500/40',
    ghost: 'bg-transparent text-[var(--mu)] border-transparent hover:bg-[var(--gl2)] hover:text-[var(--tx)]'
  };
  const chosen = variants[variant] || variants.primary;
  return (
    <button className={`${base} ${chosen} ${className}`} {...props}>
      {children}
    </button>
  );
};

export const Badge = ({ children, variant = 'info', className = '' }: any) => {
  const variants: Record<string, string> = {
    info: 'text-[var(--mu)] border border-[var(--ln)]',
    success: 'text-[var(--ok)] border border-[var(--ln)]',
    warning: 'text-[var(--wa)] border border-[var(--ln)]',
    danger: 'text-[var(--er)] border border-[var(--ln)]',
    neutral: 'text-[var(--mu)] border border-[var(--ln)]'
  };
  const chosen = variants[variant] || variants.info;
  return (
    <span
      className={`text-[12px] font-normal px-2 h-5 rounded-[6px] bg-[var(--gl)] inline-flex items-center gap-1.5 whitespace-nowrap ${chosen} ${className}`}
    >
      {children}
    </span>
  );
};

export const Tabs = ({
  tabs,
  activeTab,
  onChange,
  ariaLabel = 'Studio view tabs',
  counts = {}
}: {
  tabs: string[];
  activeTab: string;
  onChange: (next: string) => void;
  ariaLabel?: string;
  counts?: Record<string, number>;
}) => {
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const activateAt = (idx: number) => {
    const wrapped = (idx + tabs.length) % tabs.length;
    const nextTab = tabs[wrapped];
    onChange(nextTab);
    const btn = tabRefs.current[wrapped];
    if (btn) {
      btn.focus();
      btn.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  };

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      {...({ focusgroup: 'tablist nomemory' } as any)}
      className="studio-tablist mb-5 border-b border-[var(--ln)] max-w-full"
    >
      {tabs.map((t: string, idx: number) => {
        const isActive = activeTab === t;
        const count = counts[t];
        return (
          <button
            key={t}
            ref={(el) => {
              tabRefs.current[idx] = el;
            }}
            type="button"
            role="tab"
            aria-selected={isActive}
            tabIndex={isActive ? 0 : -1}
            {...(isActive ? ({ focusgroupstart: '' } as any) : {})}
            onClick={(e) => {
              onChange(t);
              e.currentTarget.scrollIntoView({ block: 'nearest', inline: 'nearest' });
            }}
            onKeyDown={(e) => {
              if (e.key === 'ArrowRight') {
                e.preventDefault();
                activateAt(idx + 1);
              } else if (e.key === 'ArrowLeft') {
                e.preventDefault();
                activateAt(idx - 1);
              } else if (e.key === 'Home') {
                e.preventDefault();
                activateAt(0);
              } else if (e.key === 'End') {
                e.preventDefault();
                activateAt(tabs.length - 1);
              }
            }}
            className={`studio-tab relative px-2.5 h-9 text-[13px] transition-colors cursor-pointer inline-flex items-center gap-2 ${
              isActive ? 'text-[var(--tx)]' : 'text-[var(--mu)] hover:text-[var(--tx)]'
            }`}
          >
            <span>{t}</span>
            {count !== undefined && (
              <span
                className="font-mono text-[11px] text-[var(--faint)]"
              >
                {count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
};

export const Progress = ({
  value,
  max = 100,
  label = 'Progress',
  color,
  className = ''
}: {
  value: number;
  max?: number;
  label?: string;
  color?: string;
  className?: string;
}) => {
  const clamped = Math.max(0, Math.min(max, Number.isFinite(value) ? value : 0));
  return (
    <progress
      value={clamped}
      max={max}
      aria-label={label}
      style={color ? ({ '--progress-fill': color } as React.CSSProperties) : undefined}
      className={`studio-progress ${className}`}
    />
  );
};

export const ProgressRing = ({
  value,
  max = 100,
  size = 54,
  thickness = 4,
  color = 'var(--ac)',
  label,
  centerText
}: {
  value: number;
  max?: number;
  size?: number;
  thickness?: number;
  color?: string;
  label: string;
  centerText?: string;
}) => {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  const display = centerText ?? `${Math.round(pct)}%`;
  return (
    <div className="progress-ring-wrapper" style={{ width: size, height: size }}>
      <progress
        value={Math.round(pct)}
        max={100}
        aria-label={label}
        aria-valuetext={display}
        style={
          {
            '--ring-value': pct,
            '--ring-size': `${size}px`,
            '--ring-thickness': `${thickness}px`,
            '--ring-fill': color
          } as React.CSSProperties
        }
        className="progress-ring"
      />
      <div
        className="progress-ring-content text-[11px] font-mono text-[var(--tx)]"
        aria-hidden="true"
      >
        {display}
      </div>
    </div>
  );
};

export const EmptyState = ({ title, description }: any) => (
  <div className="p-8 text-center glass-panel">
    <h3 className="text-[var(--tx)] font-medium text-sm mb-1">{title}</h3>
    <p className="text-[var(--mu)] text-[13px]">{description}</p>
  </div>
);

export const Modal = ({ isOpen, onClose, title, children }: any) => {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useDialogLightDismissFallback(dialogRef, isOpen);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: 'any' } as any)}
      aria-labelledby={titleId}
      onClose={onClose}
      className="m-auto p-0 bg-transparent border-0 w-full max-w-lg overflow-visible"
    >
      <div className="glass-panel w-full overflow-hidden">
        <div className="flex justify-between items-center px-4 h-12 border-b border-[var(--ln)]">
          <h1 id={titleId} className="font-medium text-[15px] text-[var(--tx)]">
            {title}
          </h1>
          <button
            type="button"
            onClick={() => dialogRef.current?.close()}
            aria-label="Close dialog"
            className="grid place-items-center w-8 h-8 -mr-2 rounded-md text-[var(--mu)] hover:text-[var(--tx)] hover:bg-[var(--gl2)] text-xl leading-none cursor-pointer"
          >
            &times;
          </button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </dialog>
  );
};

export const ConfirmDialog = ({
  isOpen,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'danger',
  onConfirm,
  onCancel
}: {
  isOpen: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'danger' | 'primary';
  onConfirm: () => void;
  onCancel: () => void;
}) => {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useDialogLightDismissFallback(dialogRef, isOpen);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: 'any' } as any)}
      aria-labelledby={titleId}
      onClose={() => {
        const dialog = dialogRef.current;
        const val = dialog?.returnValue || '';
        if (dialog) dialog.returnValue = '';
        if (val === 'confirm') {
          onConfirm();
        } else {
          onCancel();
        }
      }}
      className="m-auto p-0 bg-transparent border-0 w-full max-w-md overflow-visible"
    >
      <div className="glass-panel p-5 space-y-4">
        <div className="space-y-1.5">
          <h1 id={titleId} className="text-[15px] font-medium text-[var(--tx)]">
            {title}
          </h1>
          <p className="text-[13px] text-[var(--mu)] leading-relaxed">{description}</p>
        </div>
        <form method="dialog" className="flex items-center justify-end gap-2.5 pt-2">
          <button
            type="submit"
            value="cancel"
            autoFocus
            className="rounded-md font-medium px-3 h-8 text-[13px] transition-colors border bg-[var(--gl2)] hover:bg-[var(--row-hover)] text-[var(--tx)] border-[var(--input-border)] cursor-pointer"
          >
            {cancelLabel}
          </button>
          <button
            type="submit"
            value="confirm"
            className={`rounded-md font-medium px-3 h-8 text-[13px] transition-colors border text-white border-transparent cursor-pointer ${
              variant === 'danger' ? 'bg-red-600 hover:bg-red-700' : 'bg-[var(--ac)] hover:bg-[var(--ac2)]'
            }`}
          >
            {confirmLabel}
          </button>
        </form>
      </div>
    </dialog>
  );
};

/**
 * Inline metadata row. Separates facts with space instead of joining them
 * with middle dots. Falsy items are skipped.
 */
export const Meta = ({
  items,
  className = ''
}: {
  items: React.ReactNode[];
  className?: string;
}) => (
  <span className={`inline-flex flex-wrap items-baseline gap-x-3 gap-y-0.5 ${className}`}>
    {items
      .filter((it) => it !== null && it !== undefined && it !== false && it !== '')
      .map((it, i) => (
        <span key={i}>{it}</span>
      ))}
  </span>
);

/** Section heading used inside panels: sentence case, medium weight. */
export const SectionTitle = ({ children, className = '', ...props }: any) => (
  <h2 className={`text-[14px] font-medium text-[var(--tx)] ${className}`} {...props}>
    {children}
  </h2>
);

export type ActionMenuItem = {
  label: React.ReactNode;
  icon?: React.ReactNode;
  onSelect: () => void;
  danger?: boolean;
  disabled?: boolean;
  keepOpen?: boolean;
};

/**
 * Overflow menu on the native popover: light dismiss, Escape and focus return come from the
 * browser. Script only positions it next to its trigger (anchor positioning is not yet
 * Baseline widely available) and adds arrow-key movement between items.
 */
export function ActionMenu({
  label,
  items,
  align = 'end',
  trigger,
  triggerClassName = ''
}: {
  label: string;
  items: ActionMenuItem[];
  align?: 'start' | 'end';
  trigger: React.ReactNode;
  triggerClassName?: string;
}) {
  const id = useId();
  const menuId = `menu-${id.replace(/:/g, '')}`;
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const openedByKeyboard = useRef(false);

  const enabledItems = () =>
    Array.from(menuRef.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:not(:disabled)') ?? []);

  useEffect(() => {
    const menu = menuRef.current;
    const trig = triggerRef.current;
    if (!menu || !trig) return;
    const place = () => {
      const r = trig.getBoundingClientRect();
      const w = menu.offsetWidth;
      const h = menu.offsetHeight;
      let left = align === 'end' ? r.right - w : r.left;
      left = Math.max(8, Math.min(left, window.innerWidth - w - 8));
      // Flip above the trigger when there is no room below.
      const top = r.bottom + 4 + h > window.innerHeight - 8 ? Math.max(8, r.top - 4 - h) : r.bottom + 4;
      menu.style.left = `${left}px`;
      menu.style.top = `${top}px`;
    };
    const onToggle = (e: Event) => {
      const open = (e as ToggleEvent).newState === 'open';
      trig.setAttribute('aria-expanded', String(open));
      if (open) {
        place();
        if (openedByKeyboard.current) enabledItems()[0]?.focus();
        window.addEventListener('scroll', close, true);
        window.addEventListener('resize', close);
      } else {
        window.removeEventListener('scroll', close, true);
        window.removeEventListener('resize', close);
      }
      openedByKeyboard.current = false;
    };
    // A menu that no longer sits next to its trigger is worse than a closed one.
    const close = () => menu.matches(':popover-open') && menu.hidePopover();
    menu.addEventListener('toggle', onToggle);
    return () => {
      menu.removeEventListener('toggle', onToggle);
      window.removeEventListener('scroll', close, true);
      window.removeEventListener('resize', close);
    };
  }, [align]);

  const onTriggerKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') openedByKeyboard.current = true;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (menuRef.current?.matches(':popover-open')) enabledItems()[0]?.focus();
      else {
        openedByKeyboard.current = true;
        menuRef.current?.showPopover();
      }
    }
  };

  const onMenuKeyDown = (e: React.KeyboardEvent) => {
    const list = enabledItems();
    const i = list.indexOf(document.activeElement as HTMLButtonElement);
    const go = (n: number) => {
      e.preventDefault();
      list[(n + list.length) % list.length]?.focus();
    };
    if (e.key === 'ArrowDown') go(i + 1);
    else if (e.key === 'ArrowUp') go(i - 1);
    else if (e.key === 'Home') go(0);
    else if (e.key === 'End') go(list.length - 1);
    else if (e.key === 'Tab') menuRef.current?.hidePopover();
  };

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        aria-label={label}
        title={label}
        aria-haspopup="menu"
        aria-expanded="false"
        popoverTarget={menuId}
        onKeyDown={onTriggerKeyDown}
        onClick={(e) => e.stopPropagation()}
        className={
          triggerClassName ||
          'grid place-items-center w-8 h-8 rounded-md border border-[var(--input-border)] bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)] aria-expanded:text-[var(--tx)] aria-expanded:bg-[var(--row-hover)] cursor-pointer transition-colors'
        }
      >
        {trigger}
      </button>
      <div
        ref={menuRef}
        id={menuId}
        popover="auto"
        role="menu"
        aria-label={label}
        className="studio-menu"
        onKeyDown={onMenuKeyDown}
        onClick={(e) => e.stopPropagation()}
        onPointerMove={(e) => {
          const item = (e.target as HTMLElement).closest<HTMLButtonElement>('[role="menuitem"]:not(:disabled)');
          if (item && document.activeElement !== item) item.focus({ preventScroll: true });
        }}
      >
        {items.map((it, idx) => (
          <button
            key={idx}
            type="button"
            role="menuitem"
            tabIndex={-1}
            disabled={it.disabled}
            data-danger={it.danger ? 'true' : undefined}
            onClick={() => {
              if (!it.keepOpen) menuRef.current?.hidePopover();
              it.onSelect();
            }}
          >
            {it.icon}
            <span className="truncate">{it.label}</span>
          </button>
        ))}
      </div>
    </>
  );
}
