#!/usr/bin/env python3
"""Checks that an app's store/ folder follows the family's contract, without touching any store.

    comprobar.py <repo>

The contract (README.md of BaltaJmn/ci): the same locales in the Play listing, the App Store listing
and the release notes, every text within its store's limit, the Play icon and English feature
graphic, and screenshots for both stores in at least English and Spanish. A text over the limit
shows up here and not in Play Console, with the save button dead and no reason given.
"""
import pathlib, re, struct, sys

PLAY = {"title": 30, "short": 80, "full": 4000}
# Guideline 2.3.7 (MoodTraker 1.9.0, 18-11-2026): "free" or a price in the App Store metadata is a rejection, and
# Apple asks for none in any field but the description; Play forbids it in the title. The Play short description
# too: it is the second field Play ranks on, and FlowTime's 19 ended in "Free." until 18-11-2026. "Ad-free" or "day off" are no price.
PRICE = re.compile(r"(?<![-\w])(free|gratis|gratu[iï]t\w*|grátis|kostenlos|umsonst|ücretsiz|bedava|darmo\w*|bezpłatn\w*"
                   r"|бесплатн\w*|безкоштовн\w*|miễn phí|percuma|मुफ्त|मुफ़्त|ฟรี|مجان\w*)(?![-\w])|無料|무료|免费|免費|[$€£¥₩₺₽]", re.I)
NO_PRICE = ("title", "short", "name", "subtitle", "keywords", "promo")
# Guideline 2.3.8 (Tilewell 1.17, 24-12-2026): "for kids" in the App Store name or subtitle, in any language, is a rejection for an
# app outside the Kids category (1.16 had passed with the same 19 names). Nor in the icon or the screenshots, which this cannot read.
KIDS = re.compile(r"\b(kids?|children|toddlers?|niñ[oa]s|nens|enfants?|crianças?|bambin[io]|kinder(en)?|dzieci|dět[ií]|det[ií]|djec[ua]"
                  r"|pentru copii|gyerek\w*|lapsille|f[oö]r barn|børn|anak|çocuk\w*|детей|детям|дітей|дітям|παιδι\w*)\b"
                  r"|ילדים|เด็ก|बच्च|子ども|子供|こども|キッズ|어린이|유아|儿童|兒童|幼儿|幼兒|孩子|أطفال|trẻ em|kanak-kanak", re.I)
# Keywords count characters, like every other field: App Store Connect took 87 Japanese characters (219 bytes)
# and 99 accented ones (119 bytes) on 17-11-2026. Counting bytes left CJK and Cyrillic fields at a third.
APPLE = {"name": 30, "subtitle": 30, "keywords": 100, "promo": 170, "description": 4000}
WHATSNEW = 500
SCREENSHOT_LOCALES = ("en-US", "es-ES")
SIZES = {"play/icon-512.png": (512, 512), "play/feature/en-US.png": (1024, 500)}
IPHONE = (1320, 2868)


def size(png):
    with open(png, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24]) if head[:8] == b"\x89PNG\r\n\x1a\n" else None


def check(repo):
    store, errors = pathlib.Path(repo) / "store", []
    locales = {}
    for kind, folder, files in (("Play", "listings", PLAY), ("App Store", "app-store", APPLE)):
        dirs = sorted(d for d in (store / folder).glob("*") if d.is_dir())
        locales[kind] = {d.name for d in dirs}
        for d in dirs:
            for name, top in files.items():
                p = d / f"{name}.txt"
                text = p.read_text(encoding="utf-8").strip() if p.exists() else ""
                n = len(text)
                if not text or n > top:
                    errors.append(f"{p.relative_to(store)}: {n}, el tope es {top}" if text else f"falta {p.relative_to(store)}")
                if name in NO_PRICE and (m := PRICE.search(text)):
                    errors.append(f"{p.relative_to(store)}: \"{m.group(0)}\" es precio, solo cabe en la descripcion (2.3.7)")
                if name in ("name", "subtitle") and (m := KIDS.search(text)):
                    errors.append(f"{p.relative_to(store)}: \"{m.group(0)}\" es de la categoria Kids (2.3.8)")
    notes = sorted((store / "whatsnew").glob("whatsnew-*"))
    locales["notas"] = {p.name.removeprefix("whatsnew-") for p in notes}
    # The generic notes of the weekly train (tren.py), for a week nobody touched store/whatsnew.
    generic = sorted((store / "whatsnew-generic").glob("whatsnew-*"))
    if generic:
        locales["notas genéricas"] = {p.name.removeprefix("whatsnew-") for p in generic}
    for p in notes + generic:
        n = len(p.read_text(encoding="utf-8").strip())
        if not n or n > WHATSNEW:
            errors.append(f"{p.relative_to(store)}: {n}, el tope es {WHATSNEW}")
    every = set().union(*locales.values())
    for kind, have in locales.items():
        if have != every:
            errors.append(f"{kind}: faltan {sorted(every - have)}")
    for rel, want in SIZES.items():
        p = store / rel
        if not p.exists() or size(p) != want:
            errors.append(f"{rel}: {size(p) if p.exists() else 'no existe'}, tiene que ser {want[0]}x{want[1]}")
    for shop in ("play", "iphone"):
        for loc in SCREENSHOT_LOCALES:
            pngs = sorted((store / "screenshots" / shop / loc).glob("*.png"))
            if len(pngs) < 2:
                errors.append(f"screenshots/{shop}/{loc}: {len(pngs)} capturas, mínimo 2")
            if shop == "iphone":
                errors += [f"{p.relative_to(store)}: {size(p)}, tiene que ser 1320x2868" for p in pngs if size(p) != IPHONE]
    for d in (store / "screenshots/play").glob("*"):
        if d.is_dir() and d.name not in every:
            errors.append(f"screenshots/play/{d.name}: idioma que no está en las fichas")
    return sorted(every), errors


if __name__ == "__main__":
    if sys.argv[1:] == ["--prueba"]:
        for t in ("gratis", "app free", "Grátis", "gratuïta", "ücretsiz", "za darmo", "бесплатно", "無料", "3,99 €", "$2"):
            assert PRICE.search(t), t
        for t in ("ad-free", "Day off", "free-form", "freedom", "gratitude", "registro,fotos"):
            assert not PRICE.search(t), t
        for t in ("Phonics for Kids", "Inglese per bambini", "Engelska för barn", "Αγγλικά για παιδιά", "Bahasa Inggris Anak", "สำหรับเด็ก", "Tiếng Anh cho trẻ em", "untuk kanak-kanak"):
            assert KIDS.search(t), t
        for t in ("Leggere in inglese", "Kinnor: Harp Tuner", "Shusher for Baby", "아이콘 숨기기", "Pole Barn Plans", "copii de rezervă"):
            assert not KIDS.search(t), t
        sys.exit(print("prueba: todo bien"))
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    locales, errors = check(sys.argv[1])
    for e in errors:
        print("ERROR", e)
    if errors:
        sys.exit(1)
    print(f"store/ cumple el contrato: {len(locales)} idiomas, {' '.join(locales)}")
