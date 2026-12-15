#!/usr/bin/env python3
"""A one-time purchase, the same in both stores: its texts and, if given, its price.

    compra.py <package> <Play product> <App Store product> [<price in Spain>] [--dry] [--solo-play]

Texts: the App Store ones (name and description in every language) are copied to the Play product,
so the purchase reads the same in both stores. App Store Connect is the source because its purchase
is the one App Review reads.

Price: in the App Store, Spain becomes the base territory at that price (VAT included) and Apple
equalizes the other territories. In Play, every region where Play charges the same currency as Apple
gets Apple's price; the rest (Play charges local currency where Apple charges dollars) get Play's own
conversion of the same price before tax. A buyer sees the same number in both stores wherever that
can be.

Subscription: `compra.py --suscripcion <package> <Play subscription> <App Store product> <price> <purchase product>
<traducciones.json> [--dry]` creates the monthly subscription (Play base plan `monthly`, App Store group
Pro, one month) at that price in both stores, with the same texts. The name and a suffix come from
the lifetime purchase's texts plus `traducciones.json` ({locale: {"suffix", "desc"}}). Existing products
are not touched.

New subscription price: `compra.py --precio-suscripcion <package> <Play subscription> <App Store product>
<price> [<Play base plan, default monthly>] [--dry]`, for new subscribers only (Play from now, App Store from tomorrow, the earliest Apple
takes), with the same equalization as above.

Yearly: `compra.py --anual <package> <Play subscription> <App Store product> <price> <monthly App Store product>
<trial days: 7 or 3> [--dry]` adds the yearly plan next to the monthly one, in both stores, with a free trial.

The bundle id is the package name, as in the whole family. `--dry` prints and changes nothing;
`--solo-play` leaves the App Store as it is (a purchase in review, whose notes quote its price).
"""
import json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import appstore, play  # noqa: E402

# Apple names territories in ISO 3166 alpha-3, Play in alpha-2.
A2 = dict(x.split(":") for x in """
AFG:AF AGO:AO AIA:AI ALB:AL ARE:AE ARG:AR ARM:AM ATG:AG AUS:AU AUT:AT AZE:AZ BEL:BE BEN:BJ BFA:BF
BGR:BG BHR:BH BHS:BS BIH:BA BLR:BY BLZ:BZ BMU:BM BOL:BO BRA:BR BRB:BB BRN:BN BTN:BT BWA:BW CAN:CA
CHE:CH CHL:CL CHN:CN CIV:CI CMR:CM COD:CD COG:CG COL:CO CPV:CV CRI:CR CYM:KY CYP:CY CZE:CZ DEU:DE
DMA:DM DNK:DK DOM:DO DZA:DZ ECU:EC EGY:EG ESP:ES EST:EE FIN:FI FJI:FJ FRA:FR FSM:FM GAB:GA GBR:GB
GEO:GE GHA:GH GMB:GM GNB:GW GRC:GR GRD:GD GTM:GT GUY:GY HKG:HK HND:HN HRV:HR HUN:HU IDN:ID IND:IN
IRL:IE IRQ:IQ ISL:IS ISR:IL ITA:IT JAM:JM JOR:JO JPN:JP KAZ:KZ KEN:KE KGZ:KG KHM:KH KNA:KN KOR:KR
KWT:KW LAO:LA LBN:LB LBR:LR LBY:LY LCA:LC LKA:LK LTU:LT LUX:LU LVA:LV MAC:MO MAR:MA MDA:MD MDG:MG
MDV:MV MEX:MX MKD:MK MLI:ML MLT:MT MMR:MM MNE:ME MNG:MN MOZ:MZ MRT:MR MSR:MS MUS:MU MWI:MW MYS:MY
NAM:NA NER:NE NGA:NG NIC:NI NLD:NL NOR:NO NPL:NP NRU:NR NZL:NZ OMN:OM PAK:PK PAN:PA PER:PE PHL:PH
PLW:PW PNG:PG POL:PL PRT:PT PRY:PY QAT:QA ROU:RO RUS:RU RWA:RW SAU:SA SEN:SN SGP:SG SLB:SB SLE:SL
SLV:SV SRB:RS STP:ST SUR:SR SVK:SK SVN:SI SWE:SE SWZ:SZ SYC:SC TCA:TC TCD:TD THA:TH TJK:TJ TKM:TM
TON:TO TTO:TT TUN:TN TUR:TR TWN:TW TZA:TZ UGA:UG UKR:UA URY:UY USA:US UZB:UZ VCT:VC VEN:VE VGB:VG
VNM:VN VUT:VU XKS:XK YEM:YE ZAF:ZA ZMB:ZM ZWE:ZW""".split())


