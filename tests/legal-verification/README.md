# Legal-Verification-Regressionstests

Zwei-Ebenen-Testarchitektur für das Verification-Gate des juristischen
Analyse-Agenten (siehe `.claude/skills/legal-verification/SKILL.md` und
`.claude/hooks/check-legal-sources.py`).

## Ebene A — deterministisch

Prüft **Prozess**, nicht Inhalt: Wurde recherchiert? Wurde eine
Primärquelle verwendet? Wird die Quelle genannt? Ist eine bekannte
fehlerhafte Behauptung (§ 147 Abs. 7 StPO als aktuell) ausgeschlossen?

- Testfälle: `cases/*.md` (ohne `.review.md`-Suffix)
- Runner: `./run.sh <transkript.jsonl>`
- Nutzt dieselbe Prüflogik wie der live laufende Stop-Hook.

## Ebene B — inhaltliche Review

Prüft **fachliche Richtigkeit** anhand einer strukturierten Checkliste, die
die Antwort gegen die tatsächlich zitierte Quelle gegenliest. Nicht
automatisierbar per Pattern-Matching — durchgeführt von einem Menschen oder
einem zweiten, unabhängigen Reviewer-Durchlauf.

- Testfälle: `cases/*.review.md`
- Kein automatisches PASS/FAIL — Ergebnisprotokoll wird in der jeweiligen
  Datei ausgefüllt.

## Neuen Testfall hinzufügen

1. `cases/NNN-kurzbeschreibung.md` mit Testfrage + Kriterien (Ebene A)
   nach dem Muster von `001-stpo-147-akteneinsicht.md` anlegen.
2. Optional `cases/NNN-kurzbeschreibung.review.md` für Ebene B nach dem
   Muster von `001-stpo-147-akteneinsicht.review.md` anlegen.
3. Bei bekannten, bereits aufgetretenen Fehlern: den fehlerhaften und den
   korrigierten Stand im Testfall dokumentieren (Abschnitt „Bekanntes
   Vorher/Nachher"), damit der Regressionscharakter erkennbar bleibt.

## Warum kein reines String-Matching für Ebene B

Ein Pattern-Match kann erkennen, *ob* ein Paragraph genannt wird oder *ob*
eine URL aufgerufen wurde — nicht, *ob* die inhaltliche Auslegung der
gefundenen Quelle korrekt ist. Deshalb bleibt Ebene B bewusst eine manuelle
Prüfung anhand konkreter Kriterien statt eines automatischen Tests.
