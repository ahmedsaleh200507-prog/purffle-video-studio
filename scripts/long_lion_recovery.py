"""Resume the exact incomplete lion batch, not its authoring pipeline.

Pre-reserve all already-rendered sources, revalidate stored files and scope,
and collect only new relevant footage. Separate from normal production.
"""
import os
import shutil
from pathlib import Path
from production_checkpoint import Checkpoint,read,write,signature,digest
import long_team as team
import long_unique_batch as batch

ORIGIN_RUN="47665943568"
ORIGIN_SHA="81a2c2461f97e6bfc39bd367a024c1ee9d010c42"
PREVIEW_SHA="eecc8aabb6bf124ade5d210c7405d4f4083fb69d0e5d181f8d2d4e6a5378c3ee"
CREDITS_SHA="bfa2b9c6b557983c8e520d3f65a70a72a689c39fd80940b12f998dafdc2dd375"
COMPLETED=(1,2,3,5)
TOPIC=batch.TOPICS["lion"]

def enabled():
    return os.getenv("PURFFLE_LION_RECOVERY")=="1"

def previous_scope():
    return {**team.scope(TOPIC,"en"),"revision":ORIGIN_SHA,"run_id":ORIGIN_RUN}

def recover():
    from long_preview import validate_preview
    from local_voice import provenance
    source=Path("lion-recovery-input")
    identity=team.scope(TOPIC,"en")
    old=team.load_bundle(source/"batch-preview/preview.json",previous_scope())
    credits=read(source/"long_video_output/result/credits.json")
    if signature(old)!=PREVIEW_SHA or signature(credits)!=CREDITS_SHA:
        raise ValueError("pinned partial artifact differs")
    if sorted({c["chapter"] for c in credits})!=list(COMPLETED):
        raise ValueError("unexpected completed chapter set")
    batch.validate_credits(credits)
    old_store=Checkpoint(source/"long_video_output/checkpoints",TOPIC,"en",ORIGIN_SHA)
    new_store=Checkpoint(Path("long_video_output/checkpoints"),TOPIC,"en",identity["revision"])
    old_ledger={"policy":batch.POLICY,"run_id":ORIGIN_RUN,"revision":ORIGIN_SHA,"slots":[],"credits":[]}
    new_ledger=batch.previous()
    out={**old,"scope":identity,"recovery_origin":{"run_id":ORIGIN_RUN,"revision":ORIGIN_SHA,
                 "preview_sha256":PREVIEW_SHA,"credits_sha256":CREDITS_SHA,"completed_chapters":list(COMPLETED)}}
    validate_preview(out,identity)
    recovered=[]
    for i,chapter in enumerate(old["chapters"],1):
        vk=f"voice-{i:02d}"
        vi=[chapter["narration"],"en",provenance("en")["model_sha256"]]
        voice=old_store.get_file(vk,vi,".wav")
        if voice is None:
            raise ValueError("original voice checkpoint invalid: "+vk)
        wav,info=voice
        new_store.store_file(vk,vi,wav,info)
        if i not in COMPLETED:
            continue
        ck=f"chapter-{i:02d}"
        prefix=[chapter,digest(wav),"en","verified-theme-only-v1","unapproved-preview-v1",batch.POLICY]
        clip=old_store.get_file(ck,[*prefix,signature(old_ledger)],".mp4")
        if clip is None:
            raise ValueError("original chapter checkpoint invalid: "+ck)
        mp4,meta=clip
        if meta["credits"]!=[c for c in credits if c["chapter"]==i] or meta.get("recovery"):
            raise ValueError("original chapter credits mismatch")
        saved=new_store.store_file(ck,[*prefix,signature(new_ledger)],mp4,meta)
        recovered.append({"chapter":i,"sha256":digest(saved)})
    team.save_bundle(Path("batch-preview/preview.json"),out)
    write(Path("batch-preview/recovered-credits.json"),credits)
    write(Path("batch-preview/recovery.json"),{"origin_run":ORIGIN_RUN,"recovered_chapters":recovered,
          "recovered_voice_count":len(old["chapters"]),"story_sha256":old["story_sha256"]})
    Path("batch-preview/narration.txt").write_text(old["story"]+"\n",encoding="utf8")
    print("[LION RECOVERY] exact original narration; 10 voices and 4 completed chapters restored",flush=True)

def reserved():
    rows=read(Path("batch-preview/recovered-credits.json"))
    if signature(rows)!=CREDITS_SHA:
        raise ValueError("recovery source reservation missing")
    return rows

def landscape(q):
    # Permit 720p real camera sources, prioritizing native HD in sorting.
    w,h=int(q["width"]),int(q["height"])
    return w>=1280 and h>=720 and w/h>=1.30 and min(w,h*16/9)>=1280 and min(h,w*9/16)>=720

def extra_themes(chapter):
    text=chapter["narration"].casefold()
    pairs=[]
    def add(s,*q):
        pairs.extend((s,x) for x in q)
    if "zebra" in text:
        add("zebra","zebra","zebras","plains zebra","zebra herd","zebra drinking","zebra safari","zebra grazing")
    if "buffalo" in text:
        add("buffalo","buffalo","african buffalo","cape buffalo","buffalo herd")
    if "baboon" in text:
        add("baboon","baboon","baboons wildlife","baboon savanna")
    if "woodland" in text or "grassland" in text or "savanna" in text or "landscape" in text:
        add("savanna","savanna","african savanna","savannah wildlife","african grassland")
    if "waterhole" in text:
        add("waterhole","african waterhole","savanna waterhole","wildlife waterhole")
    add("lion","lion","lions","lioness","african lion","lion africa","lion safari",
        "lioness africa","lion wildlife","wild lions","lion male","male lion","lion walking","lion resting",
        "lion wild animal","lion pride","lion in grass","lion yawn","lion roar")
    return pairs

def choose_coverage(seconds,rows):
    """Use a small varied set of naturally longer intervals, not repeated cuts."""
    from theme_montage import allocate_durations
    ranked=sorted(range(len(rows)),key=lambda i:(rows[i][1],rows[i][2]["theme_rank"]),reverse=True)
    chosen=[]
    for i in ranked:
        chosen.append(i)
        if sum(rows[j][1] for j in chosen)+1e-6>=seconds:
            return chosen,allocate_durations(seconds,[rows[j][1] for j in chosen])
    raise RuntimeError("insufficient real nonrepeating footage")

if __name__=="__main__":
    recover()
