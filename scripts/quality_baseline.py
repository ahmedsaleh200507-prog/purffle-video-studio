"""Release comparison of actual-output reviews, not model self-ratings."""
import json
from pathlib import Path

DIMENSIONS=("technical_quality","visual_quality","visual_variety","hook","curiosity",
            "natural_spoken_language","memorable_payoff","captions")

def compare_actual_review(baseline,candidate):
    ref=baseline["reference"]
    if candidate.get("mp4_validated") is not True:
        return {"state":"technical_failure","target_met":False}
    if (candidate.get("topic")!=ref["topic"] or candidate.get("language")!=ref["language"]):
        return {"state":"different_topic","target_met":False}
    review=candidate.get("review") or {}
    if review.get("kind")!=baseline["review"]["kind"] or review.get("scope")!=baseline["review"]["scope"]:
        return {"state":"pending_comparable_actual_review","target_met":False}
    scores=review.get("scores",{})
    if any(type(scores.get(k)) is not int or not 1<=scores[k]<=10 for k in DIMENSIONS):
        return {"state":"pending_comparable_actual_review","target_met":False}
    old=baseline["review"]["scores"]
    regressions={k:{"reference":old[k],"candidate":scores[k]} for k in DIMENSIONS if scores[k]<old[k]}
    gains={k:{"reference":old[k],"candidate":scores[k]} for k in DIMENSIONS if scores[k]>old[k]}
    return {"state":"regressed" if regressions else "improved" if gains else "held",
            "regressions":regressions,"improvements":gains,
            "target_met":all(scores[k]==10 for k in DIMENSIONS)}

def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--baseline",type=Path,default=Path(__file__).resolve().parents[1]/"data"/"quality-baseline.json")
    args=parser.parse_args()
    result=compare_actual_review(json.loads(args.baseline.read_text()),json.loads(args.candidate.read_text()))
    print(json.dumps(result,indent=2))
    return 0 if result["state"] in {"held","improved"} else 1

if __name__=="__main__":
    raise SystemExit(main())
