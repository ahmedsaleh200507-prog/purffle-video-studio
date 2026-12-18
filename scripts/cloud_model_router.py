"""Shared ordered free-tier model router for Shorts and long documentaries.

No paid-only model, grounding/tool calls, key disclosure or billing changes.
Cloud account billing tier cannot be inferred from an API key; use free-tier keys.
The existing narration, evidence and media validators remain authoritative.
"""
from __future__ import annotations
import json
import os
import re
import time
from types import SimpleNamespace
from contextlib import contextmanager
from contextvars import ContextVar

_ROLE = ContextVar('text_model_role', default=None)

@contextmanager
def model_role(role, *, prefer=None, exclude=(), allow_reuse=False, exact_tier=None):
    state={'role':role,'prefer':prefer,'exclude':set(exclude),'accepted':[],
           'allow_reuse':allow_reuse,'reused':[],'exact_tier':exact_tier}
    token=_ROLE.set(state)
    try:
        yield state
    finally:
        _ROLE.reset(token)


MODELS=(
    ("gemini","gemini-4-hydrogen"),
    ("groq","openai/gpt-oss-120b"),
    ("gemini","gemini-3.6-flash"),
    ("groq","qwen/qwen3.8-27b"),
    ("gemini","gemini-3.1-flash-lite"),
    ("groq","openai/gpt-oss-20b"),
)
NVIDIA_MODEL="nvidia/nemotron-3-ultra-550b-a55b"
EXPERIMENTAL_CLOUD_MODELS=(("gemini","gemini-3.8-flash"),
                           ("nvidia","z-ai/glm-5.3"),
                           ("nvidia","z-ai/glm-5.3-flash"))
URLS={"gemini":"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
      "groq":"https://api.groq.com/openai/v1/chat/completions",
      "nvidia":"https://integrate.api.nvidia.com/v1/chat/completions"}
KEYS={"gemini":"GEMINI_API_KEY","groq":"GROQ_API_KEY","nvidia":"NVIDIA_API_KEY"}

def nvidia_allowed(env):
    # Developer-program API is for non-production trials. An affirmative
    # free-account flag alone does not grant production-use rights.
    return (env.get("PURFFLE_NVIDIA_FREE_CONFIRMED")=="1" and
            (env.get("PURFFLE_NVIDIA_TRIAL_AUDIT")=="1" or
             env.get("PURFFLE_NVIDIA_PRODUCTION_CONFIRMED")=="1"))

def experimental_cloud_allowed(env,provider,model):
    if (provider,model) not in EXPERIMENTAL_CLOUD_MODELS:
        return True
    if env.get("PURFFLE_EXPERIMENTAL_CLOUD_MODELS")!="1" or env.get("PURFFLE_RELIABLE_MODEL_PROFILE")!="1":
        return False
    if provider=="gemini":
        # A key alone cannot prove the account is on the free tier.
        return env.get("PURFFLE_GEMINI_FREE_CONFIRMED")=="1"
    return nvidia_allowed(env)


# Observed HTTP 410 on repeated live audits. Keep the candidate in the
# explicit audit inventory, but not in automatic author/reviewer selection.
RETIRED_CLOUD_CANDIDATES={("nvidia","z-ai/glm-5.3")}


def model_order(env):
    if env.get("PURFFLE_LOCAL_ONLY")=="1":
        return (("local","local-qwen"),)
    # Candidate profile is explicitly opt-in until live schema and editorial
    # tests pass. Do not remove baseline models based on one bad draft.
    if env.get("PURFFLE_RELIABLE_MODEL_PROFILE")!="1":
        return MODELS
    models=[("groq","openai/gpt-oss-120b"),("groq","qwen/qwen3.8-27b"),
            ("gemini","gemini-3.1-flash-lite")]
    if nvidia_allowed(env):
        models.insert(1,("nvidia",NVIDIA_MODEL))
    # Gemini 3.6 has a separately observed successful live response.
    # Hydrogen repeatedly failed transport; GPT-OSS 20B added unsupported
    # details in the shared test. Exclude both from the experimental profile.
    models.append(("gemini","gemini-3.6-flash"))
    models.extend(pair for pair in EXPERIMENTAL_CLOUD_MODELS
                  if pair not in RETIRED_CLOUD_CANDIDATES and experimental_cloud_allowed(env,*pair))
    return tuple(models)

