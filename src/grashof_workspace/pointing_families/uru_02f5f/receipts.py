"""Exact request binding and policy seals for opt-in 02F.5F calculations."""
from ..uru_02f.request import digest, encoded
from .scope import check

SCHEMA="uru.02f5f.signed-receipt.v1"
GRADES={"YES","NO","OPEN"}
FIELDS={"schema","physical","physical_id","query_id","tip","task","ray",
        "method","policy","grade","reason","proof","sha256"}


def query_fields(query):
    return {"physical":query.physical,"physical_id":query.physical_id,"query_id":query.query_id,
            "tip":list(map(str,query.tip)),"task":query.task,"ray":query.ray}


def seal(query,method,policy,grade,reason,proof):
    if not check(query) or grade not in GRADES or not isinstance(reason,str) or not reason:
        raise ValueError("invalid signed analytical result")
    body={"schema":SCHEMA,**query_fields(query),"method":method,"policy":policy,
          "grade":grade,"reason":reason,"proof":proof}
    return {**body,"sha256":digest(body)}


def verify_binding(query,packet,*,method,policy):
    try:
        return (check(query) and isinstance(packet,dict) and packet.keys()==FIELDS and packet["schema"]==SCHEMA
                and packet["method"]==method and encoded(packet["policy"])==encoded(policy)
                and packet["grade"] in GRADES and isinstance(packet["reason"],str) and bool(packet["reason"])
                and all(encoded(packet[k])==encoded(v) for k,v in query_fields(query).items())
                and packet["sha256"]==digest({k:v for k,v in packet.items() if k!="sha256"}))
    except (ArithmeticError,KeyError,TypeError,ValueError):
        return False
