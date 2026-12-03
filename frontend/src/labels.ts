import type { EmailDraft, Persona, Review, Role, TenderSummary } from "./api/client";

export const ROLE_LABELS: Record<Role, string> = {
  buyer: "Einkäufer",
  approver: "Freigeber",
  admin: "Admin",
};

export const PERSONAS: { persona: Persona; label: string }[] = [
  { persona: "buyer", label: "Einkäufer" },
  { persona: "approver", label: "Freigeber" },
  { persona: "admin", label: "Admin" },
  { persona: "lead", label: "Einkäufer + Freigeber" },
];

export const QUOTE_STATUS: Record<Review["status"], string> = {
  ranked: "bewertet",
  needs_review: "Prüfung nötig",
  excluded: "ausgeschlossen (K.-o.)",
};

export const VALUE_STATUS: Record<string, string> = {
  verified: "belegt",
  needs_review: "prüfen",
  corrected: "korrigiert",
  manual: "von Hand",
};

export const EMAIL_KINDS: Record<EmailDraft["kind"], string> = {
  query: "Rückfrage",
  award: "Zusage",
  rejection: "Absage",
};

export const WEIGHTS = [
  ["price", "Gesamtkosten"],
  ["lead_time", "Lieferzeit"],
  ["payment", "Zahlungsziel"],
  ["quality", "Qualität"],
] as const;

export const DECISION_STATUS: Record<NonNullable<TenderSummary["decision_status"]>, string> = {
  draft: "Entwurf",
  submitted: "zur Freigabe",
  approved: "freigegeben",
  rejected: "zurückgewiesen",
};
