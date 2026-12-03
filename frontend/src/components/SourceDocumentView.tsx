import { useEffect, useRef } from "react";
import type { Field, SourceDocument } from "../api/client";

type Locator = NonNullable<Field["locator"]>;

export function place(locator: Locator) {
  if (locator.page !== null) return `Seite ${locator.page}, Zeile ${locator.row}`;
  if (locator.ref) return `${locator.sheet ? `Blatt ${locator.sheet}, ` : ""}Zelle ${locator.ref}`;
  return `${locator.sheet ? `Blatt ${locator.sheet}, ` : ""}Zeile ${locator.row}`;
}

/** The parsed text of a document. It is only ever shown, never interpreted. */
export function SourceDocumentView({
  document,
  marked,
}: {
  document: SourceDocument;
  marked: Locator | null;
}) {
  const box = useRef<HTMLDivElement>(null);
  const target = useRef<HTMLTableRowElement>(null);
  const flagged = new Set(document.flags.map((flag) => flag.row));

  // Scroll only inside the document box; the page itself must not jump.
  useEffect(() => {
    const [outer, row] = [box.current, target.current];
    if (!outer || !row) return;
    outer.scrollTop +=
      row.getBoundingClientRect().top - outer.getBoundingClientRect().top - outer.clientHeight / 2;
  }, [marked?.row_index]);

  return (
    <div
      ref={box}
      className="max-h-[32rem] overflow-auto rounded-lg border border-slate-200"
      tabIndex={0}
      role="region"
      aria-label={`Inhalt von ${document.filename}`}
    >
      <table className="w-full text-left text-sm">
        <tbody>
          {document.rows.map((row, index) => {
            const hit = marked?.row_index === index;
            return (
              <tr
                key={index}
                ref={hit ? target : undefined}
                aria-current={hit ? "location" : undefined}
                className={`border-t border-slate-100 align-top ${hit ? "bg-yellow-100" : flagged.has(index) ? "bg-red-50" : ""}`}
              >
                <th scope="row" className="px-2 py-1 text-xs font-normal text-slate-500">
                  {row.page === null ? row.number : `${row.page}.${row.number}`}
                </th>
                <td className="px-2 py-1">
                  {row.cells.map((cell, column) => (
                    <span key={column}>
                      {column > 0 && <span className="px-1 text-slate-400">|</span>}
                      <span
                        className={
                          hit && marked.cell_index === column ? "bg-yellow-300 font-semibold" : ""
                        }
                      >
                        {cell.text}
                      </span>
                      {cell.hidden && (
                        <span className="ml-1 rounded bg-red-200 px-1 text-xs text-red-900">
                          unsichtbar im Original
                        </span>
                      )}
                    </span>
                  ))}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
