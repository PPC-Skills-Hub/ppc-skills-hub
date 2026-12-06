#!/bin/zsh
# Spúšťač dennej kontroly, archívu zmien, histórie cien a mesačného monitora kľúčových slov pre launchd.
#
# launchd spúšťa úlohy v prázdnom prostredí a `zsh -l` načíta len .zshenv/.zprofile/.zlogin,
# NIE ~/.zshrc (ten je pre interaktívne shelly). Prihlasovacie údaje do Google Ads sú pritom
# v ~/.zshrc, preto z neho načítame výhradne riadky `export GOOGLE_ADS_*`, `export GOOGLE_CLOUD_*` (projekt pre GA4) a `export DAILY_CHECK_*`
# (odosielateľ a heslo aplikácie pre e-mailové upozornenia). Zvyšok .zshrc (prompt, doplňovanie,
# aliasy) sa zámerne nevykonáva — v neinteraktívnom shelli by zlyhal.
#
# Ručné otestovanie:  zsh operations/launchd/daily-check.sh

set -u
# Priečinok nástroja sa určí z umiestnenia tohto súboru (operations/launchd/), nech je kdekoľvek.
WORKSPACE="${0:A:h:h:h}"
LOG_DIR="$WORKSPACE/operations/daily-check"
mkdir -p "$LOG_DIR"

if [[ -r "$HOME/.zshrc" ]]; then
  eval "$(grep -E '^[[:space:]]*export[[:space:]]+(GOOGLE_ADS_|GOOGLE_CLOUD_|DAILY_CHECK_)' "$HOME/.zshrc")"
fi

# Kontroluje sa refresh token; developer token Google 9. 9. 2026 ukončil a nenastavuje sa.
if [[ -z "${GOOGLE_ADS_REFRESH_TOKEN:-}" ]]; then
  echo "$(date '+%Y-%m-%d %H:%M') CHYBA: v ~/.zshrc sa nenašli premenné GOOGLE_ADS_*" >> "$LOG_DIR/launchd.log"
  osascript -e 'display notification "Chýbajú prihlasovacie údaje GOOGLE_ADS_*" with title "Denná kontrola zlyhala"' 2>/dev/null
  exit 1
fi

cd "$WORKSPACE" || exit 1

LOG="$LOG_DIR/launchd.log"
MAX_ATTEMPTS=3   # pokusov za deň, keď beh zlyhá (návratový kód 1 alebo zaseknutie)

log() { echo "$(date '+%Y-%m-%d %H:%M') $*" >> "$LOG"; }
notify() { osascript -e "display notification \"$1\" with title \"Denná kontrola\"" 2>/dev/null; }

# Spustí príkaz so strážcom: po $1 sekundách ho ukončí (návratový kód 143). Volania Google Ads cez gRPC
# nemajú časový limit; 27. 10. 2026 archív zmien po uspaní Macu uprostred spojenia čakal 6,5 hodiny.
run_limited() {
  local limit=$1; shift
  "$@" >> "$LOG" 2>&1 &
  local pid=$!
  # Kým beh trvá, Mac nesmie zaspať pre nečinnosť (14. 11. 2026: uspatie uprostred volania API = visiace spojenie).
  caffeinate -i -w "$pid" 2>/dev/null &
  ( sleep "$limit" && kill -TERM "$pid" 2>/dev/null ) &
  local watchdog=$!
  wait "$pid"
  local rc=$?
  pkill -P "$watchdog" 2>/dev/null
  kill "$watchdog" 2>/dev/null
  return $rc
}

# Automatické behy smú ísť len na jednom počítači (automation_host v daily-check-config.json):
# archív zmien, história cien a snímky monitora slov sú verzované a dva počítače by do nich zapisovali naraz
# (duplicitné riadky, konflikty v gite). Na inom počítači spúšťač skončí bez behu, do logu to zapíše raz za deň.
today=$(date '+%Y-%m-%d')
expected_host=$("$WORKSPACE/.venv/bin/python" -c 'import json; print(json.load(open("operations/daily-check-config.json")).get("automation_host", ""))' 2>/dev/null)
this_host=$(scutil --get LocalHostName 2>/dev/null)
if [[ -n "$expected_host" && "$this_host" != "$expected_host" ]]; then
  if ! grep -q "^$today [0-9:]* iný počítač" "$LOG" 2>/dev/null; then
    log "iný počítač ($this_host, automatické behy má $expected_host), nič nespúšťam"
  fi
  exit 0
fi

# Kedy sa beží. Plist spúšťa úlohu o 9:00, po prihlásení (RunAtLoad) a každých 30 minút (StartInterval).
# Termín 9:00 launchd dobehne len po prebudení zo spánku, nie po zapnutí vypnutého Macu, a pri prebudení
# na pár sekúnd (DarkWake pri zatvorenom veku) môže Mac byť bez siete (27. 10. 2026: 0 z 11 účtov).
# Preto sa úloha skúša opakovane, ale kontrola beží len od 9:00, len raz úspešne za deň (návratový kód
# 0 alebo 2 v launchd.log) a najviac MAX_ATTEMPTS-krát za deň. Pred 9:00 nechá prácu na termíne 9:00.
today=$(date '+%Y-%m-%d')
if grep -qE "^$today [0-9:]+ koniec, návratový kód [02]( |$)" "$LOG" 2>/dev/null; then
  exit 0
