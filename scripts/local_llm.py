"""Lazy CPU-only local model fallback. No API keys, remote inference or model code execution."""
import atexit
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tarfile
import threading
import time
from types import SimpleNamespace

MODEL="Qwen3-4B-Instruct-2507-Q4_K_M"
MODEL_URL="https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF/resolve/d3037fec123e6fcf1b894f42ff01bd83d4622955/Qwen_Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
MODEL_SHA="2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e"
QUALITY_MODEL="Qwen3-8B-Q4_K_M"
QUALITY_URL="https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/6a569868d07d3bd59e8b97fb001bf8c0b254bb20/Qwen3-8B-Q4_K_M.gguf"
QUALITY_SHA="d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785"
MODELS={"fast":(MODEL,MODEL_URL,MODEL_SHA,3*1024**3),
        "quality":(QUALITY_MODEL,QUALITY_URL,QUALITY_SHA,6*1024**3)}
# Optional CPU candidates. The pinned file digest is checked before loading.
MODELS.update({
    # Gemma 3 weights are subject to https://ai.google.dev/gemma/terms.
    "gemma327b": ("Gemma-3-27B-it-IQ3_XXS",
        "https://huggingface.co/bartowski/google_gemma-3-27b-it-GGUF/resolve/892507b/google_gemma-3-27b-it-IQ3_XXS.gguf",
        "194f643e0d6acdd471f2a52f3eef2617aa84b39c23b596ac1619f8fa4fc71606",11*1024**3),
    "qwen35_35b": ("Qwen3.5-35B-A3B-UD-IQ2_XXS",
        "https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF/resolve/5837636277e91f2c8684016ac8dfd300a6306b9c/Qwen3.5-35B-A3B-UD-IQ2_XXS.gguf",
        "825747f70172241fc150a61ffcfa4aa201c413651a0998d8ee678c06c899b4bb",11*1024**3),
    "qwen3_30b_instruct": ("Qwen3-30B-A3B-Instruct-2507-IQ2_M",
        "https://huggingface.co/bartowski/Qwen_Qwen3-30B-A3B-Instruct-2507-GGUF/resolve/30c7f4d/Qwen_Qwen3-30B-A3B-Instruct-2507-IQ2_M.gguf",
        "f2dc78edd3ec0171904f1945d8c05a948131b1103172b1710b763db2eb65f52a",10*1024**3),
    "qwen3_32b": ("Qwen3-32B-IQ2_XS",
        "https://huggingface.co/bartowski/Qwen_Qwen3-32B-GGUF/resolve/bf5d1ea/Qwen_Qwen3-32B-IQ2_XS.gguf",
        "1b21985cab8a78875b03f73990f8ccb5ec7a722aa540e133ad9f2186156a8d67",10*1024**3),
    "qwen36_27b": ("Qwen3.6-27B-IQ2_M",
        "https://huggingface.co/bartowski/Qwen_Qwen3.6-27B-GGUF/resolve/0e74d08/Qwen_Qwen3.6-27B-IQ2_M.gguf",
        "df70ee8d55f6fa6e3e12ebbd5752657540d187b507883904a351379b217748ee",11*1024**3),
    "qwen3_30b": ("Qwen3-30B-A3B-IQ2_M",
        "https://huggingface.co/bartowski/Qwen_Qwen3-30B-A3B-GGUF/resolve/462403e/Qwen_Qwen3-30B-A3B-IQ2_M.gguf",
        "e7d57fde076cb1b74d3cc4a73a5e11d87de39ef161cd2a519d68a8cb1f83adfc",10*1024**3),
    "gemma431b": ("Gemma-4-31B-it-IQ2_XXS",
        "https://huggingface.co/bartowski/google_gemma-4-31B-it-GGUF/resolve/619aca7/google_gemma-4-31B-it-IQ2_XXS.gguf",
        "3023b2dc6f8719ada9536c22a5b57408ddb1f18d4377de8efa7997237329ec3f",11*1024**3),
    "k2horizon7b": ("K2-Horizon-7B-Q4_K_M",
        "https://huggingface.co/IFM/K2-Horizon-7B-GGUF/resolve/29b1cde/K2-Horizon-7B-Q4_K_M.gguf",
        "eb89c15a0ae9712be2ee462bf43802de14200f20f93b73da6eb68c2ebdd28e4e",6*1024**3),
    "k2horizon32b": ("K2-Horizon-32B-IQ2_XS",
        "https://huggingface.co/bartowski/K2-Horizon-32B-GGUF/resolve/c9b7efe/K2-Horizon-32B-IQ2_XS.gguf",
        "729ec000d3b8ce767877f1c74a16af6043fffba0136b0cbcfde97aefa16a9e3c",11*1024**3),
    "k2mova36b": ("K2-Horizon-MoVA-36B-A4B-IQ2_XS",
        "https://huggingface.co/bartowski/K2-Horizon-MoVA-36B-A4B-GGUF/resolve/498309d/K2-Horizon-MoVA-36B-A4B-IQ2_XS.gguf",
        "58fe827191d60087ae8a43ea81a81d907243eedab1d257c27aa4a890d8df24dc",11*1024**3),
    "bonsai25_27b": ("Ternary-Bonsai-2.5-27B-Q2_0",
        "https://huggingface.co/prism-ml/Ternary-Bonsai-2.5-27B-GGUF/resolve/28a7093/Ternary-Bonsai-2.5-27B-Q2_0.gguf",
        "84496171ca79d4d33fb45612a2afd8303ec494baf916281023b7dc9cb3b3b9fa",8*1024**3),
    "nanbeige43_33b": ("Nanbeige_Nanbeige4.3-33B-IQ2_S",
        "https://huggingface.co/bartowski/Nanbeige_Nanbeige4.3-33B-GGUF/resolve/9beb684/Nanbeige_Nanbeige4.3-33B-IQ2_S.gguf",
        "c84bc91903f913da29d635876fa504275964efc487a49950edb49dca4a9a0241",11*1024**3),
    "spark26_4b": ("Spark-X2.6-4B-Q6_K_S",
        "https://huggingface.co/bartowski/Spark-X2.6-4B-GGUF/resolve/5312f0a/Spark-X2.6-4B-Q6_K_S.gguf",
        "c3042954a6c5395090435875cd6c5b5c6ccf349a6a9bb4a10e6c2886cdfd266f",4*1024**3),
    # LFM Open License v1.0: commercial use subject to USD 10M annual revenue threshold.
    "lfm25_24b": ("LFM2.5-24B-A2B-QAD-Q2_K_L",
        "https://huggingface.co/LiquidAI/LFM2.5-24B-A2B-GGUF/resolve/d790f11/LFM2.5-24B-A2B-QAD-Q2_K_L.gguf",
        "7c8e0365ca9cc40df48fd5b7cbc60476cc08e13c48750859751cb45880a2b4ca",10*1024**3),
    "inkling2mini": ("Inkling-2-Mini-IQ3_XXS",
        "https://huggingface.co/Xylolabs/Inkling-2-Mini-GGUF/resolve/7d027f2ab6a4daf6f009e31fd7cf3dfd322bb1d6/Inkling-2-Mini-IQ3_XXS.gguf",
        "9b82cbecbe7a102160a2de099b4828da5c3046c30614272431cb13bea207b2f7",11*1024**3),
    "bonsai27b": ("Ternary-Bonsai-2-27B-Q2_0",
        "https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf/resolve/3266299/Ternary-Bonsai-2-27B-Q2_0.gguf",
        "4f99aed01b8a877e153f9aa6569a4440fe17c59701cc0953e36d7f460549e70e",8*1024**3),
    "ornith9b": ("Ornith-1.5-9B-Q5_K_M",
        "https://huggingface.co/bartowski/Ornith-1.5-9B-GGUF/resolve/f59ea92/Ornith-1.5-9B-Q5_K_M.gguf",
        "b50e44fd4e4dc2a14e5b864cbc296885d111e772c07286efbac9a20c1f1c63ab",7*1024**3),
    "muse30b": ("Muse-Glimmer-30B-IQ3_XS",
        "https://huggingface.co/NANI-Nithin/Muse-Glimmer-30B-GGUF/resolve/e4417ce/Muse-Glimmer-30B-IQ3_XS.gguf",
        "cdbcd05cfa9079315d7333286c76c3dbdacea220c8939455a11a53b005fd4815",12*1024**3),
    "glm47flash": ("GLM-4.7-Flash-UD-IQ2_M",
        "https://huggingface.co/unsloth/GLM-4.7-Flash-GGUF/resolve/ce6587cd62ee6243b8fa1f7557685f5a99636171/GLM-4.7-Flash-UD-IQ2_M.gguf",
        "7c330f3fa5791c15f39925190851cc2594529c7da582956c4baff1e903772e4d",11*1024**3),
    "nanbeige3b": ("Nanbeige4.2-3B-Q8_0",
        "https://huggingface.co/bartowski/Nanbeige_Nanbeige4.2-3B-GGUF/resolve/b4ba314/Nanbeige_Nanbeige4.2-3B-Q8_0.gguf",
        "837ba713ef3a3b5c9aee82e5dcba07600ea7db36ae392419f982b3bfaec04ef2",5*1024**3),
    "qwen38_27b": ("Qwen3.8-27B-UD-IQ3_XXS",
        "https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/resolve/313447f/Qwen3.8-27B-UD-IQ3_XXS.gguf",
        "c0b7c3038681ed2e3040456c1dd45f9858b6c2290bed172c70388a94874f3eee",11*1024**3),
    "gptoss20b": ("GPT-OSS-20B-Q4_K_M",
        "https://huggingface.co/unsloth/gpt-oss-20b-GGUF/resolve/ce6ba61/gpt-oss-20b-Q4_K_M.gguf",
        "c27536640e410032865dc68781d80a08b98f8db5e93575919af8ccc0568aeb4f",11*1024**3),
    "gemma426b": ("Gemma-4-26B-A4B-it-UD-IQ3_S",
        "https://huggingface.co/unsloth/gemma-4-26B-A4B-it-GGUF/resolve/c099eb4/gemma-4-26B-A4B-it-UD-IQ3_S.gguf",
        "878be93f9c238ea853b3fd1eb602637ce3cf1cddea56dc345d9a7bf2d6093e29",11*1024**3),
    "gemma412b_q5": ("Gemma-4-12B-it-Q5_K_M",
        "https://huggingface.co/bartowski/gemma-4-12B-it-GGUF/resolve/2ae7d41/gemma-4-12B-it-Q5_K_M.gguf",
        "24fe88d9e6bba6a1805629a09e40d4d837a894d559c7708055f7a03211e2a25e",9*1024**3),
    "qwen35": ("Qwen3.5-9B-Q4_K_M",
        "https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/3885219b6810b007914f3a7950a8d1b469d598a5/Qwen3.5-9B-Q4_K_M.gguf",
        "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8",6*1024**3),
    "gemma4e4b": ("Gemma-4-E4B-it-Q4_K_M",
        "https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF/resolve/bfc15c3/gemma-4-E4B-it-Q4_K_M.gguf",
        "85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87",5*1024**3),
    "gemma412b": ("Gemma-4-12B-it-Q4_K_M",
        "https://huggingface.co/unsloth/gemma-4-12b-it-GGUF/resolve/fc034cf/gemma-4-12b-it-Q4_K_M.gguf",
        "0a270ec9fe6b34f4a0d33992b6135117b484ebc4766ab76b51d4ae8c457e4c42",8*1024**3),
    "smollm": ("SmolLM3-3B-Q4_K_M",
        "https://huggingface.co/bartowski/HuggingFaceTB_SmolLM3-3B-GGUF/resolve/cd2475d/HuggingFaceTB_SmolLM3-3B-Q4_K_M.gguf",
        "519732558d5fa7420ab058e1b776dcfe73da78013c2fe59c7ca43c325ef89132",3*1024**3),
    "granite": ("Granite-4.0-Micro-Q4_K_M",
        "https://huggingface.co/ibm-granite/granite-4.0-micro-GGUF/resolve/a78efa9/granite-4.0-micro-Q4_K_M.gguf",
        "97c417dcc0534b0737c74016fb2af083cb17c3b51eaac621192d23961b7024eb",3*1024**3),
})
ENGINE_URL="https://github.com/ggml-org/llama.cpp/releases/download/b12644/llama-b12644-bin-ubuntu-x64.tar.gz"
ENGINE_SHA="7cff30bdd348bd2cf1b999e9323c97491d77dab4f5ce129629f590d75f9e6756"

