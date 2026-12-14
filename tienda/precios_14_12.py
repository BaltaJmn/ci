#!/usr/bin/env python3
"""Precios del 14-12-2026 (gk/plan/apps/precios-2026-12-14.md): Drumwell brazo B y subida de Tilewell. Se puede repetir:
lo que ya existe se deja.

    precios_14_12.py [--dry] drumwell-apple     productos B de App Store (2 suscripciones, 2 compras), con captura y paises
    precios_14_12.py [--dry] drumwell-play      planes y compras B de Play, con paises
    precios_14_12.py [--dry] drumwell-rc        productos B en `pro`, oferta `alto` y paquete `exit` en `default`
    precios_14_12.py [--dry] tilewell           subida en App Store y Play (suscriptores de ahora conservan el suyo)

Latam de Drumwell (BR, MX, CO, CL, PE) a factor 0,5 sobre EE. UU.: va dentro de la misma pasada de precios por pais
(precios_pais.py con ese factor), que da el mismo resultado final que una pasada normal y otra de Latam, sin escribir
dos veces el precio inicial de una suscripcion sin aprobar.
"""
import json, pathlib, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import appstore as A, play as P, revenuecat as R, precios_pais as PP  # noqa: E402
from compra import A2, PLAY_LOCALE  # noqa: E402

DRUM, TILE = "com.baltajmn.drumwell", "com.baltajmn.tilewell"
LATAM = ("BRA", "MEX", "COL", "CHL", "PER")
TMP = pathlib.Path("/private/tmp/claude-501/-Users-baltajmn-AndroidStudioProjects/51e14079-aa9e-4f8b-8e70-b6069d5bf5aa/scratchpad")
# gemelo de A -> (producto B, EUR, USD)
SUBS = {"pro_monthly": ("pro_monthly_b", "2.99"), "pro_yearly": ("pro_yearly_b", "14.99")}
COMPRAS = {"pro_lifetime": ("pro_lifetime_b", "24.99"), "pro_lifetime_offer": ("pro_lifetime_offer_b", "14.99")}
PLAY_B = {"pro_monthly": ("monthly", "monthly-b", "2.99"), "pro_yearly": ("yearly", "yearly-b", "14.99")}
PLAY_COMPRAS = {"pro_lifetime": ("pro_lifetime_b", "24.99"), "pro_lifetime_offer": ("pro_lifetime_offer_b", "14.99")}


def maybe(path):
    try:
        return A.api("GET", path)
    except SystemExit as e:
        if "-> 404" in str(e):
            return None
        raise


class Latam:
    """Context: precios_pais con Latam a 0,5 mientras dentro."""
    def __enter__(self):
        self.old = dict(PP.F)
        PP.F.update({c: 0.5 for c in LATAM})
    def __exit__(self, *a):
        PP.F.clear(); PP.F.update(self.old)


def bajar(url_template, dest):
    u = url_template.replace("{w}", "1320").replace("{h}", "2868").replace("{f}", "png")
    dest.write_bytes(urllib.request.urlopen(u, timeout=120).read())
    return dest


def apple_suscripcion(bundle, twin, new, price, dry):
    app = A.app_of(bundle)["id"]
    tid = A._subscription_id(bundle, f"{bundle}.{twin}")
    t = A.api("GET", f"/v1/subscriptions/{tid}")["data"]["attributes"]
    texts = {l["attributes"]["locale"]: (l["attributes"]["name"], l["attributes"]["description"])
             for l in A.get_all(f"/v1/subscriptions/{tid}/subscriptionLocalizations")}
    gid = next(g["id"] for g in A.get_all(f"/v1/apps/{app}/subscriptionGroups"))
    group = A.get_all(f"/v1/subscriptionGroups/{gid}/subscriptionGroupLocalizations")[0]["attributes"]["name"]
    A.subscription(bundle, f"{bundle}.{new}", f"{t['name']} B", group, texts, price, dry, period=t["subscriptionPeriod"],
                   level=t["groupLevel"], usa_price=price)
    if dry:
        return
    sid = A._subscription_id(bundle, f"{bundle}.{new}")
    if not A.api("GET", f"/v1/subscriptions/{sid}/appStoreReviewScreenshot")["data"]:
        sc = A.api("GET", f"/v1/subscriptions/{tid}/appStoreReviewScreenshot")["data"]["attributes"]["imageAsset"]["templateUrl"]
        png = bajar(sc, TMP / f"{new}.png")
        A.captura_suscripcion(bundle, f"{bundle}.{new}", str(png))
    PP.SOLO = f"{bundle}.{new}"
    with Latam():
        PP.apple_suscripcion(next(s for s in A.get_all(f"/v1/subscriptionGroups/{gid}/subscriptions")
                                  if s["id"] == sid), dry)


