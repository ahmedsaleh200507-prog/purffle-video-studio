"""Internal render-only preview, never a production editorial approval.

Recover an exact completed author output from a pinned validation artifact.
No new text generation or re-scoring is required to exercise the media path.
"""
import json
import os
from pathlib import Path
from production_checkpoint import read,signature
import long_team as team
import long_whole_story as whole

POLICY="unapproved-render-preview-v1"

def preview_chapters(story,identity,subject):
    if whole.canonical(story)!=story or not story or story[-1] not in '.!?\u201d\u2019"':
        raise ValueError("preview requires complete canonical spoken narration")
    from question_grounding import animal_subjects
    if animal_subjects(identity["topic"])!={subject} or subject!="lion":
        raise ValueError("this pinned preview needs the verified lion subject")
    blocks=whole.partition_story(story,identity["language"])
    # The visible subject stays the same throughout. Search angles are
    # illustrative stock themes, not assertions about exact narrated events.
    chapters=[]
    for i,block in enumerate(blocks):
        lower=block.casefold()
        if "mane" in lower or "coalition" in lower:
            query="lion male mane"
        elif "zebra" in lower or "waterhole" in lower:
            query="lion savanna walking"
        elif "ambush" in lower or "stalk" in lower or "hunt" in lower:
            query="lion stalking grass"
        elif "pride" in lower or "cubs" in lower:
            query="lion pride wildlife"
        else:
            query="lion resting savanna"
        chapters.append({"title":f"Lion footage {i+1}","visual_subject":subject,
                         "visual_search_query":query,"narration":block})
    return chapters

def validate_preview(data,identity):
    from long_quality_gate import verify_narration
    if (data.get("scope")!=identity or data.get("policy")!=POLICY
        or data.get("state")!="preview_only" or data.get("publication_ready") is not False
        or data.get("editorial_review")!="not_completed" or data.get("factual_review")!="not_completed"):
        raise ValueError("invalid unapproved preview identity")
    story=data["story"]
    if data["story_sha256"]!=signature(story):
        raise ValueError("preview story hash mismatch")
    if data.get("batch_policy"):
        from long_unique_batch import enabled,POLICY as BATCH_POLICY,chapters,slot,SUBJECTS
        if not enabled() or data["batch_policy"]!=BATCH_POLICY or data["batch_slot"]!=slot() or data["subject"]!=SUBJECTS[slot()]:
            raise ValueError("unique batch preview identity mismatch")
        expected=chapters(story,identity,data["batch_slot"])
    else:
        expected=preview_chapters(story,identity,data["subject"])
    if data["chapters"]!=expected:
        raise ValueError("preview changed narration or theme metadata")
    verify_narration(expected,identity["language"],variable=True,preview=True)
    return expected

def prepare(directory,identity):
    folder=Path(directory)
    rows=read(folder/"whole-polish-qwen38_27b.json")
    if not isinstance(rows,list) or len(rows)!=1:
        raise ValueError("missing exact completed author output")
    row=rows[0]
    raw=row.get("raw")
    if (not isinstance(raw,dict) or set(raw)!={"story"}
        or signature(raw)!=os.environ["PURFFLE_PREVIEW_RAW_SHA"]
        or row.get("state")!="rejected"
        or not str(row.get("reason","")).startswith("whole story structural capacity ")
        or row.get("revision_author",{}).get("creative_editor")!="local:gemma412b"):
        raise ValueError("preview draft provenance mismatch")
    from local_llm import MODELS
    if row["revision_author"]["creative_editor_model_sha256"]!=MODELS["gemma412b"][2]:
        raise ValueError("preview writer weights differ")
    records=[json.loads(line) for line in (folder/"model-attempts.jsonl").read_text().splitlines() if line.strip()]
    if not any(t.get("model")=="gemma412b" and t.get("role")=="whole_documentary_writer"
               and t.get("status")=="accepted_json" and t.get("category")=="none"
               and t.get("wall_seconds",0)>0 for t in records):
        raise ValueError("preview has no completed generation telemetry")
    story=whole.canonical(raw["story"])
    if signature(story)!=os.environ["PURFFLE_PREVIEW_STORY_SHA"]:
        raise ValueError("preview spoken text differs from pinned author output")
    if not str(row["reason"]).endswith(f"actual={whole.count_words(story)}"):
        raise ValueError("preview does not match recorded length rejection")
    data={"scope":identity,"policy":POLICY,"state":"preview_only","publication_ready":False,
          "editorial_review":"not_completed","factual_review":"not_completed",
          "subject":"lion","story":story,"story_sha256":signature(story),
          "raw_sha256":signature(raw),"revision_author":row["revision_author"],
          "source_run":47601584683,"source_artifact":15967887107,
          "source_rejection":row["reason"],
          "chapters":preview_chapters(story,identity,"lion")}
    validate_preview(data,identity)
    return data

if __name__=="__main__":
    from long_batch_slot import parse_long_slot
    language,topic=parse_long_slot(os.environ["LONG_SLOT_TOPIC"])
    data=prepare(os.environ["PURFFLE_PREVIEW_RECOVERY"],team.scope(topic,language))
    team.save_bundle(Path(os.environ["PURFFLE_LONG_PREVIEW"]),data)
    print("[LONG PREVIEW] exact completed draft restored;",whole.count_words(data["story"]),
          "words; editorial/factual approval not completed",flush=True)
