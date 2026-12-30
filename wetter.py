"""Schreibt wetter.json für die Ski-App.
Aufruf: pip install omfiles fsspec s3fs numpy; python3 wetter.py  (gebiete.json und schnee.py im selben Ordner)
Prognose: ICON-CH2 von MeteoSchweiz (rund 5 Tage), danach ECMWF IFS, beide aus den offenen Daten
von Open-Meteo auf AWS (CC BY 4.0). Gemessen: IMIS-Stationen und Lawinenbulletin des SLF."""
import json, os, sys, time, urllib.request, datetime as D
from math import *
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
if os.environ.get("SSL_CERT_FILE"): os.environ.setdefault("AWS_CA_BUNDLE", os.environ["SSL_CERT_FILE"])
elif os.path.exists("/root/.ccr/ca-bundle.crt"): os.environ.setdefault("AWS_CA_BUNDLE", "/root/.ccr/ca-bundle.crt")
import fsspec, numpy as np
from schnee import simuliere, feuchttemperatur
from omfiles import OmFileReader

ORT = os.path.dirname(os.path.abspath(__file__)); Z = ZoneInfo("Europe/Zurich")
G = json.load(open(f"{ORT}/gebiete.json", encoding="utf-8"))
heute = D.datetime.now(Z).date(); TAGE = 8
stunde = lambda d, h: int(D.datetime(d.year, d.month, d.day, h, tzinfo=Z).timestamp() // 3600)
A, B = stunde(heute - D.timedelta(7), 0), stunde(heute + D.timedelta(TAGE), 0)
fs = fsspec.filesystem("s3", anon=True, client_kwargs={"region_name": "us-west-2"})
oeffne = lambda p: OmFileReader(fs.open("openmeteo/data/" + p, "rb", block_size=65536, cache_type="readahead"))

def ch2(lat, lon):  # gedrehtes Gitter, Werte aus MeteoSwissDomain.swift von Open-Meteo
    t, p, lo, la = radians(133), radians(190), radians(lon), radians(lat)
    x, y, z = cos(lo)*cos(la), sin(lo)*cos(la), sin(la)
    X = -degrees(atan2(-sin(p)*x+cos(p)*y, cos(t)*cos(p)*x+cos(t)*sin(p)*y+sin(t)*z))
    Y = -degrees(asin(-sin(t)*cos(p)*x-sin(t)*sin(p)*y+cos(t)*z))
    return round((Y+4.06)/.02), round((X+6.46)/.02)
def ifs(lat, lon):  # reduziertes Gauss-Gitter O1280
    dy = 180/2560.5; y = round(1279-(lat-dy/2)/dy); n = 20+4*y
    return 0, 2*y*y+18*y+round(lon/(360/n)) % n

MODELL = {"meteoswiss_icon_ch2": (ch2, 144, ["temperature_2m", "precipitation", "snow_depth", "wind_gusts_10m", "sunshine_duration", "relative_humidity_2m"]),
          "ecmwf_ifs": (ifs, 504, ["temperature_2m", "precipitation", "snow_depth", "wind_gusts_10m", "direct_radiation", "dew_point_2m"])}
reihe = {(m, v): np.full((len(G), B-A), np.nan) for m, (_, _, V) in MODELL.items() for v in V}
hoehe = {m: [None]*len(G) for m in MODELL}

def lies(a):
    m, v, c, teil = a; pos, n, _ = MODELL[m]
    for versuch in range(3):
        try:
            r = oeffne(f"{m}/static/HSURF.om" if v is None else f"{m}/{v}/chunk_{c}.om")
            for i in teil:
                y, x = pos(G[i]["lat"], G[i]["lon"])
                if v is None: hoehe[m][i] = float(r[y, x]); continue
                w = r[y, x, :].ravel(); s = c*n; a0, b0 = max(A, s), min(B, s+n)
                reihe[m, v][i, a0-A:b0-A] = w[a0-s:b0-s]
            return
        except FileNotFoundError: return
        except Exception:
            if versuch == 2: raise
            time.sleep(2)
teile = [range(k, len(G), 16) for k in range(16)]
jobs = [(m, None, 0, t) for m in MODELL for t in teile]
jobs += [(m, v, c, t) for m, (_, n, V) in MODELL.items() for v in V for c in range(A//n, (B-1)//n+1) for t in teile]
with ThreadPoolExecutor(64) as ex: list(ex.map(lies, jobs))

def hole(u): return json.load(urllib.request.urlopen(u, timeout=40))
fehlt = []
try:
    S = [s for s in hole("https://measurement-api.slf.ch/public/api/imis/stations") if s["type"] == "SNOW_FLAT"]
    mess = {}
    for x in hole("https://measurement-api.slf.ch/public/api/imis/daily-snow?period_in_days=7"):
        mess.setdefault(x["station_code"], {})[x["measure_date"][:10]] = x
except Exception as e: S, mess = [], {}; fehlt.append("SLF-Messungen"); print("SLF Messung:", e, file=sys.stderr)
try: L = hole("https://aws.slf.ch/api/bulletin/caaml/v4/de/geojson")["features"]
except Exception as e: L = []; fehlt.append("Lawinenbulletin"); print("Bulletin:", e, file=sys.stderr)

def drin(lon, lat, g):
    for poly in ([g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]):
        c = False; R = poly[0]
        for (a, b), (p, q) in zip([p[:2] for p in R], [p[:2] for p in R[1:]+R[:1]]):
            if (b > lat) != (q > lat) and lon < (p-a)*(lat-b)/(q-b)+a: c = not c
        if c: return True
    return False
STUFE = {"low": (1, "gering"), "moderate": (2, "mässig"), "considerable": (3, "erheblich"), "high": (4, "gross"), "very_high": (5, "sehr gross")}
def lawine(g):
    for f in L:
        if drin(g["lon"], g["lat"], f["geometry"]):
            p = f["properties"]; r = [STUFE[x["mainValue"]] for x in p.get("dangerRatings") or [] if x["mainValue"] in STUFE]
            if r:
                z = p["validTime"]
                art = {"wind_slab": "Triebschnee", "new_snow": "Neuschnee", "persistent_weak_layers": "Altschnee", "wet_snow": "Nassschnee", "gliding_snow": "Gleitschnee"}
                pr = []
                for q in p.get("avalancheProblems", []):
                    if q["problemType"] in art:
                        h = q.get("elevation", {}); pr.append(art[q["problemType"]]+(f" über {h['lowerBound']} m" if "lowerBound" in h else f" unter {h['upperBound']} m" if "upperBound" in h else ""))
                n, t = max(r); e = D.datetime.fromisoformat(z["endTime"].replace("Z", "+00:00")).astimezone(Z)
                return e.date(), n, f"Stufe {n}, {t}"+(". "+", ".join(dict.fromkeys(pr)) if pr else "")
    return None, None, None
def station(g):
    k = []
    for s in S:
        h = mess.get(s["code"], {})
        if not any(x.get("HS") is not None for x in h.values()): continue
        km = hypot((s["lat"]-g["lat"])*111, (s["lon"]-g["lon"])*76); dh = abs(s["elevation"]-g["h"])
        if km <= 12 and dh <= 600: k.append((km+dh/60, km, s, h))
    return min(k, key=lambda x: x[0])[1:] if k else None
def sonnenhoehe(h, lat, lon):
    d = D.datetime.fromtimestamp((h-.5)*3600, D.timezone.utc); n = d.timetuple().tm_yday
    de = radians(-23.44*cos(2*pi*(n+10)/365)); w = radians(15*(d.hour+d.minute/60-12)+lon); la = radians(lat)
    return sin(la)*sin(de)+cos(la)*cos(de)*cos(w)

aus = []
for i, g in enumerate(G):
    def mische(v, korr=False):
        c, e = ((reihe[m, v][i] - (.0065*(g["h"]-hoehe[m][i]) if korr else 0)) for m in MODELL)
        return np.where(np.isnan(c), e, c)
    T, P, wind, tief = mische("temperature_2m", True), mische("precipitation"), mische("wind_gusts_10m")*3.6, mische("snow_depth")*100
    dr = reihe["ecmwf_ifs", "direct_radiation"][i]
    el = np.array([sonnenhoehe(h, g["lat"], g["lon"]) for h in range(A, B)])
    so = np.where(np.isnan(reihe["meteoswiss_icon_ch2", "sunshine_duration"][i]), (el > .05) & (dr/np.maximum(el, .05) > 120), reihe["meteoswiss_icon_ch2", "sunshine_duration"][i]/3600)
    anteil = np.clip((1.5-T)/1.5, 0, 1)
    cm = P*anteil*np.where(T < -3, 1.0, .75)          # cm Neuschnee pro mm Niederschlag
    st = station(g); ltag, lnr, ltxt = lawine(g)
    hs = None
    if st:
        kd = max(d for d, x in st[2].items() if x.get("HS") is not None); hs = st[2][kd]["HS"]
        for k in range(-5, 1):                       # Modell auf die gemessene Neuschneemenge der Station stellen
            d = heute+D.timedelta(k); sl = slice(stunde(d-D.timedelta(1), 8)-A, stunde(d, 8)-A)
            m = (st[2].get(d.isoformat()) or {}).get("HN_1D")
            if m is None: continue
            ist = np.nansum(cm[sl]); cm[sl] = cm[sl]*m/ist if ist > .5 else m/24
    rh = reihe["meteoswiss_icon_ch2", "relative_humidity_2m"][i]
    Te, Td = reihe["ecmwf_ifs", "temperature_2m"][i], reihe["ecmwf_ifs", "dew_point_2m"][i]
    mg = lambda t: np.exp(17.62*t/(243.12+t)); rf = np.where(np.isnan(rh), 100*mg(Td)/mg(Te), rh)
    null = lambda x: 0. if np.isnan(x) else float(x)
    regen = P*(1-anteil)
    Tw = [feuchttemperatur(null(a), null(b) or 70) for a, b in zip(T, rf)]
    sim = simuliere([dict(T=null(T[k]), Tw=Tw[k], cm=null(cm[k]), regen=null(regen[k]), boe=null(wind[k]), sonne=null(so[k]), hoch=el[k]) for k in range(B-A)], g["w"])
    for n in range(TAGE):
        d = heute+D.timedelta(n); h = lambda t, u=0: stunde(d-D.timedelta(u), t)-A
        tag = slice(h(9), h(16)+1)
        if any(np.isnan(v[h(0, 3):h(16)+1]).any() for v in (T, P, wind)): print("Lücke", g["id"], d, file=sys.stderr); continue
        neu = [float(np.sum(cm[h(8, k+1):h(8, k)])) for k in range(3)]
        start = hs if hs is not None else tief[stunde(heute, 9)-A]      # danach Neuschnee gesetzt dazurechnen
        tiefe = None if np.isnan(start) else start + .6*float(np.sum(cm[stunde(heute, 8)-A:max(h(8), stunde(heute, 8)-A)]))
        # Tage seit dem letzten Schneefall ab 5 cm in 24 Stunden: so lange wird schon verspurt
        alt = next((k for k in range(6) if np.nansum(cm[max(0, h(8, k+1)):h(8, k)]) >= 5), 6)
        m = sim[h(10)]; boe3 = float(np.max(wind[h(8, 3):h(10)])); t3 = float(np.mean(T[h(8, 3):h(10)]))
        # Temperaturgang im letzten Schneefall: fallend ergibt leichten Schnee obenauf
        f = [k for k in range(h(8, 2), h(10)) if cm[k] >= .2]; gang = 0
        if len(f) >= 6 and sum(cm[f]) >= 5:
            u = len(f)//2; dT = float(np.mean(T[f[u:]])-np.mean(T[f[:u]])); gang = 1 if dT < -1.5 else -1 if dT > 1.5 else 0
        # Kritische Neuschneemenge: 10 bis 20 cm ungünstig, 20 bis 30 mittel, 30 bis 50 günstig. Untergrenze zählt.
        grenze = 10 if boe3 > 60 or (boe3 > 40 and t3 < -5) else 20 if boe3 > 40 or t3 < -8 else 30
        nassab = next((t for t in range(9, 17) if sim[h(t)]["fn"]), None); sab = next((t for t in range(9, 17) if sim[h(t)]["fs"]), None)
        nacht = float(np.min(T[h(20, 1):h(8)]))
        z = dict(g=g["id"], t=d.isoformat(), s24=neu[0], s72=sum(neu), tag=float(np.nansum(cm[h(8):h(16)])), pn=m["n"], ps=m["s"], hn=int(m["hn"]), hs=int(m["hs"]),
                 alt=alt, gang=gang, nassn=nassab, nasss=sab, nacht=nacht, tmax=T[tag].max(), regen=float(np.nansum(regen[tag])), wind=wind[tag].max(), boe3=boe3,
                 sonne=float(np.nansum(so[tag])), tiefe=tiefe, krit=int(sum(neu) >= grenze), schoen=int(alt <= 1 and np.nansum(so[tag]) >= 3 and sum(neu) >= 15))
        z = {k: round(float(v), 1) if isinstance(v, (float, np.floating)) else v for k, v in z.items()}
        if z["tiefe"] is not None: z["tiefe"] = round(z["tiefe"])
        if st: z["stn"] = f"{hs:.0f} cm Schnee, SLF-Station {st[1]['label']}, {st[1]['elevation']:.0f} m, {kd[8:]}.{kd[5:7]}."
        if ltag == d: z["law"], z["ln"] = ltxt, lnr
        aus.append(z)
if len(aus) < .8*len(G)*TAGE: sys.exit(f"Zu wenig Daten: {len(aus)} Zeilen. wetter.json bleibt unverändert.")
q = "Prognose: ICON-CH2 von MeteoSchweiz, ab Tag 5 oder 6 ECMWF, via Open-Meteo (CC BY 4.0). Schneehöhen in der Schweiz: SLF. Vorarlberg, Allgäu und Schwarzwald: Modellwerte."
if fehlt: q += " Fehlt heute: " + ", ".join(fehlt) + "."
with open(f"{ORT}/wetter.json", "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(json.dumps(x, ensure_ascii=False) for x in [dict(stand=D.datetime.now(D.timezone.utc).isoformat(timespec="seconds"), quelle=q)]+aus) + "\n]\n")
print(len(aus), "Zeilen,", sum("stn" in x for x in aus)//TAGE, "Gebiete mit Station")
