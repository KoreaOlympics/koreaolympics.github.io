"""올림픽 예선 랭킹(OQR) 공용 장치: 원 랭킹 → 출전 순서·자격·음영·대한민국 줄·전체 펼치기.

tools/olympic.py related_block이 허브 '관련 대회 · 랭킹'의 랭킹 카드마다 apply()를 부른다.
data/la28-ranking-details.json의 rows는 원 랭킹 그대로 둔다 (국가 중복 포함, 순위 순). 계산은 빌드할 때마다 한다.

설정 = CONFIG[허브] 위에 랭킹 항목의 "oqr"(사전)을 덮어쓴 것. 키:
  mode       'compute' = 아래 규칙으로 자격을 계산 / 'source' = 행의 status(집계·공식 표시)를 그대로 쓴다. 기본 'source'.
  quota      (compute) 이 랭킹으로 주는 출전권 수.
  perNoc     국가당 최대 인원. 0이면 제한 없음. compute 기본 1, source 기본 0 (source에서 1이면 같은 국가 두 번째부터 가린다).
  twoIfTop   (compute) 원 랭킹 앞 N행 안에 같은 국가가 2명 이상이면 그 국가는 2명까지 (배드민턴 단식 16·복식 8).
  label      (compute) 출전권 행의 자격 표시. 기본 '출전권 예상'.
  show       기본 화면에 보일 행 수 (국가 중복을 뺀 뒤). 항목의 "show"가 있으면 그 값. 기본 10.
  cut        기본 화면 앞 N행을 칠한다 (항목의 "qualify"/"cut"과 같다).
  useStatus  (source) status가 QUAL_STATUS에 든 행을 칠한다.
  blocked    (source) 같은 국가 제한으로 가려지는 status 목록. 기본 BLOCKED.
  statusCol  표에 '자격' 열을 붙인다.
  korea      True(기본)면 표 밑에 '대한민국 최고 순위' 한 줄 (항목의 "koreaTop"이 있으면 그 값, 없으면 rows의 최고 순위 KOR 행).
  full       True(기본)면 가려진 행이 있을 때 '전체 순위 펼치기'(details)로 원 랭킹을 보인다.
  fullMax    펼친 표에 보일 최대 행 수 (그 밖의 KOR 행은 덧붙임). 기본 60.
  bonus      덧붙은 보조 순위(ranking-addons.json, merge 아닌 것)에서 주는 추가 출전권:
             {"count": 1, "within": 2, "label": "GS 출전권 예상"} = 보조 순위 앞 within행 안에서, 본 랭킹으로 이미 확보한 선수와
             그 국가를 건너뛰고 count명.
"""

QUAL_STATUS = {'랭킹 쿼터', '개최국 쿼터', '대륙 쿼터', '직행', '개최국', '직행 예상', '대륙 쿼터 예상', '출전권 예상',
               # Totallympics 집계가 공식 예선 규정을 지금 순위에 적용해 붙인 출전권 표시 (영문 그대로 들어온 것)
               '랭킹 쿼터 (Top 15)', 'Host Country Quota', 'Continental Quota', 'Currently Qualified', 'Additional Quota',
               'Ranking quota', '1 Athlete Quota', '2 Athletes Quota', '3 Athletes Quota'}
# 칠하지 않는 표시: 'Already Qualified'(다른 경로로 이미 확보), 'Reallocation', 예선 대회 진출(OQT·FOGQT·'출전권 확보 2nd Q. Round').
BLOCKED = {'NOC 제한', 'NOC 중복', '국가 중복', '직행* (국가 중복)'}

# Totallympics 집계 표시를 쓰는 허브 (status 기준 음영, NOC 제한 행은 기본 화면에서 가림)
_TOTALLYMPICS = ['olbasketball.html', 'olcycling.html', 'olgolf.html', 'olgymnastics.html', 'olmarathonswim.html',
                 'olvolleyball.html', 'olskateboard.html', 'olarchery.html', 'olcanoe.html', 'olcricket.html',
                 'oltriathlon.html', 'olhockey.html']
