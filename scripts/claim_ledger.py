"""Material-claim evidence ledger. Structural integrity is not scientific truth."""
import re
import unicodedata

STATUSES = ("supported", "citation_mismatch", "unsupported_claim", "missing_evidence", "ambiguous_context", "nonfactual")

def normalize(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(text)).strip()).casefold()

def schema(passages, count):
    return {"type":"array","minItems":count,"maxItems":24,"items":{"type":"object","properties":{
        "scene":{"type":"integer","minimum":1,"maximum":count},
        "claim":{"type":"string","minLength":1},
        "status":{"type":"string","enum":list(STATUSES)},
        "passage_ids":{"type":"array","maxItems":3,"uniqueItems":True,
                       "items":{"type":"string","enum":list(passages)}},
        "context":{"type":"string"}},
        "required":["scene","claim","status","passage_ids","context"],"additionalProperties":False}}

def validate(rows, texts, passages, *, passed=False):
    if not isinstance(rows,list) or not rows or len(rows)>24:
        raise ValueError("missing claim ledger")
    output=[]
    seen=set()
    covered=set()
    for row in rows:
        scene, claim, status, ids, context=(row[k] for k in ("scene","claim","status","passage_ids","context"))
        if type(scene) is not int or not 1<=scene<=len(texts) or not isinstance(claim,str) or not normalize(claim) or normalize(claim) not in normalize(texts[scene-1]):
            raise ValueError("claim must be a verbatim span of the stated narration block")
        if status not in STATUSES or not isinstance(context,str) or not isinstance(ids,list) or len(ids)>3 or len(set(ids))!=len(ids) or any(pid not in passages for pid in ids):
            raise ValueError("invalid claim status or source passage")
        if status in ("supported","citation_mismatch") and not ids:
            raise ValueError("support requires a retrieved passage")
        if status=="nonfactual" and (ids or not context.strip()):
            raise ValueError("nonfactual classification requires explanation and no source")
        if passed and status not in ("supported","nonfactual"):
            raise ValueError("positive review conflicts with claim status")
        key=(scene,normalize(claim))
        if key in seen:
            raise ValueError("duplicate claim")
        seen.add(key)
        covered.add(scene)
        output.append({"claim_id":len(output)+1,"scene":scene,"claim":claim,
                       "status":status,"context":context,"evidence":[
                           {"passage_id":pid,"source_id":passages[pid][0],"quote":passages[pid][1]}
                           for pid in ids]})
    if covered!=set(range(1,len(texts)+1)):
        raise ValueError("claim ledger omitted a narration block")
    if passed and not any(row["status"]=="supported" for row in output):
        raise ValueError("no supported scientific claims")
    # Require text coverage (not semantic completeness): every sentence must
    # overlap a quoted claim span. A verifier still decides entailment.
    from writer_preflight import units, normalized
    for scene, text in enumerate(texts,1):
        scene_rows=[normalized(row["claim"]) for row in output if row["scene"]==scene]
        for sentence in units(text):
            tokens=normalized(sentence)
            if tokens and not any(any(tokens[i:i+len(span)]==span for i in range(len(tokens)-len(span)+1))
                                  or any(span[i:i+len(tokens)]==tokens for i in range(len(span)-len(tokens)+1))
                                  for span in scene_rows if span):
                raise ValueError("claim ledger omitted a spoken sentence")
    return output


def validate_saved(rows,texts,evidence):
    """Check exact saved quote/ID bindings before resuming an approved story."""
    from science_sources import literal_source_passages
    import os
    indexed=(os.getenv("PURFFLE_EVIDENCE_ANCHORS")=="1" and
             os.getenv("PURFFLE_ANSWER_FIRST_RESEARCH")=="1")
    passages=literal_source_passages(evidence,include_pairs=not indexed)
    try:
        raw=[{"scene":r["scene"],"claim":r["claim"],"status":r["status"],
              "context":r["context"],"passage_ids":[e["passage_id"] for e in r["evidence"]]}
             for r in rows]
        return validate(raw,texts,passages,passed=True)==rows
    except (ValueError,TypeError,KeyError,AttributeError):
        return False
