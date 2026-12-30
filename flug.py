"""Rechnet für jeden Startplatz stündlich aus, ob Wind, Lee, Föhn, Schichtung und Niederschlag das Fliegen zulassen.
Schreibt flug.json. Grundsatz: es zählt immer der schlechtere Wert zweier unabhängiger Modelle, das schlechteste Kriterium
entscheidet, und ohne frische Daten gibt es keine Bewertung. Grenzen und Prüfung: README.md, Abschnitt Gleitschirm."""
import csv, datetime as D, io, json, math, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
import fsspec, numpy as np
from omfiles import OmFileReader

HIER = os.path.dirname(os.path.abspath(__file__)); ORT = ZoneInfo("Europe/Zurich"); UTC = D.timezone.utc
fs = fsspec.filesystem("s3", anon=True, client_kwargs={"region_name": "us-west-2"}, config_kwargs={"max_pool_connections": 64})
TEST = os.environ.get("FLUG_TEST")  # Rückrechnung zur Kontrolle, z. B. 2026-11-08T05: nimmt die damals verfügbaren Läufe
JETZT = D.datetime.fromisoformat(TEST).replace(tzinfo=UTC) if TEST else D.datetime.now(UTC); H0 = int(D.datetime.combine(JETZT.astimezone(ORT).date(), D.time(), ORT).timestamp()//3600); N = 72
# Name: (Ordner, höchstes Alter des Laufs in Stunden, Höhenstufen im Lauf, Stufen aus der laufenden Reihe, Länge eines Reihenstücks)
MOD = dict(d2=("dwd_icon_d2_native", 10, (850, 700, 600), (), 0), ar=("meteofrance_arome_france0025", 14, (925, 850, 700, 600), (925, 900, 850, 800, 750, 700), 108),
           eu=("dwd_icon_eu_native", 16, (925, 850, 700, 600), (925, 900, 850, 800, 700), 193), c1=("meteoswiss_icon_ch1", 10, (), (), 0), c2=("meteoswiss_icon_ch2", 20, (), (), 0))
NAME = dict(d2="ICON-D2 (DWD)", ar="AROME (Météo-France)", eu="ICON-EU (DWD)", c1="ICON-CH1 (MeteoSchweiz)", c2="ICON-CH2 (MeteoSchweiz)")
MESS = dict(SAE=("Säntis", 47.24945, 9.34347, 2501), PIL=("Pilatus", 46.97887, 8.25226, 2105), WFJ=("Weissfluhjoch", 46.83334, 9.8064, 2691), GUE=("Gütsch", 46.65248, 8.61553, 2286),
            CMA=("Crap Masegn", 46.84228, 9.18004, 2468), PMA=("Piz Martegnas", 46.57718, 9.52954, 2668), NAS=("Naluns", 46.81716, 10.2614, 2380), HOE=("Hörnli", 47.37086, 8.94164, 1133),
            GLA=("Glarus", 47.03459, 9.06696, 517), VAD=("Vaduz", 47.12747, 9.51758, 457), RAG=("Bad Ragaz", 47.0166, 9.5026, 497), ALT=("Altdorf", 46.88707, 8.62189, 438),
            CHU=("Chur", 46.8706, 9.5308, 556), EBK=("Ebnat-Kappel", 47.2734, 9.1085, 623), LUG=("Lugano", 46.00423, 8.96032, 273), KLO=("Zürich Flughafen", 47.4796, 8.536, 426))
G = json.load(open(f"{HIER}/startplaetze.json", encoding="utf-8")); S = [(g, s) for g in G for s in g["sp"]]

def oeffne(p, block=32768): return OmFileReader(fs.open("openmeteo/"+p, "rb", block_size=block, cache_type="readahead"))
def versuch(f, *a):
    for n in range(4):
        try: return f(*a)
        except FileNotFoundError: raise
        except Exception:
            if n == 3: raise
            time.sleep(1+n*2)
def gitter(m):  # Mittelpunkte der Dreieckszellen, einmal laden und zwischenspeichern
    z = f"{HIER}/.gitter_{m}.om"
    if not os.path.exists(z): versuch(fs.get, f"openmeteo/data/{MOD[m][0]}/static/coordinates.om", z+".teil"); os.replace(z+".teil", z)
    c = OmFileReader(z); return c.get_child_by_name("lat")[:].ravel(), c.get_child_by_name("lon")[:].ravel()
def zelle(m, P):
    if m == "ar": return [(round((a-37.5)/.025), round((b+12)/.025)) for a, b in P]
    if m in ("d2", "eu"):
        la, lo = gitter(m); aus = []
        for a, b in P:
            d = np.hypot((la-a)*111.2, (lo-b)*111.2*math.cos(math.radians(a))); i = int(d.argmin()); assert d[i] < 8, (m, a, b); aus.append((0, i))
        return aus
    aus = []; w = .01 if m == "c1" else .02; t, p = math.radians(133), math.radians(190)
    for a, b in P:
        l, f = math.radians(b), math.radians(a); x, y, z = math.cos(l)*math.cos(f), math.sin(l)*math.cos(f), math.sin(f)
        X = -math.degrees(math.atan2(-math.sin(p)*x+math.cos(p)*y, math.cos(t)*math.cos(p)*x+math.cos(t)*math.sin(p)*y+math.sin(t)*z))
        Y = -math.degrees(math.asin(-math.sin(t)*math.cos(p)*x-math.sin(t)*math.sin(p)*y+math.cos(t)*z)); aus.append((round((Y+4.06)/w), round((X+6.46)/w)))
    return aus

# 1. Läufe wählen: nur frische
LAUF = {}
for m, (o, alt, *_) in MOD.items():
    try:
        if TEST: q = JETZT-D.timedelta(hours=5); r = q.replace(hour=q.hour//(6 if m == "c2" else 3)*(6 if m == "c2" else 3), minute=0)
        else: r = D.datetime.fromisoformat(json.loads(versuch(fs.cat, f"openmeteo/data_run/{o}/latest.json"))["reference_time"].replace("Z", "+00:00"))
        a = (JETZT-r).total_seconds()/3600; print(f"{NAME[m]}: Lauf {r:%d.%m. %H} UTC, {a:.1f} h alt", "" if 0 <= a <= alt else "ZU ALT")
        if 0 <= a <= alt: LAUF[m] = r
    except Exception as e: print(NAME[m], "nicht lesbar", repr(e)[:120])
if not ("eu" in LAUF or {"d2", "ar"} <= set(LAUF)): sys.exit("Keine frischen Höhenwinddaten, alte Datei bleibt.")

# 2. Punkte: Höhenprofil je Gebiet und Messstation, Bodenwerte je Startplatz, Landeplatz und Station
PG = [(np.mean([s["lat"] for s in g["sp"]]), np.mean([s["lon"] for s in g["sp"]])) for g in G]+[(x[1], x[2]) for x in MESS.values()]
PB = [(s["lat"], s["lon"]) for _, s in S]+[(g["tal"]["lat"], g["tal"]["lon"]) for g in G]+[(x[1], x[2]) for x in MESS.values()]
IG = {g["id"]: i for i, g in enumerate(G)}; IM = {k: len(G)+i for i, k in enumerate(MESS)}; BT = {g["id"]: len(S)+i for i, g in enumerate(G)}
BODEN = dict(d2="wind_gusts_10m precipitation cape lightning_potential cloud_cover cloud_cover_low pressure_msl", ar="wind_gusts_10m precipitation cape cloud_cover cloud_cover_low pressure_msl",
             eu="wind_gusts_10m precipitation cape cloud_cover cloud_cover_low pressure_msl", c1="wind_gusts_10m precipitation cloud_base", c2="wind_gusts_10m precipitation cloud_base")
AUF = []; Z = {}
for m in LAUF:
    Z[m] = (zelle(m, PG) if MOD[m][2] else [], zelle(m, PB))
    AUF += [(m, v, None, 1) for v in BODEN[m].split()]
    for q, art in ((MOD[m][2], 0), (MOD[m][3], 2)):
        for l in q: AUF += [(m, v, -l if art == 2 else l, art) for v in (("temperature", "geopotential_height") if art == 2 or l == 925 else ("temperature", "geopotential_height", "wind_u_component", "wind_v_component", "relative_humidity"))]
def lies(a):
    m, v, l, art = a; o = MOD[m][0]; n = f"{v}_{abs(l)}hPa" if l else v; P = Z[m][art == 1]; aus = np.full((len(P), N), np.nan)
    if art == 2:  # laufende Reihe
        k = MOD[m][4]
        for c in range(H0//k, (H0+N-1)//k+1):
            try: r = oeffne(f"data/{o}/{n}/chunk_{c}.om")
            except FileNotFoundError: continue
            for i, (y, x) in enumerate(P):
                w = r[y, x, :].ravel(); t = np.arange(c*k, c*k+len(w))-H0; q = (t >= 0) & (t < N); aus[i, t[q]] = w[q]
        return aus
    L = LAUF[m]; r = oeffne(f"data_run/{o}/{L:%Y/%m/%d/%H%M}Z/{n}.om"); s = int(L.timestamp()//3600)-H0
    for i, (y, x) in enumerate(P):
        if not (0 <= y < r.shape[0] and 0 <= x < r.shape[1]): continue
        w = r[y, x, :].ravel(); t = np.arange(len(w))+s; q = (t >= 0) & (t < N); aus[i, t[q]] = w[q]
    aus[aus <= -900] = np.nan; return aus
def sicher(a):
    try: return versuch(lies, a)
    except Exception as e: print("fehlt:", a, repr(e)[:100]); return None
with ThreadPoolExecutor(48) as ex: W = {a[:3]: r for a, r in zip(AUF, ex.map(sicher, AUF)) if r is not None}
for m in ("d2", "ar", "eu"):  # ein Modell ohne vollständiges Windprofil zählt nicht
    if m in LAUF and any((m, v, l) not in W for l in (850, 700, 600) for v in ("wind_u_component", "wind_v_component", "geopotential_height", "temperature")): del LAUF[m]; print(NAME[m], "unvollständig, verworfen")
if not ("eu" in LAUF or {"d2", "ar"} <= set(LAUF)): sys.exit("Höhenwinddaten unvollständig, alte Datei bleibt.")

def profil(m, i, v, h):  # Wert auf Höhe h, linear zwischen den Druckflächen
    z = [W[m, "geopotential_height", l][i] for l in (850, 700, 600)]; y = [W[m, v, l][i] for l in (850, 700, 600)] if (m, v, 850) in W else None
    if y is None: return np.full(N, np.nan)
    a = np.clip((h-z[0])/(z[1]-z[0]), 0, 1); b = np.clip((h-z[1])/(z[2]-z[1]), 0, 1)
    return np.where(z[1] >= h, y[0]+(y[1]-y[0])*a, y[1]+(y[2]-y[1])*b)
def wind(m, i, h): u, v = profil(m, i, "wind_u_component", h), profil(m, i, "wind_v_component", h); return u, v, np.hypot(u, v)*3.6, np.degrees(np.arctan2(-u, -v)) % 360
def hoch(a):  # höchster vorhandener Wert, NaN nur wenn alles fehlt
    a = [x for x in a if x is not None]
    if not a: return np.full(N, np.nan)
    x = np.array(a); return np.where(np.isfinite(x).any(0), np.nanmax(np.where(np.isfinite(x), x, -1e9), 0), np.nan)
def weit(a, vor, nach):  # auch die Nachbarstunden zählen
    x = np.where(np.isfinite(a), a, -1e9); y = np.array([x[max(0, i-nach):i+vor+1].max() for i in range(N)]); return np.where(np.isfinite(a), y, np.nan)
def gradient(m, i, unten, oben):  # stärkster Temperaturabfall in °C pro 100 m und ob darüber eine Sperrschicht liegt
    fein = all((m, v, -l) in W for l in MOD[m][3] for v in ("temperature", "geopotential_height"))  # nie Stufen aus zwei Läufen mischen
    L = [-l for l in MOD[m][3]] if fein else sorted((l for l in MOD[m][2] if (m, "temperature", l) in W and (m, "geopotential_height", l) in W), reverse=True)
    T = np.array([W[m, "temperature", l][i] for l in L]); H = np.array([W[m, "geopotential_height", l][i] for l in L]); g = -(T[1:]-T[:-1])/(H[1:]-H[:-1])*100
    drin = (H[1:] > unten+100) & (H[:-1] < oben); x = np.where(drin & np.isfinite(g), g, -9.); gr = x.max(0)
    sp = np.array([any(x[k, t] >= .8 and (x[k+1:, t][x[k+1:, t] > -9] < .1).any() for k in range(len(x)-1)) for t in range(N)]); return np.where(gr > -9, gr, np.nan), sp

for m in [m for m in ("ar", "eu") if m in LAUF and not TEST]:  # läuft bei Open-Meteo gerade eine Erneuerung, zählen nur die groben Stufen
    a, c = W.get((m, "temperature", -850)), W[m, "temperature", 850]
    if a is None or not np.nanmean(np.abs(a-c)) < .05: [W.pop((m, "temperature", -l), None) for l in MOD[m][3]]; print(NAME[m], "Feinstufen passen nicht zum Lauf, verworfen")

# 3. Grosslage: Föhn und Druck
DR = {m: (W[m, "pressure_msl", None][len(S)+len(G)+list(MESS).index("LUG")]-W[m, "pressure_msl", None][len(S)+len(G)+list(MESS).index("KLO")]) for m in LAUF if (m, "pressure_msl", None) in W}
DR = {m: d/100 if np.nanmax(np.abs(d)) > 60 else d for m, d in DR.items()}
HM = [m for m in ("d2", "ar", "eu") if m in LAUF]
nordwind = hoch([-wind(m, IM["GUE"], 2500)[1]*3.6 for m in HM])
druck = hoch(list(DR.values())); nord = hoch([-d for d in DR.values()]); sued = hoch([wind(m, IM["GUE"], 2500)[1]*3.6 for m in HM])
kalt = hoch([W[m, "temperature", 850][IM["KLO"]]-W[m, "temperature", 850][IM["LUG"]] for m in HM])
foehn = np.where((druck >= 4) | ((druck >= 2) & (sued >= 20)), 2, np.where((druck >= 2) | ((druck >= 1) & (kalt >= 4)), 1, 0)); foehn = np.where(np.isfinite(druck), weit(foehn.astype(float), 2, 2), 1).astype(int)

# 4. Prognose der laufenden Stunde gegen die Messung
def messung():
    t = urllib.request.urlopen("https://data.geo.admin.ch/ch.meteoschweiz.messwerte-aktuell/VQHA80.csv", timeout=30).read().decode("utf-8", "replace"); r = list(csv.DictReader(io.StringIO(t), delimiter=";")); aus = []
    for x in r:
        k = x["Station/Location"]
        if k not in MESS or MESS[k][3] < 1500 or x["fu3010z0"] in ("-", ""): continue
        z = D.datetime.strptime(x["Date"], "%Y%m%d%H%M").replace(tzinfo=UTC); i = int(z.timestamp()//3600)-H0
        if (JETZT-z).total_seconds() > 5400 or not 0 <= i < N: continue
        p = hoch([wind(m, IM[k], MESS[k][3])[2] for m in ("d2", "ar") if m in LAUF] or [wind("eu", IM[k], MESS[k][3])[2]])[i]
        if np.isfinite(p): aus.append(dict(s=MESS[k][0], g=round(float(x["fu3010z0"])), p=round(float(p)), z=z.isoformat()))
    return aus
try: ist = [] if TEST else versuch(messung)
except Exception as e: print("Messwerte fehlen", repr(e)[:100]); ist = []
unter = float(np.mean([x["g"]-x["p"] for x in ist])) if len(ist) >= 4 else None; abw = float(np.mean([abs(x["g"]-x["p"]) for x in ist])) if len(ist) >= 4 else None
print("Messung gegen Prognose:", ist, unter, abw)

# 5. Bewertung je Startplatz und Stunde
SEK = {r: i*45 for i, r in enumerate("N NO O SO S SW W NW".split())}
def sonne(t, la, lo):  # Sonnenhöhe in Grad
    d = D.datetime.fromtimestamp(t*3600, UTC); n = d.timetuple().tm_yday; g = 2*math.pi*(n-1+(d.hour-12)/24)/365
    e = 229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
    k = .006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g); w = math.radians((d.hour*60+d.minute+e+4*lo)/4-180); f = math.radians(la)
    return math.degrees(math.asin(math.sin(f)*math.sin(k)+math.cos(f)*math.cos(k)*math.cos(w)))
def b(m, v, i): return W[m, v, None][i] if m in LAUF and (m, v, None) in W else None
def stufe(x, gelb, rot): return 2 if x > rot else 1 if x > gelb else 0
D0 = D.datetime.fromtimestamp(H0*3600, ORT).date(); raus = []
for k, (g, s) in enumerate(S):
    i, h, tal = IG[g["id"]], s["h"], g["tal"]["h"]; alle = ("d2", "ar", "eu", "c1", "c2")
    P = {m: wind(m, i, h) for m in HM}; O = {m: wind(m, i, h+500) for m in HM}; X3 = {m: wind(m, i, 3000)[2] for m in HM}
    boe = weit(hoch([x*3.6 for m in ("d2", "ar", "c1", "c2") if (x := b(m, "wind_gusts_10m", k)) is not None]), 1, 1); eb = b("eu", "wind_gusts_10m", k)
    boe = np.where(np.isfinite(boe), boe, weit(eb*3.6, 1, 1) if eb is not None else np.nan)
    tb = weit(hoch([x*3.6 for m in alle if (x := b(m, "wind_gusts_10m", BT[g["id"]])) is not None]), 1, 1)
    regen = weit(hoch([b(m, "precipitation", k) for m in alle]), 2, 0); cape = hoch([b(m, "cape", k) for m in alle]); blitz = hoch([b("d2", "lightning_potential", k)]); front = weit(boe, 3, 0)
    tief = hoch([b(m, "cloud_cover_low", k) for m in HM]); wolken = hoch([b(m, "cloud_cover", k) for m in HM])
    basis = hoch([-x for m in ("c1", "c2") if (x := b(m, "cloud_base", BT[g["id"]])) is not None])*-1; ttief = hoch([b(m, "cloud_cover_low", BT[g["id"]]) for m in HM])
    feucht = hoch([profil(m, i, "relative_humidity", h) for m in HM]); GR = [gradient(m, i, tal, h+1000) for m in HM if m != "d2"]
    gr = hoch([x[0] for x in GR]) if GR else np.full(N, np.nan); sperr = np.any([x[1] for x in GR], 0) if GR else np.zeros(N, bool)
    for t in range(N):
        ort = D.datetime.fromtimestamp((H0+t)*3600, ORT); tag = (ort.date()-D0).days
        if (H0+t)*3600 < JETZT.timestamp()-3600 or sonne(H0+t, s["lat"], s["lon"]) < 1 or sonne(H0+t+1, s["lat"], s["lon"]) < -1: continue
        zwei = [m for m in ("d2", "ar") if m in LAUF and np.isfinite(P[m][2][t]) and np.isfinite(X3[m][t])]; M = zwei or [m for m in HM if np.isfinite(P[m][2][t])]
        z = dict(t=ort.date().isoformat(), h=ort.hour, s=k)
        if not M or not all(np.isfinite(x[t]) for x in (boe, regen, gr, druck)): raus.append({**z, "a": 3, "c": ["daten"]}); continue
        c = {}
        def merk(n, x):
            if x: c[n] = max(x, c.get(n, 0))
        v = max(P[m][2][t] for m in M); st = max(M, key=lambda m: P[m][2][t]); v3 = max(X3[m][t] for m in M)
        merk("wind", stufe(v, 18, 25)); merk("boe", stufe(boe[t], 25, 35)); merk("hoehe", stufe(v3, 30, 40)); merk("tal", stufe(tb[t], 25, 35))
        for m in M:
            r, w = P[m][3][t], P[m][2][t]; ab = min(abs((r-SEK[x]+180) % 360-180) for x in s["r"])
            if w >= 8 and ab > 45: merk("richtung", 2 if ab > 70 and w >= 12 else 1)
            r, w = O[m][3][t], O[m][2][t]; q = round(r/22.5) % 16; berg = max(s["lee"][(q+n) % 16] for n in (-1, 0, 1))
            if berg >= 10 and w >= 12: merk("lee", 2 if w >= 20 else 1)
            merk("scher", stufe(float(np.hypot(O[m][0][t]-P[m][0][t], O[m][1][t]-P[m][1][t]))*3.6, 15, 25))
        merk("labil", 2 if gr[t] >= .9 else 1 if gr[t] >= .8 else 0); merk("sperr", 1 if sperr[t] else 0)
        if g["l"] != "DE": merk("foehn", int(foehn[t])); merk("nord", 1 if nord[t] >= 4 and nordwind[t] >= 20 else 0)
        merk("regen", 2 if regen[t] >= .2 else 0); merk("front", 2 if front[t] > 50 else 0)
        merk("gewitter", 2 if cape[t] >= 800 or blitz[t] > 1 else 1 if cape[t] >= 300 or blitz[t] > 0 else 0)
        merk("wolke", 2 if feucht[t] >= 95 and tief[t] > 50 else 1 if feucht[t] >= 90 and tief[t] > 30 else 0)
        merk("decke", 2 if basis[t] < h+100 and ttief[t] > 50 else 0)
        if 4 <= ort.month <= 10 and 12 <= ort.hour <= 18: merk("talwind", 1)
        if len(zwei) == 2: merk("uneinig", 1 if abs(P["d2"][2][t]-P["ar"][2][t]) > 12 else 0)
        if tag >= 2: merk("tendenz", 1)
        elif len(zwei) < 2: merk("einmodell", 1)
        if tag == 0 and unter is not None and unter > 8: merk("messung", 1)
        if s.get("sommer") and ort.month in (12, 1, 2, 3, 4): merk("winter", 2)
        raus.append({**z, "a": max(c.values(), default=0), "v": round(float(v)), "r": round(float(P[st][3][t])) % 360, "b": round(float(boe[t])), "o": round(float(v3)), "k": round(float(tb[t])),
                     "g": round(float(gr[t]), 2), "p": round(float(druck[t]), 1), "w": round(float(wolken[t])) if np.isfinite(wolken[t]) else None, "c": [f"{n}{x}" for n, x in c.items()]})
bew = [x for x in raus if x["a"] < 3]
if len(bew) < .8*len(raus) or not raus: sys.exit(f"Nur {len(bew)} von {len(raus)} Stunden bewertbar, alte Datei bleibt.")
def naechste(g):  # je zwei Bergstationen und eine Talstation in der Nähe
    d = lambda x: math.hypot((x[1]-g["sp"][0]["lat"])*111, (x[2]-g["sp"][0]["lon"])*76); r = sorted((d(x), k) for k, x in MESS.items() if k not in ("LUG", "KLO"))
    return [k for e, k in r if e < 45 and MESS[k][3] > 1000][:2]+[k for e, k in r if e < 25 and MESS[k][3] < 1000][:1]
M0 = dict(stand=JETZT.isoformat(timespec="minutes"), laeufe={NAME[m]: LAUF[m].isoformat() for m in LAUF}, fehlt=[NAME[m] for m in MOD if m not in LAUF], messung=ist, abw=abw and round(abw, 1), unter=unter and round(unter, 1),
          druck=[None if not np.isfinite(x) else round(float(x), 1) for x in druck], h0=H0, stationen={k: [x[0], x[3]] for k, x in MESS.items()}, nah={g["id"]: naechste(g) for g in G})
json.dump(dict(m=M0, d=raus), open("flug.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":")); print(len(raus), "Stunden,", {a: sum(x["a"] == a for x in raus) for a in range(4)}, os.path.getsize("flug.json"), "Bytes")
