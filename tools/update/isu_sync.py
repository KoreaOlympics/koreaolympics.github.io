"""쇼트트랙 허브 '관련 대회 · 랭킹' 카드(data/la28-ranking-details.json)를 ISU 월드 스탠딩(data/isu-standings.json)으로 만든다.

refresh.yml의 문서 재생성 단계에서 부른다. 스탠딩 파일은 update-isu-standings.cjs가 매일 받는다.
2030 예선 규정은 아직 없어 이번 시즌 월드투어 순위를 참고로 싣는다. 연초록은 2026 방식(세부종목 32~36명, 국가당 3명 ·
계주 8팀 · 혼성 계주 12팀, 국가당 1팀)을 지금 순위에 그대로 적용했을 때의 범위다. 종합(크리스털 글로브)은 칠하지 않는다.
한글 이름은 동계 실시간 센터의 data/winter/names-ko.json을 쓴다. 파일이 없으면 카드를 만들지 않는다.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = 'wishorttrack.html'
SRC = 'https://isu-skating.com/en/short-track/world-standings/'
# (제목 패턴, 카드 이름, 원래 이름 꼬리, 표시 행, 칠하기: None | ('ind', 국가당) | ('team', 팀 수))
CARDS = [(r'Crystal Globe Classification Men', '종합 (크리스털 글로브) - 남자', 20, None),
         (r'Crystal Globe Classification Women', '종합 (크리스털 글로브) - 여자', 20, None)]
for g, gk in (('Men', '남자'), ('Women', '여자')):
    for dist in ('500 m', '1000 m', '1500 m'):
        CARDS.append((rf'by discipline {g} {dist.replace(" ", " ?")}\b', f'{dist.replace(" ", "")} - {gk}', 20, ('ind', 3)))
CARDS += [(r'by discipline Men Relay', '계주 5000m - 남자', 16, ('team', 8)),
          (r'by discipline Women Relay', '계주 3000m - 여자', 16, ('team', 8)),
          (r'by discipline Mixed', '혼성 계주 2000m', 20, ('team', 12))]


def main():
    data = ROOT / 'data'
    src = data / 'isu-standings.json'
    if not src.exists():
        print('shorttrack cards: ISU file missing, skipped')
        return
    doc = json.loads(src.read_text(encoding='utf-8'))
    st = (doc.get('sports') or {}).get('short-track') or {}
    tables = st.get('tables') or []
    if not tables:
        print('shorttrack cards: no tables, skipped')
        return
    nocs = json.loads((data / 'nocs.json').read_text(encoding='utf-8'))['NOCS']
    kp = data / 'winter' / 'names-ko.json'
    ko = json.loads(kp.read_text(encoding='utf-8')) if kp.exists() else {}
    country = lambda c: (nocs.get(c) or nocs.get(re.sub(r'\d$', '', c)) or [c])[0]
    day = doc['fetchedAt'][:10]
    season = re.search(r'\d{4}/\d{4}', ' '.join(t['title'] for t in tables))
    season = season.group(0) if season else ''
    cards = []
    for pat, label, show, rule in CARDS:
        t = next((t for t in tables if re.search(pat, t['title'], re.I)), None)
        if not t:
            continue
        rows, per = [], {}
        for r in t['rows']:
            n = r['noc']
            x = dict(rank=str(r['rank']), name=ko.get(r['name'], r['name']) if n == 'KOR' else r['name'], noc=n,
                     country=country(n), score=f"{r['total']:,}", status='')
            if rule:
                kind, k = rule
                base = re.sub(r'\d$', '', n)
                per[base] = per.get(base, 0) + 1
                taken = sum(1 for y in rows if y.get('qual'))
                if per[base] > (3 if kind == 'ind' else 1):
                    x['status'] = '국가 상한 초과'
                elif kind == 'ind' or taken < k:
                    x.update(status='출전권 범위 (2026 방식)', qual=True)
            rows.append(x)
        if rule:
            cov = (f'ISU 월드투어 {season} 순위 ({day} 조회) · 2030 예선 규정 발표 전 · 연초록은 2026 방식 참고 범위 ('
                   + ('세부종목 32~36명, 국가당 3명' if rule[0] == 'ind' else f'{rule[1]}팀, 국가당 1팀') + ')')
        else:
            cov = f'ISU 크리스털 글로브 {season} 종합 순위 ({day} 조회) · 올림픽 출전권과 무관'
        cards.append(dict(sport='쇼트트랙', sportSlug='shorttrack', icon='⛸️', page=PAGE, source=t.get('url') or SRC, updated=day,
                          name=f'ISU 쇼트트랙 월드투어 {label}', originalName=t['title'], scoreLabel='포인트',
                          oqr={'statusCol': bool(rule)}, coverage=cov, show=show,
                          korea=[x for x in rows if x['noc'] == 'KOR'], rows=rows))
    path = data / 'la28-ranking-details.json'
    raw = path.read_text(encoding='utf-8')
    d = json.loads(raw)
    old = d['rankings']
    first = next((i for i, e in enumerate(old) if e.get('page') == PAGE), len(old))
    at = sum(1 for e in old[:first] if e.get('page') != PAGE)
    rest = [e for e in old if e.get('page') != PAGE]
    d['rankings'] = rest[:at] + cards + rest[at:]
    d['rankingCount'] = len(d['rankings'])
    d['rowCount'] = sum(len(e.get('rows', [])) for e in d['rankings'])
    d['koreaRowCount'] = sum(len(e.get('korea', [])) for e in d['rankings'])
    new = json.dumps(d, ensure_ascii=False, separators=(',', ':')) + ('\n' if raw.endswith('\n') else '')
    if new != raw:
        path.write_text(new, encoding='utf-8')
    print(f'shorttrack cards: {len(cards)} ({day}, {season})')


if __name__ == '__main__':
    main()
