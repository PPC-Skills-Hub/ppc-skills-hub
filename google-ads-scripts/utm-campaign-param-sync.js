/**
 * ============================================================================
 * UTM – synchronizácia custom parametra {_campaign} s názvom kampane
 * ============================================================================
 *
 * ÚČEL
 *   Účet má na úrovni účtu nastavený Final URL Suffix s UTM parametrami:
 *
 *     utm_source=google&utm_medium=cpc&utm_campaign={_campaign}&utm_id={campaignid}
 *     &utm_term={keyword}{product_id}&utm_content={creative}&utm_source_platform=Google+Ads
 *
 *   (utm_term: Search = kľúčové slovo, Shopping/PMax = ID kliknutého produktu; štandard od 22. 10. 2026,
 *   detail v skille google-ads-naming-conventions, sekcia 3, a v scripts/utm_setup.py. Tento script suffix
 *   nemení, stará sa len o {_campaign}.)
 *
 *   ValueTrack {campaignid}, {keyword} a {creative} dopĺňa Google automaticky.
 *   Názov kampane ako ValueTrack neexistuje. Tento script ho preto do každej
 *   kampane zapisuje ako custom parameter `campaign` (v URL ako {_campaign}),
 *   URI-enkódovaný a udržiavaný v súlade s aktuálnym názvom (aj po premenovaní).
 *   Časť so stratégiou (napr. troas450) sa do UTM neprenáša.
 *
 *   (Script 1b. Suffix na úrovni účtu sa nastavuje raz ručne alebo cez API,
 *   lebo AdsApp nevie nastaviť Final URL Suffix na úrovni účtu.)
 *
 * NASTAVENIE
 *   1. V účte: Nastavenia účtu → Sledovanie → Prípona finálnej webovej adresy
 *      = reťazec vyššie (alebo cez API: customer.final_url_suffix).
 *      Kampane NESMÚ mať vlastný Final URL Suffix (prebil by účtový).
 *   2. Nástroje → Hromadné akcie → Skripty → + → vložiť tento kód.
 *   3. Prvé spustenie s DRY_RUN = true → skontrolovať log (Náhľad).
 *   4. DRY_RUN = false → Spustiť → nastaviť frekvenciu Denne (napr. 6:00).
 *      ERROR_EMAIL: adresa, kam príde e-mail, keď beh spadne alebo niektorú kampaň nezapíše
 *      (prázdne = bez e-mailu; denný skript by inak zlyhával potichu).
 *   5. Overenie: Náhľad reklamy / kliknutie na reklamu → URL obsahuje utm_campaign=<názov>.
 *   6. GA4 netreba nastavovať: pri kliku s gclid aj UTM má v GA4 vždy prednosť gclid
 *      (prepínač existoval len v Universal Analytics). UTM čítajú nástroje mimo Google.
 *
 * POKRYTIE
 *   Search / Display (AdsApp.campaigns), Shopping (AdsApp.shoppingCampaigns),
 *   Performance Max (AdsApp.performanceMaxCampaigns).
 *   Video a Demand Gen AdsApp nepodporuje → tam custom parameter ručne v UI/Editore.
 *   Spracúvajú sa kampane ENABLED aj PAUSED (REMOVED nie).
 *
 * POZNÁMKY
 *   - setCustomParameters() prepíše VŠETKY custom parametre kampane, preto script
 *     existujúce parametre načíta a zlúči (mení len kľúč `campaign`).
 *   - Hodnota custom parametra max 250 znakov (orezáva sa).
 *   - Zmena custom parametra nemá vplyv na výkon ani učenie kampane
 *     (pri zmene URL sa reklamy neposielajú na novú kontrolu).
 *
 * CHANGELOG
 *   2026-09-21  v1.0  Prvá verzia. DRY_RUN, zlúčenie
 *                     existujúcich custom parametrov, Search + Shopping + PMax.
 *   2026-09-23  v1.1  Skracovanie názvu po celých znakoch (bez rozbitého %-kódovania).
 *   2026-10-15  v1.2  Hodnota bez časti so stratégiou (shop_conv_troas450_sk_ziarovky →
 *                     shop_conv_sk_ziarovky), aby zmena cieľa nemenila utm_campaign.
 *                     Rovnaká logika ako utm_name v scripts/naming.py.
 *   2026-10-20  v1.2  Len hlavička: poznámka o pilote {product_id} (kód bez zmeny).
 *   2026-10-22  v1.2  Len hlavička: {product_id} v utm_term je štandard (pilot overený, kód bez zmeny).
 *   2026-11-27  v1.3  Skratka stratégie tcpc (Target CPC) sa z UTM vynecháva ako ostatné stratégie.
 *   2026-11-20  v1.3  E-mail pri chybe (ERROR_EMAIL): pád behu aj kampane, ktoré sa nepodarilo zapísať
 *                     (pravidlá v google-ads-scripts/README.md).
 * ============================================================================
 */

