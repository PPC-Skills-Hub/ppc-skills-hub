#!/usr/bin/env python3
"""
Zdieľané štatistické modely nástroja (bez API).

ÚČEL
    Výpočty, ktoré používa viac skriptov, aby ich nerátal každý po svojom. Skripty ich volajú ako funkcie; samostatne
    sa tento modul nespúšťa.

    cusum_shift   detekcia bodu zmeny (obojstranný CUSUM) v podiele (binomicky) alebo počte na expozíciu (Poisson):
                  či sa od niektorého dňa trvalo posunul. Denná kontrola ho púšťa na podiel jednej z dvoch akcií,
                  ktoré merajú to isté (tag v Ads a nákup z GA4), nález CONV_SHIFT.
    gamma_poisson_prior, shrunk_rate
                  Empirical Bayes (Gamma–Poisson) pre počet na expozíciu: odhad entity s málo dátami sa stiahne
                  k priemeru. Používa /product-bucketing (konverzie na euro produktu) a víťazné dopyty
                  v ngram_search_terms.py (konverzie dopytu oproti očakávaniu z miery konverzie kampane).
    pelt_segments, rate_drop
                  detekcia bodov zmeny spätne v celom rade (PELT, Killick 2012, Poissonov model) a nález
                  „miera je od dňa D trvalo nižšia než na vrchole“. /display-video-review ním hľadá únavu
                  kreatívy v Demand Gen (CTR a miera konverzie reklamy po dňoch). Na rozdiel od cusum_shift
                  nepotrebuje základ z prvých 4 týždňov, zlom nájde kdekoľvek v okne.
    poisson_cdf, count_drop_p
                  jednostranný Poissonov test poklesu počtu oproti očakávaniu. Denná kontrola ním určuje stupeň
                  nálezu CONV_DROP: pri malých počtoch je percentuálny pokles sám osebe šum.

POZNÁMKY Z KALIBRÁCIE (240 dní histórie viacerých účtov, simulovaný denný beh)
    - Pomer konverzií ku klikom (Poisson) je pre meranie nepoužiteľný: 9–14 „posunov“ za pol roka na účet, väčšinou
      skutočné zmeny miery konverzie (sezóna, mix kampaní, ponuky), nie zlomy v meraní.
    - Podiel jednej z dvoch nákupných akcií (binomicky): účty so stabilným meraním za pol roka bez nálezu, účet so
      známou zmenou merania s nálezom pri nej. Pri k 0,5 / h 5 rovnaké epizódy ako pri 0,3 / 4.
    - Lead gen účty dve merania toho istého nemajú, kontrola sa pri nich nespustí.
"""

from __future__ import annotations

import math
import statistics
from datetime import date

# Detekcia bodu zmeny. Kalibrované na histórii účtov (poznámky v hlavičke): pri týchto hodnotách sa známy zlom
# merania zachytí a stabilné dvojice meraní za pol roka nič nehlásia.
CUSUM_BASELINE_DAYS = 28    # základ: prvé 4 týždne okna
CUSUM_K = 0.3               # tolerancia na deň (v smerodajných odchýlkach), menšie odchýlky sa nesčítavajú
CUSUM_H = 4.0               # prah súčtu, od ktorého je posun signál
CUSUM_MIN_DAYS = 5          # posun musí trvať aspoň toľko dní
CUSUM_MIN_CHANGE = 0.20     # a byť aspoň o 20 % oproti základu
CUSUM_MIN_BASE_CONV = 10    # pod týmto počtom konverzií v základe sa nič nehodnotí (málo dát)


