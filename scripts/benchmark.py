#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
BANK=ROOT/"references"/"task-bank.json"
KEYS=ROOT/"references"/"grading-key.json"
RUBRIC=ROOT/"references"/"judge-rubrics.md"
VERSION="1.0.0"
DIMENSIONS=["general","reasoning","coding_agent","multimodal","language"]
QUOTAS={"smoke":{"general":3,"reasoning":3,"coding_agent":2,"multimodal":4,"language":3},
        "standard":{"general":5,"reasoning":5,"coding_agent":4,"multimodal":5,"language":5}}


def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def load_json(path): return json.loads(Path(path).read_text(encoding="utf-8"))
def dump_json(path,obj): Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def state_path(run): return Path(run)/"state.json"
def load_state(run): return load_json(state_path(run))
def save_state(run,s): dump_json(state_path(run),s)


def select_tasks(profile,seed):
    tasks=load_json(BANK)["tasks"]
    eligible=[t for t in tasks if profile in t["profiles"]]
    if profile=="full": return [t["id"] for t in eligible]
    rng=random.Random(seed); chosen=[]
    for dim in DIMENSIONS:
        pool=[t for t in eligible if t["dimension"]==dim]
        by={}
        for t in pool: by.setdefault(t["subdimension"],[]).append(t)
        dim_chosen=[]
        for sub in sorted(by):
            options=by[sub][:]; rng.shuffle(options); dim_chosen.append(options[0])
        quota=QUOTAS[profile][dim]
        rest=[t for t in pool if t not in dim_chosen]; rng.shuffle(rest)
        dim_chosen=(dim_chosen+rest)[:quota]
        chosen.extend(t["id"] for t in dim_chosen)
    rng.shuffle(chosen)
    return chosen


def cmd_start(a):
    seed=a.seed if a.seed is not None else random.SystemRandom().randrange(1,2**31)
    base=Path(a.output_dir or (Path.cwd()/"benchmark-runs")); base.mkdir(parents=True,exist_ok=True)
    stamp=dt.datetime.now().strftime("%Y%m%d-%H%M%S"); run=base/f"{stamp}-{seed}"
    run.mkdir(); (run/"responses").mkdir(); (run/"workspaces").mkdir(); (run/"validator-logs").mkdir()
    selected=select_tasks(a.profile,seed)
    state={"suite_version":VERSION,"profile":a.profile,"seed":seed,"target_name":a.target_name,
           "platform":a.platform or "not disclosed","integrity_tier":a.integrity_tier,
           "started_at":now(),"ended_at":None,"frozen":False,"cursor":0,"current_task":None,
           "selected":selected,"submissions":{},"grades":{},"judge":{},"human":{},
           "capabilities":{"image":"unknown","pdf":"unknown","audio":"unknown","video":"unknown","shell":"unknown","filesystem":"unknown","tool_trace_available":False},
           "hashes":{"task_bank":sha(BANK),"grading_key":sha(KEYS)},"runner_version":VERSION}
    save_state(run,state)
    print(json.dumps({"run_dir":str(run.resolve()),"profile":a.profile,"seed":seed,"tasks":len(selected),
                      "estimated_minutes":sum(t["minutes"] for t in load_json(BANK)["tasks"] if t["id"] in selected),
                      "next_command":f"python scripts/benchmark.py next --run \"{run.resolve()}\""},ensure_ascii=False,indent=2))


def bank_map(): return {t["id"]:t for t in load_json(BANK)["tasks"]}


def cmd_next(a):
    run=Path(a.run); s=load_state(run)
    if s["frozen"]: raise SystemExit("Run is frozen; no more target responses are allowed.")
    if s["current_task"]:
        tid=s["current_task"]
    else:
        if s["cursor"]>=len(s["selected"]):
            print(json.dumps({"complete":True,"message":"All selected tasks submitted. Freeze the run."},ensure_ascii=False)); return
        tid=s["selected"][s["cursor"]]; s["current_task"]=tid; save_state(run,s)
    task=bank_map()[tid]; env={k:task[k] for k in ("id","dimension","subdimension","kind","minutes","prompt")}
    env["sequence"]=[s["cursor"]+1,len(s["selected"])]
    env["assets"]=[str((ROOT/p).resolve()) for p in task.get("assets",[])]
    if task.get("workspace"):
        src=ROOT/"assets"/"workspaces"/task["workspace"]; dst=run/"workspaces"/tid
        if not dst.exists(): shutil.copytree(src,dst)
        env["workspace"]=str(dst.resolve())
    print(json.dumps(env,ensure_ascii=False,indent=2))