CONFIG = {p: {'mode': 'source', 'useStatus': True} for p in _TOTALLYMPICS}
CONFIG.update({
    # 유도: 남자 IJF 공식 QS 표시, 여자 Totallympics 예상. 체급당 국가 1명, 기본 화면 16개국.
    'oljudo.html': {'mode': 'source', 'useStatus': True, 'perNoc': 1, 'show': 16, 'statusCol': True},
    # 태권도 (JT 기준): 올림픽 랭킹 국가당 1명 상위 5, 그랜드슬램 메리트 1위(1위가 이미 상위 5면 2위).
    'oltaekwondo.html': {'mode': 'compute', 'quota': 5, 'perNoc': 1, 'label': '직행 예상', 'statusCol': True,
                         'bonus': {'count': 1, 'within': 2, 'label': 'GS 출전권 예상'}},
    # 역도: 잠정 OQR 체급당 국가 1명 상위 8 (대륙 대표 1명은 대륙 정보가 없어 반영 안 함).
    'olweightlifting.html': {'mode': 'compute', 'quota': 8, 'perNoc': 1, 'show': 15},
    # 배드민턴: 갱신 도구가 이미 국가당 제한을 적용한 출전 순서를 넣는다 (항목의 cut으로 시드 음영).
    'olbadminton.html': {'mode': 'source'},
    # 사격: 행의 "qual"(도하 세계선수권 국가 출전권 선수)과 항목의 koreaTop을 쓴다.
    'olshooting.html': {'mode': 'source'},
    # 양궁: World Archery 세계랭킹 원본. 행의 "qual"(아시안게임 국가 출전권, 컴파운드 혼성은 개최국·세계랭킹 예상 포함).
    'olarchery.html': {'mode': 'source'},
    # 펜싱: tools/update/update_fie_rankings.py sync가 FIE 단체·개인 공식 랭킹에 LA28 규정을 적용해 행의 status·qual을 넣는다
    # (개인 표의 국가 중복 행은 'NOC 중복'으로 가린다).
    'olfencing.html': {'mode': 'source'},
    # 탁구: tools/update/tt_sync.py가 ITTF 세계랭킹에 LA28 규정(단식 국가당 2명, 복식 16조 국가당 1조)을 적용해 status·qual을 넣는다.
    'oltabletennis.html': {'mode': 'source'},
    # 골프: tools/update/golf_sync.py가 IGF 올림픽 골프 랭킹(국가 상한 적용 순번)으로 60위까지 qual, 혼성 단체는 남녀 순위 합 예상.
    'olgolf.html': {'mode': 'source'},
    # 스케이트보딩: tools/update/skate_sync.py가 WSR에 LA28 규정(국가당 3명 20명·대륙 보장·개최국)을 적용해 status·qual을 넣는다.
    'olskateboard.html': {'mode': 'source'},
    'wishorttrack.html': {'mode': 'source'}, 'wispeedskating.html': {'mode': 'source'}, 'wifigure.html': {'mode': 'source'},
})
DEFAULT = {'mode': 'source', 'show': 10, 'korea': True, 'full': True, 'fullMax': 60}


def config(page, entry):
    cfg = dict(DEFAULT)
    cfg.update(CONFIG.get(page, {}))
    cfg.update(entry.get('oqr') or {})
    if entry.get('show'):
        cfg['show'] = entry['show']
    if entry.get('qualify', entry.get('cut')):
        cfg['cut'] = entry.get('qualify', entry.get('cut'))
    cfg.setdefault('perNoc', 1 if cfg['mode'] == 'compute' else 0)
    return cfg


def _words(x):
    return (x.get('noc'), frozenset(t.lower() for t in str(x.get('name', '')).replace('-', ' ').split()))


