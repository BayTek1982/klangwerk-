#!/usr/bin/env python3
"""Holt die Zahlen aller drei YouTube-Kanäle und schreibt daten.json neu.

Läuft mehrmals täglich über GitHub Actions (.github/workflows/daten.yml).
Benötigte Geheimnisse (GitHub → Settings → Secrets → Actions):
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET,
  REFRESH_TOKEN_MUSIC (Konto mit Klangwerk Music),
  REFRESH_TOKEN_KIDS  (Konto mit Klangwerk Kids),
  REFRESH_TOKEN_SCHULE (Konto mit Kompass Schule)
Fehlt ein Token oder schlägt ein Kanal fehl, bleiben dessen alte Zahlen stehen
und die Webseite zeigt dort einen Hinweis.
Nur Python-Standardbibliothek, keine Zusatzpakete nötig.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATEI = os.path.join(ORDNER, "daten.json")
BILDER = os.path.join(ORDNER, "bilder")
BERLIN = ZoneInfo("Europe/Berlin")

KANAELE = {
    "music": "REFRESH_TOKEN_MUSIC",
    "kids": "REFRESH_TOKEN_KIDS",
    "schule": "REFRESH_TOKEN_SCHULE",
}
ZEITRAEUME = {"7": 7, "28": 28, "90": 90}
# Davor veröffentlichte Videos auf Klangwerk Kids zählen als „Alte Videos“
KIDS_NEU_AB = "2026-10-01"
ANFANG = "2005-01-01"

QUELLEN_NAMEN = {
    "SHORTS": "Shorts-Feed",
    "RELATED_VIDEO": "Videovorschläge",
    "SUBSCRIBER": "Startseite & Abos",
    "YT_SEARCH": "YouTube-Suche",
    "YT_CHANNEL": "Kanalseite",
    "PLAYLIST": "Playlists",
    "YT_PLAYLIST_PAGE": "Playlists",
    "EXT_URL": "Extern",
    "NO_LINK_OTHER": "Direkt/unbekannt",
    "NOTIFICATION": "Benachrichtigungen",
    "END_SCREEN": "Abspanne",
    "YT_OTHER_PAGE": "Andere YouTube-Seiten",
    "HASHTAGS": "Hashtags",
}


def http(url, data=None, token=None):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} bei {url.split('?')[0]}: {e.read().decode()[:400]}") from None


def sauber(wert):
    # Leerzeichen, Zeilenumbrüche und Anführungszeichen vom Kopieren entfernen
    return (wert or "").strip().strip('"').strip("'").strip()


def zugangs_token(refresh_token):
    rt = sauber(refresh_token)
    if rt.startswith("ya29."):
        raise RuntimeError("Das ist ein Access token (beginnt mit ya29.), kein Refresh token (beginnt mit 1//).")
    try:
        antwort = http("https://oauth2.googleapis.com/token", data={
            "client_id": sauber(os.environ["GOOGLE_CLIENT_ID"]),
            "client_secret": sauber(os.environ["GOOGLE_CLIENT_SECRET"]),
            "refresh_token": rt,
            "grant_type": "refresh_token",
        })
    except RuntimeError as ex:
        if "invalid_grant" in str(ex):
            raise RuntimeError("Google lehnt den Refresh token ab (invalid_grant). Meist wurde im OAuth Playground "
                               "vor dem Klick auf 'Authorize APIs' der Haken 'Use your own OAuth credentials' nicht gesetzt, "
                               "oder es wurde der Access token statt des Refresh tokens kopiert.") from None
        if "invalid_client" in str(ex):
            raise RuntimeError("Google lehnt Client-ID oder Clientschlüssel ab (invalid_client) – bitte die beiden "
                               "Einträge GOOGLE_CLIENT_ID und GOOGLE_CLIENT_SECRET prüfen.") from None
        raise
    return antwort["access_token"]


def bericht(token, start, ende, metrics, dimensions=None, sort=None, max_results=None, start_index=None):
    q = {"ids": "channel==MINE", "startDate": start, "endDate": ende, "metrics": metrics}
    if dimensions:
        q["dimensions"] = dimensions
    if sort:
        q["sort"] = sort
    if max_results:
        q["maxResults"] = max_results
    if start_index:
        q["startIndex"] = start_index
    antwort = http("https://youtubeanalytics.googleapis.com/v2/reports?" + urllib.parse.urlencode(q), token=token)
    namen = [h["name"] for h in antwort.get("columnHeaders", [])]
    return [dict(zip(namen, zeile)) for zeile in antwort.get("rows", []) or []]


def dauer_sekunden(iso):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def laenge_text(sek):
    h, rest = divmod(sek, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def kurz_titel(titel):
    # Emojis und doppelte Leerzeichen entfernen, damit die Tabelle ruhig bleibt
    t = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️]", "", titel)
    t = t.replace(" | Klangwerk Kids", "").replace("| Klangwerk Kids", "")
    return re.sub(r"\s{2,}", " ", t).strip(" |")


METRIKEN = "views,estimatedMinutesWatched,subscribersGained,subscribersLost,averageViewPercentage"


def werte(r):
    """Eine Zeile aus YouTube Analytics in unsere Kennzahlen umrechnen."""
    pct = r.get("averageViewPercentage")
    return {
        "aufrufe": int(r.get("views", 0)),
        "stunden": round(r.get("estimatedMinutesWatched", 0) / 60, 1),
        "abos": int(r.get("subscribersGained", 0) - r.get("subscribersLost", 0)),
        "pct": round(pct, 1) if pct is not None and r.get("views") else None,
    }


def summe(token, von, bis):
    return werte((bericht(token, von, bis, METRIKEN) or [{}])[0])


def playlist_ids(token, playlist):
    ids, seite = [], None
    while True:
        q = {"part": "contentDetails", "maxResults": 50, "playlistId": playlist}
        if seite:
            q["pageToken"] = seite
        antwort = http("https://www.googleapis.com/youtube/v3/playlistItems?" + urllib.parse.urlencode(q), token=token)
        ids += [i["contentDetails"]["videoId"] for i in antwort.get("items", [])]
        seite = antwort.get("nextPageToken")
        if not seite:
            return list(dict.fromkeys(ids))


def video_zahlen(token, von, bis):
    """Zahlen aller Videos im Zeitraum: {video-id: [aufrufe, stunden, pct, abos]}"""
    ergebnis, start = {}, 1
    while True:
        zeilen = bericht(token, von, bis, METRIKEN, "video", "-views", 200, start)
        for z in zeilen:
            w = werte(z)
            ergebnis[z["video"]] = [w["aufrufe"], w["stunden"], w["pct"], w["abos"]]
        if len(zeilen) < 200 or start > 2000:
            return ergebnis
        start += 200


def zugriffsquellen(token, von, bis):
    summen = {}
    for r in bericht(token, von, bis, "views", "insightTrafficSourceType", "-views"):
        name = QUELLEN_NAMEN.get(r["insightTrafficSourceType"], "Sonstiges")
        summen[name] = summen.get(name, 0) + int(r["views"])
    # nach Größe, „Sonstiges“ immer ans Ende
    return [[n, v] for n, v in sorted(summen.items(), key=lambda x: (x[0] == "Sonstiges", -x[1])) if v > 0]


LIED = re.compile(r"\b(?!mitglied)\w*lied(?:er|ern|chen)?\b|\bsongs?\b|\bşarkı", re.I)
BOERSE = re.compile(r"\b(dax|s&p|nasdaq|dow|smh|aktien?|bitcoin|ethereum|zins\w*|fed|ezb|us-zinsen|öl\w*|brent|gold\w*|börse\w*|etf|"
                    r"nvidia|tesla|google|anthropic|gm|apple|amd|intel|micron|oracle|boeing|hexensabbat|\w*rall?ye?|\w*rally)\b|[+−-]\s?\d+(,\d+)?\s?%", re.I)


def kategorie(kanal, titel, beschreibung, datum):
    if kanal == "kids":
        if datum < KIDS_NEU_AB:
            return "Alte Videos"
        if "minecraft" in titel.lower():
            return "Minecraft-Tipp"
        if LIED.search(titel) or LIED.search(beschreibung):
            return "Kinderlied"
        return "Wissen & Geschichten"
    if kanal == "schule":
        if "|" in titel:
            return re.sub(r"\s*#\w+", "", titel.split("|")[-1]).strip() or "Lern-Short"
        if re.search(r"erklärt", titel, re.I):
            return "Chart-Schule"
        return "Märkte heute" if BOERSE.search(titel) else "Lern-Short"
    return None


def bild_holen(vid, datum, heute):
    """Vorschaubild einmal im Projekt ablegen – so lädt die Webseite nichts direkt von YouTube."""
    ziel = os.path.join(BILDER, vid + ".jpg")
    frisch = datum >= (heute - dt.timedelta(days=2)).isoformat()  # Bild wird anfangs oft noch getauscht
    if os.path.exists(ziel) and not frisch:
        return True
    try:
        with urllib.request.urlopen(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg", timeout=20) as r:
            inhalt = r.read()
        os.makedirs(BILDER, exist_ok=True)
        with open(ziel, "wb") as f:
            f.write(inhalt)
    except Exception:  # ohne Bild geht es auch
        return os.path.exists(ziel)
    return True


def kanal_holen(kanal, heute):
    token = zugangs_token(os.environ[KANAELE[kanal]])

    # Kanal und öffentliche Videos (fast ohne Verzögerung)
    items = http("https://www.googleapis.com/youtube/v3/channels?part=statistics,contentDetails&mine=true", token=token).get("items") or []
    if not items:
        raise RuntimeError("Zu diesem Token gehört kein YouTube-Kanal.")
    kanal_id, st = items[0]["id"], items[0].get("statistics", {})
    alle_ids = playlist_ids(token, items[0]["contentDetails"]["relatedPlaylists"]["uploads"])
    infos = {}
    for i in range(0, len(alle_ids), 50):
        antwort = http("https://www.googleapis.com/youtube/v3/videos?part=snippet,contentDetails,statistics,status&id="
                       + ",".join(alle_ids[i:i + 50]), token=token)
        for v in antwort.get("items", []):
            # Private, geplante und nicht gelistete Videos gehören nicht auf eine öffentliche Seite
            if v.get("status", {}).get("privacyStatus") == "public":
                infos[v["id"]] = v
    # YouTube führt je Kanal eine eigene Liste aller Shorts (UUSH…)
    try:
        shorts = set(playlist_ids(token, "UUSH" + kanal_id[2:]))
    except RuntimeError as ex:
        print(f"{kanal}: Shorts-Liste nicht verfügbar, Erkennung über Titel/Länge ({str(ex)[:120]})")
        shorts = None

    # Tageswerte seit Kanalstart; Ende = letzter Tag, für den YouTube schon Zahlen hat
    zeilen = [r for r in bericht(token, ANFANG, (heute - dt.timedelta(days=1)).isoformat(),
                                 "views,estimatedMinutesWatched,subscribersGained,subscribersLost", "day", "day")]
    mit_daten = [r["day"] for r in zeilen if r.get("views", 0) > 0]
    if not mit_daten:
        raise RuntimeError("YouTube liefert noch keine Tageswerte.")
    start, ende = dt.date.fromisoformat(min(mit_daten)), dt.date.fromisoformat(max(mit_daten))
    nach_tag = {r["day"]: werte(r) for r in zeilen}
    leer = werte({})
    tage, monate = [], {}
    tag = start
    while tag <= ende:
        w = nach_tag.get(tag.isoformat(), leer)
        if (ende - tag).days < 180:
            tage.append([tag.isoformat(), w["aufrufe"], w["stunden"], w["abos"]])
        m = monate.setdefault(tag.isoformat()[:7], [0, 0, 0])
        m[0] += w["aufrufe"]
        m[1] += w["stunden"]
        m[2] += w["abos"]
        tag += dt.timedelta(days=1)

    # Zeiträume mit Vergleich zum gleich langen Zeitraum davor
    zeitraeume, je_video = {}, {}
    for name, laenge in ZEITRAEUME.items():
        von = ende - dt.timedelta(days=laenge - 1)
        v_bis = von - dt.timedelta(days=1)
        v_von = v_bis - dt.timedelta(days=laenge - 1)
        z = {"von": von.isoformat(), "bis": ende.isoformat(), **summe(token, von.isoformat(), ende.isoformat())}
        # Nur vergleichen, wenn es den Kanal im ganzen Zeitraum davor schon gab
        z["vor"] = summe(token, v_von.isoformat(), v_bis.isoformat()) if start <= v_von else None
        z["quellen"] = zugriffsquellen(token, von.isoformat(), ende.isoformat())
        zeitraeume[name] = z
        je_video[name] = video_zahlen(token, von.isoformat(), ende.isoformat())
    gesamt = {"von": start.isoformat(), "bis": ende.isoformat(), **summe(token, ANFANG, ende.isoformat()), "vor": None}
    gesamt["quellen"] = zugriffsquellen(token, ANFANG, ende.isoformat())
    je_video["gesamt"] = video_zahlen(token, ANFANG, ende.isoformat())

    # Abonnenten: genaue Zahl aus Analytics, sonst die von YouTube gerundete
    api_abos = int(st.get("subscriberCount", 0))
    abos = gesamt["abos"]
    if abos <= 0 or abs(abos - api_abos) > max(50, api_abos * 0.05):
        abos = api_abos
    summe_videos = sum(int(v.get("statistics", {}).get("viewCount", 0)) for v in infos.values())
    gesamt["aufrufe"] = max(gesamt["aufrufe"], int(st.get("viewCount", 0)), summe_videos)
    zeitraeume["gesamt"] = gesamt

    videos = []
    for vid, info in infos.items():
        sn, stat = info["snippet"], info.get("statistics", {})
        titel, datum = sn["title"], sn["publishedAt"][:10]
        sek = dauer_sekunden(info.get("contentDetails", {}).get("duration"))
        ist_short = vid in shorts if shorts is not None else ("#short" in titel.lower() or 0 < sek <= 60)
        kurz = kurz_titel(titel.split("|")[0] if kanal == "schule" else titel)
        kurz = re.sub(r"\s*#shorts?\b", "", kurz, flags=re.I).strip()
        z = {n: je_video[n][vid] for n in je_video if vid in je_video[n]}
        g = z.get("gesamt") or [0, None, None, 0]
        z["gesamt"] = [max(g[0], int(stat.get("viewCount", 0)))] + g[1:]
        v = {
            "id": vid, "titel": kurz, "typ": "Short" if ist_short else "Video", "laenge": laenge_text(sek), "datum": datum,
            "likes": int(stat["likeCount"]) if "likeCount" in stat else None,
            "kommentare": int(stat["commentCount"]) if "commentCount" in stat else None,
            "bild": bild_holen(vid, datum, heute), "z": z,
        }
        k = kategorie(kanal, titel, sn.get("description", ""), datum)
        if k:
            v["kategorie"] = k
        videos.append(v)
    videos.sort(key=lambda v: -v["z"]["gesamt"][0])

    jetzt = dt.datetime.now(BERLIN)
    return {
        "ok": True, "stand": jetzt.isoformat(timespec="minutes"), "start": start.isoformat(), "bis": ende.isoformat(),
        "abos": abos, "aufrufe": gesamt["aufrufe"], "videos_anzahl": len(videos),
        "zeitraum": zeitraeume, "tage": tage,
        "monate": [[m, w[0], round(w[1], 1), w[2]] for m, w in sorted(monate.items())],
        "videos": videos,
    }


def main():
    heute = dt.datetime.now(BERLIN).date()
    if not os.environ.get("GOOGLE_CLIENT_ID") or not os.environ.get("GOOGLE_CLIENT_SECRET"):
        print("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET fehlen – nichts geändert.")
        return 0
    try:
        with open(DATEI, encoding="utf-8") as f:
            kanaele = json.load(f).get("kanaele", {})
    except (OSError, ValueError):
        kanaele = {}
    erfolgreich = 0
    for kanal, token_env in KANAELE.items():
        try:
            if not os.environ.get(token_env):
                raise RuntimeError(f"{token_env} fehlt.")
            kanaele[kanal] = kanal_holen(kanal, heute)
            erfolgreich += 1
            k = kanaele[kanal]
            print(f"{kanal}: aktualisiert ({k['videos_anzahl']} Videos, {k['zeitraum']['28']['aufrufe']} Aufrufe in 28 Tagen)")
        except Exception as ex:  # ein Kanal darf die anderen nicht blockieren
            print(f"::warning title=Kanal {kanal}::{ex}")
            if kanal in kanaele:
                kanaele[kanal]["ok"] = False  # die Webseite zeigt dann einen Hinweis
    jetzt = dt.datetime.now(BERLIN)
    daten = {"aktualisiert": jetzt.isoformat(timespec="minutes"), "kanaele": kanaele}
    if erfolgreich or kanaele:
        with open(DATEI, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, separators=(",", ":"))
    if erfolgreich == len(KANAELE) and os.path.isdir(BILDER):
        gebraucht = {v["id"] + ".jpg" for k in kanaele.values() for v in k["videos"]}
        for name in os.listdir(BILDER):
            if name not in gebraucht:
                os.remove(os.path.join(BILDER, name))
    return 0 if erfolgreich else 1


if __name__ == "__main__":
    sys.exit(main())
