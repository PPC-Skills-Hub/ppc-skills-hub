/**
 * ============================================================================
 * Product bucketing – denná údržba labelov PLATINUM / GOLD / SILVER / BRONZE
 * ============================================================================
 *
 * ÚČEL
 *   Denne prepočíta výkon produktov v produktových kampaniach (Shopping / PMax),
 *   zaradí ich do bucketov a udržiava Google Sheet, ktorý Merchant Center číta ako
 *   supplemental feed (stĺpce `id` + `custom_label_N`). Kampane majú stromy podľa
 *   labelu, takže zmena labelu presunie produkt do inej kampane bez zásahu do kampaní.
 *
 *   Analýza, či delenie vôbec dáva zmysel (spätný test), je v Pythone:
 *   scripts/product_bucketing.py (command /product-bucketing). Tento skript nasaď
 *   až PO verdikte „deliť“ a s rovnakými nastaveniami.
 *
 *   Denne sa POČÍTA, presúva sa ZRIEDKA:
 *   - Presun existujúceho produktu len v cykle: od posledného cyklu ≥ CYCLE_MIN_CONVERSIONS
 *     konverzií a ≥ CYCLE_MIN_DAYS dní.
 *   - Entita musí mať ≥ MIN_CLICKS klikov v okne a bucket z CHECK_DAYS sa musí zhodovať
 *     s bucketom z WINDOW_DAYS (ak CHECK okno má dáta).
 *   - Entita sa nepresúva znova skôr než po COOLDOWN_DAYS.
 *   - Ak by sa presunulo viac ako MAX_MOVE_SHARE produktov, neaplikuje sa žiadny návrh (ani presuny,
 *     ani labely nových produktov) a príde e-mail (pravdepodobne chyba merania alebo výpadok feedu,
 *     nie trend).
 *   - Nové produkty (bez labelu) dostanú label podľa svojej entity (pri GROUP_BY = MODEL
 *     nový kus známeho modelu hneď zdedí bucket modelu).
 *
 * REŽIMY
 *   PREVIEW (default) – zapíše návrhy do karty `navrh`. Do karty `feed` (ktorú číta MC)
 *     prepíše LEN schválené riadky: v stĺpci `schvalit` TRUE, alebo „ÁNO“ v bunke B1
 *     (schváli všetky riadky, ktoré v karte práve sú). Bez schválenia sa v MC nič nezmení.
 *     Schválenie platí pre konkrétny návrh: typ, entitu, pôvodný a cieľový label. Ak sa návrh
 *     do ďalšieho behu zmení (iný cieľ, iná entita), schválenie prepadne a návrh sa ukáže znova.
 *     Riadok, ktorý v karte pri schvaľovaní nebol, „ÁNO“ neschváli.
 *   AUTO – aplikuje všetko, čo prejde poistkami. Zapínať vedome, až keď náhľad pár
 *     cyklov sedí (pravidlo: Claude navrhuje, používateľ schvaľuje).
 *
 * NASTAVENIE
 *   1. CONFIG nižšie nevypĺňaj ručne – vygeneruj ho z konfigurácie klienta:
 *        python3 scripts/product_bucketing.py --client <klient> --print-ads-config
 *      a celý blok `var CONFIG = {…}` nahraď výstupom. Python analýza a skript tak bežia
 *      s rovnakými nastaveniami (operations/product-bucketing-config.json).
 *   2. SPREADSHEET_URL: prázdny Google Sheet v priečinku klienta na Google Disku, podpriečinok
 *      „Google Ads“ (založí Claude cez Google Drive, používateľ alebo kolega). Karty si skript vytvorí sám.
 *      Bez URL skript skončí chybou: nový Sheet pri každom behu by nemal stav, cyklus ani schválenia.
 *   3. Nástroje → Hromadné akcie → Skripty → + → vložiť kód → Autorizovať → Náhľad.
 *   4. Ak to MC ešte nemá: Nastavenia → Doplnky → Advanced data source management → Pridať
 *      (bez neho sa doplnkový zdroj pridať nedá). Potom Merchant Center → Zdroje údajov → Pridať doplnkový zdroj → Google Sheets
 *      → karta `feed`, plánované načítanie denne (napr. 7:00, po behu skriptu) a prepojiť
 *      so VŠETKÝMI primárnymi zdrojmi, ktoré majú tieto ID (pozor na duplicitné feedy).
 *   5. Kampane: strom vyššieho bucketu = len jeho hodnota (napr. BKT_PLATINUM), najnižší
 *      bucket = „všetko okrem“ vyšších, aby nové produkty vždy niekam padli.
 *   6. Frekvencia: denne (napr. 5:00). Prvé dni sleduj kartu `log` a `navrh`.
 *
 * POZNÁMKY
 *   - Katalóg sa číta zo `shopping_product` (aj produkty s 0 impresiami). Ten vracia ID
 *     v pôvodnej veľkosti písmen (ako MC), výkonové reporty ich zmenšujú. Skript páruje cez
 *     malé písmená a do karty `feed` zapisuje pôvodné ID (MC páruje znak po znaku,
 *     napr. `shopify_ZZ_…` vs. `shopify_zz_…`).
 *   - Zoskupenie: ID (stabilný sortiment), MODEL (názov po prvú čiarku / „|“, orezaný
 *     MODEL_CUT_REGEX – varianty, kus po kuse) alebo ATTRIBUTE (atribút feedu, napr.
 *     product_type_level2 alebo brand – kategórie s rôznou ekonomikou).
 *   - CONVERSION_ACTION prázdne = metrics.conversions (primárne akcie). Pri viacerých
 *     primárnych akciách alebo po zmene merania zadaj presný názov akcie.
 *   - SCOPE_VALUES platí pre katalóg, výkon aj počítadlo cyklu. Produkt, ktorý už v katalógu
 *     nie je (predaný kus), sa zaradí podľa atribútu z výkonového reportu. Pri scope sa do cyklu
 *     rátajú len konverzie pripísané produktom v scope.
 *   - WINDOW_DAYS má byť okno zo schválenej analýzy (riadok „okno N d“), nie predvolených 30.
 *   - Triedi podľa ROAS (s Empirical Bayes pri SILVER, CONFIG.SHRINKAGE). Alternatívu podľa marže (Python,
 *     `_labels_marza.csv`) skript NEPOČÍTA: pri schválenom delení podľa marže ho nenasadzuj, generátor CONFIG-u
 *     vtedy odmietne vygenerovať blok (bucketing_basis „marza“ v konfigurácii klienta).
 *   - Skript nemení kampane, rozpočty ani ciele. Mení len Sheet (a cez neho labely v MC).
 *
 * NÁHĽAD GOOGLU
 *   Tlačidlo Náhľad v Google Ads zastaví len zmeny v účte; do Sheetu by skript zapísal a e-mail odoslal
 *   aj z neho. Skript preto zisťuje, či beží v náhľade. Vtedy nezapisuje do kariet `feed`, `navrh`,
 *   `presuny`, `stav` ani `log` (label v Merchant Center, schválenia ani cyklus sa nezmenia), návrhy
 *   vypíše do samostatnej karty `nahlad` a e-mail má predponu [NÁHĽAD]. Nesúvisí s MODE: 'PREVIEW',
 *   ktorý je režim schvaľovania návrhov v ostrom behu.
 *
 * AKO ZMENU VRÁTIŤ
 *   Skript mení len kartu `feed` v Sheete. Každý aplikovaný návrh píše do logu behu (Nástroje →
 *   Hromadné akcie → Skripty → História → Protokoly) ako „APLIKOVANÉ id: pôvodný → nový label“.
 *   Vrátenie jedného produktu: v karte `feed` prepísať label na pôvodný. Vrátenie celého behu:
 *   Súbor → História verzií v Sheete, verzia spred behu. Merchant Center zmenu prevezme pri ďalšom
 *   načítaní doplnkového feedu.
 *
 * CHANGELOG
 *   2026-10-09  v1.0  Prvá verzia. PREVIEW/AUTO, cyklus podľa konverzií,
 *                     cooldown, limit presunov, zoskupenie podľa ID alebo modelu.
 *   2026-10-09  v1.1  Zoskupenie podľa atribútu feedu (GROUP_BY 'ATTRIBUTE'), scope podľa
 *                     ľubovoľného atribútu (SCOPE_ATTRIBUTE / SCOPE_VALUES), CONFIG z Pythonu.
 *                     Overené simuláciou; v reálnom účte prvé spustenie len cez Náhľad v PREVIEW.
 *   2026-10-12  v1.2  Scope platí aj pre výkon a počítadlo cyklu. Schválenie viazané na typ, entitu,
 *                     pôvodný a cieľový label; „ÁNO“ len pre zobrazené riadky. Limit presunov blokuje
 *                     všetky návrhy vrátane nových labelov. Bez SPREADSHEET_URL skript skončí.
 *   2026-10-22  v1.3  Empirical Bayes ROAS pri SILVER (CONFIG.SHRINKAGE, zhodne s Pythonom od 21. 10.). Predtým
 *                     údržba triedila surovým ROAS a vedela vrátiť produkt, ktorý analýza zo SILVER vyradila
 *                     (audit 22. 10. 2026). Delenie podľa marže nepodporuje (viď POZNÁMKY).
 *   2026-11-20  v1.4  E-mail aj pri páde behu (na CONFIG.EMAIL), nie len pri návrhoch; denný skript
 *                     inak zlyhával potichu (pravidlá v google-ads-scripts/README.md).
 *   2026-12-07  v1.5  Rozpozná náhľad Googlu (isPreview): do kariet, z ktorých čerpá feed a ďalší beh,
 *                     nezapisuje, návrhy idú do karty `nahlad`, e-mail s predponou [NÁHĽAD]. Predtým
 *                     náhľad prepísal kartu `feed` a zmazal zaškrtnuté schválenia. Aplikované návrhy
 *                     sa píšu do logu behu. Odsek „Ako zmenu vrátiť“.
 * ============================================================================
 */

