import { useState } from "react";
import type { EmailDraft } from "../api/client";
import { useEmails } from "../api/queries";
import { EMAIL_KINDS } from "../labels";
import { Empty, ErrorState, Loading } from "./states";
import { input, secondaryButton } from "./ui";

function One({ draft }: { draft: EmailDraft }) {
  const [text, setText] = useState(`Betreff: ${draft.subject}\n\n${draft.body}`);
  const [copied, setCopied] = useState("");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied("Kopiert.");
    } catch {
      setCopied("Kopieren nicht möglich. Bitte den Text markieren.");
    }
  }

  return (
    <details className="rounded-lg border border-slate-200">
      <summary className="cursor-pointer px-3 py-2">
        {EMAIL_KINDS[draft.kind]} an {draft.supplier}
      </summary>
      <div className="space-y-2 border-t border-slate-200 p-3">
        {draft.arguments.length > 0 && (
          <div className="rounded-lg bg-amber-50 p-3 text-amber-950">
            <p className="font-semibold">Nur intern, nicht Teil der E-Mail:</p>
            <ul className="list-disc pl-5">
              {draft.arguments.map((argument) => (
                <li key={argument}>{argument}</li>
              ))}
            </ul>
          </div>
        )}
        <label className="block">
          Entwurf
          <textarea
            className={`${input} font-mono text-xs`}
            rows={14}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <div className="flex items-center gap-3">
          <button type="button" className={secondaryButton} onClick={() => void copy()}>
            Text kopieren
          </button>
          <span role="status">{copied}</span>
        </div>
      </div>
    </details>
  );
}

export function EmailDrafts({ tender }: { tender: number }) {
  const emails = useEmails(tender);
  return (
    <div className="space-y-2 text-sm">
      <p className="text-slate-600">
        QuotePilot versendet nichts. Zusage und Absagen gibt es erst nach der Freigabe.
        Änderungen am Text werden nicht gespeichert.
      </p>
      {emails.isPending && <Loading />}
      {emails.isError && (
        <ErrorState message={emails.error.message} onRetry={() => void emails.refetch()} />
      )}
      {emails.data?.length === 0 && <Empty>Zurzeit gibt es keinen Entwurf.</Empty>}
      {emails.data?.map((draft) => (
        <One key={`${draft.kind}/${draft.quote_id}/${draft.body}`} draft={draft} />
      ))}
    </div>
  );
}
