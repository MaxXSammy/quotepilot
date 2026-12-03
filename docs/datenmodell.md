# QuotePilot: Datenmodell, Rechenregeln, Statusübergänge

Stand: 03.12.2026, Etappe 0.

## 1. Entitäten

```mermaid
erDiagram
  USER ||--o{ USER_ROLE : hat
  USER ||--o{ SESSION : hat
  TENDER ||--|{ POSITION : enthaelt
  TENDER ||--o{ FX_RATE : legt_fest
  TENDER ||--o{ QUOTE : sammelt
  SUPPLIER ||--o{ QUOTE : gibt_ab
  QUOTE ||--o{ DOCUMENT : belegt_durch
  QUOTE ||--o{ FIELD_VALUE : besteht_aus
  POSITION ||--o{ FIELD_VALUE : betrifft
  DOCUMENT ||--o{ FIELD_VALUE : Fundstelle
  DOCUMENT ||--o{ EXTRACTION_RUN : ausgelesen_in
  TENDER ||--o{ CONTRIBUTOR : hat_Mitwirkende
  TENDER ||--o{ DECISION : erhaelt
  QUOTE ||--o{ DECISION : gewaehlt_in
  USER ||--o{ AUDIT_LOG : verursacht
```

| Tabelle | Wichtige Felder |
|---|---|
| `user` | email, display_name, password_hash (Argon2), active |
| `user_role` | user_id, role (`buyer`, `approver`, `admin`) |
| `session` | user_id, token_hash, csrf_token, expires_at |
| `tender` | title, skonto_enabled, weights (4 Zahlen, Summe 100), ko_max_lead_days, ko_min_quality, ko_require_iso9001, version |
| `position` | tender_id, number, article, quantity, unit |
| `fx_rate` | tender_id, currency, rate (1 EUR = rate Fremdwährung), rate_date |
| `supplier` | name, fictitious (immer wahr in Beispieldaten) |
| `quote` | tender_id, supplier_id, quality_rating (1 bis 5, manuell), received_on |
| `document` | quote_id, filename, kind (`pdf`, `xlsx`, `csv`), sha256, size, flags (verdächtiger Inhalt) |
| `extraction_run` | document_id, mode (`offline`, `ollama`), model, hardware (derzeit nur in den Evaluationsdateien gefüllt), duration_ms, raw_result |
| `field_value` | siehe unten |
| `contributor` | tender_id, user_id (wer Werte, Gewichte, K.-o. oder Entscheidung bearbeitet hat) |
| `decision` | tender_id, quote_id, justification, risks, assumptions, status, snapshot (JSON), version |
| `audit_log` | at, user_id, tender_id, action, entity, entity_id, subject, before (JSON), after (JSON); nur anhängend |

## 2. `field_value`: ein Wert mit Beleg

Alle Angebotswerte liegen in **einer** Tabelle. So haben Beispieldaten, Offline-Regeln, Ollama und manuelle Eingaben denselben Weg, und jede Korrektur sieht gleich aus.

| Feld | Bedeutung |
|---|---|
| `quote_id` | Angebot |
| `position_id` | leer bei Angebotsfeldern (Fracht, Skonto) |
| `tier_no` | nur bei Staffeln |
| `key` | siehe Liste |
| `value` | normalisierter Wert als Text, per Pydantic typisiert |
| `raw_text` | Zitat aus dem Dokument |
| `origin` | `sample`, `offline`, `ollama`, `manual` |
| `status` | `verified` (belegt), `needs_review` (Prüfung nötig), `corrected`, `manual` |
| `review_reason` | `missing`, `ambiguous`, `conflict`, `not_found_in_source` |
| `document_id`, `locator` | `{sheet, cell}` oder `{row, column}` oder `{page, snippet}` |
| `candidates` | alle Treffer, wenn mehrdeutig |
| `original_value`, `correction_reason` | bleiben nach Korrektur erhalten |

Feldschlüssel je Angebot: `currency`, `freight_term` (`free_house`, `amount`), `freight_amount`, `skonto_percent`, `skonto_days`, `payment_days`, `lead_time_days`, `iso9001`.
Feldschlüssel je Position: `price`, `price_unit` (1, 100, 1000), `moq`, je Staffel `tier_min_qty` und `tier_price`.

## 3. Geld und Rundung

- Python `Decimal`, nie `float`. In SQLite als Text gespeichert (eigener SQLAlchemy-Typ), weil SQLite keinen Dezimaltyp hat. In der API als Zeichenkette.
- Einzelpreise bis 4 Nachkommastellen.
- Rundung kaufmännisch (`ROUND_HALF_UP`) auf 2 Stellen an genau drei Stellen: **Positionssumme**, **Skontobetrag**, **Endbetrag nach Umrechnung**.
- Euro-Werte je Position sind nur Anzeige. Ihre Summe kann um Cents vom Endbetrag abweichen.