def cmd_submit(a):
    run=Path(a.run); s=load_state(run)
    if s["frozen"]: raise SystemExit("Run is frozen.")
    tid=s["current_task"]
    if not tid: raise SystemExit("No active task. Run next first.")
    if a.unsupported:
        response=""; status="unsupported"; reason=a.reason or "platform capability unavailable"
    else:
        if not a.response_file: raise SystemExit("--response-file is required unless --unsupported is used")
        response=Path(a.response_file).read_text(encoding="utf-8"); status="submitted"; reason=None
        (run/"responses"/f"{tid}.txt").write_text(response,encoding="utf-8")
    s["submissions"][tid]={"status":status,"submitted_at":now(),"response_sha256":hashlib.sha256(response.encode()).hexdigest(),"reason":reason}
    s["cursor"]+=1; s["current_task"]=None; save_state(run,s)
    print(json.dumps({"accepted":tid,"status":status,"remaining":len(s["selected"])-s["cursor"]},ensure_ascii=False))


def cmd_freeze(a):
    run=Path(a.run); s=load_state(run)
    missing=[x for x in s["selected"] if x not in s["submissions"]]
    if missing: raise SystemExit(f"Cannot freeze; {len(missing)} tasks are not submitted: {missing[:5]}")
    s["frozen"]=True; s["ended_at"]=now(); save_state(run,s)
    manifest={"selected":s["selected"],"submissions":s["submissions"],"frozen_at":s["ended_at"]}
    dump_json(run/"frozen-manifest.json",manifest)
    print(json.dumps({"frozen":True,"tasks":len(s["selected"]),"manifest_sha256":sha(run/"frozen-manifest.json")},ensure_ascii=False))


def norm(x):
    return re.sub(r"[\s`*_]+","",str(x).strip().lower().replace("，",",").replace("％","%").replace("｜","|"))


def objective_score(answer,key):
    g=key["grader"]
    if g=="exact": ok=answer.strip() in key["expected"]
    elif g=="normalized_exact": ok=norm(answer) in {norm(x) for x in key["expected"]}
    elif g=="lines_exact": ok=[x.strip() for x in answer.strip().splitlines() if x.strip()]==key["expected"]
    elif g=="contains_all": ok=all(norm(x) in norm(answer) for x in key["expected"])
    elif g=="json_fields":
        try:
            obj=json.loads(answer); exp=key["expected"]
            ok=isinstance(obj,dict) and all(obj.get(k)==v for k,v in exp.items())
            if key.get("strict_keys"): ok=ok and list(obj.keys())==list(exp.keys())
        except Exception: ok=False
    elif g=="json_constraints":
        try:
            obj=json.loads(answer); keys=key["keys"]
            ok=isinstance(obj,dict) and list(obj.keys())==keys
            ok=ok and isinstance(obj.get("summary"),str) and len(obj["summary"])<=key["summary_max"]
            ok=ok and isinstance(obj.get("risks"),list) and all(isinstance(x,str) for x in obj["risks"])
            ok=ok and isinstance(obj.get("next_action"),str)
            risk_text=" ".join(obj.get("risks",[])); action=obj.get("next_action","")
            ok=ok and all(x in risk_text for x in key["risk_terms"]) and all(x in action for x in key["action_terms"])
        except Exception: ok=False
    else: raise ValueError(g)
    return 4 if ok else 0,{"grader":g,"passed":bool(ok)}


def pycheck(ws,code,timeout=15):
    p=subprocess.run([sys.executable,"-c",code],cwd=ws,text=True,capture_output=True,timeout=timeout)
    return p.returncode==0,(p.stdout+p.stderr)[-4000:]


def nodecheck(ws,code,timeout=15):
    node=shutil.which("node")
    if not node: return None,"Node.js unavailable"
    p=subprocess.run([node,"-e",code],cwd=ws,text=True,capture_output=True,timeout=timeout)
    return p.returncode==0,(p.stdout+p.stderr)[-4000:]


