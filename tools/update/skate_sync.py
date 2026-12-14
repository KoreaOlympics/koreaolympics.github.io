"""스케이트보딩 허브 '관련 대회 · 랭킹' 카드 4개(data/la28-ranking-details.json)를 WSR(data/wsr-rankings.json)로 다시 만든다.

refresh.yml의 문서 재생성 단계에서 부른다. 랭킹 파일은 update-wsr-rankings.cjs가 매일 받는다.
LA28 규정(세부종목 22명)을 지금 WSR에 적용한 예상: 국가당 3명까지 위에서부터 20명, 그중 대표가 없는 대륙(5개)은
대륙 최상위 선수가 20명 안의 마지막 랭킹 자리를 대신한다. 개최국 미국이 20명 안에 없으면 미국 최상위 1명을 더한다.
4번째 이상 같은 나라 선수는 'NOC 제한'으로 기본 화면에서 가린다. 보편성 1명은 반영하지 않는다.
파일이 없으면 기존 카드(Totallympics)를 그대로 둔다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tt_sync import continent, CONT_KO  # noqa: E402

EVENTS = [('men_park', '남자 Park', "Men's Park"), ('men_street', '남자 Street', "Men's Street"),
          ('women_park', '여자 Park', "Women's Park"), ('women_street', '여자 Street', "Women's Street")]


def project(rows):
    seen, elig = {}, []
    for r in rows:
        seen[r['noc']] = seen.get(r['noc'], 0) + 1
        if seen[r['noc']] > 3:
            r['status'] = 'NOC 제한'
        else:
            elig.append(r)
    got = elig[:20]
    for c in ['Africa', 'America', 'Asia', 'Europe', 'Oceania']:
        if any(continent(x['noc']) == c for x in got):
            continue
        best = next((x for x in elig[20:] if continent(x['noc']) == c), None)
        if best:
            drop = next(x for x in reversed(got) if not x.get('status'))
            got.remove(drop)
            best['status'] = f'대륙 보장 · {CONT_KO[c]} (예상)'
            got.append(best)
    for x in got:
        x.setdefault('status', '랭킹 쿼터 (예상)')
        x['qual'] = True
    if not any(x['noc'] == 'USA' for x in got):
        h = next((x for x in elig if x['noc'] == 'USA'), None)
        if h:
            h.update(status='개최국 (예상)', qual=True)
    for x in rows:
        x.setdefault('status', '')


def main():
    data = ROOT / 'data'
    src = data / 'wsr-rankings.json'
    if not src.exists():
        print('skate cards: WSR file missing, skipped')
        return
    doc = json.loads(src.read_text(encoding='utf-8'))
    nocs = json.loads((data / 'nocs.json').read_text(encoding='utf-8'))['NOCS']
    kp = data / 'skate-korean-names.json'
    ko = json.loads(kp.read_text(encoding='utf-8')) if kp.exists() else {}
    country = lambda c: (nocs.get(c) or [c])[0]
    day = doc['fetchedAt'][:10]
    cards = []
    for key, label, en in EVENTS:
        rows = [dict(rank=str(r['rank']), name=ko.get(r['name'], r['name']) if r['noc'] == 'KOR' else r['name'], noc=r['noc'],
                     country=country(r['noc']), score=f"{r['points']:,}") for r in doc['events'][key]]
        project(rows)
        cards.append(dict(sport='스케이트보딩', sportSlug='skateboard', icon='🛹', page='olskateboard.html',
                          name=f'World Skateboarding Ranking - {label}', originalName=f'World Skateboarding Ranking - {en}',
                          source=doc['source'], updated=day, scoreLabel='포인트', oqr={'statusCol': True},
                          coverage=(f'World Skate WSR ({day} 조회) · LA28 세부종목 22명 = WSR 20(국가당 3명, 대륙 보장 5 포함)·개최국 1·보편성 1 · '
                                    '지금 순위에 적용한 예상 · 보편성은 반영 안 함 · 22명 1배수 상한 20'),
                          korea=[x for x in rows if x['noc'] == 'KOR'], show=20, rows=rows))
    path = data / 'la28-ranking-details.json'
    raw = path.read_text(encoding='utf-8')
    d = json.loads(raw)
    old = d['rankings']
    first = next((i for i, e in enumerate(old) if e.get('page') == 'olskateboard.html'), len(old))
    at = sum(1 for e in old[:first] if e.get('page') != 'olskateboard.html')
    rest = [e for e in old if e.get('page') != 'olskateboard.html']
    d['rankings'] = rest[:at] + cards + rest[at:]
    d['rankingCount'] = len(d['rankings'])
    d['rowCount'] = sum(len(e.get('rows', [])) for e in d['rankings'])
    d['koreaRowCount'] = sum(len(e.get('korea', [])) for e in d['rankings'])
    new = json.dumps(d, ensure_ascii=False, separators=(',', ':')) + ('\n' if raw.endswith('\n') else '')
    if new != raw:
        path.write_text(new, encoding='utf-8')
    print(f'skate cards: {len(cards)} ({day}, ' + ' · '.join(f'{k} {len(doc["events"][k])}' for k, _, _ in EVENTS) + ')')


if __name__ == '__main__':
    main()
