/**
 * Avenrox two-tone heading: the title in `--foreground`, the sentence under it
 * in `--muted-foreground` at a size close to the title, so the pair reads as one
 * block rather than a heading with a small caption.
 */
export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <h1 className="text-[32px] font-[450] leading-[1.1] tracking-[-0.03em]">{title}</h1>
        {description && <p className="mt-1.5 max-w-[68ch] text-base leading-snug tracking-[-0.01em] text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}
