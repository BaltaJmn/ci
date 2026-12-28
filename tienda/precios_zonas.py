#!/usr/bin/env python3
"""Drumwell, 25-12-2026 (the owner's yes): the rich countries pay the prices of arm B of exp733383a947 (year 14.99, lifetime 24.99, exit
offer 14.99) and 4.99 a month; the rest keep theirs. Only the products of `default` change, only in RICOS. Who already subscribes keeps
their price in both stores (when it is put back, in the App Store they come down too). Why: gk/plan/apps/dinero/drumwell.md.

    precios_zonas.py copia <file.json>       the prices of today, A and B, both stores (reads only)
    precios_zonas.py [--dry] apple [date]    App Store; subscriptions from `date` (YYYY-MM-DD, tomorrow at the soonest)
    precios_zonas.py [--dry] play            Google Play, at once
    precios_zonas.py [--dry] deshacer-apple <file.json> [date] | deshacer-play <file.json>
    precios_zonas.py --app=kinnor [--dry] igualar-apple [date] | igualar-play     another app takes Drumwell's prices of today in RICOS
`--app` goes with every order (drumwell without it). The app needs the four products and a base territory outside RICOS (Spain).
"""
import base64, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import appstore as A, play as P, precios_pais as PP  # noqa: E402
from compra import A2  # noqa: E402

D = "com.baltajmn.drumwell"
RICOS = "USA CAN AUS NZL GBR IRL DEU AUT CHE NLD BEL LUX FRA DNK SWE NOR FIN ISL".split()
RICOS_PLAY = [A2[t] for t in RICOS] + ["PR"]      # Puerto Rico buys in the US App Store
MES = 4.99
SUBS, COMPRAS = ("pro_monthly", "pro_yearly"), ("pro_lifetime", "pro_lifetime_offer")
BASE = {"pro_monthly": "monthly", "pro_yearly": "yearly"}


def tier(point):
    return json.loads(base64.urlsafe_b64decode(point + "=" * (-len(point) % 4)))["p"]


def point(pid, t, p):
    """Apple's id of a price: product, territory and tier. Asking for each one is 5 calls of the hour's 3,600; the prices are read back after."""
    return base64.urlsafe_b64encode(json.dumps({"s": pid, "t": t, "p": p}, separators=(",", ":")).encode()).decode().rstrip("=")


def sub_prices(sid):
    """{territory: (price, tier)} that a new customer pays today, and {territory: (date, (price, tier), id)} of what is scheduled. Apple marks as
    `preserved` the old price as soon as a new one is scheduled, and it stays the one in force until that day."""
    hoy, now, later = time.strftime("%Y-%m-%d"), {}, {}
    for t, pp, v, start, a in PP._rows(f"/v1/subscriptions/{sid}/prices?include=subscriptionPricePoint,territory&limit=200", "subscriptionPricePoints"):
        orden = (not a.get("preserved"), start)
        if start > hoy:
            later[t] = (start, (v, tier(pp)))
        elif t not in now or orden > now[t][0]:
            now[t] = (orden, (v, tier(pp)))
    return {t: v for t, (_, v) in now.items()}, later


def iap_rows(pid):
    return {k: [x for x in PP._rows(f"/v1/inAppPurchasePriceSchedules/{pid}/{k}Prices?include=inAppPurchasePricePoint,territory&limit=200",
                                    "inAppPurchasePricePoints") if not x[4].get("endDate")] for k in ("automatic", "manual")}


def iap_prices(pid):
    r = iap_rows(pid)
    return {t: (v, tier(p)) for t, p, v, _, _ in r["automatic"] + r["manual"]}


def iaps():
    a = A.app_of(D)["id"]
    return {p["attributes"]["productId"].removeprefix(D + "."): p["id"] for p in A.get_all(f"/v1/apps/{a}/inAppPurchasesV2?limit=50")}


def play_cfg(product):
    """(the object as Play has it, its list of regional configs) of a base plan or a one-time product."""
    if product in SUBS or product.endswith("-b"):
        sub = "pro_monthly" if "month" in product else "pro_yearly"
        s = P.call("GET", f"{P.API}{D}/subscriptions/{sub}")
        bp = next(b for b in s["basePlans"] if b["basePlanId"] == (BASE.get(product) or product))
        return s, bp["regionalConfigs"]
    o = P.call("GET", f"{P.API}{D}/oneTimeProducts/{product}")
    return o, next(x for x in o["purchaseOptions"] if x.get("state") == "ACTIVE")["regionalPricingAndAvailabilityConfigs"]