def apple_compra(bundle, twin, new, price, dry):
    app = A.app_of(bundle)["id"]
    iaps = {p["attributes"]["productId"]: p for p in A.get_all(f"/v1/apps/{app}/inAppPurchasesV2?limit=50")}
    base, name = iaps[f"{bundle}.{twin}"], f"{bundle}.{new}"
    texts = A.purchase_texts(base["id"])
    iap = iaps.get(name)
    print(f"  App Store {name}: {'ya existe' if iap else 'se crea'}, {price} EUR / {price} USD, textos en {len(texts)} idiomas")
    if dry:
        return
    ba = base["attributes"]
    if not iap:
        iap = A.api("POST", "/v2/inAppPurchases", {"data": {"type": "inAppPurchases", "attributes": {
            "name": f"{A.api('GET', '/v2/inAppPurchases/' + base['id'])['data']['attributes']['name']} B", "productId": name,
            "inAppPurchaseType": "NON_CONSUMABLE", "familySharable": ba.get("familySharable", False),
            "reviewNote": ba.get("reviewNote")},
            "relationships": {"app": {"data": {"type": "apps", "id": app}}}}})["data"]
    pid = iap["id"]
    have = {l["attributes"]["locale"] for l in A.get_all(f"/v2/inAppPurchases/{pid}/inAppPurchaseLocalizations")}
    for loc, (n, d) in texts.items():
        if loc not in have:
            A.api("POST", "/v1/inAppPurchaseLocalizations", {"data": {"type": "inAppPurchaseLocalizations",
                  "attributes": {"locale": loc, "name": n, "description": d},
                  "relationships": {"inAppPurchaseV2": {"data": {"type": "inAppPurchases", "id": pid}}}}})
    if not maybe(f"/v2/inAppPurchases/{pid}/inAppPurchaseAvailability"):
        terr = [t["id"] for t in A.get_all("/v1/territories?limit=200") if t["id"] != "CHN"]
        A.api("POST", "/v1/inAppPurchaseAvailabilities", {"data": {"type": "inAppPurchaseAvailabilities",
              "attributes": {"availableInNewTerritories": True}, "relationships": {
                  "inAppPurchase": {"data": {"type": "inAppPurchases", "id": pid}},
                  "availableTerritories": {"data": [{"type": "territories", "id": t} for t in terr]}}}})
    set_precio_compra(pid, price, price)
    if not A.api("GET", f"/v2/inAppPurchases/{pid}/appStoreReviewScreenshot")["data"]:
        sc = A.api("GET", f"/v2/inAppPurchases/{base['id']}/appStoreReviewScreenshot")["data"]["attributes"]["imageAsset"]["templateUrl"]
        A.captura_compra(bundle, name, str(bajar(sc, TMP / f"{new}.png")))
    PP.SOLO = name
    with Latam():
        PP.apple_compra(iap, dry)


