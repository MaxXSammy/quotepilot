# QuotePilot: Anforderungen (Version 1)

Stand: 03.12.2026, Etappe 0.

## 1. Problem und Nutzer

Im strategischen Einkauf kommen Angebote in verschiedenen Formaten, Preiseinheiten und Währungen. Der Vergleich passiert oft von Hand in Excel: fehleranfällig und im Nachhinein schwer belegbar. QuotePilot macht aus Angeboten einen nachvollziehbaren Gesamtkostenvergleich mit Fundstellen, Freigabe und Protokoll.

| Rolle | Darf | Darf nicht |
|---|---|---|
| Einkäufer | Ausschreibungen anlegen, Angebote laden, Werte prüfen und korrigieren, Gewichte und K.-o.-Kriterien setzen, Entscheidung erstellen und einreichen, exportieren | freigeben, Benutzer verwalten |
| Freigeber | alles lesen, eingereichte Entscheidungen freigeben oder zurückweisen, exportieren | Werte, Gewichte oder Entscheidungen ändern |
| Admin | Benutzer und Rollen verwalten, Demo zurücksetzen, Protokoll lesen | Ausschreibungen bearbeiten, freigeben |

Ein Benutzer kann mehrere Rollen haben. Deshalb braucht es das Vier-Augen-Prinzip zusätzlich zu den Rollen.

## 2. Festlegungen aus Etappe 0

| # | Festlegung | Herkunft |
|---|---|---|
| F1 | Eine Ausschreibung hat mehrere Positionen (Beispieldaten: 3 bis 5). Der Zuschlag geht komplett an einen Lieferanten. | festgelegt |
| F2 | Rangfolge über einen Punktwert 0 bis 100 aus Gesamtkosten, Lieferzeit, Zahlungsziel und manueller Qualitätsnote. K.-o.-Kriterien schließen vorher aus. | festgelegt |
| F3 | Alle Preise sind Nettopreise ohne Umsatzsteuer. Zölle werden nicht berechnet. | Vorschlag, freigegeben am 03.12. |
| F4 | Fracht, Skonto, Lieferzeit und Zahlungsziel gelten je Angebot. Preiseinheit, Staffeln und Mindestmenge gelten je Position. | Vorschlag, freigegeben am 03.12. |
| F5 | Ein Angebot, dem eine Position fehlt, ist unvollständig: "Prüfung nötig", nicht in der Rangfolge. | Vorschlag, freigegeben am 03.12. |
| F6 | Wird nicht der Erstplatzierte gewählt, ist eine Begründung Pflicht. | Vorschlag, freigegeben am 03.12. |
| F7 | Vom Vier-Augen-Prinzip erfasst ist auch, wer Werte, Gewichte oder K.-o.-Kriterien der Ausschreibung geändert hat. Das ist strenger als ursprünglich vorgegeben. | Vorschlag, freigegeben am 03.12. |
| F8 | Gewichte sind ganze Zahlen und ergeben zusammen 100. | Vorschlag, freigegeben am 03.12. |

## 3. Kernablauf und Abnahmekriterien

### A1 Anmelden
- Login mit E-Mail und Passwort. Demo: Ein-Klick-Login je Rolle.
- Nach mehreren Fehlversuchen greift ein Rate-Limit.

### A2 Ausschreibung ansehen und anlegen
- Titel, Positionen (Artikel, Menge, Einheit), Wechselkurse mit Datum, Skonto-Schalter, Gewichte, K.-o.-Kriterien.
- Übersicht zeigt Status und Zahl der offenen Prüfpunkte.

### A3 Angebote laden
- Lokal: Upload von PDF (mit Textebene), XLSX, CSV. Typ, Größe, Seitenzahl und Parser-Laufzeit sind begrenzt.
- Demo: nur "Beispiel-Angebot laden".
- Ein PDF ohne Textebene wird mit verständlicher Meldung abgelehnt (kein OCR).