fi
attempts=$(grep -cE "^$today [0-9:]+ spúšťam dennú kontrolu" "$LOG" 2>/dev/null)
if (( attempts >= MAX_ATTEMPTS )); then
  exit 0
fi
if (( 10#$(date '+%H') < 9 )); then
  exit 0
fi

# Bez internetu sa nespúšťa: počká do 5 minút a ak sieť nepríde, pokus sa nezapočíta a skúsi sa
# pri ďalšom spustení (o 30 minút alebo po prebudení). Do logu sa to zapíše raz za deň.
online=0
for i in {1..10}; do
  if curl -sS -m 10 -o /dev/null https://googleads.googleapis.com/ 2>/dev/null; then
    online=1
    break
  fi
  sleep 30
done
if (( ! online )); then
  if ! grep -q "^$today [0-9:]* bez internetu" "$LOG" 2>/dev/null; then
    log "bez internetu, dennú kontrolu skúsim pri ďalšom spustení"
  fi
  exit 0
fi

# V DarkWake (zatvorené veko, Mac sa na minútu prebudí kvôli údržbe) sa nespúšťa: sieť síce býva, ale Mac
# o chvíľu znova zaspí uprostred volania API a gRPC spojenie potom visí až do zásahu strážcu (14. 11. 2026:
# štart 9:10, spánok 9:12, ukončené 10:37). V DarkWake chýba v stave systému „Graphics“. Pokus sa nezapočíta;
# po skutočnom prebudení úlohu spustí launchd (zameškaný StartInterval dobehne hneď po prebudení).
if ! pmset -g systemstate 2>/dev/null | grep -q "Graphics"; then
  if ! grep -q "^$today [0-9:]* Mac v DarkWake" "$LOG" 2>/dev/null; then
    log "Mac v DarkWake (zatvorené veko), dennú kontrolu skúsim po prebudení"
  fi
  exit 0
fi

log "spúšťam dennú kontrolu (pokus $((attempts + 1)) z $MAX_ATTEMPTS)"
run_limited 1800 "$WORKSPACE/.venv/bin/python" scripts/daily_check.py --quiet
rc=$?   # pozor: v zsh je "status" rezervovaná premenná, nedá sa do nej zapisovať
if (( rc == 143 )); then
  log "denná kontrola sa zasekla, ukončená po 30 minútach"
  notify "Denná kontrola sa zasekla a bola ukončená, skúsim znova"
  rc=1
fi
log "koniec, návratový kód $rc"

# Archív zmien kampaní a rozpočtov. change_event siaha len 30 dní dozadu, preto sa zmeny ukladajú denne
# do operations/change-archive/. Beží aj vtedy, keď denná kontrola zlyhala; pri vlastnom zlyhaní pošle notifikáciu.
# Pri opakovanom pokuse beží znova; čo už je v archíve, druhýkrát nezapíše.
log "spúšťam archív zmien"
run_limited 1800 "$WORKSPACE/.venv/bin/python" scripts/change_archive.py --quiet
rc_archive=$?
if (( rc_archive == 143 )); then
  log "archív zmien sa zasekol, ukončený po 30 minútach"
  notify "Archív zmien sa zasekol a bol ukončený"
fi
log "archív zmien, návratový kód $rc_archive"

# História cien produktov (naša cena a benchmark trhu z Merchant Center). Google ju nedrží, preto sa zmeny ukladajú
# denne do operations/ceny/ (scripts/price_history.py). Bez nálezov a notifikácií, návratový kód úlohy neovplyvňuje;
# pri opakovanom pokuse v ten istý deň zapíše len to, čo sa odvtedy zmenilo.
run_limited 900 "$WORKSPACE/.venv/bin/python" scripts/price_history.py snapshot --quiet
log "história cien, návratový kód $?"

# Mesačný monitor kľúčových slov. Keyword Planner vracia cenu za klik a konkurenciu len aktuálne, preto sa raz
# mesačne ukladajú. --if-missing: prvý beh v mesiaci snapshot urobí, ostatné dni len overí, že existuje
# (bez volania API). Po novom snapshote uloží aj report každého klienta a prehľad latest.md (+ notifikácia).
# Neúspech sa zopakuje na druhý deň; návratový kód úlohy neovplyvňuje. Limit je dlhší pre pauzy medzi volaniami.
run_limited 3600 "$WORKSPACE/.venv/bin/python" scripts/keyword_monitor.py snapshot --if-missing --quiet
log "monitor kľúčových slov, návratový kód $?"

# Návratový kód úlohy: denná kontrola má prednosť, zlyhanie archívu sa prejaví, len ak kontrola prešla.
[[ $rc -ne 0 ]] && exit $rc
exit $rc_archive