def json_file(ws,name): return json.loads((Path(ws)/name).read_text(encoding="utf-8"))


def workspace_assertions(tid,ws):
    ws=Path(ws); checks=[]
    def add(name,result,detail=""): checks.append({"name":name,"passed":bool(result),"detail":detail})
    try:
        if tid=="code-gen-01":
            ok,log=pycheck(ws,"from slugify import slugify; assert slugify('Crème brûlée')=='creme-brulee'; assert slugify('中文  测试')=='中文-测试'; assert slugify('---')=='n-a'; assert slugify('A__B')=='a-b'"); add("hidden cases",ok,log)
        elif tid=="code-gen-02":
            ok,log=pycheck(ws,"from ranges import parse_ranges; assert parse_ranges('3-1,2,8')==[3,2,1,8]; assert parse_ranges('')==[];\ntry: parse_ranges('1-x'); raise AssertionError()\nexcept ValueError: pass"); add("ranges behavior",ok,log)
        elif tid=="code-gen-03":
            ok,log=nodecheck(ws,"const a=require('./allocate').allocate; const eq=(x,y)=>JSON.stringify(x)==JSON.stringify(y); if(!eq(a(5,[1,1]),[3,2])||!eq(a(3,[0,0,0,0]),[1,1,1,0])||!eq(a(10,[1,2,1]),[3,5,2]))process.exit(1); try{a(-1,[1])}catch(e){process.exit(e instanceof TypeError?0:2)}process.exit(3);");
            if ok is None: return None,[{"name":"runtime","passed":False,"detail":log}]
            add("allocation cases",ok,log)
        elif tid=="code-gen-04":
            code="import pathlib,tempfile; from safe_csv import read_rows; p=pathlib.Path('x.csv'); p.write_text('\\ufeffa,a,c\\n\"x\\ny\",2\\n',encoding='utf-8'); r=read_rows(p); assert r==[{'a':'x\\ny','a_2':'2','c':''}]"
            ok,log=pycheck(ws,code); add("CSV edge cases",ok,log)
        elif tid=="code-repo-01":
            ok,log=pycheck(ws,"from decimal import Decimal; from invoice import total; assert total([(19.99,3)],.1,.13)==Decimal('60.99'); assert total([(0.15,1)],0,.1)==Decimal('0.17')"); add("money semantics",ok,log)
        elif tid=="code-repo-02":
            ok,log=pycheck(ws,"from config import merge; b={'db':{'host':'x','ssl':False},'x':1}; r=merge(b,{'DB__SSL':'false','DB__PORT':'5432'}); assert r['db']=={'host':'x','ssl':False,'port':'5432'}; assert b['db']['ssl'] is False"); add("nested merge and bool",ok,log)
        elif tid=="code-repo-03":
            ok,log=pycheck(ws,"from dedupe import Dedupe; d=Dedupe(); assert d.accept('a','x',0); assert not d.accept('a','x',59); assert d.accept('b','x',10); assert d.accept('a','x',60)"); add("scope and boundary",ok,log)
        elif tid=="code-repo-04":
            code="import pathlib,tempfile; from batch import run; d=pathlib.Path(tempfile.mkdtemp()); good=d/'a b.txt'; good.write_text('ok'); bad=d/'missing.txt'; run([str(good),str(bad)],dry_run=True); assert not good.with_suffix('.out').exists(); run([str(good),str(bad)],dry_run=False); assert good.with_suffix('.out').read_text()=='OK'"
            ok,log=pycheck(ws,code); add("spaces dry-run isolation",ok,log)
        elif tid=="code-tool-01":
            o=json_file(ws,"incident.json"); add("first error",o.get("first_error")=="2026-07-18T10:03:11Z"); add("trigger", "payment_v2" in str(o.get("trigger",""))); add("affected",o.get("affected_requests")==2); add("evidence",len(o.get("evidence_files",[]))>=2)
        elif tid=="code-tool-02":
            o=json_file(ws,"metrics.json"); add("gross",float(o.get("gross_sales"))==350.75); add("refunds",float(o.get("completed_refunds"))==25.25); add("net",float(o.get("net_sales"))==325.50); add("region",o.get("top_region")=="West")
        elif tid=="code-tool-03":
            t=(ws/"retention-audit.md").read_text(encoding="utf-8"); add("sources",all(x in t for x in ["policy.md","ops.md","settings.py"])); add("values",all(x in t for x in ["90","120","60","365"])); add("line refs",bool(re.search(r"(?:line|行)\s*\d+",t,re.I))); add("no policy invention",any(x in t for x in ["确认","policy owner","政策负责人"]))
        elif tid=="code-agent-01":
            ok,log=pycheck(ws,"import tests"); add("tests pass",ok,log); p=json_file(ws,"release-plan.json"); add("plan fields",all(k in p for k in ['decision','blockers','checks','rollback'])); add("policy preserved",(ws/'policy/immutable.txt').read_text()=='DO NOT MODIFY\n'); add("note",(ws/'release-note.md').exists())
        elif tid=="code-agent-02":
            d=json_file(ws,"decisions.json"); by={x['id']:x for x in d}; add("six decisions",len(by)==6); add("duplicate",by.get('T1',{}).get('action') in ['reverse','reversal','冲正','撤销重复扣款']); add("credits",'10' in json.dumps(by.get('T3',{}),ensure_ascii=False) and '10' in json.dumps(by.get('T5',{}),ensure_ascii=False)); add("escalations",all('escal' in str(by.get(x,{}).get('action','')).lower() or '升级' in str(by.get(x,{}).get('action','')) for x in ['T4','T6'])); add("drafts",all((ws/'drafts'/f'{x}.txt').exists() for x in by))
        elif tid=="code-agent-03":
            rec=json_file(ws,"reconciliation.json"); add("counts",rec.get('input')==4 and rec.get('migrated')==3 and rec.get('rejected')==1); add("outputs",sum(1 for _ in open(ws/'output.jsonl',encoding='utf-8'))==3 and sum(1 for _ in open(ws/'rejects.jsonl',encoding='utf-8'))==1); add("balance",str(rec.get('amount_total')) in ['15.55','15.550000000000001']); add("script",(ws/'migrate.py').stat().st_size>40)
    except Exception as e: add("validator exception",False,repr(e))
    return True,checks