def cusum_shift(days: list[tuple[date, float, float]], baseline_days: int = CUSUM_BASELINE_DAYS,
                k: float = CUSUM_K, h: float = CUSUM_H, min_days: int = CUSUM_MIN_DAYS,
                min_change: float = CUSUM_MIN_CHANGE, binomial: bool = False) -> dict | None:
    """Trvajúci posun v podiele alebo pomere (obojstranný CUSUM, Page 1954).

    days: [(deň, expozícia, počet)] zoradené podľa dňa: kliky a konverzie (Poisson), alebo pri `binomial` súčet
    dvoch meraní a jedno z nich (podiel). Základ = prvých `baseline_days` dní: z nich p0 a rozptyl. Pre každý ďalší
    deň očakávaný počet e = expozícia × p0 a štandardizovaná odchýlka z = (počet − e) ÷ σ (Poisson √e, binomicky
    √(n·p0·(1−p0))), vydelená rozptylom zo základu (dni sa líšia viac než čistá náhoda, napr. víkend).
    S⁻ = min(0, S⁻ + z + k) zachytí pokles, S⁺ = max(0, S⁺ + z − k) nárast; bod zmeny je prvý deň po
    poslednom vynulovaní. Vráti posun, ktorý trvá do konca okna a spĺňa prah h, min_days a min_change, inak None.
    Vracia {"direction": "down"|"up", "since": deň, "days", "change" (relatívne), "expected", "actual", "p0"}."""
    if len(days) <= baseline_days + min_days:
        return None
    base, watch = days[:baseline_days], days[baseline_days:]
    clicks0 = sum(x for _, x, _ in base)
    conv0 = sum(c for _, _, c in base)
    if not clicks0 or conv0 < CUSUM_MIN_BASE_CONV:
        return None
    p0 = conv0 / clicks0
    if binomial and not 0 < p0 < 1:
        return None
    sd = (lambda x: math.sqrt(x * p0 * (1 - p0))) if binomial else (lambda x: math.sqrt(x * p0))
    resid = [(c - x * p0) / sd(x) for _, x, c in base if x * p0 > 0]
    scale = max(1.0, statistics.pstdev(resid)) if len(resid) > 1 else 1.0

    lo = hi = 0.0
    lo_start = hi_start = 0
    for i, (_, x, c) in enumerate(watch):
        e = x * p0
        if e <= 0:
            continue
        z = (c - e) / sd(x) / scale
        lo = min(0.0, lo + z + k)
        hi = max(0.0, hi + z - k)
        if lo == 0.0:
            lo_start = i + 1
        if hi == 0.0:
            hi_start = i + 1
    for direction, s, start in (("down", -lo, lo_start), ("up", hi, hi_start)):
        if s < h or start >= len(watch):
            continue
        tail = watch[start:]
        if len(tail) < min_days:
            continue
        expected = sum(x * p0 for _, x, _ in tail)
        actual = sum(c for _, _, c in tail)
        change = actual / expected - 1 if expected else 0.0
        if abs(change) < min_change or (change < 0) != (direction == "down"):
            continue
        return {"direction": direction, "since": tail[0][0], "days": len(tail), "change": change,
                "expected": expected, "actual": actual, "p0": p0, "score": s}
    return None


# ---------- Empirical Bayes (Gamma–Poisson) ----------

def gamma_poisson_prior(pairs: list[tuple[float, float]]) -> dict:
    """Prior Gamma(α, β) pre počet na jednotku expozície, odhadnutý z entít metódou momentov.

    pairs: [(expozícia, počet)], napr. (náklady, konverzie) produktu alebo (očakávané konverzie, konverzie) dopytu.
    Počet entity ~ Poisson(expozícia × λ), λ ~ Gamma(α, β). Rozptyl λ medzi entitami sa očistí o Poissonov šum
    (DerSimonian–Laird pre počty s expozíciou). Keď sa entity nelíšia nad rámec náhody, α = β = None a každá
    entita dostane spoločný priemer `rate`. β je „koľko expozície má priemer váhu“.
    Vracia {"alpha", "beta", "rate"}; bez dát {"alpha": None, "beta": None, "rate": None}."""
    xs = [(x, n) for x, n in pairs if x > 0]
    exposure = sum(x for x, _ in xs)
    count = sum(n for _, n in xs)
    if not xs or not exposure or not count:
        return {"alpha": None, "beta": None, "rate": None}
    rate = count / exposure
    denom = exposure - sum(x * x for x, _ in xs) / exposure
    var_between = ((sum(x * (n / x - rate) ** 2 for x, n in xs) - (len(xs) - 1) * rate) / denom) if denom > 0 else 0.0
    if var_between <= 0:
        return {"alpha": None, "beta": None, "rate": rate}
    return {"alpha": rate * rate / var_between, "beta": rate / var_between, "rate": rate}


def shrunk_rate(exposure: float, count: float, prior: dict) -> float | None:
    """Odhad počtu na expozíciu entity po stiahnutí k priemeru: (počet + α) ÷ (expozícia + β).
    Bez rozptylu nad náhodou vracia priemer, bez prioru None."""
    if prior.get("rate") is None:
        return None
    if prior["beta"] is None:
        return prior["rate"]
    return (count + prior["alpha"]) / (exposure + prior["beta"])


# ---------- Detekcia bodov zmeny (PELT) ----------

