# QuotePilot: Architektur

Stand: 03.12.2026, Etappe 6.

## 1. Überblick

```mermaid
flowchart LR
  U[Browser<br/>React + TypeScript] -->|HTTPS, Cookie + CSRF-Token| API[FastAPI]
  subgraph Backend
    API --> S[Services<br/>Rechte, Abläufe]
    S --> D[Domäne<br/>TCO, Punktwert, Status<br/>reine Funktionen]
    S --> R[Repositories]
    S --> X[Auslesen<br/>Parser, Extraktor, Belegprüfung]
    S --> E[Export<br/>PDF, Excel, E-Mail-Text]
  end
  R --> DB[(SQLite)]
  X -.nur lokal, optional.-> O[Ollama]
```

In der Demo und im Docker-Betrieb liefert FastAPI auch das gebaute Frontend aus: **ein Container, eine Adresse**. Damit entfallen CORS und ein eigener Reverse-Proxy, und das Cookie bleibt einfach. In der Entwicklung leitet der Vite-Server `/api` an FastAPI weiter.

## 2. Ordnerstruktur

```
quotepilot/
  backend/
    app/
      api/            HTTP-Routen, Pydantic-Schemas
      services/       Anwendungsfälle, Rechteprüfung, Audit
      domain/         tco.py, scoring.py, workflow.py, roles.py (ohne Datenbank, ohne HTTP)
      repositories/   einzige Stelle mit Datenbankzugriff
      extraction/     parsers, offline, ollama, evidence, suspicious
      export/         pdf, xlsx, emails
      security/       passwords, tokens, rate_limit
    migrations/
    tests/
  frontend/src/       pages, components, api
  sampledata/         Faktenquelle, Generator, Dokumente, Gold-Daten
  eval/               Skripte, Entwicklungssatz, Prüfsatz, Ergebnisse
  docs/
```

Abhängigkeiten zeigen nur nach innen: `api -> services -> domain`. Die Domäne importiert nichts aus den anderen Schichten und ist dadurch ohne Server testbar.

## 3. Bausteine

| Zweck | Wahl | Grund |
|---|---|---|
| Frontend | React, TypeScript, Vite | Standard, schneller Build |
| Serverdaten | TanStack Query | Lade- und Fehlerzustände einheitlich |
| Gestaltung | Tailwind CSS, wenige eigene Komponenten | volle Kontrolle, wenig Ballast |
| API-Typen | aus dem OpenAPI-Schema erzeugt | Frontend und Backend laufen nicht auseinander |
| Backend | FastAPI, Pydantic | Vorgabe |
| Datenzugriff | SQLAlchemy 2, Alembic | Wechsel auf PostgreSQL ohne Umbau der Fachlogik |
| PDF lesen | pdfplumber | MIT-Lizenz, passt zum MIT-Repo (PyMuPDF steht unter AGPL) |
| Excel/CSV | openpyxl, Standardbibliothek | Zellbezüge bleiben erhalten |
| PDF erzeugen | ReportLab | läuft unter Windows und im Container ohne Systembibliotheken |
| Passwörter | Argon2 (argon2-cffi) | aktueller Standard |
| Tests | pytest, Vitest, wenige Playwright-Durchläufe | Schwerpunkt auf Rechenregeln und Rechten; im Browser nur Kernablauf und Handybreite |
| Qualität | Ruff, mypy für `app`, ESLint | in GitHub Actions |

Versionen sind festgeschrieben (`backend/constraints.txt`, `frontend/package-lock.json`). TypeScript bleibt vorerst auf 5.9, weil typescript-eslint und openapi-typescript neuere Hauptversionen in ihren Vorgaben noch nicht zulassen.

## 4. Auslesen und Belegprüfung

