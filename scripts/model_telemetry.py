"""Local-only diagnostic measurements; no prompts, credentials or URLs."""
import json
import os
import shutil
import threading
import time
from pathlib import Path

def snapshot(root, pid=None):
    data={"cpu_affinity":None,"memory_available_mib":None,"disk_free_mib":None,
          "model_rss_mib":None}
    try:
        data["cpu_affinity"]=len(os.sched_getaffinity(0))
    except (AttributeError,OSError):
        data["cpu_affinity"]=os.cpu_count()
    try:
        line=next(x for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:"))
        data["memory_available_mib"]=round(int(line.split()[1])/1024,2)
    except (OSError,StopIteration,ValueError):
        pass
    try:
        data["disk_free_mib"]=round(shutil.disk_usage(root).free/1024**2,2)
    except OSError:
        pass
    if pid:
        try:
            line=next(x for x in Path(f"/proc/{pid}/status").read_text().splitlines() if x.startswith("VmRSS:"))
            data["model_rss_mib"]=round(int(line.split()[1])/1024,2)
        except (OSError,StopIteration,ValueError):
            pass
    return data

class Attempt:
    def __init__(self, tier, role, root, worker_getter):
        self.tier,self.role,self.root,self.worker_getter=tier,role,root,worker_getter
        self.started=time.monotonic()
        self.stop_event=threading.Event()
        self.before=snapshot(root)
        self.peak_rss=None
        self.min_memory=self.before["memory_available_mib"]
        self.min_disk=self.before["disk_free_mib"]
        self.thread=threading.Thread(target=self._sample,daemon=True)
        self.thread.start()

    def _sample(self):
        while not self.stop_event.is_set():
            worker=self.worker_getter()
            proc=getattr(worker,"process",None)
            data=snapshot(self.root,getattr(proc,"pid",None))
            for attr,key,operation in (("peak_rss","model_rss_mib",max),
                                        ("min_memory","memory_available_mib",min),
                                        ("min_disk","disk_free_mib",min)):
                value=data[key]
                if value is not None:
                    old=getattr(self,attr)
                    setattr(self,attr,value if old is None else operation(old,value))
            self.stop_event.wait(1)

    def finish(self, status, category):
        self.stop_event.set()
        self.thread.join(timeout=2)
        end=snapshot(self.root)
        report=os.getenv("SCIENCE_REPORT")
        if not report:
            return
        data={"model":self.tier,"role":self.role,"status":status,"category":category,
              "wall_seconds":round(time.monotonic()-self.started,3),
              "before":self.before,"after":end,"sampled_peak_model_rss_mib":self.peak_rss,
              "sampled_min_available_memory_mib":self.min_memory,"sampled_min_disk_free_mib":self.min_disk,
              "scope":"1 second samples, model process RSS only; not process-tree peak"}
        try:
            target=Path(report).with_name("model-attempts.jsonl")
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("a",encoding="utf-8") as file:
                file.write(json.dumps(data,ensure_ascii=False)+"\n")
        except OSError:
            pass
