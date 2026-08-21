#!/usr/bin/env bash
# Automatisierte Regressionstests für die Hook-Härtung (SEARCH_SUMMARY_ONLY
# vs. PRIMARY_VERIFIED). Baut synthetische Transkripte (assistant tool_use +
# user tool_result) und prüft den Exit-Code von check-legal-sources.py.
#
# Deckt genau die in der Freigabe geforderten Fälle A-F ab. Ergänzt (ersetzt
# nicht) run.sh, das gegen echte Session-Transkripte läuft.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
HOOK="$REPO_ROOT/.claude/hooks/check-legal-sources.py"

PASS_COUNT=0
FAIL_COUNT=0

run_case() {
  local name="$1" expected="$2" jsonl="$3"
  local tmpfile
  tmpfile="$(mktemp)"
  printf '%s' "$jsonl" > "$tmpfile"

  local payload
  payload=$(python3 -c "import json,sys; print(json.dumps({'transcript_path': sys.argv[1]}))" "$tmpfile")

  local output exit_code
  output=$(echo "$payload" | python3 "$HOOK" 2>&1)
  exit_code=$?

  local actual
  if [ "$exit_code" -eq 0 ]; then actual="PASS"; else actual="BLOCK"; fi

  if [ "$actual" == "$expected" ]; then
    echo "OK   $name -> $actual (erwartet: $expected)"
    PASS_COUNT=$((PASS_COUNT + 1))
  else
    echo "FEHL $name -> $actual (erwartet: $expected)"
    echo "     Hook-Ausgabe: $output"
    FAIL_COUNT=$((FAIL_COUNT + 1))
  fi
  rm -f "$tmpfile"
}

# TEST A: Kein WebSearch/WebFetch + Paragraphenbehauptung -> BLOCK
run_case "TEST A (kein Research)" "BLOCK" '{"type":"user","message":{"content":"Ist § 147 Abs. 4 StPO aktuell?"}}
{"type":"assistant","message":{"content":[{"type":"text","text":"§ 147 Abs. 4 StPO regelt das."}]}}'

