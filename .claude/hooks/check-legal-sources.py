#!/usr/bin/env python3
"""
Stop-Hook: Verification-Gate für juristische Aussagen.

Prüft NUR den Prozess, nicht die inhaltliche Richtigkeit:
- Enthält die letzte Antwort eine verifikationspflichtige Rechtsaussage
  (Paragraph, Frist, aktuelle Gesetzeslage, Verfahrensrecht/-pflicht,
  Rechtsmittel, Zuständigkeit, Rechtsprechung, Strafrahmen, Gewissheits-
  Modalsprache)?
- Wenn ja: wurde in diesem Turn recherchiert (WebSearch/WebFetch)?
- Wurde dabei eine PRIMARY_SOURCE-Domain aufgerufen, oder nur SECONDARY_SOURCE
  (dann muss die Antwort selbst eine Unsicherheits-/UNKNOWN-Kennzeichnung
  enthalten)?
- Ausnahme: Antwort kennzeichnet die Aussage bereits ausdrücklich als
  unverifiziert/UNKNOWN → PASS trotz fehlender Recherche.

Dies ist eine Heuristik zur Recherchepflicht, KEINE inhaltliche
Richtigkeitsprüfung. Ein PASS bedeutet nicht, dass die juristische Aussage
korrekt ist — nur, dass der vorgeschriebene Rechercheprozess eingehalten
wurde (oder die Unsicherheit offengelegt wurde).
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


def load_last_turn(transcript_path: str):
    """Liest das JSONL-Transkript und liefert (assistant_text, tool_calls_this_turn).

    'Dieser Turn' = alle Einträge ab der letzten user-Nachricht bis zum Ende.
    """
    path = Path(transcript_path)
    if not path.exists():
        return "", []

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
        if e.get("type") == "user" and not e.get("isMeta"):
            last_user_idx = i

    turn_entries = entries[last_user_idx:]

    assistant_text_parts = []
    tool_calls = []
    for e in turn_entries:
        if e.get("type") != "assistant":
            continue
        message = e.get("message", {})
        for block in message.get("content", []) or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                assistant_text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                tool_calls.append(block)

    return "\n".join(assistant_text_parts), tool_calls


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # kein gültiges Hook-Payload -> nicht blockieren

    transcript_path = payload.get("transcript_path")
    if not transcript_path:
        sys.exit(0)

    answer_text, tool_calls = load_last_turn(transcript_path)
    if not answer_text.strip():
        sys.exit(0)

    matched_categories = [name for name, pat in CATEGORY_PATTERNS.items() if pat.search(answer_text)]
    if not matched_categories:
        sys.exit(0)  # keine verifikationspflichtige Aussage erkannt -> PASS

    primary_domains, secondary_domains = load_allowlist()

    researched_urls = []
    for call in tool_calls:
        name = call.get("name", "")
        if name not in WEB_TOOL_NAMES:
            continue
        tool_input = call.get("input", {}) or {}
        url = tool_input.get("url") or tool_input.get("query", "")
        researched_urls.append(url)

    source_types = set()
    for url in researched_urls:
        domain = domain_of(url) if url.startswith("http") else ""
        if domain:
            classification = classify_domain(domain, primary_domains, secondary_domains)
            if classification:
                source_types.add(classification)

    has_research = len(tool_calls) > 0
    has_primary = "PRIMARY_SOURCE" in source_types
    has_secondary_only = source_types == {"SECONDARY_SOURCE"}
    discloses_uncertainty = bool(UNCERTAINTY_PHRASES.search(answer_text))

    if not has_research:
        if discloses_uncertainty:
            sys.exit(0)  # Ausnahme: Unsicherheit korrekt offengelegt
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

    if not has_primary and has_secondary_only and not discloses_uncertainty:
        print(
            "VERIFICATION-GATE: Es wurde nur eine SECONDARY_SOURCE aufgerufen "
            f"(Kategorien: {', '.join(matched_categories)}), aber keine PRIMARY_SOURCE zur "
            "endgültigen Verifikation der aktuellen Norm-/Rechtsprechungsfassung. "
            "Bitte entweder eine PRIMARY_SOURCE prüfen (gesetze-im-internet.de o. ä.) oder "
            "die Aussage ausdrücklich als unverifiziert/UNKNOWN kennzeichnen.",
            file=sys.stderr,
        )
        sys.exit(2)

    if not has_primary and not source_types and not discloses_uncertainty:
        print(
            "VERIFICATION-GATE: Es wurde recherchiert, aber keine der aufgerufenen Quellen "
            f"steht auf der Primär-/Sekundärquellen-Allowlist (Kategorien: {', '.join(matched_categories)}). "
            "Bitte eine anerkannte Primärquelle prüfen oder die Unsicherheit ausdrücklich kennzeichnen.",
            file=sys.stderr,
        )
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
