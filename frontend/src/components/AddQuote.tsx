import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import type { QuoteAdded, Tender } from "../api/client";
import { useConfig, useLoadSampleQuote, useUploadQuote } from "../api/queries";
import { input, primaryButton, secondaryButton } from "./ui";

function Added({ tender, quote }: { tender: number; quote: QuoteAdded }) {
  return (
    <p>
      Angebot von {quote.supplier} gelesen.{" "}
      <Link
        className="text-blue-800 underline"
        to={`/pruefen?ausschreibung=${tender}&angebot=${quote.quote_id}`}
      >
        Jetzt prüfen
      </Link>
    </p>
  );
}

/** A local model needs far longer than the rules; say so while waiting. */
function useReading() {
  const config = useConfig();
  return config.data?.extraction_mode === "ollama"
    ? "Das lokale Modell liest, das kann dauern …"
    : "Liest das Dokument …";
}

function Upload({ tender, csrfToken }: { tender: number; csrfToken: string }) {
  const upload = useUploadQuote(tender, csrfToken);
  const [supplier, setSupplier] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const reading = useReading();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    const form = event.currentTarget;
    upload.mutate(
      { supplier: supplier.trim(), file },
      {
        onSuccess: () => {
          form.reset();
          setSupplier("");
          setFile(null);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-2" aria-label="Angebot hochladen">
      <label className="block">
        Lieferant
        <input
          className={input}
          required
          minLength={2}
          maxLength={200}
          value={supplier}
          onChange={(e) => setSupplier(e.target.value)}
        />
      </label>
      <label className="block">
        Datei (PDF, XLSX oder CSV, höchstens 5 MB)
        <input
          type="file"
          className={input}
          accept=".pdf,.xlsx,.csv"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
      </label>
      <button type="submit" className={primaryButton} disabled={!file || upload.isPending}>
        {upload.isPending ? reading : "Hochladen"}
      </button>
      {upload.isSuccess && <Added tender={tender} quote={upload.data} />}
      {upload.isError && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-900">
          {upload.error.message}
        </p>
      )}
    </form>
  );
}

/** Shown to buyers only; the backend enforces that. */
export function AddQuote({ tender, csrfToken }: { tender: Tender; csrfToken: string }) {
  const sample = useLoadSampleQuote(tender.id, csrfToken);
  const reading = useReading();
  return (
    <div className="mt-3 space-y-3 text-sm">
      {tender.sample_quotes_waiting > 0 && (
        <button
          type="button"
          className={secondaryButton}
          disabled={sample.isPending}
          onClick={() => sample.mutate()}
        >
          {sample.isPending
            ? reading
            : `Beispiel-Angebot laden (${tender.sample_quotes_waiting} übrig)`}
        </button>
      )}
      {sample.isSuccess && <Added tender={tender.id} quote={sample.data} />}
      {sample.isError && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-900">
          {sample.error.message}
        </p>
      )}
      {tender.uploads_allowed ? (
        <Upload tender={tender.id} csrfToken={csrfToken} />
      ) : (
        <p className="text-slate-600">In der Demo sind eigene Uploads abgeschaltet.</p>
      )}
    </div>
  );
}