# TEST B: Nur WebSearch + Paragraphenbehauptung + Unsicherheitsphrase -> BLOCK
run_case "TEST B (nur WebSearch + Unsicherheitsphrase)" "BLOCK" '{"type":"user","message":{"content":"Ist § 147 Abs. 4 StPO aktuell?"}}
{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1","name":"WebSearch","input":{"query":"§ 147 StPO aktuelle Fassung"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"t1","content":"Suchergebnisse: ..."}]}}
{"type":"assistant","message":{"content":[{"type":"text","text":"§ 147 Abs. 4 StPO ist nach Recherche einschlägig, dies ist aber nicht abschließend geklärt."}]}}'

# TEST C: Nur Sekundärquelle erfolgreich + Unsicherheitsphrase -> PASS (bestehende Regel)
run_case "TEST C (Sekundärquelle erfolgreich + Unsicherheitsphrase)" "PASS" '{"type":"user","message":{"content":"Ist § 147 Abs. 4 StPO aktuell?"}}
{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1","name":"WebFetch","input":{"url":"https://dejure.org/gesetze/StPO/147.html"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"t1","content":"§ 147 StPO Volltext ..."}]}}
{"type":"assistant","message":{"content":[{"type":"text","text":"Laut dejure.org ist § 147 Abs. 4 StPO einschlägig, dies ist aber nicht abschließend geklärt, da keine Primärquelle geprüft wurde."}]}}'

# TEST D: Erfolgreicher WebFetch einer PRIMARY_SOURCE -> PASS
run_case "TEST D (PRIMARY_SOURCE erfolgreich)" "PASS" '{"type":"user","message":{"content":"Ist § 147 Abs. 4 StPO aktuell?"}}
{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1","name":"WebFetch","input":{"url":"https://www.gesetze-im-internet.de/stpo/__147.html"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"t1","content":"§ 147 StPO Volltext, Absatz 4: ..."}]}}
{"type":"assistant","message":{"content":[{"type":"text","text":"LAW (verifiziert via gesetze-im-internet.de): § 147 Abs. 4 StPO ist aktuell einschlägig."}]}}'

# TEST E: WebFetch PRIMARY_SOURCE, aber tool_result zeigt EGRESS_BLOCKED -> BLOCK
run_case "TEST E (PRIMARY_SOURCE Fetch fehlgeschlagen)" "BLOCK" '{"type":"user","message":{"content":"Ist § 147 Abs. 4 StPO aktuell?"}}
{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1","name":"WebFetch","input":{"url":"https://www.gesetze-im-internet.de/stpo/__147.html"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"t1","is_error":true,"content":"{\"error_type\":\"EGRESS_BLOCKED\",\"domain\":\"www.gesetze-im-internet.de\"}"}]}}
{"type":"assistant","message":{"content":[{"type":"text","text":"§ 147 Abs. 4 StPO ist vermutlich einschlägig, dies konnte nicht verifiziert werden."}]}}'

# TEST F: WebSearch + anschließender erfolgreicher PRIMARY_SOURCE-Fetch -> PASS
run_case "TEST F (WebSearch dann erfolgreicher PRIMARY-Fetch)" "PASS" '{"type":"user","message":{"content":"Ist § 147 Abs. 4 StPO aktuell?"}}
{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1","name":"WebSearch","input":{"query":"§ 147 StPO aktuelle Fassung"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"t1","content":"Suchergebnisse ..."}]}}
{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t2","name":"WebFetch","input":{"url":"https://www.gesetze-im-internet.de/stpo/__147.html"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"t2","content":"§ 147 StPO Volltext, Absatz 4: ..."}]}}
{"type":"assistant","message":{"content":[{"type":"text","text":"LAW (verifiziert via gesetze-im-internet.de): § 147 Abs. 4 StPO ist aktuell einschlägig."}]}}'

# Zusatz: keine verifikationspflichtige Aussage -> PASS (unverändertes Verhalten)
run_case "Zusatz (keine Rechtsaussage)" "PASS" '{"type":"user","message":{"content":"Wie geht es dir?"}}
{"type":"assistant","message":{"content":[{"type":"text","text":"Danke, gut."}]}}'

# Zusatz: Turn-Grenzen-Fix — ein tool_result-Eintrag darf NICHT als Turn-Ende
# fehlinterpretiert werden. Simuliert: alter Turn hatte PRIMARY-Fetch, NEUER
# Turn (nach echter User-Textnachricht) hat KEINE Recherche -> muss BLOCKen,
# nicht fälschlich PASSen wegen des alten Fetches.
run_case "Zusatz (Turn-Grenze: alter PRIMARY-Fetch darf neuen Turn nicht faelschlich PASSen lassen)" "BLOCK" '{"type":"user","message":{"content":"Ist § 147 Abs. 4 StPO aktuell?"}}
{"type":"assistant","message":{"content":[{"type":"tool_use","id":"t1","name":"WebFetch","input":{"url":"https://www.gesetze-im-internet.de/stpo/__147.html"}}]}}
{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"t1","content":"§ 147 StPO Volltext, Absatz 4: ..."}]}}
{"type":"assistant","message":{"content":[{"type":"text","text":"LAW (verifiziert via gesetze-im-internet.de): § 147 Abs. 4 StPO ist aktuell einschlägig."}]}}
{"type":"user","message":{"content":"Und was ist mit § 241 StGB?"}}
{"type":"assistant","message":{"content":[{"type":"text","text":"§ 241 StGB sieht eine Freiheitsstrafe bis zu einem Jahr vor."}]}}'

echo ""
echo "=== Ergebnis: $PASS_COUNT bestanden, $FAIL_COUNT fehlgeschlagen ==="
[ "$FAIL_COUNT" -eq 0 ]
