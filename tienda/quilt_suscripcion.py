#!/usr/bin/env python3
"""quilt_suscripcion.py estado | on | off: what Quilt 2.21 and later sell. `on` = year and month only; `off` = the usual plans.
It writes `pro` in the metadata of RevenueCat's current offering; older versions do not read it, so they never change."""
import sys
import revenuecat as R

p = R.items("quilt", "/projects")[0]["id"]
of = {o["lookup_key"]: o for o in R.items("quilt", f"/projects/{p}/offerings")}
ahora = next(o for o in of.values() if o["is_current"])
orden = sys.argv[1] if len(sys.argv) == 2 else sys.exit(__doc__)
if orden in ("on", "off"):
    k = {x["lookup_key"] for x in R.items("quilt", f"/projects/{p}/offerings/{of['suscripcion']['id']}/packages")}
    assert k == {"$rc_annual", "$rc_monthly"}, k
    meta = {a: b for a, b in (ahora.get("metadata") or {}).items() if a != "pro"}
    if orden == "on":
        meta["pro"] = "suscripcion"
    R.call("quilt", "POST", f"/projects/{p}/offerings/{ahora['id']}", {"display_name": ahora["display_name"], "metadata": meta})
    ahora = next(o for o in R.items("quilt", f"/projects/{p}/offerings") if o["is_current"])
    assert ((ahora.get("metadata") or {}).get("pro") == "suscripcion") == (orden == "on"), ahora
elif orden != "estado":
    sys.exit(__doc__)
print(ahora["lookup_key"], ahora.get("metadata"))
