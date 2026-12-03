import { Link, useLocation } from "react-router";
import type { Session, TenderSummary } from "../api/client";
import { useConfig } from "../api/queries";

interface Advice {
  text: string;
  to?: string;
  action?: string;
}

/** What should happen next with a tender. Only advice: the backend decides what is allowed. */
function advise(tender: TenderSummary, session: Session, path: string, demo: boolean): Advice {
  const buyer = session.user.roles.includes("buyer");
  const approver = session.user.roles.includes("approver");
  const status = tender.decision_status;

  if (status === "approved") {
    return {
      text: "Freigegeben. Alle Schritte stehen im Protokoll.",
      to: "/protokoll",
      action: "Zum Protokoll",
    };
  }
  if (status === "submitted") {
    if (approver) {
      return { text: "Zur Freigabe eingereicht.", to: "/freigabe", action: "Prüfen und freigeben" };
    }
    return {
      text: demo
        ? "Eingereicht. Jetzt abmelden und als Freigeber anmelden."
        : "Eingereicht. Jetzt ist eine Person mit Freigaberolle dran.",
    };
  }
  if (!buyer) return { text: "Der Einkauf hat noch nichts zur Freigabe eingereicht." };
  if (status === "rejected") {
    return { text: "Zurückgewiesen.", to: "/freigabe", action: "Entscheidung überarbeiten" };
  }
  if (tender.quote_count === 0) {
    return { text: "Noch keine Angebote.", to: "/ausschreibung", action: "Angebote hinzufügen" };
  }
  if (status === "draft") {
    return {
      text: "Der Entwurf ist gespeichert.",
      to: "/freigabe",
      action: "Zur Freigabe einreichen",
    };
  }
  if (tender.open_checks > 0 && path !== "/vergleich" && path !== "/freigabe") {
    const open =
      tender.open_checks === 1 ? "1 offener Prüfpunkt." : `${tender.open_checks} offene Prüfpunkte.`;
    return { text: open, to: "/pruefen", action: "Werte prüfen" };
  }
  if (tender.ranked_count === 0) {
    return { text: "Noch kein Angebot ist bewertet.", to: "/pruefen", action: "Werte prüfen" };
  }
  if (path === "/vergleich" || path === "/freigabe") {
    const rest = tender.open_checks > 0 ? " Offene Prüfpunkte stehen dann in der Vorlage." : "";
    return {
      text: `Angebot wählen und begründen.${rest}`,
      to: "/freigabe",
      action: "Zur Entscheidung",
    };
  }
  return { text: "Alle Werte sind geklärt.", to: "/vergleich", action: "Angebote vergleichen" };
}

function stages(tender: TenderSummary) {
  const status = tender.decision_status;
  const submitted = status === "submitted" || status === "approved";
  return [
    { label: "Prüfen", done: submitted || (tender.open_checks === 0 && tender.ranked_count > 0) },
    { label: "Entscheiden", done: submitted },
    { label: "Freigeben", done: status === "approved" },
  ];
}

export function NextStep({
  session,
  tender,
  named = false,
}: {
  session: Session;
  tender: TenderSummary;
  named?: boolean;
}) {
  const { pathname } = useLocation();
  const config = useConfig();
  if (!session.user.roles.some((role) => role === "buyer" || role === "approver")) return null;
  const advice = advise(tender, session, pathname, config.data?.demo_mode ?? false);
  const steps = stages(tender);
  const current = steps.findIndex((step) => !step.done);

  return (
    <aside aria-label="Nächster Schritt" className="mb-4 rounded-xl bg-blue-50 p-3 text-sm sm:px-4">
      <ol className="flex flex-wrap gap-x-4 gap-y-1">
        {steps.map((step, index) => (
          <li
            key={step.label}
            aria-current={index === current ? "step" : undefined}
            className="text-slate-600 aria-[current=step]:font-semibold aria-[current=step]:text-blue-900"
          >
            {step.done ? "✓" : `${index + 1}.`} {step.label}
            {step.done && <span className="sr-only"> (erledigt)</span>}
          </li>
        ))}
      </ol>
      <p className="mt-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-blue-950">
        <span>
          {named && `${tender.title}: `}
          {advice.text}
        </span>
        {advice.to && advice.to !== pathname && (
          <Link
            className="font-semibold text-blue-800 underline"
            to={`${advice.to}?ausschreibung=${tender.id}`}
          >
            {advice.action} →
          </Link>
        )}
      </p>
    </aside>
  );
}
