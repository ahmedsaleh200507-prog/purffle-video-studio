"""Conservative deterministic writer preflight; not semantic fact verification."""
import re
import unicodedata

_EN = set("the a an is are was were it its this that these those of to for with and or but not can could they their them from by as when why how what which you your does do have has".split())
_DE = set("der die das den dem des ein eine einer einen einem ist sind war waren es sie ihr ihre ihren nicht und oder aber zu im ins mit von für auf aus sich dass weil kann können wird werden wie warum was du dein wenn durch beim zum zur".split())
_SHARED = _EN & _DE
_EN -= _SHARED
_DE -= _SHARED

def words(text):
    return re.findall(r"[^\W\d_]+", unicodedata.normalize("NFKC", str(text)).casefold())

def units(text):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", str(text)) if x.strip()]

def wrong_language(text, language, *, title=False):
    lang = str(language or "").lower()[:2]
    if lang not in ("en", "de"):
        return False
    tokens = words(text)
    own, other = (_EN, _DE) if lang == "en" else (_DE, _EN)
    def wrong(part, minimum):
        a = sum(w in own for w in part)
        b = sum(w in other for w in part)
        return b >= minimum and b >= 2 * max(1, a)
    if wrong(tokens, 2 if title else 3):
        return True
    if title:
        return False
    return any(wrong(tokens[i:i+10], 3) for i in range(max(0, len(tokens)-9)))

def language_issues(draft, language):
    issues = []
    if wrong_language(draft.get("title", ""), language, title=True):
        issues.append("wrong_language:title")
    for i, block in enumerate(draft.get("narration", []), 1):
        if wrong_language(block, language):
            issues.append(f"wrong_language:block:{i}")
        for j, sentence in enumerate(units(block), 1):
            if len(words(sentence)) >= 5 and wrong_language(sentence, language):
                issues.append(f"wrong_language:sentence:{i}:{j}")
    return issues

def normalized(text):
    # Keep digits: different measurements must not be conflated.
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", str(text)).casefold()))

def repetition_issues(draft):
    issues = []
    seen_blocks = {}
    seen_sentences = {}
    for i, block in enumerate(draft.get("narration", []), 1):
        key = normalized(block)
        if key in seen_blocks and key:
            issues.append(f"duplicate_block:{seen_blocks[key]}:{i}")
        seen_blocks[key] = i
        for sentence in units(block):
            key = normalized(sentence)
            if len(key) >= 5:
                if key in seen_sentences:
                    issues.append(f"duplicate_sentence:{seen_sentences[key]}:{i}")
                seen_sentences[key] = i
    return issues

def preflight_issues(draft, language):
    return language_issues(draft, language) + repetition_issues(draft)


def repetition_advisories(draft):
    """Lexical overlap only: send likely paraphrases to the editor, do not reject."""
    from difflib import SequenceMatcher
    blocks=[normalized(x) for x in draft.get("narration",[])]
    warnings=[]
    for i, left in enumerate(blocks):
        for j,right in enumerate(blocks[i+1:],i+1):
            if min(len(left),len(right))<8:
                continue
            ratio=SequenceMatcher(None,left,right,autojunk=False).ratio()
            if ratio>=.65:
                warnings.append({"first_scene":i+1,"second_scene":j+1,
                                 "lexical_similarity":round(ratio,3)})
    return warnings
