"""Bounded recovery of a technical fact-review failure, not verdict shopping."""
def independent_fact_review(llm, topic, screenplay, evidence, anchors, excluded):
    from cloud_model_router import model_role
    from editorial_quality import audit_claim_support
    excluded=set(excluded)
    failed=set()
    history=[]
    for attempt in range(2):
        with model_role("fact_reviewer",exclude=excluded|failed,allow_reuse=False) as role:
            verdict=audit_claim_support(llm,topic,screenplay,evidence,anchors,
                retry_reason=history[-1]["reason"] if history else "")
        accepted=set(role["accepted"])
        if accepted & (excluded|failed):
            verdict={"state":"unavailable","reason":"Fact reviewer independence violation"}
        elif verdict["state"]=="passed" and not accepted:
            verdict={"state":"unavailable","reason":"Positive review lacks independent reviewer provenance"}
        elif verdict["state"] in ("passed","rejected"):
            return {**verdict,"technical_attempts":history},role
        history.append({"reason":str(verdict.get("reason","Incomplete fact review")),"models":sorted(accepted)})
        failed.update(accepted)
    return {"state":"unavailable","reason":history[-1]["reason"],"technical_attempts":history},{"accepted":[]}