var CONFIG = {
  SPREADSHEET_URL: '',                // povinné: Sheet na Disku
  MODE: 'PREVIEW',                    // 'PREVIEW' | 'AUTO'
  CAMPAIGN_IDS: [],                   // napr. ['1000700148']
  CONVERSION_ACTION: '',              // '' = metrics.conversions; inak presný názov akcie
  GROUP_BY: 'ID',                     // 'ID' | 'MODEL' | 'ATTRIBUTE'
  GROUP_ATTRIBUTE: '',                // pri ATTRIBUTE: brand | product_type_level1–5 | category_level1–5 | custom_attribute0–4
  MODEL_CUT_REGEX: '',                // pri MODEL: regex, pred ktorým sa názov oreže (napr. veľkosť, procesor)
  SCOPE_ATTRIBUTE: 'product_type_level1',
  SCOPE_VALUES: [],                   // [] = celý katalóg; inak povolené hodnoty SCOPE_ATTRIBUTE (malými)
  LABEL_FIELD: 'custom_label_4',
  LABEL_PREFIX: 'BKT_',
  BUCKETS: ['PLATINUM', 'GOLD'],      // finálne buckety; ostatné sa zlúčia do GOLD
  WINDOW_DAYS: 30,                    // okno zo schválenej analýzy
  CHECK_DAYS: 7,
  MIN_CLICKS: 50,
  PLATINUM_MIN: 10,
  PLATINUM_MAX: 50,
  PLATINUM_VALUE_SHARE: 0.5,
  PLATINUM_MIN_SALES: 1,
  SHRINKAGE: true,                    // Empirical Bayes ROAS pri SILVER (ako Python; false = surový ROAS)
  CYCLE_MIN_CONVERSIONS: 50,
  CYCLE_MIN_DAYS: 14,
  COOLDOWN_DAYS: 30,
  MAX_MOVE_SHARE: 0.10,
  AUTO_LABEL_NEW_ITEMS: false,        // true = nové produkty dostanú label aj v PREVIEW bez schválenia
  EMAIL: ''
};

