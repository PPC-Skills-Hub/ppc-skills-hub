#!/usr/bin/env python3
"""
UTM setup pre Google Ads účet (štandard nástroja).

Čo robí:
  1. Skontroluje kolízie: tracking template / final URL suffix na úrovni účtu,
     kampaní, ad groups, skupín podkladov PMax, reklám a kľúčových slov (suffix na nižšej úrovni
     PREBIJE účtový; vlastný parameter `campaign` na skupine podkladov prebije {_campaign}).
  2. Nastaví účtový Final URL Suffix:
       utm_source=google&utm_medium=cpc&utm_campaign={_campaign}&utm_id={campaignid}
       &utm_term={keyword}{product_id}&utm_content={creative}&utm_source_platform=Google+Ads
     (utm_term: Search = kľúčové slovo, Shopping/PMax = ID kliknutého produktu). Účet s naším predchádzajúcim
     štandardom (PREVIOUS_SUFFIXES) aktualizuje bez --force-suffix. Pilot na Svetloshop SK overený v GA4 22. 10. 2026
     (PILOT_VERIFIED = True), nový suffix teda dostane každý účet; zmena účtu len po schválení používateľa.
  3. Synchronizuje custom parameter `campaign` ({_campaign}) na aktívnych
     kampaniach (ENABLED, experiment_type = BASE; s --include-paused aj PAUSED)
     = URI-enkódovaný aktuálny názov kampane **bez časti so stratégiou**
     (shop_conv_troas450_sk_ziarovky → shop_conv_sk_ziarovky, viď scripts/naming.py), aby zmena
     cieľa nemenila utm_campaign. Ostatné custom parametre zachová.
     Pozastavená kampaň dostane parameter pri ďalšom behu po zapnutí.

Kedy spúšťať:
  - pri onboardingu klienta (jednorazovo, s --apply),
  - po KAŽDOM vytvorení alebo premenovaní kampane (stačí --sync-only --apply),
  - pri weekly checku bez --apply ako kontrolu (vypíše rozdiely).

Použitie:
  python3 scripts/utm_setup.py --customer-id 1234567890              # náhľad (nič nemení)
  python3 scripts/utm_setup.py --customer-id 1234567890 --apply      # suffix + sync
  python3 scripts/utm_setup.py --customer-id 1234567890 --sync-only --apply  # len {_campaign}
  python3 scripts/utm_setup.py --customer-id 1234567890 --login-customer-id 1234567890  # účet pod iným MCC

Bezpečnosť:
  - Bez --apply nič nemení.
  - Pred zmenou uloží zálohu do ~/.claude/backups/utm/utm_backup_<cid>_<timestamp>.json (mimo repozitára)
  - Ak účet už má iný Final URL Suffix alebo tracking template, suffix nezmení
    (treba --force-suffix po manuálnej kontrole). Kolízie hľadá na úrovni kampane,
    ad group, reklamy aj kľúčového slova.
  - Ak sa {_campaign} nepodarí nastaviť na všetkých kampaniach, účtový suffix nenastaví
    (exit kód 2), aby niektoré kampane nemali prázdne utm_campaign.
  - Zmena URL parametrov nespôsobuje reset učenia ani novú kontrolu reklám.
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import json
import os
import sys
import time
from urllib.parse import quote

from google.ads.googleads.client import GoogleAdsClient
from google.api_core import protobuf_helpers

from naming import utm_name

# utm_term = {keyword}{product_id}: Search má kľúčové slovo a nemá produkt, Shopping a PMax naopak, takže v parametri
# je vždy len jedno z nich. Produkt kliknutý v Shoppingu/PMax potom GA4 vidí v sessionManualTerm (dopyt × produkt,
# scripts/shopping_query_product.py --mode clicks --product-param utm_term). Od 2026-10-19.
SUFFIX = ("utm_source=google&utm_medium=cpc&utm_campaign={_campaign}&utm_id={campaignid}"
          "&utm_term={keyword}{product_id}&utm_content={creative}&utm_source_platform=Google+Ads")
# Naše predchádzajúce štandardy: účet s nimi sa aktualizuje bez --force-suffix (nie je to cudzí suffix).
PREVIOUS_SUFFIXES = [
    "utm_source=google&utm_medium=cpc&utm_campaign={_campaign}&utm_id={campaignid}"
    "&utm_term={keyword}&utm_content={creative}&utm_source_platform=Google+Ads",   # do 2026-10-19
]
# Pilot {product_id}: pred overením dostali nový suffix len PILOT_ACCOUNTS, ostatné účty predchádzajúci štandard
# (inak len s --rollout). Overený v GA4 na Svetloshop SK 2026-10-22 (clients/svetloshop/log.md), odvtedy platí pre všetky účty.
PILOT_ACCOUNTS = {"1000403257"}   # Svetloshop SK, od 2026-10-19
PILOT_VERIFIED = True
PARAM_KEY = "campaign"


def target_suffix(customer_id: str, rollout: bool = False) -> str:
    """Suffix, ktorý má účet dostať: nový štandard na pilotnom účte, po overení pilotu alebo s --rollout,
    inak predchádzajúci (bez {product_id})."""
    if PILOT_VERIFIED or rollout or customer_id in PILOT_ACCOUNTS:
        return SUFFIX
    return PREVIOUS_SUFFIXES[0]
MAX_VALUE = 250


def get_client(login_customer_id):
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


def encode_name(name):
    # Rovnaké ako JS encodeURIComponent. Skracuje sa PRED enkódovaním po celých znakoch,
    # aby na konci neostala polovica %-sekvencie (napr. „č" = %C4%8D).
    out = ""
    for ch in name:
        part = quote(ch, safe="-_.!~*'()")
        if len(out) + len(part) > MAX_VALUE:
            break
        out += part
    return out


def campaign_param(name):
    """Hodnota custom parametra `campaign`: názov bez stratégie, URI-enkódovaný."""
    return encode_name(utm_name(name))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--customer-id", required=True, help="ID účtu bez pomlčiek")
    ap.add_argument("--apply", action="store_true", help="vykonať zmeny (bez neho len náhľad)")
    ap.add_argument("--sync-only", action="store_true", help="len synchronizovať {_campaign}, suffix nemeniť")
    ap.add_argument("--include-paused", action="store_true", help="synchronizovať aj PAUSED kampane")
    ap.add_argument("--force-suffix", action="store_true", help="prepísať existujúci iný účtový suffix")
    ap.add_argument("--rollout", action="store_true",
                    help="nový suffix s {product_id} aj pred overením pilotu (len po schválení používateľa)")
    ap.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"),
                    help="MCC, cez ktoré sa k účtu pristupuje (default: GOOGLE_ADS_CUSTOMER_ID = hlavné MCC)")
    args = ap.parse_args()
    cid = args.customer_id.replace("-", "")

    client = get_client(args.login_customer_id.replace("-", ""))
    ga = client.get_service("GoogleAdsService")
    q = lambda query: list(ga.search(customer_id=cid, query=query))

    # --- 1. Stav a kolízie -------------------------------------------------
    cust = q("SELECT customer.descriptive_name, customer.auto_tagging_enabled, "
             "customer.final_url_suffix, customer.tracking_url_template FROM customer")[0].customer
    print(f"Účet: {cust.descriptive_name} ({cid}) | auto-tagging: {cust.auto_tagging_enabled}")
    print(f"  účtový suffix:   {cust.final_url_suffix or '(prázdny)'}")
    print(f"  tracking tmpl:   {cust.tracking_url_template or '(prázdny)'}")
    if not cust.auto_tagging_enabled:
        print("  ⚠️  Auto-tagging je VYPNUTÝ – odporúčame zapnúť (GA4/Ads import konverzií).")

    camps = q("SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type, "
              "campaign.final_url_suffix, campaign.tracking_url_template, campaign.url_custom_parameters "
              "FROM campaign WHERE campaign.status IN (" + ("'ENABLED','PAUSED'" if args.include_paused else "'ENABLED'") + ") "
              "AND campaign.experiment_type = 'BASE'")
    conflicts = []
    for r in camps:
        c = r.campaign
        if c.final_url_suffix or c.tracking_url_template:
            conflicts.append(f"kampaň {c.name}: suffix='{c.final_url_suffix}' template='{c.tracking_url_template}'")
    for r in q("SELECT campaign.name, ad_group.name, ad_group.final_url_suffix, ad_group.tracking_url_template "
               "FROM ad_group WHERE ad_group.status != 'REMOVED' AND campaign.status != 'REMOVED'"):
        if r.ad_group.final_url_suffix or r.ad_group.tracking_url_template:
            conflicts.append(f"ad group {r.campaign.name} > {r.ad_group.name}: "
                             f"suffix='{r.ad_group.final_url_suffix}' template='{r.ad_group.tracking_url_template}'")
    # Nižšie úrovne: reklama a kľúčové slovo môžu mať vlastný suffix/template, ktorý tiež prebije účtový.
    for r in q("SELECT campaign.name, ad_group.name, ad_group_ad.ad.id, ad_group_ad.ad.final_url_suffix, "
               "ad_group_ad.ad.tracking_url_template FROM ad_group_ad "
               "WHERE ad_group_ad.status = 'ENABLED' AND campaign.status != 'REMOVED'"):
        ad = r.ad_group_ad.ad
        if ad.final_url_suffix or ad.tracking_url_template:
            conflicts.append(f"reklama {r.campaign.name} > {r.ad_group.name} > {ad.id}: "
                             f"suffix='{ad.final_url_suffix}' template='{ad.tracking_url_template}'")
    for r in q("SELECT campaign.name, ad_group.name, ad_group_criterion.keyword.text, "
               "ad_group_criterion.final_url_suffix, ad_group_criterion.tracking_url_template "
               "FROM ad_group_criterion WHERE ad_group_criterion.type = 'KEYWORD' "
               "AND ad_group_criterion.status = 'ENABLED' AND campaign.status != 'REMOVED'"):
        k = r.ad_group_criterion
        if k.final_url_suffix or k.tracking_url_template:
            conflicts.append(f"kľúčové slovo {r.campaign.name} > {r.ad_group.name} > {k.keyword.text}: "
                             f"suffix='{k.final_url_suffix}' template='{k.tracking_url_template}'")
    # Skupiny podkladov PMax (API v25.2, knižnica google-ads 33.0.0): suffix a template prebijú účtový, vlastný
    # parameter `campaign` prebije {_campaign} z kampane.
    for r in q("SELECT campaign.name, asset_group.name, asset_group.final_url_suffix, "
               "asset_group.tracking_url_template, asset_group.url_custom_parameters FROM asset_group "
               "WHERE asset_group.status != 'REMOVED' AND campaign.status != 'REMOVED'"):
        g = r.asset_group
        own_campaign = [p.value for p in g.url_custom_parameters if p.key == "campaign"]
        if g.final_url_suffix or g.tracking_url_template or own_campaign:
            conflicts.append(f"skupina podkladov {r.campaign.name} > {g.name}: suffix='{g.final_url_suffix}' "
                             f"template='{g.tracking_url_template}'"
                             + (f" vlastný {{_campaign}}='{own_campaign[0]}'" if own_campaign else ""))
    if conflicts:
        print("\n⚠️  Suffix/template na nižšej úrovni (prebije účtový – vyriešiť ručne):")
        for x in conflicts:
            print("   -", x)

    # --- 2. Plán zmien ------------------------------------------------------
    set_suffix = False
    target = target_suffix(cid, args.rollout)
    if not args.sync_only:
        if cust.final_url_suffix in (SUFFIX, target):
            print("\n✅ Účtový suffix je už nastavený podľa štandardu.")
            if target != SUFFIX:
                print("   ⏸  Nový suffix s {product_id} je v pilote na Svetloshop SK a čaká na overenie v GA4 (log Svetloshop SK,\n"
                      "      operations/terminy.csv). Tento účet ostáva na predchádzajúcom; po overení a schválení --rollout.")
        elif cust.final_url_suffix in PREVIOUS_SUFFIXES and not cust.tracking_url_template:
            set_suffix = True
            print(f"\n→ Účet má náš predchádzajúci štandard, aktualizujem na nový:\n   pred: {cust.final_url_suffix}"
                  f"\n   po:   {target}")
        elif cust.final_url_suffix and not args.force_suffix:
            print("\n⛔ Účet má INÝ suffix. Nemením ho – skontroluj a spusti s --force-suffix.")
        elif cust.tracking_url_template and not args.force_suffix:
            print("\n⛔ Účet má tracking template (napr. externý tracker). Suffix nenastavujem – over, či sa\n"
                  "   s ním nebije, a spusti s --force-suffix.")
        else:
            set_suffix = True
            print(f"\n→ Nastavím účtový suffix:\n   {target}")
            if target != SUFFIX:
                print("   (bez {product_id}: nový štandard čaká na overenie pilotu na Svetloshop SK)")

    param_changes = []
    for r in camps:
        c = r.campaign
        params = {p.key: p.value for p in c.url_custom_parameters}
        wanted = campaign_param(c.name)
        if params.get(PARAM_KEY) != wanted:
            param_changes.append((c, params, wanted))
    print(f"\n→ {{_campaign}} na zmenu: {len(param_changes)} z {len(camps)} kampaní")
    for c, params, wanted in param_changes:
        print(f"   [{c.status.name}] {c.name}: '{params.get(PARAM_KEY, '')}' → '{wanted}'")

    if not args.apply:
        print("\nNÁHĽAD – nič nebolo zmenené. Spusti s --apply.")
        return 0

    # --- 3. Záloha a zápis ---------------------------------------------------
    backup = {
        "customer": {"final_url_suffix": cust.final_url_suffix, "tracking_url_template": cust.tracking_url_template},
        "campaigns": [{"id": r.campaign.id, "name": r.campaign.name,
                       "params": [(p.key, p.value) for p in r.campaign.url_custom_parameters]} for r in camps],
    }
    bdir = os.path.expanduser("~/.claude/backups/utm")
    os.makedirs(bdir, exist_ok=True)
    bfile = os.path.join(bdir, f"utm_backup_{cid}_{time.strftime('%Y%m%d-%H%M%S')}.json")
    json.dump(backup, open(bfile, "w"), ensure_ascii=False, indent=1)
    print(f"\nZáloha: {bfile}")

    cs = client.get_service("CampaignService")
    partial = False
    if param_changes:
        ops = []
        for c, params, wanted in param_changes:
            op = client.get_type("CampaignOperation")
            upd = op.update
            upd.resource_name = cs.campaign_path(cid, c.id)
            merged = dict(params)
            merged[PARAM_KEY] = wanted
            for k, v in merged.items():
                p = client.get_type("CustomParameter")
                p.key, p.value = k, v
                upd.url_custom_parameters.append(p)
            op.update_mask.CopyFrom(protobuf_helpers.field_mask(None, upd._pb))
            ops.append(op)
        req = client.get_type("MutateCampaignsRequest")
        req.customer_id, req.partial_failure = cid, True
        req.operations.extend(ops)
        resp = cs.mutate_campaigns(request=req)
        ok = sum(1 for r in resp.results if r.resource_name)
        print(f"✅ {{_campaign}} nastavené: {ok}/{len(ops)}")
        if resp.partial_failure_error.code:
            print(f"⚠️  Čiastočné chyby (napr. Video/Demand Gen): {resp.partial_failure_error.message}")
        if ok < len(ops):
            partial = True

    if set_suffix and partial and not args.force_suffix:
        print("⛔ Účtový suffix NEnastavujem: niektorým kampaniam chýba {_campaign}, mali by prázdne utm_campaign.\n"
              "   Vyrieš chyby vyššie (alebo ich vedome akceptuj) a spusti znova, prípadne s --force-suffix.")
        set_suffix = False

    if set_suffix:
        op = client.get_type("CustomerOperation")
        op.update.resource_name = f"customers/{cid}"
        op.update.final_url_suffix = target
        op.update_mask.CopyFrom(protobuf_helpers.field_mask(None, op.update._pb))
        client.get_service("CustomerService").mutate_customer(customer_id=cid, operation=op)
        print("✅ Účtový suffix nastavený.")

    print("\nOver: náhľad reklamy v UI → URL obsahuje utm_campaign=<názov>. V GA4 netreba nič meniť: zdroj, médium "
          "a kampaň berie z gclid, UTM ukladá do manuálnych dimenzií (pri novom suffixe over na druhý deň "
          "sessionManualTerm: Shopping/PMax = ID produktu, Search = kľúčové slovo).")
    return 2 if partial else 0


if __name__ == "__main__":
    sys.exit(main())
