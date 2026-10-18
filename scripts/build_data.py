# -*- coding: utf-8 -*-
"""data/raw/{codes,hosp_items}.json → _data/npay.json.gz (병원/항목/가격 compact). 사용: python scripts/build_data.py"""
import sys, json, gzip, pathlib, collections
sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "_data"
OUT.mkdir(exist_ok=True)

def num(s):
    try: return int(s)
    except Exception:
        try: return int(float(s))
        except Exception: return None

def main():
    codes = json.load(open(RAW / "codes.json", encoding="utf-8"))
    rows = json.load(open(RAW / "hosp_items.json", encoding="utf-8"))
    items, icode = [], {}
    for c in codes:
        icode[c["npayCd"]] = len(items)
        items.append([c["npayCd"], c["npayKorNm"], c["npayMdivCd"], c["npayMdivCdNm"]])
    hosp, hidx = [], {}
    prices = []
    latest = "0"
    for r in rows:
        mn, mx = num(r["minPrc"]), num(r["maxPrc"])
        if mn is None or mx is None: continue
        if r["npayCd"] not in icode:       # 코드표에 없는 항목도 보존
            icode[r["npayCd"]] = len(items)
            items.append([r["npayCd"], r["npayKorNm"], r["npayMdivCd"], r["npayMdivCdNm"]])
        h = r["ykiho"]
        if h not in hidx:
            hidx[h] = len(hosp)
            hosp.append([r["yadmNm"], r["clCdNm"], r["sidoCdNm"], r["sgguCdNm"], r.get("urlAddr", "").replace("&amp;", "&"), r["adtFrDd"]])
        hi = hidx[h]
        if r["adtFrDd"] > hosp[hi][5]: hosp[hi][5] = r["adtFrDd"]
        if r["adtFrDd"] > latest: latest = r["adtFrDd"]
        prices.append([hi, icode[r["npayCd"]], mn, mx])
    # 미사용 항목 제거(재색인)
    used = sorted(set(p[1] for p in prices))
    remap = {o: n for n, o in enumerate(used)}
    items2 = [items[o] for o in used]
    for p in prices: p[1] = remap[p[1]]
    meta = dict(latest=latest, hospitals=len(hosp), items=len(items2), rows=len(prices))
    with gzip.open(OUT / "npay.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(dict(meta=meta, hospitals=hosp, items=items2, prices=prices), fh, ensure_ascii=False, separators=(",", ":"))
    print(meta, (OUT / "npay.json.gz").stat().st_size // 1024, "KB")

if __name__ == "__main__":
    main()