def copia(path):
    ids, out = iaps(), {"apple": {}, "play": {}, "programado": {}}
    b = "_b" if COMPRAS[0] + "_b" in ids else None      # only Drumwell has arm B
    for s in SUBS + tuple(x + b for x in SUBS if b):
        out["apple"][s], out["programado"][s] = sub_prices(A._subscription_id(D, f"{D}.{s}"))
    for c in COMPRAS + tuple(x + b for x in COMPRAS if b):
        out["apple"][c] = iap_prices(ids[c])
    for x in SUBS + COMPRAS + (("monthly-b", "yearly-b") + tuple(c + b for c in COMPRAS) if b else ()):
        out["play"][x] = {r["regionCode"]: r["price"] for r in play_cfg(x)[1] if "price" in r}
    pathlib.Path(path).write_text(json.dumps(out, indent=0, sort_keys=True) + "\n")
    print("copia:", {k: {p: len(v) for p, v in d.items()} for k, d in out.items()})


def mensual(sid):
    """4.99 in dollars and in euros, and Apple's own equal of 4.99 USD in the rest."""
    usa = next(i for v, i in PP._us_points(f"/v1/subscriptions/{sid}/pricePoints?filter[territory]=USA&limit=200") if v == MES)
    eq = PP._eq(f"/v1/subscriptionPricePoints/{usa}/equalizations?include=territory&limit=200")
    return {t: (MES, tier(usa)) if t == "USA" or eq[t][2] == "EUR" else (eq[t][1], tier(eq[t][0])) for t in RICOS}


def apple(dry, start, target=None):
    """`target`: {product: {territory: price}} to put back; without it, the new prices."""
    ids = iaps()
    for s in SUBS:
        sid = A._subscription_id(D, f"{D}.{s}")
        now, later = sub_prices(sid)
        want = target[s] if target else mensual(sid) if s == "pro_monthly" else sub_prices(A._subscription_id(D, f"{D}.{s}_b"))[0]
        print(f"{s} desde {start}:", ", ".join(f"{t} {now[t][0]:g} a {want[t][0]:g}" for t in RICOS), "| ya programados:", len(later))
        pts = {t: point(sid, t, want[t][1]) for t in RICOS if (later.get(t) or (0, now[t]))[1][0] != want[t][0]}
        # A scheduled price goes first: Apple takes no other for the same day, and without it the one in force simply stays.
        sobran = [x["id"] for x in A.get_all(f"/v1/subscriptions/{sid}/prices?include=territory&limit=200")
                  if (x["attributes"].get("startDate") or "") > time.strftime("%Y-%m-%d") and x["relationships"]["territory"]["data"]["id"] in pts] if later else []
        for i in [] if dry else sobran:
            A.api("DELETE", f"/v1/subscriptionPrices/{i}")
        pts = {t: i for t, i in pts.items() if now[t][0] != want[t][0]}
        print(f"  programados que se quitan: {len(sobran)}")
        for t, pp in {} if dry else pts.items():
            A.api("POST", "/v1/subscriptionPrices", {"data": {"type": "subscriptionPrices", "attributes": {"startDate": start, "preserveCurrentPrice": want[t][0] > now[t][0]},
                "relationships": {"subscription": {"data": {"type": "subscriptions", "id": sid}},
                                  "subscriptionPricePoint": {"data": {"type": "subscriptionPricePoints", "id": pp}},
                                  "territory": {"data": {"type": "territories", "id": t}}}}})
        print(f"  {'se cambiarian' if dry else 'cambiados'} {len(pts)}")
    for c in COMPRAS:
        pid, rows = ids[c], iap_rows(ids[c])
        base = A.api("GET", f"/v1/inAppPurchasePriceSchedules/{pid}/baseTerritory")["data"]["id"]
        assert base not in RICOS, f"{c}: base {base}, moving it moves every automatic price"
        now = {t: (v, 0) for t, _, v, _, _ in rows["automatic"] + rows["manual"]}
        assert all(point(pid, t, tier(p)) == p for t, p, _, _, _ in rows["manual"])
        want = target[c] if target else iap_prices(ids[c + "_b"])
        print(f"{c} al momento:", ", ".join(f"{t} {now[t][0]:g} a {want[t][0]:g}" for t in RICOS), f"| base {base}, {len(rows['manual'])} manuales")
        manual = {t: p for t, p, _, _, _ in rows["manual"]}
        manual.update({t: point(pid, t, want[t][1]) for t in RICOS})
        if dry:
            continue
        A.api("POST", "/v1/inAppPurchasePriceSchedules", {
            "data": {"type": "inAppPurchasePriceSchedules", "relationships": {
                "inAppPurchase": {"data": {"type": "inAppPurchases", "id": pid}}, "baseTerritory": {"data": {"type": "territories", "id": base}},
                "manualPrices": {"data": [{"type": "inAppPurchasePrices", "id": "${" + t + "}"} for t in manual]}}},
            "included": [{"type": "inAppPurchasePrices", "id": "${" + t + "}", "attributes": {"startDate": None}, "relationships": {
                "inAppPurchaseV2": {"data": {"type": "inAppPurchases", "id": pid}},
                "inAppPurchasePricePoint": {"data": {"type": "inAppPurchasePricePoints", "id": p}}}} for t, p in manual.items()]})
        print("  guardado")


