import { Link } from "react-router";

export function LockNotice({ tender }: { tender: number }) {
  return (
    <p className="mb-4 rounded-lg bg-amber-50 p-3 text-amber-950">
      Gesperrt: Die Entscheidung ist eingereicht oder freigegeben.{" "}
      <Link className="underline" to={`/freigabe?ausschreibung=${tender}`}>
        Zur Freigabe
      </Link>
    </p>
  );
}
