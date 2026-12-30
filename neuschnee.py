"""Schreibt neuschnee.json: Neuschneekarte für 8 Tage (24 und 72 Stunden bis 8 Uhr) als Graustufenbild.
Aufruf: python3 neuschnee.py   (pip install omfiles fsspec s3fs numpy)
Prognose wie wetter.py: ICON-CH2 (2 km), danach ECMWF IFS (9 km), via Open-Meteo. Vergangene Tage in der Schweiz:
Modell mit den Neuschneemessungen der SLF-Stationen (CC BY 4.0) abgeglichen, nach Entfernung gewichtet."""
import base64, json, os, struct, sys, time, urllib.request, zlib, datetime as D
from math import *
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
if os.environ.get("SSL_CERT_FILE"): os.environ.setdefault("AWS_CA_BUNDLE", os.environ["SSL_CERT_FILE"])
elif os.path.exists("/root/.ccr/ca-bundle.crt"): os.environ.setdefault("AWS_CA_BUNDLE", "/root/.ccr/ca-bundle.crt")
import fsspec, numpy as np
from omfiles import OmFileReader

ORT = os.path.dirname(os.path.abspath(__file__)); Z = ZoneInfo("Europe/Zurich"); BOX = (46.25, 7.45, 48.95, 10.65)  # wie relief.py
BR, HO, TAGE = 160, 200, 8; heute = D.datetime.now(Z).date()
stunde = lambda d, h: int(D.datetime(d.year, d.month, d.day, h, tzinfo=Z).timestamp()//3600)
A, B = stunde(heute-D.timedelta(3), 8), stunde(heute+D.timedelta(TAGE-1), 8)
fs = fsspec.filesystem("s3", anon=True, client_kwargs={"region_name": "us-west-2"})
def lies(p, *s):
    for k in range(3):
        try: return OmFileReader(fs.open("openmeteo/data/"+p, "rb", block_size=65536, cache_type="readahead"))[s]
        except FileNotFoundError: return None
        except Exception:
            if k == 2: raise
            time.sleep(2)
merk = lambda la: asinh(tan(radians(la))); yo, yu = merk(BOX[2]), merk(BOX[0])
LO = np.repeat((BOX[1]+(np.arange(BR)+.5)/BR*(BOX[3]-BOX[1]))[None], HO, 0)
LA = np.repeat(np.degrees(np.arctan(np.sinh(yo-(np.arange(HO)+.5)/HO*(yo-yu))))[:, None], BR, 1)
def ch2(lat, lon):
    t, p, lo, la = radians(133), radians(190), np.radians(lon), np.radians(lat)
    x, y, z = np.cos(lo)*np.cos(la), np.sin(lo)*np.cos(la), np.sin(la)
    X = -np.degrees(np.arctan2(-sin(p)*x+cos(p)*y, cos(t)*cos(p)*x+cos(t)*sin(p)*y+sin(t)*z))
    Y = -np.degrees(np.arcsin(-sin(t)*cos(p)*x-sin(t)*sin(p)*y+cos(t)*z)); return (Y+4.06)/.02, (X+6.46)/.02
Y, X = ch2(LA, LO); y0, y1, x0, x1 = int(Y.min())-1, int(Y.max())+3, int(X.min())-1, int(X.max())+3
dy = 180/2560.5; r0, r1 = round(1279-(BOX[2]+.2-dy/2)/dy), round(1279-(BOX[0]-.2-dy/2)/dy)
zeile = lambda r: (2*r*r+18*r, 20+4*r)
def stuecke(m, v, n):
    out = {}
    for c in range(A//n, (B-1)//n+1):
        s = c*n; a, b = max(A, s), min(B, s+n); out[c] = (f"{m}/{v}/chunk_{c}.om", slice(a-s, b-s), slice(a-A, b-A))
    return out
C = {v: np.full((y1-y0, x1-x0, B-A), np.nan, "f4") for v in ("precipitation", "temperature_2m")}
E = {v: np.full((HO, BR, B-A), np.nan, "f4") for v in C}; EH = np.zeros((HO, BR), "f4"); roh = {}
def job(a):
    if a[0] == "c":
        _, v, (p, q, z), (u, o) = a; w = lies(p, slice(u, o), slice(x0, x1), q)
        if w is not None: C[v][u-y0:o-y0, :, z] = w
    elif a[0] == "h": return lies("meteoswiss_icon_ch2/static/HSURF.om", slice(y0, y1), slice(x0, x1))
    else:
        _, v, k, r = a; o, n = zeile(r); i0, i1 = int(BOX[1]/(360/n))-1, int(BOX[3]/(360/n))+3
        w = lies("ecmwf_ifs/static/HSURF.om", slice(0, 1), slice(o+i0, o+i1)) if v is None else lies(k[0], slice(0, 1), slice(o+i0, o+i1), k[1])
        if w is not None: roh[v, k and k[0], r] = (np.squeeze(np.asarray(w), 0), i0, n)
band = [(u, min(u+24, y1)) for u in range(y0, y1, 24)]
J = [("c", v, k, b) for v in C for k in stuecke("meteoswiss_icon_ch2", v, 144).values() for b in band]
ks = {v: list(stuecke("ecmwf_ifs", v, 504).values()) for v in E}
J += [("e", v, k, r) for v in E for k in ks[v] for r in range(r0, r1+1)]+[("e", None, None, r) for r in range(r0, r1+1)]
with ThreadPoolExecutor(40) as ex: hx = ex.submit(job, ("h",)); list(ex.map(job, J)); H = hx.result()
def ecke(v, k):  # ECMWF bilinear auf das Kartenraster
    f = 1279-(LA-dy/2)/dy; r = np.floor(f).astype(int); g = f-r; aus = 0
    for dr, w in ((0, 1-g), (1, g)):
        for q in np.unique(r+dr):
            d, i0, n = roh[v, k and k[0], q]; m = (r+dr) == q; x = LO[m]/(360/n)-i0; i = np.floor(x).astype(int); t = x-i
            e = d[i].T*(1-t)+d[i+1].T*t; aus = np.zeros((HO, BR)+d.shape[1:], "f4") if isinstance(aus, int) else aus; aus[m] += (e*w[m]).T
    return aus
def glatt(F):
    i, j = np.floor(Y).astype(int)-y0, np.floor(X).astype(int)-x0; a, b = (Y-np.floor(Y)), (X-np.floor(X))
    if F.ndim == 3: a, b = a[..., None], b[..., None]
    return F[i, j]*(1-a)*(1-b)+F[i+1, j]*a*(1-b)+F[i, j+1]*(1-a)*b+F[i+1, j+1]*a*b
H = glatt(H); EH = ecke(None, None)
for v in E:
    for k in ks[v]:
        if (v, k[0], r0) in roh: E[v][:, :, k[2]] = ecke(v, k)
E["temperature_2m"] -= .0065*(H-EH)[..., None]
P, T = ((lambda c: np.where(np.isnan(c), E[v], c))(glatt(C[v])) for v in ("precipitation", "temperature_2m"))
cm = P*np.clip((1.5-T)/1.5, 0, 1)*np.where(T < -3, 1., .75)     # gleiche Formel wie wetter.py
if np.isnan(cm).mean() > .02: sys.exit("Zu viele Lücken, keine Neuschneekarte")
S24 = np.stack([np.nansum(cm[..., 24*k:24*k+24], -1) for k in range((B-A)//24)])          # k=2 endet heute um 8 Uhr
# Abgleich mit SLF-Messungen für die drei Rückblicktage
def hole(u): return json.load(urllib.request.urlopen(u, timeout=40))
fehlt = ""; paare = []
try:
    st = {s["code"]: s for s in hole("https://measurement-api.slf.ch/public/api/imis/stations") if s["type"] == "SNOW_FLAT"}
    M = [{}, {}, {}]
    for x in hole("https://measurement-api.slf.ch/public/api/imis/daily-snow?period_in_days=7"):
        k = 2-(heute-D.date.fromisoformat(x["measure_date"][:10])).days
        if 0 <= k < 3 and x.get("HN_1D") is not None and x["station_code"] in st: M[k][x["station_code"]] = x["HN_1D"]
    for k in range(3):
        c = [s for s in M[k] if BOX[0] < st[s]["lat"] < BOX[2] and BOX[1] < st[s]["lon"] < BOX[3]]
        if len(c) < 10:                           # die Messung von 8 Uhr kommt erst am Morgen
            if k < 2 or D.datetime.now(Z).hour >= 10: fehlt = "Abgleich mit SLF-Stationen"
            continue
        iy = np.array([int((yo-merk(st[s]["lat"]))/(yo-yu)*HO) for s in c]); ix = np.array([int((st[s]["lon"]-BOX[1])/(BOX[3]-BOX[1])*BR) for s in c])
        mo = S24[k][iy, ix]; me = np.array([M[k][s] for s in c], "f4"); q = np.log((me+2)/(mo+2))
        def feld(la, lo, ohne=None):      # gewichtetes Verhältnis, läuft ausserhalb der Stationen gegen 1
            z = n = 0
            for i, s in enumerate(c):
                if i == ohne: continue
                w = np.exp(-(((la-st[s]["lat"])*111)**2+((lo-st[s]["lon"])*76)**2)/2/20**2); z, n = z+w*q[i], n+w
            return np.exp(np.clip(z/(n+1.5), -1.6, 1.6))
        paare += [(me[i], mo[i], max(0, (mo[i]+2)*feld(st[s]["lat"], st[s]["lon"], i)-2)) for i, s in enumerate(c)]
        S24[k] = np.maximum(0, (S24[k]+2)*feld(LA, LO)-2)
except Exception as e: fehlt = "Abgleich mit SLF-Stationen"; print("SLF:", e, file=sys.stderr)
if paare:
    a = np.array(paare); print(f"{len(a)} Messungen, mittlere Abweichung Modell {abs(a[:,1]-a[:,0]).mean():.1f} cm, abgeglichen (Station jeweils weggelassen) {abs(a[:,2]-a[:,0]).mean():.1f} cm, mittlere Messung {a[:,0].mean():.1f} cm")
bild = np.concatenate([S24[2:2+TAGE]]+[np.stack([S24[k:k+3].sum(0) for k in range(TAGE)])]).reshape(-1, BR)     # 8 mal 24 Std., dann 8 mal 72 Std.
bild = np.clip(np.round(np.sqrt(bild)*20), 0, 255).astype("u1")                 # Wert = Wurzel(cm) mal 20, reicht bis 162 cm
stk = lambda t, d: struct.pack(">I", len(d))+t+d+struct.pack(">I", zlib.crc32(t+d))
png = b"\x89PNG\r\n\x1a\n"+stk(b"IHDR", struct.pack(">IIBBBBB", BR, len(bild), 8, 0, 0, 0, 0))+stk(b"IDAT", zlib.compress(b"".join(b"\0"+z.tobytes() for z in bild), 9))+stk(b"IEND", b"")
json.dump(dict(stand=D.datetime.now(D.timezone.utc).isoformat(timespec="seconds"), ab=heute.isoformat(), tage=TAGE, b=BR, h=HO, fehlt=fehlt, png=base64.b64encode(png).decode()), open(f"{ORT}/neuschnee.json", "w"), ensure_ascii=False)
print("neuschnee.json", len(png)//1024, "KB, Höchstwerte 24 Std.", [round(float(S24[k].max())) for k in range(2, 2+TAGE)])
