import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { ApiError, type Session, type SettingsUpdate, type Tender } from "../api/client";
import { useTender, useUpdateSettings } from "../api/queries";
import { AddQuote } from "../components/AddQuote";
import { Empty, ErrorState, Loading } from "../components/states";
import { LockNotice } from "../components/LockNotice";
import { CurrentTender } from "../components/TenderScope";
import { Card, input, PageHeader, primaryButton, secondaryButton } from "../components/ui";
import { count, day, price } from "../format";

const WEIGHTS = [
  ["price", "Gesamtkosten"],
  ["lead_time", "Lieferzeit"],
  ["payment", "Zahlungsziel"],
  ["quality", "Qualität"],
] as const;

const optional = (text: string) => (text.trim() === "" ? null : Number(text));

interface FormProps {
  tender: Tender;
  editable: boolean;
  busy: boolean;
  onSave: (body: SettingsUpdate) => void;
}

function SettingsForm({ tender, editable, busy, onSave }: FormProps) {
  const [weights, setWeights] = useState({
    price: String(tender.weights.price),
    lead_time: String(tender.weights.lead_time),
    payment: String(tender.weights.payment),
    quality: String(tender.weights.quality),
  });
  const [maxLead, setMaxLead] = useState(String(tender.knockout.max_lead_days ?? ""));
  const [minQuality, setMinQuality] = useState(String(tender.knockout.min_quality ?? ""));
  const [iso, setIso] = useState(tender.knockout.require_iso9001);
  const [skonto, setSkonto] = useState(tender.skonto_enabled);

  const sum = WEIGHTS.reduce((total, [key]) => total + Number(weights[key]), 0);
  const valid = sum === 100;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid) return;
    onSave({
      version: tender.version,
      skonto_enabled: skonto,
      weights: {
        price: Number(weights.price),
        lead_time: Number(weights.lead_time),
        payment: Number(weights.payment),
        quality: Number(weights.quality),
      },
      knockout: {
        max_lead_days: optional(maxLead),
        min_quality: optional(minQuality),
        require_iso9001: iso,
      },
    });
  }

  return (
    <form onSubmit={submit}>
      <fieldset disabled={!editable || busy} className="space-y-3">
        <legend className="mb-2 font-semibold">Bewertung</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {WEIGHTS.map(([key, label]) => (
            <label key={key} className="block text-sm">
              Gewicht {label} (%)
              <input
                type="number"
                required
                min={0}
                max={100}
                step={1}
                className={input}
                value={weights[key]}
                onChange={(event) => setWeights({ ...weights, [key]: event.target.value })}
              />
            </label>
          ))}
          <label className="block text-sm">
            K.-o.: maximale Lieferzeit (Tage)
            <input
              type="number"
              min={1}
              max={3650}
              step={1}
              placeholder="keine Grenze"
              className={input}
              value={maxLead}
              onChange={(event) => setMaxLead(event.target.value)}
            />
          </label>
          <label className="block text-sm">
            K.-o.: Mindest-Qualitätsnote (1 bis 5)
            <input
              type="number"
              min={1}
              max={5}
              step={1}
              placeholder="keine Grenze"
              className={input}
              value={minQuality}
              onChange={(event) => setMinQuality(event.target.value)}
            />
          </label>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={iso} onChange={(e) => setIso(e.target.checked)} />
          K.-o.: ISO 9001 verlangt
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={skonto} onChange={(e) => setSkonto(e.target.checked)} />
          Skonto abziehen
        </label>
        {!valid && (
          <p role="alert" className="text-sm text-red-800">
            Die Gewichte müssen zusammen 100 ergeben (aktuell {sum}).
          </p>
        )}
        {editable && (
          <button type="submit" className={primaryButton} disabled={!valid}>
            {busy ? "Speichert …" : "Speichern"}
          </button>
        )}
      </fieldset>
    </form>
  );
}