def show(m):
    return f"{m['units']}.{m['nanos'] // 10**7:02d} {m['currencyCode']}"


# Apple drops the region where it has one language per country; Play always keeps it.
PLAY_LOCALE = {"hi": "hi-IN", "it": "it-IT", "ja": "ja-JP", "ko": "ko-KR", "pl": "pl-PL", "ru": "ru-RU", "tr": "tr-TR",
               "ar-SA": "ar", "es-MX": "es-419", "zh-Hans": "zh-CN", "zh-Hant": "zh-TW"}


def main(package, play_product, asc_product, price, dry, only_play):
    purchase = appstore.purchase(package, asc_product)
    texts = {PLAY_LOCALE.get(l, l): t for l, t in appstore.purchase_texts(purchase).items()}
    if not price:
        play.compra(package, play_product, None, texts, dry)
        return
    point = appstore.price_point(purchase, price)
    apple = appstore.equalized(point)
    apple["ESP"] = (price, "EUR")
    prices = play.convert(package, play.money(float(price) / 1.21, "EUR"))
    same = 0
    for t, (amount, currency) in apple.items():
        r = A2.get(t)
        if r in prices and prices[r]["currencyCode"] == currency:
            prices[r] = play.money(amount, currency)
            same += 1
    print(f"{package}: {price} EUR en España; {same} de {len(prices)} regiones de Play con el precio de Apple")
    for t in ("ESP", "DEU", "USA", "GBR", "JPN", "IND", "BRA", "MEX"):
        print(f"  {t}  App Store {apple[t][0]} {apple[t][1]:<4} Play {show(prices[A2[t]])}")
    play.compra(package, play_product, prices, texts, dry)
    if not dry and not only_play:
        appstore.set_price(purchase, point)
        print(f"  {asc_product}: precio guardado en App Store")


def suscripcion(package, play_product, asc_product, price, lifetime, translations, dry):
    base = appstore.purchase_texts(appstore.purchase(package, lifetime))
    texts = {}
    for loc, t in json.load(open(translations)).items():
        if loc in base:
            n = f"{base[loc][0]} {t['suffix']}"
            assert len(n) <= 30 and len(t["desc"]) <= 45, (loc, n, t["desc"])
            texts[loc] = (n, t["desc"])
    appstore.subscription(package, asc_product, f"{base['en-US'][0]} monthly", base["en-US"][0], texts, price, dry)
    prices = play.convert(package, play.money(float(price) / 1.21, "EUR"))
    if not dry:
        for t, (amount, currency) in appstore.subscription_prices(package, asc_product, price).items():
            r = A2.get(t)
            if r in prices and prices[r]["currencyCode"] == currency:
                prices[r] = play.money(amount, currency)
    prices["ES"] = play.money(price, "EUR")
    ptexts = {PLAY_LOCALE.get(l, l): t for l, t in texts.items()}
    play.suscripcion(package, play_product, "monthly", prices, ptexts, dry)


# The monthly subscription's own word for "monthly" in each locale, and the yearly one that replaces it.
YEARLY = {"monthly": "yearly", "mensual": "anual", "mensal": "anual", "mensile": "annuale", "mensuel": "annuel",
          "monatlich": "jährlich", "maandelijks": "jaarlijks", "miesięcznie": "rocznie", "aylık": "yıllık",
          "bulanan": "tahunan", "в месяц": "в год", "मासिक": "वार्षिक", "月額": "年額", "월간": "연간",
          "每月": "每年", "月度": "年度", "按月": "按年", "hàng tháng": "hàng năm", "شهري": "سنوي"}