def play(dry, target=None):
    version = P.call("GET", f"{P.API}{D}/oneTimeProducts")["oneTimeProducts"][0]["regionsVersion"]["version"]
    mes = None if target else mensual(A._subscription_id(D, f"{D}.pro_monthly"))
    for x in SUBS + COMPRAS:
        obj, cfg = play_cfg(x)
        now = {r["regionCode"]: r["price"] for r in cfg if "price" in r}
        if target:
            want = target[x]
        elif x == "pro_monthly":        # the App Store's number; Play charges the same currency in all of them
            want = {A2[t]: P.money(v, now[A2[t]]["currencyCode"]) for t, (v, _) in mes.items()} | {"PR": P.money(MES, "USD")}
        else:
            want = {r["regionCode"]: r["price"] for r in play_cfg({"pro_yearly": "yearly-b"}.get(x, x + "_b"))[1]}
        for r in cfg:
            c = r["regionCode"]
            if c in RICOS_PLAY:
                assert want[c]["currencyCode"] == now[c]["currencyCode"], (x, c, want[c], now[c])
                r["price"] = want[c]
        print(f"Play {x}:", ", ".join(f"{c} {PP._f(now[c]):g} a {PP._f(want[c]):g} {now[c]['currencyCode']}" for c in RICOS_PLAY if c in now),
              "| no estan:", [c for c in RICOS_PLAY if c not in now])
        if dry:
            continue
        if x in SUBS:
            P.call("PATCH", f"{P.API}{D}/subscriptions/{x}?updateMask=basePlans&regionsVersion.version={version}", obj)
        else:
            P.call("PATCH", f"{P.API}{D}/onetimeproducts/{x}?updateMask=purchaseOptions&regionsVersion.version={obj['regionsVersion']['version']}", obj)
        print("  guardado")


def de_drumwell(tienda):
    """Drumwell's prices of today, as the `target` of apple() or play()."""
    global D
    mia, D = D, "com.baltajmn.drumwell"
    try:
        if tienda == "play":
            return {x: {r["regionCode"]: r["price"] for r in play_cfg(x)[1] if "price" in r} for x in SUBS + COMPRAS}
        ids = iaps()
        return {s: sub_prices(A._subscription_id(D, f"{D}.{s}"))[0] for s in SUBS} | {c: iap_prices(ids[c]) for c in COMPRAS}
    finally:
        D = mia


if __name__ == "__main__":
    dry, a = "--dry" in sys.argv, [x for x in sys.argv[1:] if not x.startswith("--")]
    raras = [x for x in sys.argv[1:] if x.startswith("--") and x != "--dry" and not x.startswith("--app=")]
    assert not raras, f"opcion desconocida: {raras}"
    D = "com.baltajmn." + next((x[6:] for x in sys.argv if x.startswith("--app=")), "drumwell")
    if D != "com.baltajmn.drumwell" and a[:1] in (["apple"], ["play"]):
        sys.exit("apple y play son solo de Drumwell (leen su brazo B): para otra app, igualar-apple o igualar-play")
    manana = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
    if a[:1] == ["copia"] and len(a) == 2:
        copia(a[1])
    elif a[:1] == ["apple"]:
        apple(dry, (a[1:] or [manana])[0])
    elif a == ["play"]:
        play(dry)
    elif a[:1] == ["igualar-apple"]:
        apple(dry, (a[1:] or [manana])[0], de_drumwell("apple"))
    elif a == ["igualar-play"]:
        play(dry, de_drumwell("play"))
    elif a[:1] == ["deshacer-apple"]:
        apple(dry, (a[2:] or [manana])[0], json.load(open(a[1]))["apple"])
    elif a[:1] == ["deshacer-play"]:
        play(dry, json.load(open(a[1]))["play"])
    else:
        sys.exit(__doc__)
