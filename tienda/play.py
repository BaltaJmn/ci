#!/usr/bin/env python3
"""Google Play from the terminal and from CI, the twin of appstore.py. The service account that
publishes comes from PLAY_SERVICE_ACCOUNT_JSON (its content, in CI) or ~/keys/play-service-account.json.
Nothing secret is printed. From the command line, production never starts here: that is the weekly train
(tren.py, which calls aab() itself) or a click in Play Console.

    play.py estado   <package>                                tracks, AABs and listing languages (read only)
    play.py ficha    <package> <repo> <web> [--dry]           listings, graphics, screenshots (phone and tablet) and contact
    play.py aab      <package> <aab> <track> <notes> [draft] [--dry]   AAB to internal, alpha or beta (production
                                                              only from the train); <notes> is a repo (its store/whatsnew)
                                                              or a folder of whatsnew-<locale> files
    play.py promover <package> <versionCode> [<repo> [--notas]] [--dry]   the alpha release with that code to production at
                                                              100%, with its notes (--notas: those of <repo> instead) and,
                                                              with <repo>, its whole listing (no contact details): the
                                                              train (tren.py) or by hand

Every write goes in one edit, which is atomic: either the whole listing changes or nothing does.
`--dry` builds the edit, has Play validate it and throws it away. A commit never cancels a review in
progress (changesInReviewBehavior=ERROR_IF_IN_REVIEW): Play's default does, and restarts it from zero.
It fails with CHANGES_ALREADY_IN_REVIEW instead; only promover(cancelar=True) overrides it, for the
train's own alpha release still in review.

The listing is one for every track, so it goes out with the production release that backs it, in the
same edit (aab and promover with `ficha_de`): Google reviews both together and nothing waits for the
review to end. Never with a test track: it would sell what production does not have yet. `ficha` alone
is for a listing change without a version (keywords), when nothing is in review.

The layout `ficha` reads is the one README.md of BaltaJmn/ci describes: store/listings/<locale>, store/play/icon-512.png,
store/play/feature/<locale>.png, store/screenshots/play/<locale>/*.png and, if it exists,
store/screenshots/tablet/<locale>/*.png. Purchases: compra.py,
which gives a purchase the same price and texts in both stores.
"""
import base64, hashlib, json, os, pathlib, re, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://androidpublisher.googleapis.com/androidpublisher/v3/applications/"
UPLOAD = "https://androidpublisher.googleapis.com/upload/androidpublisher/v3/applications/"
# The family's store contract: English is the default language in both stores, one contact address.
DEFAULT_LANGUAGE = "en-US"
CONTACT_EMAIL = "baltajmn@gmail.com"
_tok, _exp = None, 0


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _token():
    # Google's access token lasts an hour and a release-train run takes longer (2-11-2026: Quilt and MoodTraker got 401
    # an hour in), so it is renewed a few minutes before it expires, like appstore.py's.
    global _tok, _exp
    if _tok and time.time() < _exp - 300:
        return _tok
    raw = os.environ.get("PLAY_SERVICE_ACCOUNT_JSON") or pathlib.Path(
        os.path.expanduser("~/keys/play-service-account.json")).read_text()
    sa = json.loads(raw)
    now = int(time.time())
    h = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    c = _b64(json.dumps({"iss": sa["client_email"], "scope": "https://www.googleapis.com/auth/androidpublisher",
                         "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3600}).encode())
    # mkstemp creates the file 0600, and it is gone before this returns.
    with tempfile.NamedTemporaryFile("w", suffix=".pem") as key:
        key.write(sa["private_key"]); key.flush()
        sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key.name], input=f"{h}.{c}".encode(),
                             capture_output=True, check=True).stdout
    body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                   "assertion": f"{h}.{c}.{_b64(sig)}"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", body, timeout=60) as r:
        d = json.load(r)
    _tok, _exp = d["access_token"], now + int(d.get("expires_in", 3600))
    return _tok


def call(method, url, body=None, data=None, ctype="application/json"):
    if body is not None:
        data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + _token(), "Content-Type": ctype})
    # Play contesta 503 de vez en cuando (22-10-2026, al abrir la edicion del tren): dos reintentos.
    for intento in range(3):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                out = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code >= 500 and intento < 2:
                time.sleep(30 * (intento + 1)); continue
            raise SystemExit(f"{method} {url.split('/applications/')[-1]} -> {e.code}: "
                             f"{e.read().decode(errors='replace')[:800]}")
    return json.loads(out) if out else {}