def set_precio_compra(pid, eur, usd):
    """Espana de base a `eur` y EE. UU. fijado a `usd`; el resto lo iguala Apple. Sustituye el calendario entero."""
    def point(territory, price):
        pts = A.get_all(f"/v2/inAppPurchases/{pid}/pricePoints?filter[territory]={territory}&limit=200")
        return next(x["id"] for x in pts if float(x["attributes"]["customerPrice"]) == float(price))
    prices = {"esp": point("ESP", eur), "usa": point("USA", usd)}
    A.api("POST", "/v1/inAppPurchasePriceSchedules", {
        "data": {"type": "inAppPurchasePriceSchedules", "relationships": {
            "inAppPurchase": {"data": {"type": "inAppPurchases", "id": pid}},
            "baseTerritory": {"data": {"type": "territories", "id": "ESP"}},
            "manualPrices": {"data": [{"type": "inAppPurchasePrices", "id": "${" + k + "}"} for k in prices]}}},
        "included": [{"type": "inAppPurchasePrices", "id": "${" + k + "}", "attributes": {"startDate": None},
                      "relationships": {
                          "inAppPurchaseV2": {"data": {"type": "inAppPurchases", "id": pid}},
                          "inAppPurchasePricePoint": {"data": {"type": "inAppPurchasePricePoints", "id": v}}}}
                     for k, v in prices.items()]})
    return point("ESP", eur)


def drumwell_apple(dry):
    for twin, (new, price) in SUBS.items():
        print(new)
        apple_suscripcion(DRUM, twin, new, price, dry)
    for twin, (new, price) in COMPRAS.items():
        print(new)
        apple_compra(DRUM, twin, new, price, dry)


# ---------------------------------------------------------------- Play

def play_prices(pkg, apple_eq, price, region_cfg_currency):
    """Precio por region de Play: la conversion de Play del precio antes de IVA, el de Apple donde cobran en la misma
    moneda, Espana al precio y EE. UU. al precio en dolares."""
    prices = P.convert(pkg, P.money(float(price) / 1.21, "EUR"))
    for t, (amount, currency) in apple_eq.items():
        r = A2.get(t)
        if r in prices and prices[r]["currencyCode"] == currency:
            prices[r] = P.money(amount, currency)
    prices["ES"] = P.money(price, "EUR")
    prices["US"] = P.money(price, "USD")
    return prices


def play_latam(pkg, prices):
    """Precios de Play tras precios_pais (tabla con Latam a 0,5)."""
    with Latam():
        return {**prices, **PP.play_plan(pkg, prices)}


def play_subs(dry):
    for twin, (old_bp, new_bp, price) in PLAY_B.items():
        s = P.call("GET", f"{P.API}{DRUM}/subscriptions/{twin}")
        ids = [b["basePlanId"] for b in s["basePlans"]]
        if new_bp in ids:
            print(f"  Play {twin}/{new_bp}: ya existe")
            continue
        bp = json.loads(json.dumps(next(b for b in s["basePlans"] if b["basePlanId"] == old_bp)))
        apple_eq = A.subscription_prices(DRUM, f"{DRUM}.{SUBS[twin][0]}", price) if not dry else {}
        if dry:   # el producto de Apple aun no existe: se mira con el gemelo de A al mismo precio de Espana
            apple_eq = {}
        prices = play_prices(DRUM, apple_eq, price, None)
        prices = play_latam(DRUM, prices)
        for r in bp["regionalConfigs"]:
            new = prices.get(r["regionCode"])
            if not new or new["currencyCode"] != r["price"]["currencyCode"]:
                sys.exit(f"{r['regionCode']}: Play cobra en {r['price']['currencyCode']} y el precio es {new}")
            r["price"] = new
        bp["basePlanId"] = new_bp
        bp.pop("state", None)
        if "otherRegionsConfig" in bp:
            bp["otherRegionsConfig"]["eurPrice"] = P.money(float(price) / 1.21, "EUR")
            bp["otherRegionsConfig"]["usdPrice"] = prices["US"]
        print(f"  Play {twin}/{new_bp}: ES {price} EUR, US {price} USD, {len(bp['regionalConfigs'])} regiones"
              f" (BR {prices['BR']['units']}, MX {prices['MX']['units']}, IN {prices['IN']['units']})")
        if dry:
            continue
        version = P.call("GET", f"{P.API}{DRUM}/oneTimeProducts")["oneTimeProducts"][0]["regionsVersion"]["version"]
        s["basePlans"].append(bp)
        P.call("PATCH", f"{P.API}{DRUM}/subscriptions/{twin}?updateMask=basePlans&regionsVersion.version={version}", s)
        P.call("POST", f"{P.API}{DRUM}/subscriptions/{twin}/basePlans/{new_bp}:activate", {})
        print(f"  Play {twin}/{new_bp}: creado y activo")


