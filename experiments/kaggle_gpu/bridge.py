"""Dispatch exactly one private Kaggle benchmark and validate its returned identity."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

def make_metadata(owner, request_id):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,39}",owner):
        raise ValueError("Invalid Kaggle username")
    if not re.fullmatch(r"[0-9]{1,20}-[0-9]{1,4}",request_id):
        raise ValueError("Invalid request ID")
    title="Purffle GPU "+request_id.replace("-"," ")
    return {"id":owner+"/purffle-gpu-"+request_id,"title":title,"code_file":"kernel.py",
        "language":"python","kernel_type":"script","is_private":True,"enable_gpu":True,
        "enable_internet":True,"machine_shape":"NvidiaTeslaT4",
        "dataset_sources":[],"competition_sources":[],"kernel_sources":[]}

def validate_report(report, request_id, revision):
    if report.get("request_id")!=request_id or report.get("revision")!=revision:
        raise ValueError("Stale or mismatched Kaggle result")
    if report.get("state")!="passed" or not report.get("gpu_devices"):
        raise ValueError("GPU experiment failed")
    rows=report.get("benchmark",[])
    if len(rows)!=2 or {r.get("device") for r in rows}!={"cpu","cuda"}:
        raise ValueError("CPU and CUDA reports required")
    for row in rows:
        cases=row.get("cases",[])
        if len(cases)!=2 or {c.get("language") for c in cases}!={"English","German"} or not all(
                c.get("valid_schema_and_literal_quote") is True for c in cases):
            raise ValueError("Bilingual benchmark did not pass")
    if not any(re.search(r"offloaded\s+[1-9]\d*\s*/\s*\d+\s+layers",line,re.I)
               for line in report.get("offload_evidence",[])):
        raise ValueError("Actual GPU layer offload not established")
    return report

def prepare_credentials(raw):
    """Accept raw personal token or the exact export command shown by Kaggle.

    Legacy JSON is accepted only when both expected credential fields exist.
    Never echo the original secret or any derived credential.
    """
    raw=raw.strip()
    if not raw:
        raise RuntimeError("AUTH_MISSING: configure the GitHub secret")
    if raw.startswith("{"):
        try:
            cfg=json.loads(raw)
        except ValueError:
            raise RuntimeError("AUTH_FORMAT: invalid legacy JSON") from None
        if not isinstance(cfg,dict):
            raise RuntimeError("AUTH_FORMAT: invalid legacy credentials")
        owner,key=cfg.get("username"),cfg.get("key")
        if not isinstance(owner,str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,39}",owner) or not isinstance(key,str) or not re.fullmatch(r"[0-9a-fA-F]{32}",key):
            raise RuntimeError("AUTH_FORMAT: legacy JSON requires username and key")
        return {"KAGGLE_USERNAME":owner,"KAGGLE_KEY":key}
    raw=re.sub(r"^export\s+KAGGLE_API_TOKEN\s*=\s*","",raw).strip()
    if len(raw)>=2 and raw[0]==raw[-1] and raw[0] in "'\"":
        raw=raw[1:-1]
    if not re.fullmatch(r"KGAT_[A-Za-z0-9_-]+",raw):
        raise RuntimeError("AUTH_FORMAT: use the personal KGAT token or complete legacy JSON")
    return {"KAGGLE_API_TOKEN":raw}

def failure_category(message):
    msg=message.lower()
    if "modulenotfounderror" in msg or "importerror" in msg:
        return "CLI_DEPENDENCY_ERROR"
    if re.search(r"\b(?:401|unauthenticated|unauthorized)\b",msg) or "invalid token" in msg or "authentication required" in msg or "invalid credentials" in msg:
        return "AUTH_REJECTED"
    if re.search(r"\b(?:403|forbidden|permission_denied)\b",msg):
        return "ACCESS_DENIED"
    if "quota" in msg or re.search(r"\b429\b",msg):
        return "QUOTA_OR_RATE_LIMIT"
    if any(v in msg for v in ("connectionerror","connection refused","timed out","timeout","ssl","certificate","name resolution","unavailable","connection reset")):
        return "NETWORK_OR_SERVICE"
    return "UNKNOWN_CLI_FAILURE"

def cli(*args):
    p=subprocess.run(["kaggle",*args],capture_output=True,text=True,timeout=120)
    if p.returncode:
        # Only a fixed classification can be printed; no raw provider output.
        raise RuntimeError("Kaggle "+args[1]+" failed: "+failure_category(p.stdout+"\n"+p.stderr))
    return p.stdout

def authenticated_owner():
    config=cli("config","view")
    matches=re.findall(r"(?im)^\s*(?:-\s*)?username\s*:\s*['\"]?([a-z0-9][a-z0-9_-]{1,39})['\"]?\s*$",config)
    if len(matches)!=1:
        raise RuntimeError("Kaggle token did not resolve a single account username")
    return matches[0]

def status_kind(text):
    # The CLI prints a kernel status, not a JSON response.
    m=re.search(r"(?:status\s*[:=]\s*|has status\s+)[\"']?(?:KernelWorkerStatus\.)?([a-z_]+)",text,re.I)
    if not m:
        raise RuntimeError("Unrecognized Kaggle status; inspect private notebook")
    return m.group(1).lower()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--request-id",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}",args.revision):
        raise ValueError("Expected immutable commit SHA")
    credentials=prepare_credentials(os.environ.pop("KAGGLE_API_TOKEN",""))
    os.environ.pop("KAGGLE_USERNAME",None)
    os.environ.pop("KAGGLE_KEY",None)
    os.environ.update(credentials)
    metadata=make_metadata(authenticated_owner(),args.request_id)
    print("Kaggle token resolved an authenticated account",flush=True)
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"dispatch.json").write_text(json.dumps({"kernel":metadata["id"],"revision":args.revision}))
    template=Path(__file__).with_name("kernel_runner.py").read_text()
    with tempfile.TemporaryDirectory() as work:
        folder=Path(work)
        (folder/"kernel-metadata.json").write_text(json.dumps(metadata))
        (folder/"kernel.py").write_text("REQUEST_ID="+repr(args.request_id)+"\nREVISION="+repr(args.revision)+"\n"+template)
        cli("kernels","push","-p",str(folder),"--accelerator","NvidiaTeslaT4","--timeout","7200")
    deadline=time.monotonic()+8400
    while time.monotonic()<deadline:
        state=status_kind(cli("kernels","status",metadata["id"]))
        print("Kaggle benchmark status:",state,flush=True)
        if state in {"complete","completed","success"}:
            break
        if state in {"error","failed","cancelled","canceled"}:
            raise RuntimeError("Kaggle run ended: "+state)
        if state not in {"queued","running","pending","starting","submitted"}:
            raise RuntimeError("Unexpected Kaggle state: "+state)
        time.sleep(60)
    else:
        raise RuntimeError("Kaggle status polling deadline reached")
    cli("kernels","output",metadata["id"],"-p",str(args.output),
        "--file-pattern",r"(^|/)purffle-gpu-result\.json$")
    report=json.loads((args.output/"purffle-gpu-result.json").read_text())
    validate_report(report,args.request_id,args.revision)
    print("Validated CPU/GPU experiment report; not a video production test.")

if __name__=="__main__":
    main()
