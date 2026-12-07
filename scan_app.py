#!/usr/bin/env python3
"""Scan app *.log files -> app_events / app_incidents / sessions_logs. No VPN files."""
import re, csv, sys
from pathlib import Path
from datetime import datetime

ROOT=Path("./data_extracted/logs"); OUT=Path("./work"); OUT.mkdir(exist_ok=True)
LINE_RE=re.compile(r'^\[(?P<tag>[^\]]+)\]\s+(?P<thread>\S+)\s+(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+\[(?P<level>[A-Za-z]+)\]\s*(?P<msg>.*)$')
OS_RE=re.compile(r'Running on (Os\.\w+);\s*OS version ([^;]+);\s*App version (\S+)')
UUID_RE=re.compile(r'\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b')
IP_RE=re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[0-9a-fA-F:]{2,}:[0-9a-fA-F:]+\b')
URL_RE=re.compile(r'https?://\S+|\b\S+\.\S+/\S*')
TS_RE=re.compile(r'\d{4}[-/]\d{2}[-/]\d{2}[T ]\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:?\d{2})?')
NUM_RE=re.compile(r'\b\d+(\.\d+)?\b'); QUOTE_RE=re.compile(r'"[^"]*"|\'[^\']*\''); HEX_RE=re.compile(r'\b[0-9a-fA-F]{8,}\b'); WS_RE=re.compile(r'\s+')
def normalize(m):
    m=m.strip(); m=TS_RE.sub('<ts>',m); m=UUID_RE.sub('<uuid>',m); m=IP_RE.sub('<ip>',m); m=URL_RE.sub('<url>',m)
    m=QUOTE_RE.sub('<str>',m); m=HEX_RE.sub('<hex>',m); m=NUM_RE.sub('<n>',m); m=WS_RE.sub(' ',m); return m.strip().lower()
def os_to_platform(o):
    if not o: return "unknown"
    o=o.lower()
    if o in ("os.android","os.androidtv"): return "android"
    if o=="os.ios": return "ios"
    if o.startswith("os.windows"): return "windows"
    if o=="os.macos": return "macos"
    return "other"
def parse_ts(s):
    try: return datetime.fromisoformat(s).replace(tzinfo=None)
    except Exception: return None

def main():
    ev_f=open(OUT/"app_events.csv","w",newline="",encoding="utf-8"); ev_w=csv.writer(ev_f)
    inc_f=open(OUT/"app_incidents.csv","w",newline="",encoding="utf-8"); inc_w=csv.writer(inc_f)
    ses_f=open(OUT/"sessions_logs.csv","w",newline="",encoding="utf-8"); ses_w=csv.writer(ses_f)
    EV=["user_id","session","platform","ts","level","tag","message","message_norm"]
    ev_w.writerow(EV); inc_w.writerow(EV); ses_w.writerow(["user_id","session","platform","platform_raw","os_version","app_version","first_ts","last_ts","n_events","huawei_hms"])
    n_events=n_inc=n_ses=0
    logs=sorted(ROOT.rglob("*.log")); sys.stderr.write(f"scanning {len(logs)} app logs\n"); sys.stderr.flush()
    for idx,lf in enumerate(logs):
        try: rel=lf.relative_to(ROOT); user_id=rel.parts[0]
        except Exception: user_id=""
        session=lf.stem; pkg=lf.parent; platform_raw=os_version=app_version=""; nsess=0; first_ts=last_ts=None; lines=[]
        try: raw=lf.read_bytes().decode("utf-8",errors="replace")
        except Exception: continue
        for line in raw.splitlines():
            m=LINE_RE.match(line)
            if not m: continue
            ts=parse_ts(m.group("ts"))
            if ts is None: continue
            level=m.group("level").upper(); tag=m.group("tag"); msg=m.group("msg"); nsess+=1
            first_ts=ts if first_ts is None else min(first_ts,ts); last_ts=ts if last_ts is None else max(last_ts,ts)
            om=OS_RE.search(msg)
            if om: platform_raw,os_version,app_version=om.group(1),om.group(2),om.group(3)
            lines.append((ts.isoformat(),level,tag,msg[:500],normalize(msg)[:500]))
        hw=False; peep=pkg/"peepster_logs.txt"
        if peep.exists():
            try: hw="com.huawei.hms" in peep.read_text(errors="replace").lower()
            except Exception: hw=False
        platform=os_to_platform(platform_raw)
        if platform=="android" and hw: platform="huawei"
        for ts,level,tag,msg,norm in lines:
            row=(user_id,session,platform,ts,level,tag,msg,norm); ev_w.writerow(row); n_events+=1
            if level=="E": inc_w.writerow(row); n_inc+=1
        n_ses+=1
        ses_w.writerow((user_id,session,platform,platform_raw,os_version,app_version,first_ts.isoformat() if first_ts else "",last_ts.isoformat() if last_ts else "",nsess,hw))
    ev_f.close(); inc_f.close(); ses_f.close()
    sys.stderr.write(f"events={n_events} incidents={n_inc} sessions={n_ses}\n")

if __name__=="__main__": main()
