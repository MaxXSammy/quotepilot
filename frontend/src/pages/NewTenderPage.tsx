import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import type { Session } from "../api/client";
import { useConfig, useCreateTender } from "../api/queries";
import { Empty, Loading } from "../components/states";
import { Card, input, PageHeader, primaryButton, secondaryButton } from "../components/ui";
import { WEIGHTS } from "../labels";

const CURRENCIES = ["CHF", "USD", "GBP"] as const;

interface Row {
  id: number;
  article: string;
  quantity: string;
  unit: string;
}

const emptyRow = (id: number): Row => ({ id, article: "", quantity: "", unit: "Stk" });
const optional = (text: string) => (text.trim() === "" ? null : Number(text));

function TenderForm({ session }: { session: Session }) {
  const create = useCreateTender(session.csrf_token);
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [rows, setRows] = useState([emptyRow(1)]);
  const [weights, setWeights] = useState({
    price: "60",
    lead_time: "20",
    payment: "10",
    quality: "10",
  });
  const [maxLead, setMaxLead] = useState("");
  const [minQuality, setMinQuality] = useState("");
  const [iso, setIso] = useState(false);
  const [skonto, setSkonto] = useState(true);
  const [rates, setRates] = useState({ CHF: "", USD: "", GBP: "" });
  const [rateDate, setRateDate] = useState(() => new Date().toISOString().slice(0, 10));

  const sum = WEIGHTS.reduce((total, [key]) => total + Number(weights[key]), 0);
  const articles = rows.map((row) => row.article.trim().toLowerCase()).filter(Boolean);
  const twice = new Set(articles).size !== articles.length;
  const badRate = CURRENCIES.some(
    (currency) => rates[currency] && !/^\d{1,7}([.,]\d{1,6})?$/.test(rates[currency].trim()),
  );
  const valid = sum === 100 && !twice && !badRate;

  function change(id: number, patch: Partial<Row>) {
    setRows(rows.map((row) => (row.id === id ? { ...row, ...patch } : row)));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid) return;
    create.mutate(
      {
        title,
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
        positions: rows.map((row) => ({
          article: row.article,
          quantity: Number(row.quantity),
          unit: row.unit,
        })),
        // The rate stays a string, so that no digit is lost on the way.
        fx_rates: CURRENCIES.filter((currency) => rates[currency].trim()).map((currency) => ({
          currency,
          rate: rates[currency].trim().replace(",", "."),
          rate_date: rateDate,
        })),
      },
      { onSuccess: (tender) => void navigate(`/ausschreibung?ausschreibung=${tender.id}`) },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4 text-sm" aria-label="Neue Ausschreibung">
      <Card>
        <label className="block">
          Titel
          <input
            className={input}
            required
            minLength={3}
            maxLength={200}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
      </Card>
      <Card>
        <h2 className="mb-3 text-base font-semibold">Positionen</h2>
        <ul className="space-y-3">
          {rows.map((row, index) => (
            <li key={row.id} className="grid grid-cols-2 gap-2 sm:grid-cols-[1fr_8rem_6rem_auto]">
              <label className="col-span-2 sm:col-span-1">
                Artikel {index + 1}
                <input
                  className={input}
                  required
                  minLength={2}
                  maxLength={200}
                  value={row.article}
                  onChange={(e) => change(row.id, { article: e.target.value })}
                />
              </label>
              <label>
                Bedarf {index + 1}
                <input
                  className={input}
                  type="number"
                  required
                  min={1}
                  max={1000000000}
                  step={1}
                  value={row.quantity}
                  onChange={(e) => change(row.id, { quantity: e.target.value })}
                />
              </label>
              <label>
                Einheit {index + 1}
                <input
                  className={input}
                  required
                  maxLength={20}
                  value={row.unit}
                  onChange={(e) => change(row.id, { unit: e.target.value })}
                />
              </label>
              {rows.length > 1 && (
                <button
                  type="button"
                  className={`${secondaryButton} self-end`}
                  onClick={() => setRows(rows.filter((other) => other.id !== row.id))}
                >
                  Position {index + 1} entfernen
                </button>
              )}
            </li>
          ))}
        </ul>
        <button
          type="button"
          className={`${secondaryButton} mt-3`}
          disabled={rows.length >= 50}
          onClick={() => setRows([...rows, emptyRow(Math.max(...rows.map((r) => r.id)) + 1)])}
        >
          Position hinzufügen
        </button>
        {twice && (
          <p role="alert" className="mt-2 text-red-800">
            Jeder Artikel darf nur einmal vorkommen.
          </p>
        )}
      </Card>
      <Card>
        <h2 className="mb-3 text-base font-semibold">Bewertung</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {WEIGHTS.map(([key, label]) => (
            <label key={key} className="block">
              Gewicht {label} (%)
              <input
                className={input}
                type="number"
                required
                min={0}
                max={100}
                step={1}
                value={weights[key]}
                onChange={(e) => setWeights({ ...weights, [key]: e.target.value })}
              />
            </label>
          ))}
          <label className="block">
            K.-o.: maximale Lieferzeit (Tage)
            <input
              className={input}
              type="number"
              min={1}
              max={3650}
              placeholder="keine Grenze"
              value={maxLead}
              onChange={(e) => setMaxLead(e.target.value)}
            />
          </label>
          <label className="block">
            K.-o.: Mindest-Qualitätsnote (1 bis 5)
            <input
              className={input}
              type="number"
              min={1}
              max={5}
              placeholder="keine Grenze"
              value={minQuality}
              onChange={(e) => setMinQuality(e.target.value)}
            />
          </label>
        </div>
        <label className="mt-3 flex items-center gap-2">
          <input type="checkbox" checked={iso} onChange={(e) => setIso(e.target.checked)} />
          K.-o.: ISO 9001 verlangt
        </label>
        <label className="mt-2 flex items-center gap-2">
          <input type="checkbox" checked={skonto} onChange={(e) => setSkonto(e.target.checked)} />
          Skonto abziehen
        </label>
        {sum !== 100 && (
          <p role="alert" className="mt-2 text-red-800">
            Die Gewichte müssen zusammen 100 ergeben (aktuell {sum}).
          </p>
        )}
      </Card>
      <Card>
        <h2 className="mb-1 text-base font-semibold">Wechselkurse (nur falls nötig)</h2>
        <p className="mb-3 text-slate-600">Fremdwährung je 1 EUR. Leer lassen, wenn nicht gebraucht.</p>
        <div className="grid gap-3 sm:grid-cols-4">
          {CURRENCIES.map((currency) => (
            <label key={currency} className="block">
              {currency}
              <input
                className={input}
                inputMode="decimal"
                value={rates[currency]}
                onChange={(e) => setRates({ ...rates, [currency]: e.target.value })}
              />
            </label>
          ))}
          <label className="block">
            Kursdatum
            <input
              className={input}
              type="date"
              required
              value={rateDate}
              onChange={(e) => setRateDate(e.target.value)}
            />
          </label>
        </div>
        {badRate && (
          <p role="alert" className="mt-2 text-red-800">
            Ein Kurs ist eine Zahl mit höchstens sechs Nachkommastellen.
          </p>
        )}
      </Card>
      <p className="text-slate-600">
        Wer eine Ausschreibung anlegt, hat mitgewirkt und kann ihre Entscheidung nicht freigeben.
        Positionen lassen sich nach dem Anlegen nicht mehr ändern.
      </p>
      <button type="submit" className={primaryButton} disabled={!valid || create.isPending}>
        {create.isPending ? "Legt an …" : "Ausschreibung anlegen"}
      </button>
      {create.isError && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-900">
          {create.error.message}
        </p>
      )}
    </form>
  );
}

export function NewTenderPage({ session }: { session: Session }) {
  const config = useConfig();
  const allowed = session.user.roles.includes("buyer") && config.data?.demo_mode === false;
  return (
    <>
      <PageHeader title="Neue Ausschreibung" />
      {config.isPending ? (
        <Loading />
      ) : allowed ? (
        <TenderForm session={session} />
      ) : (
        <Card>
          <Empty>Anlegen kann nur der Einkauf, und nicht in der öffentlichen Demo.</Empty>
        </Card>
      )}
    </>
  );
}