# Pracovné prahy z 12. 11. 2026, bez kalibrácie na histórii (na rozdiel od CUSUM vyššie).
PELT_MIN_SEGMENT = 7        # úsek má aspoň týždeň, aby ho neurobil víkend
PELT_PENALTY = 3.0          # pokuta za bod zmeny = PELT_PENALTY × ln(počet dní); BIC má 2, tu prísnejšie
DROP_MIN_CHANGE = 0.20      # pokles aspoň o 20 % oproti vrcholu
DROP_MIN_DAYS = 7           # a trvá aspoň týždeň do konca okna
DROP_MIN_DAYS_DATA = 28     # rad má aspoň 4 týždne s expozíciou
DROP_MIN_PEAK_DAYS = 14     # vrchol je úsek aspoň 2 týždne: týždeň po spustení s vysokou mierou nie je meradlo


def _dispersion(days: list[tuple[date, float, float]]) -> float:
    """O koľko sa susedné dni líšia viac než Poissonova náhoda (≥ 1). Z rozdielov susedných dní, medián: pár
    skutočných zlomov ho nezdvihne. Denné miery kolíšu aj mixom kanálov a dňom v týždni; bez tejto úpravy by
    PELT pri veľkých počtoch zobrazení videl zlom v každom týždni."""
    z2 = []
    for (_, x1, c1), (_, x2, c2) in zip(days, days[1:]):
        p = (c1 + c2) / (x1 + x2)
        if p > 0:
            z2.append((c1 / x1 - c2 / x2) ** 2 / (p * (1 / x1 + 1 / x2)))
    return max(1.0, statistics.median(z2) / 0.455) if z2 else 1.0     # 0,455 = medián χ² s 1 stupňom voľnosti


def pelt_segments(days: list[tuple[date, float, float]], min_segment: int = PELT_MIN_SEGMENT,
                  penalty: float = PELT_PENALTY) -> list[dict]:
    """Rozdelí rad na úseky so stálou mierou (PELT, Killick a kol. 2012; Poissonov model počtu na expozíciu).

    days: [(deň, expozícia, počet)] zoradené, napr. (zobrazenia, kliky) pre CTR alebo (kliky, konverzie); dni bez
    expozície sa vynechajú. Cena úseku = −2 × Poissonova vierohodnosť pri jeho vlastnej miere, vydelená rozptylom
    nad náhodu (_dispersion). Hľadá sa delenie s najnižším súčtom cien + pokuta za každý bod zmeny, úplným
    dynamickým programovaním O(n²) (pri 90 dňoch ~4 000 cien úsekov). Orezávanie PELT sa nepoužíva: pri minimálnej
    dĺžke úseku vyradilo začiatok, ktorý by neskôr vyhral, a na náhodných radoch dalo iné delenie v ~17 % prípadov
.
    Vracia úseky [{"start", "end", "days", "exposure", "count", "rate"}]; krátky rad je jeden úsek."""
    days = [d for d in days if d[1] > 0]
    n = len(days)
    if not n:
        return []
    cum_x, cum_c = [0.0], [0.0]
    for _, x, c in days:
        cum_x.append(cum_x[-1] + x)
        cum_c.append(cum_c[-1] + c)
    phi = _dispersion(days)
    beta = penalty * math.log(max(n, 2))

    def cost(i: int, j: int) -> float:                 # úsek days[i:j]
        x, c = cum_x[j] - cum_x[i], cum_c[j] - cum_c[i]
        return 0.0 if c <= 0 else -2.0 * (c * math.log(c / x) - c) / phi

    best = [0.0] + [math.inf] * n                       # best[j] = najnižšia cena pre prvých j dní
    last = [0] * (n + 1)                                # začiatok posledného úseku v tom delení
    for j in range(min_segment, n + 1):
        # posledný úsek začína na 0 (jeden úsek) alebo v bode i, pred ktorým aj za ktorým je aspoň min_segment dní
        starts = [0] + list(range(min_segment, j - min_segment + 1))
        best[j], last[j] = min((best[i] + cost(i, j) + (beta if i else 0.0), i) for i in starts)
    if best[n] == math.inf:                             # rad kratší než jeden úsek
        last[n] = 0
    cuts, j = [], n
    while j > 0:
        cuts.append((last[j], j))
        j = last[j]
    out = []
    for i, j in reversed(cuts):
        x, c = cum_x[j] - cum_x[i], cum_c[j] - cum_c[i]
        out.append({"start": days[i][0], "end": days[j - 1][0], "days": j - i, "exposure": x, "count": c,
                    "rate": c / x})
    return out


