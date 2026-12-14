"""FIE 랭킹 갱신: 단체 공식 랭킹 6종(data/fie-team-ranking.json)과 개인 공식 랭킹 6종(data/fie-individual-ranking.json).

- 인자 없이: 두 랭킹을 읽어 검증한 뒤 저장 (하나가 실패해도 다른 하나는 저장). 매일 refresh.yml이 부른다.
- `sync`: 저장된 두 파일로 펜싱 허브 '관련 대회 · 랭킹' 카드 12개(data/la28-ranking-details.json)를 LA28 예선 규정에 맞춰
  다시 만든다 (지금 순위 기준 예상). refresh.yml의 문서 재생성 단계에서 차례로 부른다 (다른 갱신 도구와 동시에 쓰지 않게).
"""
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
BASE = 'https://fie.org/api/fie/'
# FIE continental zones, including the European federations ISR, TUR, GEO, ARM, AZE.
GROUPS = {
    'Asia-Oceania': 'AFG AUS BAN BRN BRU CAM CHN FIJ HKG INA IND IRI IRQ JOR JPN KAZ KGZ KOR KSA KUW LAO LBN MAC MAS MDV MGL MYA NEP NZL OMA PAK PHI PLE PNG PRK QAT SAM SGP SOL SRI SYR THA TJK TKM TLS TPE UAE UZB VAN VIE YEM',
    'Europe': 'ALB AND ARM AUT AZE BEL BIH BLR BUL CRO CYP CZE DEN ESP EST FIN FRA GBR GEO GER GRE HUN IRL ISL ISR ITA KOS LAT LIE LTU LUX MDA MKD MLT MNE MON NED NOR POL POR ROU RUS SLO SMR SRB SUI SVK SWE TUR UKR',
    'Africa': 'ALG ANG BEN BOT BUR BDI CAF CGO CHA CIV CMR COD COM CPV DJI EGY ERI ETH GAB GAM GEQ GHA GBS GUI KEN LBR LBA LES MAD MAR MAW MLI MOZ MRI MTN NAM NGR NIG RSA RWA SEN SEY SLE SOM SSD STP SUD SWZ TAN TOG TUN UGA ZAM ZIM',
    'America': 'ANT ARG ARU BAH BAR BER BIZ BOL BRA CAN CAY CHI COL CRC CUB DMA DOM ECU ESA GRN GUA GUY HAI HON IVB JAM MEX NCA PAN PAR PER PUR SKN LCA SUR TTO URU USA VIN VEN',
}
ZONES = {code: zone for zone, codes in GROUPS.items() for code in codes.split()}

def fetch(path, query=None):
    url = BASE + path + ('?' + urlencode(query) if query else '')
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent': 'KoreaOlympics-ranking-monitor/1.0', 'Accept': 'application/json'}), timeout=45) as response:
                return json.load(response), url
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