var TABS = { FEED: 'feed', PROPOSAL: 'navrh', MOVES: 'presuny', STATE: 'stav', LOG: 'log', PREVIEW: 'nahlad' };
var OUT_OF_SCOPE = {};                // produkty katalógu mimo scope (napĺňa loadCatalog)

// Náhľad Googlu (tlačidlo Náhľad): AdsApp nič nemení, Sheet a e-mail by sa však zapísali a odoslali.
function isGooglePreview() {
  return AdsApp.getExecutionInfo().isPreview();
}

function mailPrefix() {
  return isGooglePreview() ? '[NÁHĽAD] ' : '';
}

function main() {
  try {
    run();
  } catch (e) {
    Logger.log('CHYBA behu: %s', e);
    notifyError(e);
    throw e;                // beh ostane v histórii skriptov ako zlyhaný
  }
}

// Pád behu (chýbajúci Sheet, prázdny katalóg, chyba API) nesmie byť tichý: e-mail na CONFIG.EMAIL.
function notifyError(e) {
  if (!CONFIG.EMAIL) return;
  var account = AdsApp.currentAccount();
  MailApp.sendEmail(CONFIG.EMAIL,
    mailPrefix() + '[Product bucketing] CHYBA – ' + account.getName() + ' (' + account.getCustomerId() + ')',
    'Beh skončil chybou: ' + e + '\n\nLabely sa v tomto behu nemenili, ak chyba prišla pred zápisom do karty feed.' +
    '\nLog: Nástroje → Hromadné akcie → Skripty → História.');
}

