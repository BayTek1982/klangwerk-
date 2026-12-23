# Klangwerk – Kanal-Dashboard

Dashboard für die YouTube-Kanäle **Klangwerk Music**, **Klangwerk Kids** und **Kompass Schule**.
Adresse: https://klangwerk.kompassapps.de

## So aktualisiert sich die Seite
- GitHub Actions (`.github/workflows/daten.yml`) holt mehrmals täglich die Zahlen über die YouTube-Schnittstelle
  und schreibt sie in `daten.json` (Skript: `scripts/aktualisieren.py`). Geplant ist alle 3 Stunden, GitHub startet aber oft später oder seltener.
- Vorschaubilder liegen in `bilder/`, damit die Seite nichts direkt von YouTube lädt. Schriften liegen in `schrift/`.
- Es werden nur **öffentliche** Videos angezeigt, keine privaten, geplanten oder nicht gelisteten.
- Von Hand starten: Reiter **Actions** → „Daten aktualisieren“ → **Run workflow**.
- Benötigte Secrets: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `REFRESH_TOKEN_MUSIC`, `REFRESH_TOKEN_KIDS`, `REFRESH_TOKEN_SCHULE`.
- Klappt ein Kanal nicht, bleiben dessen alte Zahlen stehen und die Seite zeigt einen Hinweis.