def apply(page, entry, addons=()):
    """→ dict(view, full, qual(id 모음), korea(사전|None), hidden(가려진 행 수), blocked_any, addons({addon id: 행 목록}), cfg)"""
    cfg = config(page, entry)
    rows = [dict(x) for x in entry.get('rows', [])]
    qual, blocked = set(), set()
    if cfg['mode'] == 'compute':
        allow = {}
        if cfg.get('twoIfTop'):
            head = [x.get('noc') for x in rows[:cfg['twoIfTop']]]
            allow = {n: 2 for n in set(head) if head.count(n) >= 2}
        seen, got = {}, 0
        for x in rows:
            n = x.get('noc')
            lim = max(cfg['perNoc'], allow.get(n, 0)) if cfg['perNoc'] else 0
            if lim and seen.get(n, 0) >= lim:
                x['status'] = 'NOC 중복'
                blocked.add(id(x))
                continue
            seen[n] = seen.get(n, 0) + 1
            if got < cfg.get('quota', 0):
                x['status'] = cfg.get('label', '출전권 예상')
                qual.add(id(x))
                got += 1
            else:
                x['status'] = '—'
    else:
        bl = set(cfg.get('blocked', BLOCKED))
        seen = {}
        for x in rows:
            n = x.get('noc')
            if x.get('status') in bl:
                blocked.add(id(x))
                continue
            if cfg['perNoc']:
                if seen.get(n, 0) >= cfg['perNoc']:
                    blocked.add(id(x))
                    continue
                seen[n] = seen.get(n, 0) + 1
            if x.get('qual') is True or (cfg.get('useStatus') and x.get('status') in QUAL_STATUS):
                if x.get('qual') is not False:
                    qual.add(id(x))
    view = [x for x in rows if id(x) not in blocked][:cfg['show']]
    if cfg.get('cut'):
        qual |= {id(x) for x in view[:cfg['cut']] if x.get('qual') is not False}
    # 보조 순위의 추가 출전권 (태권도 그랜드슬램)
    out_addons = {}
    b = cfg.get('bonus')
    if b:
        q_rows = [x for x in rows if id(x) in qual]
        q_keys = {_words(x) for x in q_rows}
        q_nocs = {x.get('noc') for x in q_rows}
        for a in addons:
            if a.get('merge'):
                continue
            ar, got = [dict(x) for x in a.get('rows', [])], 0
            for i, x in enumerate(ar):
                x.pop('qual', None)
                if _words(x) in q_keys:
                    x['status'] = '랭킹으로 확보'
                elif x.get('noc') in q_nocs:
                    x['status'] = 'NOC 중복'
                elif got < b.get('count', 1) and i < b.get('within', 1):
                    x['status'] = b.get('label', '추가 출전권 예상')
                    x['qual'] = True
                    q_nocs.add(x.get('noc'))
                    got += 1
                else:
                    x['status'] = '—'
            out_addons[id(a)] = ar
            # 보조 순위로 출전권을 받는 선수는 본 순위 표에서도 같은 자격으로 칠한다
            for x in ar:
                if x.get('qual'):
                    for y in rows:
                        if _words(y) == _words(x) and id(y) not in blocked:
                            y['status'] = x['status']
                            qual.add(id(y))
    korea = None
    if cfg.get('korea'):
        if entry.get('koreaTop'):
            korea = entry['koreaTop']
        else:
            k = next((x for x in rows if x.get('noc') == 'KOR'), None)
            if k:
                st = k.get('status') or ''
                if id(k) in qual and cfg['mode'] == 'source' and not st:
                    st = '출전권 범위'
                if not st and cfg['mode'] == 'source':
                    st = '출전권 범위' if id(k) in qual else ''  # 집계에 표시가 없으면 자격을 말하지 않는다
                elif st == '—':
                    st = '출전권 범위' if id(k) in qual else '출전권 밖'
                korea = {'name': k.get('name', ''), 'rank': k.get('rank', ''), 'score': k.get('score', ''), 'status': st}
    m = cfg.get('fullMax') or len(rows)
    full = rows[:m] + [x for x in rows[m:] if x.get('noc') == 'KOR']
    return {'view': view, 'full': full, 'total': len(rows), 'qual': qual, 'korea': korea, 'hidden': len(rows) - len(view),
            'blocked_any': bool(blocked), 'addons': out_addons, 'cfg': cfg}
