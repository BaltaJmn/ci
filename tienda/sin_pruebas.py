"""Quita todas las pruebas gratis de todas las apps (decision del usuario del 14-12-2026: "Si podemos quitar todas las
pruebas gratuitas mejor, de cualquier app, así nos quitamos de problemas y una casuística menos").

App Store: borra las ofertas introductorias FREE_TRIAL de todas las suscripciones de la cuenta.
Play: desactiva las ofertas de suscripcion activas que tienen una fase gratis (no se borran: se pueden reactivar).
Quien ya esta dentro de una prueba la termina igual. Los muros solo anuncian la prueba si la tienda la confirma
(ESTANDAR M6), asi que el texto de la prueba desaparece solo, sin version nueva.

Uso: sin_pruebas.py [--dry]
"""
import sys

import appstore as A
import play as P

# Play no lista las apps de la cuenta: las de docs/apps-tiendas.py mas el ultimo trozo de cada bundle de App Store.
PLAY_EXTRA = ["flowtime", "color", "habit", "mood", "bullet", "test4test", "sleeper"]


def apple(dry):
    bundles = []
    for app in A.get_all("/v1/apps?limit=200"):
        bundles.append(app["attributes"]["bundleId"])
        for g in A.get_all(f"/v1/apps/{app['id']}/subscriptionGroups?limit=200"):
            for s in A.get_all(f"/v1/subscriptionGroups/{g['id']}/subscriptions?limit=200"):
                trials = [o for o in A.get_all(f"/v1/subscriptions/{s['id']}/introductoryOffers?limit=200")
                          if o["attributes"].get("offerMode") == "FREE_TRIAL"]
                if not trials:
                    continue
                print(f"App Store {s['attributes']['productId']}: prueba en {len(trials)} territorios")
                if not dry:
                    for o in trials:
                        A.api("DELETE", f"/v1/subscriptionIntroductoryOffers/{o['id']}")
    return bundles


def free(offer):
    return any("free" in r for ph in offer.get("phases", [])
               for r in ph.get("regionalConfigs", []) + [ph.get("otherRegionsConfig") or {}])


def play(packages, dry):
    for pkg in packages:
        try:
            subs = P.call("GET", f"{P.API}{pkg}/subscriptions?pageSize=100").get("subscriptions", [])
        except SystemExit:
            continue  # no es nuestra en Play o no existe
        for s in subs:
            for bp in s.get("basePlans", []):
                url = f"{P.API}{pkg}/subscriptions/{s['productId']}/basePlans/{bp['basePlanId']}/offers"
                for o in P.call("GET", url).get("subscriptionOffers", []):
                    if o.get("state") != "ACTIVE" or not free(o):
                        continue
                    print(f"Play {pkg} {s['productId']}/{bp['basePlanId']}/{o['offerId']}: prueba activa")
                    if not dry:
                        P.call("POST", f"{url}/{o['offerId']}:deactivate", {})


if __name__ == "__main__":
    dry = "--dry" in sys.argv
    bundles = apple(dry)
    pkgs = sorted({b for b in bundles if b.startswith("com.baltajmn.")} | {f"com.baltajmn.{x}" for x in PLAY_EXTRA})
    play(pkgs, dry)
    print("(prueba en seco: nada cambiado)" if dry else "hecho")
