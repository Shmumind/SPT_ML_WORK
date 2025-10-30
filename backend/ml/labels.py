from __future__ import annotations
import re
from typing import Dict, List, Pattern

TARGET_LABELS: List[str] = [
    "Наименование", "Ед.изм.", "Кол-во", "Цена СМР", "Цена материалов", "НДС", "Прочее"
]

HEURISTIC_PATTERNS: Dict[str, List[Pattern]] = {
    "Наименование": [
        re.compile(r"\bнаимен|\bнаименование|\bработ", re.I),
        re.compile(r"\bописан|\bсодержание", re.I),
    ],
    "Ед.изм.": [
        re.compile(r"\bед\.?\s*изм|\bединиц", re.I),
        re.compile(r"\bшт\b|\bм2\b|\bм3\b|\bт\b", re.I),
    ],
    "Кол-во": [
        re.compile(r"\bкол-?во|\bколич", re.I),
        re.compile(r"\bобъем|\bобъём|\bкол-во", re.I),
    ],
    "Цена СМР": [
        re.compile(r"\bсмр|\bстоим(ость)?\s*смр", re.I),
        re.compile(r"\bработ\b.*\bцена|\bцена\b.*\bработ", re.I),
    ],
    "Цена материалов": [
        re.compile(r"\bматер|\bматериал", re.I),
        re.compile(r"\bцена\b.*\bматериал|\bматериал\b.*\bцена", re.I),
    ],
    "НДС": [
        re.compile(r"\bндс\b", re.I),
        re.compile(r"\bбез\s*ндс|\bс\s*ндс|\b%|\bпроцент", re.I),
    ],
    "Прочее": [
        re.compile(r".+", re.I),
    ],
}

def heuristic_score(label: str, header: str, sample: str) -> float:
    text = f"{header} {sample}".strip()
    if not text:
        return 0.0
    pats = HEURISTIC_PATTERNS.get(label, [])
    hits = 0
    for p in pats:
        if p.search(text):
            hits += 1
    if hits == 0:
        return 0.0
    return min(0.95, 0.5 + 0.25 * hits)
