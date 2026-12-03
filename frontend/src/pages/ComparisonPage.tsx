import { api, type Session } from "../api/client";
import { useComparison } from "../api/queries";
import { Calculation, NotRanked, notesFor, Ranking } from "../components/results";
import { Empty, ErrorState, Loading } from "../components/states";
import { CurrentTender } from "../components/TenderScope";
import { Card, PageHeader, primaryButton } from "../components/ui";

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
  const { weights } = data;
  const notes = notesFor(data.results);

  return (
    <>
      <PageHeader
        title="Vergleich"
        subtitle={`${data.title} · Gesamtkosten in Euro, ${data.skonto_enabled ? "mit" : "ohne"} Skonto · Gewichte ${weights.price} / ${weights.lead_time} / ${weights.payment} / ${weights.quality}`}
      />
      <div className="space-y-4">
        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">Rangfolge</h2>
            <a className={primaryButton} href={api.exportUrl(id)} download>
              Als Excel exportieren
            </a>
          </div>
          <Ranking results={data.results.filter((result) => result.status === "ranked")} />
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Nicht in der Rangfolge</h2>
          <NotRanked
            tender={id}
            results={data.results.filter((result) => result.status !== "ranked")}
          />
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Warnungen und Hinweise</h2>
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
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Rechenweg</h2>
          <Calculation data={data} />
        </Card>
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
