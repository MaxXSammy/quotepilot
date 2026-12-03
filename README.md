# QuotePilot

Angebotsvergleich im strategischen Einkauf. **In Entwicklung (Etappe 4):** Anmeldung mit Rollen, Einlesen von Angeboten (PDF, XLSX, CSV) mit Regeln ohne KI, Belegprüfung, Prüfen und Korrigieren, Gesamtkostenvergleich, Entscheidung mit Freigabe im Vier-Augen-Prinzip, Protokoll, Entscheidungsvorlage als PDF und Excel und E-Mail-Entwürfe. Alle Beispieldaten sind erfunden. KI-Anbindung, Evaluation und Online-Demo fehlen noch.

*English: work in progress. A tool for comparing supplier quotes (React, FastAPI, local Ollama only). So far: login with roles, reading PDF/XLSX/CSV quotes with rules (no AI yet), a check of every value against its source, review and correction, total cost comparison, approval with a four-eyes rule, an append-only log, a decision paper (PDF, Excel) and e-mail drafts, all on invented sample data.*

## Lokal starten (Docker)

```powershell
Copy-Item .env.example .env
```

```powershell
docker compose up --build
```

Danach <http://localhost:8000> öffnen. Mit der `.env` aus dem Beispiel gibt es Ein-Klick-Logins mit erfundenen Personen. Ohne Demo-Modus wird ein Benutzer so angelegt:

```powershell
docker compose exec quotepilot python -m app.cli create-user --email du@firma.example --name "Dein Name" --role buyer
```

Die Beispiel-Ausschreibung lädt der Demo-Modus selbst. Ohne ihn:

```powershell
docker compose exec quotepilot python -m app.cli load-sample-data
```

## So wird gelesen

1. Die Datei wird geprüft (Endung und Dateikopf, höchstens 5 MB) und in einem eigenen Prozess mit Zeitlimit ausgelesen. Makros und Formeln werden nicht ausgeführt.
2. Regeln schlagen Werte vor, jeweils mit Zitat und Fundstelle.
3. Die Belegprüfung im Code vergleicht jeden Vorschlag mit der Fundstelle. Nicht belegt, nicht beziffert, widersprüchlich oder nur unsichtbar vorhanden heißt "Prüfung nötig". Es wird nicht geraten.
4. Text, der wie eine Anweisung an eine KI aussieht oder unsichtbar ist, wird markiert.
5. Der Einkauf bestätigt oder korrigiert in der Ansicht "Prüfen", immer mit Grund. Der ursprüngliche Wert bleibt erhalten.

Ausprobieren im Demo-Modus: bei der Kastor Teile KG die Fracht ergänzen und den Vergleich ansehen, bei der zweiten Ausschreibung die Beispiel-Angebote einzeln laden. Die Dokumente entstehen mit `python sampledata/generate.py` aus den Faktendateien `sampledata/tender_*.json`.

## So wird entschieden

1. Der Einkauf wählt ein **bewertetes** Angebot und begründet die Wahl. Ausgeschlossene und ungeprüfte Angebote sind nicht wählbar. Weicht die Wahl vom Rang 1 ab, steht das in der Vorlage.
2. Offene Prüfpunkte bei anderen Angeboten verhindern das Einreichen nicht. Sie stehen automatisch in der Vorlage.
3. Beim Einreichen wird der Rechenstand eingefroren. Werte, Gewichte und Angebote sind gesperrt, bis die Entscheidung zurückgezogen oder zurückgewiesen wird.
4. Freigeben darf nur, wer nicht mitgewirkt hat: weder an Angeboten, Werten, Noten oder Gewichten noch an der Entscheidung. Das prüft allein das Backend.
5. Jede Änderung steht mit Person, Zeit, Wert vorher und nachher im Protokoll. Die Datenbank lehnt Ändern und Löschen dort ab.
6. E-Mail-Entwürfe entstehen aus Vorlagen. Versendet wird nichts. Zahlen anderer Lieferanten kommen im Text an Lieferanten nicht vor.

Ausprobieren im Demo-Modus: als Einkäufer unter "Freigabe" eine Entscheidung anlegen und einreichen, dann als Freigeber anmelden. Als "Einkäufer + Freigeber" lässt sich die eigene Entscheidung nicht freigeben.

## So wird gerechnet

