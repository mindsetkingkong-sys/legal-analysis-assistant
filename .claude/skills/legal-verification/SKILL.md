---
name: legal-verification
description: Verbindlicher Workflow für jede juristische Aussage mit konkretem Paragraphen, konkreter Frist, aktueller Gesetzeslage, Verfahrensrecht/-pflicht, Rechtsmittel, Zuständigkeit, Rechtsprechung oder Strafrahmen. Immer verwenden, bevor eine solche Aussage in einer Antwort steht — auch wenn nicht explizit danach gefragt wird.
---

# Legal Verification — Verification-Gate für juristische Aussagen

## Wann dieser Skill greift

Immer dann, wenn eine Antwort eine der folgenden Aussagearten enthalten
würde:

- konkrete Paragraphen (z. B. „§ 147 StPO")
- konkrete Fristen (z. B. „zwei Wochen Frist")
- Aussagen über die aktuelle Gesetzeslage/Fassung
- Aussagen über Verfahrensrechte oder -pflichten (Schweigerecht, Auskunftspflicht …)
- Aussagen über Rechtsmittel (Widerspruch, Beschwerde, Berufung, Revision)
- Aussagen über Zuständigkeiten
- Aussagen über konkrete Rechtsprechung (BGH, BVerfG, OLG, LG, AG …)
- konkrete Strafrahmen
- Gewissheits-Modalsprache („muss", „darf nicht", „ist verpflichtet",
  „ist zulässig/unzulässig", „kein Rechtsmittel", „verjährt", „definitiv",
  „sicher", „keine Chance")

Ein technischer Stop-Hook (`.claude/hooks/check-legal-sources.py`) prüft am
Ende jeder Antwort heuristisch, ob dieser Workflow eingehalten wurde — er
bewertet dabei **nicht** die inhaltliche Richtigkeit, nur ob überhaupt
recherchiert wurde und welcher Quellentyp verwendet wurde. Verlasse dich
nicht auf den Hook als einzige Kontrolle — führe den Workflow aktiv aus.

## Quellenhierarchie

- **PRIMARY_SOURCE** — verbindlich für die endgültige Verifikation einer
  aktuellen Norm-/Rechtsprechungsfassung: `gesetze-im-internet.de`
  (Bundesrecht), offizielle Landesrecht-Portale, offizielle Gerichtsseiten/
  Entscheidungsdatenbanken (`bundesgerichtshof.de`, `bverfg.de` etc.). Die
  vollständige, konfigurierbare Liste steht in
  `.claude/hooks/legal-source-allowlist.json`.
- **SECONDARY_SOURCE** — nur für Recherche, Kontext, erste Fundstellen-
  hinweise: `dejure.org`, Fachportale, Kommentarliteratur, Presse. Ersetzt
  eine PRIMARY_SOURCE-Prüfung nicht, kann aber der Auslöser sein, gezielt
  eine Primärquelle zu prüfen (z. B. wenn eine Sekundärquelle auf eine
  mögliche Gesetzesänderung hindeutet).

Eine Rechtsaussage gilt erst dann als „verifiziert" (LAW), wenn mindestens
eine PRIMARY_SOURCE dazu geprüft wurde. Ist nur eine SECONDARY_SOURCE
verfügbar oder ist gar keine Recherche möglich (z. B. kein Netzzugriff),
muss die Aussage ausdrücklich als unverifiziert/UNKNOWN gekennzeichnet
werden — sie darf nicht als sichere aktuelle Rechtslage dargestellt werden.

## Datenmodell (als sichtbares Verification-Log in der Antwort führen)

Vor der eigentlichen Antwort an den Nutzer wird — bei jeder Frage, die
diesen Skill auslöst — ein kurzes Verification-Log durchlaufen. Es muss
nicht immer wortwörtlich in der finalen Nutzerantwort ausgeschrieben werden,
aber die Kategorien FACT/LAW/INFERENCE/UNKNOWN müssen in der Antwort selbst
für den Nutzer erkennbar bleiben (z. B. durch Kennzeichnung im Fließtext).

```
Fact { id, text, source: "user_statement" | "document:<pfad>", verbatim }
LawItem { id, norm, fassung_stand, source_refs: [SourceRef], verified: bool,
          historical_note }
Inference { id, conclusion, based_on_facts: [FactID], based_on_law: [LawItemID],
            confidence_note }
Unknown { id, description, why_relevant, blocks_conclusion: [InferenceID] }

SourceRef { type: PRIMARY_SOURCE|SECONDARY_SOURCE, domain, url, retrieved_at,
            fassung_stand }
```

**Bindungsregel:** Die finale Antwort darf keine neue LawItem-Behauptung
enthalten (keinen neuen Paragraphen, keine neue Frist, keine neue Aussage
über aktuelle Rechtsprechung), die nicht vorher im Verification-Log als
LawItem erfasst und recherchiert wurde. Kein „stilles" Hinzufügen von
Rechtsbehauptungen erst im Antworttext.

## Ablauf

1. **FACT EXTRACTION** — Sammle alle relevanten Fakten ausschließlich aus
   Nutzerangaben oder vorgelegten Dokumenten/Fallakte-Dateien. Kennzeichne
   jeden Fact mit seiner Quelle.
2. **LEGAL QUESTION IDENTIFICATION** — Formuliere die konkrete(n)
   Rechtsfrage(n) und die vermutlich einschlägigen Normen.
3. **SOURCE RESEARCH** — WebSearch/WebFetch einsetzen. SECONDARY_SOURCE ist
   als Einstieg erlaubt (z. B. um überhaupt auf eine Gesetzesänderung
   aufmerksam zu werden), reicht aber für die Verifikation nicht aus.
4. **SOURCE VERIFICATION** — Mindestens eine PRIMARY_SOURCE pro konkreter
   Norm-Behauptung. Ist keine PRIMARY_SOURCE erreichbar: `verified: false`,
   Status UNKNOWN, das MUSS in der Antwort erscheinen. Prüfe außerdem, ob
   sich die Norm gegenüber einem eventuell schon in der Fallakte
   dokumentierten Stand geändert hat (`historical_note`).
5. **LEGAL ANALYSIS** — Auslegung nur auf Basis von `verified: true`
   LawItems. UNKNOWN-Items dürfen erwähnt, aber nicht als feste Grundlage
   verwendet werden.
6. **CASE APPLICATION** — Wende die verifizierten Normen auf die FACTs an;
   jede Schlussfolgerung (Inference) muss explizit auf FactIDs und
   LawItemIDs verweisen. Keine freischwebenden Schlussfolgerungen.
7. **CONTRADICTION / COUNTERARGUMENT CHECK** — Prüfe die Inferences aktiv
   gegen mögliche Gegenargumente und alternative rechtliche Einordnungen.
   Kommt der Check zu „keine gefunden", das explizit so vermerken, nicht
   stillschweigend weglassen.
8. **UNCERTAINTY CHECK** — Sammle fehlende Fakten, unverifizierte LawItems
   und offene Contradictions als Unknown-Einträge. **Wichtig:** Aus dem
   Fehlen einer Information in der vorgelegten Fallakte/den Dokumenten darf
   niemals automatisch geschlossen werden, dass diese Information nicht
   existiert — richtig ist UNKNOWN, nicht „gibt es nicht".
9. **FINAL ANSWER GATE** — Vor dem Senden prüfen:
   - Enthält die Antwort neue Rechtsbehauptungen ggü. dem Verification-Log?
     → Müssen dort als LawItem/Inference vorkommen.
   - Neue Paragraphen/Fristen? → Müssen `verified: true` mit PRIMARY_SOURCE
     sein, sonst UNKNOWN-Kennzeichnung Pflicht.
   - Werden Inferences sprachlich als Fakten dargestellt? → Umformulieren,
     Unsicherheit/Schlussfolgerungscharakter muss erkennbar bleiben.
   - Werden Unknown-Einträge als bekannt dargestellt? → Nicht zulässig.
   - Bei Fehlschlag: zurück zu Schritt 5/6, nicht senden.

## Sprachregeln

„Muss", „definitiv", „sicher", „keine Chance" und ähnliche Formulierungen
mit Gewissheitsanspruch nur verwenden, wenn die zugrunde liegende LAW- und
FACT-Basis tatsächlich verifiziert bzw. belegt ist. Bei Ermessensspielräumen
oder offenen Fragen das ausdrücklich benennen, keine falsche Sicherheit
vortäuschen (siehe auch `CLAUDE.md`, Abschnitt „Arbeitsweise/Stil").

## Historische Fallakte nicht überschreiben

Wird im Rahmen dieses Workflows ein Fehler in einer bereits bestehenden
Fallakte-Datei oder einem bereits versendeten Schreiben entdeckt (wie im
§ 147-Regressionsfall), gilt zwingend das Format aus `CLAUDE.md`, Abschnitt
„Korrektur historischer Einträge": Der ursprüngliche, damals fehlerhafte
Text bleibt wörtlich erhalten, die Korrektur wird als separater,
gekennzeichneter Block ergänzt. Kein stilles Überschreiben.

## Anwaltliche Vertretung

Dieser Skill liefert eine strukturierte, quellengestützte Analyse — keine
anwaltliche Vertretung und keine Rechtsberatung mit Gewissheitsanspruch.
Bei komplexen oder folgenschweren Konstellationen (Anklage, Untersuchungs-
haft, Verbrechenstatbestände, echte Fristen mit Rechtsfolge) ausdrücklich
auf die Hinzuziehung eines Rechtsanwalts hinweisen — aber nicht als
Ausrede benutzen, um eine konkrete, substanzielle Analyse zu vermeiden.