def anual(package, play_product, asc_product, price, monthly, trial, dry):
    """The yearly subscription next to the monthly one, in both stores: App Store group Pro (level 2), Play
    subscription `play_product` with base plan `yearly`; Spain at `price` EUR and the United States at `price`
    USD; texts from the monthly subscription with its word for "monthly" turned into "yearly"; a free trial of
    `trial` days (App Store ONE_WEEK or THREE_DAYS, Play P7D or P3D) for new subscribers."""
    sid = appstore._subscription_id(package, monthly)
    texts = {}
    for l in appstore.get_all(f"/v1/subscriptions/{sid}/subscriptionLocalizations"):
        a = l["attributes"]
        word = next((w for w in YEARLY if w in a["name"]), None)
        if not word:
            print(f"  {a['locale']}: sin palabra de 'mensual' en {a['name']!r}, se queda fuera")
            continue
        texts[a["locale"]] = (a["name"].replace(word, YEARLY[word]), a["description"])
    group = texts["en-US"][0].replace(" yearly", "")   # only names group localizations that are missing
    appstore.subscription(package, asc_product, texts["en-US"][0], group, texts, price, dry, period="ONE_YEAR",
                          level=2, usa_price=price)
    apple = {"7": "ONE_WEEK", "3": "THREE_DAYS"}[trial]
    if dry:
        print(f"  {asc_product}: prueba {apple}; Play {play_product}/yearly con prueba P{trial}D")
        return
    appstore.intro_trial(package, asc_product, apple, dry)
    prices = play.convert(package, play.money(float(price) / 1.21, "EUR"))
    for t, (amount, currency) in appstore.subscription_prices(package, asc_product, price).items():
        r = A2.get(t)
        if r in prices and prices[r]["currencyCode"] == currency:
            prices[r] = play.money(amount, currency)
    anual_play(package, play_product, price, trial, dry, prices, {PLAY_LOCALE.get(l, l): t for l, t in texts.items()})


def anual_play(package, play_product, price, trial, dry, prices=None, texts=None, monthly="pro_monthly"):
    """The Play half of anual(), runnable while App Store Connect is down: without `texts` they come from the Play
    monthly subscription, without `prices` Play's own conversion of the Spanish price. anual() later finds the
    product and the offer already there and leaves them alone."""
    if texts is None:
        m = play.call("GET", f"{play.API}{package}/subscriptions/{monthly}")
        texts = {}
        for l in m["listings"]:
            word = next((w for w in YEARLY if w in l["title"]), None)
            if word:
                texts[l["languageCode"]] = (l["title"].replace(word, YEARLY[word]), l["description"])
            else:
                print(f"  {l['languageCode']}: sin palabra de 'mensual' en {l['title']!r}, se queda fuera")
    if prices is None:
        prices = play.convert(package, play.money(float(price) / 1.21, "EUR"))
    prices["ES"] = play.money(price, "EUR")
    prices["US"] = play.money(price, "USD")
    play.suscripcion(package, play_product, "yearly", prices, texts, dry, period="P1Y")
    if dry:
        return
    play.oferta_prueba(package, play_product, "yearly", f"P{trial}D", dry)


def precio_suscripcion(package, play_product, asc_product, price, dry, base_plan="monthly"):
    appstore.set_subscription_price(package, asc_product, price, dry)
    prices = play.convert(package, play.money(float(price) / 1.21, "EUR"))
    for t, (amount, currency) in appstore.subscription_prices(package, asc_product, price).items():
        r = A2.get(t)
        if r in prices and prices[r]["currencyCode"] == currency:
            prices[r] = play.money(amount, currency)
    play.precio_suscripcion(package, play_product, base_plan, prices, dry)


if __name__ == "__main__":
    if "--precio-suscripcion" in sys.argv:
        a = [x for x in sys.argv[1:] if not x.startswith("--")]
        precio_suscripcion(*a[:4], "--dry" in sys.argv, *a[4:5])
        sys.exit()
    if "--anual-play" in sys.argv:
        a = [x for x in sys.argv[1:] if not x.startswith("--")]
        anual_play(a[0], a[1], a[2], a[3], "--dry" in sys.argv)
        sys.exit()
    if "--anual" in sys.argv:
        a = [x for x in sys.argv[1:] if not x.startswith("--")]
        anual(a[0], a[1], a[2], a[3], a[4], a[5], "--dry" in sys.argv)
        sys.exit()
    if "--suscripcion" in sys.argv:
        a = [x for x in sys.argv[1:] if not x.startswith("--")]
        suscripcion(a[0], a[1], a[2], a[3], a[4], a[5], "--dry" in sys.argv)
        sys.exit()
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) not in (3, 4):
        sys.exit(__doc__)
    main(*a[:3], a[3] if len(a) == 4 else None, "--dry" in sys.argv, "--solo-play" in sys.argv)
