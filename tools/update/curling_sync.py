"""컬링 허브 '관련 대회 · 랭킹' 카드(data/la28-ranking-details.json)를 세계컬링 협회 랭킹(data/curling-rankings.json)으로 만든다.

협회 랭킹은 시즌이 끝난 뒤 한 해에 한 번 바뀌고, 사이트가 스크립트로만 그려져 컨테이너에서 받을 수 없다. 그래서 브라우저로 읽은
상위 20개를 data/curling-rankings.json에 적어 두고, 새 시즌 랭킹이 나오면 그 파일만 고친다.
올림픽 출전권은 협회 랭킹이 아니라 세계선수권 성적(올림픽 예선 포인트)으로 정해져서 연초록은 칠하지 않는다.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = 'wicurling.html'
EXTRA = {'SCO': '스코틀랜드', 'ENG': '잉글랜드', 'WAL': '웨일스'}
CARDS = [('women', '여자'), ('men', '남자'), ('mixed_doubles', '믹스더블')]


def main():
    data = ROOT / 'data'
    src = json.loads((data / 'curling-rankings.json').read_text(encoding='utf-8'))
    nocs = json.loads((data / 'nocs.json').read_text(encoding='utf-8'))['NOCS']
    name = lambda c: EXTRA.get(c) or (nocs.get(c) or [c])[0]
    cov = (f"세계컬링 협회 랭킹 ({src['asOf']} 기준, 시즌 종료 후 연 1회 갱신) · 올림픽 출전권과 무관: "
           '2026 방식이면 직전 두 해 세계선수권 성적으로 7팀, 예선대회로 2팀, 개최국 1팀 (종목당 10팀)')
    cards = []
    for key, label in CARDS:
        rows = [dict(rank=str(r['rank']), name=name(r['noc']), noc=r['noc'], country=name(r['noc']),
                     score=r['score'], status='') for r in src['types'][key]]
        cards.append(dict(sport='컬링', sportSlug='curling', icon='🥌', page=PAGE, source=src['source'], updated=src['asOf'],
                          name=f'세계컬링 협회 랭킹 {label}', originalName=f"World Curling Association Rankings {key.replace('_', ' ').title()}",
                          scoreLabel='점수', oqr={'statusCol': False}, coverage=cov, show=20,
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
    print(f'curling cards: {len(cards)} ({src["asOf"]})')


if __name__ == '__main__':
    main()
