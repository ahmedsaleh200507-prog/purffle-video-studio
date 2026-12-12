"""Private Kaggle GPU test; generated request constants contain no credentials."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

def run(args, timeout):
    subprocess.run(args, check=True, timeout=timeout)

def main():
    out=Path("/kaggle/working/purffle-gpu-result.json")
    out.parent.mkdir(parents=True,exist_ok=True)
    record={"request_id":REQUEST_ID,"revision":REVISION,"state":"started"}
    try:
        gpus=subprocess.check_output(["nvidia-smi","-L"],text=True,timeout=30)
        if "GPU 0:" not in gpus:
            raise RuntimeError("No GPU detected")
        record["gpu_devices"]=gpus.strip().splitlines()
        # Keep multi-GB models and build products outside exported output.
        with tempfile.TemporaryDirectory(prefix="purffle-",dir="/tmp") as work:
            root=Path(work)
            repo=root/"purffle"
            llama=root/"llama.cpp"
            run(["git","init",str(repo)],30)
            run(["git","-C",str(repo),"fetch","--depth=1",
                 "https://github.com/ahmedsaleh200507-prog/purffle-video-studio.git",REVISION],180)
            run(["git","-C",str(repo),"checkout","--detach","FETCH_HEAD"],60)
            assert subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()==REVISION
            run(["git","clone","--depth","1","--branch","b12644",
                 "https://github.com/ggml-org/llama.cpp.git",str(llama)],180)
            run(["cmake","-S",str(llama),"-B",str(llama/"build"),"-DGGML_CUDA=ON",
                 "-DCMAKE_CUDA_ARCHITECTURES=75","-DCMAKE_BUILD_TYPE=Release"],180)
            run(["cmake","--build",str(llama/"build"),"--target","llama-server","-j","2"],2700)
            env={**os.environ,"PURFFLE_CUDA_LLAMA_SERVER":str(llama/"build/bin/llama-server"),
                 "PURFFLE_LOCAL_LLM_CACHE":str(root/"models"),
                 "PURFFLE_BENCH_REPORT":str(root/"benchmark.json"),
                 "PURFFLE_BENCH_TIER":"fast"}
            p=subprocess.run([sys.executable,str(repo/"experiments/kaggle_gpu/benchmark.py")],
                             env=env,timeout=2400,check=False)
            report=root/"benchmark.json"
            if report.is_file():
                record["benchmark"]=json.loads(report.read_text())
            log=root/"models/server-fast-cuda.log"
            if log.is_file():
                record["offload_evidence"]=[line[:300] for line in log.read_text(errors="replace").splitlines()
                    if "offload" in line.lower()][:20]
            record["state"]="passed" if p.returncode==0 and record.get("offload_evidence") else "failed"
    except Exception as exc:
        record.update(state="failed",error_type=type(exc).__name__)
    finally:
        out.write_text(json.dumps(record,ensure_ascii=False,indent=2))
    if record["state"]!="passed":
        # Save diagnostic as output even when the experiment itself failed.
        print("GPU experiment did not pass; inspect result JSON.")

if __name__=="__main__":
    main()