Bestellmenge (mindestens die Mindestmenge), Staffelpreis, Skonto auf den Warenwert, dazu Fracht, dann Umrechnung in Euro. Gerechnet wird nur im Code mit Dezimaltypen. Fehlt ein Wert, gibt es keine Summe, sondern "Prüfung nötig". Die Regeln und die Rundung stehen im [Datenmodell](docs/datenmodell.md), die Tests dazu in [test_tco.py](backend/tests/test_tco.py) und [test_scoring.py](backend/tests/test_scoring.py).

## Entwickeln

Backend (Python 3.12), im Ordner `backend`:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\pip install -c constraints.txt -e ".[dev]"
```

```powershell
.venv\Scripts\python -m alembic upgrade head
```

```powershell
$env:QP_DEMO_MODE="true"; .venv\Scripts\python -m uvicorn app.main:create_app --factory --reload
```

Frontend (Node 26), im Ordner `frontend`:

```powershell
npm ci
```

```powershell
npm run dev
```

## Prüfen

| Ordner | Befehle |
|---|---|
| `backend` | `ruff format --check .`, `ruff check .`, `mypy app`, `pytest` |
| `frontend` | `npm run lint`, `npm test`, `npm run build` |

Nach Änderungen an der API: `python scripts/export_openapi.py` (Backend), dann `npm run generate:api` (Frontend).

## Bekannte Grenzen

- Die Offline-Regeln sind für die Layouts der erfundenen Beispieldokumente geschrieben. Dass sie dort alles finden, sagt nichts über fremde Angebote. Gemessen wird das erst in der Evaluation (Etappe 5).
- Der zurückgelegte Prüfsatz in `eval/holdout` wurde von einem separaten KI-Agenten nur nach einer Formatbeschreibung erzeugt. Er wird bis zur Evaluation nicht geöffnet und nicht zum Abstimmen benutzt. Einschränkung: Ein Dateiname daraus ist beim Entwickeln in einer Git-Meldung sichtbar geworden, Inhalte nicht. Auch ist er so erfunden wie der Rest, also kein Ersatz für echte Angebote.
- Die Belegprüfung zeigt, dass ein Wert an der Fundstelle steht, nicht, dass er richtig gemeint ist.
- Die Erkennung verdächtiger Inhalte ist eine Warnung mit wenigen Mustern, kein Schutzfilter.
- Eingescannte PDFs ohne Textebene werden nicht gelesen (kein OCR). Je Lieferant gibt es ein Angebot.
- Fehlt in einem Angebot eine ganze Staffel, lässt sie sich nicht von Hand anlegen.
- Eigene Ausschreibungen anlegen geht noch nicht.
- Preise sind Nettopreise ohne Zölle. Wechselkurse sind je Ausschreibung fest hinterlegt.
- Das Protokoll erfasst Änderungen an Ausschreibungen, Angeboten, Werten und Entscheidungen, aber keine Anmeldungen und keine Benutzerverwaltung. Wer Zugriff auf die Datenbankdatei hat, kann die Schutz-Trigger entfernen.
- Je Ausschreibung gibt es eine Entscheidung. Eine freigegebene Entscheidung ist endgültig; eine Vergabe auf mehrere Lieferanten gibt es nicht.
- Wer einmal mitgewirkt hat, bleibt für diese Ausschreibung von der Freigabe ausgeschlossen. Ohne zweite Person mit Freigaberolle kann nicht freigegeben werden.
- E-Mail-Entwürfe werden nicht gespeichert. Die Verhandlungsargumente vergleichen Stückpreise nur zwischen Angeboten derselben Währung.
- Die PDF-Vorlage nutzt eine Standardschrift für westeuropäische Zeichen; andere Schriftzeichen erscheinen nicht richtig.
- In der Demo bleiben Änderungen bestehen, bis die Datenbank neu angelegt wird. Einen automatischen Reset gibt es noch nicht.
- Hochgeladene Dateien liegen in der Datenbank.
- Das Login-Rate-Limit liegt im Arbeitsspeicher: Es gilt für eine Instanz und beginnt nach einem Neustart neu. Verteilte Versuche gegen ein Konto aus vielen Adressen bremst es nicht.
- Das Sitzungs-Cookie ist als `Secure` markiert. Der Zugriff funktioniert über `localhost` oder HTTPS, nicht über eine IP-Adresse im Netz ohne HTTPS.

## Dokumentation

[Anforderungen](docs/anforderungen.md) · [Architektur](docs/architektur.md) · [Datenmodell](docs/datenmodell.md) · [Klickentwurf](docs/klickentwurf/index.html)

## Lizenz

[MIT](LICENSE)