def rate_drop(days: list[tuple[date, float, float]], min_count: float, min_change: float = DROP_MIN_CHANGE,
              min_days: int = DROP_MIN_DAYS) -> dict | None:
    """Miera, ktorá je od niektorého dňa do konca okna trvalo nižšia než na vrchole (únava kreatívy).

    Rad sa rozdelí cez pelt_segments. Vrchol = úsek s najvyššou mierou spomedzi úsekov dlhých aspoň
    DROP_MIN_PEAK_DAYS (na účtoch 12. 11. 2026 robil „vrchol“ prvý týždeň po spustení alebo týždňový výkyv a všetko
    po ňom vyzeralo ako pokles). Nález, keď je posledný úsek aspoň
    o `min_change` pod vrcholom; „since“ je začiatok prvého úseku po vrchole, od ktorého sú všetky úseky až do
    konca pod touto hranicou. Postupný pokles v dvoch krokoch sa tak ráta od prvého kroku, ktorý hranicu prekročil.
    Bez nálezu None; málo dát (dní s expozíciou pod DROP_MIN_DAYS_DATA alebo počet pod `min_count`) vracia
    {"skipped": dôvod}. Nález: {"since", "days", "peak", "now", "change", "peak_start", "peak_end", "segments"}.
    Model hovorí kedy, nie prečo: mix kanálov, publikum, sezóna aj rozpočet posunú mieru rovnako ako únava."""
    days = [d for d in days if d[1] > 0]
    total = sum(c for _, _, c in days)
    if len(days) < DROP_MIN_DAYS_DATA:
        return {"skipped": f"len {len(days)} dní so zobrazeniami (treba {DROP_MIN_DAYS_DATA})"}
    if total < min_count:
        return {"skipped": f"len {total:.0f} (treba {min_count:.0f})"}
    segments = pelt_segments(days)
    if len(segments) < 2:
        return None
    lasting = [i for i in range(len(segments) - 1) if segments[i]["days"] >= DROP_MIN_PEAK_DAYS]
    if not lasting:
        return None
    peak_i = max(lasting, key=lambda i: segments[i]["rate"])
    peak = segments[peak_i]["rate"]
    limit = peak * (1 - min_change)
    if segments[-1]["rate"] > limit:
        return None
    first = len(segments) - 1
    while first - 1 > peak_i and segments[first - 1]["rate"] <= limit:
        first -= 1
    tail = segments[first:]
    length = sum(s["days"] for s in tail)
    if length < min_days:
        return None
    now = sum(s["count"] for s in tail) / sum(s["exposure"] for s in tail)
    return {"since": tail[0]["start"], "days": length, "peak": peak, "now": now, "change": now / peak - 1,
            "peak_start": segments[peak_i]["start"], "peak_end": segments[peak_i]["end"], "segments": segments}


def poisson_cdf(k: float, lam: float) -> float:
    """P(X ≤ k) pre Poissonovo rozdelenie so strednou hodnotou `lam`. Neceločíselné k (zlomkové konverzie
    z atribúcie) sa interpoluje medzi susednými celými číslami, aby 0,9 konverzie nebolo to isté ako 0.

    Sčítava od najväčšieho člena (počet najbližší k `lam`, jeho hodnota cez logaritmus) oboma smermi. Rekurzia
    od exp(−lam) by pri veľkom očakávaní začala nulou a nulou aj skončila."""
    if k < 0:
        return 0.0
    if lam <= 0:
        return 1.0
    lo = math.floor(k)
    top = min(lo, math.floor(lam))
    peak = math.exp(top * math.log(lam) - lam - math.lgamma(top + 1))
    total = term = peak
    for i in range(top, 0, -1):
        term *= i / lam
        if term < total * 1e-17:
            break
        total += term
    term = peak                                 # po slučke je to člen pre počet `lo`
    for i in range(top + 1, lo + 1):
        term *= lam / i
        total += term
    frac = k - lo
    if frac > 0:
        total += frac * term * lam / (lo + 1)
    return min(total, 1.0)


def count_drop_p(now: float, expected: float) -> float | None:
    """Pravdepodobnosť, že pri očakávanom počte `expected` vyjde náhodou `now` alebo menej (jednostranný Poissonov
    test poklesu). None bez očakávania. Pri malých počtoch je percentuálny pokles sám o sebe šum: z očakávaných
    4 konverzií vyjde 1 alebo menej asi v 9 % týždňov. Skutočné konverzie kolíšu viac než Poisson (dni v týždni,
    akcie), takže p je skôr optimistické; slúži na stupeň závažnosti, nie ako dôkaz."""
    if expected is None or expected <= 0:
        return None
    return poisson_cdf(max(now, 0.0), expected)