def team():
    seasons, _ = fetch('competitions/seasons')
    season = max(int(x['label']) for x in seasons['items'])
    events = []
    for gender, label in [('M', '남자'), ('F', '여자')]:
        for weapon, name in [('F', '플뢰레'), ('E', '에페'), ('S', '사브르')]:
            rows, page = [], 1
            while True:
                data, source = fetch('fencers/ranking', dict(season=season, weapon=weapon, gender=gender, category='S', type='E', page=page, pageSize=100))
                batch = data['items']
                if not batch:
                    raise ValueError('Empty or truncated ranking')
                rows.extend(batch)
                if len(rows) >= data['totalFound']:
                    break
                page += 1
                if page > 10:
                    raise ValueError('Unexpected pagination')
            teams = []
            for row in rows:
                code = row['countryCode']
                rank, points = int(row['rank']), float(row['points'])
                if code not in ZONES or rank < 1 or points < 0 or not math.isfinite(points):
                    raise ValueError(f'Invalid or unmapped team: {code}')
                teams.append(dict(code=code, country=row['country'], rank=rank, points=points, zone=ZONES[code]))
            if len(teams) < 24 or len({t['code'] for t in teams}) != len(teams) or not any(t['code'] == 'KOR' for t in teams):
                raise ValueError('Incomplete ranking')
            if any(a['rank'] > b['rank'] or a['points'] < b['points'] for a, b in zip(teams, teams[1:])):
                raise ValueError('Invalid ranking order')
            events.append(dict(id=weapon.lower() + gender.lower(), label=label + ' ' + name, source=source, teams=teams))
    snapshot = dict(schemaVersion=1, fetchedAt=datetime.now(timezone.utc).isoformat(), season=season, rankingType='official-senior-team', zoneSource='https://fie.org/fie/structure/federations', events=events)
    directory = ROOT / 'data'
    directory.mkdir(exist_ok=True)
    content = json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n'
    path = directory / 'fie-team-ranking.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(content, encoding='utf-8')
    os.replace(temp, path)
    history = directory / 'fie-team-history'
    history.mkdir(exist_ok=True)
    # One validated snapshot per ISO week.
    now = datetime.now(timezone.utc).isocalendar()
    (history / f'{now.year}-W{now.week:02}.json').write_text(content, encoding='utf-8')
    print(f'Validated {len(events)} team rankings for season {season}')

EVENTS = [('M', '남자'), ('F', '여자')], [('F', '플뢰레', 'Foil'), ('E', '에페', 'Epee'), ('S', '사브르', 'Sabre')]


def individual():
    """개인 공식 랭킹 6종 상위 300명 (LA28 개인 예상에 필요한 깊이)."""
    seasons, _ = fetch('competitions/seasons')
    season = max(int(x['label']) for x in seasons['items'])
    events = []
    for gender, label in EVENTS[0]:
        for weapon, name, _en in EVENTS[1]:
            rows, page = [], 1
            while len(rows) < 300:
                data, _src = fetch('fencers/ranking', dict(season=season, weapon=weapon, gender=gender, category='S', type='I', page=page, pageSize=100))
                batch = data['items']
                if not batch:
                    break
                for r in batch:
                    rows.append(dict(rank=int(r['rank']), id=r['id'], first=(r.get('firstName') or '').strip(),
                                     last=(r.get('lastName') or '').strip(), noc=r['countryCode'], points=float(r['points'])))
                if len(rows) >= data['totalFound']:
                    break
                page += 1
            if len(rows) < 100 or not any(r['noc'] == 'KOR' for r in rows):
                raise ValueError('Incomplete individual ranking')
            if any(a['rank'] > b['rank'] or a['points'] < b['points'] for a, b in zip(rows, rows[1:])):
                raise ValueError('Invalid individual ranking order')
            events.append(dict(id=weapon.lower() + gender.lower(), label=label + ' ' + name,
                               source=f'https://fie.org/athletes?weapon={weapon}&gender={gender}', rows=rows))
    snapshot = dict(schemaVersion=1, fetchedAt=datetime.now(timezone.utc).isoformat(), season=season,
                    rankingType='official-senior-individual', events=events)
    path = ROOT / 'data' / 'fie-individual-ranking.json'
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    os.replace(temp, path)
    print(f'Validated {len(events)} individual rankings for season {season}')


def main():
    for step in (team, individual):
        try:
            step()
        except Exception as e:  # 하나가 실패해도 다른 랭킹은 저장한다
            print(f'{step.__name__} failed: {e}')


