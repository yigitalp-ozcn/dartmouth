"use client";
import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";
import { cn } from "@/lib/utils";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export interface Column<T> {
  key: string;
  header: React.ReactNode;
  cell: (row: T) => React.ReactNode;
  /** numeric columns are right-aligned with tabular-nums */
  numeric?: boolean;
  /** return a sortable value to make the column sortable */
  sortValue?: (row: T) => number | string | null | undefined;
  className?: string;
}

export function DataTable<T>({ columns, rows, rowKey, onRowClick, defaultSort, emptyText, className, maxHeight, rowClassName }: {
  rowClassName?: (r: T) => string;
  columns: Column<T>[]; rows: T[]; rowKey: (r: T) => string; onRowClick?: (r: T) => void;
  defaultSort?: { key: string; dir: "asc" | "desc" }; emptyText?: string; className?: string; maxHeight?: string;
}) {
  const [sort, setSort] = useState(defaultSort ?? null);
  const sorted = useMemo(() => {
    const col = columns.find((c) => c.key === sort?.key);
    if (!col?.sortValue || !sort) return rows;
    const sv = col.sortValue;
    const k = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = sv(a), y = sv(b);
      if (x == null) return 1;
      if (y == null) return -1;
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "tr")) * k;
    });
  }, [rows, sort, columns]);

  return (
    <div className={cn("overflow-auto rounded-xl border bg-card", className)} style={{ maxHeight }}>
      <Table>
        <TableHeader className="sticky top-0 z-10 bg-card shadow-[0_1px_0_var(--border)]">
          <TableRow className="hover:bg-transparent">
            {columns.map((c) => {
              const active = sort?.key === c.key;
              return (
                <TableHead key={c.key} className={cn("h-10 font-mono text-[11px] font-normal uppercase tracking-[0.06em] text-muted-foreground", c.numeric && "text-right", c.className)}>
                  {c.sortValue ? (
                    <button type="button" className={cn("inline-flex items-center gap-1 hover:text-foreground", c.numeric && "flex-row-reverse", active && "text-foreground")}
                      onClick={() => setSort(active && sort?.dir === "desc" ? { key: c.key, dir: "asc" } : { key: c.key, dir: "desc" })}>
                      {c.header}
                      {active && (sort?.dir === "asc" ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />)}
                    </button>
                  ) : c.header}
                </TableHead>
              );
            })}
          </TableRow>
        </TableHeader>
        <TableBody>
          {sorted.length === 0 && <TableRow><TableCell colSpan={columns.length} className="py-10 text-center text-sm text-muted-foreground">{emptyText ?? "—"}</TableCell></TableRow>}
          {sorted.map((r) => (
            <TableRow key={rowKey(r)} onClick={onRowClick ? () => onRowClick(r) : undefined} className={cn(onRowClick && "cursor-pointer", rowClassName?.(r))}>
              {columns.map((c) => (
                <TableCell key={c.key} className={cn("py-3", c.numeric && "text-right tabular-nums", c.className)}>{c.cell(r)}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
