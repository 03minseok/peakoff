---
target: 코스 편집 화면 장소 추가(검색·대표 관광지)
total_score: 21
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 3
timestamp: 2026-09-13T16-30-39Z
slug: frontend-src-routes-coursepage-tsx
---
Method: dual-agent (A: a24c6a7ea2373b5bb · B: a849e7d307d7c9c3b)

Target: /course 장소 추가 영역 (검색창 + 검색 전 대표 관광지 목록) — frontend/src/routes/CoursePage.tsx:421-504

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|---|---|---|
| 1 | Visibility of System Status | 2 | 담은 순간 손가락 근처 변화는 회색 "담김" 한 단어. 입력마다 목록이 "불러오는 중…" 한 줄로 쪼그라듦 |
| 2 | Match System / Real World | 3 | 문구 자연스러움. "많이 찾는 곳이에요"가 인기순을 정직하게 말함 |
| 3 | User Control and Freedom | 2 | 잘못 담으면 위로 올라가 ✕. 지도 회색 점은 한 번 탭에 바로 담김 |
| 4 | Consistency and Standards | 2 | 지도는 같은 날 중복 담기 막고, 목록은 허용 |
| 5 | Error Prevention | 2 | 이름표 없는 지도 점 즉시 담기 (CourseMap.tsx:161-167) |
| 6 | Recognition Rather Than Recall | 2 | 추가 영역에 "몇 일차에 담기는지"가 없음. "담김"은 여행 전체 기준 |
| 7 | Flexibility and Efficiency | 2 | 검색 결과가 제목순 앞 20개로 잘림, 정확히 일치하는 이름 우선 없음 |
| 8 | Aesthetic and Minimalist Design | 3 | 차분함. 20줄이 모두 같은 무게 |
| 9 | Error Recovery | 1 | 결과 없음/오류가 막다른 길. 다시 시도·지역 한정 안내 없음 |
| 10 | Help and Documentation | 2 | 검색이 선택 지역 안에서만 된다는 말이 없음 |
| **Total** | | **21/40** | **Acceptable** |

## Design Specificity
LLM: 판단(인기순 정직 표기, 점수 비노출, 중복 허용+횟수 표시)은 PEAKOFF 고유. 모양은 범용 "이름+분류+추가" 목록.
Detector: CLI 0건(CoursePage.tsx, styles.ts, index.css). 오버레이 3건 모두 대상 밖(비활성 진단버튼 대비 4.0:1, body 타입 위계, dark-glow 오탐).

## Priority Issues
1. [P1] 모바일 첫 화면에 대표 관광지가 한 줄도 안 보이고 검색창 아래 절반이 sticky 막대 페이드에 덮임 (B 스크린샷, CoursePage.tsx:526-530)
2. [P1] 담기 피드백 약함 + 담기는 일차가 추가 영역에 없음 (:422, :486-497, :229-232), aria-live 없음, 추가 버튼 aria-label 없음
3. [P1] 검색 결과: 카탈로그(제목)순 앞 20개 무표시 절단, 정확 일치 우선 없음 (RegionCatalog.java:69-72) / 결과 없음 막다른 길 (:452-456) — 서버 수정 포함
4. [P2] 입력마다 기존 목록이 사라지고 "불러오는 중…"으로 대체 (:99, :443, :458)
5. [P2] 지도 회색 점 한 번 탭 즉시 담김, 목록과 중복 규칙 불일치 (CourseMap.tsx:160-167)

## Persona Red Flags
- Jordan: 20줄에 사진·설명 없음, 분류명만. 제주시 일정에서 성산일출봉 검색 실패 이유 모름
- Casey: 추가 버튼 50x36 (<44), 목록 내리면 일차 탭 사라짐, 지도 오탭 즉시 담김
- Sam: "추가, 버튼" ×20, 로딩/결과없음/담기 성공 모두 live 영역 없음

## Minor
- 일차 탭 overflow-x-auto (:286) — CLAUDE.md 6.5 금지 구조와 충돌
- sticky bottom-0 진단 막대 (:526) — "바닥 고정 막대 금지" 규칙과의 관계 확인 필요
- Enter 키 무반응, enterkeyhint 없음
- 공백만 입력 시 대표 목록은 오는데 "많이 찾는 곳" 안내가 숨음

## Questions
- 처음 보여주는 20곳이 인기 상위 = 가장 붐빌 곳. 진단에서 "발견"으로 뒤집기 위한 의도인가?
- 모바일에서 지도가 "담는 곳"이어야 하나, "보여주는 곳"이면 충분한가?
- 검색 실패 순간이 "지역을 잘못 골랐다"를 알려줄 유일한 기회 아닌가?
