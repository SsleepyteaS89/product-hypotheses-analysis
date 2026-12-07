#!/usr/bin/env python3
"""Stream vpn_error_log.txt files -> top normalized VPN errors + platform split + totals."""
import re, csv, sys
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict

ROOT=Path("./data_extracted/logs"); OUT=Path("./results"); OUT.mkdir(exist_ok=True)
VPN_RE=re.compile(r'^(?P<ts>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+\[Error\]\s*(?P<msg>.*)$')
UUID_RE=re.compile(r'\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b')
IP_RE=re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[0-9a-fA-F:]{2,}:[0-9a-fA-F:]+\b')
URL_RE=re.compile(r'https?://\S+|\b\S+\.\S+/\S*')
TS_RE=re.compile(r'\d{4}[-/]\d{2}[-/]\d{2}[T ]\d{2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:?\d{2})?')
NUM_RE=re.compile(r'\b\d+(\.\d+)?\b'); QUOTE_RE=re.compile(r'"[^"]*"|\'[^\']*\''); HEX_RE=re.compile(r'\b[0-9a-fA-F]{8,}\b'); WS_RE=re.compile(r'\s+')
def normalize(m):
    m=m.strip(); m=TS_RE.sub('<ts>',m); m=UUID_RE.sub('<uuid>',m); m=IP_RE.sub('<ip>',m); m=URL_RE.sub('<url>',m)
    m=QUOTE_RE.sub('<str>',m); m=HEX_RE.sub('<hex>',m); m=NUM_RE.sub('<n>',m); m=WS_RE.sub(' ',m); return m.strip().lower()

def main():
    freq=Counter(); users=defaultdict(set); sessions=defaultdict(set); by_platform=defaultdict(Counter)
    total=0; platform_totals=Counter()
    files=sorted(ROOT.rglob("vpn_error_log.txt")); sys.stderr.write(f"scanning {len(files)} vpn_error_log.txt\n"); sys.stderr.flush()
    for idx,vp in enumerate(files):
        try: rel=vp.relative_to(ROOT); user_id=rel.parts[0]
        except Exception: user_id=""
        session=vp.parent.name; platform="unknown"
        # infer platform from sibling app logs quickly
        sib=list(vp.parent.glob("*.log"))
        if sib:
            try:
                head=sib[0].read_bytes().decode("utf-8",errors="replace")[:4000]
                om=re.search(r'Running on (Os\.\w+)',head)
                if om:
                    o=om.group(1).lower()
                    platform="android" if o in ("os.android","os.androidtv") else "ios" if o=="os.ios" else "windows" if o.startswith("os.windows") else "macos" if o=="os.macos" else "other"
            except Exception: pass
        try:
            with vp.open("r",encoding="utf-8",errors="replace") as fh:
                for line in fh:
                    vm=VPN_RE.match(line.rstrip("\n"))
                    if not vm: continue
                    norm=normalize(vm.group("msg"))[:300]; total+=1; platform_totals[platform]+=1
                    freq[norm]+=1; users[norm].add(user_id); sessions[norm].add(session); by_platform[norm][platform]+=1
        except Exception: continue
    # top errors
    rows=[]
    for norm,c in freq.most_common(50):
        rows.append((norm,c,len(users[norm]),len(sessions[norm]),
                     by_platform[norm].get("android",0),by_platform[norm].get("ios",0),by_platform[norm].get("huawei",0),
                     by_platform[norm].get("windows",0),by_platform[norm].get("macos",0),by_platform[norm].get("unknown",0)))
    with (OUT/"h4_top_vpn_errors.csv").open("w",newline="",encoding="utf-8") as fh:
        w=csv.writer(fh); w.writerow(["message_norm","freq","n_users","n_sessions","android","ios","huawei","windows","macos","unknown"]); w.writerows(rows)
    with (OUT/"h4_vpn_totals.csv").open("w",newline="",encoding="utf-8") as fh:
        w=csv.writer(fh); w.writerow(["total_vpn_errors","n_files"]); w.writerow((total,len(files)))
    with (OUT/"h4_vpn_platform_totals.csv").open("w",newline="",encoding="utf-8") as fh:
        w=csv.writer(fh); w.writerow(["platform","n_errors"]); w.writerows(platform_totals.most_common())
    sys.stderr.write(f"total_vpn_errors={total} files={len(files)}\n")
    for r in rows[:10]: print(r)

if __name__=="__main__": main()