function run() {
  if (!CONFIG.CAMPAIGN_IDS.length) throw new Error('Vyplň CONFIG.CAMPAIGN_IDS (produktové kampane bez brandu).');
  var ss = openSpreadsheet();
  var today = ymd(0);
  var state = readState(ss);
  var catalog = loadCatalog();
  var scopeIds = Object.keys(catalog);
  if (!scopeIds.length) throw new Error('Katalóg v scope je prázdny – skontroluj SCOPE_ATTRIBUTE / SCOPE_VALUES.');
  if (CONFIG.GROUP_BY === 'ATTRIBUTE' && !CONFIG.GROUP_ATTRIBUTE) throw new Error('Pri GROUP_BY ATTRIBUTE vyplň GROUP_ATTRIBUTE.');

  // Výkon: hlavné okno a kontrolné okno, agregované na entitu (ID alebo model).
  var perf = loadPerformance(catalog);
  var main_ = classify(perf.main);
  var check = classify(perf.check);

  var current = readFeed(ss);                       // id → label, ktorý MC dnes dostáva
  var lastMoves = readMoves(ss);                    // entita → dátum posledného presunu
  var convSince = conversionsSince(state.lastCycle || ymd(CONFIG.WINDOW_DAYS), catalog);
  var daysSince = state.lastCycle ? daysBetween(state.lastCycle, today) : 9999;
  var cycleDue = convSince >= CONFIG.CYCLE_MIN_CONVERSIONS && daysSince >= CONFIG.CYCLE_MIN_DAYS;

  // Návrhy
  var proposals = [];
  var blocked = { clicks: 0, unstable: 0, cooldown: 0 };
  scopeIds.forEach(function (key) {
    var id = catalog[key].id;
    var ent = entityOf(key, catalog[key]);
    var raw = main_.buckets[ent] || 'BRONZE';
    var want = CONFIG.LABEL_PREFIX + finalBucket(raw);
    var have = current[key];
    if (have === want) return;
    var m = perf.main[ent] || { clicks: 0, cost: 0, conv: 0, value: 0 };
    if (!have) {
      proposals.push(row('NOVÝ', key, id, ent, '', want, 'bez labelu', m, check.buckets[ent]));
      return;
    }
    if (m.clicks < CONFIG.MIN_CLICKS) { blocked.clicks++; return; }
    var c = perf.check[ent];
    if (c && c.clicks >= 10 && check.buckets[ent] !== raw) { blocked.unstable++; return; }
    if (lastMoves[ent] && daysBetween(lastMoves[ent], today) < CONFIG.COOLDOWN_DAYS) { blocked.cooldown++; return; }
    proposals.push(row('PRESUN', key, id, ent, have, want, raw + ' v ' + CONFIG.WINDOW_DAYS + ' d', m, check.buckets[ent]));
  });

  var moves = proposals.filter(function (p) { return p.type === 'PRESUN'; });
  var guardHit = moves.length > CONFIG.MAX_MOVE_SHARE * scopeIds.length;
  // Presuny mimo cyklu sa neponúkajú na schválenie (schválenie by sa do cyklu stratilo), len sa počítajú.
  var pendingMoves = cycleDue ? 0 : moves.length;
  if (!cycleDue) proposals = proposals.filter(function (p) { return p.type !== 'PRESUN'; });

  // Čo sa aplikuje. Limit presunov zastaví všetko vrátane nových labelov: pri chybe merania alebo
  // výpadku feedu sú podozrivé aj buckety, z ktorých by nové produkty label dostali.
  var approvals = readApprovals(ss);                // riadky z minulého návrhu a ich schválenie
  var applied = [];
  proposals.forEach(function (p) {
    var ok;
    if (guardHit) {
      ok = false;
    } else if (p.type === 'NOVÝ') {
      ok = CONFIG.MODE === 'AUTO' || CONFIG.AUTO_LABEL_NEW_ITEMS || isApproved(approvals, p);
    } else {
      ok = cycleDue && (CONFIG.MODE === 'AUTO' || isApproved(approvals, p));
    }
    if (ok) { current[p.key] = p.to; applied.push(p); }
  });
  var appliedMoves = applied.filter(function (p) { return p.type === 'PRESUN'; });
  if (appliedMoves.length) {
    appliedMoves.forEach(function (p) { lastMoves[p.entity] = today; });
    state.lastCycle = today;
  }
  // Prvé označenie katalógu štartuje počítadlo cyklu, aby presuny neprišli hneď na druhý deň.
  if (!state.lastCycle && applied.length) state.lastCycle = today;

  applied.forEach(function (p) {
    Logger.log('%s %s: %s → %s (%s)', isGooglePreview() ? 'APLIKOVALO BY SA' : 'APLIKOVANÉ', p.id, p.from || '(bez labelu)', p.to, p.type);
  });

  // Zápis. V náhľade Googlu len karta `nahlad`: karty feed, navrh, presuny, stav a log ostávajú nedotknuté,
  // aby náhľad nezmenil labely v Merchant Center, nezmazal schválenia a neposunul cyklus.
  if (isGooglePreview()) {
    writeProposals(ss, proposals, cycleDue, guardHit, pendingMoves, TABS.PREVIEW,
      'NÁHĽAD GOOGLU, nič sa nezapísalo. V ostrom behu by sa aplikovalo ' + applied.length + ' z ' + proposals.length + ' návrhov. ');
    Logger.log('NÁHĽAD GOOGLU: návrhov %s, aplikovalo by sa %s; karty feed, navrh, presuny, stav a log sa nemenili.',
      proposals.length, applied.length);
    notify(ss, proposals, applied, guardHit, cycleDue);
    return;
  }
  writeFeed(ss, current, catalog);
  writeProposals(ss, proposals.filter(function (p) { return applied.indexOf(p) < 0; }), cycleDue, guardHit, pendingMoves);
  writeMoves(ss, lastMoves);
  writeState(ss, state);
  var counts = countLabels(current);
  appendLog(ss, [today, CONFIG.MODE, CONFIG.WINDOW_DAYS, round(convSince, 1), cycleDue ? 'áno' : 'nie',
    counts.PLATINUM || 0, counts.GOLD || 0, counts.SILVER || 0, counts.BRONZE || 0,
    proposals.length, applied.length, guardHit ? 'LIMIT PRESUNOV' : '',
    'kliky ' + blocked.clicks + ', nestabilné ' + blocked.unstable + ', cooldown ' + blocked.cooldown]);

  Logger.log('Katalóg v scope: %s | návrhov: %s (presunov %s, čaká na cyklus %s) | aplikované: %s | cyklus: %s (konv. od cyklu %s, dní %s)%s',
    scopeIds.length, proposals.length, moves.length - pendingMoves, pendingMoves, applied.length, cycleDue ? 'áno' : 'nie',
    round(convSince, 1), daysSince, guardHit ? ' | ⚠️ LIMIT PRESUNOV – žiadny návrh sa neaplikoval' : '');
  notify(ss, proposals, applied, guardHit, cycleDue);
}

// ---------------------------------------------------------------- dáta
function loadCatalog() {
  var cat = {};
  var allowed = CONFIG.SCOPE_VALUES.map(function (s) { return String(s).toLowerCase(); });
  var fields = ['shopping_product.item_id', 'shopping_product.title', 'shopping_product.availability'];
  [CONFIG.SCOPE_ATTRIBUTE, CONFIG.GROUP_ATTRIBUTE].forEach(function (a) {
    if (a && fields.indexOf('shopping_product.' + a) < 0) fields.push('shopping_product.' + a);
  });
  var it = AdsApp.search('SELECT ' + fields.join(', ') + ' FROM shopping_product');
  while (it.hasNext()) {
    var p = it.next().shoppingProduct;
    var scopeVal = String(p[camel(CONFIG.SCOPE_ATTRIBUTE)] || '').toLowerCase();
    var key = String(p.itemId).toLowerCase();       // reporty výkonu majú ID malými, MC páruje pôvodné
    if (allowed.length && allowed.indexOf(scopeVal) < 0) { OUT_OF_SCOPE[key] = true; continue; }
    var c = cat[key] || (cat[key] = { id: p.itemId, title: p.title, inStock: false,
      attr: CONFIG.GROUP_ATTRIBUTE ? String(p[camel(CONFIG.GROUP_ATTRIBUTE)] || '') : '' });
    if (p.availability === 'IN_STOCK') c.inStock = true;
  }
  return cat;
}

