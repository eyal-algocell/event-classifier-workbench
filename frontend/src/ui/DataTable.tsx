import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

export interface Column<R> {
  key: string;
  label: ReactNode;
  render: (r: R) => ReactNode;
  sort?: (r: R) => number | string | null;
  numeric?: boolean;
  title?: string;
  /** Rendered after the sort button, never inside it (no nested buttons). */
  info?: ReactNode;
}

export interface DataTableProps<R> {
  columns: Column<R>[];
  rows: R[];
  rowKey: (r: R) => string;
  defaultSort?: { key: string; desc: boolean };
  /** Rows that always sort last (e.g. excluded features). */
  sinkLast?: (r: R) => boolean;
  selected?: string | null;
  onSelect?: (r: R) => void;
  onOpen?: (r: R) => void;
  rowClass?: (r: R) => string;
  /** A walkthrough id per row (spec §13.1), e.g. `feature-<name>`. */
  rowTourId?: (r: R) => string;
  testId?: string;
  caption: string;
}

/** Sortable table: header buttons (aria-sort), arrow-key row navigation, Enter opens. */
export function DataTable<R>(p: DataTableProps<R>) {
  const [sort, setSort] = useState(p.defaultSort ?? null);
  const body = useRef<HTMLTableSectionElement>(null);
  const { rows: inRows, columns, sinkLast } = p;
  const rows = useMemo(() => {
    if (!sort) return inRows;
    const col = columns.find((c) => c.key === sort.key);
    if (!col?.sort) return inRows;
    const val = col.sort;
    const dir = sort.desc ? -1 : 1;
    return [...inRows].sort((a, b) => {
      const sa = sinkLast?.(a) ? 1 : 0;
      const sb = sinkLast?.(b) ? 1 : 0;
      if (sa !== sb) return sa - sb;
      const va = val(a);
      const vb = val(b);
      if (va === null && vb === null) return 0;
      if (va === null) return 1;
      if (vb === null) return -1;
      return (va < vb ? -1 : va > vb ? 1 : 0) * dir;
    });
  }, [inRows, columns, sort, sinkLast]);

  const focusRow = (i: number) => {
    const tr = body.current?.querySelectorAll<HTMLTableRowElement>("tr")[i];
    tr?.focus();
  };
  const onKey = (e: KeyboardEvent<HTMLTableRowElement>, i: number, r: R) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      focusRow(Math.min(rows.length - 1, i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      focusRow(Math.max(0, i - 1));
    } else if (e.key === "Home") {
      e.preventDefault();
      focusRow(0);
    } else if (e.key === "End") {
      e.preventDefault();
      focusRow(rows.length - 1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      (p.onOpen ?? p.onSelect)?.(r);
    } else if (e.key === " ") {
      e.preventDefault();
      p.onSelect?.(r);
    }
  };
  const selectedIndex = rows.findIndex((r) => p.rowKey(r) === p.selected);
  return (
    <div className="table-scroll">
      <table data-testid={p.testId}>
        <caption className="visually-hidden">{p.caption}</caption>
        <thead>
          <tr>
            {p.columns.map((c) => {
              const active = sort?.key === c.key;
              return (
                <th key={c.key} scope="col" className={c.numeric ? "num" : ""} title={c.title}
                  aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}>
                  {c.sort ? (
                    <button type="button" className="sort" data-testid={`sort-${c.key}`}
                      onClick={() => setSort({ key: c.key, desc: active ? !sort.desc : true })}>
                      {c.label}
                      <span aria-hidden="true">{active ? (sort.desc ? " ▼" : " ▲") : ""}</span>
                    </button>
                  ) : c.label}
                  {c.info && <> {c.info}</>}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody ref={body}>
          {rows.map((r, i) => {
            const key = p.rowKey(r);
            return (
              <tr key={key} data-key={key} tabIndex={i === (selectedIndex >= 0 ? selectedIndex : 0) ? 0 : -1}
                aria-selected={p.selected === key} className={p.rowClass?.(r) ?? ""} data-tour-id={p.rowTourId?.(r)}
                onClick={() => p.onSelect?.(r)} onDoubleClick={() => p.onOpen?.(r)} onKeyDown={(e) => onKey(e, i, r)}>
                {p.columns.map((c) => <td key={c.key} className={c.numeric ? "num" : ""}>{c.render(r)}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