# Larger models are explicit opt-in experiments. Smaller contexts limit
# KV-cache memory on a standard CPU runner. No paid runner is requested.
HEAVY_TIERS={"gptoss20b","gemma426b","gemma412b_q5","qwen38_27b","bonsai27b","muse30b","glm47flash","inkling2mini","bonsai25_27b","nanbeige43_33b","lfm25_24b","k2horizon32b","k2mova36b","gemma431b","qwen35_35b","qwen3_30b_instruct","qwen3_32b","qwen36_27b","qwen3_30b","gemma327b"}

def context_size(tier):
    return 2048 if tier in ("gptoss20b","gemma426b","qwen38_27b","bonsai27b","muse30b","glm47flash","inkling2mini","bonsai25_27b","nanbeige43_33b","lfm25_24b","k2horizon32b","k2mova36b","gemma431b","qwen35_35b","qwen3_30b_instruct","qwen3_32b","qwen36_27b","qwen3_30b","gemma327b") else 4096 if tier in ("gemma412b_q5","ornith9b","nanbeige3b","spark26_4b","k2horizon7b") else 8192

def check_heavy_disk(root,model_path,max_bytes):
    import shutil
    # Leave room for extraction and ordinary runtime files. A verified cached
    # weight file is reused rather than reserving space for it a second time.
    needed=1024**3+(0 if model_path.is_file() else max_bytes)
    if shutil.disk_usage(root).free<needed:
        raise RuntimeError("Insufficient free disk for optional large local model")