def play_compras(dry):
    for twin, (new, price) in PLAY_COMPRAS.items():
        try:
            o = P.call("GET", f"{P.API}{DRUM}/oneTimeProducts/{new}")
            print(f"  Play {new}: ya existe ({o['purchaseOptions'][0].get('state')})")
            continue
        except SystemExit as e:
            if "404" not in str(e):
                raise
        o = P.call("GET", f"{P.API}{DRUM}/oneTimeProducts/{twin}")
        po = next(x for x in o["purchaseOptions"] if x.get("state") == "ACTIVE")
        po.pop("state", None)
        apple_eq = {}
        if not dry:
            pid = A.purchase(DRUM, f"{DRUM}.{new}")
            pt = A.price_point(pid, price)
            apple_eq = A.equalized(pt)
        prices = play_latam(DRUM, play_prices(DRUM, apple_eq, price, None))
        for r in po["regionalPricingAndAvailabilityConfigs"]:
            n = prices.get(r["regionCode"])
            if not n or n["currencyCode"] != r["price"]["currencyCode"]:
                sys.exit(f"{r['regionCode']}: Play cobra en {r['price']['currencyCode']} y el precio es {n}")
            r["price"] = n
        po["newRegionsConfig"]["usdPrice"] = prices["US"]
        po["newRegionsConfig"]["eurPrice"] = P.money(float(price) / 1.21, "EUR")
        body = {**o, "productId": new, "purchaseOptions": [po]}
        print(f"  Play {new}: se crea, {len(po['regionalPricingAndAvailabilityConfigs'])} regiones, textos en {len(o['listings'])} idiomas")
        if dry:
            continue
        P.call("PATCH", f"{P.API}{DRUM}/onetimeproducts/{new}?allowMissing=true&updateMask=listings,purchaseOptions"
                        f"&regionsVersion.version={o['regionsVersion']['version']}", body)
        P.call("POST", f"{P.API}{DRUM}/oneTimeProducts/{new}/purchaseOptions:batchUpdateStates", {"requests": [
            {"activatePurchaseOptionRequest": {"packageName": DRUM, "productId": new, "purchaseOptionId": po["purchaseOptionId"]}}]})
        print(f"  Play {new}: creada y activa")


# ---------------------------------------------------------------- RevenueCat

