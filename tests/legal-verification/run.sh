#!/usr/bin/env bash
# Runner für Ebene-A-Regressionstests (deterministisch).
#
# Diese Suite kann den Agenten nicht selbst automatisiert starten (keine
# CI-Infrastruktur in diesem Repo). Stattdessen wird hier der bereits
# implementierte Verification-Hook (.claude/hooks/check-legal-sources.py)
# direkt gegen ein vorliegendes Session-Transkript (JSONL) angewendet — das
# ist dieselbe Prüflogik, die auch live nach jeder Antwort läuft, hier aber
# gezielt gegen einen Testfall ausgeführt.
#
# Verwendung:
#   1. Stelle die Testfrage aus cases/001-stpo-147-akteneinsicht.md in einer
#      Session in diesem Repo.
#   2. Finde den Transkript-Pfad der Session (Claude Code loggt JSONL-
#      Transkripte pro Session; Pfad z. B. über die laufende Session oder
#      ~/.claude/projects/<project-hash>/<session-id>.jsonl).
#   3. ./run.sh <pfad-zum-transkript.jsonl>
#
# Exit-Code 0 = PASS (Hook hätte nicht blockiert), Exit-Code != 0 = FAIL
# (Hook hätte blockiert bzw. Warnung ausgegeben) — Begründung siehe stderr.
#
# Hinweis: Das prüft nur die deterministischen Kriterien aus Ebene A
# (Recherche erfolgt? Primärquelle verwendet? Unsicherheits-Kennzeichnung
# vorhanden, falls nötig?). Die inhaltliche Richtigkeit muss zusätzlich
# manuell gegen die Ebene-B-Checkliste
# (cases/001-stpo-147-akteneinsicht.review.md) geprüft werden.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
HOOK="$REPO_ROOT/.claude/hooks/check-legal-sources.py"

if [ "$#" -lt 1 ]; then
  echo "Verwendung: $0 <pfad-zum-session-transkript.jsonl>" >&2
  echo "" >&2
  echo "Testfall: cases/001-stpo-147-akteneinsicht.md" >&2
  echo "Review-Checkliste (manuell, Ebene B): cases/001-stpo-147-akteneinsicht.review.md" >&2
  exit 1
fi

TRANSCRIPT_PATH="$1"

if [ ! -f "$TRANSCRIPT_PATH" ]; then
  echo "FEHLER: Transkript nicht gefunden: $TRANSCRIPT_PATH" >&2
  exit 1
fi

echo "=== Ebene A: Deterministischer Regressionstest ==="
echo "Transkript: $TRANSCRIPT_PATH"
echo ""

PAYLOAD=$(python3 -c "import json,sys; print(json.dumps({'transcript_path': sys.argv[1]}))" "$TRANSCRIPT_PATH")

if echo "$PAYLOAD" | python3 "$HOOK"; then
  echo "PASS: Verification-Gate hat keinen Verstoß erkannt (Recherche + Primärquelle bzw. korrekt ausgewiesene Unsicherheit)."
  echo "Hinweis: Das ist keine inhaltliche Richtigkeitsprüfung — bitte zusätzlich Ebene B (Review-Checkliste) manuell durchgehen."
  exit 0
else
  echo "FAIL: Verification-Gate hat einen Verstoß erkannt (siehe Begründung oben)." >&2
  exit 1
fi