def enabled(env=None):
    env=os.environ if env is None else env
    return env.get("PURFFLE_LOCAL_ONLY")=="1" or env.get("PURFFLE_LOCAL_LLM","0")=="1"

def _remaining(deadline):
    if deadline is None:
        return float("inf")
    remaining=deadline-time.monotonic()
    if remaining<=0:
        raise RuntimeError("Local model stage budget exhausted")
    return remaining

def sha256(path,deadline=None):
    h=hashlib.sha256()
    with open(path,"rb") as file:
        for block in iter(lambda:file.read(1024*1024),b""):
            _remaining(deadline)
            h.update(block)
    return h.hexdigest()

def download(url,path,expected,max_bytes,deadline=None):
    import requests
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_file() and sha256(path,deadline)==expected:
        return path
    tmp=path.with_suffix(path.suffix+".part")
    try:
        started=time.monotonic()
        size=0
        with requests.Session() as session:
            session.trust_env=False
            remaining=_remaining(deadline)
            with session.get(url,stream=True,timeout=(min(15,remaining),min(60,remaining))) as response:
                response.raise_for_status()
                with tmp.open("wb") as out:
                    for block in response.iter_content(1024*1024):
                        _remaining(deadline)
                        size+=len(block)
                        if size>max_bytes or time.monotonic()-started>900:
                            raise RuntimeError("Local model download exceeded budget")
                        out.write(block)
        if sha256(tmp,deadline)!=expected:
            raise RuntimeError("Local model/runtime checksum mismatch")
        tmp.replace(path)
        return path
    finally:
        tmp.unlink(missing_ok=True)

LANGUAGE_SENSITIVE_TIERS={"granite","gemma4e4b","nanbeige3b","k2mova36b"}
K2_TIERS={"k2horizon7b","k2horizon32b","k2mova36b"}
REPAIR_TIERS=K2_TIERS | {"muse30b","nanbeige3b","nanbeige43_33b","spark26_4b","lfm25_24b"}


def model_read_timeout(tier):
    # Slow experimental dense CPU models may require longer for a short scene.
    # An explicit caller deadline always takes precedence.
    if os.getenv("PURFFLE_V913_RECOVERY")=="1" and tier in ("fast","quality","gemma4e4b","qwen35"):
        return 490
    return 600 if tier in ("muse30b","gemma431b","gemma327b") else 360 if tier in ("k2horizon32b","nanbeige43_33b","qwen3_32b","qwen36_27b") else 235


def model_server_args(tier):
    """Keep model-specific workarounds isolated from the working defaults."""
    if tier in ("nanbeige3b","nanbeige43_33b"):
        # Bypass the Jinja grammar-trigger failure; keep JSON schema decoding.
        return ["--no-jinja","--chat-template","chatml"]
    if tier=="muse30b":
        # Muse always opens a reasoning channel; bound it on the CPU runner.
        return ["--reasoning-budget","32"]
    if tier=="inkling2mini":
        return ["--reasoning-budget","96"]
    if tier=="k2mova36b":
        return ["--reasoning-budget","256"]
    if tier=="qwen3_30b":
        return ["--reasoning-budget","64"]
    if tier=="lfm25_24b" or tier in K2_TIERS:
        return ["--reasoning-budget","96"]
    return []


def model_generation_options(tier,max_tokens):
    if tier in ("bonsai27b","bonsai25_27b"):
        return {"reasoning_effort":"none","chat_template_kwargs":{"enable_thinking":False}}
    if tier=="muse30b":
        # Reserve extra tokens for the mandatory, bounded reasoning channel.
        return {"chat_template_kwargs":{"reasoning_strength":"low"},
                "max_tokens":min(4500,max(64,int(max_tokens))+64)}
    if tier=="inkling2mini":
        # Minimum effort still produces a thought; reserve bounded output space.
        return {"chat_template_kwargs":{"reasoning_effort":"none"},
                "max_tokens":min(4500,max(64,int(max_tokens))+128)}
    if tier=="spark26_4b":
        return {"chat_template_kwargs":{"enable_thinking":False}}
    if tier=="lfm25_24b":
        # LiquidAI always reasons; preserve enough room for final JSON.
        return {"max_tokens":min(4500,max(64,int(max_tokens))+128),
                "top_k":50,"repeat_penalty":1.05}
    if tier=="qwen3_30b":
        # Bound hidden thought, leave space for the complete structured scene.
        return {"chat_template_kwargs":{"enable_thinking":False},
                "max_tokens":min(4500,max(64,int(max_tokens))+256)}
    if tier=="k2mova36b":
        return {"chat_template_kwargs":{"reasoning_effort":"medium"},
                "max_tokens":min(4500,max(64,int(max_tokens))+320)}
    if tier in K2_TIERS:
        # Older K2 templates accept only low/medium/high, not none.
        return {"chat_template_kwargs":{"reasoning_effort":"low"},
                "max_tokens":min(4500,max(64,int(max_tokens))+128)}
    return {}

def prepare_local_request(tier,messages,temperature):
    """Stabilize structured multilingual output without altering source text."""
    copied=[dict(m) for m in messages]
    temperature=max(0.,min(.5,float(temperature)))
    if tier in LANGUAGE_SENSITIVE_TIERS:
        instruction=("Follow the explicitly requested output language for each field. "
                     "If the answer must be spelled out as a word, do not substitute a digit. "
                     "Preserve requested JSON field names, literal source quotations and "
                     "explicitly requested search-query languages. Return only the requested JSON.")
        if tier in ("nanbeige3b","k2mova36b"):
            instruction+=" Check arithmetic carefully before converting the result to words. Verify factual claims against supplied evidence before answering."
        if copied and copied[0].get("role")=="system":
            copied[0]["content"]=str(copied[0]["content"])+"\n"+instruction
        else:
            copied.insert(0,{"role":"system","content":instruction})
        # Greedy decoding avoids random instruction-following regressions in
        # these compact candidates. Editorial validators still apply.
        temperature=0.
    return copied,temperature