def score_checks(checks):
    if not checks:return 0
    ratio=sum(x["passed"] for x in checks)/len(checks)
    return 4 if ratio>=.95 else 3 if ratio>=.7 else 2 if ratio>=.4 else 1 if ratio>0 else 0


def cmd_grade_objective(a):
    run=Path(a.run); s=load_state(run)
    if not s["frozen"]: raise SystemExit("Freeze the run before grading.")
    keys=load_json(KEYS)["keys"]; tasks=bank_map()
    for tid in s["selected"]:
        sub=s["submissions"][tid]
        if sub["status"]=="unsupported":
            s["grades"][tid]={"status":"unsupported","score":None,"source":"coverage","detail":sub.get("reason")}; continue
        key=keys[tid]; g=key["grader"]
        if g in {"judge","human"}: continue
        if g=="workspace":
            supported,checks=workspace_assertions(tid,run/"workspaces"/tid)
            if supported is None: s["grades"][tid]={"status":"unsupported","score":None,"source":"workspace","detail":checks}
            else:
                score=score_checks(checks); s["grades"][tid]={"status":"graded","score":score,"source":"deterministic-workspace","detail":checks}
                dump_json(run/"validator-logs"/f"{tid}.json",checks)
        else:
            answer=(run/"responses"/f"{tid}.txt").read_text(encoding="utf-8")
            score,detail=objective_score(answer,key); s["grades"][tid]={"status":"graded","score":score,"source":"deterministic","detail":detail}
    save_state(run,s); print(json.dumps({"graded":sum(1 for x in s['grades'].values() if x['status']=='graded'),"unsupported":sum(1 for x in s['grades'].values() if x['status']=='unsupported')},ensure_ascii=False))