def rc_drumwell(dry):
    key = "drumwell"
    p = R.items(key, "/projects")[0]["id"]
    apps = {a["id"]: a["type"] for a in R.items(key, f"/projects/{p}/apps")}
    products = R.items(key, f"/projects/{p}/products")

    def producto(app_id, ident, tipo, nombre):
        prod = next((x for x in products if x["app_id"] == app_id and x["store_identifier"] == ident), None)
        print(f"  RevenueCat {apps[app_id]}: {ident} {'ya existe' if prod else 'se crea'}")
        if not prod and not dry:
            prod = R.call(key, "POST", f"/projects/{p}/products", {"store_identifier": ident, "app_id": app_id,
                                                                    "type": tipo, "display_name": nombre})
            products.append(prod)
        return prod

    # package -> producto de cada tienda
    by_store = {"app_store": next(a for a, t in apps.items() if t == "app_store"),
                "play_store": next(a for a, t in apps.items() if t == "play_store")}
    B = {"$rc_monthly": (f"{DRUM}.pro_monthly_b", "pro_monthly:monthly-b", "subscription", "Pro monthly B"),
         "$rc_annual": (f"{DRUM}.pro_yearly_b", "pro_yearly:yearly-b", "subscription", "Pro yearly B"),
         "$rc_lifetime": (f"{DRUM}.pro_lifetime_b", "pro_lifetime_b", None, "Pro lifetime B"),
         "exit": (f"{DRUM}.pro_lifetime_offer_b", "pro_lifetime_offer_b", None, "Pro lifetime offer B")}
    ids = {}
    for pk, (ios, andr, tipo, nombre) in B.items():
        ids[pk] = []
        for store, ident in (("app_store", ios), ("play_store", andr)):
            t = tipo or ("non_consumable" if store == "app_store" else "one_time")
            prod = producto(by_store[store], ident, t, f"{nombre} ({store})")
            if prod:
                ids[pk].append(prod["id"])
    ent = next(e for e in R.items(key, f"/projects/{p}/entitlements") if e["lookup_key"] == "pro")
    allb = [i for v in ids.values() for i in v]
    if not dry:
        have = {x["id"] for x in R.items(key, f"/projects/{p}/entitlements/{ent['id']}/products")}
        new = [i for i in allb if i not in have]
        if new:
            R.call(key, "POST", f"/projects/{p}/entitlements/{ent['id']}/actions/attach_products", {"product_ids": new})
        print(f"  RevenueCat: {len(new)} productos B a `pro`")

    def paquete(off, lookup, nombre, position, prods):
        pack = next((k for k in R.items(key, f"/projects/{p}/offerings/{off['id']}/packages") if k["lookup_key"] == lookup), None)
        print(f"  oferta {off['lookup_key']}: paquete {lookup} {'ya existe' if pack else 'se crea'}")
        if dry:
            return
        pack = pack or R.call(key, "POST", f"/projects/{p}/offerings/{off['id']}/packages",
                              {"lookup_key": lookup, "display_name": nombre, "position": position})
        have = {x["product"]["product_id"] if "product" in x else x.get("product_id")
                for x in R.items(key, f"/projects/{p}/packages/{pack['id']}/products")}
        new = [i for i in prods if i not in have]
        if new:
            R.call(key, "POST", f"/projects/{p}/packages/{pack['id']}/actions/attach_products",
                   {"products": [{"product_id": i, "eligibility_criteria": "all"} for i in new]})

    offs = R.items(key, f"/projects/{p}/offerings")
    alto = next((o for o in offs if o["lookup_key"] == "alto"), None)
    if not alto and not dry:
        alto = R.call(key, "POST", f"/projects/{p}/offerings", {"lookup_key": "alto", "display_name": "Alto (B)"})
    print(f"  oferta alto: {'ya existe' if next((o for o in offs if o['lookup_key'] == 'alto'), None) else 'se crea'}")
    if alto:
        for i, (pk, nombre) in enumerate((("$rc_monthly", "Monthly"), ("$rc_annual", "Yearly"),
                                          ("$rc_lifetime", "Lifetime"), ("exit", "Exit offer")), 1):
            paquete(alto, pk, nombre, i, ids[pk])
    default = next(o for o in offs if o["lookup_key"] == "default")
    exit_a = [producto(by_store[s], i, None, "").get("id") for s, i in
              (("app_store", f"{DRUM}.pro_lifetime_offer"), ("play_store", "pro_lifetime_offer"))]
    paquete(default, "exit", "Exit offer", 4, exit_a)


# ---------------------------------------------------------------- Tilewell

# 14-12 tarde, usuario: "algo rebajados para ser nosotros la mejor opcion" (The Phonics App cobra 4,99 / 29,99).
TILE_PRECIOS = {"pro_monthly": "3.99", "pro_yearly": "24.99", "pro_lifetime": "39.99", "pro_lifetime_offer": "23.99"}


def quitar_programados(sid, dry):
    """Los precios de la suscripcion con fecha futura (la subida de la manana, desde el 16-12) se quitan antes de
    programar otros: Apple no deja dos para el mismo dia."""
    hoy = time.strftime("%Y-%m-%d")
    fut = [p for p in A.get_all(f"/v1/subscriptions/{sid}/prices?limit=200") if (p["attributes"].get("startDate") or "") > hoy]
    print(f"  {len(fut)} precios programados a quitar")
    if not dry:
        for p in fut:
            A.api("DELETE", f"/v1/subscriptionPrices/{p['id']}")


