# -*- coding: utf-8 -*-
"""심평원 비급여진료비정보서비스 전량 수집: 병원×항목 가격(getNonPaymentItemHospList2) + 항목 코드표(getNonPaymentItemCodeList2).
키: 환경변수 DATA_GO_KR_API_KEY (없으면 ../hosppass/.env 의 API_KEY — 로컬 전용). 사용: python scripts/fetch_npay.py"""
import os, sys, json, time, re, pathlib
import requests
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

def key():
    k = os.environ.get("DATA_GO_KR_API_KEY")
    if k: return k
    for l in open(ROOT.parent / "hosppass" / ".env", encoding="utf-8"):
        if l.startswith("API_KEY"): return l.split("=", 1)[1].strip()
    raise SystemExit("API 키 없음")

BASE = "https://apis.data.go.kr/B551182/nonPaymentDamtInfoService/"
S = requests.Session()

def items(xml):
    out = []
    for it in re.findall(r"<item>(.*?)</item>", xml, re.S):
        out.append({m.group(1): m.group(2) for m in re.finditer(r"<(\w+)>(.*?)</\1>", it, re.S)})
    return out

def fetch_all(ep, per=1000):
    k = key()
    p = 1; total = None; rows = []
    while True:
        for attempt in range(6):
            try:
                r = S.get(BASE + ep, params=dict(serviceKey=k, pageNo=p, numOfRows=per), timeout=60)
                t = r.text
                if "<resultCode>00" not in t: raise RuntimeError(t[:200])
                break
            except Exception as e:
                print("retry", p, attempt, str(e)[:80]); time.sleep(2 + attempt * 2)
        else:
            raise SystemExit("실패 page %d" % p)
        if total is None:
            total = int(re.search(r"<totalCount>(\d+)", t).group(1)); print(ep, "total", total)
        its = items(t)
        rows += its
        if p % 20 == 0: print(" page", p, len(rows), flush=True)
        if not its or len(rows) >= total: break
        p += 1
    return rows

if __name__ == "__main__":
    codes = fetch_all("getNonPaymentItemCodeList2")
    (RAW / "codes.json").write_text(json.dumps(codes, ensure_ascii=False), encoding="utf-8")
    rows = fetch_all("getNonPaymentItemHospList2")
    (RAW / "hosp_items.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    print("done", len(codes), len(rows))