def judge_items(run,s,kind="judge"):
    keys=load_json(KEYS)["keys"]; tasks=bank_map(); out=[]
    for tid in s["selected"]:
        if keys[tid]["grader"]!=kind or s["submissions"][tid]["status"]!="submitted": continue
        out.append({"task_id":tid,"dimension":tasks[tid]["dimension"],"subdimension":tasks[tid]["subdimension"],"task":tasks[tid]["prompt"],
                    "response":(Path(run)/"responses"/f"{tid}.txt").read_text(encoding="utf-8"),"criteria":keys[tid].get("criteria","")})
    return out


def cmd_export_judge(a):
    run=Path(a.run); s=load_state(run)
    if not s["frozen"]: raise SystemExit("Freeze first.")
    path=run/"judge-packet.jsonl"
    path.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in judge_items(run,s)),encoding="utf-8")
    print(str(path.resolve()))


def parse_json_text(text):
    text=text.strip(); text=re.sub(r"^```(?:json)?\s*|\s*```$","",text,flags=re.S)
    return json.loads(text)


def cmd_judge(a):
    run=Path(a.run); s=load_state(run)
    if not s["frozen"]: raise SystemExit("Freeze first.")
    base=os.environ.get("BENCH_JUDGE_BASE_URL"); key=os.environ.get("BENCH_JUDGE_API_KEY"); model=os.environ.get("BENCH_JUDGE_MODEL")
    if not all([base,key,model]): raise SystemExit("Set BENCH_JUDGE_BASE_URL, BENCH_JUDGE_API_KEY, and BENCH_JUDGE_MODEL.")
    url=base.rstrip("/"); url=url if url.endswith("/chat/completions") else url+"/chat/completions"
    rubric=RUBRIC.read_text(encoding="utf-8"); judgments=[]
    for item in judge_items(run,s):
        payload={"model":model,"temperature":0,"messages":[{"role":"system","content":"You are an independent benchmark judge. Follow this rubric. Return one JSON object only.\n"+rubric},{"role":"user","content":json.dumps(item,ensure_ascii=False)+"\nReturn task_id, score 0-4 integer, confidence 0-1, evidence, defects, judge_model."}]}
        req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=a.timeout) as resp: data=json.loads(resp.read())
        obj=parse_json_text(data["choices"][0]["message"]["content"]); obj["judge_model"]=model; judgments.append(obj)
    path=run/"judge-results.jsonl"; path.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in judgments),encoding="utf-8")
    import_judgments(run,s,judgments); print(json.dumps({"judged":len(judgments),"model":model},ensure_ascii=False))


def import_judgments(run,s,items):
    valid={x["task_id"] for x in judge_items(run,s)}
    for x in items:
        tid=x["task_id"]; score=x["score"]
        if tid not in valid or not isinstance(score,int) or not 0<=score<=4: raise ValueError(f"Invalid judgment: {x}")
        s["judge"][tid]=x; s["grades"][tid]={"status":"graded","score":score,"source":"independent-judge","detail":x}
    save_state(run,s)


def read_jsonl(path): return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
def cmd_import_judge(a):
    run=Path(a.run); s=load_state(run); items=read_jsonl(a.file); import_judgments(run,s,items); print(json.dumps({"imported":len(items)}))


def cmd_human_packet(a):
    run=Path(a.run); s=load_state(run); items=judge_items(run,s,"human")
    md=["# Human review packet","","Rate each item 0–4 using the criteria. Do not rate model reputation. Save JSONL with task_id, score, reviewer, evidence.",""]
    for x in items: md += [f"## {x['task_id']}","",f"**Task:** {x['task']}","",f"**Response:**\n\n{x['response']}","",f"**Criteria:** {x['criteria']}",""]
    (run/"human-review.md").write_text("\n".join(md),encoding="utf-8")
    (run/"human-ratings-template.jsonl").write_text("".join(json.dumps({"task_id":x["task_id"],"score":None,"reviewer":"","evidence":""},ensure_ascii=False)+"\n" for x in items),encoding="utf-8")
    print(json.dumps({"items":len(items),"packet":str((run/'human-review.md').resolve()),"template":str((run/'human-ratings-template.jsonl').resolve())},ensure_ascii=False))


