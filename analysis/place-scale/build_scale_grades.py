# -*- coding: utf-8 -*-
"""B2 실험 결과 폴더에서 서비스가 읽을 규모 등급표(scale-grades.json)를 만든다.

무엇을 담나 — 장소 ID → 등급(3·2·1)뿐이다.
  검색건수 원본은 담지 않는다. 서비스는 "얼마나 검색됐나"를 몰라야 한다 — 점수에 섞일 길을 아예 끊는다.
  등급이 없는 장소는 표에 없고, 서비스는 그것을 0(미상)으로 읽어 관문을 통과시킨다.

어디서 오나
  <run>/link_audit_<slug>.csv 의 used_for_grade=True 행 (이름 연결 감사를 통과해 등급에 쓰인 행)
  <run>/metadata.json 의 지역별 기준기간·CSV 해시
  등급 규칙은 search_rank_b2.py 와 같다 (상위 20% = 3 · 중간 40% = 2 · 하위 40% = 1 · 동률은 같은 등급).
  ⚠️ 규칙을 두 벌 두는 위험이 있어, 만든 등급을 <run>/exposure_<slug>.csv 의 scale_grade 와 대조해 하나라도 다르면 멈춘다.

실행: python analysis/place-scale/build_scale_grades.py <run 폴더> [출력 경로] [--only slug,slug,...]
      출력 기본값은 <run 폴더>/scale-grades.json 이다. 서비스 리소스로 옮기는 것은 별도 결정이다.
      --only 는 판단 기준을 통과한 지역만 표에 넣을 때 쓴다. 빠진 지역은 서비스에서 전부 미상 = 관문 열림.
"""
import csv, io, json, math, os, sys
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8')
TOP, MID = 0.20, 0.60
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'yeosu', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
if '--only' in sys.argv:
    i = sys.argv.index('--only'); only = set(sys.argv[i + 1].split(',')); del sys.argv[i:i + 2]
    SLUGS = [s for s in SLUGS if s in only]

def grade_by_value(values):
    if not values: return {}
    vs = sorted(values.values(), reverse=True); n = len(vs)
    top_cut, mid_cut = vs[math.ceil(TOP * n) - 1], vs[math.ceil(MID * n) - 1]
    return {p: 3 if v >= top_cut else 2 if v >= mid_cut else 1 for p, v in values.items()}

run = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(run, 'scale-grades.json')
meta = json.load(io.open(os.path.join(run, 'metadata.json'), encoding='utf-8'))

doc = {'source': '한국관광 데이터랩 · 지역별 관광지 검색순위 (전체, 식음료·숙박 제외, 과거 12개월 검색건수)',
       'rule': '같은 시군구 안 검색건수 순위: 상위 20% = 3(대형) · 중간 40% = 2(중형) · 하위 40% = 1(소형) · 표에 없음 = 0(미상, 관문 보류)',
       'gate': '원래 장소 1 AND 후보 3 일 때만 후보 제외',
       'built_from_run': meta['run_id'], 'built_at': meta.get('finished'),
       'regions_included': SLUGS, 'regions': {}}
for slug in SLUGS:
    audit = os.path.join(run, f'link_audit_{slug}.csv')
    if not os.path.exists(audit):
        print(f'{slug:10s} 검색순위 없음 — 표에서 뺀다 (서비스에서는 전부 미상)'); continue
    values, names = {}, {}
    for r in csv.DictReader(io.open(audit, encoding='utf-8-sig')):
        if r['used_for_grade'] == 'True':
            values[r['place_id']] = int(r['search_count']); names[r['place_id']] = r['place_name']
    grades = grade_by_value(values)
    # 실험이 실제로 쓴 등급과 대조 — 규칙이 어긋나면 만들지 않는다
    mismatch = []
    for r in csv.DictReader(io.open(os.path.join(run, f'exposure_{slug}.csv'), encoding='utf-8-sig')):
        if r['scale_grade'] and int(r['scale_grade']) != grades.get(r['place_id'], 0):
            mismatch.append((r['place_name'], r['scale_grade'], grades.get(r['place_id'], 0)))
    if mismatch:
        sys.exit(f'{slug}: 실험 등급과 {len(mismatch)}곳이 다르다 — {mismatch[:5]}')
    info = meta['regions'][slug]['search_csv']
    doc['regions'][slug] = {'period': info['period'], 'csv_sha256': info['sha256'], 'csv_file': info['folder'],
                            'graded_places': len(grades),
                            'shares': {g: round(sum(v == g for v in grades.values()) / len(grades), 3) for g in (3, 2, 1)} if grades else {},
                            'grades': dict(sorted(grades.items()))}
    print(f'{slug:10s} 기간 {info["period"]} · 등급 있는 장소 {len(grades)} · 3/2/1 = '
          + ' / '.join(str(sum(v == g for v in grades.values())) for g in (3, 2, 1)))
json.dump(doc, io.open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'→ {out}')