# ---------------------------------------------------------------- LA28 예상 (펜싱 허브 랭킹 카드)
# 규정 (FIE LA28 Qualification System, 2026-09-17판): 종목별 단체 8팀 = 단체 랭킹 상위 4 + 5~24위 중 존(아프리카·아메리카·
# 아시아-오세아니아·유럽)별 최고 1팀. 개인 = 단체 출전국 3명씩(24) + AOR(단체 출전국을 빼고 국가당 최고 1명) 상위 2 + 존별 최고 1명
# + 존 예선 우승 4. 예선 기간은 2027-04-01부터라, 여기서는 지금 공식 랭킹에 규정을 적용한 예상이다.
ZONE_KO = {'Africa': '아프리카', 'America': '아메리카', 'Asia-Oceania': '아시아·오세아니아', 'Europe': '유럽'}
# 대한민국 선수 한글 이름 (FIE 표기 성 이름 → 한글). 없는 선수는 로마자 그대로.
KO = {}
KO_PATH = ROOT / 'data' / 'fie-korean-names.json'


def _ko(first, last):
    global KO
    if not KO and KO_PATH.exists():
        KO = json.loads(KO_PATH.read_text(encoding='utf-8'))
    return KO.get(f'{last.upper()} {first}')


def _name(r):
    if r['noc'] == 'KOR' and _ko(r['first'], r['last']):
        return _ko(r['first'], r['last'])
    last = ' '.join('-'.join(p.capitalize() for p in w.split('-')) for w in r['last'].split())
    return f"{r['first']} {last}".strip()


def _pts(x):
    return ('%.3f' % x).rstrip('0').rstrip('.')


def project_teams(teams):
    """→ {국가 코드: 자격 표시}"""
    q = {}
    for t in teams[:4]:
        q[t['code']] = '상위 4 (예상)'
    for zone in ['Africa', 'America', 'Asia-Oceania', 'Europe']:
        best = next((t for t in teams if 5 <= t['rank'] <= 24 and t['code'] not in q and t['zone'] == zone), None)
        if best:
            q[best['code']] = f'{ZONE_KO[zone]} 1위 (예상)'
    for t in teams:  # 5~24위에 팀이 없는 존의 자리: 다음 순위 팀 (규정 읽기)
        if len(q) >= 8:
            break
        if t['code'] not in q:
            q[t['code']] = '차순위 (예상)'
    return q


def project_individual(rows, team_nocs):
    """→ 행마다 (status, qual)"""
    out, seen, aor = [], {}, []
    for r in rows:
        n = r['noc']
        seen[n] = seen.get(n, 0) + 1
        if n in team_nocs:
            out.append(['단체 출전국 (예상)', True] if seen[n] <= 3 else ['NOC 중복', False])
        elif seen[n] == 1:
            out.append(['', False])
            aor.append(len(out) - 1)
        else:
            out.append(['NOC 중복', False])
    for i in aor[:2]:
        out[i] = ['AOR 상위 2 (예상)', True]
    for zone in ['Africa', 'America', 'Asia-Oceania', 'Europe']:
        i = next((i for i in aor[2:] if ZONES.get(rows[i]['noc']) == zone), None)
        if i is not None:
            out[i] = [f'AOR {ZONE_KO[zone]} 1위 (예상)', True]
    return out


