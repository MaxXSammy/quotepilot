import { api, type Session } from "../api/client";
import { useComparison } from "../api/queries";
import { Calculation, NotRanked, notesFor, Ranking, Recommendation } from "../components/results";
import { Empty, ErrorState, Loading } from "../components/states";
import { CurrentTender } from "../components/TenderScope";
import { Card, Folded, PageHeader, secondaryButton } from "../components/ui";

function ComparisonView({ id }: { id: number }) {
  const comparison = useComparison(id);
  const data = comparison.data;
  if (!data) {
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
      {(id) => <ComparisonView id={id} />}
    </CurrentTender>
  );
}
