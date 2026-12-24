#!/usr/bin/env python3
"""Would a purchase work on Android? What RevenueCat serves to the app against what Google Play sells. Read only.

    compras_android.py <repo> [<repo> ...]      TilewellAndroid DrumwellAndroid ...

Run it before asking for production. It exists because on 24-12-2026 Globelet had no Google account in its RevenueCat
project: a buyer would have paid and Pro would have stayed locked, with no error anywhere. It checks that
  1. every package of every offering is an ACTIVE product in Play, and there is a current offering;
  2. every product on sale unlocks `pro`;
  3. the RevenueCat project has its Google account set, and that account can read the purchases of the app.
Exit code 1 if anything is wrong. The app's name in the Keychain is the last part of its package. Nothing secret is printed.
"""
import json, os, pathlib, re, sys, urllib.request

# Play is read here with RevenueCat's own read-only account, not the one that publishes: a 403 is what RevenueCat would get.
os.environ["PLAY_SERVICE_ACCOUNT_JSON"] = pathlib.Path("~/keys/revenuecat-play-service-account.json").expanduser().read_text()
import play, revenuecat


def codigo(repo, patron):
    root = pathlib.Path("~/AndroidStudioProjects").expanduser() / repo
    found = {m for f in root.rglob("*.kt*") if "build" not in f.relative_to(root).parts for m in re.findall(patron, f.read_text())}
    if len(found) != 1:
        raise SystemExit(f"{len(found)} resultados de {patron} en {repo}")
    return found.pop()


def sdk(key, path):
    """The same request the app makes, with its public key."""
    q = urllib.request.Request("https://api.revenuecat.com/v1" + path, headers={"Authorization": "Bearer " + key, "X-Platform": "android"})
    with urllib.request.urlopen(q, timeout=60) as r:
        return json.load(r)


def en_play(package):
    """{(product, base plan or None): (state, regions on sale, US price)}"""
    out, base = {}, play.API + package
    for s in play.call("GET", base + "/subscriptions").get("subscriptions", []):
        for b in s.get("basePlans", []):
            sale = {r["regionCode"]: r["price"] for r in b.get("regionalConfigs", []) if r.get("newSubscriberAvailability")}
            out[s["productId"], b["basePlanId"]] = b["state"], len(sale), sale.get("US")
    for p in play.call("GET", base + "/oneTimeProducts").get("oneTimeProducts", []):
        for o in p.get("purchaseOptions", []):
            sale = {r["regionCode"]: r["price"] for r in o["regionalPricingAndAvailabilityConfigs"] if r.get("availability") == "AVAILABLE"}
            if out.get((p["productId"], None), [""])[0] != "ACTIVE":
                out[p["productId"], None] = o["state"], len(sale), sale.get("US")
    return out


def fallos(sells, offerings, current, unlocks, account):
    """What would stop a purchase, in words. Pure, so that it can be tested."""
    bad = [f"{o}: {p}:{b} no esta activo en Play ({sells.get((p, b), ['no existe'])[0]})"
           for o, packs in offerings.items() for p, b in packs if sells.get((p, b), [""])[0] != "ACTIVE"]
    bad += [f"{p}:{b} se vende y no desbloquea pro" for (p, b), s in sells.items() if s[0] == "ACTIVE" and "pro" not in unlocks.get((p, b), [])]
    bad += [f"{p}:{b} no se vende en ningun pais" for (p, b), s in sells.items() if s[0] == "ACTIVE" and not s[1]]
    return bad + ([] if offerings.get(current) else ["RevenueCat no tiene oferta actual"]) + (
        [] if account else ["RevenueCat no tiene la cuenta de Google: se cobra y Pro no se abre (LEEME de ~/keys, RevenueCat)"])


def mira(repo):
    package, key = codigo(repo, r'applicationId *= *"([\w.]+)"'), codigo(repo, r"goog_[A-Za-z0-9]{10,}")
    sells = en_play(package)
    play.call("GET", play.API + package + "/purchases/voidedpurchases")     # stops here without permission to read purchases
    o = sdk(key, "/subscribers/preflight-check/offerings")
    offerings = {x["identifier"]: [(k["platform_product_identifier"], k.get("platform_product_plan_identifier")) for k in x["packages"]]
                 for x in o["offerings"]}
    unlocks = {(m["product_identifier"], m.get("base_plan_id")): m["entitlements"]
               for m in sdk(key, "/product_entitlement_mapping")["product_entitlement_mapping"].values()}
    app = package.split(".")[-1]
    account = [a["play_store"].get("play_service_account_credentials_configured")
               for p in revenuecat.items(app, "/projects") for a in revenuecat.items(app, f"/projects/{p['id']}/apps")
               if a["type"] == "play_store" and a["play_store"].get("package_name") == package]
    bad = fallos(sells, offerings, o.get("current_offering_id"), unlocks, account == [True])
    print(f"{'MAL ' if bad else 'bien'}  {package}")
    for (p, b), (state, n, us) in sells.items():
        price = f"{int(us.get('units', 0)) + us.get('nanos', 0) / 1e9:.2f} {us['currencyCode']}" if us else "sin precio en US"
        print(f"      {p}{':' + b if b else ''}  {state}  {n} paises  {price}")
    for f in bad:
        print("  !!  " + f)
    return not bad


def prueba():
    v = {("m", "a"): ("ACTIVE", 174, None), ("l", None): ("ACTIVE", 174, None), ("x", "a"): ("DRAFT", 0, None)}
    u = {("m", "a"): ["pro"], ("l", None): ["pro"]}
    assert fallos(v, {"default": [("m", "a"), ("l", None)]}, "default", u, True) == []
    assert len(fallos(v, {"default": [("m", "a")]}, "default", u, False)) == 1             # Globelet, 24-12
    assert len(fallos(v, {"default": [("x", "a"), ("no", None)]}, "default", u, True)) == 2
    assert len(fallos(v, {"default": [("m", "a")]}, None, {("m", "a"): ["pro"]}, True)) == 2


if __name__ == "__main__":
    prueba()
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.exit(0 if all([mira(r) for r in sys.argv[1:]]) else 1)