function TenderView({ id, session }: { id: number; session: Session }) {
  const tender = useTender(id);
  const save = useUpdateSettings(id, session.csrf_token);
  const buyer = session.user.roles.includes("buyer");
  const data = tender.data;
  const editable = buyer && data?.locked === false;

  if (!data) {
    return (
      <>
        <PageHeader title="Ausschreibung" />
        <Card>
          {tender.isError ? (
            <ErrorState message={tender.error.message} onRetry={() => void tender.refetch()} />
          ) : (
            <Loading />
          )}
        </Card>
      </>
    );
  }
  const conflict = save.error instanceof ApiError && save.error.status === 409;

  return (
    <>
      <PageHeader
        title={data.title}
        subtitle={data.sample ? "Beispieldaten: alle Firmen und Zahlen sind frei erfunden." : ""}
      />
      {!buyer && (
        <p className="mb-4 rounded-lg bg-blue-50 p-3 text-blue-900">
          Nur Lesezugriff: Werte ändert nur der Einkauf.
        </p>
      )}
      {data.locked && <LockNotice tender={id} />}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-2 font-semibold">Positionen</h2>
          <table className="w-full text-left text-sm">
            <thead className="text-slate-600">
              <tr>
                <th className="py-2 pr-3">Nr.</th>
                <th className="py-2 pr-3">Artikel</th>
                <th className="py-2 text-right">Bedarf</th>
              </tr>
            </thead>
            <tbody>
              {data.positions.map((position) => (
                <tr key={position.number} className="border-t border-slate-200">
                  <td className="py-2 pr-3">{position.number}</td>
                  <td className="py-2 pr-3">{position.article}</td>
                  <td className="py-2 text-right whitespace-nowrap">
                    {count(position.quantity)} {position.unit}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <h2 className="mt-6 mb-2 font-semibold">Angebote</h2>
          {data.quotes.length === 0 && <Empty>Noch keine Angebote.</Empty>}
          <ul className="space-y-1 text-sm">
            {data.quotes.map((quote) => (
              <li key={quote.id}>
                <Link
                  className="text-blue-800 underline"
                  to={`/pruefen?ausschreibung=${id}&angebot=${quote.id}`}
                >
                  {quote.supplier}
                </Link>
                {quote.received_on && (
                  <span className="text-slate-600"> · Eingang {day(quote.received_on)}</span>
                )}
                {quote.open_values > 0 && (
                  <span className="text-amber-900"> · {quote.open_values} offen</span>
                )}
                {quote.suspicious && <span className="text-red-800"> · verdächtiger Inhalt</span>}
              </li>
            ))}
          </ul>
          {editable && <AddQuote tender={data} csrfToken={session.csrf_token} />}
          <h2 className="mt-6 mb-2 font-semibold">Wechselkurse</h2>
          {data.fx_rates.length === 0 && <p className="text-sm">Nur Euro.</p>}
          {data.fx_rates.map((rate) => (
            <p key={rate.currency} className="text-sm">
              1 EUR = {price(rate.rate)} {rate.currency} (Stand {day(rate.rate_date)})
            </p>
          ))}
        </Card>
        <Card>
          <SettingsForm
            // A new version from the server resets the form to the stored values.
            key={data.version}
            tender={data}
            editable={editable}
            busy={save.isPending}
            onSave={(body) => save.mutate(body)}
          />
          <p role="status" className="mt-3 text-sm text-green-800">
            {save.isSuccess ? "Gespeichert." : ""}
          </p>
          {save.isError && (
            <div role="alert" className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-900">
              <p>{save.error.message}</p>
              {conflict && (
                <button
                  type="button"
                  className={`${secondaryButton} mt-2`}
                  onClick={() => {
                    save.reset();
                    void tender.refetch();
                  }}
                >
                  Neu laden
                </button>
              )}
            </div>
          )}
          <p className="mt-4 text-sm">
            <Link className="text-blue-800 underline" to={`/vergleich?ausschreibung=${id}`}>
              Zum Vergleich
            </Link>
          </p>
        </Card>
      </div>
    </>
  );
}

export function TenderPage({ session }: { session: Session }) {
  return (
    <CurrentTender session={session} title="Ausschreibung">
      {(id) => <TenderView id={id} session={session} />}
    </CurrentTender>
  );
}
