import { useState, type FormEvent } from "react";
import { api, ApiError, type Decision, type Session, type Step } from "../api/client";
import { useDecision, useDecisionChange, type DecisionChange } from "../api/queries";
import { EmailDrafts } from "../components/EmailDrafts";
import { Pending } from "../components/QueryCard";
import { NotRanked, Ranking } from "../components/results";
import { Empty } from "../components/states";
import { CurrentTender } from "../components/TenderScope";
import { Card, input, PageHeader, primaryButton, secondaryButton } from "../components/ui";
import { amount, moment } from "../format";

const MIN_JUSTIFICATION = 10;

type Send = (change: DecisionChange) => void;

function step(data: Decision, action: Step, comment = ""): DecisionChange {
  return {
    kind: "step",
    body: {
      action,
      version: data.decision!.version,
      tender_version: data.tender_version,
      comment,
    },
  };
}

function DraftForm({ data, busy, send }: { data: Decision; busy: boolean; send: Send }) {
  const saved = data.decision;
  const [quote, setQuote] = useState(String(saved?.quote_id ?? ""));
  const [justification, setJustification] = useState(saved?.justification ?? "");
  const [risks, setRisks] = useState(saved?.risks ?? "");
  const [assumptions, setAssumptions] = useState(saved?.assumptions ?? "");

  const selectable = data.choices.some((choice) => String(choice.quote_id) === quote);
  const complete = selectable && justification.trim().length >= MIN_JUSTIFICATION;
  const changed =
    !saved ||
    quote !== String(saved.quote_id) ||
    justification.trim() !== saved.justification ||
    risks.trim() !== saved.risks ||
    assumptions.trim() !== saved.assumptions;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!complete) return;
    send({
      kind: "save",
      body: {
        quote_id: Number(quote),
        justification,
        risks,
        assumptions,
        version: saved?.version ?? null,
      },
    });
  }

  if (!data.choices.length) {
    return <Empty>Noch ist kein Angebot bewertet. Bitte zuerst die offenen Werte prüfen.</Empty>;
  }
  return (
    <form onSubmit={submit} className="space-y-3 text-sm" aria-label="Entscheidung">
      <label className="block">
        Gewähltes Angebot (nur bewertete)
        <select className={input} value={quote} onChange={(e) => setQuote(e.target.value)}>
          <option value="">– bitte wählen –</option>
          {data.choices.map((choice) => (
            <option key={choice.quote_id} value={choice.quote_id}>
              Rang {choice.rank}: {choice.supplier} · {amount(choice.score)} Punkte ·{" "}
              {amount(choice.total_eur)} €
            </option>
          ))}
        </select>
      </label>
      {saved && !data.choices.some((choice) => choice.quote_id === saved.quote_id) && (
        <p role="alert" className="text-red-800">
          {saved.supplier} ist nicht mehr bewertet. Bitte neu wählen oder die Werte prüfen.
        </p>
      )}
      {(
        [
          ["Begründung (Pflicht)", justification, setJustification],
          ["Risiken", risks, setRisks],
          ["Annahmen", assumptions, setAssumptions],
        ] as const
      ).map(([label, value, set]) => (
        <label key={label} className="block">
          {label}
          <textarea
            className={input}
            rows={3}
            maxLength={4000}
            value={value}
            onChange={(e) => set(e.target.value)}
          />
        </label>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={secondaryButton} disabled={!complete || !changed || busy}>
          Entwurf speichern
        </button>
        {data.actions.includes("submit") && (
          <button
            type="button"
            className={primaryButton}
            disabled={changed || !selectable || busy}
            onClick={() => send(step(data, "submit"))}
          >
            Zur Freigabe einreichen
          </button>
        )}
      </div>
      {saved && changed && <p className="text-slate-600">Erst speichern, dann einreichen.</p>}
    </form>
  );
}

function Submitted({ data }: { data: Decision }) {
  const decision = data.decision!;
  return (
    <dl className="space-y-2 text-sm">
      {[
        ["Gewähltes Angebot", decision.supplier],
        ["Begründung", decision.justification],
        ["Risiken", decision.risks || "Keine angegeben."],
        ["Annahmen", decision.assumptions || "Keine zusätzlichen angegeben."],
      ].map(([term, text]) => (
        <div key={term}>
          <dt className="font-semibold">{term}</dt>
          <dd className="whitespace-pre-wrap">{text}</dd>
        </div>
      ))}
    </dl>
  );
}

function Verdict({ data, busy, send }: { data: Decision; busy: boolean; send: Send }) {
  const [comment, setComment] = useState("");
  const has = (action: Step) => data.actions.includes(action);
  const judging = has("approve") || has("reject");

  if (!judging && !has("withdraw") && !has("revise") && !data.approval_blocked) return null;
  return (
    <div className="mt-4 space-y-3 border-t border-slate-200 pt-4 text-sm">
      {data.approval_blocked && (
        <p className="rounded-lg bg-amber-50 p-3 text-amber-950">{data.approval_blocked}</p>
      )}
      {judging && (
        <label className="block">
          Kommentar (zum Zurückweisen Pflicht)
          <textarea
            className={input}
            rows={2}
            maxLength={2000}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
          />
        </label>
      )}
      <div className="flex flex-wrap gap-3">
        {has("approve") && (
          <button
            type="button"
            className={primaryButton}
            disabled={busy}
            onClick={() => send(step(data, "approve", comment))}
          >
            Freigeben
          </button>
        )}
        {has("reject") && (
          <button
            type="button"
            className={secondaryButton}
            disabled={busy || !comment.trim()}
            onClick={() => send(step(data, "reject", comment))}
          >
            Zurückweisen
          </button>
        )}
        {has("withdraw") && (
          <button
            type="button"
            className={secondaryButton}
            disabled={busy}
            onClick={() => send(step(data, "withdraw"))}
          >
            Zurückziehen
          </button>
        )}
        {has("revise") && (
          <button
            type="button"
            className={primaryButton}
            disabled={busy}
            onClick={() => send(step(data, "revise"))}
          >
            Überarbeiten
          </button>
        )}
      </div>
      {has("approve") && <p className="text-slate-600">Eine Freigabe ist endgültig.</p>}
    </div>
  );
}

function ApprovalView({ id, session }: { id: number; session: Session }) {
  const query = useDecision(id);
  const change = useDecisionChange(id, session.csrf_token);
  const data = query.data;
  if (!data) return <Pending title="Freigabe" query={query} />;

  const { decision, snapshot } = data;
  const conflict = change.error instanceof ApiError && change.error.status === 409;
  const send: Send = (next) => change.mutate(next);

  return (
    <>
      <PageHeader title="Freigabe" subtitle={snapshot.title} />
      <div className="space-y-4">
        <Card>
          <h2 className="font-semibold">
            Stand: {decision?.status_label ?? "noch keine Entscheidung"}
          </h2>
          {data.frozen && (
            <p className="mt-1 text-sm text-slate-600">
              Rechenstand vom {moment(snapshot.taken_at)}, eingefroren beim Einreichen.
              {decision?.status !== "rejected" && " Werte, Gewichte und Angebote sind gesperrt."}
            </p>
          )}
          <div className="mt-4">
            {data.can_edit ? (
              // A new version from the server resets the form to the stored draft.
              <DraftForm
                key={decision?.version ?? 0}
                data={data}
                busy={change.isPending}
                send={send}
              />
            ) : decision ? (
              <Submitted data={data} />
            ) : (
              <Empty>Der Einkauf hat noch keine Entscheidung angelegt.</Empty>
            )}
          </div>
          <Verdict key={decision?.version ?? 0} data={data} busy={change.isPending} send={send} />
          <p role="status" className="mt-2 text-sm text-green-800">
            {change.isSuccess ? "Gespeichert." : ""}
          </p>
          {change.isError && (
            <div role="alert" className="mt-2 rounded-lg bg-red-50 p-3 text-sm text-red-900">
              <p>{change.error.message}</p>
              {conflict && (
                <button
                  type="button"
                  className={`${secondaryButton} mt-2`}
                  onClick={() => {
                    change.reset();
                    void query.refetch();
                  }}
                >
                  Neu laden
                </button>
              )}
            </div>
          )}
        </Card>
        {decision && (
          <Card>
            <h2 className="mb-2 font-semibold">Entscheidungsvorlage</h2>
            <div className="flex flex-wrap gap-3">
              <a className={primaryButton} href={api.paperUrl(id, "pdf")} download>
                Als PDF exportieren
              </a>
              <a className={secondaryButton} href={api.paperUrl(id, "xlsx")} download>
                Als Excel exportieren
              </a>
            </div>
            {decision.status !== "approved" && (
              <p className="mt-2 text-sm text-slate-600">
                Die Vorlage ist als nicht freigegeben gekennzeichnet.
              </p>
            )}
          </Card>
        )}
        <Card>
          <h2 className="mb-2 font-semibold">Automatisch festgestellt</h2>
          {snapshot.findings.length === 0 && <Empty>Keine Auffälligkeiten.</Empty>}
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {snapshot.findings.map((finding) => (
              <li key={finding}>{finding}</li>
            ))}
          </ul>
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Rangfolge zu diesem Stand</h2>
          <Ranking
              results={snapshot.results.filter((result) => result.status === "ranked")}
              weights={snapshot.weights}
            />
          <h3 className="mt-4 mb-2 text-sm font-semibold">Nicht in der Rangfolge</h3>
          <NotRanked
            tender={id}
            results={snapshot.results.filter((result) => result.status !== "ranked")}
          />
        </Card>
        <Card>
          <h2 className="mb-2 font-semibold">E-Mail-Entwürfe</h2>
          <EmailDrafts tender={id} />
        </Card>
        <Card>
          <h2 className="mb-2 font-semibold">Verlauf</h2>
          {data.history.length === 0 && <Empty>Noch nichts passiert.</Empty>}
          <ol className="space-y-1 text-sm">
            {data.history.map((event, index) => (
              <li key={index}>
                {moment(event.at)} · <strong>{event.label}</strong> · {event.user}
                {event.comment && <>: „{event.comment}“</>}
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  );
}

export function ApprovalPage({ session }: { session: Session }) {
  return (
    <CurrentTender session={session} title="Freigabe">
      {(id) => <ApprovalView id={id} session={session} />}
    </CurrentTender>
  );
}