```mermaid
flowchart LR
  A[Datei] --> B[Eingangsprüfung<br/>Typ, Größe, Seiten]
  B --> C[Parser im eigenen Prozess<br/>mit Zeitlimit]
  C --> D[Text/Zellen mit Positionen]
  D --> E{Modus}
  E --> F[Offline-Regeln]
  E --> G[Ollama]
  F --> H[Vorschläge:<br/>Wert + Zitat + Ort]
  G --> H
  H --> I[Belegprüfung im Code]
  I -->|Zitat am Ort gefunden, Wert passt| J[belegt]
  I -->|fehlt, mehrdeutig, widersprüchlich| K[Prüfung nötig]
```

- Beide Extraktoren liefern dasselbe Format. Die Belegprüfung ist für beide gleich. Es läuft immer genau einer (`QP_EXTRACTION_MODE`), und die Oberfläche zeigt, welcher.
- Das Modell nennt nur Wert und Zeilennummer. Das Zitat nimmt der Code selbst aus dem Dokument, das Modell kann also keines erfinden.
- Die Belegprüfung verlangt bei Positionswerten, dass die Fundstelle oder die nächste Artikelzeile darüber zum Artikel gehört.
- Antwortet Ollama nicht oder falsch, wird kein Angebot angelegt. Es gibt keinen stillen Wechsel auf die Regeln.
- Das LLM bekommt keine Werkzeuge, rechnet nicht und schreibt nicht in die Datenbank. Seine Antwort muss ein Pydantic-Schema erfüllen.
- Dokumenttext steht im Prompt in einem Datenblock, dessen Markierung aus dem Inhalt berechnet wird und deshalb nicht im Dokument vorweggenommen werden kann. Unsichtbarer Text wird dem Modell nicht geschickt. Verdächtige Muster werden markiert.
- Als Adresse für Ollama sind nur lokale Rechner erlaubt; Proxy und Weiterleitungen sind abgeschaltet.
- **Gespeicherte Läufe:** `sampledata/ollama_runs.json` enthält echte Läufe auf den Beispieldokumenten, erkannt über die Prüfsumme der Datei. Die Ansicht "Prüfen" zeigt sie als gespeichert neben den aktuellen Werten und ändert nichts.
- **Grenze:** Die Belegprüfung zeigt, dass ein Wert im Dokument steht, nicht, dass er richtig gemeint ist. Deshalb bleibt die Prüfung durch den Menschen Teil des Ablaufs.
- **Grenze:** Die Offline-Regeln sind auf die Layouts der Beispieldaten ausgelegt. Das gehört ins README.

**Ablage der Dokumente:** Datei, ausgelesener Text und Warnungen liegen in der Datenbank (Tabelle `document`), nicht im Dateisystem. Damit gibt es keine Pfade aus Nutzereingaben, ein Volume und eine Sicherung. Der Preis: Die Datenbank wächst mit den Dateien; bei großen Mengen gehört das in einen Objektspeicher.

**Upload:** Die Datei kommt als Rohdaten (`application/octet-stream`), Lieferant und Dateiname als Parameter. Das Größenlimit greift schon beim Lesen, und eine zusätzliche Abhängigkeit für Formulardaten entfällt.

## 5. Sicherheit

| Thema | Umsetzung |
|---|---|
| Sitzung | zufälliges Token im Cookie (`HttpOnly`, `Secure`, `SameSite=Lax`), in der Datenbank nur der Hash; serverseitig widerrufbar |
| CSRF | Token je Sitzung, muss bei ändernden Anfragen im Header `X-CSRF-Token` stehen |
| Rechte | zentrale Abhängigkeit je Route, Statusübergänge nur über `domain/workflow.py` |
| Vier Augen | Mitwirkende werden je Ausschreibung geführt; Freigabe durch sie wird abgelehnt |
| Audit | keine Änderungs-Route, zusätzlich Datenbank-Trigger gegen UPDATE und DELETE |
| Uploads | Endung und Dateikopf, Größenlimit, Limit für entpackte XLSX-Größe, Parser im eigenen Prozess mit Zeitlimit, keine Makros oder Formeln ausführen; der Dateiname wird nie als Pfad benutzt |
| Export | Textzellen mit `= + - @`, Tab oder Zeilenumbruch am Anfang werden entschärft |
| Login | Rate-Limit je Konto und IP (im Arbeitsspeicher, reicht für eine Instanz) |
| Demo | `QP_DEMO_MODE`: Ein-Klick-Logins, Upload-Route abgeschaltet. `QP_DEMO_RESET_HOURS`: frische Datenbank wird nebenher gebaut und in einem Schritt über die laufende kopiert |
| Anfragegröße | 128 KB, Uploads 5 MB, geprüft vor dem Verarbeiten |