/** Atribút shopping_product → segment výkonového reportu (rovnaké mapovanie ako v Pythone). */
function perfSegment(attribute) {
  if (attribute === 'brand') return 'product_brand';
  if (attribute.indexOf('product_type_level') === 0) return 'product_type_l' + attribute.slice(-1);
  return 'product_' + attribute;                    // category_levelN, custom_attributeN
}

/** Patrí položka do scope? Rozhoduje katalóg; položku, ktorá v ňom už nie je, zaradí atribút z výkonu. */
function inScope(key, catalog, perfValue) {
  if (!CONFIG.SCOPE_VALUES.length || catalog[key]) return true;
  if (OUT_OF_SCOPE[key]) return false;
  var allowed = CONFIG.SCOPE_VALUES.map(function (s) { return String(s).toLowerCase(); });
  return allowed.indexOf(String(perfValue || '').toLowerCase()) >= 0;
}

function loadPerformance(catalog) {
  var start = ymd(CONFIG.WINDOW_DAYS), end = ymd(1), checkStart = ymd(CONFIG.CHECK_DAYS);
  var ids = CONFIG.CAMPAIGN_IDS.join(',');
  var out = { main: {}, check: {} };
  var titles = {};
  var scopeSeg = CONFIG.SCOPE_VALUES.length ? perfSegment(CONFIG.SCOPE_ATTRIBUTE) : '';
  var kept = {};                                    // položky v scope (pre dotaz na konverznú akciu)
  var add = function (bucket, ent, f) {
    var e = bucket[ent] || (bucket[ent] = { clicks: 0, cost: 0, conv: 0, value: 0 });
    for (var k in f) e[k] += f[k];
  };
  var keyFor = function (itemId, title) {
    var key = String(itemId).toLowerCase();
    var c = catalog[key];
    return entityOf(key, { title: (c && c.title) || title || titles[itemId] || key, attr: c ? c.attr : '' });
  };
  var it = AdsApp.search('SELECT campaign.id, segments.date, segments.product_item_id, segments.product_title, ' +
    (scopeSeg ? 'segments.' + scopeSeg + ', ' : '') +
    'metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value ' +
    'FROM shopping_performance_view WHERE segments.date BETWEEN \'' + start + '\' AND \'' + end + '\' ' +
    'AND campaign.id IN (' + ids + ') AND metrics.impressions > 0');
  while (it.hasNext()) {
    var r = it.next();
    var item = r.segments.productItemId;
    var itemKey = String(item).toLowerCase();
    if (!inScope(itemKey, catalog, scopeSeg ? r.segments[camel(scopeSeg)] : '')) continue;
    kept[itemKey] = true;
    titles[item] = r.segments.productTitle;
    var f = { clicks: Number(r.metrics.clicks), cost: Number(r.metrics.costMicros) / 1e6,
      conv: CONFIG.CONVERSION_ACTION ? 0 : Number(r.metrics.conversions),
      value: CONFIG.CONVERSION_ACTION ? 0 : Number(r.metrics.conversionsValue) };
    var ent = keyFor(item, r.segments.productTitle);
    add(out.main, ent, f);
    if (r.segments.date >= checkStart) add(out.check, ent, f);
  }
  if (CONFIG.CONVERSION_ACTION) {
    var ct = AdsApp.search('SELECT campaign.id, segments.date, segments.product_item_id, ' +
      'segments.conversion_action_name, metrics.all_conversions, metrics.all_conversions_value ' +
      'FROM shopping_performance_view WHERE segments.date BETWEEN \'' + start + '\' AND \'' + end + '\' ' +
      'AND campaign.id IN (' + ids + ') AND metrics.all_conversions > 0');
    while (ct.hasNext()) {
      var c = ct.next();
      if (c.segments.conversionActionName !== CONFIG.CONVERSION_ACTION) continue;
      if (!kept[String(c.segments.productItemId).toLowerCase()]) continue;
      var g = { clicks: 0, cost: 0, conv: Number(c.metrics.allConversions), value: Number(c.metrics.allConversionsValue) };
      var e2 = keyFor(c.segments.productItemId, titles[c.segments.productItemId]);
      add(out.main, e2, g);
      if (c.segments.date >= checkStart) add(out.check, e2, g);
    }
  }
  return out;
}

