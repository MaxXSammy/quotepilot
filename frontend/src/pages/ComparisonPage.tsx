import { useState } from "react";
import { api, type Session, type Weights } from "../api/client";
import { useComparison, useWeightPreview } from "../api/queries";
import { Calculation, NotRanked, notesFor, Ranking, Recommendation } from "../components/results";
import { Empty, ErrorState, Loading } from "../components/states";
import { CurrentTender } from "../components/TenderScope";
import { Card, Folded, PageHeader, secondaryButton } from "../components/ui";
import { WeightLab } from "../components/WeightLab";

function ComparisonView({ id, session }: { id: number; session: Session }) {
  const comparison = useComparison(id);
  const [trial, setTrial] = useState<Weights | null>(null);
  const preview = useWeightPreview(id, trial);
  const stored = comparison.data;
  const data = (trial && preview.data) || stored;
  if (!stored || !data) {
    return (
      <>
        <PageHeader title="Vergleich" />
        <Card>
          {comparison.isError ? (
            <ErrorState
              message={comparison.error.message}
              onRetry={() => void comparison.refetch()}
            />
          ) : (
            <Loading />
          )}
        </Card>
      </>
    );
  }
  const notes = notesFor(data.results);
  const ranked = data.results.filter((result) => result.status === "ranked");
  const others = data.results.filter((result) => result.status !== "ranked");

  return (
    <>
      <PageHeader
        title="Vergleich"
        subtitle={`${data.title} · Gesamtkosten in Euro, ${data.skonto_enabled ? "mit" : "ohne"} Skonto`}
      />
      <div className="space-y-4">
        <WeightLab
          tender={id}
          session={session}
          stored={stored.weights}
          trial={trial}
          onTrial={setTrial}
          error={trial && preview.isError ? preview.error.message : null}
        />
        <Recommendation results={ranked} />
        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">Rangfolge</h2>
            <a className={secondaryButton} href={api.exportUrl(id)} download>
              Als Excel exportieren
            </a>
          </div>
          <Ranking results={ranked} weights={data.weights} />
        </Card>
        {others.length > 0 && (
          <Card>
            <h2 className="mb-3 font-semibold">Nicht in der Rangfolge</h2>
            <NotRanked tender={id} results={others} />
          </Card>
        )}
        <Folded title={`Warnungen und Hinweise (${notes.length})`}>
          {notes.length === 0 && <Empty>Keine.</Empty>}
          <ul className="space-y-2">
            {notes.map((note) => (
              <li
                key={note.text}
                className={`rounded-lg p-3 text-sm ${note.warning ? "bg-amber-50 text-amber-950" : "bg-blue-50 text-blue-900"}`}
              >
                {note.text}
              </li>
            ))}
          </ul>
        </Folded>
        <Folded title="Rechenweg je Position">
          <Calculation data={data} />
        </Folded>
      </div>
    </>
  );
}

export function ComparisonPage({ session }: { session: Session }) {
  return (
    <CurrentTender session={session} title="Vergleich">
      {(id) => <ComparisonView id={id} session={session} />}
    </CurrentTender>
  );
}
