export function SkeletonCard({ rows = 3 }: { rows?: number }) {
  return (
    <div className="card-surface rounded-2xl p-4 animate-pulse space-y-3">
      <div className="h-4 w-1/3 rounded bg-[var(--bg-muted)]" />
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-10 w-full rounded-xl bg-[var(--bg-muted)]" />
      ))}
    </div>
  );
}
