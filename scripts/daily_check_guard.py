"""
Denná kontrola: zásady, prístupy a stav účtu (pomocný modul pre scripts/daily_check.py)
=======================================================================================

ÚČEL
    Kontroly, ktoré strážia, či účet a jeho položky smú bežať a kto doň má prístup. Modul len číta; nálezy vracia
    ako slovníky {severity, kind, scope, message, short}, Alert z nich skladá daily_check.py.

      ASSET_DISAPPROVED   zamietnutý asset (odkaz na podstránku, popisok, akcia, obrázok…) pripojený na účet, bežiacu
                          kampaň, skupinu alebo skupinu podkladov PMax. STREDNÉ, bez e-mailu. Asset s tou istou
                          príčinou a stránkou ako zamietnutá reklama sa pripíše k nálezu AD_DISAPPROVED (jedna oprava).
      ASSET_LIMITED       asset beží s obmedzením (INFO).
      KEYWORD_LIMITED     kľúčové slovo schválené s obmedzením (INFO).
      ACCESS_CHANGE       oproti poslednej snímke pribudol používateľ, čakajúca pozvánka, aktívne manažérske prepojenie
                          alebo nastavenie fakturácie, alebo sa zmenila rola. VYSOKÉ; INFO, keď sú všetky nové položky
                          z `allowed_domains` / `allowed_managers` účtu; len odobratie STREDNÉ. Prvý beh snímku založí.
      URL_DOMAIN          cieľová URL bežiacej reklamy alebo šablóna sledovania (účet, kampaň, skupina, reklama) vedie
                          na doménu mimo domén klienta. VYSOKÉ pri doméne, ktorá v poslednej snímke nebola; STREDNÉ pri
                          prvom behu a pri trvajúcej doméne mimo zapísaných domén klienta.
      ACCOUNT_STATUS      účet nie je v stave ENABLED (pozastavený, zrušený, zatvorený). KRITICKÉ.
      BILLING_SETUP       účet so zapnutou kampaňou nemá schválené nastavenie fakturácie a včera nič neminul.
                          KRITICKÉ; ak míňal alebo nemá zapnutú kampaň, INFO.
      CAMPAIGN_BLOCKED    bežiaca kampaň podľa Googlu nemôže zobrazovať (bez skupín, bez reklám, pozastavené slová,
                          chýba cielenie polohy, chybne nastavený rozpočet alebo stratégia, chýba asset hovoru či
                          formulára…). VYSOKÉ. Rozpočet, učenie a nízku hľadanosť nehlási.
      AD_GROUP_BLOCKED    zapnutá skupina v bežiacej kampani nemôže zobrazovať (bez reklám, bez slov…). STREDNÉ,
                          jeden riadok na kampaň.

    Stav prístupov a domén sa drží v operations/daily-check/pristupy-stav.json (mimo gitu), lebo API históriu nemá.
    E-maily sa do stavu aj do nálezu ukladajú skrátené (začiatok + doména).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from urllib.parse import urlsplit

LIVE_CAMPAIGN = "campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'"

# ---------------------------------------------------------------------------------------------------------------
# Zásady: dôkaz, príčina, zoskupenie
# ---------------------------------------------------------------------------------------------------------------

BAD_APPROVAL = ("DISAPPROVED", "AREA_OF_INTEREST_ONLY")
LIMITED_APPROVAL = ("APPROVED_LIMITED",)
EVIDENCE_SHOWN = 3      # koľko dôkazov a položiek vypísať v jednom riadku
ASSET_KIND_SK = {
    "SITELINK": "odkaz na podstránku", "CALLOUT": "popisok", "STRUCTURED_SNIPPET": "štruktúrovaný úryvok",
    "PROMOTION": "akcia", "PRICE": "cena", "CALL": "telefonát", "LEAD_FORM": "formulár", "AD_IMAGE": "obrázok",
    "IMAGE": "obrázok", "MARKETING_IMAGE": "obrázok", "SQUARE_MARKETING_IMAGE": "obrázok", "LOGO": "logo",
    "BUSINESS_LOGO": "logo", "BUSINESS_NAME": "názov firmy", "HEADLINE": "nadpis", "LONG_HEADLINE": "dlhý nadpis",
    "DESCRIPTION": "popis", "YOUTUBE_VIDEO": "video", "MOBILE_APP": "aplikácia", "HOTEL_CALLOUT": "popisok",
}


def page_key(url: str) -> str:
    """Stránka bez schémy, www, query a koncového lomítka: tá istá stránka v reklame a v assete dá ten istý kľúč."""
    if not url:
        return ""
    parts = urlsplit(url.split("{", 1)[0] if "://" in url else "https://" + url)
    host = parts.netloc.lower().split(":")[0].removeprefix("www.")
    return (host + parts.path.rstrip("/")) if host else ""


def entry_evidence(entry_pb) -> list[str]:
    """Dôkazy a obmedzenia jednej položky policy_topic_entries (protobuf) ako krátke texty.

    Google ich často nevracia (prázdny objekt); vtedy je zoznam prázdny a príčinu nesie stránka alebo text položky."""
    out: list[str] = []
    for ev in getattr(entry_pb, "evidences", []):
        kind = ev.WhichOneof("value") if hasattr(ev, "WhichOneof") else None
        if kind == "text_list":
            out += [f"text „{t}“" for t in ev.text_list.texts]
        elif kind == "website_list":
            out += [f"web {w}" for w in ev.website_list.websites]
        elif kind == "destination_text_list":
            out += [f"text na stránke „{t}“" for t in ev.destination_text_list.destination_texts]
        elif kind == "destination_not_working":
            d = ev.destination_not_working
            why = d.dns_error_name if d.WhichOneof("reason") == "dns_error_name" else (
                f"HTTP {d.http_error_code}" if d.WhichOneof("reason") == "http_error_code" else "")
            out.append(" ".join(x for x in ("stránka", d.expanded_url, why) if x))
        elif kind == "destination_mismatch":
            out.append("nesúlad cieľových URL")
        elif kind == "language_code":
            out.append(f"jazyk {ev.language_code}")
    for co in getattr(entry_pb, "constraints", []):
        kind = co.WhichOneof("value") if hasattr(co, "WhichOneof") else None
        if kind == "country_constraint_list":
            out.append(f"obmedzenie v {co.country_constraint_list.total_targeted_countries} cielených krajinách")
        elif kind == "reseller_constraint":
            out.append("obmedzenie pre predajcov (reseller)")
        elif kind in ("certificate_missing_in_country_list", "certificate_domain_mismatch_in_country_list"):
            out.append("chýba certifikát pre krajinu alebo doménu")
    return list(dict.fromkeys(out))


def policy_item(what: str, label: str, campaign: str, status: str, entries_pb, url: str = "") -> dict:
    """Jedna položka so zásadou: what = „reklama“, „asset: popisok“…; url = cieľová stránka položky."""
    topics = sorted({e.topic for e in entries_pb if e.topic})
    evidence: list[str] = []
    for e in entries_pb:
        evidence += entry_evidence(e)
    return {"what": what, "label": label, "campaign": campaign, "status": status, "topics": topics,
            "evidence": list(dict.fromkeys(evidence)), "url": url}


def cause_key(item: dict) -> tuple[str, str]:
    """Príčina = témy zásady + stránka. Stránka sa do príčiny počíta, len keď téma hovorí o cieľovej stránke
    alebo ju Google uviedol v dôkaze; inak by sa dve rôzne textové chyby na tej istej stránke spojili omylom."""
    topics = ", ".join(item["topics"]) or "bez uvedeného dôvodu"
    page = ""
    for ev in item["evidence"]:
        if ev.startswith("stránka "):
            page = page_key(ev.split()[1]) if len(ev.split()) > 1 else ""
            break
    if not page and any("DESTINATION" in t or "URL" in t for t in item["topics"]):
        page = page_key(item["url"])
    return topics, page


def group_causes(items: list[dict]) -> list[dict]:
    """Položky s tou istou príčinou do jedného riadku: [{"key", "topics", "page", "items", "evidence"}]."""
    groups: dict[tuple[str, str], dict] = {}
    for it in items:
        key = cause_key(it)
        g = groups.setdefault(key, {"key": key, "topics": key[0], "page": key[1], "items": [], "evidence": []})
        g["items"].append(it)
        for ev in it["evidence"]:
            if ev not in g["evidence"]:
                g["evidence"].append(ev)
    return sorted(groups.values(), key=lambda g: (-len(g["items"]), g["topics"]))


def cause_text(group: dict, with_items: bool = True) -> str:
    """„DESTINATION_NOT_WORKING, stránka notebookbazar.sk/pages/x (reklama „…“, asset: akcia „…“)“."""
    txt = group["topics"]
    if group["page"]:
        txt += f", stránka {group['page']}"
    extra = [e for e in group["evidence"] if not e.startswith("stránka ")][:EVIDENCE_SHOWN]
    if extra:
        txt += f" [{'; '.join(extra)}]"
    if with_items:
        names = [f"{i['what']} „{i['label']}“" if i["label"] else i["what"] for i in group["items"]]
        shown = list(dict.fromkeys(names))[:EVIDENCE_SHOWN]
        more = len(group["items"]) - len(shown)
        txt += f" ({', '.join(shown)}" + (f" a ďalších {more}" if more > 0 else "") + ")"
    return txt


def split_shared_causes(asset_items: list[dict], ad_items: list[dict]) -> tuple[dict, list[dict]]:
    """Assety, ktoré majú tú istú príčinu ako zamietnutá reklama, sa nehlásia zvlášť.

    Vracia ({kampaň reklamy: [asset, …]}, [ostatné assety])."""
    ad_causes: dict[tuple[str, str], str] = {}
    for ad in ad_items:
        key = cause_key(ad)
        if key[1]:                                   # spájame len cez stránku; rovnaká téma bez stránky nestačí
            ad_causes.setdefault(key, ad["campaign"])
    shared: dict[str, list[dict]] = defaultdict(list)
    rest = []
    for a in asset_items:
        camp = ad_causes.get(cause_key(a))
        if camp is not None and a["status"] in BAD_APPROVAL:
            shared[camp].append(a)
        else:
            rest.append(a)
    return dict(shared), rest


def asset_alerts(asset_items: list[dict]) -> list[dict]:
    """ASSET_DISAPPROVED (STREDNÉ) a ASSET_LIMITED (INFO), jeden riadok na príčinu."""
    out = []
    for statuses, severity, kind, verb, short in (
            (BAD_APPROVAL, "STREDNÉ", "ASSET_DISAPPROVED", "Zamietnutý asset", "zamietnutý asset"),
            (LIMITED_APPROVAL, "INFO", "ASSET_LIMITED", "Asset beží s obmedzením", "asset s obmedzením")):
        for g in group_causes([a for a in asset_items if a["status"] in statuses]):
            where = sorted({i["campaign"] for i in g["items"]})
            scope = where[0] if len(where) == 1 else "účet"
            places = "" if len(where) == 1 else f" Pripojené: {', '.join(where[:4])}{' …' if len(where) > 4 else ''}."
            fix = (" Oprav alebo nahraď stránku, potom asset upraviť alebo odstrániť." if g["page"]
                   else " Uprav text assetu alebo ho nahraď; zamietnutý asset sa nezobrazuje.") \
                if kind == "ASSET_DISAPPROVED" else ""
            n = len(g["items"])
            out.append({"severity": severity, "kind": kind, "scope": scope,
                        "message": f"{verb}{f' ({n}×)' if n > 1 else ''}: {cause_text(g)}.{places}{fix}",
                        "short": short})
    return out


def asset_label(asset) -> str:
    """Text, podľa ktorého človek asset v rozhraní nájde."""
    for value in (asset.sitelink_asset.link_text, asset.callout_asset.callout_text,
                  asset.promotion_asset.promotion_target, asset.structured_snippet_asset.header,
                  asset.text_asset.text, asset.name):
        if value:
            return str(value)[:60]
    return f"ID {asset.id}"


def fetch_asset_policy(ga_service, customer_id: str, prefix: str | None = None) -> list[dict]:
    """Assety so zásadou (zamietnuté, obmedzené) na živých prepojeniach: účet, bežiaca kampaň, zapnutá skupina
    a skupina podkladov PMax. Ten istý asset na viacerých miestach sa vráti raz za každé miesto (kampaň)."""
    asset_fields = ("asset.id, asset.name, asset.type, asset.final_urls, asset.sitelink_asset.link_text, "
                    "asset.callout_asset.callout_text, asset.promotion_asset.promotion_target, "
                    "asset.structured_snippet_asset.header, asset.text_asset.text, "
                    "asset.policy_summary.approval_status, asset.policy_summary.policy_topic_entries")
    bad = "asset.policy_summary.approval_status IN ('DISAPPROVED', 'AREA_OF_INTEREST_ONLY', 'APPROVED_LIMITED')"
    sources = (
        ("customer_asset", "", ""),
        ("campaign_asset", "campaign.name, campaign.status, campaign.experiment_type, ", f"{LIVE_CAMPAIGN} AND "),
        ("ad_group_asset", "campaign.name, campaign.status, campaign.experiment_type, ad_group.status, ",
         f"{LIVE_CAMPAIGN} AND ad_group.status = 'ENABLED' AND "),
    )
    items, seen = [], set()
    for res, select, where in sources:
        query = (f"SELECT {select}{res}.field_type, {res}.status, {asset_fields} FROM {res} "
                 f"WHERE {where}{res}.status = 'ENABLED' AND {bad}")
        for row in ga_service.search(customer_id=customer_id, query=query):
            campaign = "účet" if res == "customer_asset" else row.campaign.name
            if prefix and res != "customer_asset" and not campaign.startswith(prefix):
                continue
            if (row.asset.id, campaign) in seen:
                continue
            seen.add((row.asset.id, campaign))
            field = getattr(row, res).field_type.name
            entries = type(row.asset).pb(row.asset).policy_summary.policy_topic_entries
            items.append(policy_item(f"asset: {ASSET_KIND_SK.get(field, field.lower())}", asset_label(row.asset),
                                     campaign, row.asset.policy_summary.approval_status.name, entries,
                                     next(iter(row.asset.final_urls), "")))
    # PMax: zásada je na prepojení so skupinou podkladov, nie na assete
    query = (f"SELECT campaign.name, campaign.status, campaign.experiment_type, asset_group.name, asset_group.status, "
             f"asset_group_asset.field_type, asset_group_asset.status, asset.id, asset.name, asset.text_asset.text, "
             f"asset_group_asset.policy_summary.approval_status, asset_group_asset.policy_summary.policy_topic_entries "
             f"FROM asset_group_asset WHERE {LIVE_CAMPAIGN} AND asset_group.status = 'ENABLED' "
             f"AND asset_group_asset.status = 'ENABLED' AND asset_group_asset.policy_summary.approval_status "
             f"IN ('DISAPPROVED', 'AREA_OF_INTEREST_ONLY', 'APPROVED_LIMITED')")
    for row in ga_service.search(customer_id=customer_id, query=query):
        campaign = row.campaign.name
        if (prefix and not campaign.startswith(prefix)) or (row.asset.id, campaign) in seen:
            continue
        seen.add((row.asset.id, campaign))
        link = row.asset_group_asset
        field = link.field_type.name
        items.append(policy_item(f"asset PMax: {ASSET_KIND_SK.get(field, field.lower())}",
                                 str(row.asset.text_asset.text or row.asset.name or f"ID {row.asset.id}")[:60],
                                 campaign, link.policy_summary.approval_status.name,
                                 type(link).pb(link).policy_summary.policy_topic_entries))
    return items


# ---------------------------------------------------------------------------------------------------------------
# Prístupy: snímka a rozdiel
# ---------------------------------------------------------------------------------------------------------------

def mask_email(email: str) -> str:
    """„pa…@gmail.com“: do stavu ani do nálezu nejde celá adresa."""
    if "@" not in (email or ""):
        return "neznámy"
    local, domain = email.rsplit("@", 1)
    return f"{local[:2]}…@{domain.lower()}"


def fetch_access(ga_service, customer_id: str) -> dict:
    """Dnešný stav prístupov: používatelia, pozvánky, manažérske prepojenia a nastavenia fakturácie."""
    snap = {"users": {}, "invitations": {}, "managers": {}, "billing": {}}
    for row in ga_service.search(customer_id=customer_id, query="""
            SELECT customer_user_access.user_id, customer_user_access.email_address,
                   customer_user_access.access_role, customer_user_access.access_creation_date_time
            FROM customer_user_access"""):
        u = row.customer_user_access
        snap["users"][str(u.user_id)] = {"email": mask_email(u.email_address), "role": u.access_role.name,
                                         "since": u.access_creation_date_time[:10]}
    for row in ga_service.search(customer_id=customer_id, query="""
            SELECT customer_user_access_invitation.invitation_id, customer_user_access_invitation.email_address,
                   customer_user_access_invitation.invitation_status, customer_user_access_invitation.access_role
            FROM customer_user_access_invitation"""):
        i = row.customer_user_access_invitation
        snap["invitations"][str(i.invitation_id)] = {"email": mask_email(i.email_address),
                                                     "role": i.access_role.name, "status": i.invitation_status.name}
    for row in ga_service.search(customer_id=customer_id, query="""
            SELECT customer_manager_link.manager_customer, customer_manager_link.status
            FROM customer_manager_link"""):
        manager = row.customer_manager_link.manager_customer.split("/")[-1]
        status = row.customer_manager_link.status.name
        # jeden manažér môže mať viac historických prepojení; rozhoduje, či je niektoré aktívne
        if status == "ACTIVE" or manager not in snap["managers"]:
            snap["managers"][manager] = status
    for row in ga_service.search(customer_id=customer_id, query="""
            SELECT billing_setup.id, billing_setup.status, billing_setup.start_date_time FROM billing_setup"""):
        snap["billing"][str(row.billing_setup.id)] = {"status": row.billing_setup.status.name,
                                                      "since": row.billing_setup.start_date_time[:10]}
    return snap


def diff_access(before: dict, after: dict) -> list[dict]:
    """Zmeny prístupov medzi dvoma snímkami: [{"type", "text", "email_domain" | "manager", "added"}]."""
    changes = []
    b_users, a_users = before.get("users", {}), after.get("users", {})
    for uid, u in a_users.items():
        domain = u["email"].rsplit("@", 1)[-1]
        if uid not in b_users:
            changes.append({"type": "user", "added": True, "email_domain": domain,
                            "text": f"nový používateľ {u['email']} (rola {u['role']})"})
        elif b_users[uid]["role"] != u["role"]:
            changes.append({"type": "role", "added": True, "email_domain": domain,
                            "text": f"zmena roly {u['email']}: {b_users[uid]['role']} → {u['role']}"})
    for uid, u in b_users.items():
        if uid not in a_users:
            changes.append({"type": "user", "added": False, "email_domain": u["email"].rsplit("@", 1)[-1],
                            "text": f"odobratý používateľ {u['email']} (rola {u['role']})"})
    b_inv = before.get("invitations", {})
    for iid, i in after.get("invitations", {}).items():
        if i["status"] == "PENDING" and b_inv.get(iid, {}).get("status") != "PENDING":
            changes.append({"type": "invitation", "added": True, "email_domain": i["email"].rsplit("@", 1)[-1],
                            "text": f"nová čakajúca pozvánka pre {i['email']} (rola {i['role']})"})
    b_mgr, a_mgr = before.get("managers", {}), after.get("managers", {})
    for manager, status in a_mgr.items():
        if status == "ACTIVE" and b_mgr.get(manager) != "ACTIVE":
            changes.append({"type": "manager", "added": True, "manager": manager,
                            "text": f"nové aktívne prepojenie na manažérsky účet {manager}"})
        elif status == "PENDING" and b_mgr.get(manager) not in ("PENDING", "ACTIVE"):
            changes.append({"type": "manager", "added": True, "manager": manager,
                            "text": f"čakajúca žiadosť o prepojenie od manažérskeho účtu {manager}"})
    for manager, status in b_mgr.items():
        if status == "ACTIVE" and a_mgr.get(manager) != "ACTIVE":
            changes.append({"type": "manager", "added": False, "manager": manager,
                            "text": f"zrušené prepojenie na manažérsky účet {manager}"})
    b_bill = before.get("billing", {})
    for bid, b in after.get("billing", {}).items():
        if bid not in b_bill:
            changes.append({"type": "billing", "added": True,
                            "text": f"nové nastavenie fakturácie (stav {b['status']}, od {b['since']})"})
        elif b_bill[bid]["status"] != b["status"]:
            changes.append({"type": "billing", "added": b["status"] in ("APPROVED", "PENDING"),
                            "text": f"nastavenie fakturácie: {b_bill[bid]['status']} → {b['status']}"})
    return changes


def access_alert(changes: list[dict], since: str, allowed_domains=(), allowed_managers=()) -> dict | None:
    """ACCESS_CHANGE zo zmien prístupov. VYSOKÉ pri novej položke mimo povolených; INFO, keď sú všetky nové položky
    z povolených domén a manažérov; len odobratia STREDNÉ."""
    if not changes:
        return None
    domains = {d.lower().lstrip("@") for d in allowed_domains}
    managers = {str(m).replace("-", "") for m in allowed_managers}

    def allowed(ch: dict) -> bool:
        if ch["type"] in ("user", "role", "invitation"):
            return ch.get("email_domain", "") in domains
        if ch["type"] == "manager":
            return ch.get("manager", "") in managers
        return False                                     # fakturácia nemá zoznam povolených

    added = [c for c in changes if c["added"]]
    if not added:
        severity, tail = "STREDNÉ", "Over, či odobratie urobil klient alebo my."
    elif all(allowed(c) for c in added):
        severity, tail = "INFO", "Všetky nové položky sú z povolených domén alebo manažérskych účtov."
    else:
        severity = "VYSOKÉ"
        tail = ("Over u klienta, že o zmene vie. Neznámy používateľ, pozvánka alebo manažérsky účet je prvý znak "
                "prevzatia účtu: skontroluj históriu zmien, cieľové URL a fakturáciu a prístup odober. Známe domény "
                "a manažérske účty zapíš do `allowed_domains` / `allowed_managers` účtu v daily-check-config.json.")
    texts = [c["text"] for c in changes]
    return {"severity": severity, "kind": "ACCESS_CHANGE", "scope": "účet",
            "message": f"Od {since} sa zmenili prístupy do účtu: {'; '.join(texts[:6])}"
                       f"{f' a ďalších {len(texts) - 6}' if len(texts) > 6 else ''}. {tail}",
            "short": "zmena prístupov do účtu"}


# ---------------------------------------------------------------------------------------------------------------
# Domény cieľových URL a šablón sledovania
# ---------------------------------------------------------------------------------------------------------------

SECOND_LEVEL = {"co", "com", "org", "net", "gov", "edu", "ac"}     # example.co.uk, example.com.au


def host_of(url: str) -> str:
    """Hostiteľ z URL alebo holej domény, bez www a portu. Šablóna začínajúca makrom ({lpurl}) hostiteľa nemá."""
    url = (url or "").strip()
    if not url or url.startswith("{"):
        return ""
    if "://" not in url:
        url = "https://" + url
    return urlsplit(url).netloc.lower().split(":")[0].split("@")[-1].removeprefix("www.")


def base_domain(host: str) -> str:
    """Doména, ktorú si človek registruje: shop.example.sk → example.sk, shop.example.co.uk → example.co.uk."""
    labels = [x for x in host.split(".") if x]
    if len(labels) <= 2:
        return ".".join(labels)
    if labels[-2] in SECOND_LEVEL and len(labels[-1]) == 2:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def domain_check(items: list[dict], known: list[str], seen_before: list[str] | None) -> tuple[dict | None, list[str]]:
    """URL_DOMAIN: domény cieľových URL a šablón sledovania mimo domén klienta.

    items: [{"host", "what", "campaign"}]; known: domény klienta (konfigurácia účtu, web z monitora slov), prázdne =
    očakávaná je prevládajúca doména reklám; seen_before: domény z poslednej snímky (None = prvý beh).
    Vracia (nález alebo None, dnešné domény do snímky). Subdoména domény klienta je v poriadku."""
    per_base: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        if it["host"]:
            per_base[base_domain(it["host"])].append(it)
    today = sorted(per_base)
    if not per_base:
        return None, today
    expected = {base_domain(host_of(k)) for k in known if host_of(k)}
    how = "zapísaných domén klienta"
    if not expected:
        ads = Counter(base_domain(i["host"]) for i in items if i["host"] and i["what"] == "reklama")
        pool = ads or Counter({b: len(v) for b, v in per_base.items()})
        expected = {pool.most_common(1)[0][0]}
        how = "prevládajúcej domény reklám"
    outside = [b for b in today if b not in expected]
    if not outside:
        return None, today
    new = [b for b in outside if seen_before is not None and b not in seen_before]
    if new:
        severity, focus, lead = "VYSOKÉ", new, "Nová doména"
    elif seen_before is None or known:
        severity, focus, lead = "STREDNÉ", outside, "Doména"
    else:
        return None, today                      # trvajúca druhá doména bez zapísaných domén: raz ohlásená stačí
    parts = []
    for b in focus[:4]:
        what = Counter(i["what"] for i in per_base[b])
        camps = sorted({i["campaign"] for i in per_base[b] if i["campaign"]})
        parts.append(f"{b} ({', '.join(f'{n}× {w}' for w, n in what.most_common())}"
                     + (f"; {', '.join(camps[:3])}{' …' if len(camps) > 3 else ''}" if camps else "") + ")")
    tail = ("Cieľová URL alebo šablóna sledovania na cudzej doméne, ktorá tam včera nebola, býva znak prevzatia účtu: "
            "over históriu zmien a autora. " if new else "")
    return ({"severity": severity, "kind": "URL_DOMAIN", "scope": "účet",
             "message": f"{lead} mimo {how} ({', '.join(sorted(expected))}): {'; '.join(parts)}. {tail}"
                        f"Ak je doména v poriadku (druhý web klienta, merací nástroj), zapíš ju do `domains` účtu "
                        f"v daily-check-config.json.",
             "short": "URL na cudzej doméne"}, today)


def fetch_url_items(ga_service, customer_id: str, prefix: str | None = None) -> list[dict]:
    """Hostitelia cieľových URL bežiacich reklám a skupín podkladov PMax a šablón sledovania na všetkých úrovniach."""
    items: list[dict] = []

    def add(url: str, what: str, campaign: str = "") -> None:
        host = host_of(url)
        if host:
            items.append({"host": host, "what": what, "campaign": campaign})

    for row in ga_service.search(customer_id=customer_id,
                                 query="SELECT customer.tracking_url_template FROM customer"):
        add(row.customer.tracking_url_template, "šablóna sledovania účtu")
    for row in ga_service.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, campaign.tracking_url_template
            FROM campaign WHERE {LIVE_CAMPAIGN}"""):
        if not prefix or row.campaign.name.startswith(prefix):
            add(row.campaign.tracking_url_template, "šablóna sledovania kampane", row.campaign.name)
    for row in ga_service.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, ad_group.status,
                   ad_group.tracking_url_template
            FROM ad_group WHERE {LIVE_CAMPAIGN} AND ad_group.status = 'ENABLED'"""):
        if not prefix or row.campaign.name.startswith(prefix):
            add(row.ad_group.tracking_url_template, "šablóna sledovania skupiny", row.campaign.name)
    for row in ga_service.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, ad_group.status, ad_group_ad.status,
                   ad_group_ad.ad.final_urls, ad_group_ad.ad.tracking_url_template
            FROM ad_group_ad
            WHERE {LIVE_CAMPAIGN} AND ad_group.status = 'ENABLED' AND ad_group_ad.status = 'ENABLED'"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        for url in row.ad_group_ad.ad.final_urls:
            add(url, "reklama", row.campaign.name)
        add(row.ad_group_ad.ad.tracking_url_template, "šablóna sledovania reklamy", row.campaign.name)
    for row in ga_service.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, asset_group.status,
                   asset_group.final_urls
            FROM asset_group WHERE {LIVE_CAMPAIGN} AND asset_group.status = 'ENABLED'"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        for url in row.asset_group.final_urls:
            add(url, "reklama", row.campaign.name)
    return items


# ---------------------------------------------------------------------------------------------------------------
# Stav účtu, fakturácia a blokujúce dôvody stavu
# ---------------------------------------------------------------------------------------------------------------

ACCOUNT_STATUS_SK = {"SUSPENDED": "pozastavený", "CANCELED": "zrušený", "CLOSED": "zatvorený"}


def account_status_alerts(status: str, billing: dict | None, spent_yesterday: float,
                          has_live_campaigns: bool = True) -> list[dict]:
    """ACCOUNT_STATUS a BILLING_SETUP. billing: {id: {"status"}} z fetch_access, None = nepodarilo sa načítať
    (fakturácia sa nehodnotí). Účet, ktorý včera míňal alebo nemá zapnutú kampaň, dostane len INFO."""
    out = []
    if status not in ("ENABLED", "UNKNOWN", "UNSPECIFIED"):
        out.append({"severity": "KRITICKÉ", "kind": "ACCOUNT_STATUS", "scope": "účet",
                    "message": f"Účet je {ACCOUNT_STATUS_SK.get(status, status)} (stav {status}): reklamy sa "
                               f"nezobrazujú. Pri pozastavení pozri oznámenie v účte (zásady, platba, overenie "
                               f"inzerenta); odvolanie podáva klient alebo správca účtu, raz a s dôkazmi.",
                    "short": f"účet {ACCOUNT_STATUS_SK.get(status, status.lower())}"})
    if billing is not None and not any(b["status"] == "APPROVED" for b in billing.values()):
        states = ", ".join(sorted({b["status"] for b in billing.values()})) or "žiadne"
        if not has_live_campaigns:
            out.append({"severity": "INFO", "kind": "BILLING_SETUP", "scope": "účet",
                        "message": f"Účet nemá schválené nastavenie fakturácie (stavy: {states}). Žiadna kampaň "
                                   f"nie je zapnutá; pred spustením treba doplniť spôsob platby.",
                        "short": "chýba fakturácia"})
        elif spent_yesterday > 0:
            out.append({"severity": "INFO", "kind": "BILLING_SETUP", "scope": "účet",
                        "message": f"API nevidí schválené nastavenie fakturácie (stavy: {states}), no účet včera "
                                   f"míňal. Pravdepodobne fakturácia cez iný účet; stačí vedieť.",
                        "short": "fakturácia neoverená"})
        else:
            out.append({"severity": "KRITICKÉ", "kind": "BILLING_SETUP", "scope": "účet",
                        "message": f"Účet nemá schválené nastavenie fakturácie (stavy: {states}) a včera nič "
                                   f"neminul. Bez platného spôsobu platby reklamy nebežia: Fakturácia → Nastavenia, "
                                   f"rieši klient alebo ten, kto spravuje platby.",
                        "short": "chýba fakturácia"})
    return out


# Dôvody, pri ktorých kampaň alebo skupina nemôže zobrazovať a iná kontrola ich nehlási. Rozpočet, učenie stratégie
# a nízku hľadanosť tu zámerne nie sú (budget_advisor.py, search_structure.py), zamietnuté reklamy hlási
# AD_DISAPPROVED a skončenú kampaň ZERO_SPEND.
CAMPAIGN_BLOCKERS = {
    "BIDDING_STRATEGY_MISCONFIGURED": "chybne nastavená stratégia ponúk",
    "BUDGET_MISCONFIGURED": "chybne nastavený rozpočet",
    "AD_GROUPS_PAUSED": "všetky skupiny sú pozastavené",
    "NO_AD_GROUPS": "kampaň nemá žiadnu skupinu",
    "KEYWORDS_PAUSED": "všetky kľúčové slová sú pozastavené",
    "NO_KEYWORDS": "kampaň nemá kľúčové slová",
    "AD_GROUP_ADS_PAUSED": "všetky reklamy sú pozastavené",
    "NO_AD_GROUP_ADS": "kampaň nemá žiadnu reklamu",
    "MISSING_LEAD_FORM_EXTENSION": "chýba formulár pre potenciálnych zákazníkov",
    "MISSING_CALL_EXTENSION": "chýba asset telefonátu",
    "LEAD_FORM_EXTENSION_DISAPPROVED": "formulár je zamietnutý",
    "CALL_EXTENSION_DISAPPROVED": "asset telefonátu je zamietnutý",
    "NO_MOBILE_APPLICATION_AD_GROUP_CRITERIA": "chýba cielenie na aplikáciu",
    "APP_NOT_RELEASED": "aplikácia nie je zverejnená",
    "HAS_ASSET_GROUPS_DISAPPROVED": "zamietnuté skupiny podkladov",
    "NO_ASSET_GROUPS": "kampaň nemá skupinu podkladov",
    "ASSET_GROUPS_PAUSED": "všetky skupiny podkladov sú pozastavené",
    "MISSING_LOCATION_TARGETING": "chýba cielenie polohy",
    "CAMPAIGN_GROUP_PAUSED": "skupina kampaní je pozastavená",
    "CAMPAIGN_GROUP_ALL_GROUP_BUDGETS_ENDED": "rozpočty skupiny kampaní skončili",
}
AD_GROUP_BLOCKERS = {
    "AD_GROUP_INCOMPLETE": "skupina nie je dokončená",
    "KEYWORDS_PAUSED": "všetky kľúčové slová sú pozastavené",
    "NO_KEYWORDS": "bez kľúčových slov",
    "AD_GROUP_ADS_PAUSED": "všetky reklamy sú pozastavené",
    "NO_AD_GROUP_ADS": "bez reklamy",
    "AD_GROUP_PAUSED_DUE_TO_LOW_ACTIVITY": "pozastavená Googlom pre nízku aktivitu",
}
# Stav kampane, ktorý znamená „nebeží“, keď API dôvod nepomenuje (hodnota, ktorú táto verzia API nepozná)
CAMPAIGN_DEAD_STATUS = {"NOT_ELIGIBLE", "MISCONFIGURED"}
# Dôvody, ktoré stav „nebeží“ vysvetľujú a hlási ich iná kontrola alebo nie sú chybou
EXPLAINED_ELSEWHERE = {"CAMPAIGN_ENDED", "CAMPAIGN_PENDING", "CAMPAIGN_PAUSED", "CAMPAIGN_REMOVED", "CAMPAIGN_DRAFT",
                       "HAS_ADS_DISAPPROVED", "MOST_ADS_UNDER_REVIEW", "MOST_ASSET_GROUPS_UNDER_REVIEW",
                       "LEAD_FORM_EXTENSION_UNDER_REVIEW", "CALL_EXTENSION_UNDER_REVIEW", "AD_GROUP_PAUSED",
                       "AD_GROUP_REMOVED"}


def reason_names(values, enum) -> list[str]:
    """Číselné hodnoty dôvodov na názvy; hodnotu, ktorú knižnica nepozná, vráti ako „kód N“."""
    names = []
    for v in values:
        try:
            names.append(enum(int(v)).name)
        except ValueError:
            names.append(f"kód {int(v)}")
    return names


def blocked_alerts(campaigns: list[dict], ad_groups: list[dict]) -> list[dict]:
    """CAMPAIGN_BLOCKED a AD_GROUP_BLOCKED z dôvodov stavu podľa Googlu.

    campaigns: [{"name", "status" (primary_status), "reasons": [názvy]}]; ad_groups: [{"campaign", "name", "reasons"}].
    Neznámy dôvod (UNKNOWN, „kód N“) sám nález nespustí; pri kampani v stave „nemôže bežať“ sa vypíše."""
    out = []
    blocked_campaigns = set()
    for c in campaigns:
        hits = [CAMPAIGN_BLOCKERS[r] for r in c["reasons"] if r in CAMPAIGN_BLOCKERS]
        if hits:
            blocked_campaigns.add(c["name"])
            out.append({"severity": "VYSOKÉ", "kind": "CAMPAIGN_BLOCKED", "scope": c["name"],
                        "message": f"Kampaň je zapnutá, ale podľa Googlu nemôže zobrazovať: {'; '.join(hits)}. "
                                   f"Pri novej kampani over zostavenie (`build_verify.py`), pri bežiacej históriu "
                                   f"zmien.",
                        "short": "kampaň nemôže bežať"})
        elif c["status"] in CAMPAIGN_DEAD_STATUS and not any(r in EXPLAINED_ELSEWHERE for r in c["reasons"]):
            blocked_campaigns.add(c["name"])
            raw = ", ".join(c["reasons"]) or "bez dôvodu"
            out.append({"severity": "STREDNÉ", "kind": "CAMPAIGN_BLOCKED", "scope": c["name"],
                        "message": f"Kampaň je zapnutá, Google ju vedie v stave {c['status']} a dôvod API "
                                   f"nepomenúva ({raw}). Pozri stĺpec Stav v rozhraní.",
                        "short": "kampaň nemôže bežať"})
    per_campaign: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for g in ad_groups:
        if g["campaign"] in blocked_campaigns or any(r in EXPLAINED_ELSEWHERE for r in g["reasons"]):
            continue
        hits = [AD_GROUP_BLOCKERS[r] for r in g["reasons"] if r in AD_GROUP_BLOCKERS]
        if hits:
            per_campaign[g["campaign"]].append((g["name"], ", ".join(hits)))
    for campaign, groups in sorted(per_campaign.items()):
        shown = "; ".join(f"„{n}“ ({why})" for n, why in groups[:4])
        out.append({"severity": "STREDNÉ", "kind": "AD_GROUP_BLOCKED", "scope": campaign,
                    "message": f"{len(groups)} zapnutých skupín nemôže zobrazovať: {shown}"
                               f"{' …' if len(groups) > 4 else ''}. Doplň alebo zapni, čo chýba, alebo skupinu "
                               f"pozastav.",
                    "short": "skupina nemôže bežať"})
    return out


def fetch_status_reasons(ga_service, client, customer_id: str, prefix: str | None = None):
    """Dôvody stavu bežiacich kampaní a zapnutých skupín: (campaigns, ad_groups) pre blocked_alerts."""
    camp_enum = client.enums.CampaignPrimaryStatusReasonEnum
    group_enum = client.enums.AdGroupPrimaryStatusReasonEnum
    campaigns, ad_groups = [], []
    for row in ga_service.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, campaign.primary_status,
                   campaign.primary_status_reasons
            FROM campaign WHERE {LIVE_CAMPAIGN}"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        pb = type(row.campaign).pb(row.campaign)
        campaigns.append({"name": row.campaign.name, "status": row.campaign.primary_status.name,
                          "reasons": reason_names(pb.primary_status_reasons, camp_enum)})
    for row in ga_service.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, ad_group.name, ad_group.status,
                   ad_group.primary_status_reasons
            FROM ad_group WHERE {LIVE_CAMPAIGN} AND ad_group.status = 'ENABLED'"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        pb = type(row.ad_group).pb(row.ad_group)
        ad_groups.append({"campaign": row.campaign.name, "name": row.ad_group.name,
                          "reasons": reason_names(pb.primary_status_reasons, group_enum)})
    return campaigns, ad_groups
