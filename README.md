# QuotePilot

[![CI](https://github.com/MaxXSammy/quotepilot/actions/workflows/ci.yml/badge.svg)](https://github.com/MaxXSammy/quotepilot/actions/workflows/ci.yml)

Angebotsvergleich im strategischen Einkauf: Angebote aus PDF, XLSX oder CSV einlesen, jeden Wert gegen seine Fundstelle prüfen, Gesamtkosten vergleichen und die Entscheidung im Vier-Augen-Prinzip freigeben. React und FastAPI; das Sprachmodell läuft, wenn überhaupt, nur lokal über Ollama. Alle Beispieldaten sind erfunden.

![Ablauf in der Demo: Anmelden, Wert prüfen und korrigieren, vergleichen, entscheiden, freigeben, Protokoll](docs/demo.gif)

*English: a portfolio tool for comparing supplier quotes (React, FastAPI, local Ollama only). It reads PDF/XLSX/CSV quotes with rules or a local model, checks every value against its source, compares total cost, and records an approval with a four-eyes rule, an append-only log, a decision paper (PDF, Excel) and e-mail drafts. All data is invented. On a small held-out set of 6 quotes, llama3.1 read 85 of 116 values correctly and the rules 18; see the evaluation section for method and limits. The user interface is German. [Live demo](https://quotepilot-demo-4lie.onrender.com) (free tier, about a minute to wake up).*

## Online-Demo

**<https://quotepilot-demo-4lie.onrender.com>**

Gratis-Tarif von Render ([render.yaml](render.yaml)): Offline-Modus ohne KI, Ein-Klick-Logins, keine eigenen Uploads, nur erfundene Daten. Nach 15 Minuten ohne Zugriff schläft der Dienst; der nächste Aufruf braucht dann etwa eine Minute (laut [Render-Dokumentation](https://render.com/docs/free); bei einer eigenen Messung am 03.12.2026 waren es 77 Sekunden). Beim Aufwachen und alle 6 Stunden werden die Daten auf den Ausgangsstand gesetzt. Alle Besucher teilen sich denselben Stand: Hat gerade jemand die Entscheidung freigegeben, ist das bis zum nächsten Reset zu sehen. Eine eigene Instanz lässt sich mit [diesem Link](https://render.com/deploy?repo=https://github.com/MaxXSammy/quotepilot) anlegen.

**Der Ablauf in fünf Schritten:**

1. Als **Einkäufer** anmelden und die Ausschreibung "Gehäuse- und Befestigungsteile" unter "Prüfen" öffnen.
2. Bei der Kastor Teile KG fehlt die Fracht: Wert und Grund eintragen.
3. Unter "Vergleich" Rangfolge und Rechenweg ansehen.
4. Unter "Freigabe" ein Angebot wählen, begründen und einreichen.
5. Abmelden, als **Freigeber** anmelden, freigeben, die Vorlage exportieren und das "Protokoll" ansehen.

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

## Eigene Ausschreibung

Ohne Demo-Modus legt der Einkauf unter "Ausschreibung" mit "Neue Ausschreibung" Titel, Positionen, Gewichte, K.-o.-Kriterien und bei Bedarf Wechselkurse an und lädt dort die Angebote hoch. Wer anlegt, hat mitgewirkt und darf nicht freigeben. Die Regeln ohne KI sind auf die Beispieldokumente zugeschnitten; bei eigenen Dateien sind mehr Werte von Hand zu ergänzen.

Unter "Vergleich" lassen sich mit "Gewichte ausprobieren" andere Gewichte ansehen, auch in der Demo. Gerechnet wird im Backend; gespeichert und protokolliert wird erst mit "Übernehmen".

## So wird gelesen

1. Die Datei wird geprüft (Endung und Dateikopf, höchstens 5 MB) und in einem eigenen Prozess mit Zeitlimit ausgelesen. Makros und Formeln werden nicht ausgeführt.
2. Regeln **oder** ein lokales Modell schlagen Werte vor, jeweils mit Zitat und Fundstelle. Welcher Modus läuft, steht oben auf jeder Seite.
3. Die Belegprüfung im Code vergleicht jeden Vorschlag mit der Fundstelle. Nicht belegt, nicht beziffert, widersprüchlich oder nur unsichtbar vorhanden heißt "Prüfung nötig". Es wird nicht geraten.
4. Text, der wie eine Anweisung an eine KI aussieht oder unsichtbar ist, wird markiert.
5. Der Einkauf bestätigt oder korrigiert in der Ansicht "Prüfen", immer mit Grund. Der ursprüngliche Wert bleibt erhalten.

Ausprobieren im Demo-Modus: bei der Kastor Teile KG die Fracht ergänzen und den Vergleich ansehen, bei der zweiten Ausschreibung die Beispiel-Angebote einzeln laden. Die Dokumente entstehen mit `python sampledata/generate.py` aus den Faktendateien `sampledata/tender_*.json`.

## Mit lokalem Modell lesen

Voraussetzung: [Ollama](https://ollama.com) läuft auf demselben Rechner und das Modell ist geladen (`ollama pull llama3.1`). In der `.env`:

```text
QP_EXTRACTION_MODE=ollama
QP_OLLAMA_MODEL=llama3.1:latest
```

Neu hinzugefügte Angebote liest dann nur das Modell. Die beim Start geladenen Beispieldaten kommen immer aus den Regeln. Antwortet das Modell nicht, wird kein Angebot angelegt. Als Adresse sind nur lokale Rechner erlaubt, es gibt keinen Cloud-Zugriff. Unter Linux muss Ollama zusätzlich für den Container erreichbar sein (`OLLAMA_HOST`).

In der Ansicht "Prüfen" zeigt "Gespeicherter Ollama-Lauf" bei den Beispieldokumenten, was llama3.1 dort tatsächlich gelesen hat (aufgezeichnet, nicht live, ohne Wirkung auf die Werte).

## Evaluation

Gemessen wird je Feld des Gold-Standards nach der Belegprüfung. "Richtig" heißt: der Wert stimmt, ob automatisch belegt oder zur Prüfung vorgelegt. "Falsch übernommen" heißt: ein falscher, erfundener oder eigentlich unbestimmbarer Wert wurde als belegt übernommen. Das ist der gefährliche Fall.

| Satz | Leser | Richtig | davon ohne Prüfung belegt | Falsch übernommen (von allen übernommenen) | Median je Dokument |
|---|---|---|---|---|---|
| Entwicklung: 10 Dokumente, 159 Felder | Regeln | 159 (100 %) | 159 | 0 von 159 | unter 0,01 s |
| Entwicklung | qwen2.5:7b | 152 (95,6 %) | 148 | 2 von 150 | 6,4 s |
| Entwicklung | llama3.1:latest | 157 (98,7 %) | 157 | 1 von 158 | 5,8 s |
| **Prüfsatz: 6 Dokumente, 116 Felder** | Regeln | 18 (15,5 %) | 18 | 6 von 24 | unter 0,01 s |
| **Prüfsatz** | llama3.1:latest | 85 (73,3 %) | 61 | 6 von 67 | 6,8 s |

- **Die Werte des Entwicklungssatzes sind kein Qualitätsmaß.** Die Regeln sind für genau diese Layouts geschrieben, und am selben Satz wurde das Modell gewählt und das Antwortformat korrigiert.
- Auf fremden Layouts finden die Regeln wenig, und von dem, was sie als belegt übernehmen, war jeder vierte Wert falsch. Beim Modell war es etwa jeder elfte. **Die Belegprüfung ersetzt die Prüfung durch den Menschen nicht.**
- Kriterium der Modellwahl: am wenigsten falsch übernommen, dann am meisten richtig belegt, dann Dauer.
- Bekannter Fehler auf dem Entwicklungssatz: Nennt ein Angebot zwei verschiedene Lieferzeiten, meldet das Modell nur eine, und sie gilt als belegt. Die Regeln erkennen diesen Widerspruch.

**Umgebung:** Intel i7-12700, 32 GB RAM, RTX 3060 Ti (8 GB), Modell vollständig auf der Grafikkarte, Ollama 0.40.5, Temperatur 0, fester Startwert. llama3.1:latest (Digest `46e0c10c039e`), qwen2.5:7b (Digest `845dbda0ea48`). Ein Durchlauf je Kombination am 03.12.2026; die Dauer gilt ohne das erste Laden des Modells.

**Nachrechnen** (im Projektordner, mit der Umgebung des Backends). Die Ergebnisse liegen in [eval/results](eval/results):

```powershell
backend\.venv\Scripts\python eval\run_eval.py --set dev --reader ollama --model llama3.1:latest
```

```powershell
backend\.venv\Scripts\python eval\run_eval.py --set dev --reader offline
```

Die Prüfsatz-Läufe nutzen `--set holdout --final` und überschreiben keine vorhandene Ergebnisdatei.

**Wie unberührt war der Prüfsatz?**

- Ein separater KI-Agent hat ihn nur nach einer Formatbeschreibung erzeugt. Regeln, Prompt, Belegprüfung und Modellwahl wurden nie an ihm abgestimmt.
- Der erste Messlauf war ungültig: Mein Messskript las die Positionsnummern dort als Text, sodass kein Positionswert zugeordnet werden konnte. Korrigiert wurde nur das Laden im Messskript, danach wurde ein zweites Mal gemessen. Die ungültigen Ergebnisse liegen als `invalid_holdout_*` bei.
- Beim Entwickeln wurde ein Dateiname daraus in einer Git-Meldung sichtbar. Beim zweiten Messlauf hat außerdem eine Stilprüfung einige Zeilen des Erzeugungsskripts ausgegeben (Artikelnamen, ein Lieferant mit Konditionen). Der Code stand da bereits fest und wurde danach nicht geändert.
- Für künftige Verbesserungen ist deshalb ein neuer Prüfsatz nötig.
- Alle Daten sind erfunden und klein. Die Zahlen sagen nichts Belastbares über echte Angebote.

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
| `frontend` | `npm run lint`, `npm test`, `npm run build`, danach `npm run test:e2e` |

Die Browsertests prüfen den Kernablauf und die Handybreite gegen das gebaute Frontend mit einer Wegwerf-Datenbank. Sie nutzen einen installierten Browser (unter Windows Edge, sonst Chrome).

Nach Änderungen an der API: `python scripts/export_openapi.py` (Backend), dann `npm run generate:api` (Frontend).

## Bekannte Grenzen

- Die Offline-Regeln sind für die Layouts der erfundenen Beispieldokumente geschrieben. Auf fremden Layouts finden sie wenig (siehe Evaluation).
- Das lokale Modell lässt Werte aus und übernimmt vereinzelt falsche als belegt. Während es liest, wartet die Anfrage; eine Warteschlange gibt es nicht.
- Die Belegprüfung zeigt, dass ein Wert an der Fundstelle steht, nicht, dass er richtig gemeint ist.
- Die Erkennung verdächtiger Inhalte ist eine Warnung mit wenigen Mustern, kein Schutzfilter.
- Eingescannte PDFs ohne Textebene werden nicht gelesen (kein OCR). Je Lieferant gibt es ein Angebot.
- Fehlt in einem Angebot eine ganze Staffel, lässt sie sich nicht von Hand anlegen.
- Eigene Ausschreibungen lassen sich anlegen, aber danach weder ändern (außer Bewertung) noch löschen. In der öffentlichen Demo ist das Anlegen abgeschaltet.
- Preise sind Nettopreise ohne Zölle. Wechselkurse sind je Ausschreibung fest hinterlegt.
- Das Protokoll erfasst Änderungen an Ausschreibungen, Angeboten, Werten und Entscheidungen, aber keine Anmeldungen und keine Benutzerverwaltung. Wer Zugriff auf die Datenbankdatei hat, kann die Schutz-Trigger entfernen.
- Je Ausschreibung gibt es eine Entscheidung. Eine freigegebene Entscheidung ist endgültig; eine Vergabe auf mehrere Lieferanten gibt es nicht.
- Wer einmal mitgewirkt hat, bleibt für diese Ausschreibung von der Freigabe ausgeschlossen. Ohne zweite Person mit Freigaberolle kann nicht freigegeben werden.
- E-Mail-Entwürfe werden nicht gespeichert. Die Verhandlungsargumente vergleichen Stückpreise nur zwischen Angeboten derselben Währung.
- Die PDF-Vorlage nutzt eine Standardschrift für westeuropäische Zeichen; andere Schriftzeichen erscheinen nicht richtig.
- Der Demo-Reset (`QP_DEMO_RESET_HOURS`, nur im Demo-Modus) ersetzt die ganze Datenbank samt Protokoll und meldet alle ab. Ohne diese Einstellung bleiben Änderungen bestehen.
- Hochgeladene Dateien liegen in der Datenbank.
- Gewöhnliche Anfragen sind auf 128 KB begrenzt, Uploads auf 5 MB. Gegen viele gleichzeitige Anfragen schützt die Anwendung nicht.
- Das Login-Rate-Limit liegt im Arbeitsspeicher: Es gilt für eine Instanz und beginnt nach einem Neustart neu. Verteilte Versuche gegen ein Konto aus vielen Adressen bremst es nicht. Hinter einem vorgeschalteten Server wie bei Render sieht es für alle dieselbe Adresse; in der Demo gibt es keine nutzbaren Passwörter.
- Das Sitzungs-Cookie ist als `Secure` markiert. Der Zugriff funktioniert über `localhost` oder HTTPS, nicht über eine IP-Adresse im Netz ohne HTTPS.

## Aufbau

Ein Container: FastAPI liefert API und gebautes Frontend, gespeichert wird in SQLite. Gerechnet wird in einer Domäne ohne Datenbank und HTTP; das Modell schlägt nur Werte vor. Diagramme, Sicherheit und Entscheidungen mit ihrem Preis stehen in der [Architektur](docs/architektur.md).

## Dokumentation

[Anforderungen](docs/anforderungen.md) · [Architektur](docs/architektur.md) · [Datenmodell](docs/datenmodell.md) · [Klickentwurf](docs/klickentwurf/index.html)

## Lizenz

[MIT](LICENSE)
