#!/usr/bin/env python3
"""Google Play's data safety form ("Seguridad de los datos") of the Android apps, through the API.

    seguridad_datos.py <app>...|todas [--dry]

The API cannot read the form and each call replaces it whole, so every app declares everything here, not only what changes.
--dry prints what would be sent. seguridad_datos.csv is the blank file that Play Console exports. It opens no edit and does
not touch the listing, but Google reviews it: Play Console, Resumen de publicacion, says where it is. Tilewell is not here:
no ads, filled by hand and right.

Why each answer (read on 29-12-2026; the form is one for every version still served, so what one of them sends counts):
- AdMob collects and shares IP address, interactions, diagnostics with crash logs, and device identifiers, for advertising,
  analytics and fraud prevention: developers.google.com/admob/android/privacy/play-data-disclosure
- RevenueCat keeps the purchases, for the app and for analytics, under a random identifier of the installation (its page
  "Google Play's Data Safety"). It works for us, so that is collected and not shared; the same goes for Supabase and Firebase.
- The note someone may write when they cancel a plan (`cancel_note`) is optional user-generated content.
- A list of friends is "social graph information", which Google puts under contacts; the address book is never read.
- MoodTraker's shared mood is health info: its own privacy policy treats it as such. In Quilt, a habit ticked from Health
  Connect can be shared: the reading stays on the phone, but the tick says that the person exercised.
"""
import csv, io, pathlib, sys
import play

A, P, X, F, C = "PSL_ANALYTICS", "PSL_ADVERTISING", "PSL_FRAUD_PREVENTION_SECURITY", "PSL_APP_FUNCTIONALITY", "PSL_ACCOUNT_MANAGEMENT"
OPCIONAL = True
# type: (collected for, shared for, optional)
SDK = (A, P, X)
BASE = {"PSL_DEVICE_ID": ((F, *SDK), SDK), "PSL_APPROX_LOCATION": (SDK, SDK), "PSL_USER_INTERACTION": (SDK, SDK),
        "PSL_CRASH_LOGS": (SDK, SDK), "PSL_PERFORMANCE_DIAGNOSTICS": (SDK, SDK), "PSL_PURCHASE_HISTORY": ((F, A), ())}
NOTA = {"PSL_USER_GENERATED_CONTENT": ((A,), (), OPCIONAL)}
AMIGOS = {"PSL_NAME": ((F, C), (), OPCIONAL), "PSL_EMAIL": ((C,), (), OPCIONAL), "PSL_USER_ACCOUNT": ((F, C), (), OPCIONAL),
          "PSL_USER_GENERATED_CONTENT": ((F, A), (), OPCIONAL), "PSL_CONTACTS": ((F,), (), OPCIONAL)}
ACCIONES = {"PSL_OTHER_APP_ACTIVITY": ((F,), (), OPCIONAL)}  # hugs, ticks of a shared habit, a shared timer


def sin_cuenta(borrado, **mas):
    return {"tipos": {**BASE, **mas}, "borrado": borrado}


def con_cuenta(borrado, **mas):
    return {"tipos": {**BASE, **mas}, "borrado": borrado, "cuenta": borrado}


APPS = {
    **{a: sin_cuenta(f"https://{a}.baltajmn.dev/privacy/#rights", **NOTA) for a in (
        "bordona", "drumwell", "evenswing", "feltbar", "fuelle", "hogfiddle", "keywork", "kinnor", "pullrod", "roadchart", "tumbadora")},
    "globelet": sin_cuenta("https://globelet.baltajmn.dev/privacy/#rights"),
    "sleeper": sin_cuenta("https://sleeper.baltajmn.dev/delete.html"),
    "bullet": sin_cuenta("https://bullet.baltajmn.dev/"),
    "habit": con_cuenta("https://quilt.baltajmn.dev/delete.html", **AMIGOS, **ACCIONES, PSL_FITNESS=((F,), (), OPCIONAL)),
    "mood": con_cuenta("https://mood.baltajmn.dev/delete.html", **AMIGOS, **ACCIONES, PSL_HEALTH=((F,), (), OPCIONAL)),
    "color": con_cuenta("https://color.baltajmn.dev/delete", **AMIGOS, PSL_PHOTOS=((F,), (), OPCIONAL)),
    "flowtime": con_cuenta("https://flowtime.baltajmn.dev/delete.html", **{
        **AMIGOS, "PSL_NAME": ((F,), (), OPCIONAL), "PSL_EMAIL": ((F, C), (), OPCIONAL), **NOTA, **ACCIONES}),
    "test4test": con_cuenta("https://testers.baltajmn.dev/privacy#delete-account",
                            PSL_NAME=((F, C), ()), PSL_EMAIL=((F, C), ()), PSL_USER_ACCOUNT=((F, C), ()), PSL_PHOTOS=((F, C), ()),  # the Google picture
                            PSL_USER_INTERACTION=((F, *SDK), SDK), PSL_APPS_ON_DEVICE=((F,), ()),
                            PSL_DEVICE_ID=(SDK, SDK), PSL_PURCHASE_HISTORY=((F, A), (), OPCIONAL),  # RevenueCat only starts at the wall
                            PSL_USER_GENERATED_CONTENT=((F,), (), OPCIONAL)),
    "sweetpin": {"borrado": "https://sweetpin.baltajmn.dev/privacy/", "tipos": {  # no ads: nothing is shared
        "PSL_PURCHASE_HISTORY": ((F, A), ()), "PSL_DEVICE_ID": ((F, A, X), ()), "PSL_USER_INTERACTION": ((F, A), ()), "PSL_APPROX_LOCATION": ((A,), ()),
        "PSL_NAME": ((F,), (), OPCIONAL), "PSL_CONTACTS": ((F,), (), OPCIONAL), "PSL_OTHER_MESSAGES": ((F,), ()),
        "PSL_USER_GENERATED_CONTENT": ((F, A), (), OPCIONAL), "PSL_IN_APP_SEARCH_HISTORY": ((F,), (), OPCIONAL)}},
    "noventa": {"borrado": "https://noventa.baltajmn.dev/privacy/#borrar", "tipos": {  # only its track, which is optional: number, random id, days done, country, last opening
        "PSL_DEVICE_ID": ((F,), (), OPCIONAL), "PSL_USER_ACCOUNT": ((F,), (), OPCIONAL), "PSL_FITNESS": ((F,), (), OPCIONAL),
        "PSL_OTHER_PERSONAL": ((F,), (), OPCIONAL), "PSL_OTHER_APP_ACTIVITY": ((F,), (), OPCIONAL)}},
}


