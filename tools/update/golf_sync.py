"""골프 허브 '관련 대회 · 랭킹' 카드 3개(data/la28-ranking-details.json)를 IGF 올림픽 골프 랭킹(data/igf-golf-rankings.json)으로 다시 만든다.

refresh.yml의 문서 재생성 단계에서 부른다. 랭킹 파일은 update-igf-rankings.cjs가 매일 받는다.
IGF 트래커의 OGR 순번은 이미 국가 상한(15위 안 최대 4명, 그 밖은 국가당 2명)을 적용한 올림픽 순번이라 60위까지가 지금 기준 출전권이다.
- 남녀 개인: OGR 1~60위를 칠한다 (15위 안은 '15위 이내'). 기본 화면 20위 (60명 1배수 상한 20).
- 혼성 단체(OMTR): 남녀 모두 60위 안에 선수가 있는 국가를 남녀 최고 OGR 순위의 합으로 줄 세운 예상. 개최국 미국 포함 16팀.
파일이 없으면 기존 카드(Totallympics)를 그대로 둔다.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = 'https://rankings.igfdigital.com/rankings'


def main():
    data = ROOT / 'data'
    src = data / 'igf-golf-rankings.json'
    if not src.exists():
        print('golf cards: IGF file missing, skipped')
        return
    doc = json.loads(src.read_text(encoding='utf-8'))
    nocs = json.loads((data / 'nocs.json').read_text(encoding='utf-8'))['NOCS']
    kp = data / 'golf-korean-names.json'
    ko = json.loads(kp.read_text(encoding='utf-8')) if kp.exists() else {}
    country = lambda c: (nocs.get(c) or [c])[0]
    day = doc['asOf']
    base = dict(sport='골프', sportSlug='golf', icon='⛳', page='olgolf.html', source=SRC, updated=day, oqr={'statusCol': True})
    cards, best = [], {}
    for key, label, en in [('men', '남자 개인', "Men's Individual"), ('women', '여자 개인', "Women's Individual")]:
        rows = []
        for r in doc[key]:
            n, k = r['noc'], int(r['rank'])
            x = dict(rank=str(k), name=ko.get(r['name'], r['name']) if n == 'KOR' else r['name'], noc=n, country=country(n),
                     score=f"{r['points']:.2f}", status='')
            if k <= 60:
                x.update(status='15위 이내 (예상)' if k <= 15 else '출전권 범위 (예상)', qual=True)
                best.setdefault(n, {}).setdefault(key, k)
            rows.append(x)
        cov = (f'IGF 올림픽 골프 랭킹 트래커 ({day}) · OGR 순번은 국가 상한(15위 안 최대 4명, 그 밖 국가당 2명)을 이미 적용한 올림픽 순번 · '
               '60위까지 지금 기준 출전권 · 60명 1배수 상한 20')
        cards.append(dict(base, name=f'IGF 올림픽 골프 랭킹(OGR) - {label}', originalName=f'Olympic Golf Ranking - {en}', scoreLabel='포인트',
                          korea=[x for x in rows if x['noc'] == 'KOR'], coverage=cov, show=20, rows=rows))
    teams = sorted(((v['men'] + v['women'], v['men'], v['women'], n) for n, v in best.items() if len(v) == 2))
    got = [t for t in teams[:16]]
    if not any(t[3] == 'USA' for t in got):
        usa = next((t for t in teams if t[3] == 'USA'), None)
        if usa:
            got = got[:15] + [usa]
    rows = []
    for i, (s, m, w, n) in enumerate(teams, 1):
        x = dict(rank=str(i), name=country(n), noc=n, country=country(n), score=f'{s} (남 {m} · 여 {w})', status='')
        if any(t[3] == n for t in got):
            x.update(status='개최국' if n == 'USA' and i > 16 else 'OMTR 16위 이내 (예상)', qual=True)
        rows.append(x)
    cards.append(dict(base, name='IGF 혼성 단체 랭킹(OMTR) 예상', originalName='Olympic Mixed Team Ranking (projection)', scoreLabel='순위 합',
                      korea=[x for x in rows if x['noc'] == 'KOR'],
                      coverage=(f'IGF OGR ({day})로 계산한 예상 · 남녀 모두 60위 안에 선수가 있는 국가를 남녀 최고 OGR 순위의 합으로 줄 세움 · '
                                '개최국 미국 포함 16팀 1배수'), show=16, rows=rows))
    path = data / 'la28-ranking-details.json'
    raw = path.read_text(encoding='utf-8')
    d = json.loads(raw)
    old = d['rankings']
    first = next((i for i, e in enumerate(old) if e.get('page') == 'olgolf.html'), len(old))
    at = sum(1 for e in old[:first] if e.get('page') != 'olgolf.html')
    rest = [e for e in old if e.get('page') != 'olgolf.html']
    d['rankings'] = rest[:at] + cards + rest[at:]
    d['rankingCount'] = len(d['rankings'])
    d['rowCount'] = sum(len(e.get('rows', [])) for e in d['rankings'])
    d['koreaRowCount'] = sum(len(e.get('korea', [])) for e in d['rankings'])
    new = json.dumps(d, ensure_ascii=False, separators=(',', ':')) + ('\n' if raw.endswith('\n') else '')
    if new != raw:
        path.write_text(new, encoding='utf-8')
    print(f'golf cards: {len(cards)} ({day}, 남 {len(doc["men"])} · 여 {len(doc["women"])})')


if __name__ == '__main__':
    main()