def current_model_role():
    return _ROLE.get()


def strict_role_active():
    role=_ROLE.get()
    return bool(role and role['exclude'])

class ModelError(RuntimeError):
    def __init__(self,status,detail="",retry_after=None):
        self.status_code=status
        self.detail=detail
        self.retry_after=retry_after
        super().__init__(f"model response unavailable ({status})")

def enabled(env=None):
    env=os.environ if env is None else env
    return env.get("PURFFLE_LOCAL_ONLY")=="1" or env.get("PURFFLE_CLOUD_MODEL_ROUTER","0")=="1"

def validate_json(content,schema=None):
    if not isinstance(content,str):
        raise ModelError(422)
    try:
        data=json.loads(content)
    except (TypeError,ValueError):
        raise ModelError(422) from None
    if not isinstance(data,dict):
        raise ModelError(422)
    if schema:
        # jsonschema is installed explicitly in production and audit jobs.
        from jsonschema import Draft202012Validator
        if not Draft202012Validator(schema).is_valid(data):
            raise ModelError(422)
    # Empty narration blocks are schema-valid strings on several free
    # endpoints. Reject them at the router, before wasting another complete
    # writing/review cycle. Empty revision feedback remains legitimate.
    properties=(schema or {}).get("properties",{})
    if "title" in properties and "narration" in properties:
        lines=data.get("narration")
        if (not isinstance(data.get("title"),str) or not data["title"].strip()
                or not isinstance(lines,list) or not 2<=len(lines)<=4
                or any(not isinstance(x,str) or not x.strip() for x in lines)):
            raise ModelError(422,"incomplete")
    if "title" in properties and "scenes" in properties:
        scenes=data.get("scenes")
        if isinstance(scenes,list) and any(isinstance(x,dict) and
                "narration" in x and not str(x["narration"]).strip() for x in scenes):
            raise ModelError(422,"incomplete")
    return data

def ranked_output_budget(schema,max_tokens):
    # Limit only known compact schemas; never shrink a documentary chapter
    # or generic unknown request. Validators and factual flags are unchanged.
    fields=set((schema or {}).get("properties",{}))
    if fields in ({"title","narration"},{"narration"},{"hook"},{"winner","reason"},{"edits"}):
        return min(max_tokens,512)
    if fields=={"winner","reason","ranking"}:
        return min(max_tokens,1200)
    if {"scores","exact_question_answered","no_unsupported_or_misleading_claims"}<=fields:
        return min(max_tokens,1600)
    if {"exact_answer_supported","all_material_claims_supported","scene_checks"}<=fields:
        return min(max_tokens,2400 if "claim_ledger" in fields else 1600)
    return max_tokens

