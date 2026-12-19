"""Cloud-only personal assistant: validated facts in, DeepSeek reply out."""
from __future__ import annotations
from collections import OrderedDict
from dataclasses import dataclass, field
from hashlib import sha256
import re

from accounts import Changed, hashed, plain
from deepseek_one import DeepSeek11
import enterprise
from intent_model import MODEL
from pilot_model import check_question, inference
from pilot_skills import answer, preview_task
from visitor_knowledge import blocked_topic, compact

@dataclass
class Session:
    turns: list = field(default_factory=list)
    history: list = field(default_factory=list)
    busy: bool = False
    corpus: bytes = b''

    def record(self, text, card, generated):
        # Only validated model output supplies reply and journal. All links, facts
        # and task fields originate in the server, never from the model's prose.
        result = dict(module="", actions=[], facts=[], source="online", model=MODEL)
        if card:
            for key in ("module","actions","facts","task","draft","changed"):
                if key in card:
                    result[key]=card[key]
        else:
            self.history.extend((dict(role="me",text=text),dict(role="ai",text=generated["reply"])))
            del self.history[:-6]
        result.update(generated)
        self.turns.append(dict(result,text=text))
        del self.turns[:-20]
        return result

class Pilot:
    def __init__(self,suite):
        self.suite=suite
        self.core=suite.core
        self.service=suite.deepseek or DeepSeek11(self.core)
        self.sessions=OrderedDict()

    def forget(self,token):
        if token:
            with self.core.lock:
                self.sessions.pop(hashed(token).hex(),None)

    def view(self,token,invite):
        with self.core.lock:
            data=self.suite.view(token,invite)
            if data["me"]:
                key=hashed(token).hex()
                session=self.sessions.get(key)
                data["pilot"]=dict(self.service.status(key),turns=list(session.turns) if session else [])
                if data["admin"]:
                    data["enterprise"]=enterprise.snapshot(self.suite,data["me"]["id"])
            return data

    def _plan(self, token, uid, admin, fields, *, commit=False):
        view=self.suite.view(token,False)
        with self.core.transaction():
            return answer(self.suite,uid,admin,fields,view,commit=commit)

    def command(self,token,expected,op,body):
        if not expected:
            raise Changed("请刷新页面，确认当前身份。")
        c=self.core
        with c.lock:
            uid,admin=self.suite.identity(token,expected)
            key=hashed(token).hex()
            c.allow(uid,"pilot",80,60)
            if op not in ("clear","ask","test"):
                raise ValueError("此版本仅使用服务器配置的 DeepSeek 在线模型。")
            if key not in self.sessions and len(self.sessions)>=128:
                self.sessions.popitem(last=False)
            session=self.sessions.setdefault(key,Session())
            self.sessions.move_to_end(key)
            if session.busy:
                raise Changed("上一条消息仍在处理，请稍候。")
            if op=="clear":
                session.history.clear()
                session.turns.clear()
                return dict(cleared=True)
            if not c.enabled:
                raise ValueError("DeepSeek 服务端密钥未配置，请联系管理员。")
            me=c.user(uid)
            if op=="ask":
                text=plain(body.get("text"),500,field="提问")
                check_question(c.model,text)
                if blocked_topic(compact(text),me["topics"]):
                    raise ValueError("这条消息触发了你的敏感话题设置。")
                fields=dict(text=text,route=plain(body.get("route") or "home",110))
                if body.get("orderId"):
                    fields["orderId"]=plain(body["orderId"],64)
                if session.turns and session.turns[-1].get("draft"):
                    fields["draft"]=session.turns[-1]["draft"]
                plan=self._plan(token,uid,admin,fields)
                extract=bool(plan and plan.get("extract"))
                notices=enterprise.knowledge(self.suite) if not plan else ""
                if not plan:
                    revision=sha256(notices.encode()).digest()
                    if revision!=session.corpus:
                        session.history.clear()
                        session.corpus=revision
                if extract:
                    infer=self.service.prepare(text,me,previous=plan["previous"])
                else:
                    infer=inference(c.model,me,text,plan,history=session.history,
                                    knowledge=notices,services=self.suite.features)
            c.allow(uid,"pilot-model",30,60)
            c.quota(uid)
            session.busy=True

        def recheck():
            _,current_admin=self.suite.identity(token,uid)
            if (self.sessions.get(key) is not session or c.user(uid)["version"]!=me["version"]
                    or current_admin!=admin):
                raise Changed("身份或设置已变化，本次结果已丢弃。")
            if op=="ask" and notices!=("" if plan else enterprise.knowledge(self.suite)):
                raise Changed("公开服务资料已更新，请重试。")

        try:
            if op=="test":
                result=self.service.test(key,body)
                with c.lock:
                    recheck()
                    return result

            # All inference runs outside locks. Extraction gets a second pass so
            # even the ranked preview and the explanation are written online.
            generated=infer()
            card=plan
            if extract or "lookup" in generated:
                with c.lock:
                    recheck()
                    if extract:
                        with c.transaction():
                            card=preview_task(self.suite,uid,plan["module"],plan["draft"],generated)
                    else:
                        # A model can only suggest a fixed read-only query. It cannot
                        # pass ids, change a setting, or supply skill arguments.
                        ids=re.findall(r"TT[0-9A-F]{12}",text.upper())
                        fields=dict(route=fields["route"],text=" ".join([generated["lookup"],*ids]),
                                    orderId=fields.get("orderId"))
                        card=self._plan(token,uid,admin,fields)
                        if not card or card.get("changed") or card.get("extract"):
                            raise ValueError("当前账号无可用记录，请刷新。")
                    infer=inference(c.model,me,text,card)
                generated=infer()

            with c.lock:
                recheck()
                if card and not extract:
                    # Reject stale balances, order state, profile permissions and
                    # changed sources. Only the user's initial explicit command can
                    # commit a privacy restriction and only after a valid response.
                    current=self._plan(token,uid,admin,fields)
                    if current!=card:
                        raise Changed("业务记录已更新，请重新查询。")
                    if card.get("changed"):
                        self._plan(token,uid,admin,fields,commit=True)
                return session.record(text,card,generated)
        finally:
            with c.lock:
                session.busy=False


