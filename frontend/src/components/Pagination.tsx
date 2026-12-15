import { ChevronLeft, ChevronRight } from 'lucide-react';

/** Page numbers to show: all of them when few, else first, last and the current one's neighbours. */
export function pageItems(page: number, count: number): (number | 'gap')[] {
  if (count <= 7) return Array.from({ length: count }, (_, i) => i + 1);
  const items: (number | 'gap')[] = [1];
  const start = Math.max(2, page - 1);
  const end = Math.min(count - 1, page + 1);
  if (start > 2) items.push('gap');
  for (let p = start; p <= end; p++) items.push(p);
  if (end < count - 1) items.push('gap');
  items.push(count);
  return items;
}

const cell =
  'inline-flex items-center justify-center h-8 min-w-8 px-2 rounded-md text-[13px] timecode transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed';

/**
 * Pages for a long list, after shadcn/ui's Pagination: a labelled nav landmark, Previous
 * and Next with spoken labels, the current page marked with aria-current, and an
 * ellipsis for skipped pages. Renders nothing when everything fits on one page.
 */
export function Pagination({
  page,
  pageCount,
  onPageChange,
  label
}: {
  page: number;
  pageCount: number;
  onPageChange: (page: number) => void;
  label: string;
}) {
  if (pageCount <= 1) return null;
  return (
    <nav aria-label={label} className="flex justify-center pt-2">
      <ul className="flex items-center gap-1">
        <li>
          <button
            type="button"
            className={`${cell} gap-1 text-[var(--mu)] hover:bg-[var(--gl2)] hover:text-[var(--tx)]`}
            aria-label="Go to previous page"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
          >
            <ChevronLeft size={14} aria-hidden="true" />
            <span className="hidden sm:inline font-sans">Previous</span>
          </button>
        </li>
        {pageItems(page, pageCount).map((item, i) =>
          item === 'gap' ? (
            <li key={`gap-${i}`} className={`${cell} cursor-default text-[var(--faint)]`}>
              <span aria-hidden="true">&hellip;</span>
              <span className="sr-only">More pages</span>
            </li>
          ) : (
            <li key={item}>
              <button
                type="button"
                className={`${cell} ${
                  item === page
                    ? 'seg-on'
                    : 'text-[var(--mu)] hover:bg-[var(--gl2)] hover:text-[var(--tx)]'
                }`}
                aria-current={item === page ? 'page' : undefined}
                aria-label={`Page ${item}`}
                onClick={() => onPageChange(item)}
              >
                {item}
              </button>
            </li>
          )
        )}
        <li>
          <button
            type="button"
            className={`${cell} gap-1 text-[var(--mu)] hover:bg-[var(--gl2)] hover:text-[var(--tx)]`}
            aria-label="Go to next page"
            disabled={page >= pageCount}
            onClick={() => onPageChange(page + 1)}
          >
            <span className="hidden sm:inline font-sans">Next</span>
            <ChevronRight size={14} aria-hidden="true" />
          </button>
        </li>
      </ul>
    </nav>
  );
}
