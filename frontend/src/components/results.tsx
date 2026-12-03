import { Link } from "react-router";
import type { Comparison, QuoteResult } from "../api/client";
import { amount, count, price } from "../format";
import { Empty } from "./states";

const cell = "py-2 pr-4 align-top";
const number = `${cell} text-right whitespace-nowrap tabular-nums`;

type Totals = NonNullable<QuoteResult["totals"]>;

type Weights = Comparison["weights"];

const CRITERIA = [
  { key: "price", label: "Kosten", bar: "bg-blue-600" },
  { key: "lead_time", label: "Lieferzeit", bar: "bg-emerald-600" },
  { key: "payment", label: "Zahlungsziel", bar: "bg-amber-500" },
  { key: "quality", label: "Qualität", bar: "bg-violet-500" },
] as const;

function criterionValue(result: QuoteResult, key: (typeof CRITERIA)[number]["key"]) {
  if (key === "price") return result.totals ? `${amount(result.totals.total_eur)} €` : "–";
  if (key === "lead_time") return `${result.lead_time_days ?? "–"} Tage`;
  if (key === "payment") return `${result.payment_days ?? "–"} Tage`;
  return `${result.quality_rating ?? "–"} von 5`;
}

/** What each criterion adds to the score. Only the picture is derived here, never the score. */
function ScoreBar({ result, weights }: { result: QuoteResult; weights: Weights }) {
  return (
    <div aria-hidden="true" className="flex h-2.5 overflow-hidden rounded-full bg-slate-100">
      {CRITERIA.map(({ key, bar }) => (
        <div
          key={key}
          className={bar}
          style={{ width: `${(Number(result.subscores?.[key] ?? 0) * weights[key]) / 100}%` }}
        />
      ))}
    </div>
  );
}

export function Ranking({ results, weights }: { results: QuoteResult[]; weights: Weights }) {
  if (!results.length) return <Empty>Kein Angebot erfüllt alle Kriterien.</Empty>;
  return (
    <ol aria-label="Rangfolge" className="space-y-3">
      {results.map((result) => (
        <li key={result.quote_id} className="rounded-lg border border-slate-200 p-3 text-sm">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <p className="text-base font-semibold">
              {result.rank}. {result.supplier}
            </p>
            <p>
              <span className="text-lg font-semibold tabular-nums">
                {result.score && amount(result.score)}
              </span>{" "}
              Punkte
            </p>
          </div>
          {result.suspicious && <p className="text-xs text-red-800">verdächtiger Inhalt</p>}
          <div className="mt-2">
            <ScoreBar result={result} weights={weights} />
          </div>
          <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {CRITERIA.map(({ key, label, bar }) => (
              <div key={key}>
                <dt className="flex items-center gap-1.5 text-xs text-slate-600">
                  <span aria-hidden="true" className={`size-2 rounded-full ${bar}`} />
                  {label} · {weights[key]} %
                </dt>
                <dd className="font-medium tabular-nums">{criterionValue(result, key)}</dd>
                <dd className="text-xs text-slate-600 tabular-nums">
                  {result.subscores?.[key] != null
                    ? `${amount(result.subscores[key])} Teilpunkte`
                    : "nicht gewertet"}
                </dd>
              </div>
            ))}
          </dl>
          {result.totals && (
            <p className="mt-2 text-xs text-slate-600">
              {result.above_cheapest_eur &&
                `+${amount(result.above_cheapest_eur)} € zum günstigsten bewerteten Angebot · `}
              ohne Skonto {amount(result.totals.total_eur_without_skonto)} €
            </p>
          )}
        </li>
      ))}
    </ol>
  );
}

/** Where the first rank is ahead of every other ranked quote, in words. */
function strengths(first: QuoteResult, others: QuoteResult[]) {
  const found: string[] = [];
  const beats = (pick: (r: QuoteResult) => number | null, better: (a: number, b: number) => boolean) =>
    others.length > 0 &&
    others.every((other) => {
      const [mine, theirs] = [pick(first), pick(other)];
      return mine !== null && theirs !== null && better(mine, theirs);
    });
  if (beats((r) => r.lead_time_days, (a, b) => a < b))
    found.push(`die kürzeste Lieferzeit (${first.lead_time_days} Tage)`);
  if (beats((r) => r.payment_days, (a, b) => a > b))
    found.push(`das längste Zahlungsziel (${first.payment_days} Tage)`);
  if (beats((r) => r.quality_rating, (a, b) => a > b))
    found.push(`die beste Qualitätsnote (${first.quality_rating} von 5)`);
  return found;
}

const list = new Intl.ListFormat("de-DE");

export function Recommendation({ results }: { results: QuoteResult[] }) {
  const [first, ...others] = results;
  if (!first?.totals || !first.score) return null;
  const above = Number(first.above_cheapest_eur ?? 0);
  const ahead = strengths(first, others);
  return (
    <section
      aria-label="Empfehlung"
      className="rounded-xl border-2 border-blue-700 bg-white p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm text-slate-600">Rang 1 nach Punkten</p>
          <h2 className="text-2xl font-semibold">{first.supplier}</h2>
        </div>
        <p className="text-right">
          <span className="block text-3xl font-semibold tabular-nums">{amount(first.score)}</span>
          <span className="text-sm text-slate-600">von 100 Punkten</span>
        </p>
      </div>
      <p className="mt-2">
        {amount(first.totals.total_eur)} € Gesamtkosten,{" "}
        {above > 0
          ? `${amount(first.above_cheapest_eur!)} € über dem günstigsten bewerteten Angebot.`
          : "das günstigste bewertete Angebot."}
        {ahead.length > 0 && ` Außerdem ${list.format(ahead)}.`}
      </p>
      {first.suspicious && (
        <p className="mt-2 text-sm text-red-800">Achtung: Das Dokument enthält verdächtigen Inhalt.</p>
      )}
    </section>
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
              <th scope="row" className={`${cell} sticky left-0 bg-white text-left font-normal`}>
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
              <th scope="row" className={`${cell} sticky left-0 bg-white text-left font-normal`}>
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
