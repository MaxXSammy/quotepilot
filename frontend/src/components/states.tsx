export function Loading() {
  return (
    <div role="status" aria-label="Lädt" className="space-y-3">
      {[1, 2, 3].map((row) => (
        <div key={row} className="h-5 animate-pulse rounded bg-slate-200" />
      ))}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="rounded-lg bg-red-50 p-4 text-red-900">
      <p>{message}</p>
      <button type="button" onClick={onRetry} className="mt-3 font-semibold underline">
        Erneut versuchen
      </button>
    </div>
  );
}

export function Empty({ children }: { children: string }) {
  return <p className="text-slate-600">{children}</p>;
}
