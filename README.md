# QuotePilot

Angebotsvergleich im strategischen Einkauf. **In Entwicklung:** Bisher stehen Anmeldung mit Rollen sowie Gesamtkostenvergleich und Excel-Export für eine Beispiel-Ausschreibung mit erfundenen Daten (Etappe 2). Das Einlesen von Dokumenten, die Freigabe und die KI-Anbindung fehlen noch.

*English: work in progress. A tool for comparing supplier quotes (React, FastAPI, local Ollama only). So far: login with roles, total cost comparison and Excel export for one invented sample tender.*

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

- Es gibt nur die Beispiel-Ausschreibung. Eigene Ausschreibungen anlegen, Dokumente einlesen und Werte korrigieren geht noch nicht.
- Preise sind Nettopreise ohne Zölle. Wechselkurse sind je Ausschreibung fest hinterlegt.
- Änderungen an Gewichten, K.-o.-Kriterien und Skonto werden noch nicht protokolliert (Audit-Log folgt).
- In der Demo bleiben geänderte Einstellungen bestehen, bis die Datenbank neu angelegt wird. Einen automatischen Reset gibt es noch nicht.
- Das Login-Rate-Limit liegt im Arbeitsspeicher: Es gilt für eine Instanz und beginnt nach einem Neustart neu. Verteilte Versuche gegen ein Konto aus vielen Adressen bremst es nicht.
- Das Sitzungs-Cookie ist als `Secure` markiert. Der Zugriff funktioniert über `localhost` oder HTTPS, nicht über eine IP-Adresse im Netz ohne HTTPS.

## Dokumentation

[Anforderungen](docs/anforderungen.md) · [Architektur](docs/architektur.md) · [Datenmodell](docs/datenmodell.md) · [Klickentwurf](docs/klickentwurf/index.html)

## Lizenz

[MIT](LICENSE)
