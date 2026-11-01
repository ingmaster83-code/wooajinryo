# -*- coding: utf-8 -*-
"""우아진료비 정적 사이트 생성기: _data/npay.json.gz → _site/.  사용: python scripts/build_site.py"""
import sys, json, gzip, re, shutil, statistics, collections, time, bisect
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import *

MIN_ITEM_H = 10      # 항목 페이지 최소 병원 수
MIN_ITEM_SIDO_H = 50  # 항목×시도 페이지를 만드는 항목의 전국 최소 병원 수
MIN_SIDO_N = 4        # 항목×시도 페이지 최소 병원 수
MIN_HOSP_ITEMS = 10   # 병원 페이지 최소 신고 항목 수
# 우아병원 연결: data/xl_hospital.json = {"시도|시군구|병원명": "/h/.../"} (link_medical.py 가 우아병원 빌드 결과에서 만든다)
try:
    XL_HOSP = json.load(open(ROOT / "data" / "xl_hospital.json", encoding="utf-8"))
except Exception:
    XL_HOSP = {}

POP = {  # 설명 문구(대표 항목)
 "MX1220000": "도수치료는 치료사가 손으로 관절·근육을 교정하는 물리치료로 건강보험이 적용되지 않는 대표적인 비급여 항목입니다. 병원마다 치료 시간(보통 30~60분)과 치료사 경력에 따라 가격이 크게 달라 같은 지역에서도 몇 배 차이가 나기도 합니다. 실손보험 청구 조건은 보험사와 약관마다 다르니 청구 전 확인하세요.",
 "ABZ010001": "상급병실료는 건강보험이 적용되는 기준 병실(4~6인실)보다 상위 병실(1인실~3인실)을 쓸 때 환자가 전액 부담하는 금액으로 하루 기준입니다. 상급종합병원일수록 1인실 가격이 높고 병실 위치·크기에 따라 같은 병원도 가격 범위가 나뉩니다.",
 "PDZ010000": "일반 진단서는 보험 제출·직장 제출 등에 쓰이는 서류 발급 수수료입니다. 병원이 자율적으로 정하지만 상한이 정해진 경우가 많아 병원 간 차이가 작은 편입니다. 이 페이지는 신고한 병원별 발급 비용을 비교합니다.",
 "HE1200000": "MRI(자기공명영상)는 질환에 따라 건강보험이 적용되기도 하지만 단순 통증 확인 등은 비급여로 환자가 전액 부담합니다. 촬영 부위(무릎·척추·뇌 등)와 장비 성능, 판독 방식에 따라 가격 차이가 큽니다. 아래는 무릎(슬관절) 일반 촬영 가격입니다.",
 "SZ0840000": "체외충격파치료는 충격파로 근골격계(족저근막염·어깨 석회건염 등) 통증 부위를 치료하는 방식으로 대부분 비급여입니다. 1회 가격이며 치료 횟수는 증상에 따라 다릅니다.",
 "2Z9610001": "라식은 각막을 절삭해 시력을 교정하는 수술로 건강보험이 적용되지 않습니다. 병원급 의료기관에서 신고한 가격만 포함하며 안과의원 등 의원급은 포함되지 않습니다. 수술 방식과 장비, 양안 기준 여부 등에 따라 가격 범위가 넓습니다.",
 "2Z9620001": "라섹은 각막 상피를 벗겨 시력을 교정하는 수술로 건강보험이 적용되지 않습니다. 병원급 의료기관 신고 가격만 포함하며 의원급은 포함되지 않습니다.",
}
MDIV_PREFIX = {"자기공명영상진단료(MRI-기본검사)": "MRI", "상급병실료": "상급병실료", "초음파검사료(진단초음파)": "초음파", "예방접종료": "예방접종"}
CL_ORDER = ["상급종합", "종합병원", "병원", "요양병원", "한방병원", "치과병원", "정신병원"]

# ───────────────────────── 서식·통계 ─────────────────────────
def slugify(s, limit=70):
    s = re.sub(r'[\\/?#%&"<>|:*\'`~!@$^+=,;\[\]{}()·]', " ", s)
    s = re.sub(r"\s+", "-", s.strip()).strip(".-")
    return s[:limit].rstrip("-") or "x"

def rep(mn, mx): return (mn + mx) / 2.0

def hlink(h):
    """신고 항목이 충분한 병원만 링크(페이지 존재)"""
    if len(h.rows) >= MIN_HOSP_ITEMS: return f'<a href="/hospital/{h.slug}/">{esc(h.name)}</a>'
    return esc(h.name)

def rng(mn, mx):
    return "%s원" % won(mn) if mn == mx else "%s~%s원" % (won(mn), won(mx))

def quant(xs, q):
    xs = sorted(xs)
    if not xs: return None
    i = (len(xs) - 1) * q
    lo = int(i); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)

def wmed(xs): return won(statistics.median(xs)) + "원" if xs else "-"

def table(heads, rows, num_cols=()):
    th = "".join('<th%s>%s</th>' % (' class="num"' if i in num_cols else "", h) for i, h in enumerate(heads))
    body = "".join("<tr>%s</tr>" % "".join('<td%s>%s</td>' % (' class="num"' if i in num_cols else "", v) for i, v in enumerate(r)) for r in rows)
    return '<div class="tbl-wrap"><table class="tbl"><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (th, body)

def chips(items): return '<div class="chips">%s</div>' % "".join('<a class="chip" href="%s">%s</a>' % (u, esc(t)) for t, u in items)
def ymd(s): return "%s년 %d월 %d일" % (s[:4], int(s[4:6]), int(s[6:]))

def hist_bars(vals, bins=10):
    lo, hi = min(vals), max(vals)
    if lo == hi: return ""
    w = (hi - lo) / bins
    cnt = [0] * bins
    for v in vals: cnt[min(int((v - lo) / w), bins - 1)] += 1
    mx = max(cnt)
    bars = "".join('<div title="%s~%s원: %d곳" style="height:%d%%"></div>' % (won(lo + w * i), won(lo + w * (i + 1)), cnt[i], 8 + 92 * cnt[i] / mx) for i in range(bins))
    lbl = '<div class="bars-lbl"><span style="text-align:left">%s원</span><span style="text-align:right">%s원</span></div>' % (won(lo), won(hi))
    return '<div class="bars">%s</div>%s' % (bars, lbl)