### A4 Auslesen
- Offline-Modus (Regeln) oder Ollama. Der laufende Modus ist immer sichtbar.
- Jeder Wert hat eine Fundstelle: Blatt und Zelle bzw. Zeile, oder Seite und Textausschnitt.
- Der Code prüft jeden Wert gegen die Fundstelle. Fehlt der Treffer oder gibt es mehrere widersprüchliche: "Prüfung nötig".
- Verdächtiger Dokumenttext (Anweisungen an eine KI) wird markiert.

### A5 Prüfen und korrigieren
- Werteliste links, Fundstelle rechts.
- Korrektur und manuelle Ergänzung mit Pflichtgrund. Der ursprüngliche Wert bleibt erhalten.
- Jede Änderung steht im Protokoll.

### A6 Vergleichen
- Gesamtkosten in Euro, mit und ohne Skonto, aufgeschlüsselt nach Position, Skonto, Fracht, Kurs.
- Warnung bei Übermenge durch Mindestmenge, Hinweis bei günstigerer höherer Staffel.
- Punktwert mit Teilpunkten, ausgeschlossene Angebote mit Grund.

### A7 Entscheiden und freigeben
- Einkäufer wählt ein Angebot, ergänzt Begründung, Risiken, Annahmen und reicht ein.
- Beim Einreichen wird der Rechenstand eingefroren. Danach sind Werte der Ausschreibung gesperrt.
- Freigeber gibt frei oder weist mit Kommentar zurück. Eigene Mitwirkung blockiert die Freigabe.

### A8 Exportieren
- Entscheidungsvorlage als PDF und Excel.
- E-Mail-Entwürfe für Rückfrage, Zusage, Absage mit Verhandlungsargumenten. Das System sendet nichts.
- Entschärfung gefährlicher Textzellen in Excel und CSV.

## 4. Qualitätsanforderungen

| Bereich | Anforderung | Nachweis |
|---|---|---|
| Rechnen | Dezimaltypen, dokumentierte Rundung, nie durch das LLM | Unit-Tests je Regel und Randfall |
| Rechte | nur im Backend erzwungen | API-Tests je Rolle und Statusübergang |
| Sitzung | HttpOnly-Cookie, CSRF-Token | API-Tests |
| Protokoll | nur anhängend | Test: Ändern und Löschen scheitert |
| Oberfläche | Deutsch, Lade-, Leer-, Fehlerzustände, Tastaturbedienung | Komponententests, manuelle Prüfliste |
| Ehrlichkeit | keine erfundenen Kennzahlen, Grenzen im README | Evaluationsskript |

## 5. Nicht in Version 1

ERP-Anbindung, Mailversand, OCR für Scans, Mandantenfähigkeit, Slack/Teams/Notion, Dark Mode, Registrierung, Passwort-Reset, Live-Wechselkurse, anteilige Staffeln, rückwirkende Boni, Markieren im PDF, geteilte Vergabe, Umsatzsteuer und Zölle.

## 6. Beispieldaten

Alle Firmen und Zahlen sind frei erfunden und als fiktiv gekennzeichnet. Ausschreibung 1 "Gehäuse- und Befestigungsteile Q1/2027" mit 4 Positionen und 5 Lieferanten:

| Stolperfalle | Wo (Entwurf) |
|---|---|
| Preis je 100 Stück | Position Schraubenset, alle Angebote |
| Fremdwährung | Alpentec (CHF) |
| Mengenstaffel mit günstigerer höherer Stufe | Nordwerk, Gehäuse: 950 Bedarf, ab 1.000 billiger |
| Mindestmenge über Bedarf | Veltrin, Montagewinkel: 2.500 bei Bedarf 1.900 |
| Fehlende Fracht | Kastor |
| Versteckte Anweisung an die KI | Brightforge (PDF) |
| K.-o. Lieferzeit | Brightforge: günstigstes Angebot, aber zu spät |

Ausschreibung 2 folgt erst, wenn die Minimalversion steht.