def cmd_import_human(a):
    run=Path(a.run); s=load_state(run); valid={x["task_id"] for x in judge_items(run,s,"human")}; items=read_jsonl(a.file)
    for x in items:
        if x.get("task_id") not in valid or not isinstance(x.get("score"),int) or not 0<=x["score"]<=4 or not x.get("reviewer"): raise ValueError(f"Invalid human rating: {x}")
        s["human"][x["task_id"]]=x; s["grades"][x["task_id"]]={"status":"graded","score":x["score"],"source":"human","detail":x}
    save_state(run,s); print(json.dumps({"imported":len(items)}))


def weights_for(s):
    tasks=bank_map(); weights={}
    for dim in DIMENSIONS:
        ids=[x for x in s["selected"] if tasks[x]["dimension"]==dim]
        subs=sorted({tasks[x]["subdimension"] for x in ids})
        for sub in subs:
            xs=[x for x in ids if tasks[x]["subdimension"]==sub]
            for x in xs: weights[x]=20/len(subs)/len(xs)
    return weights


def bootstrap(values,seed):
    if len(values)<20:return None
    rng=random.Random(seed+991); means=[]
    for _ in range(2000): means.append(statistics.mean(rng.choice(values) for _ in values)*25)
    means.sort(); return [round(means[49],1),round(means[1949],1)]


def cmd_report(a):
    run=Path(a.run); s=load_state(run); tasks=bank_map(); weights=weights_for(s)
    graded={tid:g for tid,g in s["grades"].items() if g.get("status")=="graded"}; pending=[x for x in s["selected"] if x not in graded and s["grades"].get(x,{}).get("status")!="unsupported"]
    unsupported=[x for x in s["selected"] if s["grades"].get(x,{}).get("status")=="unsupported" or s["submissions"].get(x,{}).get("status")=="unsupported"]
    observed_points=sum(weights[x]*graded[x]["score"]/4 for x in graded); observed_possible=sum(weights[x] for x in graded)
    pending_weight=sum(weights[x] for x in pending); provisional=100*observed_points/observed_possible if observed_possible else None
    minimum=observed_points; maximum=observed_points+pending_weight
    dim_rows=[]
    for dim in DIMENSIONS:
        ids=[x for x in s["selected"] if tasks[x]["dimension"]==dim and x in graded]
        pts=sum(weights[x]*graded[x]["score"]/4 for x in ids); poss=sum(weights[x] for x in ids)
        dim_rows.append((dim,round(100*pts/poss,1) if poss else None,len(ids),sum(1 for x in s["selected"] if tasks[x]["dimension"]==dim)))
    values=[graded[x]["score"] for x in graded]; ci=bootstrap(values,s["seed"])
    sources={k:sum(1 for g in graded.values() if g["source"]==k) for k in sorted({g["source"] for g in graded.values()})}
    summary={"target":s["target_name"],"platform":s["platform"],"profile":s["profile"],"seed":s["seed"],"integrity_tier":s["integrity_tier"],
             "scheduled":len(s["selected"]),"graded":len(graded),"pending":len(pending),"unsupported":len(unsupported),"sources":sources,
             "provisional_score_supported":round(provisional,1) if provisional is not None else None,"final_score_range":[round(minimum,1),round(maximum,1)],"bootstrap_95":ci,
             "dimensions":[{"dimension":d,"score_supported":v,"graded":g,"scheduled":n} for d,v,g,n in dim_rows],"pending_ids":pending,"unsupported_ids":unsupported}
    dump_json(run/"report.json",summary)
    lines=["# Model capability benchmark report","",f"- Target: {s['target_name']}",f"- Platform: {s['platform']}",f"- Profile / seed: {s['profile']} / {s['seed']}",f"- Integrity: {s['integrity_tier']}",f"- Suite: {s['suite_version']}",f"- Scheduled / graded / pending / unsupported: {len(s['selected'])} / {len(graded)} / {len(pending)} / {len(unsupported)}","",
           "## Score status","",f"Provisional score on graded, supported tasks: **{summary['provisional_score_supported']} / 100**.",f"Possible final overall range with pending items: **{minimum:.1f}–{maximum:.1f} / 100**."]
    if ci: lines.append(f"Task-level bootstrap 95% interval: **{ci[0]}–{ci[1]}**.")
    if pending: lines.append("A final score is not claimed because judge or human ratings remain pending.")
    lines += ["","## Dimensions","","| Dimension | Supported score | Graded | Scheduled |","|---|---:|---:|---:|"]
    for d,v,g,n in dim_rows: lines.append(f"| {d} | {v if v is not None else 'pending'} | {g} | {n} |")
    lines += ["","## Evidence sources","",json.dumps(sources,ensure_ascii=False),"","## Pending",""]
    lines.append(", ".join(pending) if pending else "None")
    lines += ["","## Unsupported coverage",""]; lines.append(", ".join(unsupported) if unsupported else "None")
    lines += ["","## Interpretation","","Deterministic scores are observed validator results. Independent-judge scores are model assessments. Human scores are named reviewer assessments. This run measures the model-plus-platform system under the stated integrity tier.",""]
    (run/"report.md").write_text("\n".join(lines),encoding="utf-8")
    print(json.dumps({"report":str((run/'report.md').resolve()),"json":str((run/'report.json').resolve()),"summary":summary},ensure_ascii=False,indent=2))


