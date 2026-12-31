"""Consulta YouTube y Twitch y añade lo publicado en 2027 a data.json."""
import json, os, re, urllib.parse, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

YOUTUBE_HANDLE = "esluki"
TWITCH_LOGIN = "esluki_"
ZONA = ZoneInfo("Europe/Madrid")


def pedir(url, params, headers=None, post=False):
    q = urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url if post else f"{url}?{q}",
                                 data=q.encode() if post else None,
                                 headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def dia(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZONA).date().isoformat()


def segundos(duracion):
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duracion)
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def suscriptores():
    r = pedir("https://www.googleapis.com/youtube/v3/channels",
              {"part": "statistics", "forHandle": YOUTUBE_HANDLE, "key": os.environ["YOUTUBE_API_KEY"]})
    s = r["items"][0]["statistics"]
    return None if s.get("hiddenSubscriberCount") else int(s["subscriberCount"])


def youtube(items):
    api = "https://www.googleapis.com/youtube/v3/"
    key = os.environ["YOUTUBE_API_KEY"]
    canal = pedir(api + "channels", {"part": "contentDetails", "forHandle": YOUTUBE_HANDLE, "key": key})
    lista = canal["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    pagina = ""
    while True:
        r = pedir(api + "playlistItems", {"part": "contentDetails", "playlistId": lista,
                                          "maxResults": 50, "pageToken": pagina, "key": key})
        ids = [i["contentDetails"]["videoId"] for i in r["items"]]
        nuevos = [i for i in ids if "yt:" + i not in items]
        if nuevos:
            v = pedir(api + "videos", {"part": "snippet,contentDetails,liveStreamingDetails",
                                       "id": ",".join(nuevos), "key": key})
            for x in v["items"]:
                # Fuera directos (y estrenos) y lo que aún no se ha emitido
                if "liveStreamingDetails" in x or x["snippet"].get("liveBroadcastContent") != "none":
                    continue
                fecha = dia(x["snippet"]["publishedAt"])
                if fecha.startswith("2027"):
                    tipo = "c" if segundos(x["contentDetails"]["duration"]) <= 180 else "v"
                    items["yt:" + x["id"]] = {"tipo": tipo, "dia": fecha}
        pagina = r.get("nextPageToken", "")
        fechas = [i["contentDetails"].get("videoPublishedAt") for i in r["items"]]
        if not pagina or any(f and f < "2026-12-31" for f in fechas):
            break


def twitch(items):
    cid = os.environ["TWITCH_CLIENT_ID"]
    token = pedir("https://id.twitch.tv/oauth2/token", {
        "client_id": cid, "client_secret": os.environ["TWITCH_CLIENT_SECRET"],
        "grant_type": "client_credentials"}, post=True)["access_token"]
    h = {"Client-Id": cid, "Authorization": "Bearer " + token}
    api = "https://api.twitch.tv/helix/"
    uid = pedir(api + "users", {"login": TWITCH_LOGIN}, h)["data"][0]["id"]
    directos = [(v.get("stream_id") or v["id"], v["created_at"]) for v in
                pedir(api + "videos", {"user_id": uid, "type": "archive", "first": 100}, h)["data"]]
    # Si está en directo ahora, cuenta aunque luego no guarde el vídeo
    directos += [(s["id"], s["started_at"]) for s in pedir(api + "streams", {"user_id": uid}, h)["data"]]
    for sid, inicio in directos:
        if dia(inicio).startswith("2027"):
            items["tw:" + sid] = {"tipo": "s", "dia": dia(inicio)}


def main():
    with open("data.json", encoding="utf-8") as f:
        datos = json.load(f)
    fallos = []
    for nombre, funcion in (("YouTube", youtube), ("Twitch", twitch)):
        try:
            funcion(datos["items"])
        except Exception as e:
            fallos.append(f"{nombre}: {type(e).__name__} {e}")
    try:
        datos["subs"] = suscriptores()
    except Exception as e:
        fallos.append(f"Suscriptores: {type(e).__name__} {e}")
    datos["fallos"] = [f.split(":")[0] for f in fallos]
    datos["actualizado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(datos, f, indent=1, sort_keys=True)
    for f in fallos:
        print("::error::" + f)


if __name__ == "__main__":
    main()
