"""Stündliche Simulation der weichen Schneeauflage (cm), getrennt nach Schattenhang (N) und Sonnenhang (S), je 30 Grad steil.
Mechanismen nach Recherche, die Zahlenwerte sind eigene Setzungen und noch nicht an Beobachtungen geeicht."""
from math import *
SETZEN = .15/24          # kalt: rund 15 % pro Tag, nahe 0 Grad doppelt so schnell
WIND_AB = 45             # Böen km/h, ab hier wird trockener Schnee verfrachtet (Mittelwind rund 7 bis 8 m/s)

def feuchttemperatur(T, rf):  # Stull 2011
    rf = min(99, max(5, rf))
    return T*atan(.151977*sqrt(rf+8.313659))+atan(T+rf)-atan(rf-1.676331)+.00391838*rf**1.5*atan(.023101*rf)-4.686035

def simuliere(st, wald=1):
    """st: Liste von dict T (Grad), Tw, cm (Neuschnee), regen (mm), boe (km/h), sonne (0..1), hoch (sin Sonnenhöhe).
    Gibt pro Stunde dict n, s, hn, hs (Harsch unter der Auflage), nass, feucht zurück."""
    a = {"n": 0., "s": 0.}; harsch = {"n": False, "s": False}; nass = {"n": 0., "s": 0.}; aus = []
    schutz = {1: 1, 2: .75, 3: .4}[wald]
    for x in st:
        el = asin(max(-1, min(1, x["hoch"]))); feucht = {}
        for k, neig in (("n", -1), ("s", 1)):
            v = a[k] + x["cm"]
            v *= 1 - SETZEN*(2 if x["T"] > -2 else 1)
            if x["boe"] > WIND_AB: v *= 1 - min(.2, .02*(x["boe"]-WIND_AB)/10)*schutz        # Wind presst und verfrachtet
            strahl = max(0, sin(el+neig*radians(30)))*x["sonne"] if x["hoch"] > 0 else 0
            ober = max(x["Tw"], -30) if not strahl else max(x["Tw"], x["T"]+12*strahl-(3 if strahl < .3 else 0))
            feucht[k] = ober > 0 or x["regen"] >= .3
            if x["regen"] >= .3: v *= max(0, 1-.5*x["regen"]); nass[k] = 1
            elif ober > 0: v *= 1 - min(.35, .05*ober); nass[k] = min(1, nass[k]+.08*ober)   # Oberfläche wird feucht
            elif nass[k] >= .5 and ober < -1: harsch[k] = True; nass[k] = 0; v *= .4                   # gefriert zu Harsch
            elif ober < -1: nass[k] = max(0, nass[k]-.02)
            if v < .5 and x["cm"] == 0: v = max(v, 0)
            a[k] = v
        aus.append(dict(n=a["n"], s=a["s"], hn=harsch["n"], hs=harsch["s"], fn=feucht["n"], fs=feucht["s"]))
        for k in a:
            if a[k] > 40: harsch[k] = False      # genug Auflage, Harsch nicht mehr spürbar
    return aus

if __name__ == "__main__":
    def fall(tage=2, wald=1, **k):
        st = [dict(T=-6, Tw=-7, cm=30/12 if h < 12 else 0, regen=0, boe=15, sonne=0, hoch=0) for h in range(12)]
        for h in range(24*tage):
            tag = 9 <= h % 24 <= 15; T = k.get("T", -6); hoch = sin(radians(k.get("el", 20)))*(1-abs(h % 24-12)/5) if tag else 0
            st.append(dict(T=T, Tw=feuchttemperatur(T, k.get("rf", 60)), cm=0, regen=k.get("regen", 0) if h < 3 else 0, boe=k.get("boe", 15), sonne=k.get("sonne", 0) if tag else 0, hoch=hoch))
        r = simuliere(st, wald)[-1]; return r["n"], r["s"], r["hn"], r["hs"]
    P = lambda t, r: print(f"{t:38} Schatten {r[0]:5.1f}  Sonne {r[1]:5.1f}  Harsch {r[2]!s:5} {r[3]}")
    kalt = fall(); P("kalt, bedeckt, 2 Tage", kalt); sonne = fall(sonne=1); P("Januarsonne, -6 Grad", sonne)
    eis = fall(sonne=1, T=-16); P("Januarsonne, -16 Grad", eis); mai = fall(sonne=1, el=48, T=2, rf=50); P("Aprilsonne, 2 Grad", mai)
    wind = fall(boe=90); P("Böen 90", wind); wwald = fall(boe=90, wald=3); P("Böen 90, Wald", wwald)
    regen = fall(regen=2); P("Regen, dann kalt", regen); tr = fall(T=4, rf=20); P("4 Grad, trocken", tr); fe = fall(T=4, rf=95); P("4 Grad, feucht", fe)
    assert kalt[0] > 20 and sonne[0] > 20 and sonne[1] < .6*sonne[0] and eis[1] > 1.3*sonne[1] and mai[0] < sonne[0]
    assert wind[0] < .5*kalt[0] and wwald[0] > 1.3*wind[0] and regen[0] < 5 and regen[2] and tr[0] > 2*fe[0]; print("alle Fälle plausibel")
