import type { Persona, Role } from "./api/client";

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
