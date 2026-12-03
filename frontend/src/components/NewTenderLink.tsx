import { Link } from "react-router";
import type { Session } from "../api/client";
import { useConfig } from "../api/queries";
import { secondaryButton } from "./ui";

/** Only a convenience: the backend refuses everyone else, and the demo altogether. */
export function NewTenderLink({ session }: { session: Session }) {
  const config = useConfig();
  if (!session.user.roles.includes("buyer") || config.data?.demo_mode !== false) return null;
  return (
    <p className="my-4">
      <Link className={`${secondaryButton} inline-block`} to="/ausschreibung/neu">
        Neue Ausschreibung
      </Link>
    </p>
  );
}
