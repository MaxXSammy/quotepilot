import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { ApiError, type Field, type Review, type Session, type Slot } from "../api/client";
import { useReview, useReviewChange, useTender, type ReviewChange } from "../api/queries";
import { LockNotice } from "../components/LockNotice";
import { ReadBy, StoredRun } from "../components/Reading";
import { place, SourceDocumentView } from "../components/SourceDocumentView";
import { Empty, ErrorState, Loading } from "../components/states";
import { CurrentTender } from "../components/TenderScope";
import { Card, input, PageHeader, primaryButton, secondaryButton } from "../components/ui";
import { fieldValue, germanInput } from "../format";
import { QUOTE_STATUS, VALUE_STATUS } from "../labels";

const identity = (field: { key: string; position: number | null; tier_no?: number | null }) =>
  `${field.position ?? 0}/${field.tier_no ?? 0}/${field.key}`;

const CHOICES: Record<string, [string, string][]> = {
  freight_term: [
    ["amount", "Frachtbetrag"],
    ["free_house", "frei Haus"],
  ],
  iso9001: [
    ["true", "ja"],
    ["false", "nein"],
  ],
};

interface Target {
  key: string;
  label: string;
  position: number | null;
  tier_no: number | null;
}

function CorrectionForm({
  target,
  initial,
  candidates,
  busy,
  onSave,
}: {
  target: Target;
  initial: string;
  candidates: string[];
  busy: boolean;
  onSave: (value: string, reason: string) => void;
}) {
  const [value, setValue] = useState(initial);
  const [reason, setReason] = useState("");
  const choices = CHOICES[target.key];

  function submit(event: FormEvent) {
    event.preventDefault();
    onSave(value.trim(), reason.trim());
  }

  return (
    <form onSubmit={submit} className="mt-2 space-y-2" aria-label={`${target.label} ändern`}>
      {candidates.length > 0 && (
        <p className="flex flex-wrap items-center gap-2">
          Übernehmen:
          {candidates.map((candidate) => (
            <button
              key={candidate}
              type="button"
              className={secondaryButton}
              onClick={() => setValue(germanInput(target.key, candidate))}
            >
              {fieldValue(target.key, candidate)}
            </button>
          ))}
        </p>
      )}
      <label className="block">
        Wert
        {choices ? (
          <select className={input} value={value} onChange={(e) => setValue(e.target.value)}>
            <option value="">– kein Wert –</option>
            {choices.map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        ) : (
          <input
            className={input}
            maxLength={100}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        )}
      </label>
      <label className="block">
        Grund (Pflicht)
        <input
          className={input}
          required
          minLength={3}
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <button type="submit" className={primaryButton} disabled={busy || reason.trim().length < 3}>
        {busy ? "Speichert …" : "Wert speichern"}
      </button>
    </form>
  );
}

/** The lines around the source of a value, for screens too narrow to show the document beside it. */
function surroundings(review: Review, field: Field) {
  const document = review.documents.find((entry) => entry.id === field.document_id);
  const hit = field.locator?.row_index;
  if (!document || hit === undefined) return [];
  return [hit - 1, hit, hit + 1].flatMap((index) => {
    const row = document.rows[index];
    if (!row) return [];
    const text = row.cells.filter((cell) => !cell.hidden).map((cell) => cell.text);
    return [{ index, marked: index === hit, text: text.join(" | ") }];
  });
}

function ValueItem({
  field,
  context,
  selected,
  editable,
  busy,
  onSelect,
  onSave,
}: {
  field: Field;
  context: ReturnType<typeof surroundings>;
  selected: boolean;
  editable: boolean;
  busy: boolean;
  onSelect: () => void;
  onSave: (value: string, reason: string) => void;
}) {
  const status = VALUE_STATUS[field.status] ?? field.status;
  const open = field.status === "needs_review";
  return (
    <li className={`rounded-lg border ${selected ? "border-blue-700" : "border-slate-200"}`}>
      <button
        type="button"
        aria-expanded={selected}
        onClick={onSelect}
        className="flex w-full flex-wrap items-center justify-between gap-2 px-3 py-2 text-left"
      >
        <span>{field.label}</span>
        <span className="flex items-center gap-2">
          <span className="font-semibold">{fieldValue(field.key, field.value)}</span>
          <span
            className={`rounded-full px-2 py-0.5 text-xs ${open ? "bg-amber-100 text-amber-950" : "bg-slate-100 text-slate-700"}`}
          >
            {status}
          </span>
        </span>
      </button>
      {selected && (
        <div className="space-y-1 border-t border-slate-200 px-3 py-2">
          {field.note && <p className="text-amber-900">{field.note}</p>}
          {field.locator ? (
            <p>
              Fundstelle ({place(field.locator)}): <q>{field.raw_text}</q>
            </p>
          ) : (
            <p>Von Hand ergänzt, ohne Fundstelle.</p>
          )}
          {context.length > 0 && (
            <div aria-hidden="true" className="rounded-lg border border-slate-200 lg:hidden">
              {context.map((line) => (
                <p key={line.index} className={`px-2 py-1 ${line.marked ? "bg-yellow-100" : ""}`}>
                  {line.text}
                </p>
              ))}
            </div>
          )}
          {field.correction_reason && (
            <p>
              {field.status === "corrected" &&
                `Vorher: ${fieldValue(field.key, field.original_value)}. `}
              Grund: {field.correction_reason}
              {field.corrected_by && ` (${field.corrected_by})`}
            </p>
          )}
          {editable && (
            <CorrectionForm
              target={field}
              initial={germanInput(field.key, field.value)}
              candidates={field.candidates}
              busy={busy}
              onSave={onSave}
            />
          )}
        </div>
      )}
    </li>
  );
}

function AddValue({
  slots,
  busy,
  onSave,
}: {
  slots: Slot[];
  busy: boolean;
  onSave: (slot: Slot, value: string, reason: string) => void;
}) {
  const [chosen, setChosen] = useState("");
  const slot = slots.find((entry) => identity(entry) === chosen);
  if (!slots.length) return null;
  return (
    <div className="mt-4 border-t border-slate-200 pt-4 text-sm">
      <label className="block">
        Fehlenden Wert ergänzen
        <select className={input} value={chosen} onChange={(e) => setChosen(e.target.value)}>
          <option value="">– Feld wählen –</option>
          {slots.map((entry) => (
            <option key={identity(entry)} value={identity(entry)}>
              {entry.label}
            </option>
          ))}
        </select>
      </label>
      {slot && (
        <CorrectionForm
          key={chosen}
          target={{ ...slot, tier_no: null }}
          initial=""
          candidates={[]}
          busy={busy}
          onSave={(value, reason) => onSave(slot, value, reason)}
        />
      )}
    </div>
  );
}

function Quality({
  rating,
  editable,
  busy,
  onChange,
}: {
  rating: number | null;
  editable: boolean;
  busy: boolean;
  onChange: (rating: number | null) => void;
}) {
  return (
    <label className="block text-sm">
      Qualitätsnote (1 bis 5, vom Einkauf vergeben)
      <select
        className={input}
        disabled={!editable || busy}
        value={rating ?? ""}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
      >
        <option value="">– keine Note –</option>
        {[1, 2, 3, 4, 5].map((note) => (
          <option key={note} value={note}>
            {note}
          </option>
        ))}
      </select>
    </label>
  );
}

function ReviewDetail({
  review,
  session,
  locked,
  onReload,
}: {
  review: Review;
  session: Session;
  locked: boolean;
  onReload: () => void;
}) {
  const save = useReviewChange(review.tender_id, review.quote_id, session.csrf_token);
  const editable = session.user.roles.includes("buyer") && !locked;
  const [selected, setSelected] = useState(() => {
    const first =
      review.fields.find((field) => field.status === "needs_review") ??
      review.fields.find((field) => field.value === null);
    return first ? identity(first) : "";
  });
  const current = review.fields.find((field) => identity(field) === selected);
  const conflict = save.error instanceof ApiError && save.error.status === 409;

  function change(next: ReviewChange) {
    save.mutate(next);
  }
  function correct(target: Omit<Target, "label">, value: string, reason: string) {
    change({
      kind: "value",
      body: {
        version: review.version,
        key: target.key,
        position: target.position,
        tier_no: target.tier_no,
        value: value === "" ? null : value,
        reason,
      },
    });
  }

  // What needs a person comes first, everything that is settled follows by position.
  const open = review.fields.filter((field) => field.status === "needs_review");
  const settled = review.fields.filter((field) => field.status !== "needs_review");
  const groups = [
    ...(open.length ? [{ title: `Zu prüfen (${open.length})`, fields: open }] : []),
    ...[...new Set(settled.map((field) => field.position))].map((position) => ({
      title: position === null ? "Konditionen" : `Position ${position}`,
      fields: settled.filter((field) => field.position === position),
    })),
  ];

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1 basis-80">
            <h2 className="font-semibold">
              {review.supplier}: {QUOTE_STATUS[review.status]}
            </h2>
            {review.reasons.length > 0 && (
              <ul className="mt-2 list-disc pl-5 text-sm">
                {review.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            )}
            {review.documents.some((document) => document.flags.length > 0) && (
              <p role="alert" className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-900">
                <strong>Verdächtiger Inhalt:</strong> Das Dokument enthält Text, der wie eine
                Anweisung an eine KI aussieht oder für Leser unsichtbar ist. Er wird nicht befolgt.
                Bitte prüfe die rot markierten Zeilen.
              </p>
            )}
          </div>
          <div className="w-full sm:w-72">
            <Quality
              rating={review.quality_rating}
              editable={editable}
              busy={save.isPending}
              onChange={(rating) =>
                change({ kind: "quality", body: { version: review.version, rating } })
              }
            />
          </div>
        </div>
        <p role="status" className="mt-2 text-sm text-green-800">
          {save.isSuccess ? "Gespeichert." : ""}
        </p>
        {save.isError && (
          <div role="alert" className="mt-2 rounded-lg bg-red-50 p-3 text-sm text-red-900">
            <p>{save.error.message}</p>
            {conflict && (
              <button
                type="button"
                className={`${secondaryButton} mt-2`}
                onClick={() => {
                  save.reset();
                  onReload();
                }}
              >
                Neu laden
              </button>
            )}
          </div>
        )}
      </Card>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-semibold">Erkannte Werte</h2>
          {review.fields.length === 0 && <Empty>Es wurde kein Wert erkannt.</Empty>}
          {groups.map((group) => (
            <section key={group.title} className="mb-4">
              <h3 className="mb-1 text-sm text-slate-600">{group.title}</h3>
              <ul className="space-y-1 text-sm">
                {group.fields.map((field) => (
                  <ValueItem
                    // A new version resets the form to the stored value.
                    key={`${identity(field)}/${review.version}`}
                    field={field}
                    context={surroundings(review, field)}
                    selected={identity(field) === selected}
                    editable={editable}
                    busy={save.isPending}
                    onSelect={() => setSelected(identity(field) === selected ? "" : identity(field))}
                    onSave={(value, reason) => correct(field, value, reason)}
                  />
                ))}
              </ul>
            </section>
          ))}
          {editable && (
            <AddValue
              key={review.version}
              slots={review.slots}
              busy={save.isPending}
              onSave={(slot, value, reason) => correct({ ...slot, tier_no: null }, value, reason)}
            />
          )}
        </Card>
        <div className="lg:sticky lg:top-4">
          <Card>
            <h2 className="mb-3 font-semibold">Dokument</h2>
            {review.documents.length === 0 && <Empty>Zu diesem Angebot gibt es kein Dokument.</Empty>}
            {review.documents.map((document) => (
              <div key={document.id}>
                <p className="mb-2 text-sm text-slate-600">
                  {document.filename} · ausgelesener Text, die markierte Zeile ist die Fundstelle
                </p>
                <ReadBy reading={document.reading} />
                <SourceDocumentView
                  document={document}
                  marked={current?.document_id === document.id ? current.locator : null}
                />
                {document.stored_run && <StoredRun run={document.stored_run} />}
              </div>
            ))}
          </Card>
        </div>
      </div>
    </div>
  );
}

function QuoteReview({
  tender,
  quote,
  session,
  locked,
}: {
  tender: number;
  quote: number;
  session: Session;
  locked: boolean;
}) {
  const review = useReview(tender, quote);
  if (!review.data) {
    return (
      <Card>
        {review.isError ? (
          <ErrorState message={review.error.message} onRetry={() => void review.refetch()} />
        ) : (
          <Loading />
        )}
      </Card>
    );
  }
  return (
    <ReviewDetail
      review={review.data}
      session={session}
      locked={locked}
      onReload={() => void review.refetch()}
    />
  );
}

function ReviewView({ id, session }: { id: number; session: Session }) {
  const tender = useTender(id);
  const [params, setParams] = useSearchParams();
  const data = tender.data;

  if (!data) {
    return (
      <>
        <PageHeader title="Prüfen" />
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
  const wanted = Number(params.get("angebot"));
  const quote =
    data.quotes.find((entry) => entry.id === wanted) ??
    data.quotes.find((entry) => entry.open_values > 0) ??
    data.quotes[0];

  return (
    <>
      <PageHeader title="Prüfen" subtitle={data.title} />
      {!quote ? (
        <Card>
          <Empty>Es gibt noch keine Angebote.</Empty>
          <Link className="text-blue-800 underline" to={`/ausschreibung?ausschreibung=${id}`}>
            Zur Ausschreibung
          </Link>
        </Card>
      ) : (
        <>
          <nav aria-label="Angebote" className="mb-4 flex flex-wrap gap-2 text-sm">
            {data.quotes.map((entry) => (
              <button
                key={entry.id}
                type="button"
                aria-current={entry.id === quote.id ? "true" : undefined}
                className={`${secondaryButton} aria-current:border-blue-700 aria-current:font-semibold`}
                onClick={() =>
                  setParams({ ausschreibung: String(id), angebot: String(entry.id) })
                }
              >
                {entry.supplier}
                {entry.open_values > 0 && ` · ${entry.open_values} offen`}
                {entry.suspicious && " · verdächtig"}
              </button>
            ))}
          </nav>
          {data.locked && <LockNotice tender={id} />}
          <QuoteReview
            key={quote.id}
            tender={id}
            quote={quote.id}
            session={session}
            locked={data.locked}
          />
        </>
      )}
    </>
  );
}

export function ReviewPage({ session }: { session: Session }) {
  return (
    <CurrentTender session={session} title="Prüfen">
      {(id) => <ReviewView id={id} session={session} />}
    </CurrentTender>
  );
}
