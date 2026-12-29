#!/usr/bin/env python3
"""Texto promocional de temporada en la version A LA VENTA de App Store (PATCH promotionalText, sin version ni revision).

    promo_temporada.py <repo> <bundle> <carpeta|normal> [--dry]

<carpeta> es store/app-store-temporada/<carpeta>/<idioma>/promo.txt; "normal" vuelve a store/app-store/<idioma>/promo.txt.
Idiomas sin fichero se saltan. Toca tambien la version en preparacion si la hay (para que no vuelva el texto viejo).
"""
import pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import appstore as a  # noqa: E402


def main():
    args = [x for x in sys.argv[1:] if x != "--dry"]
    dry = "--dry" in sys.argv
    repo, bundle, nombre = pathlib.Path(args[0]), args[1], args[2]
    base = repo / "store" / ("app-store" if nombre == "normal" else f"app-store-temporada/{nombre}")
    app = a.app_of(bundle)["id"]
    vs = a.get_all(f"/v1/apps/{app}/appStoreVersions?filter[platform]=IOS&filter[appStoreState]="
                   "READY_FOR_SALE,PREPARE_FOR_SUBMISSION,READY_FOR_REVIEW,WAITING_FOR_REVIEW,IN_REVIEW,DEVELOPER_REJECTED,REJECTED,METADATA_REJECTED,"
                   "PENDING_DEVELOPER_RELEASE,PENDING_APPLE_RELEASE")
    vivas = [v for v in vs if v["attributes"]["appStoreState"] == "READY_FOR_SALE"]
    # La API marca READY_FOR_SALE tambien las viejas: la que esta a la venta es la de numero mayor (el orden de la API no es fiable).
    vivas.sort(key=lambda v: [int(x) for x in re.findall(r'\d+', v['attributes']['versionString'])], reverse=True)
    vs = [v for v in vs if v not in vivas] + vivas[:1]
    for v in vs:
        print("version", v["attributes"]["versionString"], v["attributes"]["appStoreState"])
        locs = {l["attributes"]["locale"]: l for l in a.get_all(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")}
        for d in sorted(p for p in base.iterdir() if p.is_dir()):
            f = d / "promo.txt"
            if not f.exists():  # Allocute, Exertional y Lapmend lo llaman asi
                f = d / "promotional_text.txt"
            loc = a.asc_locale(d.name)
            if not f.exists() or loc not in locs:
                print(f"  {d.name}: sin fichero o sin idioma en la tienda, salto")
                continue
            txt = f.read_text(encoding="utf-8").strip()
            assert len(txt) <= 170, d.name
            cur = locs[loc]
            if cur["attributes"].get("promotionalText") == txt:
                continue
            print(f"  {d.name}: {'cambiaria' if dry else 'cambio'}")
            if not dry:
                a.api("PATCH", f"/v1/appStoreVersionLocalizations/{cur['id']}",
                      {"data": {"type": "appStoreVersionLocalizations", "id": cur["id"], "attributes": {"promotionalText": txt}}})


main()