class Router:
    def __init__(self,env=None,post=None,clock=None):
        env=os.environ if env is None else env
        self.local_only=env.get("PURFFLE_LOCAL_ONLY")=="1"
        self.ranked_local=self.local_only and env.get("PURFFLE_LOCAL_PROFILE")=="ranked"
        self.writer_team=self.ranked_local and env.get("PURFFLE_WRITER_TEAM")=="1"
        self.keys={provider:("" if self.local_only else env.get(name,"").strip()) for provider,name in KEYS.items()}
        self.models=model_order(env)
        self.allowed_experimental={pair for pair in EXPERIMENTAL_CLOUD_MODELS if experimental_cloud_allowed(env,*pair)}
        self.local=self.local_only or env.get("PURFFLE_LOCAL_LLM","0")=="1"
        self.reliable=env.get("PURFFLE_RELIABLE_MODEL_PROFILE")=="1"
        if not nvidia_allowed(env) or not self.reliable:
            self.keys["nvidia"]=""
        self.post=post
        self.clock=clock or time.monotonic
        self.blocked=set()
        self.cooldown={}
        self.explicit_rate_limits=set()
        self.events=[]

    def _event(self,model,status):
        self.events.append({"model":model,"status":status})
        role=_ROLE.get()
        if role is not None:
            self.events[-1]["role"]=role["role"]
            if status=="accepted_json":
                role["accepted"].append(model)
        print("[TEXT MODEL]",model,status,flush=True)

    def request(self,provider,model,*,messages,schema=None,max_tokens=4000,temperature=.2,remaining=None):
        import requests
        if self.local_only:
            raise ModelError(403,"local_only_no_external_inference")
        if (provider,model) in EXPERIMENTAL_CLOUD_MODELS and (provider,model) not in self.allowed_experimental:
            raise ModelError(403,"experimental_access_not_confirmed")
        if not self.keys[provider]:
            raise ModelError(401)
        payload={"model":model,"messages":messages,"temperature":float(temperature),
                 "max_tokens":min(8192,max(64,int(max_tokens))),"stream":False}
        if schema:
            fmt={"name":"purffle_reply","schema":schema}
            if provider=="groq":
                fmt["strict"]=True
            payload["response_format"]={"type":"json_schema","json_schema":fmt}
        else:
            payload["response_format"]={"type":"json_object"}
        # NVIDIA Ultra does not document strict JSON schema enforcement.
        # Explicitly prompt the exact same schema, and validate locally without
        # weakening it. Invalid, partial, or unsupported output never passes.
        if provider=="nvidia":
            payload["response_format"]={"type":"json_object"}
            payload["chat_template_kwargs"]={"enable_thinking":False}
            payload["temperature"]=max(.01,payload["temperature"])
            instruction="Return only a JSON object. No markdown or reasoning."
            if schema is not None:
                instruction+=" Match this JSON Schema exactly: "+json.dumps(schema,ensure_ascii=False)
            copied=[dict(row) for row in messages]
            if copied and copied[0].get("role")=="system":
                copied[0]["content"]=instruction+"\n"+copied[0]["content"]
            else:
                copied.insert(0,{"role":"system","content":instruction})
            payload["messages"]=copied
        # Low hidden reasoning helps preserve JSON output space under free TPM.
        if provider=="groq":
            payload["reasoning_effort"]="low"
        sender=self.post or requests.post
        # The reliable Shorts profile uses a single completion budget, not
        # 75 seconds for every endpoint in the chain.
        connect,read=(10,75 if self.reliable else 120)
        if remaining is not None:
            connect=min(5,max(.1,remaining/4))
            read=min(40,max(.1,remaining-connect))
        try:
            response=sender(URLS[provider],headers={"Authorization":"Bearer "+self.keys[provider],
                            "Content-Type":"application/json"},json=payload,timeout=(connect,read),
                            allow_redirects=False)
        except (requests.RequestException,OSError,TimeoutError):
            raise ModelError(503,"network") from None
        status=int(response.status_code)
        if status!=200:
            # Inspect but never output account/provider error details.
            detail=""
            retry_after=None
            if status==400:
                try:
                    body=str(response.json().get("error",{})).lower()
                    if any(x in body for x in ("schema","response_format","json_validate","json validation")):
                        detail="schema_rejected"
                    elif any(x in body for x in ("token","context length","context_length")):
                        detail="token_request_rejected"
                    else:
                        detail="bad_request"
                except Exception:
                    detail="bad_request"
            if status==429:
                try:
                    body=str(response.json().get("error",{})).lower()
                    # Only explicit account/project/organization-wide
                    # limits justify cooling all sibling model endpoints.
                    if any(x in body for x in ("organization-wide","organisation-wide","project-wide","account-wide","shared quota","project quota","organization quota")):
                        detail="shared_quota"
                    elif any(x in body for x in ("per day","daily","(tpd)","(rpd)","perday","per_day")):
                        detail="daily"
                except Exception:
                    body=""
                if not detail and self.reliable:
                    try:
                        delay=float(getattr(response,"headers",{}).get("Retry-After",""))
                    except (TypeError,ValueError):
                        match=re.search(r"try again in\s+([0-9]+(?:\.[0-9]+)?)s",body)
                        delay=float(match.group(1)) if match else 0
                    if 0 < delay <= 65:
                        retry_after=delay+1
            raise ModelError(status,detail,retry_after)
        try:
            choice=response.json()["choices"][0]
            if choice.get("finish_reason")!="stop":
                raise ModelError(422,"truncated" if choice.get("finish_reason")=="length" else "incomplete")
            content=choice["message"]["content"]
        except (ValueError,TypeError,KeyError,IndexError,AttributeError):
            raise ModelError(422) from None
        validate_json(content,schema)
        return content

    def complete(self,messages,*,schema=None,max_tokens=4000,temperature=.2):
        role=_ROLE.get()
        excluded=role["exclude"] if role else set()
        if self.local_only:
            from local_llm import complete_adaptive
            # A bounded stage with at most two models. Never switch on a
            # valid negative review, or send a request to an external API.
            if self.ranked_local:
                max_tokens=ranked_output_budget(schema,max_tokens)
            budget=900 if self.ranked_local else (600 if max_tokens>1600 else 360)
            if self.writer_team and role:
                if role["role"]=="writer" and role.get("exact_tier"):
                    budget=1050
                elif role["role"]=="fact_reviewer":
                    budget=1200
            team_kwargs={}
            if os.getenv("PURFFLE_V9_PILOT")=="1":
                budget=1500 if os.getenv("PURFFLE_V913_RECOVERY")=="1" else 600
                from v9_quality import compact_output_budget
                max_tokens=compact_output_budget(schema,max_tokens)
            if self.writer_team and role:
                from local_llm import WRITER_TEAM,local_model_id
                if "review" in role["role"] and not (os.environ.get("PURFFLE_RETENTION_MODEL_ROLES")=="1" and role["role"] in ("fact_reviewer","creative_reviewer")):
                    excluded=excluded|{local_model_id(t) for t in WRITER_TEAM}
                if role.get("exact_tier"):
                    team_kwargs["exact_tier"]=role["exact_tier"]
            text,model=complete_adaptive(messages,schema=schema,max_tokens=max_tokens,
                temperature=temperature,prefer="quality",budget_seconds=budget,
                max_tiers=4 if os.getenv("PURFFLE_V913_RECOVERY")=="1" else (5 if self.writer_team and role and "review" in role["role"] else 2),
                routing_profile="ranked" if self.ranked_local else "quota_free",role=role["role"] if role else "",excluded=excluded,
                allow_reuse=bool(role and role["allow_reuse"] and not (self.writer_team and "review" in role["role"])),return_model=True,**team_kwargs)
            validate_json(text,schema)
            if role and (model in excluded or "local-qwen" in excluded):
                role["reused"].append(model)
            self._event(model,"accepted_json")
            return text
        ordered=sorted(self.models,key=lambda pair:role["prefer"] not in pair) if role and role["prefer"] else self.models
        # When an experimental role prefers an unavailable endpoint family,
        # preserve the same model exclusions. Never override independence.
        if self.reliable and role and role["role"]=="writer" and role["prefer"]=="gemini":
            ordered=sorted(self.models,key=lambda pair:pair[0]!="nvidia")
        # A healthy cloud reviewer is preferable to a cold CPU fallback
        # after independent cloud options fail. Reuse is allowed only by the
        # caller, always with the same strict source-based review and schema.
        independent=[pair for pair in ordered if pair[1] not in excluded]
        reused=[pair for pair in ordered if pair[1] in excluded] if role and role["allow_reuse"] else []
        if self.reliable and role and role["role"]=="fact_reviewer" and reused:
            # This existing endpoint returned a substantive independent fact
            # critique in the same-source audit. It remains excluded from
            # authorship; try it only before reusing a writer/editor model.
            backup=("groq","openai/gpt-oss-20b")
            if backup[1] not in excluded and backup not in independent:
                independent.append(backup)
        local=("local","local-qwen")
        candidates=independent+reused
        # A network error from an unresponsive sibling endpoint should not
        # suppress a model that already answered successfully in this video.
        successful_models={event["model"] for event in self.events if event["status"]=="accepted_json"}
        # After trying all healthy cloud options, prefer one explicitly timed
        # short rate-limit reset to an expensive cold CPU fallback or redraft.
        # The same request, role exclusions, and schema remain in force.
        # Preserve a provider's explicit short reset across consecutive
        # writer/reviewer requests, rather than silently skipping the only
        # reachable model just because a previous request hit its limit.
        rate_limited=[pair for pair in candidates if pair[1] in self.explicit_rate_limits
                      and self.cooldown.get(pair[1],0)>self.clock()]
        if self.reliable:
            candidates.append(("rate_retry",""))
        # Combined editorial/fact review now does the same factual task
        # previously assigned to the separate fact reviewer. Existing small
        # independent reviewer is a last cloud option, never a writer.
        if self.reliable and role and role["role"]=="creative_reviewer" and role["allow_reuse"]:
            backup=("groq","openai/gpt-oss-20b")
            if backup[1] not in excluded and backup not in candidates:
                candidates.append(backup)
        if self.local and (local[1] not in excluded or (role and role["allow_reuse"])):
            candidates.append(local)
        production_text=self.reliable and role and role["role"] in {"writer","creative_reviewer","fact_reviewer"}
        deadline=self.clock()+(80 if production_text else 110) if self.reliable else None
        # Short structured tasks need far fewer completion tokens than long
        # documentaries. Lower reservation also reduces free-tier TPM pressure.
        if self.reliable and role and role["role"] in {"writer","creative_reviewer","fact_reviewer","source_reviewer","research_planner"}:
            max_tokens=min(max_tokens,512 if role["role"]=="research_planner" else 1600)
        properties=(schema or {}).get("properties",{})
        if production_text and properties and (set(properties) in ({"narration"},{"hook"},{"supported","theme_match","passage_id","reason"},{"hook_supported","scores","revision"})):
            max_tokens=min(max_tokens,320 if "scores" not in properties else 512)
        for provider,model in candidates:
            remaining=deadline-self.clock() if deadline is not None else None
            if remaining is not None and remaining<=1 and not (production_text and provider=="local"):
                continue
            if provider=="rate_retry":
                eligible=[pair for pair in rate_limited
                          if pair[0] not in self.blocked and pair[1] not in self.blocked
                          and self.keys[pair[0]]
                          and (pair[1] in successful_models or self.cooldown.get(pair[0],0)<=self.clock())]
                if not eligible:
                    continue
                provider,model=min(eligible,key=lambda pair:self.cooldown.get(pair[1],0))
                wait=max(0,self.cooldown.get(model,0)-self.clock())
                if wait>25 or remaining-wait<8:
                    continue
                if wait:
                    time.sleep(wait)
                remaining=deadline-self.clock()
                if remaining<=1:
                    break
            if provider=="local":
                if model in self.blocked or self.cooldown.get(model,0)>self.clock():
                    continue
                try:
                    from local_llm import complete_adaptive
                    kwargs={"prefer":"quality"}
                    if self.reliable:
                        # Actual 4B inference with source excerpts timed out
                        # after the cloud chain consumed its shared deadline.
                        # Give this single fallback its own bounded budget;
                        # footage continues in parallel. No second CPU model.
                        kwargs.update(prefer="fast",budget_seconds=240 if production_text else min(75,remaining),max_tiers=1)
                    local_tokens=max_tokens
                    if production_text:
                        # Compact narration and all-block review need short
                        # answers, not the cloud model's 1600-token reserve.
                        local_tokens=min(max_tokens,{"writer":500,"creative_reviewer":850,"fact_reviewer":650}[role["role"]])
                    text=complete_adaptive(messages,schema=schema,max_tokens=local_tokens,
                                           temperature=temperature,**kwargs)
                    validate_json(text,schema)
                    if role and model in excluded:
                        role["reused"].append(model)
                    self._event(model,"accepted_json")
                    return text
                except (RuntimeError,ValueError,TypeError,ModelError):
                    self._event(model,"local_unavailable_or_invalid")
                    if self.reliable:
                        self.blocked.add(model)
                    else:
                        self.cooldown[model]=self.clock()+90
                    continue
            if not self.keys[provider] or provider in self.blocked or model in self.blocked:
                continue
            if self.cooldown.get(model,0)>self.clock() or (
                    model not in successful_models and self.cooldown.get(provider,0)>self.clock()):
                continue
            try:
                text=self.request(provider,model,messages=messages,schema=schema,
                                  max_tokens=max_tokens,temperature=temperature,remaining=remaining)
                if role and model in excluded:
                    role["reused"].append(model)
                    print("[TEXT REVIEW] previous model reused after independent alternatives unavailable",model,flush=True)
                self.explicit_rate_limits.discard(model)
                self._event(model,"accepted_json")
                return text
            except ModelError as exc:
                self.explicit_rate_limits.discard(model)
                status=exc.status_code
                self._event(model,"network_unavailable" if exc.detail=="network" else
                            "output_"+exc.detail if exc.detail in ("truncated","incomplete") else
                            "http_400_"+exc.detail if status==400 and exc.detail else "http_or_json_"+str(status))
                if status==401:
                    self.blocked.add(provider)
                elif status in (403,404,402,410) or (status==429 and exc.detail=="daily"):
                    self.blocked.add(model)
                elif status==429:
                    self.cooldown[model]=self.clock()+(exc.retry_after or 65)
                    if exc.detail=="shared_quota":
                        for sibling_provider,sibling_model in self.models:
                            if sibling_provider==provider:
                                self.cooldown[sibling_model]=self.cooldown[model]
                    if self.reliable and exc.retry_after is not None:
                        self.explicit_rate_limits.add(model)
                        if (provider,model) not in rate_limited:
                            rate_limited.append((provider,model))
                elif status==422:
                    self.cooldown[model]=self.clock()+20
                elif status>=500:
                    self.cooldown[model]=self.clock()+30
                    if self.reliable and exc.detail=="network":
                        # Avoid trying multiple endpoints behind a timed-out
                        # provider in the same completion.
                        self.cooldown[provider]=self.clock()+30
                # Invalid/truncated JSON or unsupported schema falls through
                # without weakening the schema. No retry of paid-only variants.
        raise RuntimeError("All configured text models unavailable")

    def create(self,**kwargs):
        fmt=kwargs.get("response_format") or {}
        schema=(fmt.get("json_schema") or {}).get("schema")
        text=self.complete(kwargs["messages"],schema=schema,max_tokens=kwargs.get("max_tokens",4000),
                           temperature=kwargs.get("temperature",.2))
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop",
                                message=SimpleNamespace(content=text))])

def client(env=None,post=None):
    return SimpleNamespace(chat=SimpleNamespace(completions=Router(env,post)))

def install_short_provider(upstream):
    if not enabled() or "purffle-router" in upstream.PRESETS:
        return
    original=upstream.build_provider
    primary=model_order(os.environ)[0][1]
    upstream.PRESETS["purffle-router"]=upstream.Preset("purffle-router","Ordered text models",
        "http://127.0.0.1",(),primary,local=True,schema_mode=True)
    class Provider(upstream.Provider):
        name="purffle-router"
        model=primary
        def __init__(self):
            self.router=Router()
        def complete(self,system,user,*,schema=None,temperature=.2,max_tokens=4000):
            try:
                return self.router.complete([{"role":"system","content":system},
                    {"role":"user","content":user}],schema=schema,
                    temperature=temperature,max_tokens=max_tokens)
            except RuntimeError as exc:
                # The shared router already exhausted all compatible choices.
                # Do not let upstream replay the entire chain immediately.
                raise upstream.PermanentError(str(exc)) from None
    def build(name,settings,model=""):
        return Provider() if name=="purffle-router" else original(name,settings,model)
    upstream.build_provider=build
