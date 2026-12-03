import { Link } from "react-router";
import type { Session } from "../api/client";
import { TenderList } from "../components/TenderScope";
import { NextStep } from "../components/NextStep";
import { Card, PageHeader } from "../components/ui";
import { DECISION_STATUS } from "../labels";

function Figure({ label, value }: { label: string; value: number }) {
  return (
    <Card>
      <div className="flex items-baseline justify-between gap-3 sm:block">
        <p className="text-sm text-slate-600">{label}</p>
        <p className="text-2xl font-semibold sm:text-3xl">{value}</p>
      </div>
    </Card>
  );
}

export function OverviewPage({ session }: { session: Session }) {
  return (
    <TenderList session={session} title="Übersicht">
      {(tenders) => (
        <>
          <PageHeader title="Übersicht" subtitle="Deine Ausschreibungen" />
          <NextStep
            session={session}
            tender={tenders.find((tender) => tender.open_checks > 0) ?? tenders[0]!}
            named
          />
          <div className="mb-4 grid gap-2 sm:grid-cols-3 sm:gap-4">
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
              <table className="w-full text-left text-sm max-sm:[&_tbody_tr]:grid max-sm:[&_tbody_tr]:grid-cols-2 max-sm:[&_td]:py-1 max-sm:[&_td:first-child]:col-span-2 max-sm:[&_thead]:sr-only">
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
                      <td className="py-3 pr-4">
                        <span className="text-slate-600 sm:hidden">Positionen: </span>
                        {tender.position_count}
                      </td>
                      <td className="py-3 pr-4">
                        <span className="text-slate-600 sm:hidden">Angebote: </span>
                        {tender.quote_count}
                      </td>
                      <td className="py-3 pr-4">
                        <span className="text-slate-600 sm:hidden">Prüfpunkte: </span>
                        {tender.open_checks ? `${tender.open_checks} offen` : "keine"}
                      </td>
                      <td className="py-3 pr-4">
                        <span className="text-slate-600 sm:hidden">Entscheidung: </span>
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
                          <span className="sm:hidden">Vergleich </span>öffnen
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
