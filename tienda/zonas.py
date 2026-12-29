#!/usr/bin/env python3
"""Prices by zone, in both stores (29-12-2026, the owner: "las subs mensuales apenas me dejan un euro"). Three zones: RICOS (the 18 of precios_zonas.py),
MEDIOS (high income, but not so high) and the rest. Each one names its price in US dollars and every country pays Apple's own equal of it (in euros,
the same number); Google Play gets the App Store's number wherever it charges the same currency. Whoever already subscribes keeps their price.
Why and how much: gk/plan/apps/ronda-final-2026-12-29.md.

    zonas.py [--dry] [--fija] [--desde=YYYY-MM-DD] apple|play app:producto=4.99/2.99/1.99 ...

app: the end of the bundle. producto: mes, ano, vida, oferta, or the end of the product id. It only goes up, unless --fija.
In the App Store a subscription on sale changes from tomorrow, or the day after if it is past 16:00 (--desde); the one-time purchases and Google Play, at once.
"""
import datetime as dt, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import appstore as A, play as P, precios_pais as PP, precios_zonas as Z  # noqa: E402
from compra import A2  # noqa: E402

MEDIOS = "ESP ITA PRT GRC CYP MLT SVN SVK CZE HRV EST LVA LTU POL HUN JPN KOR TWN HKG MAC SGP ISR ARE QAT KWT SAU BHR OMN BRN".split()
ALIAS = {"vida": "pro_lifetime", "oferta": "pro_lifetime_offer"}
PLAY = {"mes": "pro_monthly", "ano": "pro_yearly"} | ALIAS
VISTA = "USA DEU ESP JPN BRA MEX COL TUR IND".split()
CACHE = pathlib.Path.home() / ".cache/zonas"
MONEDA = {}      # Apple's currency in each territory, filled by quiere()


def manana(ahora=None):
    """The first day Apple takes as future: it counts them in Japan, so from 16:00 here tomorrow no longer is (29-12-2026, a 409)."""
    return (ahora or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone(dt.timedelta(hours=9))).date() + dt.timedelta(days=1)


def zona(t):
    return 0 if t in Z.RICOS else 1 if t in MEDIOS else 2


def iguales(kind, pid, p):
    """{territory: [price, tier, currency]} of p dollars. The tiers are the same for every product of a family, so one asks for all (a day in CACHE)."""
    f = CACHE / f"{kind}-{p:g}-{dt.date.today()}.json"
    if not f.exists():
        pts, eqs = (f"/v1/{kind}/{pid}/pricePoints", "subscriptionPricePoints") if kind == "subscriptions" else (f"/v2/{kind}/{pid}/pricePoints", "inAppPurchasePricePoints")
        us = {v: i for v, i in PP._us_points(f"{pts}?filter[territory]=USA&limit=200")}[p]
        eq = {t: [v, Z.tier(i), c] for t, (i, v, c) in PP._eq(f"/v1/{eqs}/{us}/equalizations?include=territory&limit=200").items()}
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(eq | {"USA": [p, Z.tier(us), "USD"]}))
    return json.loads(f.read_text())


def quiere(kind, pid, precios):
    """{territory: (price, tier)}. kind: subscriptions or inAppPurchases (Apple's two families of price points)."""
    eq = {p: iguales(kind, pid, p) for p in set(precios)}
    MONEDA.update({t: v[2] for t, v in eq[precios[0]].items()})
    out = {}
    for t in eq[precios[0]]:
        p = precios[zona(t)]
        v, tier, moneda = eq[p][t]
        out[t] = (p, eq[p]["USA"][1]) if moneda == "EUR" else (v, tier)
    return out


def producto(bundle, cual):
    """(kind, id, product id, state) of what a new customer buys; never the arm B of a test nor the old brand's."""
    a = A.app_of(bundle)["id"]
    if cual in ("mes", "ano"):
        s = [s for g in A.get_all(f"/v1/apps/{a}/subscriptionGroups?limit=20") for s in A.get_all(f"/v1/subscriptionGroups/{g['id']}/subscriptions?limit=50")]
        s = [x for x in s if x["attributes"].get("subscriptionPeriod") == ("ONE_MONTH" if cual == "mes" else "ONE_YEAR") and not x["attributes"]["productId"].endswith("_b")
             and "tutor" not in x["attributes"]["productId"] and not (x["attributes"].get("name") or "").startswith("Old")]
        k = "subscriptions"
    else:
        s = [x for x in A.get_all(f"/v1/apps/{a}/inAppPurchasesV2?limit=50") if x["attributes"]["productId"] == f"{bundle}.{ALIAS.get(cual, cual)}"]
        k = "inAppPurchases"
    assert len(s) == 1, (bundle, cual, [x["attributes"]["productId"] for x in s])
    return k, s[0]["id"], s[0]["attributes"]["productId"], s[0]["attributes"]["state"]


def cambian(now, want, fija):
    return {t: want[t] for t in now if t in want and (abs(want[t][0] - now[t][0]) > 1e-9 if fija else want[t][0] > now[t][0] + 1e-9)}


