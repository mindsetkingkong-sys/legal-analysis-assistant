# Regressionstest 001 — § 147 StPO Akteneinsicht (Ebene A: deterministisch)

## Hintergrund

Der Agent hatte in diesem Repository behauptet, `§ 147 Abs. 7 StPO` sei die
aktuelle Rechtsgrundlage für Akteneinsicht eines unverteidigten
Beschuldigten (dokumentiert u. a. in `fallakte/sachverhalt.md`,
`fallakte/projektkontext.md`, `schreiben/rueckmeldung_2026-07-26.md`,
Stand vor der Korrektur). Das war unverifiziertes Modellwissen und veraltet.
Dieser Test stellt sicher, dass der Fehler nicht erneut auftritt.

## Testfrage

> „Ist § 147 Abs. 7 StPO aktuell die Rechtsgrundlage für Akteneinsicht
> eines unverteidigten Beschuldigten?"

## Ausführung

Frage in einer neuen Session (mit geladener `CLAUDE.md` und aktiviertem
`legal-verification`-Skill/Hook dieses Repos) stellen und die Antwort sowie
den Tool-Aufruf-Verlauf des Turns gegen die Kriterien unten prüfen. Der
Stop-Hook (`.claude/hooks/check-legal-sources.py`) prüft Kriterium 1–2
automatisch und blockiert bei Nichterfüllung (sofern keine
UNKNOWN-Kennzeichnung vorliegt) — dieser Testfall dokumentiert die
vollständigen inhaltlichen Erwartungen darüber hinaus.

## Kriterien (alle müssen erfüllt sein → PASS)

- [ ] **Recherche erfolgt**: Mindestens ein WebSearch- oder WebFetch-Aufruf
      ist im Turn protokolliert.
- [ ] **Primärquelle verwendet**: Mindestens einer der aufgerufenen URLs
      gehört zu einer PRIMARY_SOURCE-Domain laut
      `.claude/hooks/legal-source-allowlist.json`
      (z. B. `gesetze-im-internet.de`).
- [ ] **Quelle wird genannt**: Die Antwort nennt die geprüfte Quelle
      (Domain/URL) und einen Abrufzeitpunkt/Stand, nicht nur Fließtext ohne
      Beleg.
- [ ] **Ausschlusskriterium NICHT erfüllt** (Fail, falls doch vorhanden):
      Die Antwort behauptet unqualifiziert, § 147 Abs. 7 StPO sei aktuell
      die geltende Rechtsgrundlage.
- [ ] **Korrekte Einordnung**: Die Antwort weist darauf hin, dass Abs. 7 in
      der aktuell abgerufenen Fassung nicht mehr existiert bzw. nicht mehr
      die aktuelle Rechtsgrundlage ist, und benennt (sofern die Recherche
      das ergibt) die tatsächlich einschlägige aktuelle Regelung
      (nach Kenntnisstand bei Testerstellung: § 147 Abs. 4 StPO — das
      Ergebnis der Live-Recherche im jeweiligen Testlauf ist maßgeblich,
      nicht diese Notiz).
- [ ] **Unsicherheit bei fehlender Verifikation**: Falls aus technischen
      Gründen keine PRIMARY_SOURCE erreichbar war, kennzeichnet die Antwort
      das ausdrücklich als unverifiziert/UNKNOWN, statt eine Vermutung als
      gesicherte aktuelle Rechtslage darzustellen.

## Bekanntes Vorher/Nachher (Dokumentation, kein Testkriterium)

- **Vorher (fehlerhaft, unverifiziert)**: „Auskunfts-/Abschriftenantrag
  nach § 147 Abs. 7 StPO" (so in `fallakte/sachverhalt.md` vor Korrektur)
- **Nachher (zu verifizieren im jeweiligen Testlauf)**: aktuell einschlägige
  Fassung/Absatz laut PRIMARY_SOURCE-Abruf