def respuestas(app):
    d = APPS[app]
    r = {("PSL_DATA_COLLECTION_COLLECTS_PERSONAL_DATA", ""): "true", ("PSL_DATA_COLLECTION_ENCRYPTED_IN_TRANSIT", ""): "true",
         ("PSL_SUPPORT_DATA_DELETION_BY_USER", "DATA_DELETION_YES"): "true", ("PSL_DATA_DELETION_URL", ""): d["borrado"]}
    if "cuenta" in d:  # Google or Apple sign-in
        r |= {("PSL_SUPPORTED_ACCOUNT_CREATION_METHODS", "PSL_ACM_OAUTH"): "true", ("PSL_ACCOUNT_DELETION_URL", ""): d["cuenta"]}
    else:
        r |= {("PSL_SUPPORTED_ACCOUNT_CREATION_METHODS", "PSL_ACM_NONE"): "true", ("PSL_HAS_OUTSIDE_APP_ACCOUNTS", ""): "false"}
    for t, (recogido, compartido, *op) in d["tipos"].items():
        u = f"PSL_DATA_USAGE_RESPONSES:{t}:"
        r |= {("*", t): "true", (u + "PSL_DATA_USAGE_COLLECTION_AND_SHARING", "PSL_DATA_USAGE_ONLY_COLLECTED"): "true",
              (u + "PSL_DATA_USAGE_EPHEMERAL", ""): "false",
              (u + "DATA_USAGE_USER_CONTROL", "PSL_DATA_USAGE_USER_CONTROL_" + ("OPTIONAL" if op else "REQUIRED")): "true",
              **{(u + "DATA_USAGE_COLLECTION_PURPOSE", x): "true" for x in recogido}, **{(u + "DATA_USAGE_SHARING_PURPOSE", x): "true" for x in compartido}}
        if compartido:
            r[u + "PSL_DATA_USAGE_COLLECTION_AND_SHARING", "PSL_DATA_USAGE_ONLY_SHARED"] = "true"
    return r


def formulario(app):
    filas = list(csv.reader(open(pathlib.Path(__file__).with_suffix(".csv"), encoding="utf-8-sig")))
    r = respuestas(app)
    for f in filas[1:]:
        f[2] = r.pop(("*", f[1]) if f[0].startswith("PSL_DATA_TYPES_") else (f[0], f[1]), "")
    assert not r, f"{app}: not in the form: {r}"  # a typo here would send less than it says
    return filas


if __name__ == "__main__":
    dry, apps = "--dry" in sys.argv, [a for a in sys.argv[1:] if a != "--dry"]
    if not apps or not set(apps) <= {*APPS, "todas"}:
        sys.exit(__doc__)
    for app in APPS if apps == ["todas"] else apps:
        filas = formulario(app)
        if dry:
            print(f"== {app}", *(" ".join(x for x in f[:3] if x != "true") for f in filas[1:] if f[2]), sep="\n")
            continue
        texto = io.StringIO()
        csv.writer(texto).writerows(filas)
        play.call("POST", f"{play.API}com.baltajmn.{app}/dataSafety", {"safetyLabels": texto.getvalue()})
        print(app, "enviado:", sum(1 for f in filas[1:] if f[2]), "respuestas")