def apple(bundle, cual, precios, dry, start, fija):
    k, pid, nombre, estado = producto(bundle, cual)
    want = quiere(k, pid, precios)
    if k == "subscriptions":
        hoy, later = Z.sub_prices(pid)
        now = {t: later[t][1] if t in later else v for t, v in hoy.items()}
    else:
        rows, later = Z.iap_rows(pid), {}
        now = {t: (v, Z.tier(p)) for t, p, v, _, _ in rows["automatic"] + rows["manual"]}
    c = cambian(now, want, fija)
    print(f"{nombre.removeprefix('com.baltajmn.')} ({estado}): cambian {len(c)} de {len(now)}: " + ", ".join(f"{t} {now[t][0]:g} a {c[t][0]:g}" for t in VISTA if t in c)
          + (f" | ya programados: {len(later)}" if later else ""), flush=True)
    if dry or not c:
        return
    if k == "subscriptions":
        # A run cut halfway goes on where it stopped; a country with another price on its way waits for it.
        assert not c.keys() & later.keys(), f"{nombre}: ya hay otros cambios programados; esperar a que entren"
        venta = estado == "APPROVED"
        for t, (v, p) in c.items():
            A.api("POST", "/v1/subscriptionPrices", {"data": {"type": "subscriptionPrices",
                "attributes": {"startDate": start, "preserveCurrentPrice": v > now[t][0]} if venta else {"startDate": None},
                "relationships": {"subscription": {"data": {"type": "subscriptions", "id": pid}},
                                  "subscriptionPricePoint": {"data": {"type": "subscriptionPricePoints", "id": Z.point(pid, t, p)}},
                                  "territory": {"data": {"type": "territories", "id": t}}}}})
    else:
        base = A.api("GET", f"/v1/inAppPurchasePriceSchedules/{pid}/baseTerritory")["data"]["id"]
        # Every country by hand: an automatic one would follow the base if it moved.
        manual = {t: Z.point(pid, t, (c.get(t) or now[t])[1]) for t in now}
        A.api("POST", "/v1/inAppPurchasePriceSchedules", {
            "data": {"type": "inAppPurchasePriceSchedules", "relationships": {
                "inAppPurchase": {"data": {"type": "inAppPurchases", "id": pid}}, "baseTerritory": {"data": {"type": "territories", "id": base}},
                "manualPrices": {"data": [{"type": "inAppPurchasePrices", "id": "${" + t + "}"} for t in manual]}}},
            "included": [{"type": "inAppPurchasePrices", "id": "${" + t + "}", "attributes": {"startDate": None}, "relationships": {
                "inAppPurchaseV2": {"data": {"type": "inAppPurchases", "id": pid}},
                "inAppPurchasePricePoint": {"data": {"type": "inAppPurchasePricePoints", "id": p}}}} for t, p in manual.items()]})
    print("  guardado", flush=True)


def play(bundle, cual, precios, dry, fija):
    Z.D, x = bundle, PLAY.get(cual, cual)
    obj, cfg = Z.play_cfg(x)
    k, pid, _, _ = producto(bundle, cual)
    want = quiere(k, pid, precios)
    ios = {A2[t]: v for t, (v, _) in want.items() if t in A2} | {"PR": precios[0]}      # Puerto Rico buys in the US App Store
    cur = P.call("POST", f"{P.API}{bundle}/pricing:convertRegionPrices", {"price": P.money(precios[2], "USD")})["convertedRegionPrices"]
    n = []
    for r in cfg:
        c = r["regionCode"]
        if c not in ios or "price" not in r:
            continue
        # Where Play charges another currency than Apple, Google's own equal of the zone's dollars.
        t = next((a for a, b in A2.items() if b == c), "USA")
        moneda, hoy = r["price"]["currencyCode"], PP._f(r["price"])
        v = ios[c] if MONEDA[t] == moneda else round(PP._f(cur[c]["price"]) * precios[zona(t)] / precios[2], 2)
        if abs(v - hoy) > hoy * .02 if fija else v > hoy * 1.02:
            n.append(f"{c} {hoy:g} a {v:g} {moneda}")
            r["price"] = P.money(v, moneda)
    print(f"Play {bundle.split('.')[-1]} {x}: cambian {len(n)} de {len(cfg)}: " + ", ".join(y for y in n if y[:2] in {A2[t] for t in VISTA}), flush=True)
    if dry or not n:
        return
    if x in Z.SUBS:
        version = P.call("GET", f"{P.API}{bundle}/oneTimeProducts")["oneTimeProducts"][0]["regionsVersion"]["version"]
        P.call("PATCH", f"{P.API}{bundle}/subscriptions/{x}?updateMask=basePlans&regionsVersion.version={version}", obj)
    else:
        P.call("PATCH", f"{P.API}{bundle}/onetimeproducts/{x}?updateMask=purchaseOptions&regionsVersion.version={obj['regionsVersion']['version']}", obj)
    print("  guardado", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["probar"]:
        assert [zona(t) for t in ("USA", "ESP", "BRA")] == [0, 1, 2]
        assert [str(manana(dt.datetime(2026, 12, 29, h, tzinfo=dt.timezone.utc))) for h in (14, 15)] == ["2026-12-30", "2026-12-31"]
        n, w = {"USA": (1.99, 0), "BRA": (12.9, 0), "ESP": (2.99, 0)}, {"USA": (4.99, 1), "BRA": (9.9, 1), "ESP": (2.99, 1)}
        assert set(cambian(n, w, False)) == {"USA"} and set(cambian(n, w, True)) == {"USA", "BRA"}
        sys.exit(print("bien"))
    dry, fija, a = "--dry" in sys.argv, "--fija" in sys.argv, [x for x in sys.argv[1:] if not x.startswith("--")]
    raras = [x for x in sys.argv[1:] if x.startswith("--") and x not in ("--dry", "--fija") and not x.startswith("--desde=")]
    if raras or len(a) < 2 or a[0] not in ("apple", "play"):
        sys.exit(__doc__)
    start = next((x[8:] for x in sys.argv if x.startswith("--desde=")), manana().isoformat())
    for x in a[1:]:
        que, p = x.split("=")
        app, cual = que.split(":")
        p = [float(v) for v in p.split("/")]
        assert len(p) == 3 and p == sorted(p, reverse=True), x
        apple("com.baltajmn." + app, cual, p, dry, start, fija) if a[0] == "apple" else play("com.baltajmn." + app, cual, p, dry, fija)