function conversionsSince(fromDate, catalog) {
  var end = ymd(1);
  if (fromDate > end) return 0;
  var ids = CONFIG.CAMPAIGN_IDS.join(',');
  var total = 0;
  if (CONFIG.SCOPE_VALUES.length) {
    // Pri scope len konverzie pripísané produktom v scope; konverzie kampane mimo produktov sa nerátajú.
    var seg = perfSegment(CONFIG.SCOPE_ATTRIBUTE);
    var action = CONFIG.CONVERSION_ACTION;
    var metric = action ? 'all_conversions' : 'conversions';
    var sc = AdsApp.search('SELECT campaign.id, segments.product_item_id, segments.' + seg + ', ' +
      (action ? 'segments.conversion_action_name, ' : '') + 'metrics.' + metric + ' ' +
      'FROM shopping_performance_view WHERE segments.date BETWEEN \'' + fromDate + '\' AND \'' + end + '\' ' +
      'AND campaign.id IN (' + ids + ') AND metrics.' + metric + ' > 0');
    while (sc.hasNext()) {
      var s = sc.next();
      if (action && s.segments.conversionActionName !== action) continue;
      if (!inScope(String(s.segments.productItemId).toLowerCase(), catalog, s.segments[camel(seg)])) continue;
      total += Number(s.metrics[camel(metric)]);
    }
    return total;
  }
  if (CONFIG.CONVERSION_ACTION) {
    var it = AdsApp.search('SELECT campaign.id, segments.conversion_action_name, metrics.all_conversions FROM campaign ' +
      'WHERE segments.date BETWEEN \'' + fromDate + '\' AND \'' + end + '\' AND campaign.id IN (' + ids + ')');
    while (it.hasNext()) {
      var r = it.next();
      if (r.segments.conversionActionName === CONFIG.CONVERSION_ACTION) total += Number(r.metrics.allConversions);
    }
  } else {
    var it2 = AdsApp.search('SELECT campaign.id, metrics.conversions FROM campaign WHERE segments.date BETWEEN \'' +
      fromDate + '\' AND \'' + end + '\' AND campaign.id IN (' + ids + ')');
    while (it2.hasNext()) total += Number(it2.next().metrics.conversions);
  }
  return total;
}

// ---------------------------------------------------------------- logika
function entityOf(itemId, item) {
  if (CONFIG.GROUP_BY === 'ATTRIBUTE') return String(item.attr || '(bez hodnoty)').trim().toLowerCase();
  if (CONFIG.GROUP_BY !== 'MODEL') return itemId;
  var t = String(item.title || itemId).trim().split(/[,|]/)[0];
  if (CONFIG.MODEL_CUT_REGEX) {
    var pos = t.search(new RegExp(CONFIG.MODEL_CUT_REGEX, 'i'));
    if (pos > 0) t = t.substring(0, pos);
  }
  t = t.replace(/\s+/g, ' ').trim().toLowerCase();
  return t || itemId;
}

/**
 * Empirical Bayes ROAS (Gamma–Poisson), prepis shrunk_roas() z scripts/product_bucketing.py. Konverzie na euro
 * nákladov sa stiahnu k priemeru účtu tým viac, čím menej nákladov entita má; hodnota objednávky ostáva vlastná.
 * Vracia { roas: {entita: ROAS}, beta: null | číslo }; beta null = rozdiely medzi entitami sú v rámci náhody.
 */
function shrunkRoas(agg) {
  var keys = Object.keys(agg);
  var xs = keys.filter(function (k) { return agg[k].cost > 0; }).map(function (k) { return agg[k]; });
  var cost = xs.reduce(function (s, x) { return s + x.cost; }, 0);
  var conv = xs.reduce(function (s, x) { return s + x.conv; }, 0);
  var value = xs.reduce(function (s, x) { return s + x.value; }, 0);
  var out = {};
  if (!xs.length || !cost || !conv) {
    keys.forEach(function (k) { out[k] = agg[k].cost ? agg[k].value / agg[k].cost : 0; });
    return { roas: out, beta: null };
  }
  var rate = conv / cost, aov = value / conv;
  // Rozptyl medzi entitami očistený o Poissonov šum (DerSimonian–Laird pre počty s expozíciou).
  var denom = cost - xs.reduce(function (s, x) { return s + x.cost * x.cost; }, 0) / cost;
  var spread = xs.reduce(function (s, x) { return s + x.cost * Math.pow(x.conv / x.cost - rate, 2); }, 0);
  var varBetween = denom > 0 ? (spread - (xs.length - 1) * rate) / denom : 0;
  var alpha = null, beta = null;
  if (varBetween > 0) { alpha = rate * rate / varBetween; beta = rate / varBetween; }
  keys.forEach(function (k) {
    var x = agg[k];
    var r = beta === null ? rate : (x.conv + alpha) / (x.cost + beta);
    out[k] = r * (x.conv > 0 ? x.value / x.conv : aov);
  });
  return { roas: out, beta: beta };
}

/**
 * BRONZE (0 klikov) → PLATINUM (top podľa hodnoty) → SILVER (cost > medián a 0 predajov / ROAS ≤ Q1) → GOLD.
 * Pri CONFIG.SHRINKAGE sa ROAS pre SILVER berie z shrunkRoas (ako Python, predvolene zapnuté od 21. 10. 2026).
 */
