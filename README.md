# QuotePilot

Angebotsvergleich im strategischen Einkauf. **In Entwicklung:** Bisher stehen Gerüst, Anmeldung und Rollen (Etappe 1). Das vollständige README folgt mit der Online-Demo.

*English: work in progress. A tool for comparing supplier quotes (React, FastAPI, local Ollama only). So far: scaffold, login and roles.*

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

- Das Login-Rate-Limit liegt im Arbeitsspeicher: Es gilt für eine Instanz und beginnt nach einem Neustart neu. Verteilte Versuche gegen ein Konto aus vielen Adressen bremst es nicht.
- Das Sitzungs-Cookie ist als `Secure` markiert. Der Zugriff funktioniert über `localhost` oder HTTPS, nicht über eine IP-Adresse im Netz ohne HTTPS.

## Dokumentation

[Anforderungen](docs/anforderungen.md) · [Architektur](docs/architektur.md) · [Datenmodell](docs/datenmodell.md) · [Klickentwurf](docs/klickentwurf/index.html)

## Lizenz

[MIT](LICENSE)
