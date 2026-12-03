import type { SourceDocument } from "../api/client";
import { fieldValue } from "../format";
import { VALUE_STATUS } from "../labels";

const seconds = (ms: number) =>
  `${(ms / 1000).toLocaleString("de-DE", { maximumFractionDigits: 1 })} s`;

const day = (iso: string) => iso.split("-").reverse().join(".");

/** How the values of this document were read when it was added. */
export function ReadBy({ reading }: { reading: SourceDocument["reading"] }) {
  if (!reading) return null;
  return (
    <p className="mb-2 text-sm text-slate-600">
      {reading.mode === "offline"
        ? "Gelesen mit Regeln, ohne KI"
        : `Gelesen vom lokalen Modell ${reading.model} in ${seconds(reading.duration_ms)}`}
    </p>
  );
}

/** A recorded run: never live, and it changes nothing. */
export function StoredRun({ run }: { run: NonNullable<SourceDocument["stored_run"]> }) {
  const differing = run.values.filter((value) => !value.same).length;
  return (
    <details className="mt-3 rounded-lg border border-slate-200 p-3 text-sm">
      <summary className="cursor-pointer font-medium">
        Gespeicherter Ollama-Lauf ({run.model}, nicht live)
      </summary>
      <p className="mt-2 text-slate-600">
        Aufgezeichnet am {day(run.recorded_on)} auf {run.hardware}, Dauer {seconds(run.duration_ms)}
        . Dieselbe Belegprüfung wie bei neuen Dokumenten. Der Lauf ändert keinen Wert.{" "}
        {differing === 0
          ? "Alle Werte stimmen mit der Prüfansicht überein."
          : `Abweichungen von der Prüfansicht: ${differing}.`}
      </p>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-left">
          <thead>
            <tr>
              <th scope="col" className="py-1 pr-2">
                Feld
              </th>
              <th scope="col" className="py-1 pr-2">
                Modell las
              </th>
              <th scope="col" className="py-1 pr-2">
                Belegprüfung
              </th>
              <th scope="col" className="py-1">
                Vergleich
              </th>
            </tr>
          </thead>
          <tbody>
            {run.values.map((value) => (
              <tr key={value.label} className="border-t border-slate-100 align-top">
                <th scope="row" className="py-1 pr-2 font-normal">
                  {value.label}
                </th>
                <td className="py-1 pr-2">{value.value === null ? "–" : fieldValue(value.key, value.value)}</td>
                <td className="py-1 pr-2">
                  {value.status === "missing"
                    ? "nicht gelesen"
                    : (value.note ?? VALUE_STATUS[value.status] ?? value.status)}
                </td>
                <td className={value.same ? "py-1" : "py-1 font-semibold text-amber-800"}>
                  {value.same ? "gleich" : "weicht ab"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