class Edit:
    """An edit that is committed only if the block finishes, and deleted otherwise."""

    def __init__(self, package, dry=False, cancelar=False):
        self.base, self.up, self.dry, self.cancelar = API + package, UPLOAD + package, dry, cancelar

    def __enter__(self):
        self.id = call("POST", self.base + "/edits")["id"]
        self.url = f"{self.base}/edits/{self.id}"
        return self

    def __exit__(self, kind, *_):
        if kind is None and not self.dry:
            call("POST", f"{self.url}:commit?changesInReviewBehavior="
                         + ("CANCEL_IN_REVIEW_AND_SUBMIT" if self.cancelar else "ERROR_IF_IN_REVIEW"))
            print("  edición confirmada")
            return
        if kind is None:
            call("POST", f"{self.url}:validate")
            print("  Play la da por buena y se descarta: no se publica nada")
        call("DELETE", self.url)

    def image(self, language, kind, png):
        call("POST", f"{self.up}/edits/{self.id}/listings/{language}/{kind}?uploadType=media",
             data=png.read_bytes(), ctype="image/png")


def _read(p):
    return p.read_text(encoding="utf-8").strip()


def _dirs(p):
    return sorted(d for d in p.iterdir() if d.is_dir()) if p.is_dir() else []


def tracks(package):
    """{track: releases} as Play has them now. Production shows the release last sent, also while it
    is in review: whether it is live only shows in Play Console (Publishing overview)."""
    url = f"{API}{package}/edits/" + call("POST", API + package + "/edits")["id"]
    try:
        return {t["track"]: t.get("releases", []) for t in call("GET", url + "/tracks").get("tracks", [])}
    finally:
        call("DELETE", url)


def usados(package):
    """The highest versionCode Play ever received: it never takes one again, not even from a release
    that was discarded."""
    url = f"{API}{package}/edits/" + call("POST", API + package + "/edits")["id"]
    try:
        return max([int(b["versionCode"]) for b in call("GET", url + "/bundles").get("bundles", [])] or [0])
    finally:
        call("DELETE", url)


def estado(package):
    url = f"{API}{package}/edits/" + call("POST", API + package + "/edits")["id"]
    try:
        for t in call("GET", url + "/tracks").get("tracks", []):
            print(t["track"], [(r.get("status"), r.get("versionCodes"), r.get("name")) for r in t.get("releases", [])])
        print("AAB:", [b["versionCode"] for b in call("GET", url + "/bundles").get("bundles", [])])
        print("fichas:", [l["language"] for l in call("GET", url + "/listings").get("listings", [])])
        print("detalles:", call("GET", url + "/details"))
    finally:
        call("DELETE", url)


