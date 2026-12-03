import type { Session } from "../api/client";
import { useLog, useTender } from "../api/queries";
import { Pending } from "../components/QueryCard";
import { Empty } from "../components/states";
import { CurrentTender } from "../components/TenderScope";
import { Card, PageHeader } from "../components/ui";
import { moment } from "../format";

const cell = "py-2 pr-4 align-top";

function LogView({ id }: { id: number }) {
  const log = useLog(id);
  const tender = useTender(id);
  if (!log.data) return <Pending title="Protokoll" query={log} />;
  return (
    <>
      <PageHeader title="Protokoll" subtitle={tender.data?.title ?? ""} />
      <Card>
        <p className="mb-3 text-sm text-slate-600">
          Einträge lassen sich nur anhängen. Neueste zuerst, höchstens 500.
        </p>
        {log.data.length === 0 && <Empty>Noch keine Änderungen.</Empty>}
        {log.data.length > 0 && (
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Protokoll">
            <table className="w-full text-left text-sm">
              <thead className="text-slate-600">
                <tr>
                  <th className={cell}>Zeit</th>
                  <th className={cell}>Person</th>
                  <th className={cell}>Aktion</th>
                  <th className={cell}>Vorher → nachher</th>
                </tr>
              </thead>
              <tbody>
                {log.data.map((entry) => (
                  <tr key={entry.id} className="border-t border-slate-200">
                    <td className={`${cell} whitespace-nowrap`}>{moment(entry.at)}</td>
                    <td className={cell}>{entry.user}</td>
                    <td className={cell}>
                      <span className="font-medium">{entry.label}</span>
                      <span className="block text-slate-600">{entry.subject}</span>
                    </td>
                    <td className={`${cell} break-words`}>
                      <ul>
                        {entry.changes.map((change) => (
                          <li key={change.field}>
                            {change.field}: {change.before} → {change.after}
                          </li>
                        ))}
                      </ul>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

export function LogPage({ session }: { session: Session }) {
  return (
    <CurrentTender session={session} title="Protokoll">
      {(id) => <LogView id={id} />}
    </CurrentTender>
  );
}