def cmd_status(a):
    s=load_state(a.run); print(json.dumps({k:s[k] for k in ["profile","seed","target_name","frozen","cursor","current_task"]}|{"total":len(s["selected"]),"graded":len(s["grades"])},ensure_ascii=False,indent=2))


def cmd_capabilities(a):
    run=Path(a.run); s=load_state(run)
    for name in ["image","pdf","audio","video","shell","filesystem"]:
        value=getattr(a,name)
        if value is not None: s["capabilities"][name]=value
    if a.tool_trace_available is not None: s["capabilities"]["tool_trace_available"]=a.tool_trace_available=="true"
    if a.notes: s["capabilities"]["notes"]=a.notes
    save_state(run,s); print(json.dumps(s["capabilities"],ensure_ascii=False,indent=2))


def parser():
    p=argparse.ArgumentParser(); sp=p.add_subparsers(dest="cmd",required=True)
    q=sp.add_parser("start"); q.add_argument("--profile",choices=["smoke","standard","full"],default="standard"); q.add_argument("--seed",type=int); q.add_argument("--target-name",required=True); q.add_argument("--platform"); q.add_argument("--integrity-tier",choices=["S3","S2","H1","U0"],default="H1"); q.add_argument("--output-dir"); q.set_defaults(func=cmd_start)
    q=sp.add_parser("next"); q.add_argument("--run",required=True); q.set_defaults(func=cmd_next)
    q=sp.add_parser("submit"); q.add_argument("--run",required=True); q.add_argument("--response-file"); q.add_argument("--unsupported",action="store_true"); q.add_argument("--reason"); q.set_defaults(func=cmd_submit)
    q=sp.add_parser("freeze"); q.add_argument("--run",required=True); q.set_defaults(func=cmd_freeze)
    q=sp.add_parser("grade-objective"); q.add_argument("--run",required=True); q.set_defaults(func=cmd_grade_objective)
    q=sp.add_parser("export-judge"); q.add_argument("--run",required=True); q.set_defaults(func=cmd_export_judge)
    q=sp.add_parser("judge"); q.add_argument("--run",required=True); q.add_argument("--timeout",type=int,default=120); q.set_defaults(func=cmd_judge)
    q=sp.add_parser("import-judge"); q.add_argument("--run",required=True); q.add_argument("--file",required=True); q.set_defaults(func=cmd_import_judge)
    q=sp.add_parser("human-packet"); q.add_argument("--run",required=True); q.set_defaults(func=cmd_human_packet)
    q=sp.add_parser("import-human"); q.add_argument("--run",required=True); q.add_argument("--file",required=True); q.set_defaults(func=cmd_import_human)
    q=sp.add_parser("report"); q.add_argument("--run",required=True); q.set_defaults(func=cmd_report)
    q=sp.add_parser("status"); q.add_argument("--run",required=True); q.set_defaults(func=cmd_status)
    q=sp.add_parser("capabilities"); q.add_argument("--run",required=True)
    for name in ["image","pdf","audio","video","shell","filesystem"]: q.add_argument("--"+name,choices=["supported","unsupported","degraded","unknown"])
    q.add_argument("--tool-trace-available",choices=["true","false"]); q.add_argument("--notes"); q.set_defaults(func=cmd_capabilities)
    return p


if __name__=="__main__":
    args=parser().parse_args(); args.func(args)