def _ficha(e, repo, imagenes=True, rama=None):
    """The repo's listing into an open edit: texts and, with `imagenes`, icon, graphics and screenshots.
    `rama`: the train brings a tag's listing, older than what was put by hand since (29-12-2026: Chroma's title went back
    to the old one); a text of the store that is already the one in `rama` stays."""
    store = pathlib.Path(repo) / "store"

    def texto(f, vivo):
        # resolve: es-419 is made of links to es-ES, and git would give the path instead of the text
        nuevo = rama and subprocess.run(["git", "-C", str(repo), "show", f"{rama}:store/{f.resolve().relative_to(store.resolve())}"],
                                        capture_output=True, text=True).stdout.strip()
        return vivo if vivo and vivo == nuevo else _read(f)

    puesta = {l["language"]: l for l in call("GET", f"{e.url}/listings").get("listings", [])}
    for d in _dirs(store / "listings"):
        viva = puesta.get(d.name, {})
        hay = viva.get("shortDescription")
        corta, larga = texto(d / "short.txt", hay), texto(d / "full.txt", viva.get("fullDescription"))
        # A season's text in the store stays: temporada.py puts it and takes it away. Every train of December 2026 erased it.
        # The title is never seasonal: it goes up (28-12-2026). ponytail: a change of full.txt in the middle of a season waits for its end
        if hay != corta and hay in [_read(t) for t in store.glob(f"temporada/*/{d.name}/short.txt")]:
            print(f"  {d.name}: de temporada, solo cambia el titulo")
            corta, larga = hay, viva.get("fullDescription", larga)
        call("PUT", f"{e.url}/listings/{d.name}", {
            "language": d.name, "title": texto(d / "title.txt", viva.get("title")),
            "shortDescription": corta, "fullDescription": larga})
        print(f"  {d.name}: textos")
    if not imagenes:
        return
    # Only what changed goes up, six sets at a time (29-12-2026: 40 of them took twenty minutes one by one), and the edit
    # is not committed unless Play gives back the same pictures in the same order.
    def dentro(j):
        return [i["sha1"] for i in call("GET", f"{e.url}/listings/{j[0]}/{j[1]}").get("images", [])] == \
               [hashlib.sha1(p.read_bytes()).hexdigest() for p in j[2]]

    def poner(j):
        idioma, clase, pngs = j
        if dentro(j):
            return f"  {idioma}: {clase}, ya estaba"
        call("DELETE", f"{e.url}/listings/{idioma}/{clase}")
        for png in pngs:
            e.image(idioma, clase, png)
        return f"  {idioma}: {clase}, {len(pngs)}"

    # Tablets (10") too, when the app has screenshots/tablet/<language>/.
    juegos = [(DEFAULT_LANGUAGE, "icon", [store / "play/icon-512.png"])]
    juegos += [(png.stem, "featureGraphic", [png]) for png in sorted((store / "play/feature").glob("*.png"))]
    juegos += [(d.name, clase, sorted(d.glob("*.png"))) for carpeta, clase in (("play", "phoneScreenshots"), ("tablet", "tenInchScreenshots"))
               for d in _dirs(store / "screenshots" / carpeta) if any(d.glob("*.png"))]
    with ThreadPoolExecutor(6) as hilos:
        for dicho in hilos.map(poner, juegos):
            print(dicho, flush=True)
        malos = [j[:2] for j, bien in zip(juegos, hilos.map(dentro, juegos)) if not bien]
    if malos:
        raise SystemExit(f"Play no devuelve las mismas imagenes: {malos}")


def ficha(package, repo, web, dry):
    with Edit(package, dry) as e:
        _ficha(e, repo)
        # PUT and not PATCH: anything not listed here (a phone number) comes off the listing.
        call("PUT", e.url + "/details", {"defaultLanguage": DEFAULT_LANGUAGE,
                                        "contactEmail": CONTACT_EMAIL, "contactWebsite": web})
        print(f"  detalles: {DEFAULT_LANGUAGE}, {CONTACT_EMAIL}, {web}")


def _notas(e, folder):
    """Release notes from a repo (its store/whatsnew) or a folder of whatsnew-<locale> files, in the languages of the listing: a
    locale added to store/ reaches the notes before its listing is uploaded (that one waits for a yes)."""
    d = pathlib.Path(folder)
    d = d / "store/whatsnew" if (d / "store/whatsnew").is_dir() else d
    listed = {l["language"] for l in call("GET", f"{e.url}/listings").get("listings", [])}
    notes = [{"language": f.name.removeprefix("whatsnew-"), "text": _read(f)} for f in sorted(d.glob("whatsnew-*"))]
    return [n for n in notes if n["language"] in listed]