# ───────────────────────── 데이터 ─────────────────────────
class H:  # 병원
    pass
class I:  # 항목
    pass

def load():
    d = json.load(gzip.open(ROOT / "_data" / "npay.json.gz", "rt", encoding="utf-8"))
    meta = d["meta"]
    hs, its = [], []
    for i, h in enumerate(d["hospitals"]):
        o = H(); o.i = i; o.name, o.cl, o.sido, o.sgg, o.url, o.date = h; o.rows = []; hs.append(o)
    for i, it in enumerate(d["items"]):
        o = I(); o.i = i; o.code, o.full, o.mcode, o.mname = it; o.rows = []
        parts = o.full.split("/")
        o.cat = parts[0]
        rest = " ".join(parts[1:]) if len(parts) > 1 else parts[0]
        pre = MDIV_PREFIX.get(o.mname)
        o.short = (pre + " " + rest) if pre and len(parts) > 1 else rest
        its.append(o)
    for h, i, mn, mx in d["prices"]:
        hs[h].rows.append((i, mn, mx)); its[i].rows.append((h, mn, mx))
    # 슬러그
    used = set()
    for o in sorted(its, key=lambda x: -len(x.rows)):
        s = slugify(o.short)
        if s in used: s = s + "-" + o.code
        used.add(s); o.slug = s
    used = set()
    for o in sorted(hs, key=lambda x: -len(x.rows)):
        s = slugify(o.name)
        if s in used: s = s + "-" + slugify(o.sgg)
        if s in used: s = s + "-" + str(o.i)
        used.add(s); o.slug = s
    try:  # 우아병원이 이 병원 가격표 페이지로 링크할 수 있게 슬러그를 내보낸다
        json.dump({"%s|%s|%s" % (o.sido, o.sgg, o.name): o.slug for o in hs if len(o.rows) >= MIN_HOSP_ITEMS}, open(ROOT / "data" / "xl_slugs.json", "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass
    for o in its:
        reps = [rep(mn, mx) for _, mn, mx in o.rows if mx > 0]
        o.reps = sorted(reps)
        o.med = statistics.median(reps) if reps else None
    return meta, hs, its

# ───────────────────────── 항목 페이지 ─────────────────────────
def item_blurb(o, n):
    if o.code in POP: return POP[o.code]
    if o.code.startswith("3Z5201") and "독감" in o.full:
        return "인플루엔자(독감) 예방접종은 대상 연령과 백신 종류에 따라 건강보험·국가예방접종(NIP) 대상이 아닌 경우 비급여로 접종합니다. 같은 이름의 백신이라도 병원마다 접종비(백신+수기료)가 다릅니다."
    if o.mname == "제증명수수료":
        return "제증명수수료는 진단서·소견서·진료기록사본 등 서류 발급 비용으로 병원이 정해 신고합니다. 발급 목적과 매수에 따라 금액이 다를 수 있습니다."
    if o.mname.startswith("자기공명영상"):
        return "MRI 촬영료는 촬영 부위와 조영제 사용 여부에 따라 달라지고, 질환 진단 목적인 경우 건강보험이 적용될 수 있어 비급여 금액이 달리 청구될 수 있습니다."
    return "‘%s’ 분류의 ‘%s’ 항목은 건강보험 급여 대상이 아니어서 병원이 가격을 정해 건강보험심사평가원에 신고합니다. 이 페이지는 신고한 병원 %d곳의 가격을 비교합니다." % (o.mname, o.short, n)

def page_item(o, hs, sido_pages):
    path = "/item/%s/" % o.slug
    rows = [(hs[h], mn, mx) for h, mn, mx in o.rows]
    n = len(rows)
    pr = [r for r in rows if r[2] > 0]
    reps = [rep(mn, mx) for _, mn, mx in pr]
    lead_stats = ""
    if reps:
        med, mean = statistics.median(reps), statistics.mean(reps)
        p10, p90 = quant(reps, .1), quant(reps, .9)
        cheap = min(pr, key=lambda r: (r[1], r[0].name)); high = max(pr, key=lambda r: (r[2], r[0].name))
        lead_stats = (f"<p class=\"lead\"><b>{esc(o.short)}</b> 비급여 가격을 신고한 병원급 의료기관은 <b>{n:,}곳</b>이고 대표 가격(최저·최고가의 중간값) 중앙값은 <b>{won(med)}원</b>, 평균은 {won(mean)}원입니다. "
                      f"가장 낮은 곳은 {esc(cheap[0].name)}({esc(cheap[0].sido)} {esc(cheap[0].sgg)}) {won(cheap[1])}원, 가장 높은 곳은 {esc(high[0].name)}({esc(high[0].sido)} {esc(high[0].sgg)}) {won(high[2])}원입니다. 병원의 80%가 {won(p10)}원~{won(p90)}원 사이에 있고 상위 10% 병원은 하위 10% 병원의 약 {p90 / max(p10, 1):.1f}배를 받습니다(극단값은 신고 오류일 수 있습니다).</p>")
        stats = (f'<div class="stat-row"><div class="stat"><small>신고 병원</small><b>{n:,}곳</b></div><div class="stat"><small>중앙값</small><b>{won(med)}원</b></div>'
                 f'<div class="stat"><small>최저</small><b>{won(cheap[1])}원</b></div><div class="stat"><small>최고</small><b>{won(high[2])}원</b></div></div>')
    else:
        stats = ""
        lead_stats = f"<p class=\"lead\"><b>{esc(o.short)}</b>을 신고한 병원급 의료기관은 {n:,}곳이며 가격이 0원(무료)으로 신고된 항목입니다.</p>"
    # 종별
    bycl = collections.defaultdict(list)
    for h, mn, mx in pr: bycl[h.cl].append(rep(mn, mx))
    cl_rows = [[c, f"{len(bycl[c]):,}곳", wmed(bycl[c]), f"{won(min(bycl[c]))}원", f"{won(max(bycl[c]))}원"] for c in CL_ORDER if c in bycl]
    cl_t = table(["병원 종별", "병원 수", "중앙값", "최저", "최고"], cl_rows, (1, 2, 3, 4)) if cl_rows else ""
    # 시도
    bys = collections.defaultdict(list)
    for h, mn, mx in pr: bys[h.sido].append(rep(mn, mx))
    sr = []
    for s, v in sorted(bys.items(), key=lambda x: -len(x[1])):
        name = f'<a href="/item/{o.slug}/{s}/">{esc(s)}</a>' if (o.i, s) in sido_pages else esc(s)
        sr.append([name, f"{len(v):,}곳", wmed(v), f"{won(min(v))}원", f"{won(max(v))}원"])
    s_t = table(["시도", "병원 수", "중앙값", "최저", "최고"], sr, (1, 2, 3, 4))
    cheap15 = sorted(pr, key=lambda r: (rep(r[1], r[2]), r[0].name))[:15]
    exp15 = sorted(pr, key=lambda r: (-rep(r[1], r[2]), r[0].name))[:15]
    def hrow(r): return [hlink(r[0]), esc(r[0].cl), f"{esc(r[0].sido)} {esc(r[0].sgg)}", rng(r[1], r[2])]
    t_cheap = table(["병원", "종별", "지역", "가격"], [hrow(r) for r in cheap15], (3,))
    t_exp = table(["병원", "종별", "지역", "가격"], [hrow(r) for r in exp15], (3,))
    # 같은 대분류 다른 항목
    sib = [x for x in ITEMS_BY_M[o.mcode] if x is not o and len(x.rows) >= MIN_ITEM_H][:12]
    sib_html = ""
    if sib:
        sib_html = "<h2 class=\"group-title\">🔗 같은 분류 다른 항목</h2>" + chips([(x.short[:30], f"/item/{x.slug}/") for x in sib])
    allrows = sorted(rows, key=lambda r: (rep(r[1], r[2]), r[0].name))
    all_t = ""
    if n <= 400:
        all_t = "<details><summary>신고 병원 전체 보기 (%d곳, 가격순)</summary>%s</details>" % (n, table(["병원", "종별", "지역", "가격"], [hrow(r) for r in allrows], (3,)))
    body = f"""
<div class="page-head"><h1>{esc(o.short)} 비급여 가격 비교 — 병원 {n:,}곳</h1><p>{esc(o.mname)} · 병원급 의료기관 신고 가격 · {ymd(META['latest'])} 기준</p></div>
{lead_stats}
{stats}
{ad()}
<h2 class="group-title">📊 가격 분포</h2>
{hist_bars(reps) if len(reps) >= 5 else ''}
<p class="lead">{esc(item_blurb(o, n))}</p>
<h2 class="group-title">🏥 병원 종별 가격</h2>
{cl_t}
<h2 class="group-title">🗺️ 시도별 가격</h2>
{s_t}
<h2 class="group-title">💰 가격이 낮은 병원 TOP 15</h2>
{t_cheap}
<h2 class="group-title">🏷️ 가격이 높은 병원 TOP 15</h2>
{t_exp}
{all_t}
{sib_html}
<div class="note-box">가격은 병원이 신고한 최저~최고 금액입니다. 같은 항목이라도 재료·장비·시술 범위가 달라 실제 청구액은 다를 수 있고, 의원급 의료기관은 이 자료에 포함되지 않습니다. 방문 전 병원에 문의하세요.</div>
"""
    faq = []
    if reps:
        faq = [(f"{o.short} 비용은 얼마인가요?", f"병원급 의료기관 {n:,}곳이 신고한 대표 가격의 중앙값은 {won(med)}원이고 최저 {won(cheap[1])}원, 최고 {won(high[2])}원입니다."),
               (f"{o.short}은 병원마다 왜 가격이 다른가요?", "비급여는 건강보험이 가격을 정하지 않아 병원이 장비·재료·인력·지역 여건에 따라 자율적으로 정합니다. 그래서 종별(상급종합·종합병원·병원)과 지역에 따라 차이가 납니다."),
               (f"{o.short} 가장 싼 병원은 어디인가요?", f"신고 가격 기준 최저가는 {cheap[0].name}({cheap[0].sido} {cheap[0].sgg}) {won(cheap[1])}원입니다. 다만 최저가가 반드시 같은 조건의 치료를 뜻하지는 않습니다.")]
    title = f"{o.short} 비급여 가격 비교 — {n:,}개 병원 중앙값 {won(med)}원" if reps else f"{o.short} 비급여 가격 — 병원 {n:,}곳"
    desc = (f"{o.short} 비급여 가격을 병원급 의료기관 {n:,}곳 기준으로 비교. 중앙값 {won(med)}원, 최저 {won(cheap[1])}원, 최고 {won(high[2])}원, 시도·종별 가격과 저렴한 병원 순위." if reps
            else f"{o.short} 비급여 신고 병원 {n:,}곳.")
    write(path, layout(path, title, desc, body, faq or None, [("홈", "/"), (o.mname, f"/category/{o.mcode}/"), (o.short, path)], coupang=(n >= 300)), "0.8" if n >= 100 else "0.6")

def page_item_sido(o, sido, hs):
    path = f"/item/{o.slug}/{sido}/"
    rows = [(hs[h], mn, mx) for h, mn, mx in o.rows if hs[h].sido == sido]
    pr = [r for r in rows if r[2] > 0]
    reps = [rep(mn, mx) for _, mn, mx in pr]
    med = statistics.median(reps)
    nat = o.med
    diff = (med - nat) / nat * 100 if nat else 0
    cheap = min(pr, key=lambda r: (r[1], r[0].name)); high = max(pr, key=lambda r: (r[2], r[0].name))
    srt = sorted(pr, key=lambda r: (rep(r[1], r[2]), r[0].name))
    t = table(["순위", "병원", "종별", "시군구", "가격"], [[str(i), hlink(r[0]), esc(r[0].cl), esc(r[0].sgg), rng(r[1], r[2])] for i, r in enumerate(srt, 1)], (4,))
    lead = (f"<p class=\"lead\"><b>{esc(sido)}</b>에서 {esc(o.short)} 가격을 신고한 병원급 의료기관은 <b>{len(pr):,}곳</b>이고 대표 가격 중앙값은 <b>{won(med)}원</b>으로 전국 중앙값({won(nat)}원)보다 {abs(diff):.0f}% {'높습니다' if diff > 0 else '낮습니다' if diff < 0 else '비슷합니다'}. "
            f"가장 저렴한 곳은 {esc(cheap[0].name)}({esc(cheap[0].sgg)}) {won(cheap[1])}원, 가장 비싼 곳은 {esc(high[0].name)}({esc(high[0].sgg)}) {won(high[2])}원입니다.</p>")
    body = f"""
<div class="page-head"><h1>{esc(sido)} {esc(o.short)} 가격 비교 — 병원 {len(pr):,}곳</h1><p>{esc(o.mname)} · 병원급 의료기관 신고 가격</p></div>
{lead}
{ad()}
{t}
{chips([("전국 " + o.short[:24] + " 가격", f"/item/{o.slug}/"), (sido + " 병원 전체", f"/region/{sido}/")])}
<div class="note-box">가격은 병원이 신고한 최저~최고 금액이며 의원급은 포함되지 않습니다. 실제 청구액은 병원에 확인하세요.</div>
"""
    faq = [(f"{sido} {o.short} 비용은 얼마인가요?", f"{sido} 병원급 {len(pr):,}곳의 대표 가격 중앙값은 {won(med)}원(최저 {won(cheap[1])}원, 최고 {won(high[2])}원)입니다."),
           (f"{sido}에서 {o.short} 저렴한 병원은?", f"신고 가격 기준 {cheap[0].name}({cheap[0].sgg})이 {won(cheap[1])}원으로 가장 낮습니다.")]
    write(path, layout(path, f"{sido} {o.short} 가격 비교 — 병원 {len(pr):,}곳 중앙값 {won(med)}원", f"{sido} {o.short} 비급여 가격 비교. 병원급 {len(pr):,}곳 중앙값 {won(med)}원, 최저 {won(cheap[1])}원, 최고 {won(high[2])}원과 병원별 순위.",
        body, faq, [("홈", "/"), (o.short, f"/item/{o.slug}/"), (sido, path)]), "0.5")

# ───────────────────────── 병원 페이지 ─────────────────────────
HL = [("MX1220000", "도수치료"), ("ABZ010001", "1인실 상급병실료"), ("PDZ010000", "일반 진단서"), ("HE1200000", "MRI(무릎 일반)"), ("SZ0840000", "체외충격파")]

def page_hospital(h, ITEMS):
    path = f"/hospital/{h.slug}/"
    by = collections.defaultdict(list)
    for i, mn, mx in h.rows: by[ITEMS[i].mname].append((ITEMS[i], mn, mx))
    code_row = {ITEMS[i].code: (mn, mx, i) for i, mn, mx in h.rows}
    hl = []
    for code, label in HL:
        if code in code_row:
            mn, mx, i = code_row[code]
            it = ITEMS[i]
            part = f"{label} {rng(mn, mx)}"
            if it.med: part += f"(전국 중앙값 {won(it.med)}원)"
            hl.append(part)
    cmp_rows = []
    for i, mn, mx in h.rows:
        it = ITEMS[i]
        if it.med and len(it.rows) >= MIN_ITEM_H and mx > 0: cmp_rows.append(((rep(mn, mx) - it.med) / it.med * 100, it, mn, mx))
    cheaper = sum(1 for c in cmp_rows if c[0] < -5); pricier = sum(1 for c in cmp_rows if c[0] > 5)
    summ = ""
    if cmp_rows:
        summ = f" 전국 중앙값과 비교 가능한 {len(cmp_rows)}개 항목 중 {cheaper}개는 중앙값보다 5% 넘게 저렴하고 {pricier}개는 5% 넘게 비쌉니다."
    sections = []
    for mname in sorted(by, key=lambda m: -len(by[m])):
        rows = []
        for it, mn, mx in sorted(by[mname], key=lambda x: x[0].short):
            link = f'<a href="/item/{it.slug}/">{esc(it.short)}</a>' if len(it.rows) >= MIN_ITEM_H else esc(it.short)
            if it.med and len(it.rows) >= MIN_ITEM_H and mx > 0:
                dv = (rep(mn, mx) - it.med) / it.med * 100
                vs = f'<span class="{"red" if dv > 5 else "blue" if dv < -5 else ""}">{dv:+.0f}%</span> ({won(it.med)}원)'
            else:
                vs = "-"
            rows.append([link, rng(mn, mx), vs])
        sections.append(f'<details{" open" if len(sections) < 2 else ""}><summary><b>{esc(mname)}</b> ({len(rows)}개 항목)</summary>{table(["항목", "신고 가격", "전국 중앙값 대비"], rows, (1, 2))}</details>')
    link_official = f'<a href="{esc(h.url)}" rel="nofollow noopener" target="_blank">병원 공식 비급여 가격 페이지 →</a>' if h.url else ""
    lead = (f"<p class=\"lead\"><b>{esc(h.name)}</b>은(는) {esc(h.sido)} {esc(h.sgg)}에 있는 <b>{esc(h.cl)}</b>이며 건강보험심사평가원에 비급여 {len(h.rows):,}개 항목의 가격을 신고했습니다({ymd(h.date)} 적용). "
            + (("대표 항목은 " + ", ".join(hl) + "입니다.") if hl else "") + summ + "</p>")
    body = f"""
<div class="page-head"><h1>{esc(h.name)} 비급여 가격표 ({len(h.rows):,}개 항목)</h1><p>{esc(h.cl)} · {esc(h.sido)} {esc(h.sgg)} · {ymd(h.date)} 적용</p></div>
{lead}
<p class="lead">{link_official}</p>
{ad()}
<h2 class="group-title">📋 분류별 비급여 가격</h2>
{"".join(sections)}
{chips(([("🏥 진료시간·전화·진료과 보기", "https://wooahospital.wooahouse.com" + XL_HOSP["%s|%s|%s" % (h.sido, h.sgg, h.name)])] if "%s|%s|%s" % (h.sido, h.sgg, h.name) in XL_HOSP else []) + [(f"{h.sido} {h.sgg} 병원", f"/region/{h.sido}/{h.sgg}/"), (f"{h.sido} 병원", f"/region/{h.sido}/")])}
<div class="note-box">가격은 병원이 건강보험심사평가원에 신고한 최저~최고 금액이며 전국 중앙값은 병원급 의료기관 신고 가격의 중앙값입니다. 실제 청구액은 환자 상태·재료·시술 범위에 따라 다르므로 방문 전에 확인하세요.</div>
"""
    faq = []
    for code, label in HL[:3]:
        if code in code_row:
            mn, mx, i = code_row[code]
            faq.append((f"{h.name} {label} 비용은 얼마인가요?", f"신고 가격은 {rng(mn, mx)}입니다." + (f" 병원급 전국 중앙값은 {won(ITEMS[i].med)}원입니다." if ITEMS[i].med else "")))
    faq.append((f"{h.name}은(는) 비급여 항목을 몇 개 신고했나요?", f"{len(h.rows):,}개 항목을 신고했습니다({h.cl})."))
    ld = [{"@context": "https://schema.org", "@type": "Hospital", "name": h.name, "address": {"@type": "PostalAddress", "addressRegion": h.sido, "addressLocality": h.sgg, "addressCountry": "KR"}}]
    desc = f"{h.name}({h.sido} {h.sgg} {h.cl}) 비급여 가격표 {len(h.rows):,}개 항목. " + ((", ".join(hl[:3]) + ". ") if hl else "") + "건강보험심사평가원 신고 가격."
    tdup = f" [{h.cl}]" if (h.name, h.sido, h.sgg) in DUPT else ""
    write(path, layout(path, (f"{h.name} 비급여 가격표 — 도수치료·MRI·1인실 비용 ({h.sido} {h.sgg}{tdup})" if hl else f"{h.name} 비급여 가격표 ({h.sido} {h.sgg}{tdup})"), desc, body, faq, [("홈", "/"), ("병원", "/hospital/"), (h.name, path)], extra_ld=ld), "0.6")

# ───────────────────────── 분류·지역·기타 ─────────────────────────
def page_category(mcode, items):
    mname = items[0].mname
    path = f"/category/{mcode}/"
    its = sorted(items, key=lambda x: -len(x.rows))
    rows = []
    for x in its[:300]:
        name = f'<a href="/item/{x.slug}/">{esc(x.short)}</a>' if len(x.rows) >= MIN_ITEM_H else esc(x.short)
        rows.append([name, f"{len(x.rows):,}곳", (won(x.med) + "원") if x.med else "-"])
    body = f"""
<div class="page-head"><h1>{esc(mname)} 비급여 가격 — 항목 {len(items)}개</h1><p>병원급 의료기관 신고 가격 · {ymd(META['latest'])} 기준</p></div>
<p class="lead">‘{esc(mname)}’ 분류의 비급여 항목 {len(items)}개입니다. 신고 병원이 많은 항목부터 정렬했고 항목을 누르면 병원별 가격 비교와 시도별 가격을 볼 수 있습니다.</p>
{ad()}
{table(["항목", "신고 병원", "중앙값"], rows, (1, 2))}
{chips([("분류 전체", "/category/")])}
"""
    write(path, layout(path, f"{mname} 비급여 가격 — 항목별 병원 가격 비교", f"{mname} 분류 비급여 항목 {len(items)}개의 병원급 의료기관 신고 병원 수와 가격 중앙값.", body, None, [("홈", "/"), ("항목별 가격", "/category/"), (mname, path)]), "0.6")

def page_category_index(cats):
    rows = [[f'<a href="/category/{m}/">{esc(n)}</a>', f"{len(its):,}개", f"{sum(len(x.rows) for x in its):,}건"] for m, n, its in cats]
    body = f"""
<div class="page-head"><h1>비급여 항목 분류별 가격</h1><p>병원급 의료기관 신고 · {ymd(META['latest'])} 기준</p></div>
<p class="lead">비급여 진료비를 분류별로 모았습니다. 분류를 눌러 항목을 고르면 병원별 가격 비교를 볼 수 있습니다. 가장 많이 찾는 도수치료, MRI, 상급병실(1인실), 진단서 발급비용은 아래 바로가기를 이용하세요.</p>
{chips([("도수치료", "/item/도수치료/"), ("MRI 무릎", "/item/MRI-근골격계-슬관절-일반/"), ("1인실 병실료", "/item/상급병실료-1인실/"), ("일반 진단서", "/item/진단서-일반/"), ("체외충격파", "/item/체외충격파치료-근골격계질환/")])}
{ad()}
{table(["분류", "항목 수", "병원×항목 신고"], rows, (1, 2))}
"""
    write("/category/", layout("/category/", "비급여 항목 분류별 가격 비교", "병원급 의료기관 비급여 진료비를 분류별로 정리했습니다. 도수치료·MRI·상급병실료·진단서 발급비용 등 항목별 병원 가격 비교.", body, None, [("홈", "/"), ("항목별 가격", "/category/")]), "0.8")

def region_table(hlist, popular):
    rows = []
    for h in sorted(hlist, key=lambda x: -len(x.rows))[:300]:
        cr = {ITEM_CODE[i].code: (mn, mx) for i, mn, mx in h.rows if ITEM_CODE[i].code in popular}
        row = [hlink(h), esc(h.cl)]
        for c in popular: row.append(rng(*cr[c]) if c in cr else "-")
        rows.append(row)
    return table(["병원", "종별"] + [POPLBL[c] for c in popular], rows, tuple(range(2, 2 + len(popular))))

def page_region(sido, sgg, hl):
    path = f"/region/{sido}/{sgg}/"
    place = f"{sido} {sgg}"
    pc = ["MX1220000", "ABZ010001", "PDZ010000"]
    body = f"""
<div class="page-head"><h1>{esc(place)} 병원 비급여 가격 — 병원 {len(hl):,}곳</h1><p>병원급 의료기관 신고 가격 · {ymd(META['latest'])} 기준</p></div>
<p class="lead">{esc(place)}의 병원급 의료기관 {len(hl):,}곳이 신고한 비급여 가격입니다. 병원명을 누르면 전체 가격표와 전국 중앙값 대비 비교를 볼 수 있고, 아래 표에는 도수치료·1인실·진단서 가격을 먼저 보여 드립니다.</p>
{ad()}
{region_table(hl, pc)}
{chips([(f"{sido} 전체", f"/region/{sido}/"), ("지역 전체", "/region/")])}
"""
    write(path, layout(path, f"{place} 병원 비급여 가격 비교 — 도수치료·1인실·진단서 ({len(hl)}곳)", f"{place} 병원급 의료기관 {len(hl)}곳의 비급여 가격. 도수치료·상급병실 1인실·진단서 발급비용을 병원별로 비교.", body, None, [("홈", "/"), ("지역", "/region/"), (sido, f"/region/{sido}/"), (sgg, path)]), "0.6")

def page_sido(sido, hl, sggs):
    path = f"/region/{sido}/"
    rows = [[f'<a href="/region/{sido}/{s}/">{esc(s)}</a>', f"{n:,}곳"] for s, n in sorted(sggs.items(), key=lambda x: -x[1])]
    body = f"""
<div class="page-head"><h1>{esc(sido)} 병원 비급여 가격 — 병원 {len(hl):,}곳</h1><p>병원급 의료기관 신고 가격</p></div>
<p class="lead">{esc(sido)}의 병원급 의료기관 {len(hl):,}곳이 신고한 비급여 가격입니다. 시군구를 고르거나 항목별 {esc(sido)} 가격을 확인하세요.</p>
{ad()}
{chips([("도수치료 " + sido, f"/item/도수치료/{sido}/"), ("1인실 " + sido, f"/item/상급병실료-1인실/{sido}/"), ("진단서 " + sido, f"/item/진단서-일반/{sido}/")])}
{table(["시군구", "병원 수"], rows, (1,))}
"""
    write(path, layout(path, f"{sido} 병원 비급여 가격 비교 — 시군구별 병원 {len(hl)}곳", f"{sido} 병원급 의료기관 {len(hl)}곳의 비급여 가격. 시군구별 병원과 도수치료·1인실·진단서 가격 비교.", body, None, [("홈", "/"), ("지역", "/region/"), (sido, path)]), "0.7")

def page_region_index(sidos):
    rows = [[f'<a href="/region/{s}/">{esc(s)}</a>', f"{n:,}곳"] for s, n in sidos]
    body = f"""
<div class="page-head"><h1>지역별 병원 비급여 가격</h1><p>시도 · 시군구별 병원급 의료기관</p></div>
<p class="lead">지역을 골라 병원급 의료기관의 비급여 가격을 비교하세요.</p>
{ad()}
{table(["시도", "병원 수"], rows, (1,))}
"""
    write("/region/", layout("/region/", "지역별 병원 비급여 가격 비교", "시도·시군구별 병원급 의료기관 비급여 가격 비교.", body, None, [("홈", "/"), ("지역", "/region/")]), "0.7")

def page_hospital_index(hs):
    top = sorted(hs, key=lambda h: -len(h.rows))[:150]
    rows = [[f'<a href="/hospital/{h.slug}/">{esc(h.name)}</a>', esc(h.cl), f"{esc(h.sido)} {esc(h.sgg)}", f"{len(h.rows):,}개"] for h in top]
    body = f"""
<div class="page-head"><h1>병원 비급여 가격표</h1><p>병원급 의료기관 {len(hs):,}곳</p></div>
<p class="lead">병원급 의료기관 {len(hs):,}곳의 비급여 가격표입니다. 병원 이름은 위 검색창으로 찾거나 <a href="/region/">지역별</a>로 고르세요. 아래는 신고 항목이 많은 병원입니다.</p>
{ad()}
{table(["병원", "종별", "지역", "신고 항목"], rows, (3,))}
"""
    write("/hospital/", layout("/hospital/", "병원 비급여 가격표 — 병원급 의료기관", f"병원급 의료기관 {len(hs):,}곳의 비급여 가격표. 병원별 도수치료·MRI·상급병실료 가격과 전국 중앙값 비교.", body, None, [("홈", "/"), ("병원", "/hospital/")]), "0.7")

def page_home(hs, ITEMS, meta):
    pop = [("MX1220000", "💆", "도수치료"), ("HE1200000", "🧲", "MRI 무릎"), ("ABZ010001", "🛏️", "1인실 병실료"), ("ABZ020001", "🛏️", "2인실 병실료"), ("PDZ010000", "📄", "일반 진단서"),
           ("SZ0840000", "⚡", "체외충격파"), ("2Z9610001", "👁️", "라식"), ("2Z9620001", "👁️", "라섹"), ("UB0010051", "🦷", "임플란트(지르코니아)")]
    code2 = {i.code: i for i in ITEMS}
    cards = ""
    for c, ic, lb in pop:
        it = code2.get(c)
        if it and len(it.rows) >= MIN_ITEM_H:
            cards += f'<a class="card" href="/item/{it.slug}/"><b>{ic} {lb}</b><span>병원 {len(it.rows):,}곳 · 중앙값 {won(it.med)}원</span></a>'
        elif it:
            cards += f'<a class="card" href="/item/{it.slug}/"><b>{ic} {lb}</b><span>병원 {len(it.rows):,}곳 신고</span></a>'
    body = f"""
<div class="hero"><h1>🏥 병원 비급여 진료비 비교</h1><p>도수치료·MRI·1인실·진단서·라식 가격을 병원급 의료기관 {len(hs):,}곳 신고 자료로 비교합니다.</p>
<div class="search-box"><input id="q" type="search" placeholder="병원 이름 또는 항목을 입력하세요 (예: 서울대학교병원, 도수치료)" autocomplete="off"><div class="sr-list" id="sr"></div></div></div>
{ad()}
<h2 class="group-title">🔥 많이 찾는 항목</h2>
<div class="card-grid">{cards}</div>
<h2 class="group-title">🔎 둘러보기</h2>
<div class="card-grid">
<a class="card" href="/category/"><b>항목 분류별 가격</b><span>{len(set(i.mcode for i in ITEMS))}개 분류 · 항목 {len(ITEMS):,}개</span></a>
<a class="card" href="/region/"><b>지역별 병원</b><span>시도·시군구별 가격 비교</span></a>
<a class="card" href="/hospital/"><b>병원별 가격표</b><span>병원 {len(hs):,}곳</span></a>
</div>
<p class="lead">우아진료비는 건강보험심사평가원 「비급여진료비정보서비스」의 병원급 의료기관(상급종합·종합병원·병원·요양병원·한방병원·치과병원·정신병원) 신고 자료를 병원별·항목별·지역별로 정리했습니다. <b>동네 의원은 이 자료에 포함되지 않습니다.</b> 가격은 병원이 신고한 최저~최고 금액이며 {ymd(meta['latest'])} 기준입니다. 자세한 내용은 <a href="/about/">데이터 설명</a>을 참고하세요.</p>
<script src="/assets/js/search.js"></script>
"""
    faq = [("비급여란 무엇인가요?", "건강보험이 적용되지 않아 환자가 전액 부담하는 진료·검사·시술입니다. 가격은 병원이 정해 건강보험심사평가원에 신고합니다."),
           ("동네 병원(의원) 가격도 볼 수 있나요?", "이 사이트는 병원급 이상 의료기관(약 4천 곳)의 공개 자료를 사용하며 의원급은 포함하지 않습니다. 의원 가격은 건강보험심사평가원 ‘건강e음’에서 확인할 수 있습니다."),
           ("가격은 정확한가요?", "병원이 신고한 최저~최고 금액이며 실제 청구액은 환자 상태·재료·시술 범위에 따라 달라질 수 있습니다. 방문 전 병원에 확인하세요.")]
    write("/", layout("/", "우아진료비 — 병원 비급여 진료비 비교 (도수치료·MRI·1인실·진단서)", "병원급 의료기관 비급여 가격 비교. 도수치료·MRI·상급병실료·진단서·라식 가격을 병원별·지역별로 확인하세요(건강보험심사평가원 신고 자료).", body, faq), "1.0")

def page_about(meta):
    body = f"""
<div class="page-head"><h1>데이터 설명</h1><p>어떤 자료이고 무엇이 빠져 있는지</p></div>
<h2 class="group-title">📚 출처</h2>
<p class="lead">건강보험심사평가원 「비급여진료비정보서비스」(공공데이터포털, 공공누리 제1유형 출처표시). 의료기관이 신고한 비급여 항목별 최저·최고 금액이며 이 사이트의 기준일은 {ymd(meta['latest'])}(자료 내 최신 적용일)입니다.</p>
<h2 class="group-title">⚠️ 범위와 한계</h2>
<p class="lead">① <b>병원급 이상 의료기관만</b> 포함합니다(상급종합 47, 종합병원 329, 병원 1,350, 요양병원 1,207, 한방병원 578, 치과병원 235, 정신병원 253곳, 합계 {meta['hospitals']:,}곳). 동네 의원(치과의원·피부과·안과의원 등)은 이 API에 포함되지 않아 임플란트·라식처럼 의원에서 많이 하는 항목은 신고 병원 수가 적습니다. ② 가격은 병원이 신고한 <b>최저~최고</b> 범위이며 대표 가격은 두 값의 중간값으로 계산했습니다. ③ 같은 이름의 항목도 재료·장비·시술 범위가 달라 직접 비교가 어려울 수 있습니다. ④ 가격이 0원인 항목은 통계에서 제외했습니다. ⑤ 병원 주소·전화번호는 이 자료에 없어 병원 공식 비급여 가격 페이지 링크를 제공합니다. 의료 조언이 아니며 진료·시술 결정 전 병원에 확인하세요.</p>
<h2 class="group-title">🧮 통계 계산</h2>
<p class="lead">항목별 중앙값·평균·분포는 병원급 신고 가격의 대표 가격(최저·최고 중간값)으로 계산합니다. 병원 페이지의 ‘전국 중앙값 대비’는 신고 병원 10곳 이상인 항목만 비교합니다.</p>
<h2 class="group-title">📬 문의·정정</h2>
<p class="lead">오류 제보와 정정 요청은 <a href="mailto:ingmaster83@gmail.com">ingmaster83@gmail.com</a> 으로 보내 주세요.</p>
"""
    write("/about/", layout("/about/", "데이터 설명 — 출처와 한계", "우아진료비가 사용하는 건강보험심사평가원 비급여 자료의 출처, 병원급 한정 범위, 가격 계산 방식과 한계.", body, None, [("홈", "/"), ("데이터 설명", "/about/")]), "0.5")

def page_privacy():
    body = """
<div class="page-head"><h1>개인정보처리방침</h1></div>
<p class="lead">우아진료비(wooajinryo.wooahouse.com, 이하 “서비스”)는 회원가입·로그인을 요구하지 않으며 이용자의 개인정보를 직접 수집하지 않습니다.</p>
<h3>자동 수집 정보</h3><p class="lead">서비스 개선을 위해 Google Analytics로 방문자 수·페이지뷰 등 익명 통계를 수집하며, Google AdSense와 쿠팡 파트너스는 맞춤 광고를 위해 쿠키를 사용할 수 있습니다. 쿠키는 브라우저 설정에서 비활성화할 수 있습니다. (<a href="https://policies.google.com/privacy">Google 개인정보처리방침</a>, <a href="https://policies.google.com/technologies/ads">Google 광고 정책</a>)</p>
<h3>공공데이터</h3><p class="lead">서비스는 건강보험심사평가원이 공개한 의료기관의 비급여 가격 신고 자료만 사용하며 환자 개인정보는 포함하지 않습니다.</p>
<h3>쿠팡 파트너스</h3><p class="lead">일부 페이지에는 쿠팡 파트너스 활동의 일환으로 광고가 포함되어 있으며 이에 따른 수수료를 제공받을 수 있습니다.</p>
<h3>문의</h3><p class="lead"><a href="mailto:ingmaster83@gmail.com">ingmaster83@gmail.com</a></p>
<p class="note">최종 수정일: 2026년 10월 19일</p>
"""
    write("/privacy/", layout("/privacy/", "개인정보처리방침", "우아진료비 개인정보처리방침", body, None, [("홈", "/"), ("개인정보처리방침", "/privacy/")]), sitemap=False)

def make_og():
    f = ROOT / "assets" / "og-image.png"
    if f.exists(): return
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return
    im = Image.new("RGB", (1200, 630), (29, 78, 216))
    dr = ImageDraw.Draw(im)
    def font(sz):
        for n in ("malgunbd.ttf", "malgun.ttf", "NanumGothicBold.ttf"):
            try: return ImageFont.truetype(n, sz)
            except Exception: pass
        return ImageFont.load_default()
    dr.rounded_rectangle((90, 90, 1110, 540), 40, fill=(255, 255, 255))
    dr.text((150, 150), "우아진료비", font=font(110), fill=(30, 58, 138))
    dr.text((150, 300), "병원 비급여 가격 비교", font=font(56), fill=(31, 41, 55))
    dr.text((150, 380), "도수치료 · MRI · 1인실 · 진단서", font=font(52), fill=(31, 41, 55))
    dr.text((150, 470), "wooajinryo.wooahouse.com", font=font(34), fill=(107, 114, 128))
    im.save(f)

# ───────────────────────── 실행 ─────────────────────────
META = {}
DUPT = set()
ITEMS_BY_M = {}
ITEM_CODE = []
POPLBL = {"MX1220000": "도수치료", "ABZ010001": "1인실", "PDZ010000": "일반 진단서"}

def main():
    global META, ITEMS_BY_M, ITEM_CODE
    t0 = time.time()
    make_og()
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    meta, hs, its = load()
    META = meta; ITEM_CODE = its
    DUPT.update(k for k, v in collections.Counter((h.name, h.sido, h.sgg) for h in hs).items() if v > 1)
    for o in its: ITEMS_BY_M.setdefault(o.mcode, []).append(o)
    for m in ITEMS_BY_M: ITEMS_BY_M[m].sort(key=lambda x: -len(x.rows))
    # 정적 자산 + 검색 인덱스 + 네이버 확인 파일
    shutil.copytree(ROOT / "assets", OUT / "assets", dirs_exist_ok=True)
    for nf in ROOT.glob("naver*.html"): shutil.copy(nf, OUT / nf.name)
    sidx = [["i", o.short, o.slug, len(o.rows)] for o in its if len(o.rows) >= MIN_ITEM_H] + [["h", h.name, h.slug, h.cl, h.sido + " " + h.sgg] for h in hs if len(h.rows) >= MIN_HOSP_ITEMS]
    (OUT / "assets" / "search.json").write_text(json.dumps(sidx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # 항목×시도 대상
    sido_pages = set()
    for o in its:
        if len(o.rows) < MIN_ITEM_SIDO_H or not o.med: continue
        cnt = collections.Counter(hs[h].sido for h, mn, mx in o.rows if mx > 0)
        for s, n in cnt.items():
            if n >= MIN_SIDO_N: sido_pages.add((o.i, s))
    n_items = 0
    for o in its:
        if len(o.rows) >= MIN_ITEM_H:
            page_item(o, hs, sido_pages); n_items += 1
    for oi, s in sorted(sido_pages): page_item_sido(its[oi], s, hs)
    hosp_pages = [h for h in hs if len(h.rows) >= MIN_HOSP_ITEMS]
    for h in hosp_pages: page_hospital(h, its)
    cats = []
    for m, lst in ITEMS_BY_M.items():
        page_category(m, lst); cats.append((m, lst[0].mname, lst))
    page_category_index(sorted(cats, key=lambda c: -sum(len(x.rows) for x in c[2])))
    by_sido = collections.defaultdict(list); by_sgg = collections.defaultdict(list)
    for h in hosp_pages:
        by_sido[h.sido].append(h); by_sgg[(h.sido, h.sgg)].append(h)
    for (s, g), lst in by_sgg.items(): page_region(s, g, lst)
    for s, lst in by_sido.items():
        page_sido(s, lst, collections.Counter(h.sgg for h in lst))
    page_region_index(sorted(((s, len(l)) for s, l in by_sido.items()), key=lambda x: -x[1]))
    page_hospital_index(hosp_pages)
    page_home(hs, its, meta); page_about(meta); page_privacy()
    # 사이트맵 등
    today = time.strftime("%Y-%m-%d")
    chunks = [WRITTEN[i:i + 40000] for i in range(0, len(WRITTEN), 40000)]
    for n, ch in enumerate(chunks, 1):
        urls = "".join("<url><loc>%s%s</loc><lastmod>%s</lastmod><priority>%s</priority></url>" % (BASE, q(p), today, pr) for p, pr in ch)
        (OUT / ("sitemap-%d.xml" % n)).write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>\n' % urls, encoding="utf-8")
    idx = "".join("<sitemap><loc>%s/sitemap-%d.xml</loc><lastmod>%s</lastmod></sitemap>" % (BASE, n, today) for n in range(1, len(chunks) + 1))
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</sitemapindex>\n' % idx, encoding="utf-8")
    (OUT / "robots.txt").write_text("User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % BASE, encoding="utf-8")
    (OUT / "CNAME").write_text("wooajinryo.wooahouse.com\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    nf = layout("/404.html", "페이지를 찾을 수 없습니다", "요청한 페이지를 찾을 수 없습니다.", '<div class="page-head"><h1>페이지를 찾을 수 없습니다</h1><p>주소가 바뀌었거나 데이터 갱신으로 사라진 병원일 수 있어요.</p></div><div class="chips"><a class="chip" href="/">홈에서 검색</a><a class="chip" href="/category/">항목별 가격</a></div>', None, None, noindex=True)
    (OUT / "404.html").write_text(nf, encoding="utf-8")
    print("items", n_items, "item×sido", len(sido_pages), "hospitals", len(hosp_pages), "pages", len(WRITTEN), "elapsed", round(time.time() - t0), "s")

if __name__ == "__main__":
    main()
