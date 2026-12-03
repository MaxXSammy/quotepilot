import { Link } from "react-router";
import type { Comparison, QuoteResult } from "../api/client";
import { amount, count, price } from "../format";
import { Empty } from "./states";

const cell = "py-2 pr-4 align-top";
const number = `${cell} text-right whitespace-nowrap tabular-nums`;

type Totals = NonNullable<QuoteResult["totals"]>;

function subscores(result: QuoteResult) {
  const scores = result.subscores;
  if (!scores) return "";
  return (
    [
      ["Kosten", scores.price],
      ["Lieferzeit", scores.lead_time],
      ["Zahlungsziel", scores.payment],
      ["Qualität", scores.quality],
    ] as const
  )
    .flatMap(([label, value]) => (value === null ? [] : [`${label} ${amount(value)}`]))
    .join(" · ");
}

export function Ranking({ results }: { results: QuoteResult[] }) {
  if (!results.length) return <Empty>Kein Angebot erfüllt alle Kriterien.</Empty>;
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Rangfolge">
      <table className="w-full text-left text-sm">
        <thead className="text-slate-600">
          <tr>
            <th className={cell}>Rang</th>
            <th className={cell}>Lieferant</th>
            <th className={number}>Punkte</th>
            <th className={number}>Gesamtkosten</th>
            <th className={number}>zum Günstigsten</th>
            <th className={number}>ohne Skonto</th>
            <th className={number}>Lieferzeit</th>
            <th className={number}>Zahlungsziel</th>
            <th className={number}>Qualität</th>
          </tr>
        </thead>
        <tbody>
          {results.map((result) => (
            <tr key={result.quote_id} className="border-t border-slate-200">
              <td className={cell}>{result.rank}</td>
              <td className={cell}>
                <span className="font-medium">{result.supplier}</span>
                {result.suspicious && (
                  <span className="block text-xs text-red-800">verdächtiger Inhalt</span>
                )}
                <span className="block text-xs text-slate-600">
                  Teilpunkte: {subscores(result)}
                </span>
              </td>
              <td className={`${number} font-semibold`}>{result.score && amount(result.score)}</td>
              <td className={number}>{result.totals && `${amount(result.totals.total_eur)} €`}</td>
              <td className={number}>
                {result.above_cheapest_eur && `+${amount(result.above_cheapest_eur)} €`}
              </td>
              <td className={number}>
                {result.totals && `${amount(result.totals.total_eur_without_skonto)} €`}
              </td>
              <td className={number}>{result.lead_time_days ?? "–"} Tage</td>
              <td className={number}>{result.payment_days ?? "–"} Tage</td>
              <td className={number}>{result.quality_rating ?? "–"}/5</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function NotRanked({ tender, results }: { tender: number; results: QuoteResult[] }) {
  if (!results.length) return <Empty>Alle Angebote sind bewertet.</Empty>;
  return (
    <ul className="space-y-2">
      {results.map((result) => {
        const review = result.status === "needs_review";
        return (
          <li
            key={result.quote_id}
            className={`rounded-lg p-3 text-sm ${review ? "bg-amber-50 text-amber-950" : "bg-red-50 text-red-900"}`}
          >
            <strong>{result.supplier}:</strong> {review ? "Prüfung nötig" : "K.-o."} –{" "}
            {result.reasons.join("; ")}.
            {result.totals && ` Gesamtkosten ${amount(result.totals.total_eur)} €.`}
            {result.suspicious && " Das Dokument enthält verdächtigen Inhalt."}{" "}
            <Link
              className="font-semibold underline"
              to={`/pruefen?ausschreibung=${tender}&angebot=${result.quote_id}`}
            >
              Werte ansehen
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function notesFor(results: QuoteResult[]) {
  return results.flatMap((result) =>
    result.lines.flatMap((line) => {
      const start = `${result.supplier}, ${line.article}:`;
      const hints = line.hints.map((hint) => ({
        warning: false,
        text: `${start} Ab ${count(hint.min_qty)} ${line.unit} wäre die Position um ${amount(hint.saving)} ${result.currency} günstiger. Die Menge bleibt unverändert.`,
      }));
      if (line.excess === 0) return hints;
      const excess = {
        warning: true,
        text: `${start} Bestellmenge ${count(line.ordered)} ${line.unit} wegen Mindestmenge, Bedarf ${count(line.needed)}, Übermenge ${count(line.excess)}. Sie ist in den Kosten enthalten.`,
      };
      return [excess, ...hints];
    }),
  );
}

function summaryRows(skontoEnabled: boolean): [string, (totals: Totals) => string][] {
  return [
    ["Warenwert", (t) => amount(t.goods_value)],
    [
      skontoEnabled ? "Skonto" : "Skonto (abgeschaltet)",
      (t) => (skontoEnabled && Number(t.skonto_amount) > 0 ? `−${amount(t.skonto_amount)}` : "–"),
    ],
    ["Fracht", (t) => amount(t.freight)],
    ["Summe in Angebotswährung", (t) => amount(t.total)],
    ["Kurs je EUR", (t) => price(t.rate)],
    ["Gesamtkosten EUR", (t) => amount(t.total_eur)],
  ];
}

export function Calculation({ data }: { data: Comparison }) {
  const articles = new Map(
    data.results.flatMap((result) => result.lines.map((line) => [line.position, line.article])),
  );
  const positions = [...articles].sort(([a], [b]) => a - b);

  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Rechenweg">
      <table className="w-full text-sm">
        <thead className="text-slate-600">
          <tr>
            <th className={`${cell} text-left`}>Position</th>
            {data.results.map((result) => (
              <th key={result.quote_id} className={`${cell} text-right`}>
                {result.supplier} ({result.currency ?? "?"})
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {positions.map(([position, article]) => (
            <tr key={position} className="border-t border-slate-200">
              <th scope="row" className={`${cell} text-left font-normal`}>
                {article}
              </th>
              {data.results.map((result) => {
                const line = result.lines.find((entry) => entry.position === position);
                return (
                  <td key={result.quote_id} className={number}>
                    {line ? (
                      <>
                        {amount(line.amount)}
                        <span className="block text-xs text-slate-600">
                          {count(line.ordered)} × {price(line.unit_price)}
                          {line.price_unit > 1 && ` je ${count(line.price_unit)}`}
                        </span>
                      </>
                    ) : (
                      "offen"
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
          {summaryRows(data.skonto_enabled).map(([label, pick]) => (
            <tr key={label} className="border-t border-slate-200 last:font-semibold">
              <th scope="row" className={`${cell} text-left font-normal`}>
                {label}
              </th>
              {data.results.map((result) => (
                <td key={result.quote_id} className={number}>
                  {result.totals ? pick(result.totals) : "offen"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