def aab(package, path, track, notes, status="completed", dry=False, ficha_de=None, imagenes=False):
    with Edit(package, dry) as e:
        try:
            vc = call("POST", f"{e.up}/edits/{e.id}/bundles?uploadType=media", data=pathlib.Path(path).read_bytes(),
                      ctype="application/octet-stream")["versionCode"]
        except SystemExit as err:
            # Already in the library: it went to a test track first so the console could see its permissions and
            # show their declaration (Health Connect, 18-11-2026). Play names the code it refuses; that one is used.
            m = re.search(r"Version code (\d+) has already been used", str(err.code))
            if not m:
                raise
            vc = int(m.group(1))
        print(f"  AAB {'a validar, sin publicar' if dry else 'subido'}: versionCode {vc}")
        if ficha_de:  # production only, from the train: see the header
            _ficha(e, ficha_de, imagenes, "origin/main")
        notes = _notas(e, notes)
        call("PUT", f"{e.url}/tracks/{track}", {"track": track, "releases": [
            {"versionCodes": [str(vc)], "status": status, "releaseNotes": notes}]})
        print(f"  {'se prueba como' if dry else 'canal'} {track}, {status}, notas en {len(notes)} idiomas")


def promover(package, code, cancelar=False, dry=False, ficha_de=None, imagenes=False, notas=None):
    """The weekly train: the alpha release with versionCode `code` to production at 100%, with the same
    notes, without rebuilding. `cancelar`: only when what is in review is that same alpha release.
    `ficha_de`: that repo's listing in the same edit (see the header). `notas`: the notes of that repo and not those of alpha
    (the first public version, or notes corrected after the upload)."""
    with Edit(package, dry, cancelar) as e:
        rel = next((r for r in call("GET", e.url + "/tracks/alpha").get("releases", [])
                    if str(code) in r.get("versionCodes", [])), None)
        if not rel:
            raise SystemExit(f"{code} no está en alpha: el domingo no se subió")
        if ficha_de:
            _ficha(e, ficha_de, imagenes)
        new = {"versionCodes": [str(code)], "status": "completed",
               "releaseNotes": _notas(e, notas) if notas else rel.get("releaseNotes", [])}
        call("PUT", e.url + "/tracks/production", {"track": "production", "releases": [
            {**new, "name": rel["name"]} if rel.get("name") else new]})
        print(f"  producción: {code} al 100 %, notas en {len(new['releaseNotes'])} idiomas")


def money(amount, currency):
    units, _, cents = f"{float(amount):.2f}".partition(".")
    return {"currencyCode": currency, "units": units, "nanos": int(cents) * 10**7}


def convert(package, price):
    """Play's own conversion of a price before tax, rounded the way Play rounds each currency."""
    d = call("POST", API + package + "/pricing:convertRegionPrices", {"price": price})
    return {r: v["price"] for r, v in d["convertedRegionPrices"].items()}


def compra(package, product, prices, listings, dry):
    """`prices`: region code to tax-included price, in the currency Play uses in that region, for
    every region the product is sold in; nothing is sent unless all of them are there. `listings`:
    language to (title, description). Either can be None to leave it as it is."""
    p = call("GET", f"{API}{package}/oneTimeProducts/{product}")
    mask = []
    if listings:
        mask.append("listings")
        p["listings"] = [{"languageCode": l, "title": t, "description": d} for l, (t, d) in sorted(listings.items())]
        print(f"  {product}: textos en {len(listings)} idiomas, {' '.join(sorted(listings))}")
    if prices:
        mask.append("purchaseOptions")
    for po in p["purchaseOptions"] if prices else []:
        cfg = po["regionalPricingAndAvailabilityConfigs"]
        for r in cfg:
            new = prices.get(r["regionCode"])
            if not new or new["currencyCode"] != r["price"]["currencyCode"]:
                sys.exit(f"{r['regionCode']}: Play cobra en {r['price']['currencyCode']} y el precio es {new}")
            r["price"] = new
        # The price Play gives regions it opens in the future: before tax, like Play Console asks.
        if "newRegionsConfig" in po:
            es = float(prices["ES"]["units"]) + prices["ES"]["nanos"] / 1e9
            po["newRegionsConfig"]["eurPrice"] = money(es / 1.21, "EUR")
            po["newRegionsConfig"]["usdPrice"] = prices["US"]
        print(f"  {product}/{po['purchaseOptionId']}: ES {prices['ES']['units']}.{prices['ES']['nanos'] // 10**7:02d} EUR, "
              f"US {prices['US']['units']}.{prices['US']['nanos'] // 10**7:02d} USD, {len(cfg)} regiones")
    if dry or not mask:
        print("  --dry: no se cambia nada" if dry else "  nada que cambiar")
        return
    # Lowercase on purpose: the PATCH answers 404 to oneTimeProducts, which GET accepts.
    call("PATCH", f"{API}{package}/onetimeproducts/{product}?updateMask={','.join(mask)}"
                  f"&regionsVersion.version={p['regionsVersion']['version']}", p)
    print(f"  {product}: guardado en Play")


