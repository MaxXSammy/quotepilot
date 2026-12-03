import { Link } from "react-router";
import type { Session } from "../api/client";
import { TenderList } from "../components/TenderScope";
import { Card, PageHeader } from "../components/ui";
import { DECISION_STATUS } from "../labels";

function Figure({ label, value }: { label: string; value: number }) {
  return (
    <Card>
      <p className="text-sm text-slate-600">{label}</p>
      <p className="text-3xl font-semibold">{value}</p>
    </Card>
  );
}

export function OverviewPage({ session }: { session: Session }) {
  return (
    <TenderList session={session} title="Übersicht">
      {(tenders) => (
        <>
          <PageHeader title="Übersicht" subtitle="Deine Ausschreibungen" />
          <div className="mb-4 grid gap-4 sm:grid-cols-3">
            <Figure label="Ausschreibungen" value={tenders.length} />
            <Figure
              label="Offene Prüfpunkte"
              value={tenders.reduce((sum, tender) => sum + tender.open_checks, 0)}
            />
            <Figure
              label="Bewertete Angebote"
              value={tenders.reduce((sum, tender) => sum + tender.ranked_count, 0)}
            />
          </div>
          <Card>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-slate-600">
                  <tr>
                    <th className="py-2 pr-4">Ausschreibung</th>
                    <th className="py-2 pr-4">Positionen</th>
                    <th className="py-2 pr-4">Angebote</th>
                    <th className="py-2 pr-4">Prüfpunkte</th>
                    <th className="py-2 pr-4">Entscheidung</th>
                    <th className="py-2">Vergleich</th>
                  </tr>
                </thead>
                <tbody>
                  {tenders.map((tender) => (
                    <tr key={tender.id} className="border-t border-slate-200">
                      <td className="py-3 pr-4">
                        <Link
                          className="font-medium text-blue-800 underline"
                          to={`/ausschreibung?ausschreibung=${tender.id}`}
                        >
                          {tender.title}
                        </Link>
                        {tender.sample && (
                          <span className="block text-slate-600">Beispieldaten, frei erfunden</span>
                        )}
                      </td>
                      <td className="py-3 pr-4">{tender.position_count}</td>
                      <td className="py-3 pr-4">{tender.quote_count}</td>
                      <td className="py-3 pr-4">
                        {tender.open_checks ? `${tender.open_checks} offen` : "keine"}
                      </td>
                      <td className="py-3 pr-4">
                        <Link
                          className="text-blue-800 underline"
                          to={`/freigabe?ausschreibung=${tender.id}`}
                        >
                          {tender.decision_status
                            ? DECISION_STATUS[tender.decision_status]
                            : "offen"}
                        </Link>
                      </td>
                      <td className="py-3">
                        <Link
                          className="text-blue-800 underline"
                          to={`/vergleich?ausschreibung=${tender.id}`}
                        >
                          öffnen
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </TenderList>
  );
}
