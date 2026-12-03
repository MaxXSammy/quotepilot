import type { Session, Weights } from "../api/client";
import { useTender, useUpdateSettings } from "../api/queries";
import { WEIGHTS } from "../labels";
import { rebalance } from "../weights";
import { Folded, primaryButton, secondaryButton } from "./ui";

export function WeightLab({
  tender,
  session,
  stored,
  trial,
  onTrial,
  error,
}: {
  tender: number;
  session: Session;
  stored: Weights;
  trial: Weights | null;
  onTrial: (weights: Weights | null) => void;
  error: string | null;
}) {
  const settings = useTender(tender).data;
  const save = useUpdateSettings(tender, session.csrf_token);
  const shown = trial ?? stored;
  const buyer = session.user.roles.includes("buyer");
  const locked = settings?.locked ?? true;

  function apply() {
    if (!trial || !settings) return;
    save.mutate(
      {
        version: settings.version,
        skonto_enabled: settings.skonto_enabled,
        weights: trial,
        knockout: settings.knockout,
      },
      { onSuccess: () => onTrial(null) },
    );
  }

  return (
    <>
      <Folded title="Gewichte ausprobieren">
        <p className="mb-3 text-sm text-slate-600">
          Die anderen Gewichte passen sich an, sodass zusammen immer 100 % bleiben. Gerechnet wird
          im Backend, gespeichert wird erst mit „Übernehmen“.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          {WEIGHTS.map(([key, label]) => (
            <label key={key} className="block text-sm">
              <span className="flex justify-between">
                <span>{label}</span>
                <span className="font-semibold tabular-nums">{shown[key]} %</span>
              </span>
              <input
                type="range"
                min={0}
                max={100}
                aria-label={`Gewicht ${label}`}
                className="w-full accent-blue-700"
                value={shown[key]}
                onChange={(event) => onTrial(rebalance(shown, key, Number(event.target.value)))}
              />
            </label>
          ))}
        </div>
      </Folded>
      {trial && (
        <div role="status" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-950 sm:px-4">
          <p>
            <strong>Vorschau, nicht gespeichert.</strong> Export und Entscheidung nutzen weiter die
            gespeicherten Gewichte {WEIGHTS.map(([key]) => stored[key]).join(" / ")}.
            {locked && " Während der Freigabe lassen sie sich nicht ändern."}
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {buyer && !locked && (
              <button type="button" className={primaryButton} disabled={save.isPending} onClick={apply}>
                Übernehmen
              </button>
            )}
            <button type="button" className={secondaryButton} onClick={() => onTrial(null)}>
              Zurücksetzen
            </button>
          </div>
        </div>
      )}
      {(error || save.isError) && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-900">
          {error ?? save.error?.message}
        </p>
      )}
    </>
  );
}