function classify(agg) {
  var keys = Object.keys(agg);
  var sellers = keys.filter(function (k) { return agg[k].conv > 0; })
    .sort(function (a, b) { return agg[b].value - agg[a].value; });
  var totalVal = sellers.reduce(function (s, k) { return s + agg[k].value; }, 0) || 1;
  var plat = {}, n = 0, cum = 0;
  // Pri málo entitách (zoskupenie podľa kategórie/značky) PLATINUM najviac ~štvrtina predávajúcich (ako v Pythone).
  var pmin = Math.min(CONFIG.PLATINUM_MIN, Math.max(1, Math.floor(sellers.length / 4)));
  for (var i = 0; i < sellers.length; i++) {
    var k = sellers[i];
    if (n >= CONFIG.PLATINUM_MAX) break;
    if (cum / totalVal >= CONFIG.PLATINUM_VALUE_SHARE && n >= pmin) break;
    if (agg[k].conv >= CONFIG.PLATINUM_MIN_SALES) { plat[k] = true; n++; cum += agg[k].value; }
  }
  var med = median(keys.map(function (k) { return agg[k].cost; }).filter(function (c) { return c > 0; }));
  var eb = CONFIG.SHRINKAGE ? shrunkRoas(agg) : null;
  var roasOf = function (k) { return eb ? (eb.roas[k] || 0) : (agg[k].cost ? agg[k].value / agg[k].cost : 0); };
  var roas = sellers.filter(function (k) { return agg[k].cost > 0; })
    .map(roasOf).sort(function (a, b) { return a - b; });
  var q1 = roas.length ? roas[Math.floor(roas.length / 4)] : 0;
  // Rozdiely medzi produktmi v rámci náhody: podľa ROAS nikoho neoznačiť za slabého, SILVER len pri 0 konverziách.
  if (eb && eb.beta === null) q1 = -Infinity;
  var buckets = {};
  keys.forEach(function (k) {
    var x = agg[k];
    if (x.clicks === 0) buckets[k] = 'BRONZE';
    else if (plat[k]) buckets[k] = 'PLATINUM';
    else if (x.clicks >= CONFIG.MIN_CLICKS && x.cost > med && (x.conv === 0 || roasOf(k) <= q1)) buckets[k] = 'SILVER';
    else buckets[k] = 'GOLD';
  });
  return { buckets: buckets, medianCost: med, roasQ1: q1 };
}

function finalBucket(raw) {
  return CONFIG.BUCKETS.indexOf(raw) >= 0 ? raw : 'GOLD';
}

function row(type, key, id, entity, from, to, reason, m, bucket7) {
  return { type: type, key: key, id: id, entity: entity, from: from, to: to, reason: reason, clicks: m.clicks,
    cost: round(m.cost, 2), conv: round(m.conv, 2), value: round(m.value, 2),
    roas: m.cost ? round(m.value / m.cost, 2) : '', bucket7: bucket7 || '' };
}

// ---------------------------------------------------------------- Sheet
function openSpreadsheet() {
  // Bez URL by každý beh založil nový Sheet bez stavu, cyklu a schválení.
  if (!CONFIG.SPREADSHEET_URL) {
    throw new Error('Vyplň CONFIG.SPREADSHEET_URL (Sheet na Disku.');
  }
  return SpreadsheetApp.openByUrl(CONFIG.SPREADSHEET_URL);
}

function sheet(ss, name) {
  return ss.getSheetByName(name) || ss.insertSheet(name);
}

function readFeed(ss) {
  var v = sheet(ss, TABS.FEED).getDataRange().getValues();
  var out = {};
  for (var i = 1; i < v.length; i++) if (v[i][0] !== '') out[String(v[i][0]).toLowerCase()] = String(v[i][1]);
  return out;
}

function writeFeed(ss, labels, catalog) {
  var sh = sheet(ss, TABS.FEED);
  var rows = [['id', CONFIG.LABEL_FIELD]];
  Object.keys(labels).sort().forEach(function (key) {
    if (catalog[key]) rows.push([catalog[key].id, labels[key]]);   // pôvodné ID pre MC; zmazané produkty vypadnú
  });
  sh.clearContents();
  sh.getRange(1, 1, rows.length, 2).setNumberFormat('@').setValues(rows);
}

/** Riadky z minulého návrhu: id → čo presne bolo zobrazené a či je riadok zaškrtnutý. */
function readApprovals(ss) {
  var v = sheet(ss, TABS.PROPOSAL).getDataRange().getValues();
  var res = { all: v.length > 0 && String(v[0][1]).trim().toUpperCase() === 'ÁNO', rows: {} };
  for (var i = 2; i < v.length; i++) {
    if (v[i][2] === '') continue;
    res.rows[String(v[i][2]).toLowerCase()] = { checked: v[i][0] === true, type: String(v[i][1]),
      entity: String(v[i][3]), from: String(v[i][4]), to: String(v[i][5]) };
  }
  return res;
}

/** Schválený je len návrh, ktorý bol zobrazený v rovnakom znení: typ, entita, pôvodný a cieľový label. */
function isApproved(approvals, p) {
  var shown = approvals.rows[p.key];
  return !!shown && (shown.checked || approvals.all) && shown.type === p.type &&
    shown.entity === String(p.entity) && shown.from === String(p.from) && shown.to === String(p.to);
}