var CONFIG = {
  DRY_RUN: true,            // true = len loguje, nič nemení
  PARAM_KEY: 'campaign',    // v URL sa používa ako {_campaign}
  MAX_VALUE_LENGTH: 250,
  INCLUDE_STATUSES: ['ENABLED', 'PAUSED'],
  ERROR_EMAIL: ''           // e-mail pri chybe; prázdne = len log
};

function main() {
  var stats = { checked: 0, updated: 0, unchanged: 0, errors: 0, failed: [] };
  try {
    run(stats);
  } catch (e) {
    Logger.log('CHYBA behu: %s', e);
    notifyError('beh skončil chybou: ' + e, stats);
    throw e;                // beh ostane v histórii skriptov ako zlyhaný
  }
  if (stats.errors) {
    notifyError(stats.errors + ' kampaní sa nepodarilo zapísať:\n' + stats.failed.join('\n'), stats);
  }
}

function run(stats) {

  var selectors = [
    { label: 'Search/Display', iterator: AdsApp.campaigns() },
    { label: 'Shopping', iterator: AdsApp.shoppingCampaigns() },
    { label: 'Performance Max', iterator: AdsApp.performanceMaxCampaigns() }
  ];

  selectors.forEach(function (sel) {
    var it = sel.iterator
      .withCondition("campaign.status IN ['" + CONFIG.INCLUDE_STATUSES.join("','") + "']")
      .get();
    while (it.hasNext()) {
      syncCampaign(it.next(), sel.label, stats);
    }
  });

  Logger.log('--- HOTOVO %s --- skontrolované: %s | zmenené: %s | bez zmeny: %s | chyby: %s',
    CONFIG.DRY_RUN ? '(DRY RUN)' : '', stats.checked, stats.updated, stats.unchanged, stats.errors);
}

// Skratky stratégií v názve kampane ([typ]_[ciel]_[strategia]_[lokalita]_[produkt]).
// Pri zmene uprav aj STRATEGY_RE v scripts/naming.py a skill google-ads-naming-conventions.
var STRATEGY_RE = /^(troas\d+|tcpa\d+|tis\d+|maxconv|maxcv|maxclicks|tcpc|cpc|cpv|cpm)$/;

// Názov pre UTM: bez časti so stratégiou. Názvy v inom tvare vráti nezmenené.
function utmName(name) {
  var parts = name.split('_');
  if (parts.length >= 4 && STRATEGY_RE.test(parts[2])) {
    parts.splice(2, 1);
    return parts.join('_');
  }
  return name;
}

// Enkóduje po celých znakoch a skončí pred limitom, aby na konci neostala polovica
// %-sekvencie (napr. "č" = %C4%8D). Rovnaká logika ako encode_name v scripts/utm_setup.py.
function encodeLimited(name, maxLength) {
  var out = '';
  var chars = Array.from(name);
  for (var i = 0; i < chars.length; i++) {
    var part = encodeURIComponent(chars[i]);
    if (out.length + part.length > maxLength) break;
    out += part;
  }
  return out;
}

function syncCampaign(campaign, label, stats) {
  stats.checked++;
  var name = campaign.getName();
  try {
    var wanted = encodeLimited(utmName(name), CONFIG.MAX_VALUE_LENGTH);
    var urls = campaign.urls();
    var params = urls.getCustomParameters() || {};
    var current = params[CONFIG.PARAM_KEY];

    if (current === wanted) {
      stats.unchanged++;
      return;
    }

    // Zlúčenie – ostatné custom parametre kampane ostávajú zachované.
    var merged = {};
    for (var k in params) {
      if (params.hasOwnProperty(k)) merged[k] = params[k];
    }
    merged[CONFIG.PARAM_KEY] = wanted;

    Logger.log('[%s] %s: "%s" → "%s"', label, name, current || '(prázdne)', wanted);
    if (!CONFIG.DRY_RUN) {
      urls.setCustomParameters(merged);
    }
    stats.updated++;
  } catch (e) {
    stats.errors++;
    stats.failed.push('[' + label + '] ' + name + ': ' + e);
    Logger.log('CHYBA [%s] %s: %s', label, name, e);
  }
}

// E-mail pri chybe (pravidlo 6 v google-ads-scripts/README.md). Bez adresy len log.
function notifyError(message, stats) {
  if (!CONFIG.ERROR_EMAIL) return;
  var account = AdsApp.currentAccount();
  MailApp.sendEmail(CONFIG.ERROR_EMAIL,
    '[UTM sync] CHYBA – ' + account.getName() + ' (' + account.getCustomerId() + ')',
    message + '\n\nSkontrolované: ' + stats.checked + ', zmenené: ' + stats.updated +
    (CONFIG.DRY_RUN ? ' (DRY RUN)' : '') + '.\nLog: Nástroje → Hromadné akcie → Skripty → História.');
}