def tilewell_apple_sub(product, price, dry):
    """Precio nuevo de la suscripcion para quien se suscriba desde pasado manana: Espana y EE. UU. a `price` y en el resto
    de paises el de la tabla de precios por pais; quien ya paga conserva el suyo (preserveCurrentPrice)."""
    sid = A._subscription_id(TILE, product)
    quitar_programados(sid, dry)
    point = A._spain_point(sid, price)
    eq = A._equalized(point)
    prices = {"ESP": point, **{t: pp for t, (pp, _) in eq.items()}}
    prices["USA"] = A._spain_point(sid, price, "USA")
    cur = {t: float(v[1][0]) for t, v in eq.items() if v[1][1]}
    cur["USA"], cur["ESP"] = float(price), float(price)
    pts = PP._us_points(f"/v1/subscriptions/{sid}/pricePoints?filter[territory]=USA&limit=200")
    pais = PP.plan(float(price), cur, pts, lambda p: PP._eq(f"/v1/subscriptionPricePoints/{p}/equalizations?include=territory&limit=200"))
    prices.update({t: p for t, (p, _, _) in pais.items()})
    PP._show(f"{product} (nuevo)", pais)
    print(f"  {product}: {price} EUR/USD, {len(prices)} territorios")
    if dry:
        return
    start = time.strftime("%Y-%m-%d", time.localtime(time.time() + 2 * 86400))
    for t, pp in prices.items():
        A.api("POST", "/v1/subscriptionPrices", {"data": {"type": "subscriptionPrices", "attributes": {
            "startDate": start, "preserveCurrentPrice": True}, "relationships": {
            "subscription": {"data": {"type": "subscriptions", "id": sid}},
            "subscriptionPricePoint": {"data": {"type": "subscriptionPricePoints", "id": pp}},
            "territory": {"data": {"type": "territories", "id": t}}}}})
    print(f"  {product}: guardado en App Store desde {start}")


def tilewell_play_sub(product, bp, apple_product, price, dry):
    eq = {t: (a, c) for t, (a, c) in A.subscription_prices(TILE, apple_product, price).items()} if not dry else {}
    prices = play_prices(TILE, eq, price, None)
    prices = {**prices, **PP.play_plan(TILE, prices)}
    print(f"  Play {product}/{bp}: ES {price} EUR, US {price} USD")
    P.precio_suscripcion(TILE, product, bp, prices, dry)


def tilewell_play_compra(product, apple_pid, price, dry):
    eq = A.equalized(A.price_point(apple_pid, price)) if not dry else {}
    prices = play_prices(TILE, eq, price, None)
    prices = {**prices, **PP.play_plan(TILE, prices)}
    P.compra(TILE, product, prices, None, dry)


def tilewell(dry):
    T = TILE_PRECIOS
    for sub in ("pro_monthly", "pro_yearly"):
        tilewell_apple_sub(f"{TILE}.{sub}", T[sub], dry)
    for prod in ("pro_lifetime", "pro_lifetime_offer"):
        price = T[prod]
        pid = A.purchase(TILE, f"{TILE}.{prod}")
        print(f"  App Store {prod}: {price}")
        if not dry:
            set_precio_compra(pid, price, price)
            PP.apple_compra(A.api("GET", f"/v2/inAppPurchases/{pid}")["data"], dry)
    for sub, bp in (("pro_monthly", "monthly"), ("pro_yearly", "yearly")):
        tilewell_play_sub(sub, bp, f"{TILE}.{sub}", T[sub], dry)
    for prod in ("pro_lifetime", "pro_lifetime_offer"):
        tilewell_play_compra(prod, A.purchase(TILE, f"{TILE}.{prod}"), T[prod], dry)


if __name__ == "__main__":
    dry = "--dry" in sys.argv
    cmd = [x for x in sys.argv[1:] if not x.startswith("--")]
    {"drumwell-apple": drumwell_apple, "drumwell-play": lambda d: (play_subs(d), play_compras(d)),
     "drumwell-rc": rc_drumwell, "tilewell": tilewell}[cmd[0]](dry)