// tab a note sú voliteľné: v náhľade Googlu ide výpis do karty `nahlad` bez zaškrtávacích políčok.
function writeProposals(ss, proposals, cycleDue, guardHit, pendingMoves, tab, note) {
  var preview = !!tab;
  var sh = sheet(ss, tab || TABS.PROPOSAL);
  sh.clear();
  sh.getRange(1, 1, 1, 3).setValues([[preview ? 'Náhľad (tu sa neschvaľuje)' : 'Schváliť všetko (napíš ÁNO):', '',
    (note || '') + (cycleDue ? 'Cyklus JE splnený – presuny sa dajú schváliť.'
      : 'Cyklus zatiaľ nie – ' + pendingMoves + ' presunov čaká, ponúknu sa v cykle.') +
    (guardHit ? ' LIMIT PRESUNOV prekročený, žiadny návrh sa neaplikuje.' : '')]]);
  var header = ['schvalit', 'typ', 'id', 'entita', 'z', 'na', 'dôvod', 'kliky', 'cost', 'konv', 'hodnota', 'ROAS', 'bucket 7 d'];
  var rows = [header];
  proposals.forEach(function (p) {
    rows.push([false, p.type, p.id, p.entity, p.from, p.to, p.reason, p.clicks, p.cost, p.conv, p.value, p.roas, p.bucket7]);
  });
  sh.getRange(2, 3, rows.length, 2).setNumberFormat('@');   // ID a entita ako text (úvodné nuly), pred zápisom
  sh.getRange(2, 1, rows.length, header.length).setValues(rows);
  if (proposals.length && !preview) sh.getRange(3, 1, proposals.length, 1).insertCheckboxes();
}

function readMoves(ss) {
  var v = sheet(ss, TABS.MOVES).getDataRange().getValues();
  var out = {};
  for (var i = 1; i < v.length; i++) if (v[i][0] !== '') out[String(v[i][0])] = fmtDate(v[i][1]);
  return out;
}

function writeMoves(ss, moves) {
  var sh = sheet(ss, TABS.MOVES);
  var rows = [['entita', 'posledný presun']];
  Object.keys(moves).sort().forEach(function (k) { rows.push([k, moves[k]]); });
  sh.clearContents();
  sh.getRange(1, 1, rows.length, 2).setNumberFormat('@').setValues(rows);
}

function readState(ss) {
  var v = sheet(ss, TABS.STATE).getDataRange().getValues();
  var s = {};
  v.forEach(function (r) { if (r[0] === 'lastCycle' && r[1]) s.lastCycle = fmtDate(r[1]); });
  return s;
}

function writeState(ss, state) {
  var sh = sheet(ss, TABS.STATE);
  sh.clearContents();
  sh.getRange(1, 1, 1, 2).setNumberFormat('@').setValues([['lastCycle', state.lastCycle || '']]);
}

function appendLog(ss, values) {
  var sh = sheet(ss, TABS.LOG);
  if (sh.getLastRow() === 0) {
    sh.appendRow(['dátum', 'režim', 'okno', 'konv. od cyklu', 'cyklus', 'PLATINUM', 'GOLD', 'SILVER', 'BRONZE',
      'návrhov', 'aplikované', 'poistka', 'blokované presuny']);
  }
  sh.appendRow(values);
}

function countLabels(labels) {
  var c = {};
  Object.keys(labels).forEach(function (id) {
    var b = String(labels[id]).replace(CONFIG.LABEL_PREFIX, '');
    c[b] = (c[b] || 0) + 1;
  });
  return c;
}

function notify(ss, proposals, applied, guardHit, cycleDue) {
  if (!CONFIG.EMAIL || (!proposals.length && !guardHit)) return;
  var moves = proposals.filter(function (p) { return p.type === 'PRESUN'; }).length;
  var subject = mailPrefix() + '[Product bucketing] ' + AdsApp.currentAccount().getName() + ': ' +
    (guardHit ? 'LIMIT PRESUNOV – skontroluj' : proposals.length + ' návrhov');
  var body = 'Režim: ' + CONFIG.MODE + '\nCyklus: ' + (cycleDue ? 'splnený' : 'nie') +
    '\nNávrhov: ' + proposals.length + ' (presunov ' + moves + ', nových ' + (proposals.length - moves) + ')' +
    '\n' + (isGooglePreview() ? 'Aplikovalo by sa (náhľad Googlu, nič sa nezapísalo): ' : 'Aplikované: ') + applied.length +
    (guardHit ? '\n\nPresunulo by sa viac ako ' + Math.round(CONFIG.MAX_MOVE_SHARE * 100) +
      ' % katalógu. Žiadny návrh sa neaplikoval (ani nové labely). Skontroluj meranie konverzií a feed.' : '') +
    '\n\nSheet: ' + ss.getUrl();
  MailApp.sendEmail(CONFIG.EMAIL, subject, body);
}

// ---------------------------------------------------------------- pomocné
function camel(field) {
  return String(field).replace(/_([a-z0-9])/g, function (m, c) { return c.toUpperCase(); });
}

function ymd(daysAgo) {
  var d = new Date(Date.now() - daysAgo * 86400000);
  return Utilities.formatDate(d, AdsApp.currentAccount().getTimeZone(), 'yyyy-MM-dd');
}

function fmtDate(v) {
  if (v instanceof Date) return Utilities.formatDate(v, AdsApp.currentAccount().getTimeZone(), 'yyyy-MM-dd');
  return String(v);
}

function daysBetween(a, b) {
  return Math.round((new Date(b + 'T00:00:00Z') - new Date(a + 'T00:00:00Z')) / 86400000);
}

function median(arr) {
  if (!arr.length) return 0;
  var s = arr.slice().sort(function (a, b) { return a - b; });
  var m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function round(x, d) {
  var f = Math.pow(10, d);
  return Math.round(x * f) / f;
}
