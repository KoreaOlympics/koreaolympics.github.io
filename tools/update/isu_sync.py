"""쇼트트랙·스피드스케이팅 허브 '관련 대회 · 랭킹' 카드(data/la28-ranking-details.json)를 ISU 월드 스탠딩(data/isu-standings.json)으로 만든다.

refresh.yml의 문서 재생성 단계에서 부른다. 스탠딩 파일은 update-isu-standings.cjs가 매일 받는다.
2030 예선 규정은 아직 없어 이번 시즌 월드투어·월드컵 순위를 참고로 싣는다. 연초록은 2026 방식(세부종목 정원과 국가당 상한,
팀 종목은 정해진 팀 수에 국가당 1팀)을 지금 순위에 그대로 적용했을 때의 범위다. 종합(크리스털 글로브)과 신설 팀 스프린트는 칠하지 않는다.
한글 이름은 동계 실시간 센터의 data/winter/names-ko.json(읽기만 한다)과 아래 KO를 쓴다. 표 철자가 달라도 글자 묶음으로 맞춘다.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# 카드: (제목 패턴, 카드 이름, 표시 행, 칠하기: None | ('ind', 국가당, 설명) | ('team', 팀 수, 설명))
ST = [(r'Crystal Globe Classification Men', '종합 (크리스털 글로브) - 남자', 20, None),
      (r'Crystal Globe Classification Women', '종합 (크리스털 글로브) - 여자', 20, None)]
for g, gk in (('Men', '남자'), ('Women', '여자')):
    for dist in ('500 m', '1000 m', '1500 m'):
        ST.append((rf'by discipline {g} {dist.replace(" ", " ?")}\b', f'{dist.replace(" ", "")} - {gk}', 20, ('ind', 3, '세부종목 32~36명, 국가당 3명')))
ST += [(r'by discipline Men Relay', '계주 5000m - 남자', 16, ('team', 8, '8팀, 국가당 1팀')),
       (r'by discipline Women Relay', '계주 3000m - 여자', 16, ('team', 8, '8팀, 국가당 1팀')),
       (r'by discipline Mixed', '혼성 계주 2000m', 20, ('team', 12, '12팀, 국가당 1팀'))]
SS = []
for g, gk in (('Men', '남자'), ('Women', '여자')):
    for dist in ('500m', '1000m', '1500m'):
        SS.append((rf'^ISU World Cup {dist[:-1]} ?m {g}\b', f'{dist} - {gk}', 20, ('ind', 3, '27명 안팎, 국가당 3명')))
    SS.append((rf'^ISU World Cup Long Distances {g}\b', f'장거리 ({"5000·10000m" if g == "Men" else "3000·5000m"}) - {gk}', 20,
               ('ind', 3, '5000m 20명·10000m 12명, 국가당 3명' if g == 'Men' else '3000m 20명·5000m 12명, 국가당 3명')))
    SS.append((rf'^ISU World Cup Mass Start {g}\b', f'매스스타트 - {gk}', 20, ('ind', 2, '23명, 국가당 2명')))
    SS.append((rf'^ISU World Cup Team Pursuit {g}\b', f'팀 추월 - {gk}', 16, ('team', 8, '8팀, 국가당 1팀')))
    SS.append((rf'^ISU World Cup Team Sprint {g}\b', f'팀 스프린트 - {gk} (2030 신설)', 16, None))
FS = [(r'World Standings Men Overall', '남자 싱글', 20, None), (r'World Standings Women Overall', '여자 싱글', 20, None),
      (r'World Standings Pairs Overall', '페어', 20, None), (r'World Standings Ice Dance Overall', '아이스댄스', 20, None)]
SPORTS = [dict(key='short-track', page='wishorttrack.html', sport='쇼트트랙', slug='shorttrack', title='ISU 쇼트트랙 월드투어',
               cup='월드투어', cards=ST),
          dict(key='speed-skating', page='wispeedskating.html', sport='스피드스케이팅', slug='speedskating',
               title='ISU 스피드스케이팅 월드컵', cup='월드컵', cards=SS),
          dict(key='figure-skating', page='wifigure.html', sport='피겨스케이팅', slug='figureskating', title='ISU 피겨 월드 스탠딩',
               cup='월드 스탠딩', cards=FS,
               note='ISU 월드 스탠딩 (최근 3시즌 합산, {day} 조회) · 올림픽 출전권과 무관: 2026 방식이면 직전 해 세계선수권 순위로 국가별 쿼터가 정해진다')]
KO = {'Korea Skating Union': '대한민국', 'Junhwan CHA': '차준환', 'Minkyu SEO': '서민규', 'Jia SHIN': '신지아', 'Haein LEE': '이해인',
      'Young YOU': '유영', 'Chaeyeon KIM': '김채연', 'Hannah LIM / Ye QUAN': '임해나/콴예', 'Nahyun LEE': '이나현', 'Jaewon CHUNG': '정재원', 'Junho KIM': '김준호', 'Seungmin CHO': '조승민', 'Jiwoo PARK': '박지우'}


def letters(n):
    return ''.join(sorted(re.sub(r'[^a-z]', '', n.lower())))


def build(cfg, doc, nocs, ko):
    src = f"https://isu-skating.com/en/{cfg['key']}/world-standings/"
    tables = ((doc.get('sports') or {}).get(cfg['key']) or {}).get('tables') or []
    if not tables:
        return None
    country = lambda c: (nocs.get(c) or nocs.get(re.sub(r'\d$', '', c)) or [c])[0]
    day = doc['fetchedAt'][:10]
    season = re.search(r'\d{4}/\d{4}', ' '.join(t['title'] for t in tables))
    season = season.group(0) if season else ''
    cards = []
    for pat, label, show, rule in cfg['cards']:
        t = next((t for t in tables if re.search(pat, t['title'], re.I)), None)
        if not t:
            continue
        rows, per = [], {}
        for r in t['rows']:
            n = r['noc']
            nm = ko.get(letters(r['name'])) if n == 'KOR' else None
            if not nm and ' / ' in r['name']:  # 페어·아이스댄스는 성만 (예: Hase/Volodin)
                nm = '/'.join(' '.join(w for w in p.split() if w.isupper() and len(w) > 1).title() or p.split()[-1] for p in r['name'].split(' / '))
            x = dict(rank=str(r['rank']), name=nm or r['name'], noc=n,
                     country=country(n), score=f"{r['total']:,}", status='')
            if rule:
                kind, k, _ = rule
                base = re.sub(r'\d$', '', n)
                per[base] = per.get(base, 0) + 1
                taken = sum(1 for y in rows if y.get('qual'))
                if per[base] > (k if kind == 'ind' else 1):
                    x['status'] = '국가 상한 초과'
                elif kind == 'ind' or taken < k:
                    x.update(status='출전권 범위 (2026 방식)', qual=True)
            rows.append(x)
        if rule:
            cov = f"ISU {cfg['cup']} {season} 순위 ({day} 조회) · 2030 예선 규정 발표 전 · 연초록은 2026 방식 참고 범위 ({rule[2]})"
        elif cfg.get('note'):
            cov = cfg['note'].format(day=day)
        elif 'Crystal' in t['title']:
            cov = f'ISU 크리스털 글로브 {season} 종합 순위 ({day} 조회) · 올림픽 출전권과 무관'
        else:
            cov = f"ISU {cfg['cup']} {season} 순위 ({day} 조회) · 2030 신설 종목이라 예선 방식 미정"
        cards.append(dict(sport=cfg['sport'], sportSlug=cfg['slug'], icon='⛸️', page=cfg['page'], source=t.get('url') or src,
                          updated=day, name=f"{cfg['title']} {label}", originalName=t['title'], scoreLabel='포인트',
                          oqr={'statusCol': bool(rule)}, coverage=cov, show=show,
                          korea=[x for x in rows if x['noc'] == 'KOR'], rows=rows))
    return cards, day, season


def main():
    data = ROOT / 'data'
    src = data / 'isu-standings.json'
    if not src.exists():
        print('isu cards: ISU file missing, skipped')
        return
    doc = json.loads(src.read_text(encoding='utf-8'))
    nocs = json.loads((data / 'nocs.json').read_text(encoding='utf-8'))['NOCS']
    kp = data / 'winter' / 'names-ko.json'
    ko = {letters(k): v for k, v in {**(json.loads(kp.read_text(encoding='utf-8')) if kp.exists() else {}), **KO}.items()}
    path = data / 'la28-ranking-details.json'
    raw = path.read_text(encoding='utf-8')
    d = json.loads(raw)
    for cfg in SPORTS:
        got = build(cfg, doc, nocs, ko)
        if not got or not got[0]:
            print(f"{cfg['slug']} cards: no tables, skipped")
            continue
        cards, day, season = got
        old, page = d['rankings'], cfg['page']
        first = next((i for i, e in enumerate(old) if e.get('page') == page), len(old))
        at = sum(1 for e in old[:first] if e.get('page') != page)
        rest = [e for e in old if e.get('page') != page]
        d['rankings'] = rest[:at] + cards + rest[at:]
        print(f"{cfg['slug']} cards: {len(cards)} ({day}, {season})")
    d['rankingCount'] = len(d['rankings'])
    d['rowCount'] = sum(len(e.get('rows', [])) for e in d['rankings'])
    d['koreaRowCount'] = sum(len(e.get('korea', [])) for e in d['rankings'])
    new = json.dumps(d, ensure_ascii=False, separators=(',', ':')) + ('\n' if raw.endswith('\n') else '')
    if new != raw:
        path.write_text(new, encoding='utf-8')


if __name__ == '__main__':
    main()