def sync():
    data = ROOT / 'data'
    if not (data / 'fie-individual-ranking.json').exists() or not (data / 'fie-team-ranking.json').exists():
        print('fencing cards: ranking files missing, skipped')
        return
    tdoc = json.loads((data / 'fie-team-ranking.json').read_text(encoding='utf-8'))
    idoc = json.loads((data / 'fie-individual-ranking.json').read_text(encoding='utf-8'))
    nocs = json.loads((data / 'nocs.json').read_text(encoding='utf-8'))['NOCS']
    kst = lambda iso: datetime.fromisoformat(iso).astimezone(timezone(timedelta(hours=9))).strftime('%Y-%m-%d')
    tday, iday = kst(tdoc['fetchedAt']), kst(idoc['fetchedAt'])
    country = lambda c: (nocs.get(c) or [c])[0]
    base = dict(sport='펜싱', sportSlug='fencing', icon='🤺', page='olfencing.html')
    team_cards, ind_cards = [], []
    for gender, glabel in EVENTS[0]:
        for weapon, wlabel, wen in EVENTS[1]:
            key = weapon.lower() + gender.lower()
            gen = "Men's" if gender == 'M' else "Women's"
            tev = next(e for e in tdoc['events'] if e['id'] == key)
            teams = tev['teams']
            q = project_teams(teams)
            trows = [dict(rank=str(t['rank']), name=country(t['code']), noc=t['code'], country=country(t['code']),
                          score=_pts(t['points']), status=q.get(t['code'], ''), **({'qual': True} if t['code'] in q else {}))
                     for t in teams[:40]]
            team_cards.append(dict(base, name=f'FIE 세계랭킹 - {glabel} {wlabel} 단체', originalName=f'FIE Official Senior Team Ranking - {gen} {wen}',
                                   source=f'https://fie.org/athletes?weapon={weapon}&gender={gender}', updated=tday,
                                   korea=[r for r in trows if r['noc'] == 'KOR'],
                                   coverage=f'FIE 단체 공식 랭킹 ({tday}) · LA28 단체 8팀 = 상위 4 + 5~24위 존별 최고 1팀 · 예선 기간(2027-04-01~2028-04-01) 전이라 지금 순위에 규정을 적용한 예상 · 8팀 2배수',
                                   show=16, scoreLabel='포인트', oqr={'statusCol': True}, rows=trows))
            iev = next(e for e in idoc['events'] if e['id'] == key)
            rows = iev['rows']
            st = project_individual(rows, set(q))
            deep = max([i for i, (s, ok) in enumerate(st) if ok] + [99])
            irows = []
            for i, (r, (s, ok)) in enumerate(zip(rows, st)):
                if i > deep and r['noc'] != 'KOR':
                    continue
                x = dict(rank=str(r['rank']), name=_name(r), noc=r['noc'], country=country(r['noc']), score=_pts(r['points']), status=s)
                if ok:
                    x['qual'] = True
                irows.append(x)
            ind_cards.append(dict(base, name=f'FIE 세계랭킹 - {glabel} {wlabel} 개인', originalName=f'FIE Official Senior Individual Ranking - {gen} {wen}',
                                  source=iev['source'], updated=iday, korea=[r for r in irows if r['noc'] == 'KOR'],
                                  coverage=f'FIE 개인 공식 랭킹 ({iday}) · LA28 개인 = 단체 출전국 3명씩 24 + AOR(단체 출전국 제외, 국가당 1명) 상위 2 + 존별 최고 1명 4 + 존 예선 4 · 지금 순위에 규정을 적용한 예상 (단체 출전국도 예상) · 국가 중복 행은 가림 · 상위 20',
                                  show=20, scoreLabel='포인트', oqr={'statusCol': True}, rows=irows))
    path = data / 'la28-ranking-details.json'
    raw = path.read_text(encoding='utf-8')
    doc = json.loads(raw)
    old = doc['rankings']
    at = next((i for i, e in enumerate(old) if e.get('page') == 'olfencing.html'), len(old))
    rest = [e for e in old if e.get('page') != 'olfencing.html']
    at = sum(1 for e in old[:at] if e.get('page') != 'olfencing.html')
    doc['rankings'] = rest[:at] + team_cards + ind_cards + rest[at:]
    doc['rankingCount'] = len(doc['rankings'])
    doc['rowCount'] = sum(len(e.get('rows', [])) for e in doc['rankings'])
    doc['koreaRowCount'] = sum(len(e.get('korea', [])) for e in doc['rankings'])
    new = json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + ('\n' if raw.endswith('\n') else '')
    if new != raw:
        path.write_text(new, encoding='utf-8')
    print(f'fencing cards: {len(team_cards)} team + {len(ind_cards)} individual')


if __name__ == '__main__':
    import sys
    sync() if sys.argv[1:] == ['sync'] else main()