def suscripcion(package, product, base_plan, prices, listings, dry, period="P1M"):
    """An auto-renewing subscription (monthly unless `period`, ISO 8601) with one base plan. `prices` and `listings` as in compra().
    Created and its base plan activated if the product does not exist; an existing one is left alone."""
    ref = call("GET", f"{API}{package}/oneTimeProducts")["oneTimeProducts"][0]
    regions = [r["regionCode"] for r in ref["purchaseOptions"][0]["regionalPricingAndAvailabilityConfigs"]]
    version = ref["regionsVersion"]["version"]
    missing = [r for r in regions if r not in prices]
    if missing:
        sys.exit(f"Play no tiene precio convertido para {missing}")
    es = float(prices["ES"]["units"]) + prices["ES"]["nanos"] / 1e9
    body = {"packageName": package, "productId": product,
            "listings": [{"languageCode": l, "title": t, "description": d, "benefits": []}
                         for l, (t, d) in sorted(listings.items())],
            "basePlans": [{"basePlanId": base_plan,
                           "autoRenewingBasePlanType": {
                               "billingPeriodDuration": period, "gracePeriodDuration": "P7D",
                               "accountHoldDuration": "P30D", "resubscribeState": "RESUBSCRIBE_STATE_ACTIVE",
                               "prorationMode": "SUBSCRIPTION_PRORATION_MODE_CHARGE_ON_NEXT_BILLING_DATE",
                               "legacyCompatible": False},
                           "regionalConfigs": [{"regionCode": r, "price": prices[r], "newSubscriberAvailability": True}
                                               for r in regions],
                           "otherRegionsConfig": {"usdPrice": prices["US"], "eurPrice": money(es / 1.21, "EUR"),
                                                  "newSubscriberAvailability": True}}]}
    print(f"  {product}/{base_plan}: ES {prices['ES']['units']}.{prices['ES']['nanos'] // 10**7:02d} EUR, "
          f"{len(regions)} regiones, {len(listings)} idiomas")
    if dry:
        print("  --dry: no se crea nada")
        return
    existing = call("GET", f"{API}{package}/subscriptions").get("subscriptions", [])
    if any(x["productId"] == product for x in existing):
        print(f"  {product}: ya existe en Play, no se toca")
        return
    call("POST", f"{API}{package}/subscriptions?productId={product}&regionsVersion.version={version}", body)
    call("POST", f"{API}{package}/subscriptions/{product}/basePlans/{base_plan}:activate", {})
    print(f"  {product}: creada y activa en Play")


