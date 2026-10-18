# 우아진료비 생성 스크립트

건강보험심사평가원 「비급여진료비정보서비스」(data.go.kr, `apis.data.go.kr/B551182/nonPaymentDamtInfoService`) → 정적 사이트.

1. `python scripts/fetch_npay.py` — 병원×항목 가격(`getNonPaymentItemHospList2`, 약 19.4만 건)과 항목 코드표(943개) 전량 수집 → `data/raw/`(gitignore). 약 20분. 키는 `DATA_GO_KR_API_KEY` 또는 `../hosppass/.env`.
2. `python scripts/build_data.py` — `_data/npay.json.gz`(약 0.9MB, 커밋 대상).
3. `python scripts/build_site.py` — `_site/` 생성(약 10초, 1만 페이지). 배포는 GitHub Actions(`deploy.yml`)가 `_data`만으로 빌드.

- **병원급 이상(3,999곳)만 포함 — 의원급은 이 API에 없음.** 임플란트·라식 등 의원 중심 항목은 신고 병원이 적다.
- 점검: `check_site.py`(링크·중복·JSON-LD), `peek.py <경로>`(본문 텍스트).
- 갱신: 심평원 자료 갱신 시(연 1~2회, 적용일 기준) 1→2 재실행 후 커밋·푸시.
