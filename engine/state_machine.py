#!/usr/bin/env python3
"""L0->L5 state machine with interrupt sign-off points.
Runs in GitHub Actions (external) in production; locally testable.
No LangGraph dependency for the core logic; langgraph wrapper optional.
"""
import json, sys, hashlib

STAGES = ["L0_选题","L1_定盘","L2_设定","L3_卷纲","L4_细纲","L5_批次"]
SIGNOFF = {"L1_定盘","L4_细纲","L5_批次"}  # interrupt() points, Zhang approves

class GateState:
    def __init__(self, piece):
        self.piece=piece; self.idx=0; self.history=[]
    @property
    def stage(self): return STAGES[self.idx] if self.idx<len(STAGES) else "DONE"
    def submit(self, artifact_sha256, reviewer_uuid, generator_uuid):
        if self.stage=="DONE": return {"ok":False,"reason":"already done"}
        if reviewer_uuid==generator_uuid: return {"ok":False,"reason":"reviewer==generator"}
        if len(artifact_sha256)!=64: return {"ok":False,"reason":"bad sha256"}
        entry={"stage":self.stage,"sha":artifact_sha256,"reviewer":reviewer_uuid}
        if self.stage in SIGNOFF:
            entry["interrupt"]="await_zhang_signoff"
            self.history.append(entry)
            return {"ok":True,"interrupt":True,"stage":self.stage}
        self.history.append(entry); self.idx+=1
        return {"ok":True,"interrupt":False,"next":self.stage}
    def resume(self, approved: bool):
        if not self.history or self.history[-1].get("interrupt")!="await_zhang_signoff":
            return {"ok":False,"reason":"no pending interrupt"}
        if not approved:
            self.history[-1]["interrupt"]="rejected"; return {"ok":True,"rejected":True}
        self.history[-1]["interrupt"]="approved"; self.idx+=1
        return {"ok":True,"next":self.stage}

def selftest():
    s=GateState("测试篇"); h="a"*64; u1="11111111-1111-1111-1111-111111111111"; u2="22222222-2222-2222-2222-222222222222"
    assert s.submit(h,u1,u1)["ok"]==False
    assert s.submit(h,u2,u1)["next"]=="L1_定盘"
    r=s.submit(h,u2,u1); assert r["interrupt"]==True
    assert s.resume(True)["next"]=="L2_设定"
    print("state_machine selftest PASS 4/4")

if __name__=="__main__":
    if "--selftest" in sys.argv: selftest()
    else: print(json.dumps({"stages":STAGES,"signoff":sorted(SIGNOFF)},ensure_ascii=False))
