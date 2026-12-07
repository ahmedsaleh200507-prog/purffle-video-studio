"""Minimal, explicit photo-based Shorts fallback for a verified failed job.
The image is illustrative and labeled; this is never a moving-footage or
independently fact-reviewed production approval. Reuse the exact native voice.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import urllib.request
import wave

PHOTO_URL="https://upload.wikimedia.org/wikipedia/commons/f/f9/Mareel_-_Bioluminescence_in_Norra_Grundsund_harbor_2.jpg"
PHOTO_PAGE="https://commons.wikimedia.org/w/index.php?title=File:Mareel_-_Bioluminescence_in_Norra_Grundsund_harbor_2.jpg&oldid=1018248346"
TOPIC="Why does the ocean glow blue at night?"
SCRIPT_SHA="4d4ad10d0cb7ea3d4fb5ee05c28d95bc2efbf47df1f106db7b91fec06a775fd2"
VOICE_SHA="5bfa93f22aa0e0065fa65a85e6ef4672ebab5eb9e24b3e42a9f4ab6709745ea2"
ALIGNMENT_SHA="38aa13fc0e8b336eed19a6aef17cc779e4d7097fd4838169c0c67370e5cf7d91"
MODEL_SHA="abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2"

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path,data):
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")

def run(args,timeout=180):
    return subprocess.run(args,check=True,timeout=timeout,capture_output=True,text=True)

def stamp(t):
    ms=round(t*1000)
    h,ms=divmod(ms,3600000)
    m,ms=divmod(ms,60000)
    s,ms=divmod(ms,1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def aligned_inputs(source):
    source=Path(source)
    script_path=source/"finished/video_01/reviewed-script.json"
    assert sha(script_path)==SCRIPT_SHA
    story=json.loads(script_path.read_text())
    assert story["topic"]==TOPIC and story["language"]=="en" and story["reviewed"] is False
    text=" ".join(s["narration"] for s in story["scenes"])
    rows=list(source.glob("media_cache/production-checkpoints/*/voice.json"))
    assert len(rows)==1 and sha(rows[0])==ALIGNMENT_SHA
    v=json.loads(rows[0].read_text())["value"]
    assert v["name"]=="voice.wav" and v["sha256"]==VOICE_SHA
    audio=rows[0].with_name("voice.wav")
    assert sha(audio)==VOICE_SHA
    meta=v["metadata"]
    assert meta["provenance"]["model_sha256"]==MODEL_SHA and meta["timing"]=="aligned"
    words=meta["words"]
    with wave.open(str(audio),"rb") as wav:
        duration=wav.getnframes()/wav.getframerate()
    assert abs(duration-meta["duration"])<.001 and 0<duration<59
    def tokens(s):
        return re.findall(r"\w+",s.casefold())
    assert tokens(text)==tokens(" ".join(w["text"] for w in words))
    assert all(0<=w["start"]<w["end"]<=duration+.001 for w in words)
    assert all(a["end"]<=b["start"] for a,b in zip(words,words[1:]))
    return story,text,audio,meta,duration

def captions(words,path):
    lines=[]
    for i in range(0,len(words),3):
        chunk=words[i:i+3]
        lines.extend([str(i//3+1),f"{stamp(chunk[0]['start'])} --> {stamp(chunk[-1]['end'])}",
                      " ".join(w["text"] for w in chunk),""])
    Path(path).write_text("\n".join(lines)+"\n",encoding="utf8")

def download_photo(path):
    req=urllib.request.Request(PHOTO_URL,headers={"User-Agent":"PurffleVideoStudio/1.0 educational media recovery"})
    error=None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req,timeout=30) as response:
                data=response.read(12*1024*1024+1)
            if not 10000<len(data)<12*1024*1024:
                raise ValueError("unexpected photo size")
            Path(path).write_bytes(data)
            return
        except Exception as exc:
            error=exc
    raise RuntimeError("licensed photo download unavailable") from error

def poster(photo,path):
    from PIL import Image,ImageOps,ImageDraw,ImageFont
    with Image.open(photo) as img:
        img=ImageOps.exif_transpose(img).convert("RGB")
        if min(img.size)<720:
            raise ValueError("licensed photo resolution unexpectedly small")
        img=ImageOps.contain(img,(1080,1100),Image.Resampling.LANCZOS)
        canvas=Image.new("RGB",(1080,1920),(18,36,55))
        draw=ImageDraw.Draw(canvas)
        font="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        def center(y,text,size,face=font,fill="#E5EDF4"):
            f=ImageFont.truetype(face,size)
            draw.text((540,y),text,font=f,anchor="mt",fill=fill)
        center(170,"WHY DOES THE OCEAN",60,bold)
        center(245,"GLOW BLUE AT NIGHT?",60,bold)
        canvas.paste(img,((1080-img.width)//2,430))
        center(430+img.height+28,"Real bioluminescence photo composite",31)
        center(430+img.height+73,"W.carter / Wikimedia Commons / CC0",27)
        draw.line((100,1420,980,1420),fill="#3D6D8F",width=3)
        canvas.save(path)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",required=True)
    p.add_argument("--output",required=True)
    args=p.parse_args()
    out=Path(args.output).resolve()
    out.mkdir(parents=True,exist_ok=True)
    story,text,audio,meta,duration=aligned_inputs(args.source)
    shutil.copyfile(audio,out/"narration.wav")
    write(out/"script.json",story)
    (out/"narration.txt").write_text(text+"\n",encoding="utf8")
    captions(meta["words"],out/"captions.srt")
    photo=out/"source-photo.jpg"
    download_photo(photo)
    poster(photo,out/"poster.png")
    total=math.ceil((duration+.6)*30)/30
    video=out/"short-photo-preview.mp4"
    # Run in a known directory with simple filenames: no filter escaping risk.
    vf="subtitles=captions.srt:force_style='FontName=DejaVu Sans,FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H00121F31,BorderStyle=1,Outline=2,Alignment=2,MarginV=86',format=yuv420p"
    subprocess.run(["ffmpeg","-hide_banner","-nostdin","-y","-v","error","-loop","1","-framerate","30","-i","poster.png",
        "-i","narration.wav","-vf",vf,"-af","apad","-t",str(total),"-map","0:v:0","-map","1:a:0",
        "-c:v","libx264","-preset","veryfast","-crf","20","-threads","2","-c:a","aac","-b:a","160k",
        "-movflags","+faststart",video.name],cwd=out,check=True,timeout=180)
    from output_qa import validate_timeline
    try:
        qa=validate_timeline(video,out/"captions.srt",expected_size=(1080,1920),
            expected_duration=total,expected_text=text,expected_codecs=("h264","aac"))
    except Exception:
        video.unlink(missing_ok=True)
        raise
    write(out/"output-qa.json",qa)
    write(out/"credits.json",[{"media_type":"photo","source":"wikimedia","source_page":PHOTO_PAGE,
        "url":PHOTO_URL,"creator":"W.carter","license":"CC0-1.0",
        "license_url":"https://creativecommons.org/publicdomain/zero/1.0/","sha256":sha(photo),
        "description":"Real long-exposure composite of stirred Noctiluca bioluminescence, Sweden, 2019; not motion footage."}])
    (out/"credits.txt").write_text("Photo: W.carter, Wikimedia Commons, CC0 1.0. Long-exposure composite. Resized for layout.\n"+PHOTO_PAGE+"\nhttps://creativecommons.org/publicdomain/zero/1.0/\n",encoding="utf8")
    write(out/"job-result.json",{"status":"review","test_result":"validated_photo_preview","publication_ready":False,
        "topic":TOPIC,"mp4":video.name,"duration":total,"media_type":"photo","real_moving_footage":False,
        "source_run":47828631643,"source_artifact":16064301108,"voice_sha256":VOICE_SHA,
        "voice_model_sha256":MODEL_SHA,"independent_factual_review":"not_completed","qa":qa})
    print("[PHOTO PREVIEW VALIDATED]",video,total,flush=True)

if __name__=="__main__":
    main()