**Rechenstand:** Vergleich, eingefrorener Stand und Exporte benutzen dieselben Modelle (`services/results.py`, `services/snapshots.py`) und können so nicht auseinanderlaufen.

**Grenze Audit-Log:** Wer Zugriff auf die Datenbankdatei hat, kann die Trigger entfernen. Manipulationssicher wäre erst ein getrennter, nur beschreibbarer Speicher.

## 6. SQLite oder PostgreSQL?

SQLite reicht für Version 1: eine Instanz, wenige gleichzeitige Schreibzugriffe, kein eigener Datenbankdienst, Reset der Demo durch Neuaufbau der Datei. Dazu WAL-Modus und aktivierte Fremdschlüssel.

PostgreSQL wird besser, sobald eines davon gilt:
- mehrere Backend-Instanzen oder Datenbank auf einem anderen Rechner,
- viele gleichzeitige Schreibzugriffe,
- Rechte in der Datenbank selbst nötig (z. B. Audit-Tabelle ohne UPDATE-Recht),
- verlässliche Sicherungen mit Wiederherstellung zu einem Zeitpunkt.

Vorbereitet durch: Zugriff nur über Repositories, Migrationen mit Alembic. Beim Wechsel zu prüfen: Geldtyp und Trigger.

## 7. Betrieb

- **Lokal:** Docker Compose mit einem Dienst und einem Volume. Ollama läuft auf dem Rechner selbst und wird über `host.docker.internal` erreicht.
- **Demo:** derselbe Container im Offline-Modus mit gespeicherten Ollama-Ergebnissen. Gehostet unter <https://quotepilot-demo-4lie.onrender.com> auf dem Gratis-Tarif von Render ([render.yaml](../render.yaml), Stand 03.12.2026: 512 MB, Ruhezustand nach 15 Minuten, etwa eine Minute zum Aufwachen, flüchtiger Speicher). Flüchtiger Speicher ist unkritisch, weil die Beispieldaten beim Start neu geladen werden.
- **Entwicklungsrechner:** i7-12700, 32 GB RAM, RTX 3060 Ti (8 GB). Vorhandene Ollama-Modelle: `qwen2.5:7b`, `llama3.1`, `qwen2.5vl:7b`. Die Modellwahl am Entwicklungssatz steht im README.

## 8. Entscheidungen

| Entscheidung | Begründung | Der Preis dafür |
|---|---|---|
| LLM liest nur, Code rechnet | "Beträge müssen wiederholbar und testbar sein. Das Modell liefert Vorschläge mit Zitat, die Rechnung ist deterministisch." | Extraktion und Berechnung brauchen ein sauberes Zwischenformat. |
| Domäne als reine Funktionen | "Die Rechenregeln teste ich ohne Server und Datenbank." | etwas mehr Umwandlungscode |
| Ein Container, eine Adresse | "Weniger bewegliche Teile, kein CORS, einfaches Cookie." | Frontend und Backend nicht getrennt skalierbar |
| Sitzungen statt JWT | "Ich kann Sitzungen sofort widerrufen, und im Browser liegt kein lesbares Token." | ein Datenbankzugriff je Anfrage |
| Rechenstand beim Einreichen einfrieren | "Freigegeben wird genau das, was gesehen wurde, auch wenn sich später Regeln oder Kurse ändern." | doppelte Datenhaltung |
| SQLite | "Passt zur Last. Ich kann benennen, ab wann ich wechsle." | begrenzte Parallelität |
| Offline-Modus | "Die Demo kostet nichts und läuft ohne GPU. Er dient zugleich als Vergleichsbasis in der Evaluation." | zwei Extraktoren zu pflegen |
