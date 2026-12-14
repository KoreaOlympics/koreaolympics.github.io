"""탁구 허브 '관련 대회 · 랭킹' 카드 5개(data/la28-ranking-details.json)를 ITTF 세계랭킹(data/tabletennis-rankings.json)으로 다시 만든다.

refresh.yml의 문서 재생성 단계에서 차례로 부른다. 랭킹 파일은 update-racket-rankings.cjs가 매일 1~100위를 받는다
(rows = 1~20위, more = 21~100위). 계산은 LA28 탁구 예선 규정(ITTF, 2026판)을 지금 랭킹에 적용한 예상이다.

- 단식 (성별 64명, 국가당 최대 2명): 국가당 2명까지 남긴 순위. 그 안의 선수는 모두 출전권 범위로 칠한다 (상위 20).
- 복식·혼합복식 (16조, 국가당 1조 · 혼합복식은 세계 8위 안에 2조면 2조): 개최국 미국 1조, 대륙별 최고 1조(아프리카·아메리카·
  아시아·유럽·오세아니아), 나머지 10자리(세계 예선 4·세계랭킹 2·추가 4)를 랭킹 순으로. 두 나라가 섞인 조는 올림픽에 못 나가 가린다.
- 혼성 단체 랭킹은 자료원이 없어 카드를 만들지 않는다.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from update_fie_rankings import ZONES  # noqa: E402  (FIE 존 = 대륙, 아시아·오세아니아만 나눈다)

OCEANIA = set('AUS NZL FIJ PNG SAM SOL VAN TGA COK ASA GUM FSM KIR MHL NRU PLW TUV'.split())
CONT_KO = {'Africa': '아프리카', 'America': '아메리카', 'Asia': '아시아', 'Europe': '유럽', 'Oceania': '오세아니아'}
EXTRA = {'ENG': 'Europe', 'TGA': 'Oceania', 'COK': 'Oceania', 'GUM': 'Oceania', 'ASA': 'Oceania', 'PUR': 'America', 'HKG': 'Asia', 'MAC': 'Asia', 'TPE': 'Asia'}
EVENTS = [('ms', '남자 단식', "Men's Singles"), ('ws', '여자 단식', "Women's Singles"), ('md', '남자 복식', "Men's Doubles"),
          ('wd', '여자 복식', "Women's Doubles"), ('xd', '혼합복식', 'Mixed Doubles')]
KO_PATH = ROOT / 'data' / 'tt-korean-names.json'


def continent(noc):
    if noc in OCEANIA:
        return 'Oceania'
    z = EXTRA.get(noc) or ZONES.get(noc)
    return 'Asia' if z == 'Asia-Oceania' else z


def split(name):
    """'LIM Jonghoon' → ('LIM', 'Jonghoon') (대문자 낱말이 성)."""
    w = name.split()
    sur = [x for x in w if x.isupper() and len(x) > 1] or w[-1:]
    given = [x for x in w if x not in sur]
    return ' '.join(sur), ' '.join(given)


def cap(s):
    return ' '.join('-'.join(p.capitalize() for p in x.split('-')) for x in s.split())


def single_name(name, noc, ko):
    sur, given = split(name)
    if noc == 'KOR' and ko.get(f'{sur} {given}'):
        return ko[f'{sur} {given}']
    return f'{given} {cap(sur)}'.strip()


def pair_name(names):
    return '/'.join(cap(split(n)[0]) for n in names)


def pts(x):
    return ('%.3f' % float(x)).rstrip('0').rstrip('.')


def main():
    data = ROOT / 'data'
    src = data / 'tabletennis-rankings.json'
    if not src.exists():
        print('tt cards: ranking file missing, skipped')
        return
    doc = json.loads(src.read_text(encoding='utf-8'))
    nocs = json.loads((data / 'nocs.json').read_text(encoding='utf-8'))['NOCS']
    ko = json.loads(KO_PATH.read_text(encoding='utf-8')) if KO_PATH.exists() else {}
    country = lambda c: (nocs.get(c) or [c])[0]
    m = re.match(r'(\d+)/(\d+)/(\d+)', doc['events']['ms']['date'])
    day = f'{m.group(3)}-{int(m.group(1)):02}-{int(m.group(2)):02}' if m else doc['fetchedAt'][:10]
    cards = []
    for key, label, en in EVENTS:
        ev = doc['events'][key]
        raw = ev['rows'] + ev.get('more', [])
        deep = bool(ev.get('more'))
        base = dict(sport='탁구', sportSlug='tabletennis', icon='🏓', page='oltabletennis.html',
                    name=f'ITTF 세계랭킹 - {label}', originalName=f'ITTF World Ranking - {en}',
                    source='https://www.worldtabletennis.com/rankings', updated=day, scoreLabel='포인트', oqr={'statusCol': True})
        rows = []
        if key in ('ms', 'ws'):
            seen = {}
            for r in raw:
                n = r['noc']
                seen[n] = seen.get(n, 0) + 1
                x = dict(rank=str(r['rank']), name=single_name(r['names'][0], n, ko), noc=n, country=country(n), score=pts(r['points']))
                if seen[n] <= 2:
                    x.update(status='출전권 범위 (국가당 2명)', qual=True)
                else:
                    x['status'] = 'NOC 중복'
                rows.append(x)
            cov = (f'ITTF 세계랭킹 ({day}) · LA28 단식 64명 = 혼성 단체 출전국 32·대륙 21·세계랭킹 최대 10·보편성 1, 국가당 최대 2명 · '
                   '국가당 2명까지 남긴 상위 20은 모두 출전권 범위 · 64명 3배수가 넘어 1배수 상한 20')
            show = 20
        else:
            pairs = []
            for r in raw:
                n = r['noc']
                x = dict(rank=str(r['rank']), name=pair_name(r['names']), noc=n, country=country(n) if '/' not in n else n, score=pts(r['points']))
                pairs.append(x)
            ok = [x for x in pairs if '/' not in x['noc']]
            for x in pairs:
                if '/' in x['noc']:
                    x['status'] = '국가 혼합 (올림픽 불가)'
            top8 = [x['noc'] for x in ok if int(x['rank']) <= 8]
            lim = lambda n: 2 if key == 'xd' and top8.count(n) >= 2 else 1
            seen, elig = {}, []
            for x in ok:
                seen[x['noc']] = seen.get(x['noc'], 0) + 1
                if seen[x['noc']] > lim(x['noc']):
                    x['status'] = 'NOC 중복'
                else:
                    elig.append(x)
            got = []
            host = next((x for x in elig if x['noc'] == 'USA'), None)
            if host:
                host['status'] = '개최국'
                got.append(host)
            for c in ['Africa', 'America', 'Asia', 'Europe', 'Oceania']:
                b = next((x for x in elig if x not in got and continent(x['noc']) == c), None)
                if b:
                    b['status'] = f'{CONT_KO[c]} 1위 (예상)'
                    got.append(b)
            for x in elig:
                if len(got) >= 16:
                    break
                if x not in got:
                    x['status'] = '랭킹 순 (예상)'
                    got.append(x)
            for x in elig:
                if x in got:
                    x['qual'] = True
                else:
                    x.setdefault('status', '')
            rows = pairs
            two = ' · 혼합복식은 세계 8위 안에 2조면 2조' if key == 'xd' else ''
            cov = (f'ITTF 세계랭킹 ({day}) · LA28 16조 = 대륙 5·세계 예선 4·세계랭킹 2·개최국 1·추가 4, 국가당 1조{two} · '
                   '개최국·대륙별 최고 1조·나머지 랭킹 순으로 지금 순위에 적용한 예상 · 두 나라가 섞인 조는 가림 · 16조 1배수')
            show = 16
        cards.append(dict(base, korea=[x for x in rows if x['noc'] == 'KOR'], coverage=cov + ('' if deep else ' · 21위 밖 자료 없음'), show=show, rows=rows))
    path = data / 'la28-ranking-details.json'
    raw = path.read_text(encoding='utf-8')
    d = json.loads(raw)
    old = d['rankings']
    at = next((i for i, e in enumerate(old) if e.get('page') == 'oltabletennis.html'), len(old))
    rest = [e for e in old if e.get('page') != 'oltabletennis.html']
    at = sum(1 for e in old[:at] if e.get('page') != 'oltabletennis.html')
    d['rankings'] = rest[:at] + cards + rest[at:]
    d['rankingCount'] = len(d['rankings'])
    d['rowCount'] = sum(len(e.get('rows', [])) for e in d['rankings'])
    d['koreaRowCount'] = sum(len(e.get('korea', [])) for e in d['rankings'])
    new = json.dumps(d, ensure_ascii=False, separators=(',', ':')) + ('\n' if raw.endswith('\n') else '')
    if new != raw:
        path.write_text(new, encoding='utf-8')
    print(f'tt cards: {len(cards)}' + ('' if deep else ' (top 20 only)'))


if __name__ == '__main__':
    main()