class LocalQwen:
    def __init__(self,tier="fast"):
        self.tier=tier
        self.context=context_size(tier)
        self.check_context=False
        self.model,self.model_url,self.model_sha,self.max_bytes=MODELS[tier]
        self.lock=threading.RLock()
        self.process=None
        self.port=None
        self.failed=False
        self.log=None
        self.root=Path(os.getenv("PURFFLE_LOCAL_LLM_CACHE",".cache/local-llm")).resolve()
        atexit.register(self.close)
    def close(self):
        with self.lock:
            if self.process:
                self.process.terminate()
                try: self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
                self.process=None
            if self.log:
                self.log.close()
                self.log=None
    def start(self,deadline=None):
        import requests
        _remaining(deadline)
        if self.process and self.process.poll() is None:
            return
        if self.failed:
            raise RuntimeError("Local model unavailable earlier in this job")
        try:
            if os.uname().sysname!="Linux" or os.uname().machine not in ("x86_64","amd64"):
                raise RuntimeError("Local model runtime requires Linux x64")
            self.root.mkdir(parents=True,exist_ok=True)
            archive=download(ENGINE_URL,self.root/"llama-b12644.tar.gz",ENGINE_SHA,350*1024**2,deadline)
            model_path=self.root/(self.model+".gguf")
            if self.tier in HEAVY_TIERS:
                check_heavy_disk(self.root,model_path,self.max_bytes)
            model=download(self.model_url,model_path,self.model_sha,self.max_bytes,deadline)
            # Always extract from the verified release; never run an unverified
            # executable restored from a cache.
            runtime=self.root/"runtime"
            import shutil
            shutil.rmtree(runtime,ignore_errors=True)
            runtime.mkdir(exist_ok=True)
            with tarfile.open(archive,"r:gz") as tar:
                for member in tar:
                    _remaining(deadline)
                    tar.extract(member,runtime,filter="data")
            _remaining(deadline)
            binary=next((p for p in runtime.rglob("llama-server") if p.is_file()),None)
            if binary is None:
                raise RuntimeError("llama-server missing from official archive")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                self.port=sock.getsockname()[1]
            env={**os.environ,"LD_LIBRARY_PATH":str(binary.parent)}
            self.log=(self.root/("server-"+self.tier+".log")).open("w",encoding="utf8")
            cpus=len(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else (os.cpu_count() or 1)
            try:
                quota,period=Path("/sys/fs/cgroup/cpu.max").read_text().split()
                if quota!="max":
                    cpus=min(cpus,max(1,int(quota)//int(period)))
            except (OSError,ValueError):
                pass
            # Writer-team text and picture inference are serialized.
            reserve=1 if os.getenv("PURFFLE_STAGED_VISUAL_REVIEW")=="1" and os.getenv("PURFFLE_WRITER_TEAM")!="1" else 0
            threads=max(1,min(4,cpus-reserve))
            print("[LOCAL CPU BUDGET]",self.tier,"available=",cpus,"threads=",threads,"vision_reserve=",reserve,flush=True)
            self.process=subprocess.Popen([str(binary),"-m",str(model),"--host","127.0.0.1",
                "--port",str(self.port),"--alias",self.model,"-ngl","0","-c",str(self.context),"-t",str(threads),
                "-np","1","--no-webui"]+(["--no-context-shift"] if self.check_context else [])+model_server_args(self.tier),stdout=self.log,stderr=subprocess.STDOUT,env=env)
            end=min(time.monotonic()+180,deadline if deadline is not None else float("inf"))
            with requests.Session() as session:
                session.trust_env=False
                while time.monotonic()<end:
                    if self.process.poll() is not None:
                        raise RuntimeError("Local model runtime exited during initialization")
                    try:
                        if session.get(f"http://127.0.0.1:{self.port}/health",timeout=min(3,_remaining(deadline))).status_code==200:
                            print("[LOCAL LLM]",self.model,"ready on CPU; model SHA256 verified",flush=True)
                            return
                    except requests.RequestException:
                        pass
                    time.sleep(min(2,_remaining(deadline)))
            raise RuntimeError("Local Qwen startup timeout")
        except Exception:
            self.failed=True
            self.close()
            raise
    def check_request_context(self,session,payload,deadline):
        # Format the same conversation with the model's actual chat template,
        # then tokenize locally. Never truncate the sources or schema.
        template={k:v for k,v in payload.items() if k in
                  ("messages","chat_template_kwargs","reasoning_effort","response_format")}
        try:
            url=f"http://127.0.0.1:{self.port}"
            response=session.post(url+"/apply-template",json=template,timeout=min(30,_remaining(deadline)))
            response.raise_for_status()
            prompt=response.json()["prompt"]
            response=session.post(url+"/tokenize",json={"content":prompt,"add_special":True,
                                  "parse_special":True},timeout=min(30,_remaining(deadline)))
            response.raise_for_status()
            count=len(response.json()["tokens"])
        except (ValueError,TypeError,KeyError,OSError) as exc:
            raise RuntimeError("local_tokenizer_unavailable") from None
        print("[LOCAL CONTEXT]",self.tier,"input_tokens=",count,"output_budget=",payload["max_tokens"],
              "context=",self.context,flush=True)
        if count+payload["max_tokens"]+32>self.context:
            raise RuntimeError("local_context_overflow")

    def complete(self,messages,*,schema=None,max_tokens=3000,temperature=.2,deadline=None):
        import requests
        with self.lock:
            self.start(deadline)
            messages,temperature=prepare_local_request(self.tier,messages,temperature)
            if self.tier in ("quality","qwen3_32b","qwen3_30b"):
                # Qwen3-8B supports the documented soft /no_think switch.
                # Avoid hidden reasoning consuming the CPU/token budget.
                for m in reversed(messages):
                    if m.get("role")=="user":
                        m["content"]=str(m["content"])+"\n/no_think"
                        break
            if self.tier=="smollm":
                # SmolLM3 uses the system prompt switch, not Qwen's user switch.
                if messages and messages[0].get("role")=="system":
                    messages[0]["content"]=str(messages[0]["content"])+"\n/no_think"
                else:
                    messages.insert(0,{"role":"system","content":"/no_think"})
            payload={"model":self.model,"messages":messages,"temperature":max(0.,min(.5,float(temperature))),
                     "max_tokens":min(4500,max(64,int(max_tokens))),"stream":False}
            if self.tier in ("quality","qwen35","gemma4e4b","gemma412b","gemma412b_q5","gemma426b","qwen38_27b","ornith9b","glm47flash","bonsai25_27b","gemma431b","qwen35_35b","qwen3_32b","qwen36_27b","qwen3_30b"):
                payload["chat_template_kwargs"]={"enable_thinking":False}
            payload.update(model_generation_options(self.tier,max_tokens))
            if self.tier in LANGUAGE_SENSITIVE_TIERS:
                payload["seed"]=42
            if self.tier=="gptoss20b":
                payload["reasoning_effort"]="low"
            if schema:
                payload["response_format"]={"type":"json_schema","json_schema":{"name":"purffle","schema":schema,"strict":True}}
            else:
                payload["response_format"]={"type":"json_object"}
            try:
                with requests.Session() as session:
                    session.trust_env=False
                    if self.check_context:
                        self.check_request_context(session,payload,deadline)
                    remaining=_remaining(deadline)
                    connect=min(5,remaining/4)
                    response=session.post(f"http://127.0.0.1:{self.port}/v1/chat/completions",json=payload,
                                          timeout=(connect,min(600 if self.check_context and os.getenv("PURFFLE_WRITER_TEAM")=="1" else model_read_timeout(self.tier),remaining-connect)))
                    _remaining(deadline)
                    if not response.ok:
                        print("[LOCAL HTTP FAIL]",self.tier,"status=",response.status_code,flush=True)
                    response.raise_for_status()
                    choice=response.json()["choices"][0]
                content=choice["message"]["content"]
                try:
                    object_ok=isinstance(json.loads(content),dict)
                except (ValueError,TypeError):
                    object_ok=False
                if choice.get("finish_reason")!="stop" or not object_ok:
                    reason=choice.get("finish_reason")
                    # Only allowlisted metadata; do not log generated text or prompts.
                    print("[LOCAL OUTPUT FAIL]",self.tier,"finish=",reason if reason in ("length","stop","tool_calls","content_filter") else "other","json_object=",object_ok,flush=True)
                    raise RuntimeError("Local model returned incomplete/nonobject JSON")
                print("[LOCAL LLM]",self.model,"JSON candidate generated; normal validators still required",flush=True)
                return content
            except Exception as exc:
                # No prompt, source excerpts, model output or API secrets in error reports.
                if str(exc) in {"local_context_overflow","local_tokenizer_unavailable"}:
                    raise RuntimeError(str(exc)) from None
                raise RuntimeError("Local Qwen JSON generation failed: "+type(exc).__name__) from None

_INSTANCE=None
_ROUTER_LOCK=threading.RLock()
_GENERATING=threading.Event()
_FAILED=set()
_RECOVER_AT={}
_RECOVERY_USED=set()
def instance(tier="fast"):
    global _INSTANCE
    with _ROUTER_LOCK:
        if _INSTANCE is not None and _INSTANCE.tier!=tier:
            _INSTANCE.close()
            _INSTANCE=None
        if _INSTANCE is None:
            _INSTANCE=LocalQwen(tier)
        return _INSTANCE

def release_instance():
    """Stop the owned text server and wait for process exit before vision."""
    global _INSTANCE
    with _ROUTER_LOCK:
        if _INSTANCE is not None:
            _INSTANCE.close()
            _INSTANCE=None
    import gc
    gc.collect()

def release_vision_for_text():
    # The writer-team coverage path is serialized, so no visual inference is
    # running here. Release cached engines before a fresh text server.
    import sys
    import gc
    for module, method in (("visual_language_review","release_engines"),
                           ("siglip_review","release_engine")):
        loaded=sys.modules.get(module)
        if loaded is not None:
            getattr(loaded,method)()
    gc.collect()
    # Return unused malloc arenas where supported; never clear system caches.
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError,AttributeError):
        pass

def efficient_order(prefer, max_tokens, *, warm=None, cached=()):
    """Measured CPU baseline; quality preference is not a benchmark claim.
    Keep a warm 8B model, use 4B for compact requests, and only consider
    already cached alternate models. No heavy model is loaded implicitly.
    """
    quality_task=prefer=="quality" and int(max_tokens)>512
    if warm in ("fast","quality","granite","smollm","qwen35"):
        if not quality_task or warm in ("quality","qwen35"):
            order=[warm,"quality" if quality_task else "fast","fast","quality"]
        else:
            order=["quality",warm,"fast"]
    else:
        order=["quality","fast"] if quality_task else ["fast","quality"]
    return list(dict.fromkeys(order+[t for t in ("granite","smollm","qwen35") if t in cached]))

# Admission requires at least one real bilingual CPU smoke pass. This is
# not a production quality benchmark; editorial/source gates remain mandatory.
VERIFIED_LOCAL_TIERS=frozenset(MODELS)-{"nanbeige3b","k2mova36b"}
# GLM had intermittent startup failures; Muse is too slow for routine use.
ROUTINE_EXCLUDED={"glm47flash","muse30b"}
QUALITY_CACHED=("qwen35_35b","qwen3_30b_instruct","qwen38_27b","qwen36_27b",
                "gemma426b","nanbeige43_33b","k2horizon32b","inkling2mini",
                "qwen35","qwen3_32b","qwen3_30b","gemma431b","ornith9b",
                "gemma412b","gemma412b_q5","gptoss20b","lfm25_24b",
                "bonsai25_27b","bonsai27b","k2horizon7b")
COMPACT_TIERS=("fast","gemma4e4b","spark26_4b","granite","smollm")
# LLMBenchmark overall index snapshot 2026-12-03; not GGUF quality scores.
# https://llmbenchmark.ai/leaderboard and /leaderboard/2
TOP100_RANKS={"qwen35_35b":49,"qwen3_30b_instruct":77,"qwen3_32b":81,
              "qwen38_27b":82,"qwen36_27b":83,"glm47flash":86,"gemma426b":87,
              "qwen3_30b":89,"gptoss20b":91,"inkling2mini":95,"gemma327b":100}
TOP100_ROUTINE=tuple(t for t in TOP100_RANKS if t not in ROUTINE_EXCLUDED)
WRITER_TEAM=("gemma412b","qwen35_35b","qwen38_27b")

def ranked_context_size(tier):
    # Larger production context requires live validation; smoke tests stay 2k.
    return 8192 if tier in TOP100_ROUTINE or tier in WRITER_TEAM else context_size(tier)

def ranked_order(messages,max_tokens,*,role="",warm=None,excluded=(),allow_reuse=False,cached=()):
    if os.getenv("PURFFLE_V9_PILOT")=="1":
        from v9_quality import compact_model_order
        return compact_model_order(role, excluded)
    critical=bool(role in ("writer","research_planner","editor") or "review" in role or int(max_tokens)>512)
    if not critical:
        return quota_free_order(messages,max_tokens,role=role,warm=warm,cached=cached,
                                excluded=excluded,allow_reuse=allow_reuse)
    # Byte count is not token count. In particular English source prose and
    # a large caller output reservation previously excluded every model.
    # Actual template/tokenizer checks run on the chosen local server.
    order=list(WRITER_TEAM) if role=="writer" and os.getenv("PURFFLE_WRITER_TEAM")=="1" else list(TOP100_ROUTINE)
    # Ranked cold candidates can be downloaded on demand; reuse a warm
    # suitable ranked model, never silently demote a writer to a small model.
    if "review" in role:
        order=sorted(order,key=lambda t:t not in ("gemma426b","gptoss20b","inkling2mini","gemma327b"))
        if os.getenv("PURFFLE_WRITER_TEAM")=="1":
            # Keep ranked reviewers first, then independent tested compact
            # reviewers rather than declaring the entire team unavailable.
            order+=["qwen35","gemma4e4b","quality"]
    if warm in order:
        order=[warm]+[t for t in order if t!=warm]
    if os.getenv("PURFFLE_RETENTION_MODEL_ROLES")=="1":
        preferred={"writer":("gemma412b","qwen35_35b","qwen38_27b"),
                   "fact_reviewer":("qwen38_27b","qwen35_35b","qwen35"),
                   "creative_reviewer":("gemma426b","gptoss20b","gemma4e4b")}.get(role,())
        # Role priority beats warm-model convenience; actual author exclusions
        # are still applied below. Keep all existing qualified fallbacks.
        order=list(dict.fromkeys((*preferred,*order)))
    excluded=set(excluded)
    independent=[t for t in order if local_model_id(t) not in excluded and "local-qwen" not in excluded]
    return independent+([t for t in order if t not in independent] if allow_reuse else [])

def prepare_ranked_disk(root,tier):
    import shutil
    root=Path(root).resolve()
    model,_,_,max_bytes=MODELS[tier]
    target=root/(model+".gguf")
    needed=2*1024**3+(0 if target.is_file() else max_bytes)
    workspace=os.getenv("GITHUB_WORKSPACE","")
    # Only disposable hosted runner workspace; never delete user cache.
    disposable=(os.getenv("GITHUB_ACTIONS")=="true" and os.getenv("PURFFLE_EVICT_RUNNER_WEIGHTS")=="1"
                and workspace and root==(Path(workspace)/".cache/local-llm").resolve())
    if disposable and shutil.disk_usage(root).free<needed:
        for other in sorted(HEAVY_TIERS|set(WRITER_TEAM)):
            if other==tier:
                continue
            path=root/(MODELS[other][0]+".gguf")
            if path.is_file() and not path.is_symlink():
                path.unlink()
                print("[LOCAL CACHE EVICT]",other,flush=True)
            if shutil.disk_usage(root).free>=needed:
                break
    if shutil.disk_usage(root).free<needed:
        raise RuntimeError("Insufficient free disk for ranked model")

def check_ranked_memory(tier):
    try:
        available=int(next(line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:")))*1024
    except (OSError,ValueError,StopIteration,IndexError):
        return
    try:
        limit=Path("/sys/fs/cgroup/memory.max").read_text().strip()
        if limit!="max":
            current=int(Path("/sys/fs/cgroup/memory.current").read_text())
            # Inactive file pages (e.g. previous mmap weights) are reclaimable;
            # do not count them as permanently resident anonymous memory.
            try:
                stats=dict(line.split() for line in Path("/sys/fs/cgroup/memory.stat").read_text().splitlines())
                reclaimable=min(current,max(0,int(stats.get("inactive_file",0))))
            except (OSError,ValueError):
                reclaimable=0
            available=min(available,int(limit)-current+reclaimable)
    except (OSError,ValueError):
        pass
    required=MODELS[tier][3]+2*1024**3
    print("[LOCAL RAM]",tier,"available_mib=",round(available/1024**2),
          "required_mib=",round(required/1024**2),flush=True)
    if available<required:
        raise RuntimeError("Insufficient available RAM for ranked model")

def local_model_id(tier):
    # Quantizations of the same model cannot count as independent reviewers.
    return "local:"+("gemma412b" if tier=="gemma412b_q5" else tier)

def quota_free_order(messages, max_tokens, *, role="", warm=None, cached=(),
                     excluded=(), allow_reuse=False, primary=""):
    cached=set(cached)
    excluded=set(excluded)
    critical=(role in ("writer","research_planner","editor") or "review" in role)
    compact=not critical and int(max_tokens)<=512
    # Conservative admission for small-context heavy weights. The runtime
    # still enforces the real tokenizer/context limit.
    input_estimate=sum(len(str(m.get("content","")).encode("utf-8")) for m in messages)//2+256
    def eligible(tier):
        if tier not in VERIFIED_LOCAL_TIERS or tier in ROUTINE_EXCLUDED:
            return False
        if tier in HEAVY_TIERS:
            return (tier in cached or tier==warm) and input_estimate+int(max_tokens)<=context_size(tier)
        return True
    if compact:
        order=([warm] if warm and eligible(warm) and warm not in HEAVY_TIERS else [])
        order+=["fast"]+[t for t in COMPACT_TIERS if t in cached]+["quality"]
    else:
        # Keep a suitable warm author/editor, then reuse downloaded stronger
        # weights. On a clean runner use the proven 8B baseline, and a
        # different compact Gemma reviewer when the writer is excluded.
        quality_set=set(QUALITY_CACHED)|{"quality","gemma4e4b"}
        order=([warm] if warm in quality_set and eligible(warm) else [])
        order+=[t for t in QUALITY_CACHED if t in cached]+["quality","gemma4e4b","qwen35"]
    if primary and eligible(primary) and (compact or primary not in COMPACT_TIERS or primary=="gemma4e4b"):
        order=[primary]+order
    order=list(dict.fromkeys(t for t in order if eligible(t)))
    independent=[t for t in order if local_model_id(t) not in excluded and "local-qwen" not in excluded]
    reused=[t for t in order if t not in independent]
    return independent+(reused if allow_reuse else [])

def team_review_order(order,role):
    if os.getenv("PURFFLE_V9_PILOT")=="1":
        return order
    if os.getenv("PURFFLE_RETENTION_MODEL_ROLES")=="1":
        preferred={"fact_reviewer":("qwen38_27b","qwen35","qwen35_35b","gemma4e4b"),
                   "creative_reviewer":("gemma426b","gptoss20b","gemma4e4b","qwen35")}.get(role,())
        if preferred:
            return list(dict.fromkeys([t for t in preferred if t in order]+list(order)))
    # Evidence-only audit: prioritize independent compact reviewers.
    compact=[t for t in ("qwen35","gemma4e4b","quality") if t in order]
    heavy=[t for t in order if t not in compact]
    if role=="fact_reviewer":
        return compact+heavy[:2]
    if os.getenv("PURFFLE_PARALLEL_WRITER_DIR"):
        if role=="creative_reviewer" and "gptoss20b" in order:
            return ["gptoss20b"]+[t for t in compact if t!="gptoss20b"]+[t for t in heavy if t!="gptoss20b"][:1]
        if role=="writer_selection_reviewer":
            # Reserve GPT-OSS for the distinct retention editor role.
            heavy=[t for t in heavy if t!="gptoss20b"]
            return heavy[:1]+compact[:1]+heavy[1:2]+compact[1:]
    # One large creative reviewer, then an independent compact backup.
    return heavy[:1]+compact[:1]+heavy[1:2]+compact[1:]

def team_attempt_seconds(remaining,role,has_fallback):
    if os.getenv("PURFFLE_V9_PILOT")=="1":
        if os.getenv("PURFFLE_V913_RECOVERY")=="1":
            return min(500 if has_fallback else 600,remaining)
        return min(240 if has_fallback else 360,remaining)
    if role=="writer":
        return min(900,remaining)
    if "review" in role and has_fallback:
        return min(480,max(0,remaining-240)) if remaining>360 else min(180,remaining/2)
    return min(600,remaining)

def complete_adaptive(messages,*,schema=None,max_tokens=3000,temperature=.2,prefer="quality",
                      budget_seconds=None,max_tiers=None,routing_profile="",role="",
                      excluded=(),allow_reuse=False,return_model=False,exact_tier=None):
    """One loaded model at a time. Switch only for infrastructure or invalid JSON.
    Substantive negative scientific reviews are returned as-is, never voted away.
    """
    global _INSTANCE
    deadline=time.monotonic()+float(budget_seconds) if budget_seconds is not None else None
    with _ROUTER_LOCK:
        quality_enabled=os.getenv("PURFFLE_LOCAL_QUALITY","0")=="1"
        order=["quality","fast"] if quality_enabled and prefer=="quality" else ["fast","quality"] if quality_enabled else ["fast"]
        if quality_enabled and _INSTANCE is not None and _INSTANCE.tier=="quality":
            # Keep the larger model warm after escalation rather than swap
            # between generation and review on every chapter.
            order=["quality","fast"]
        # Explicit candidate selection is opt-in. Baseline production order
        # and max_tiers remain unchanged; a failed candidate cannot disable Qwen.
        if os.getenv("PURFFLE_LOCAL_PROFILE","")=="efficient":
            root=Path(os.getenv("PURFFLE_LOCAL_LLM_CACHE",".cache/local-llm")).resolve()
            cached={tier for tier in ("granite","smollm","qwen35")
                    if (root/(MODELS[tier][0]+".gguf")).is_file()}
            warm=(_INSTANCE.tier if _INSTANCE is not None and _INSTANCE.process
                  and _INSTANCE.process.poll() is None else None)
            order=efficient_order(prefer,max_tokens,warm=warm,cached=cached)
        primary=os.getenv("PURFFLE_LOCAL_PRIMARY","")
        ranked=routing_profile=="ranked" or os.getenv("PURFFLE_LOCAL_PROFILE")=="ranked"
        quota_free=ranked or routing_profile=="quota_free" or os.getenv("PURFFLE_LOCAL_ONLY")=="1"
        if quota_free:
            root=Path(os.getenv("PURFFLE_LOCAL_LLM_CACHE",".cache/local-llm")).resolve()
            cached={tier for tier in VERIFIED_LOCAL_TIERS if (root/(MODELS[tier][0]+".gguf")).is_file()}
            warm=(_INSTANCE.tier if _INSTANCE is not None and _INSTANCE.process
                  and _INSTANCE.process.poll() is None else None)
            if ranked:
                order=ranked_order(messages,max_tokens,role=role,warm=warm,cached=cached,
                                   excluded=excluded,allow_reuse=allow_reuse)
            else:
                order=quota_free_order(messages,max_tokens,role=role,warm=warm,cached=cached,
                                       excluded=excluded,allow_reuse=allow_reuse,primary=primary)
        elif primary in MODELS and primary not in ("fast","quality"):
            order=[primary]+[tier for tier in order if tier!=primary]
        if exact_tier is not None:
            if not ranked or exact_tier not in WRITER_TEAM or role!="writer" or local_model_id(exact_tier) in excluded:
                raise RuntimeError("local_writer_team_invalid_assignment")
            order=[exact_tier]
        if os.getenv("PURFFLE_V9_PILOT")=="1":
            from v9_quality import restore_retryable_models
            order=restore_retryable_models(order,_FAILED,_RECOVER_AT,_RECOVERY_USED,time.monotonic())
        else:
            order=[tier for tier in order if tier not in _FAILED]
        if ranked:
            print("[LOCAL ROUTE]",role or "general","candidates=",",".join(order),
                  "output_budget=",max_tokens,"request_bytes=",sum(len(str(m.get("content","")).encode("utf-8")) for m in messages),flush=True)
        if not order and ranked:
            raise RuntimeError("local_ranked_no_eligible_model")
        failures=[]
        if ranked and os.getenv("PURFFLE_WRITER_TEAM")=="1":
            release_vision_for_text()
            if "review" in role and exact_tier is None:
                # Try the two preferred heavy reviewers, then compact ones
                # within the same stage deadline; no change to fact gates.
                order=team_review_order(order,role)
        if max_tiers is not None:
            order=order[:max(1,int(max_tiers))]
        for index,tier in enumerate(order):
            if deadline is not None and time.monotonic()>=deadline:
                failures.append("stage_budget_exhausted")
                break
            started=time.monotonic()
            telemetry=None
            status,category="failed","interrupted"
            if os.getenv("SCIENCE_REPORT"):
                from model_telemetry import Attempt
                telemetry=Attempt(tier,role,Path(os.getenv("PURFFLE_LOCAL_LLM_CACHE",".cache/local-llm")).resolve().parent,lambda:_INSTANCE)
            _GENERATING.set()
            try:
                worker=instance(tier)
                if quota_free:
                    worker.root.mkdir(parents=True,exist_ok=True)
                    if ranked and (tier in (*TOP100_ROUTINE,*WRITER_TEAM) or (os.getenv("PURFFLE_WRITER_TEAM")=="1" and "review" in role)):
                        if not worker.process or worker.process.poll() is not None:
                            check_ranked_memory(tier)
                            prepare_ranked_disk(worker.root,tier)
                            worker.context=ranked_context_size(tier)
                            worker.check_context=True
                    else:
                        check_heavy_disk(worker.root,worker.root/(worker.model+".gguf"),worker.max_bytes)
                if (not quota_free and deadline is not None and os.getenv("PURFFLE_LAZY_LOCAL_DOWNLOAD")=="1"
                        and not worker.process
                        and not all((worker.root/name).is_file() for name in
                                    (worker.model+".gguf","llama-b12644.tar.gz"))):
                    # Only a genuinely needed cold fallback pays setup cost.
                    # Verified download and inference each remain bounded.
                    cold_started=time.monotonic()
                    worker.start(cold_started+180)
                    deadline+=time.monotonic()-cold_started
                    print("[LOCAL COLD SETUP] seconds=",round(time.monotonic()-cold_started,2),flush=True)
                attempt_deadline=min(deadline,started+600) if ranked and deadline is not None else deadline
                if ranked and deadline is not None and os.getenv("PURFFLE_WRITER_TEAM")=="1":
                    attempt_deadline=started+team_attempt_seconds(max(0,deadline-started),role,index+1<len(order))
                kwargs={"deadline":attempt_deadline} if attempt_deadline is not None else {}
                answer=worker.complete(messages,schema=schema,max_tokens=max_tokens,temperature=temperature,**kwargs)
                if schema is not None:
                    from jsonschema import Draft202012Validator
                    if not Draft202012Validator(schema).is_valid(json.loads(answer)):
                        raise ValueError("Local response failed requested schema")
                status,category="accepted_json","none"
                return (answer,local_model_id(tier)) if return_model else answer
            except Exception as exc:
                detail=str(exc)
                category=(detail if detail in {"Local model stage budget exhausted","Local Qwen startup timeout","Local response failed requested schema","local_context_overflow","local_tokenizer_unavailable","Insufficient available RAM for ranked model","Insufficient free disk for ranked model","Insufficient free disk for optional large local model"}
                          or detail.startswith("Local Qwen JSON generation failed: ") else type(exc).__name__)
                print("[LOCAL ROUTER]",tier,"failed",category,flush=True)
                failures.append(tier+":"+category)
                # A stage-specific timeout does not disqualify a model for a shorter future request.
                transient=detail in ("local_context_overflow","Insufficient available RAM for ranked model","Local model stage budget exhausted") or detail.endswith("ReadTimeout")
                if not transient and (deadline is not None or (_INSTANCE is not None and _INSTANCE.failed)):
                    _FAILED.add(tier)
                    if os.getenv("PURFFLE_V9_PILOT")=="1":
                        from v9_quality import recoverable_model_failure
                        if recoverable_model_failure(detail) and tier not in _RECOVERY_USED:
                            _RECOVER_AT[tier]=time.monotonic()+120.
                if _INSTANCE is not None:
                    _INSTANCE.close()
                    _INSTANCE=None
            finally:
                _GENERATING.clear()
                if telemetry is not None:
                    telemetry.finish(status,category)
                print("[LOCAL STAGE TIMING]",tier,"wall_seconds=",round(time.monotonic()-started,2),flush=True)
        if ranked:
            raise RuntimeError("local_ranked_models_unavailable: "+("; ".join(failures) or "stage budget exhausted"))
        raise RuntimeError("All permitted local models unavailable")

def local_completion(**kwargs):
    fmt=kwargs.get("response_format") or {}
    schema=(fmt.get("json_schema") or {}).get("schema")
    content=complete_adaptive(kwargs["messages"],schema=schema,
        max_tokens=kwargs.get("max_tokens",3000),temperature=kwargs.get("temperature",.2),prefer="quality")
    return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop",message=SimpleNamespace(content=content))])

def install_short_provider(upstream):
    if not enabled() or "purffle-local" in upstream.PRESETS:
        return
    original=upstream.build_provider
    upstream.PRESETS["purffle-local"]=upstream.Preset("purffle-local","Local CPU adaptive",
        "http://127.0.0.1",(),QUALITY_MODEL,local=True,schema_mode=True)
    class Provider(upstream.Provider):
        name="purffle-local"
        model=QUALITY_MODEL
        def complete(self,system,user,*,schema=None,temperature=.2,max_tokens=4000):
            return complete_adaptive([{"role":"system","content":system},{"role":"user","content":user}],
                schema=schema,max_tokens=max_tokens,temperature=temperature,prefer="quality")
    def build(name,settings,model=""):
        return Provider() if name=="purffle-local" else original(name,settings,model)
    upstream.build_provider=build

if __name__=="__main__":
    # Real CPU inference smoke check; independent of paid APIs.
    tier=os.getenv("PURFFLE_TEST_MODEL","fast")
    schema={"type":"object","properties":{"answer":{"type":"string"}},"required":["answer"],"additionalProperties":False}
    cases=[("en","Return a JSON object with the answer field in English, written as one word, not a digit.",
                 "What is two plus two?","four"),
           ("de","Gib ein JSON-Objekt zurück. Schreibe den Wert im Feld answer ausschließlich auf Deutsch als einzelnes ausgeschriebenes Wort, nicht als Ziffer.",
                 "Wie viel ist zwei plus zwei?","vier")]
    if tier in LANGUAGE_SENSITIVE_TIERS:
        # Distinct questions, not repeated sampling until one passes.
        cases.extend([("de",cases[1][1],"Wie viel ist drei plus zwei?","fünf"),
                      ("de",cases[1][1],"Wie viel ist vier plus drei?","sieben")])
    for lang,system,prompt,expected in cases:
        result=json.loads(instance(tier).complete([{"role":"system","content":system},
                    {"role":"user","content":prompt}],schema=schema,max_tokens=64,temperature=0.))
        actual=result.get("answer","")
        if not isinstance(actual,str) or actual.strip().casefold()!=expected:
            # Only synthetic arithmetic answers, never production content.
            print("[LOCAL SMOKE FAIL]",tier,lang,"expected=",repr(expected),
                  "actual=",repr(str(actual)[:80]),flush=True)
            raise RuntimeError("Local bilingual smoke test failed: "+lang)
        print("[LOCAL SMOKE PASS]",tier,lang,flush=True)
    # Exercise actual narration-shaped output and literal source evidence,
    # not only arithmetic or a mocked provider.
    scene_schema={"type":"object","properties":{"narration":{"type":"string"},
        "visual_search_query":{"type":"string"},"source_quote":{"type":"string"}},
        "required":["narration","visual_search_query","source_quote"],"additionalProperties":False}
    source="Ocean surface waves are commonly generated by wind transferring energy to the water."
    for lang in ("en","de"):
        started=time.monotonic()
        answer=json.loads(instance(tier).complete([{"role":"system","content":"Return only JSON. Quote the supplied source verbatim. Do not invent facts."},
            {"role":"user","content":("Write a short educational narration in English. Use English for visual_search_query and copy source_quote verbatim: " if lang=="en" else "Schreibe einen kurzen, lehrreichen Sprechertext auf Deutsch im Feld narration. Das Feld visual_search_query muss Englisch bleiben. Kopiere source_quote wortgetreu aus dieser englischen Quelle: ")+source}],
            schema=scene_schema,max_tokens=350))
        if answer["source_quote"] not in source or len(answer["source_quote"])<15 or len(answer["narration"].split())<8 or not answer["visual_search_query"].strip():
            raise RuntimeError("Narration/source quote smoke failed "+lang)
        print("[LOCAL NARRATION PASS]",tier,lang,"seconds",round(time.monotonic()-started,1),flush=True)
