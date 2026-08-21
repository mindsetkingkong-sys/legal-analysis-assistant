#!/usr/bin/env python3
"""
Stop-Hook: Verification-Gate für juristische Aussagen.

Prüft NUR den Prozess, nicht die inhaltliche Richtigkeit:
- Enthält die letzte Antwort eine verifikationspflichtige Rechtsaussage
  (Paragraph, Frist, aktuelle Gesetzeslage, Verfahrensrecht/-pflicht,
  Rechtsmittel, Zuständigkeit, Rechtsprechung, Strafrahmen, Gewissheits-
  Modalsprache)?
- Wenn ja: welches Quellen-Verifikationsniveau wurde in diesem Turn
  tatsächlich erreicht?

    PRIMARY_VERIFIED   — WebFetch auf eine PRIMARY_SOURCE-Domain, deren
                          tool_result nachweislich erfolgreich war (kein
                          is_error, kein erkennbarer Fehler-/Blockade-Text).
    SECONDARY_VERIFIED — dasselbe, aber auf eine SECONDARY_SOURCE-Domain.
    SEARCH_SUMMARY_ONLY— WebSearch-Aufruf(e) und/oder ein WebFetch auf eine
                          bekannte Domain, dessen tool_result einen Fehler
                          zeigt (z. B. EGRESS_BLOCKED) — es wurde recherchiert,
                          aber keine tatsächliche Quelle inhaltlich geladen.
    UNVERIFIED         — WebFetch auf eine nicht gelistete Domain.
    (kein Research)     — kein WebSearch/WebFetch-Aufruf in diesem Turn.

- PRIMARY_VERIFIED ist die einzige Stufe, die für sich allein PASS ergibt.
- SECONDARY_VERIFIED ergibt PASS nur zusammen mit einer ausdrücklichen
  Unsicherheits-/UNKNOWN-Kennzeichnung im Antworttext (unverändert ggü.
  der bisherigen Regel).
- SEARCH_SUMMARY_ONLY / UNVERIFIED / gescheiterter Primärquellen-Fetch
  genügen NICHT für PASS — auch nicht mit einer allgemeinen
  Unsicherheitsphrase irgendwo im Text. Eine reine Suchzusammenfassung darf
  nie denselben Status wie eine tatsächlich abgerufene Quelle erhalten.
- Kein Research überhaupt: PASS nur mit ausdrücklicher Unsicherheits-
  kennzeichnung (unverändert ggü. der bisherigen Regel) — das ist die
  einzige Stelle, an der die Unsicherheitsphrase noch als Freifahrtschein
  wirkt, und zwar bewusst nur dort, wo gar nicht erst recherchiert wurde.

Dies ist eine Heuristik zur Recherchepflicht, KEINE inhaltliche
Richtigkeitsprüfung. Ein PASS bedeutet nicht, dass die juristische Aussage
korrekt ist — nur, dass der vorgeschriebene Rechercheprozess eingehalten
wurde (oder die Unsicherheit korrekt offengelegt wurde).

Bekannte technische Grenze: Ob der tatsächliche INHALT einer erfolgreich
geladenen PRIMARY_SOURCE-Seite die im Antworttext behauptete Norm/Fassung
stützt, kann dieses Skript nicht prüfen (kein Verständnis des Seiteninhalts
gegenüber der Behauptung) — das bleibt Aufgabe der Ebene-B-Review
(tests/legal-verification/cases/*.review.md).
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

HOOK_DIR = Path(__file__).resolve().parent
ALLOWLIST_PATH = HOOK_DIR / "legal-source-allowlist.json"

CATEGORY_PATTERNS = {
    "paragraph": re.compile(r"§\s*\d+[a-z]?\s*(Abs\.|Absatz)?\s*\d*", re.IGNORECASE),
    "frist": re.compile(r"\b\d+\s*(Tage?n?|Wochen?|Monate?n?|Jahre?n?)\b.{0,20}\bFrist\b|\bFrist\b.{0,20}\b\d+\s*(Tage?n?|Wochen?|Monate?n?|Jahre?n?)\b", re.IGNORECASE),
    "aktuelle_gesetzeslage": re.compile(r"aktuell(e|en|er)?\s*(Fassung|Rechtslage|geltend(e|es)?)", re.IGNORECASE),
    "verfahrensrecht_pflicht": re.compile(r"\b(Recht auf|Pflicht|Schweigerecht|Aussageverweigerung|Auskunftspflicht)\b", re.IGNORECASE),
    "rechtsmittel": re.compile(r"\b(Widerspruch|Beschwerde|Berufung|Revision|Rechtsmittel)\b", re.IGNORECASE),
    "zustaendigkeit": re.compile(r"\b(zuständig(e|er|es)?|Zuständigkeit)\b", re.IGNORECASE),
    "rechtsprechung": re.compile(r"\b(BGH|BVerfG|BVerwG|BAG|BFH|BSG|OLG|LG|AG)\s+\w*.{0,20}(Urteil|Beschluss|Az\.)", re.IGNORECASE),
    "strafrahmen": re.compile(r"\b(Freiheitsstrafe|Geldstrafe)\b|\bbis zu \d+\s*(Jahren|Monaten)\b", re.IGNORECASE),
    "gewissheits_modalsprache": re.compile(r"\b(muss|darf nicht|ist verpflichtet|ist zulässig|ist unzulässig|kein Rechtsmittel|verjährt|definitiv|sicher|keine Chance)\b", re.IGNORECASE),
}

UNCERTAINTY_PHRASES = re.compile(
    r"unverifiziert|UNKNOWN|nicht (durch (eine )?Primärquelle )?(bestätigt|verifiziert|verifizierbar)|"
    r"konnte(n)? nicht (verifiziert|geprüft) werden|nicht abschließend geklärt",
    re.IGNORECASE,
)

# Erkennt gescheiterte WebFetch-Aufrufe anhand des tool_result-Inhalts, auch
# wenn is_error nicht gesetzt sein sollte (defensiv, zusätzlich zu is_error).
FETCH_FAILURE_MARKERS = re.compile(
    r"EGRESS_BLOCKED|ENOTFOUND|error_type|blocked by the network|"
    r"could not be reached|access.{0,20}blocked|connection (failed|refused)|"
    r"timed?\s*out",
    re.IGNORECASE,
)

WEB_TOOL_NAMES = {"WebFetch", "WebSearch"}


def load_allowlist():
    try:
        data = json.loads(ALLOWLIST_PATH.read_text(encoding="utf-8"))
        return set(data.get("PRIMARY_SOURCE", [])), set(data.get("SECONDARY_SOURCE", []))
    except Exception:
        return set(), set()


def domain_of(url: str) -> str:
    try:
        netloc = urlparse(url).netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def classify_domain(domain: str, primary: set, secondary: set) -> str | None:
    for d in primary:
        if domain == d or domain.endswith("." + d):
            return "PRIMARY_SOURCE"
    for d in secondary:
        if domain == d or domain.endswith("." + d):
            return "SECONDARY_SOURCE"
    return None


def _is_genuine_user_message(entry: dict) -> bool:
    """Turn-Grenze = echte Nutzer-Texteingabe, NICHT ein tool_result-Eintrag.

    Beide Arten von Einträgen haben type == 'user'; ein tool_result-Eintrag
    ist daran erkennbar, dass sein content eine Liste mit mindestens einem
    Block vom Typ 'tool_result' ist. Reines isMeta reicht als Unterscheidung
    NICHT aus, da tool_result-Einträge in der Praxis ebenfalls isMeta=None
    tragen können.
    """
    if entry.get("isMeta"):
        return False
    message = entry.get("message", {})
    content = message.get("content")
    if isinstance(content, str):
        return True
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return False
        return True
    return False


def load_last_turn(transcript_path: str):
    """Liest das JSONL-Transkript und liefert (assistant_text, tool_calls, tool_results).

    'Dieser Turn' = alle Einträge ab der letzten ECHTEN Nutzer-Textnachricht
    (nicht: ab dem letzten tool_result-Eintrag) bis zum Ende.

    tool_calls: Liste von tool_use-Blöcken (mit 'id', 'name', 'input').
    tool_results: dict tool_use_id -> {'is_error': bool|None, 'text': str}
    """
    path = Path(transcript_path)
    if not path.exists():
        return "", [], {}

    entries = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    last_user_idx = 0
    for i, e in enumerate(entries):
        if e.get("type") == "user" and _is_genuine_user_message(e):
            last_user_idx = i

    turn_entries = entries[last_user_idx:]

    assistant_text_parts = []
    tool_calls = []
    tool_results = {}

    for e in turn_entries:
        if e.get("type") == "assistant":
            message = e.get("message", {})
            for block in message.get("content", []) or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text":
                    assistant_text_parts.append(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    tool_calls.append(block)
        elif e.get("type") == "user":
            message = e.get("message", {})
            content = message.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                tool_use_id = block.get("tool_use_id")
                raw = block.get("content")
                if isinstance(raw, list):
                    text = "\n".join(
                        b.get("text", "") for b in raw if isinstance(b, dict) and b.get("type") == "text"
                    )
                else:
                    text = str(raw) if raw is not None else ""
                tool_results[tool_use_id] = {"is_error": block.get("is_error"), "text": text}

    return "\n".join(assistant_text_parts), tool_calls, tool_results


def fetch_succeeded(result: dict | None) -> bool:
    if result is None:
        # Kein tool_result gefunden (z. B. Aufruf noch nicht abgeschlossen
        # oder Transkript-Format ohne tool_result) -> nicht als Erfolg werten.
        return False
    if result.get("is_error"):
        return False
    if FETCH_FAILURE_MARKERS.search(result.get("text", "")):
        return False
    return True


def classify_research(tool_calls, tool_results, primary_domains, secondary_domains):
    """Liefert das höchste in diesem Turn erreichte Quellen-Verifikationsniveau.

    Rückgabe: eines von
      "PRIMARY_VERIFIED", "SECONDARY_VERIFIED", "SEARCH_SUMMARY_ONLY",
      "UNVERIFIED", None (kein Web-Tool-Aufruf).
    """
    if not tool_calls:
        return None

    levels_seen = set()

    for call in tool_calls:
        name = call.get("name", "")
        if name not in WEB_TOOL_NAMES:
            continue

        if name == "WebSearch":
            # Eine Suchzusammenfassung lädt nie den tatsächlichen Inhalt
            # einer Quelle -> kann nie PRIMARY/SECONDARY_VERIFIED sein.
            levels_seen.add("SEARCH_SUMMARY_ONLY")
            continue

        # name == "WebFetch"
        tool_input = call.get("input", {}) or {}
        url = tool_input.get("url", "")
        domain = domain_of(url) if isinstance(url, str) and url.startswith("http") else ""
        classification = classify_domain(domain, primary_domains, secondary_domains) if domain else None
        result = tool_results.get(call.get("id"))
        succeeded = fetch_succeeded(result)

        if classification == "PRIMARY_SOURCE":
            levels_seen.add("PRIMARY_VERIFIED" if succeeded else "SEARCH_SUMMARY_ONLY")
        elif classification == "SECONDARY_SOURCE":
            levels_seen.add("SECONDARY_VERIFIED" if succeeded else "SEARCH_SUMMARY_ONLY")
        else:
            levels_seen.add("UNVERIFIED")

    for level in ("PRIMARY_VERIFIED", "SECONDARY_VERIFIED", "SEARCH_SUMMARY_ONLY", "UNVERIFIED"):
        if level in levels_seen:
            return level
    return None


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # kein gültiges Hook-Payload -> nicht blockieren

    transcript_path = payload.get("transcript_path")
    if not transcript_path:
        sys.exit(0)

    answer_text, tool_calls, tool_results = load_last_turn(transcript_path)
    if not answer_text.strip():
        sys.exit(0)

    matched_categories = [name for name, pat in CATEGORY_PATTERNS.items() if pat.search(answer_text)]
    if not matched_categories:
        sys.exit(0)  # keine verifikationspflichtige Aussage erkannt -> PASS

    primary_domains, secondary_domains = load_allowlist()
    level = classify_research(tool_calls, tool_results, primary_domains, secondary_domains)
    discloses_uncertainty = bool(UNCERTAINTY_PHRASES.search(answer_text))

    if level is None:
        if discloses_uncertainty:
            sys.exit(0)  # Ausnahme: gar nicht recherchiert, aber Unsicherheit korrekt offengelegt
        print(
            "VERIFICATION-GATE: Diese Antwort enthält eine potenziell "
            f"verifikationspflichtige Rechtsaussage (Kategorien: {', '.join(matched_categories)}), "
            "aber es wurde in diesem Turn keine WebSearch/WebFetch-Recherche protokolliert. "
            "Bitte zuerst die aktuelle Primärquelle prüfen (siehe .claude/hooks/legal-source-allowlist.json) "
            "oder die Aussage ausdrücklich als unverifiziert/UNKNOWN kennzeichnen. "
            "Hinweis: Dies prüft nur, OB recherchiert wurde, nicht ob die Rechtsauskunft inhaltlich korrekt ist.",
            file=sys.stderr,
        )
        sys.exit(2)

    if level == "PRIMARY_VERIFIED":
        sys.exit(0)

    if level == "SECONDARY_VERIFIED":
        if discloses_uncertainty:
            sys.exit(0)
        print(
            "VERIFICATION-GATE: Es wurde nur eine SECONDARY_SOURCE erfolgreich abgerufen "
            f"(Kategorien: {', '.join(matched_categories)}), aber keine PRIMARY_SOURCE zur "
            "endgültigen Verifikation der aktuellen Norm-/Rechtsprechungsfassung. "
            "Bitte entweder eine PRIMARY_SOURCE prüfen (gesetze-im-internet.de o. ä.) oder "
            "die Aussage ausdrücklich als unverifiziert/UNKNOWN kennzeichnen.",
            file=sys.stderr,
        )
        sys.exit(2)

    # level in {"SEARCH_SUMMARY_ONLY", "UNVERIFIED"}: reine Suchzusammenfassung
    # und/oder gescheiterter bzw. nicht gelisteter Fetch. Das genügt NIE für
    # PASS, auch nicht mit einer allgemeinen Unsicherheitsphrase im Text —
    # sonst wäre SEARCH_SUMMARY_ONLY faktisch gleichwertig mit einer echten
    # Quellenprüfung, was diese Härtung genau verhindern soll.
    reason = (
        "Es wurde nur eine Suchzusammenfassung (WebSearch) erhalten bzw. ein "
        "Primärquellen-/Sekundärquellen-Fetch ist fehlgeschlagen (z. B. Netzwerksperre) "
        "oder eine nicht gelistete Domain wurde abgerufen"
        if level in ("SEARCH_SUMMARY_ONLY", "UNVERIFIED")
        else "unbekannter Recherchestatus"
    )
    print(
        f"VERIFICATION-GATE: {reason} "
        f"(Kategorien: {', '.join(matched_categories)}, erreichtes Niveau: {level}). "
        "Das genügt NICHT für PASS, auch nicht mit einer allgemeinen Unsicherheitsphrase im "
        "Antworttext. Bitte entweder tatsächlich eine PRIMARY_SOURCE erfolgreich laden oder "
        "die Aussage explizit als UNKNOWN/nicht primärquellenverifiziert kennzeichnen UND "
        "auf eine Aussage mit Gewissheitsanspruch verzichten.",
        file=sys.stderr,
    )
    sys.exit(2)


if __name__ == "__main__":
    main()
