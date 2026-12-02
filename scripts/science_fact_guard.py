"""Conservative publication gate for unsupported exact science measurements.

This is NOT a fact-checker. Without independently retrieved references, a
English or German educational Shorts script must not invent exact numeric measurements.
Reject-and-redraft BEFORE TTS is safer than voicing an unverified statistic.
"""
from __future__ import annotations

import re

# Detect numeric + quantitative claim, not bare dates in user-provided stories.
_MEASUREMENT = re.compile(
    r"(?<![\w])(\d+(?:[.,]\d+)*)\s*"
    r"(%|percent|percentage|prozent|°[cf]?|km/h|kph|mph|m/s|km|kilomet(?:er|re)s?|kilometern?|"
    r"met(?:er|re)s?|metern?|feet|miles?|watts?|kilowatts?|volts?|"
    r"millibars?|mbars?|mbar|pascals?|hectopascals?|hpa|"
    r"degrees?|grad|celsius|fahrenheit|kelvin|tons?|tonnes?|tonnen?|"
    r"times|people|deaths?|years?|jahren?|stunden?|sekunden?|million(?:en)?|milliarden?|billion)(?=\s|[.,!?;:]|$)",
    re.IGNORECASE
)
# Generic causal scientific explainers don't require fabricated measurements.
_GENERAL_QUESTION = re.compile(
    r"^\s*(what|why|how|can|does|do|is|are|when|"
    r"warum|wie|was|wieso|weshalb|wann|wo|wer|welche[rsnm]?|kann|können|koennen|ist|sind)\b",
    re.IGNORECASE)


def _measurement_key(match):
    number,unit=match.groups()
    # Do not silently interpret a thousands separator as a decimal.
    if re.fullmatch(r"\d+,\d{1,2}",number):
        number=number.replace(",",".")
    unit=unit.casefold()
    if re.fullmatch(r"km|kilomet(?:er|re)s?|kilometern?",unit):
        unit="km"
    elif re.fullmatch(r"met(?:er|re)s?|metern?",unit):
        unit="m"
    elif unit in ("%","percent","percentage","prozent"):
        unit="%"
    return number,unit


def validate_unsourced_quantities(script, topic: str, *, evidence=None, repair_optional_sentences=False) -> None:
    """Conservative lexical precheck, NOT semantic proof of a measurement.

    The audience-first caller supplies live evidence only when its mandatory
    independent all-claim audit still follows. Legacy callers remain strict.
    """
    if not _GENERAL_QUESTION.search(str(topic)):
        return
    supported=set()
    if getattr(evidence,"method",None)=="model_screened_reference":
        for source in evidence.sources:
            if source.get("url") and source.get("tier")!="prior_editorial_dossier":
                supported.update(_measurement_key(m) for m in _MEASUREMENT.finditer(str(source.get("excerpt",""))))
    for index, scene in enumerate(getattr(script, "scenes", []), 1):
        text=str(getattr(scene,"narration",""))
        if repair_optional_sentences and any(_measurement_key(m) not in supported for m in _MEASUREMENT.finditer(text)):
            sentences=re.split(r"(?<=[.!?])\s+",text)
            kept=[sentence for sentence in sentences if not any(_measurement_key(m) not in supported for m in _MEASUREMENT.finditer(sentence))]
            if kept and len(kept)<len(sentences):
                # Deletion only: no inferred quantity, new assertion or
                # fragment. The existing editor still checks the full answer.
                scene.narration=text=" ".join(kept).strip()
        for found in _MEASUREMENT.finditer(text):
            if _measurement_key(found) not in supported:
                raise RuntimeError(
                    f"unverified_quantitative_claim: scene {index} uses "
                    f"'{found.group(0)}' without a matching retrieved measurement")