def oferta_prueba(package, product, base_plan, duration, dry, offer="free-trial"):
    """A free trial (`duration`, ISO 8601: P3D, P7D) on a base plan, for people who never subscribed to anything in the
    app, in every region of the base plan and the ones Play opens later. Left alone if the offer exists."""
    version = call("GET", f"{API}{package}/oneTimeProducts")["oneTimeProducts"][0]["regionsVersion"]["version"]
    s = call("GET", f"{API}{package}/subscriptions/{product}")
    bp = next(b for b in s["basePlans"] if b["basePlanId"] == base_plan)
    regions = [r["regionCode"] for r in bp["regionalConfigs"]]
    print(f"  {product}/{base_plan}: prueba {duration} en {len(regions)} regiones")
    if dry:
        return
    have = call("GET", f"{API}{package}/subscriptions/{product}/basePlans/{base_plan}/offers").get("subscriptionOffers", [])
    if any(o["offerId"] == offer for o in have):
        print(f"  {product}/{base_plan}/{offer}: ya existe, no se toca")
        return
    body = {"packageName": package, "productId": product, "basePlanId": base_plan, "offerId": offer,
            "phases": [{"recurrenceCount": 1, "duration": duration,
                        "regionalConfigs": [{"regionCode": r, "free": {}} for r in regions],
                        "otherRegionsConfig": {"free": {}}}],
            "targeting": {"acquisitionRule": {"scope": {"anySubscriptionInApp": {}}}},
            "regionalConfigs": [{"regionCode": r, "newSubscriberAvailability": True} for r in regions],
            "otherRegionsConfig": {"otherRegionsNewSubscriberAvailability": True}}
    call("POST", f"{API}{package}/subscriptions/{product}/basePlans/{base_plan}/offers?offerId={offer}"
                 f"&regionsVersion.version={version}", body)
    call("POST", f"{API}{package}/subscriptions/{product}/basePlans/{base_plan}/offers/{offer}:activate", {})
    print(f"  {product}/{base_plan}/{offer}: creada y activa")


def precio_suscripcion(package, product, base_plan, prices, dry):
    """New price of an existing base plan in every region it is sold in; `prices` as in compra(). Only
    new subscribers pay it: Play keeps the current ones on their old price."""
    version = call("GET", f"{API}{package}/oneTimeProducts")["oneTimeProducts"][0]["regionsVersion"]["version"]
    s = call("GET", f"{API}{package}/subscriptions/{product}")
    bp = next(b for b in s["basePlans"] if b["basePlanId"] == base_plan)
    for r in bp["regionalConfigs"]:
        new = prices.get(r["regionCode"])
        if not new or new["currencyCode"] != r["price"]["currencyCode"]:
            sys.exit(f"{r['regionCode']}: Play cobra en {r['price']['currencyCode']} y el precio es {new}")
        r["price"] = new
    if "otherRegionsConfig" in bp:
        es = float(prices["ES"]["units"]) + prices["ES"]["nanos"] / 1e9
        bp["otherRegionsConfig"]["eurPrice"] = money(es / 1.21, "EUR")
        bp["otherRegionsConfig"]["usdPrice"] = prices["US"]
    print(f"  {product}/{base_plan}: ES {prices['ES']['units']}.{prices['ES']['nanos'] // 10**7:02d} EUR, "
          f"US {prices['US']['units']}.{prices['US']['nanos'] // 10**7:02d} USD, {len(bp['regionalConfigs'])} regiones")
    if dry:
        print("  --dry: no se cambia nada")
        return
    call("PATCH", f"{API}{package}/subscriptions/{product}?updateMask=basePlans&regionsVersion.version={version}", s)
    print(f"  {product}: precio guardado en Play")


if __name__ == "__main__":
    dry = "--dry" in sys.argv
    a = [x for x in sys.argv[1:] if x not in ("--dry", "--notas")]
    if len(a) == 2 and a[0] == "estado":
        estado(a[1])
    elif len(a) == 4 and a[0] == "ficha":
        ficha(a[1], a[2], a[3], dry)
    elif len(a) in (5, 6) and a[0] == "aab":
        if a[3] not in ("internal", "alpha", "beta"):
            sys.exit(f"Canal {a[3]} no permitido: producción sale con el tren de los lunes (tren.py) o desde Play Console.")
        aab(a[1], a[2], a[3], a[4], "draft" if a[5:] == ["draft"] else "completed", dry)
    elif len(a) in (3, 4) and a[0] == "promover":
        promover(a[1], a[2], dry=dry, ficha_de=a[3] if len(a) == 4 else None, imagenes=True,
                 notas=a[3] if "--notas" in sys.argv and len(a) == 4 else None)
    else:
        print(__doc__)