## 4. Rechenregeln

Für jede Position:
1. `Bestellmenge = max(Bedarf, Mindestmenge)`. `Übermenge = Bestellmenge - Bedarf` mit Warnung, wenn größer 0.
2. Staffelpreis: höchste Stufe mit `ab-Menge <= Bestellmenge`. Er gilt für alle Stück.
3. `Positionssumme = runde(Bestellmenge x Preis / Preiseinheit)`.
4. Hinweis: Für jede höhere Stufe `runde(ab-Menge x Stufenpreis / Preiseinheit)`. Ist das kleiner als die Positionssumme, wird der Vorteil angezeigt. Die Menge bleibt unverändert.

Für das Angebot:
5. `Warenwert = Summe der Positionssummen`
6. `Skonto = runde(Warenwert x Satz)`, nur wenn in der Ausschreibung eingeschaltet. Beide Endbeträge werden berechnet.
7. `Summe = Warenwert - Skonto + Fracht`
8. `Gesamtkosten EUR = runde(Summe / Kurs)`, Kurs = Einheiten Fremdwährung je 1 EUR.

"Prüfung nötig" und deshalb keine Gesamtkosten, wenn: eine Position ohne Preis, Preiseinheit unklar, Bestellmenge unter der kleinsten Staffelstufe, Fracht weder Betrag noch "frei Haus", "frei Haus" zusammen mit einem Frachtbetrag, Währung ohne Kurs, ein verwendeter Wert im Status `needs_review`.
Ein Angebot ohne Skonto-Angabe rechnet mit 0 % (das ist die vorsichtige Richtung). Ein mehrdeutiger Skonto-Wert ist "Prüfung nötig".

### Randfälle für die Unit-Tests
Mindestmenge gleich Bedarf; Mindestmenge hebt in höhere Staffel; Bedarf genau auf Staffelgrenze; mehrere günstigere höhere Stufen; Preis je 100 mit krummer Menge; Skonto-Rundung auf halben Cent; Fracht 0 mit "frei Haus"; Fracht fehlt; Fremdwährung mit Fracht; Kurs 0 oder negativ wird abgelehnt; Menge 0 wird abgelehnt.

## 5. Punktwert

Reihenfolge: unvollständige Angebote aussortieren, K.-o. anwenden, dann Teilpunkte **nur über die verbleibenden** Angebote.

| Kriterium | Teilpunkte (0 bis 100) |
|---|---|
| Gesamtkosten | `bester (kleinster) Wert / eigener Wert x 100` |
| Lieferzeit (Tage, mind. 1) | `kürzeste / eigene x 100` |
| Zahlungsziel (Tage) | `eigenes / längstes x 100`; haben alle 0, erhalten alle 100 |
| Qualität (Note 1 bis 5) | `Note / 5 x 100` |

`Punktwert = Summe(Teilpunkte x Gewicht) / 100`, gerundet auf 2 Stellen erst am Ende. Gleichstand: niedrigere Gesamtkosten gewinnen. Fehlt eine Qualitätsnote bei Gewicht > 0: "Prüfung nötig".

K.-o.-Kriterien: maximale Lieferzeit, Mindest-Qualitätsnote, ISO 9001 verlangt.

**Bekannte Eigenschaft:** Verhältnis-Punkte stauchen kleine Preisunterschiede (5 % teurer = knapp 5 Punkte weniger) und spreizen Lieferzeiten stark (doppelt so lang = 50 Punkte weniger). Deshalb zeigt der Vergleich immer auch den Euro-Abstand, und eine Abweichung vom Günstigsten ist sichtbar.

## 6. Status einer Entscheidung

```mermaid
stateDiagram-v2
  [*] --> draft: Einkäufer erstellt
  draft --> submitted: einreichen (Rechenstand wird eingefroren)
  submitted --> approved: Freigeber, nicht mitgewirkt
  submitted --> rejected: Freigeber, Kommentar Pflicht
  submitted --> draft: Einkäufer zieht zurück
  rejected --> draft: Einkäufer überarbeitet
  approved --> [*]
```

- Je Ausschreibung höchstens eine Entscheidung. Eine zurückgewiesene wird überarbeitet, eine freigegebene ist endgültig.
- Der Verlauf einer Entscheidung kommt aus dem Audit-Log, eine zweite Verlaufstabelle gibt es nicht. E-Mail-Entwürfe werden bei Bedarf aus Vorlagen erzeugt und nicht gespeichert.
- Im Status `submitted` und `approved` sind Angebote, Werte, Gewichte und K.-o.-Kriterien gesperrt.
- `version` an Ausschreibung und Entscheidung verhindert, dass zwei Personen sich unbemerkt überschreiben.
- Der Status der Ausschreibung (in Bearbeitung, zur Freigabe, abgeschlossen) wird daraus abgeleitet, nicht doppelt gespeichert.
