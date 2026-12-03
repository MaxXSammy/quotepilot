import { useState, type FormEvent } from "react";
import { useConfig, useDemoLogin, useLogin } from "../api/queries";
import { ErrorState, Loading } from "../components/states";
import { Card, input, primaryButton, secondaryButton } from "../components/ui";
import { PERSONAS } from "../labels";

export function LoginPage() {
  const config = useConfig();
  const login = useLogin();
  const demoLogin = useDemoLogin();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const busy = login.isPending || demoLogin.isPending;
  const error = login.error ?? demoLogin.error;

  function submit(event: FormEvent) {
    event.preventDefault();
    demoLogin.reset();
    login.mutate({ email, password });
  }

  return (
    <main className="mx-auto max-w-md px-4 py-16">
      <Card>
        <h1 className="text-2xl font-semibold">QuotePilot</h1>
        <p className="mb-6 text-slate-600">Angebote vergleichen, belegen, freigeben</p>

        {error && (
          <p role="alert" className="mb-4 rounded-lg bg-red-50 p-3 text-red-900">
            {error.message}
          </p>
        )}

        {config.isPending && <Loading />}
        {config.isError && (
          <ErrorState message={config.error.message} onRetry={() => void config.refetch()} />
        )}

        {config.data?.demo_mode && (
          <div className="mb-6">
            <h2 className="font-semibold">Demo: Ein-Klick-Login</h2>
            <p className="mb-3 text-sm text-slate-600">
              Alle Personen und Daten sind frei erfunden.
              {config.data.demo_reset_hours > 0 &&
                ` Die Demo wird alle ${config.data.demo_reset_hours} Stunden zurückgesetzt; danach bitte neu anmelden.`}
            </p>
            <div className="flex flex-wrap gap-2">
              {PERSONAS.map(({ persona, label }) => (
                <button
                  key={persona}
                  type="button"
                  disabled={busy}
                  className={secondaryButton}
                  onClick={() => {
                    login.reset();
                    demoLogin.mutate(persona);
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        )}

        {config.data && (
          <form onSubmit={submit} className="space-y-4">
            <label className="block text-sm">
              E-Mail
              <input
                className={input}
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>
            <label className="block text-sm">
              Passwort
              <input
                className={input}
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </label>
            <button type="submit" disabled={busy} className={primaryButton}>
              {login.isPending ? "Anmelden …" : "Anmelden"}
            </button>
          </form>
        )}
      </Card>
    </main>
  );
}
