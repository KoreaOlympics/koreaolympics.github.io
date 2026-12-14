"""koreaolympics.github.io 구조 관리 툴 (PRINCIPLES.md 구현).

    python tools/olympic.py build   # 종목 · 세부종목 문서 생성/갱신, index 동계 목록 갱신 (본문 보존, 실시간 자료 갱신)
    python tools/olympic.py check   # 원칙 9장 검사 (실패 시 종료 코드 1)
    python tools/olympic.py todo    # LIVE 표시 · <!-- 추가: --> 자리 목록

명단은 data/olympic-structure.json 하나만 기준으로 한다.
build는 틀(경로·제목·도입문 링크·목차·내비박스·실시간 블록)만 다시 쓰고,
각 섹션 본문과 인포박스는 기존 파일에서 그대로 가져온다.
"""
import html, json, re, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / 'data/olympic-structure.json'
GEN = 'koreaolympics-structure'
CSS = 'css/site.css'


def css_ver():
    """CSS 링크 뒤 ?v= 값: 파일 내용이 바뀌면 바뀌어 브라우저 캐시에 남은 옛 CSS를 쓰지 않게 한다."""
    import hashlib
    return hashlib.sha1((ROOT / CSS).read_bytes()).hexdigest()[:8]
SITE = '코리아 올림픽스'
GENDER = {'men': '남자', 'women': '여자', 'mixed': '혼성', 'open': '성별 구분 없음'}
E = lambda s: html.escape(str(s), quote=True)

HUB_SECTIONS = [('rules', '예선 규정'), ('schedule', '예선 일정'), ('previous', '직전 올림픽 메달리스트'),
                ('korea', '대한민국'), ('refs', '각주'), ('links', '외부 링크')]
EVENT_SECTIONS = [('rules', '예선 규정'), ('quota', '쿼터 획득 현황'), ('results', '주요 대회 결과'),
                  ('athletes', '주목 선수'), ('refs', '각주'), ('links', '외부 링크')]
TAEKWONDO_EVENT_SECTIONS = [('rules', '예선 규정 및 통과자'), ('results', '주요 대회 결과'),
                            ('athletes', '주목 선수'), ('refs', '각주'), ('links', '외부 링크')]
OPTIONAL = {'rules'}  # 내용이 없으면 화면에서 숨긴다 (원칙 5.5)


# 종목별 맞춤 구조 (영어 Wikipedia 구조 기준). 없는 종목은 기본 구조를 쓴다.
LAYOUT = {
    'olweightlifting': {'hub': [('timeline', '예선 일정 (Timeline)'), ('qualification', '예선 규정 (Qualification)'), ('men', "남자 종목 (Men's events)"), ('women', "여자 종목 (Women's events)"), ('medals', '2024 메달리스트'), ('korea', '한국 역도 역사와 현황'), ('refs', '각주'), ('links', '외부 링크'), ('results_summary', '대회별 메달 요약')]},  # 세부종목 문서는 기본 구성
    'olvolleyball': {
        'hub': [('qualification', '예선 요약'), ('medals', '2024 메달리스트'), ('korea', '한국 상황 분석'), ('refs', '각주'), ('links', '외부 링크')],
        'event': [('quota', '확보 팀'), ('refs', '각주'), ('links', '외부 링크')],
    },
}


def hub_sections(s):
    return LAYOUT.get(s['file'], {}).get('hub', HUB_SECTIONS)


def event_sections(s):
    if 'event' in LAYOUT.get(s['file'], {}):
        return LAYOUT[s['file']]['event']
    return TAEKWONDO_EVENT_SECTIONS if s['file'] == 'oltaekwondo' else EVENT_SECTIONS


# ---------------------------------------------------------------- registry
def load():
    reg = json.loads(REG.read_text(encoding='utf-8'))
    for season in ('summer', 'winter'):
        for s in reg[season]['sports']:
            s['season'] = season
            for e in s['events']:
                e['sport'] = s
    return reg


def sports(reg):
    return reg['summer']['sports'] + reg['winter']['sports']


def hub_path(s):
    return f"{s['file']}.html"


def event_path(s, e):
    return f"{s['file']}/{e['file']}.html"


def event_groups(s):
    """[(label, [events])] - 분야가 있으면 분야별, 없으면 성별."""
    if s.get('groups'):
        return [(g, [e for e in s['events'] if e.get('group') == g]) for g in s['groups']]
    out = []
    for g in ('men', 'women', 'mixed', 'open'):
        evs = [e for e in s['events'] if e['gender'] == g]
        if evs:
            out.append((GENDER[g], evs))
    return out


def short(e, s, label):
    """도입문·내비박스에서 성별 머리말 뒤의 짧은 이름."""
    name = e['name']
    if not s.get('groups') and name.startswith(label + ' '):
        return name[len(label) + 1:]
    return name


# ---------------------------------------------------------------- preserve
SEC_RE = re.compile(r'<section id="([a-z0-9]+)"[^>]*>\s*(?:<h2[^>]*>(.*?)</h2>)?(.*?)</section>', re.S)
INFO_RE = re.compile(r'<aside class="infobox"[^>]*>.*?<tbody>(.*?)</tbody>', re.S)


def preserved(path):
    if not path.exists():
        return None
    text = path.read_text(encoding='utf-8')
    if f'content="{GEN}"' not in text:
        return None  # 구 구조 문서: 새 틀로 교체
    parts = {m.group(1): m.group(3).strip('\n') for m in SEC_RE.finditer(text)}
    titles = {m.group(1): re.sub(r'<[^>]+>', '', m.group(2) or m.group(1)).strip() for m in SEC_RE.finditer(text)}
    parts['__titles__'] = titles
    m = INFO_RE.search(text)
    if m:
        parts['infobox'] = m.group(1).strip('\n')
    return parts


def visible(body):
    return bool(re.sub(r'<!--.*?-->|\s', '', body, flags=re.S))


# ---------------------------------------------------------------- live data
def _json(rel):
    p = ROOT / rel
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None


def _rank_table(caption, src, rows, extra=()):
    head = '<tr><th>순위</th><th>선수·팀</th><th>NOC</th><th>포인트</th></tr>'
    body = ''
    for r in rows:
        cls = ' class="kor"' if r['noc'] == 'KOR' else ''
        body += f"<tr{cls}><td>{E(r['rank'])}</td><td>{E(r['name'])}</td><td>{E(r['noc'])}</td><td>{E(r['points'])}</td></tr>"
    for r in extra:
        body += f"<tr class=\"kor\"><td>{E(r['rank'])}</td><td>{E(r['name'])}</td><td>{E(r['noc'])}</td><td>{E(r['points'])}</td></tr>"
    return (f'<table class="wikitable"><caption>{caption} · <a href="{E(src)}">원문</a></caption>'
            f'<thead>{head}</thead><tbody>{body}</tbody></table>')


def _top(rows, n=10):
    top = rows[:n]
    kor = [r for r in rows[n:] if r['noc'] == 'KOR']
    return top, kor


def live_ijf(key):
    d = _json('data/ijf-ranking.json')
    c = d and d['categories'].get(key)
    if not c:
        return None
    rows = [dict(rank=a['rank'], name=a['name'], noc=a['noc'], points=int(a['points'])) for a in c['athletes']]
    top, kor = _top(rows)
    return _rank_table(f"IJF 세계랭킹 ({d['checkedAt'][:10]} 기준)", c['source'], top, kor)


def _racket(rel, label, key):
    d = _json(rel)
    ev = d and d['events'].get(key)
    if not ev:
        return None
    rows = [dict(rank=r['rank'], name=' / '.join(r['names']), noc=r.get('noc', ''), points=r['points']) for r in ev['rows']]
    top, kor = _top(rows)
    kor += [dict(rank=r['rank'], name=' / '.join(r['names']), noc='KOR', points=r['points'])
            for r in ev.get('koreaOutsideTop20', [])]
    return _rank_table(f"{label} ({str(ev['date']).split(' ')[0]} 기준)", ev['source'], top, kor)


def live_bwf(key):
    return _racket('data/badminton-rankings.json', 'BWF 세계랭킹', key)


def live_ittf(key):
    return _racket('data/tabletennis-rankings.json', 'ITTF 세계랭킹', key)


def live_fie(key):
    d = _json('data/fie-team-ranking.json')
    ev = d and next((x for x in d['events'] if x['id'] == key), None)
    if not ev:
        return None
    rows = [dict(rank=t['rank'], name=t['country'], noc=t['code'], points=t['points']) for t in ev['teams']]
    top, kor = _top(rows, 16)
    return _rank_table(f"FIE 단체 랭킹 ({d['fetchedAt'][:10]} 기준)", ev['source'], top, kor)


def live_swim(key):
    b = _json('data/swimming-benchmarks.json') or {}
    r = _json('data/swimming-records.json') or {}
    be = b.get('events', {}).get(key)
    re_ = r.get('records', {}).get(key)
    if not be and not re_:
        return None
    rows = ''
    if be and be.get('world'):
        w = be['world']
        rows += (f"<tr><th>세계기록</th><td>{E(w['time'])}</td><td>{E(w['holder'])} ({E(w.get('noc', ''))})</td>"
                 f"<td>{E(w.get('date', ''))}</td><td><a href=\"{E(w['source'])}\">원문</a></td></tr>")
    if re_:
        rows += (f"<tr class=\"kor\"><th>한국기록</th><td>{E(re_['time'])}</td><td>{E(re_['holder'])}</td>"
                 f"<td>{E(re_.get('date', ''))}</td><td><a href=\"{E(re_['source'])}\">원문</a></td></tr>")
    if be and be.get('a'):
        note = f" · {E(be['a_reason'])}" if be.get('a_reason') else ''
        rows += f"<tr><th>LA28 기준기록</th><td>{E(be['a'])}</td><td colspan=\"3\">{E(b.get('standard_version', ''))}{note}</td></tr>"
    when = (b.get('checked_at') or r.get('checked_at') or '')[:10]
    return (f'<table class="wikitable"><caption>기록 ({E(when)} 기준)</caption>'
            f'<thead><tr><th></th><th>기록</th><th>보유자</th><th>일자</th><th>출처</th></tr></thead><tbody>{rows}</tbody></table>')


LIVE = {'ijf': live_ijf, 'bwf': live_bwf, 'ittf': live_ittf, 'fie': live_fie, 'swim': live_swim}
LIVE_RE = re.compile(r'(<!-- live:start ([a-z]+):([a-z0-9]+) -->)(.*?)(<!-- live:end -->)', re.S)


def fill_live(body):
    def sub(m):
        fn = LIVE.get(m.group(2))
        out = fn(m.group(3)) if fn else None
        if out is None:
            out = '<p>자료 없음</p>'
        return f'{m.group(1)}\n{out}\n{m.group(5)}'
    return LIVE_RE.sub(sub, body)



TW_OPEN, TW_CLOSE = '<div class="tw">', '</div><!-- /tw -->'


def wrap_tables(body):
    """본문 표를 전체 폭 + 가로 스크롤 상자로 감싼다 (여러 번 실행해도 같다)."""
    body = body.replace(TW_OPEN, '').replace(TW_CLOSE, '')
    out, i = [], 0
    tok = re.compile(r'<(/?)table\b[^>]*>')
    while True:
        m = re.compile(r'<table class="wikitable[^"]*"[^>]*>').search(body, i)
        if not m:
            out.append(body[i:])
            return ''.join(out)
        depth = 0
        for t in tok.finditer(body, m.start()):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                out.append(body[i:m.start()] + TW_OPEN + body[m.start():t.end()] + TW_CLOSE)
                i = t.end()
                break
        else:
            out.append(body[i:])
            return ''.join(out)


def live_block(e):
    return f"<!-- live:start {e['live']} -->\n<!-- live:end -->" if e.get('live') else ''


# ---------------------------------------------------------------- skeletons (첫 생성 때만 쓰임)
def hub_infobox(reg, s):
    g = reg[s['season']]
    return '\n'.join([
        f'<tr><th>대회</th><td>{E(g["games"])}</td></tr>',
        f'<tr><th>세부종목</th><td>{len(s["events"])}개</td></tr>',
        '<tr><th>장소</th><td>미정</td></tr>', '<tr><th>기간</th><td>미정</td></tr>',
        '<tr><th>출전 정원</th><td>미정</td></tr>', '<tr><th>NOC당 최대</th><td>미정</td></tr>',
        '<tr><th>한국 확보 쿼터</th><td>미정</td></tr>'])


def event_infobox(reg, s, e):
    g = reg[s['season']]
    prev = '신설' if e.get('new') else '미정'
    return '\n'.join([
        f'<tr><th>종목</th><td>{E(s["name"])}</td></tr>', f'<tr><th>대회</th><td>{E(g["games"])}</td></tr>',
        '<tr><th>장소</th><td>미정</td></tr>', '<tr><th>날짜</th><td>미정</td></tr>',
        '<tr><th>출전 정원</th><td>미정</td></tr>', '<tr><th>NOC당 최대</th><td>미정</td></tr>',
        '<tr><th>경기 방식</th><td>미정</td></tr>', f'<tr><th>직전 올림픽 금메달</th><td>{prev}</td></tr>'])


SCHEDULE_TABLE = ('<table class="wikitable schedule"><thead><tr><th>기간</th><th>대회</th><th>장소</th>'
                  '<th>배정 쿼터</th><th>결과</th></tr></thead><tbody>\n'
                  '<!-- 추가: 예선 대회 (시작일 순). 랭킹 종목은 "랭킹 기간 시작"·"랭킹 기간 종료" 행과 그 사이 주요 대회 -->\n'
                  '</tbody></table>')


def hub_skeleton(reg, s):
    prev = reg[s['season']]['previous']
    rows = ''.join(
        f"<tr><th><a href=\"{E(event_path(s, e))}\">{E(e['name'])}</a></th>"
        + ('<td colspan="3">신설</td>' if e.get('new') else '<td></td><td></td><td></td>') + '</tr>\n'
        for e in s['events'])
    return {
        'rules': '<!-- 추가: 최신 예선 규정 (쿼터 배분 · 개최국·보편성 · 참가 자격). 규정이 없으면 비워 둔다 -->',
        'schedule': SCHEDULE_TABLE,
        'previous': (f'<p>{E(prev)}</p>\n<table class="wikitable medals"><thead><tr><th>세부종목</th>'
                     f'<th>금</th><th>은</th><th>동</th></tr></thead><tbody>\n{rows}</tbody></table>\n'
                     '<!-- 추가: 칸에는 "선수명 (NOC)", 단체는 "NOC" -->'),
        'korea': ('<h3>주요 선수</h3>\n<!-- 추가: 선수 · 세부종목 · 최근 주요 성적 · 세계랭킹(기준일) -->\n'
                  '<h3>쿼터 확보 현황</h3>\n<table class="wikitable"><thead><tr><th>세부종목</th><th>확보 인원</th>'
                  '<th>상태</th><th>획득 대회</th></tr></thead><tbody>\n<!-- 추가: 상태는 확정 · 잠정 · 미확보 -->\n</tbody></table>\n'
                  '<h3>남은 예선 일정</h3>\n<!-- 추가: 한국이 출전권을 노릴 수 있는 남은 대회 (시간 순) -->'),
        'refs': '<ol class="references">\n<!-- 추가: 출처 (확인일 포함) -->\n</ol>',
        'links': '<ul>\n<!-- 추가: 공식 페이지 · 대회 정보 · 칼럼 -->\n</ul>',
    }


def event_skeleton(reg, s, e):
    rules = '<!-- 추가: 종목 규정 중 이 세부종목에 해당하는 것 -->'
    if s['file'] == 'oltaekwondo':
        rule_rows = [
            ('D1 · WT 세계 랭킹', '2028년 1월 올림픽 랭킹 체급별 상위 5명'),
            ('D2 · 그랜드슬램 메리트', '2028년 1월 체급별 메리트 랭킹 1위'),
            ('D3 · 대륙 예선', '아시아·유럽·아프리카·아메리카 상위 2명씩, 오세아니아 상위 1명 (체급별 9명). D1·D2로 해당 성별 2명 이상을 확보한 NOC는 참가할 수 없다.'),
            ('D4 · 개최국', '미국에 남녀 각 최소 2명 보장. 미국이 일반 경로로 얻은 출전권 수에 따라 조정된다.'),
            ('D5 · 보편성', '남녀 각 2명, 총 4명. 3자위원회가 배정한다.'),
        ]
        rules = ('<div class="tk-table-wrap tk-compact">'
                 '<table class="wikitable"><thead><tr><th>예선 항목</th><th>예선 방식</th></tr></thead><tbody>\n'
                 + ''.join(f'<tr><th scope="row">{E(label)}</th><td>{E(method)}</td></tr>\n' for label, method in rule_rows)
                 + '</tbody></table></div>\n'
                 + '<div class="tk-table-wrap tk-compact">'
                 + '<table class="wikitable"><thead><tr><th>예선 항목</th><th>합격자 명단</th></tr></thead><tbody>\n'
                 + ''.join(f'<tr><th scope="row">{E(label.split(" · ")[0])}</th><td></td></tr>\n' for label, _ in rule_rows)
                 + '</tbody></table></div>')
    athletes = '<!-- 추가: 선수 · NOC · 근거(랭킹 · 주요 성적). 한국 선수 행은 class="kor" -->'
    if e.get('live', '').startswith('swim:'):
        rules = live_block(e) + '\n' + rules
    elif e.get('live'):
        athletes = live_block(e) + '\n' + athletes
    result = {
        'rules': rules,
        'quota': ('<table class="wikitable"><thead><tr><th>NOC</th><th>선수</th><th>획득 경로</th><th>일자</th></tr></thead>'
                  '<tbody>\n<!-- 추가: 출전권 획득 (기준일 · 남은 쿼터 수 함께 표기) -->\n</tbody></table>'),
        'results': ('<table class="wikitable medals"><thead><tr><th>대회</th><th>금</th><th>은</th><th>동</th></tr></thead>'
                    '<tbody>\n<!-- 추가: 직전 올림픽 · 최근 세계선수권 등. 진행 중이면 대회명 뒤 <span class="live">LIVE</span> -->\n</tbody></table>'),
        'athletes': athletes,
        'refs': '<ol class="references">\n<!-- 추가: 출처 (확인일 포함) -->\n</ol>',
        'links': '<ul>\n<!-- 추가: 공식 페이지 · 대회 정보 · 칼럼 -->\n</ul>',
    }
    if s['file'] == 'oltaekwondo':
        result.pop('quota')
    return result


# ---------------------------------------------------------------- render
def page(title, up, body, desc):
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="{GEN}">
<meta name="description" content="{E(desc)}">
<title>{E(title)}</title>
<link rel="stylesheet" href="{up}{CSS}?v={css_ver()}">
</head>
<body>
<header class="site"><a href="{up}index.html">{SITE}</a><form class="site-search" action="{up}explore.html" role="search"><input type="search" name="q" placeholder="문서 검색" aria-label="문서 검색"><button type="submit">검색</button></form><nav><a href="{up}explore.html">탐색</a><a href="{up}updates.html">갱신 현황</a></nav></header>
<main class="article">
{body}
</main>
</body>
</html>
'''


# 랭킹 카드의 출전 순서·자격·음영·대한민국 줄·전체 펼치기는 tools/oqr.py (OQR 공용 장치, 허브별 설정 oqr.CONFIG).
# 올림픽 출전권 범위 행은 연초록 (class="qual", css/site.css --qual). 흑백 원칙의 예외 (PRINCIPLES.md 0-1).
# 넓은 화면 격자에서 줄을 나눌 허브: 랭킹 이름에 든 낱말 순서대로 묶어 묶음마다 새 줄에서 시작 (모바일은 원래대로 쌓임).
# 묶음은 낱말 하나 또는 낱말 여러 개의 튜플(모두 들어 있어야 함).
GRID_ROWS = {'wishorttrack.html': ['종합', ' 500m', '1000m', '1500m', '계주'], 'wispeedskating.html': [' 500m', '1000m', '1500m', '장거리', '매스스타트', '팀 '], 'olbadminton.html': ['단식', '복식'], 'olshooting.html': ['권총', '소총'], 'olarchery.html': ['개인', '단체', '혼성'],
             'olfencing.html': [('남자', '단체'), ('남자', '개인'), ('여자', '단체'), ('여자', '개인')],
             'oljudo.html': ['남자', '여자', '혼성'], 'oltabletennis.html': ['단식', '복식'], 'olgolf.html': ['개인', '혼성']}
# 묶음 안의 카드 순서 (이름에 든 낱말 순). 펜싱은 열마다 같은 종목이 오게 해서 단체 카드 바로 밑에 같은 종목 개인 카드가 온다.
GRID_ORDER = {'olfencing.html': ['에페', '플뢰레', '사브르']}
# 선수 이름이 길어 4열에서 줄바꿈이 심한 허브는 3열로, 본문 폭도 조금 넓힌다 (css/site.css .rank-grid.cols3).
GRID_COLS3 = {'olfencing.html', 'oljudo.html'}
# 열이 많은 표를 쓰는 허브는 격자 칸을 넓힌다 (한 줄에 2~3개).
GRID_WIDE = {'olweightlifting.html'}
# 연초록 범례 뒤에 붙는 허브별 기준 설명.
QUAL_NOTE = {'olshooting.html': '사격은 2026 도하 세계선수권에서 국가 출전권을 딴 선수를 칠했다 (출전권은 국가 몫). 이 랭킹 자체로 주는 출전권은 종목당 1장(2028.05.01).',
             'olweightlifting.html': '역도는 잠정 OQR 상위 8명.',
             'wispeedskating.html': '스피드스케이팅은 2030 예선 규정이 아직 없어 이번 시즌 ISU 월드컵 순위에 2026 방식(500·1000·1500m 국가당 3명, 매스스타트 국가당 2명, 팀 추월 8팀·국가당 1팀)을 그대로 적용해 칠했다. 신설 팀 스프린트는 칠하지 않는다. 2030 출전권은 2029–30 시즌 지정 월드컵으로 정해진다.',
             'wishorttrack.html': '쇼트트랙은 2030 예선 규정이 아직 없어 이번 시즌 ISU 월드투어 순위에 2026 방식(세부종목 국가당 3명, 계주 8팀·혼성 계주 12팀, 국가당 1팀)을 그대로 적용해 칠했다. 2030 출전권은 2029–30 시즌 지정 대회로 정해진다.',
             'olskateboard.html': '스케이트보딩은 World Skate WSR에 LA28 규정을 적용한 예상이다. 국가당 3명까지 위에서부터 20명을 칠하고, 20명 안에 대표가 없는 대륙은 그 대륙 최상위 선수가 마지막 랭킹 자리를 대신한다. 개최국 미국이 20명 안에 없으면 미국 최상위 1명을 더했다. 보편성 1명과 2단계(2028.03.31~06.11) 결과는 반영하지 않았다.',
             'olgolf.html': '골프는 IGF 올림픽 골프 랭킹(OGR) 트래커의 올림픽 순번 60위까지를 칠했다. 이 순번은 국가 상한(15위 안 최대 4명, 그 밖은 국가당 2명)을 이미 적용한 것이다. 혼성 단체는 남녀 모두 60위 안에 선수가 있는 국가를 남녀 최고 순위의 합으로 줄 세운 예상이며, 개최국 미국을 포함한 16팀을 칠했다. 대륙 보장 자리는 트래커 순번을 그대로 따랐다.',
             'oltabletennis.html': '탁구는 예선 대회(대륙 예선·세계 예선·혼성 단체 월드컵) 전이라, 지금 ITTF 세계랭킹에 LA28 규정을 적용해 출전권 예상 행을 칠했다. 단식은 국가당 2명까지 남긴 상위 20명, 복식·혼합복식은 개최국 미국 1조와 대륙별 최고 1조, 나머지를 랭킹 순으로 채운 16조다 (국가당 1조, 혼합복식은 세계 8위 안 2조면 2조). 두 나라 선수가 함께 친 조는 올림픽에 나갈 수 없어 칠하지 않았고, 혼성 단체 결과로 정해지는 단식 자리와 실제 예선 대회 결과는 반영하지 않았다. 러시아(RUS)는 ITTF 랭킹 그대로 넣었다 (LA28 출전 자격은 미정).',
             'olfencing.html': '펜싱은 예선 기간(2027-04-01~2028-04-01) 전이라, 지금 FIE 공식 랭킹에 LA28 규정을 적용해 출전권 예상 행을 칠했다. 단체는 상위 4팀과 5~24위 존별 최고 1팀, 개인은 단체 출전국 3명씩과 AOR(단체 출전국을 뺀 국가당 1명) 상위 2명·존별 최고 1명이다. 존 예선 4명과 개최국 6석은 반영하지 않았고, 러시아(RUS)는 FIE 랭킹 그대로 넣었다 (LA28 출전 자격은 미정).',
             'olarchery.html': '양궁은 2026 아시안게임에서 국가 출전권을 딴 선수·팀을 칠했다 (출전권은 국가 몫). 세계랭킹으로 주는 출전권은 컴파운드 혼성 2팀뿐이라, 그 표만 개최국 미국과 지금 순위 기준 랭킹 출전권 예상 2팀(덴마크·네덜란드)을 함께 칠했다.',
             'oltaekwondo.html': '태권도는 올림픽 랭킹에서 국가당 1명씩 상위 5명, 그랜드슬램 메리트 포인트는 1위(1위가 이미 상위 5에 들면 2위, 국가당 1명). JT 기준 예상.',
             'oljudo.html': '유도는 국가별 1명씩 거른 상위 16개국을 보이고, 자격 열이 직행·개최국·대륙 쿼터인 행을 칠했다. 펼치면 국가 중복을 포함한 전체 순위가 나온다. 남자는 IJF 공식 QS 표시, 여자는 Totallympics 집계 예상.',
             'olbadminton.html': '배드민턴은 국가당 2명(조)이 가능한 시드, 단식 16번째·복식 8번째까지 칠했다. 표에 나온 선수·조는 모두 지금 순위대로라면 출전권 범위다.'}
QUAL_NOTE_DEFAULT = ('Totallympics 집계가 공식 예선 규정을 지금 순위에 적용해 랭킹·대륙·개최국 쿼터로 표시한 행이다. '
                     '다른 경로로 이미 확보한 행과 예선 대회 진출 표시는 칠하지 않았다.')
# 랭킹 항목에 "show"(정수)가 있으면 그 표만 그 인원까지 보인다. 원칙: 그 랭킹으로 정해지는 본선 쿼터가
# 20 안팎 이하이면 2배수, 20을 넘으면 1배수 (예: 배드민턴 단식 35 → 35명, 복식 16조 → 32조).


import oqr  # noqa: E402  (tools/oqr.py)


def related_block(s, today=None):
    """관련 대회·랭킹 (자동): 일정 자료(index-schedule)와 랭킹 자료(la28-ranking-details)에서 종목별로 가져온다."""
    today = today or date.today().isoformat()
    html_parts = []
    sched = _json('data/index-schedule.json') or {'events': []}
    evs = [x for x in sched['events'] if x['sport'] == s['file'] and (x.get('end') or x['start']) >= today]
    if evs:
        rows = ''.join(
            f'<tr><td>{E(x["start"])}{("–" + E(x["end"][5:])) if x.get("end") else ""}</td>'
            f'<td>{E(x["title"])}</td><td>{E(x.get("kind", ""))}</td></tr>'
            for x in sorted(evs, key=lambda x: x['start'])[:8])
        html_parts.append('<h3>관련 대회</h3><table class="wikitable narrow"><thead><tr><th>기간</th><th>대회</th><th>경로</th></tr></thead>'
                          f'<tbody>{rows}</tbody></table>')
    d = _json('data/la28-ranking-details.json') or {'rankings': []}
    # 카드 아래에 붙는 보조 순위 (예: 태권도 체급별 그랜드슬램 메리트 포인트 상위 4). attachTo = 붙일 랭킹 이름.
    addons = [a for a in (_json('data/ranking-addons.json') or {}).get('addons', []) if a.get('page') == hub_path(s) and a.get('rows')]

    def rank_rows(rows, score_label='점수', qual=(), extra=None, status=False):
        """qual: 연초록으로 칠할 행의 id 모음. extra: (머리글 목록, 행 → 칸 값 목록) 덧붙일 열 (예: 역도 평균·평균 순위)."""
        heads, cells = extra or ([], None)
        body = ''
        for row in rows:
            cls = ' '.join(c for c, on in (('kor', row.get('noc') == 'KOR'), ('qual', id(row) in qual)) if on)
            cls = f' class="{cls}"' if cls else ''
            more = ''.join(f'<td>{E(v)}</td>' for v in cells(row)) if cells else ''
            if status:
                more += f'<td>{E(row.get("status", ""))}</td>'
            body += f'<tr{cls}><td>{E(row.get("rank", ""))}</td><td>{E(row.get("name", ""))}</td><td>{E(row.get("noc", ""))}</td><td>{E(row.get("score", ""))}</td>{more}</tr>'
        th = ''.join(f'<th>{E(h)}</th>' for h in heads) + ('<th>자격</th>' if status else '')
        return (f'<table class="wikitable narrow"><thead><tr><th>순위</th><th>선수·팀</th><th>NOC</th><th>{E(score_label)}</th>{th}</tr></thead>'
                f'<tbody>{body}</tbody></table>')
    page = hub_path(s)

    def name_key(x):
        return (x.get('noc'), frozenset(t.lower() for t in str(x.get('name', '')).replace('-', ' ').split()))

    def full_block(res, score_label, extra):
        """기본 화면에서 가려진 행(국가 중복·표시 인원 밖)이 있으면 원 랭킹 전체를 접힌 상자로 (JS 없이 details)."""
        if not res['cfg'].get('full') or not res['hidden']:
            return ''
        what = '국가 중복 포함' if res['blocked_any'] else '원 랭킹'
        size = f'{res["total"]}명' if len(res['full']) >= res['total'] else f'{res["total"]}명 중 상위 {res["cfg"]["fullMax"]}명과 대한민국'
        return (f'<details class="rank-full"><summary>전체 순위 펼치기 ({size}, {what})</summary>'
                + rank_rows(res['full'], score_label, res['qual'], extra, res['cfg'].get('statusCol')) + '</details>')
    cards = []  # 랭킹 표는 카드로 묶어 넓은 화면에서 격자(최대 4열)로 보인다 (css/site.css .rank-grid). 모바일은 세로로 쌓인다.
    any_qual = False
    for r in d['rankings']:
        if r.get('page') != hub_path(s) or not r.get('rows'):
            continue
        extra, merged, notes = '', None, []
        mine = [a for a in addons if a.get('attachTo') == r.get('name')]
        res = oqr.apply(page, r, mine)
        for a in mine:
            label = f'{E(a["sourceLabel"])} ' if a.get('sourceLabel') else ''
            if a.get('merge'):
                # 보조 순위를 따로 싣지 않고 본 표 오른쪽 열로 붙인다 (NOC와 이름 낱말로 맞춤). 맞는 선수가 없으면 —.
                look = {name_key(x): x for x in a['rows']}
                merged = (a.get('mergeHeads', [a.get('scoreLabel', '점수'), '순위']),
                          lambda row, look=look: [look[name_key(row)].get('score', '') if name_key(row) in look else '—',
                                                  look[name_key(row)].get('rank', '') if name_key(row) in look else '—'])
                notes.append(f'{E(a.get("title", ""))}: {E(a.get("updated", ""))} · <a href="{E(a.get("source", ""))}">{label}원문</a>'
                             + (f' · {E(a["note"])}' if a.get('note') else ''))
                continue
            note = f' · {E(a["note"])}' if a.get('note') else ''
            arows = res['addons'].get(id(a), a['rows'])
            extra += (f'<h4>{E(a.get("title", ""))}</h4><p class="note">기준: {E(a.get("updated", ""))} · <a href="{E(a.get("source", ""))}">{label}원문</a>{note}</p>'
                      + rank_rows(arows, a.get('scoreLabel', '점수'), {id(x) for x in arows if x.get('qual') is True},
                                  None, res['cfg'].get('statusCol') and any(x.get('status') for x in arows)))
        table = rank_rows(res['view'], r.get('scoreLabel', '점수'), res['qual'], merged, res['cfg'].get('statusCol'))
        any_qual = any_qual or 'class="qual"' in table or ' qual"' in table
        if r.get('statusNote'):
            notes.insert(0, E(r['statusNote']))
        more_note = ''.join(f'<br>{x}' for x in notes)
        kt = res['korea']
        if kt:
            # 표 밑 한 줄: 출전권 범위 밖이어도 그 체급 대한민국 최고 순위 선수.
            table_tail = (f'<p class="note kor-top">대한민국 최고 순위: {E(kt.get("name", ""))} · {E(kt.get("rank", ""))}위 · '
                          + (f'{E(kt.get("score", ""))}점' if r.get('scoreLabel', '점수') == '점수' else f'{E(r["scoreLabel"])} {E(kt.get("score", ""))}')
                          + (f' · {E(kt["status"])}' if kt.get('status') else '')
                          + (f' ({E(kt["source"])})' if kt.get('source') else '') + '</p>')
        else:
            table_tail = ''
        cards.append(f'<div class="rank-card"><h3>{E(r.get("name", ""))}</h3><p class="note">기준: {E(r.get("updated", ""))} · <a href="{E(r.get("source", ""))}">원문</a>{more_note}</p>'
                     + table + table_tail + full_block(res, r.get('scoreLabel', '점수'), merged) + extra + '</div>')
    if cards:
        if any_qual:
            html_parts.append('<p class="note"><span class="qual-key">연초록</span> 행은 지금 순위대로라면 올림픽 출전권을 받는 범위다.'
                              + f' {E(QUAL_NOTE.get(page, QUAL_NOTE_DEFAULT))}' + '</p>')
        grid = 'rank-grid wide' if page in GRID_WIDE else 'rank-grid cols3' if page in GRID_COLS3 else 'rank-grid'
        groups = GRID_ROWS.get(page)
        if groups:
            # 줄 나누기: 이름에 든 낱말 순서대로 묶는다 (예: 배드민턴 단식 한 줄, 복식 한 줄). 어느 낱말도 없으면 맨 뒤 묶음.
            names = [r.get('name', '') for r in d['rankings'] if r.get('page') == page and r.get('rows')]
            has = lambda nm, w: all(x in nm for x in (w if isinstance(w, tuple) else (w,)))
            pick = lambda nm: next((i for i, w in enumerate(groups) if has(nm, w)), len(groups))
            order = GRID_ORDER.get(page, [])
            rank = lambda nm: next((i for i, w in enumerate(order) if w in nm), len(order))
            for g in range(len(groups) + 1):
                part = [c for c, nm in sorted([(c, nm) for c, nm in zip(cards, names) if pick(nm) == g], key=lambda t: rank(t[1]))]
                if part:
                    html_parts.append(f'<div class="{grid}">\n' + '\n'.join(part) + '\n</div>')
        else:
            html_parts.append(f'<div class="{grid}">\n' + '\n'.join(cards) + '\n</div>')
    if not html_parts:
        return ''
    return '<section id="related">\n<h2>관련 대회 · 랭킹</h2>\n' + '\n'.join(html_parts) + '\n</section>'


WINTER_LIVE = {'wishorttrack': 'short-track', 'wispeedskating': 'speed-skating', 'wifigure': 'figure-skating', 'wisnowboard': 'snowboard',
               'wialpine': 'alpine', 'wicrosscountry': 'cross-country', 'wiskijumping': 'ski-jumping', 'wifreestyle': 'freestyle',
               'wibiathlon': 'biathlon', 'wibobsleigh': 'bobsleigh', 'wiskeleton': 'skeleton', 'wiluge': 'luge'}
def _guide_targets():
    """data/sport-guides.json에 등록된 하위 문서 (허브·세부종목 문서의 '문서 안내'가 링크해도 되는 무시 대상)."""
    g = _json('data/sport-guides.json') or {}
    out = set()
    for k, v in g.items():
        if k.startswith('_'):
            continue
        out |= {grp['doc'] for grp in v['groups']} | {u for u, _, _ in v['stages']}
        out |= {u for c in v['docs'] for u, _, _ in c['links']}
        out |= {v['detail'][0].format(code=e['code']) for grp in v['groups'] for e in grp['events']}
    return out


GUIDE_TARGETS = _guide_targets()
NAV_PAGES = {'explore.html', 'updates.html'}
MENU_PAGES = {'summer-live.html', 'la28-qualification.html'}  # 하계 메뉴 페이지 (tools/summer_pages.py)
WINTER_CALENDAR_ONLY = {'bobsleigh', 'skeleton', 'luge'}  # 일정만 수집 (결과는 공식 페이지)


def winter_live_block(s, today=None):
    """실시간 일정·결과 (자동): tools/winter/collect.py가 모은 data/winter/에서 이번 시즌 대회와 한국 선수 기록을 가져온다."""
    sport = WINTER_LIVE.get(s['file'])
    cal = _json('data/winter/calendar.json') if sport else None
    if not cal or sport not in cal.get('sports', {}):
        return ''
    today = today or date.today().isoformat()
    center = f'winter/#sport={sport}'
    evs = cal['sports'][sport]['events']
    if sport == 'figure-skating':
        evs = [e for e in evs if 'Junior' not in (e.get('category') or '') + e['name']]
    def status(e):
        if e.get('state') == 'Cancelled': return '취소'
        if e['start'] <= today <= e['end'] or e.get('state') == 'Live': return '<b>진행 중</b>'
        return '종료' if e['end'] < today else '예정'
    rows = ''.join(
        f'<tr><td>{E(e["start"])}{("–" + E(e["end"][5:])) if e["end"] != e["start"] else ""}</td>'
        f'<td><a href="winter/#sport={sport}&amp;e={E(e["id"])}">{E(e["name"])}</a></td><td>{E(e.get("city", ""))} ({E(e.get("country", ""))})</td><td>{status(e)}</td></tr>'
        for e in evs)
    lead = (f'{E(cal.get("season", ""))} 시즌 국제연맹 공식 일정을 자동으로 모은다. 경기 결과는 각 대회의 공식 페이지에서 본다. '
            if sport in WINTER_CALENDAR_ONLY else
            f'{E(cal.get("season", ""))} 시즌 국제연맹 공식 일정·결과를 대회 기간에 약 10분마다 자동으로 모은다. 경기별 결과·한국 선수 기록은 ')
    out = [f'<p>{lead}<a href="{center}">동계 실시간 센터</a>에서 종목별로 펼쳐 볼 수 있다.</p>',
           f'<table class="wikitable"><thead><tr><th>기간</th><th>대회</th><th>개최지</th><th>상태</th></tr></thead><tbody>{rows}</tbody></table>']
    season = _json(f'data/winter/season-{sport}.json')
    if season and season.get('medals'):
        kor = next((m for m in season['medals'] if m[0] == 'KOR'), None)
        if kor:
            out.append(f'<p>대한민국 시즌 메달: 금 {kor[1]} · 은 {kor[2]} · 동 {kor[3]} '
                       f'(<a href="winter/#tab=season&amp;sport={sport}">시즌 정리</a>)</p>')
    return '<section id="winter_live">\n<h2>이번 시즌 대회 (실시간)</h2>\n' + wrap_tables('\n'.join(out)) + '\n</section>'

_W_TITLE = [(r"Women's", '여자'), (r"Men's", '남자'), (r'Giant Slalom', '대회전'), (r'Super G', '슈퍼대회전'), (r'Slalom', '회전'),
            (r'Downhill', '활강'), (r'Alpine Combined', '복합'), (r'^1st 500m', '500m 1차'), (r'^2nd 500m', '500m 2차'), (r'Elimination Mass Start', '매스스타트'), (r'Mass Start', '매스스타트'),
            (r'Team Pursuit', '팀추월'), (r'Team Sprint', '팀 스프린트'), (r'Mixed Relay', '혼성 계주'), (r'Relay', '계주'),
            (r'Ice Dance', '아이스댄스'), (r'Pairs', '페어'), (r'\b(Women|Men|Ladies)\b', lambda m: {'Women': '여자', 'Ladies': '여자', 'Men': '남자'}[m.group(1)]),
            (r'\bMixed\b', '혼성')]


def _w_title(t):
    for pat, rep in _W_TITLE:
        t = re.sub(pat, rep, t)
    return re.sub(r'(\d) m$', r'\1m', re.sub(r'(\d) m ', r'\1m ', t)).strip()


def winter_season_section(s):
    """동계 허브 '예선 일정' 섹션 본문 (자동): 이번 시즌 대회별 메달리스트. data/winter/season-<종목>.json에서 만든다.
    예전에는 이 자리에 2026-10-17에 멈춘 수집 결과가 고정돼 있었다. 결과가 하나도 없으면 ''(기존 내용 유지)."""
    sport = WINTER_LIVE.get(s['file'])
    season = _json(f'data/winter/season-{sport}.json') if sport else None
    if not season:
        return ''
    names = _json('data/winter/names-ko.json') or {}
    done = [e for e in season['events'] if any(p.get('podium') for p in e.get('podiums') or [])]
    if not done:
        return ''
    def who(p):
        n = names.get(p['name']) or p['name']
        n = f'<b>{E(n)}</b>' if p['noc'] == 'KOR' else E(n)
        return f'{n} <span class="noc">{E(p["noc"])}</span>' + (f' <span class="small">{E(p["time"])}</span>' if p.get('time') else '')
    out = ['<!-- generated: winter-season -->',
           f'<h3>{E(season.get("season", ""))} 시즌 대회별 메달리스트</h3>',
           f'<p>국제연맹 공식 결과에서 자동으로 만든다(대회 기간 약 10분마다 갱신). 한국 선수는 굵게 표시한다. '
           f'라운드별 결과와 한국 선수 전체 기록은 <a href="winter/#sport={sport}">동계 실시간 센터</a>에서 본다.</p>']
    kor = next((m for m in season.get('medals') or [] if m[0] == 'KOR'), None)
    if kor:
        out.append(f'<p>대한민국 시즌 합계: 금 {kor[1]} · 은 {kor[2]} · 동 {kor[3]}</p>')
    for i, e in enumerate(reversed(done)):  # 최근 대회부터, 가장 최근 대회만 펼쳐 둔다
        rows = ''
        for p in e['podiums']:
            pod = {x['rank']: x for x in p.get('podium') or []}
            if not pod:
                continue
            rows += f'<tr><th>{E(_w_title(p["title"]))}</th>' + ''.join(f'<td>{who(pod[r]) if r in pod else "—"}</td>' for r in (1, 2, 3)) + '</tr>'
        k = [sum(1 for p in e['podiums'] for x in p.get('podium') or [] if x['noc'] == 'KOR' and x['rank'] == r) for r in (1, 2, 3)]
        ksum = f' · 한국 금 {k[0]} 은 {k[1]} 동 {k[2]}' if sum(k) else ''
        out.append(f'<details{" open" if i == 0 else ""}><summary>{E(e["start"])}–{E(e["end"][5:])} {E(e["name"])} · {E(e.get("city", ""))} ({E(e.get("country", ""))}){ksum}</summary>'
                   f'<table class="wikitable medals"><thead><tr><th>세부종목</th><th>금</th><th>은</th><th>동</th></tr></thead><tbody>{rows}</tbody></table></details>')
    return wrap_tables('\n'.join(out))


def summary_figure(s):
    """하계 허브 첫머리 '한눈에 보기' 그림 (data/summer-summary.json, tools/summary_svg.py가 SVG를 만든다)."""
    data = _json('data/summer-summary.json') or {}
    if s['file'] not in data or not (ROOT / f'assets/summary/{s["file"]}.svg').exists():
        return ''
    from summary_svg import figure
    return figure(s['file'], s['name'], data[s['file']])


def qualified_block(s):
    """LA28 출전 확정 표 (data/la28-qualified.json, tools/qualified.py)."""
    from qualified import block
    return block(s['file'])


def private_block(s):
    """사설 랭킹 한국 현황 (data/private-rankings/, tools/private_rankings.py)."""
    from private_rankings import hub_block
    return hub_block(s['file'])


def results_block(s):
    """2026 주요 대회 결과 (data/summer-live.json, tools/summer_live.py)."""
    from summer_live import hub_block
    return hub_block(s['file']) if s.get('season') == 'summer' else ''


def domestic_block(s):
    """부록: 국내 대회 우승자 (data/domestic-winners.json, tools/domestic.py)."""
    from domestic import hub_block
    return wrap_tables(hub_block(s['file']))


def pathways_block(s):
    """구기 종목 LA28 예선 단계 (data/team-pathways.json, tools/pathways.py)."""
    from pathways import block
    return block(s['file'])


def guide_block(s):
    """종목 문서 안내 (data/sport-guides.json, tools/sport_guide.py)."""
    from sport_guide import hub_block
    return hub_block(s['file'])


def event_guide_block(s, e):
    from sport_guide import event_block
    return event_block(s['file'], e['file'])


def render_sections(defs, parts):
    toc, out = [], []
    titles = parts.get('__titles__', {})
    extra = [k for k in parts if k not in {d[0] for d in defs} | {'__titles__', 'infobox', 'intro', 'related', 'winter_live', 'domestic'}]
    defs = list(defs) + [(k, titles.get(k, k)) for k in extra if k not in {d[0] for d in defs}]
    for sid, title in defs:
        body = wrap_tables(fill_live(parts.get(sid, '')))
        hidden = sid in OPTIONAL and not visible(body)
        if not hidden:
            toc.append(f'<li><a href="#{sid}">{E(title)}</a></li>')
        out.append(f'<section id="{sid}"{" hidden" if hidden else ""}>\n<h2>{E(title)}</h2>\n{body}\n</section>')
    return f'<nav class="toc"><h2>목차</h2><ol>{"".join(toc)}</ol></nav>', '\n'.join(out)


def infobox(caption, rows):
    return f'<aside class="infobox"><table><caption>{E(caption)}</caption><tbody>\n{rows}\n</tbody></table></aside>'


def navbox(title, groups, current=None):
    rows = ''
    for label, links in groups:
        items = ' · '.join(f'<strong>{E(t)}</strong>' if h == current else f'<a href="{E(h)}">{E(t)}</a>' for h, t in links)
        rows += f'<tr><th>{E(label)}</th><td>{items}</td></tr>'
    return f'<nav class="navbox"><table><caption>{title}</caption><tbody>{rows}</tbody></table></nav>'


def season_navbox(reg, season, up, current=None):
    g = reg[season]
    links = [(up + hub_path(s), s['name']) for s in g['sports']]
    return navbox(f'{E(g["games"])} 종목', [(g['label'], links)], current)


def place_related(secs, toc, rel, order):
    """관련 대회·랭킹을 예선 규정(rules, 없으면 qualification) 섹션 바로 뒤, 없으면 본문 맨 앞에 넣고 목차에도 넣는다."""
    li = '<li><a href="#related">관련 대회 · 랭킹</a></li>'
    after = next((k for k in ('rules', 'qualification') if f'<section id="{k}"' in secs), None)
    if after:
        i = secs.index(f'<section id="{after}"')
        j = secs.index('</section>', i) + len('</section>')
        secs = secs[:j] + '\n' + rel + secs[j:]
        a = f'<li><a href="#{after}">'
        if a in toc:
            k = toc.index('</li>', toc.index(a)) + len('</li>')
            toc = toc[:k] + li + toc[k:]
        else:
            toc = toc.replace('<ol>', '<ol>' + li, 1)
    else:
        secs = rel + '\n' + secs
        toc = toc.replace('<ol>', '<ol>' + li, 1)
    return secs, toc


def render_hub(reg, s):
    path = ROOT / hub_path(s)
    parts = preserved(path) or {}
    sk = hub_skeleton(reg, s)
    layout_ids = {k for k, _ in hub_sections(s)}
    for k, v in sk.items():
        if k in layout_ids:  # 허브 구조에 없는 빈 기본 섹션(규정·일정·직전 메달 표)은 만들지 않는다
            parts.setdefault(k, v)
    info = parts.get('infobox') or hub_infobox(reg, s)
    g = reg[s['season']]
    def line(label, evs):
        if len(evs) == 1 and evs[0]['name'] == label:  # 단체 구기: 남자 / 여자
            return f'<li><a href="{E(event_path(s, evs[0]))}">{E(label)}</a></li>'
        return (f'<li><b>{E(label)}</b> ' + ' · '.join(
            f'<a href="{E(event_path(s, e))}">{E(short(e, s, label))}</a>' for e in evs) + '</li>')
    lines = ''.join(line(label, evs) for label, evs in event_groups(s))
    basis = f' 세부종목은 {E(g["program_basis"])} 기준이다.' if g.get('program_basis') else ''
    lead = (f'<section id="intro" class="lead"><p>{E(g["games"])} {E(s["name"])}에는 '
            f'<b>{len(s["events"])}개</b> 세부종목이 있다.{basis}</p><ul class="event-list">{lines}</ul></section>')
    gen_schedule = winter_season_section(s)
    if gen_schedule:
        parts = {**parts, 'schedule': gen_schedule}
    toc, secs = render_sections(hub_sections(s), parts)
    rel = related_block(s)
    dom = domestic_block(s)
    if dom:  # 부록은 목차 끝에 넣는다
        toc = toc.replace('</ol></nav>', '<li><a href="#domestic">부록: 국내 대회 우승자</a></li></ol></nav>')
    if rel:  # 예선 근황(관련 대회·랭킹)은 예선 규정 바로 다음에 둔다 (원칙 6장)
        secs, toc = place_related(secs, toc, rel, [k for k, _ in hub_sections(s)])
        rel = ''
    body = '\n'.join(x for x in [
        f'<nav class="crumb"><a href="index.html">목차</a> › {E(s["name"])}</nav>',
        f'<h1>{E(s["name"])} <span class="en">({E(s["name_en"])})</span></h1>',
        '<div class="top">', infobox(s['name'], info), lead, '</div>', summary_figure(s), qualified_block(s), pathways_block(s), guide_block(s), results_block(s), private_block(s), toc, winter_live_block(s), secs, rel, dom,
        season_navbox(reg, s['season'], '', hub_path(s))] if x)
    return path, page(f'{s["name"]} | {g["games"]}', '', body, f'{g["games"]} {s["name"]} 세부종목·예선·한국 현황')


def render_event(reg, s, e):
    path = ROOT / event_path(s, e)
    parts = preserved(path) or {}
    wanted = {k for k, _ in event_sections(s)} | {'infobox', 'intro'}
    for k, v in event_skeleton(reg, s, e).items():
        if k in wanted:  # 이 종목 구성에 없는 빈 섹션은 만들지 않는다
            parts.setdefault(k, v)
    info = parts.get('infobox') or event_infobox(reg, s, e)
    intro = parts.get('intro') or '<p><!-- 추가: 이 세부종목이 무엇인지, 몇 명이 어떻게 겨루는지 2~3문장 --></p>'
    g = reg[s['season']]
    toc, secs = render_sections(event_sections(s), parts)
    groups = [(label, [(e2['file'] + '.html', short(e2, s, label)) for e2 in evs]) for label, evs in event_groups(s)]
    nb = navbox(f'<a href="../{E(hub_path(s))}">{E(s["name"])}</a> 세부종목', groups, e['file'] + '.html')
    body = '\n'.join(x for x in [
        f'<nav class="crumb"><a href="../index.html">목차</a> › <a href="../{E(hub_path(s))}">{E(s["name"])}</a> › {E(e["name"])}</nav>',
        f'<h1>{E(s["name"])} · {E(e["name"])}</h1>',
        '<div class="top">', infobox(e['name'], info), f'<section id="intro" class="lead">\n{intro}\n</section>', '</div>',
        event_guide_block(s, e), toc, secs, nb] if x)
    return path, page(f'{s["name"]} · {e["name"]} | {g["games"]}', '../', body,
                      f'{g["games"]} {s["name"]} {e["name"]} 예선·쿼터·주요 선수')


INDEX_SECTIONS = [('upcoming', '임박한 대회'), ('korea', '한국 출전권'), ('ranking', '랭킹'),
                  ('athletes', '한국 선수 문서'), ('links', '외부 링크')]
INDEX_GENERATED = {'upcoming'}
SPORT_BOLD = {'summer': ['배드민턴', '사격', '양궁', '유도', '태권도', '펜싱'], 'winter': ['쇼트트랙', '컬링', '스노보드']}


def sport_box(reg, season):
    """index 상단 종목 박스. 하계는 첫 줄 볼드 종목 + 줄바꿈 + 가나다순, 동계는 가나다순 한 줄(볼드 표시)."""
    g = reg[season]
    links = {s['name']: hub_path(s) for s in g['sports']}
    bold = [n for n in SPORT_BOLD[season] if n in links]
    link = lambda n: f'<a href="{E(links[n])}">{E(n)}</a>'
    if season == 'summer':
        rest = sorted(n for n in links if n not in bold)
        top = ' · '.join(f'<b>{link(n)}</b>' for n in bold)
        body = f'{top}<br>' + ' · '.join(link(n) for n in rest)
        body += (' · <a href="summer-live.html">🔴 하계 실시간</a>'  # 예선 대회 진행 상황 (tools/summer_pages.py)
                 ' · <a href="la28-qualification.html">📊 랭킹·출전권</a>')  # 출전 확정·예선 랭킹 모음
        caption = f'{E(g["games"])} 종목'
    else:
        names = sorted(links)
        body = ' · '.join(f'<b>{link(n)}</b>' if n in bold else link(n) for n in names)
        body += ' · <a href="winter/">🔴 동계 실시간 센터</a>'  # 일정·결과 자동 수집 앱 (winter/, 원칙 8장 예외)
        caption = f'{E(g["games"])} 종목'
    return (f'<nav class="navbox"><table><caption>{caption}</caption>'
            f'<tbody><tr><th>{E(g["label"])}</th><td>{body}</td></tr></tbody></table></nav>')
SCHEDULE = 'data/index-schedule.json'


def _d(s):
    return s.replace('-', '.')


def render_upcoming(reg, today):
    """임박한 대회 표: data/index-schedule.json에서 만든다. 상태(LIVE · D-n)와 지난 일정 숨김은 스크립트가 오늘 날짜로 다시 계산한다."""
    import datetime as dt
    d = json.loads((ROOT / SCHEDULE).read_text(encoding='utf-8'))
    kinds = d['kinds']
    names = {s['file']: s['name'] for s in sports(reg)}
    rows = ''
    for x in sorted(d['events'], key=lambda x: x['start']):
        end = x.get('end') or x['start']
        if end < today:
            continue
        a, b = dt.date.fromisoformat(x['start']), dt.date.fromisoformat(today)
        status = '<span class="live">LIVE</span>' if x['start'] <= today else f'D-{(a - b).days}'
        when = _d(x['start']) + (f'–{_d(x["end"])[5:]}' if x.get('end') and x['end'][:4] == x['start'][:4]
                                  else f'–{_d(x["end"])}' if x.get('end') else '')
        title = f'<b>{E(x["title"])}</b>' if x.get('major') else E(x['title'])
        rows += (f'<tr data-start="{x["start"]}" data-end="{end}" data-kind="{x["kind"]}"{" class=\"major\"" if x.get("major") else ""}>'
                 f'<td>{when}</td><td><a href="{E(x["sport"])}.html">{E(x.get("label") or names.get(x["sport"], x["sport"]))}</a></td>'
                 f'<td>{E(kinds[x["kind"]])}</td><td class="status">{status}</td><td class="content">{title}</td></tr>\n')
    buttons = '<button type="button" data-kind="" class="on">전체</button>' + ''.join(
        f'<button type="button" data-kind="{k}">{E(v)}</button>' for k, v in kinds.items())
    return (f'<p>진행 중이거나 다가오는 예선 대회·랭킹 기간·마감일. <b>굵은 글씨</b>는 출전권이 많이 걸린 주요 대회다. '
            f'일정 자료: <code>{SCHEDULE}</code></p>\n'
            f'<div class="filters" role="group" aria-label="경로별 보기">{buttons}</div>\n'
            '<table class="wikitable upcoming"><thead><tr><th>날짜</th><th>종목</th><th>경로</th><th>상태</th><th>내용</th></tr></thead>'
            f'<tbody>\n{rows}</tbody></table>\n<p><button type="button" id="upcoming-more">전체 일정 보기</button></p>')


def render_sports_index(reg):
    out = ['<p><input type="search" id="sport-search" placeholder="종목·세부종목 검색 (예: 리커브, judo, 쇼트트랙)" aria-label="종목 검색"></p>']
    for season in ('summer', 'winter'):
        g = reg[season]
        n = sum(len(s['events']) for s in g['sports'])
        rows = ''
        for s in g['sports']:
            kw = ' '.join([s['name_en'].lower()] + [e['name'] for e in s['events']] + s.get('groups', []))
            rows += (f'<tr data-kw="{E(kw)}"><td><a href="{E(hub_path(s))}">{E(s["name"])}</a></td>'
                     f'<td>{E(s["name_en"])}</td><td>{len(s["events"])}</td></tr>')
        note = f' 세부종목은 {E(g["program_basis"])} 기준.' if g.get('program_basis') else ''
        out.append(f'<h3>{E(g["label"])} · {E(g["games"])}</h3><p>{len(g["sports"])}개 종목 · {n}개 세부종목.{note}</p>'
                   f'<table class="wikitable portal sports-table"><thead><tr><th>종목</th><th>영문</th><th>세부종목</th></tr></thead>'
                   f'<tbody>{rows}</tbody></table>')
    return '\n'.join(out)


def live_rankings(_key):
    d = _json('data/la28-ranking-details.json')
    if not d:
        return None
    by = {}
    for r in d['rankings']:
        if not r.get('rows'):
            continue
        x = by.setdefault(r['sport'], {'count': 0, 'kor': 0})
        x['count'] += 1
        if r.get('korea') or any(v.get('noc') == 'KOR' for v in r['rows']):
            x['kor'] += 1
    from urllib.parse import quote
    items = ' · '.join(
        (f'<a href="la28-qualifier-ranking.html?sport={quote(s)}{"&amp;korea=1" if x["kor"] else ""}">'
         + (f'<b>{E(s)}</b>' if x['kor'] else E(s)) + '</a>')
        for s, x in sorted(by.items(), key=lambda kv: (-(kv[1]['kor'] > 0), kv[0])))
    return (f'<p>현재 순위표가 형성된 예선 랭킹 {len(by)}개 종목 ({E(d["generated"][:10])} 기준). '
            f'<b>굵은 글씨</b>는 대한민국이 랭킹에 있는 종목.</p><p>{items}</p>')


LIVE['rankings'] = live_rankings

INDEX_SCRIPT = """<script>
(function(){
  function day(s){var a=s.split('-');return new Date(+a[0],+a[1]-1,+a[2]);}
  var now=new Date(),today=new Date(now.getFullYear(),now.getMonth(),now.getDate());
  var rows=[].slice.call(document.querySelectorAll('table.upcoming tbody tr')),kind='',all=false;
  rows.forEach(function(tr){
    var a=day(tr.dataset.start),b=day(tr.dataset.end),st=tr.querySelector('.status');
    tr.dataset.past=b<today?'1':'';
    st.innerHTML=a<=today?'<span class="live">LIVE</span>':'D-'+Math.round((a-today)/864e5);
  });
  function show(){var n=0;rows.forEach(function(tr){var ok=!tr.dataset.past&&(!kind||tr.dataset.kind===kind);
    if(ok)n++;tr.hidden=!ok||(!all&&n>10);});
    var m=document.getElementById('upcoming-more');if(m)m.textContent=all?'처음 10개만 보기':'전체 일정 보기';}
  document.querySelectorAll('.filters button').forEach(function(btn){btn.addEventListener('click',function(){
    kind=btn.dataset.kind;document.querySelectorAll('.filters button').forEach(function(b){b.classList.toggle('on',b===btn);});show();});});
  var more=document.getElementById('upcoming-more');if(more)more.addEventListener('click',function(){all=!all;show();});
  show();
  var q=document.getElementById('sport-search');
  if(q)q.addEventListener('input',function(){var v=q.value.trim().toLowerCase().replace(/\\s/g,'');
    document.querySelectorAll('.sports-table tbody tr').forEach(function(tr){
      var h=(tr.textContent+' '+tr.dataset.kw).toLowerCase().replace(/\\s/g,'');tr.hidden=!!v&&h.indexOf(v)<0;});});
})();
</script>"""


def render_index(reg, today=None):
    """index: 대문. 임박한 대회·종목 목록·랭킹 블록은 툴이 만들고, 나머지 섹션은 사람이 쓴다.
    예외 규정(원칙 8장): 종목 문서 외 내부 페이지 링크와 스크립트를 허용한다."""
    import datetime as dt
    today = today or dt.date.today().isoformat()
    path = ROOT / 'index.html'
    parts = preserved(path) or {}
    from qualified import korea_box
    gen = {'upcoming': render_upcoming(reg, today), 'korea': korea_box()}
    intro = parts.get('intro') or '<p><!-- 추가: 사이트 소개 --></p>'
    secs = []
    toc = []
    for sid, title in INDEX_SECTIONS:
        body = wrap_tables(gen.get(sid) or fill_live(parts.get(sid, '<!-- 추가 -->')))
        if sid == 'korea':  # 목차 오른쪽 박스
            korea = f'<section id="korea" class="quota-box">\n<h2>{E(title)}</h2>\n{body}\n</section>'
            continue
        toc.append(f'<li><a href="#{sid}">{E(title)}</a></li>')
        secs.append(f'<section id="{sid}">\n<h2>{E(title)}</h2>\n{body}\n</section>')
    body = '\n'.join([
        '<h1>올림픽예선 <span class="en">(LA28 종목별 예선 시스템)</span></h1>',
        sport_box(reg, 'summer'), sport_box(reg, 'winter'),
        f'<section id="intro" class="lead">\n{intro}\n</section>',
        '<div class="toc-row">', f'<nav class="toc"><h2>목차</h2><ol>{"".join(toc)}</ol></nav>', korea, '</div>',
        *secs])
    html_ = page('올림픽예선 | 코리아 올림픽스', '', body, '2028 LA 올림픽·동계 올림픽 종목별 예선, 임박한 대회, 한국 출전권과 랭킹')
    return path, html_.replace('</body>', INDEX_SCRIPT + '\n</body>')


def build():
    reg = load()
    pages = [render_index(reg)]
    for s in sports(reg):
        pages.append(render_hub(reg, s))
        pages += [render_event(reg, s, e) for e in s['events']]
    changed, refused = 0, []
    force = '--force' in sys.argv
    for path, text in pages:
        path.parent.mkdir(parents=True, exist_ok=True)
        old = open(path, encoding='utf-8', newline='').read() if path.exists() else None
        if old != text:
            lost = [] if old is None or force else content_loss(old, text)
            if lost:  # 내용이 줄거나 자동 블록이 사라지는 문서는 쓰지 않는다
                refused.append((path.relative_to(ROOT), lost)); continue
            path.write_text(text, encoding='utf-8', newline='\n')
            changed += 1
    print(f'build: {len(pages)}개 문서, {changed}개 갱신')
    for rel, lost in refused:
        print(f'  ✗ 쓰지 않음 (내용 손실): {rel} → {", ".join(lost)}')
    if refused:
        print(f'  {len(refused)}개 문서를 건너뛰었다. 손실을 확인했으면 --force로 다시 실행한다.')


PROTECTED_BLOCKS = ('summary-figure', 'id="recent-results"', 'id="private-rank"', 'id="la28-qualified"', 'id="la28-pathways"', 'id="sport-guide"', 'id="event-guide"', 'id="winter_live"', 'id="domestic"')
_TXT = lambda s: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()


GENERATED_SECTIONS = {'related', 'winter_live', 'upcoming'}  # 일정에서 만드는 섹션: 대회가 끝나면 줄어드는 것이 정상


def content_loss(old, new):
    """old → new에서 사라지는 것: 내용이 30% 넘게 줄어드는 섹션, 없어지는 섹션, 없어지는 자동 블록."""
    raw = lambda t: {m.group(1): m.group(2) for m in re.finditer(r'<section id="([a-z_0-9]+)"[^>]*>(.*?)</section>', t, re.S)}
    so, rn = {k: _TXT(v) for k, v in raw(old).items()}, raw(new)
    sn = {k: _TXT(v) for k, v in rn.items()}
    auto = GENERATED_SECTIONS | {k for k, v in rn.items() if '<!-- generated:' in v}  # 툴이 자료에서 다시 만드는 섹션
    lost = [f'섹션 {k}' for k, v in so.items() if len(v) > 120 and k not in auto and len(sn.get(k, '')) < len(v) * 0.7]
    lost += [f'블록 {b}' for b in PROTECTED_BLOCKS if b in old and b not in new]
    return lost


# ---------------------------------------------------------------- check / todo
def managed(reg):
    files = {'index.html': ('index', None, None)}
    for s in sports(reg):
        files[hub_path(s)] = ('hub', s, None)
        for e in s['events']:
            files[event_path(s, e)] = ('event', s, e)
    return files


def links_of(rel, text):
    base = Path(rel).parent
    out = []
    for h in re.findall(r'(?:href|src)="([^"]+)"', text):
        if re.match(r'[a-z]+:', h) or h.startswith('#'):
            continue
        target = (base / h.split('#')[0].split('?')[0]).as_posix()
        parts = []
        for p in target.split('/'):
            if p == '..':
                parts.pop() if parts else parts.append('..')
            elif p not in ('', '.'):
                parts.append(p)
        out.append('/'.join(parts))
    return out


def check():
    reg = load()
    files = managed(reg)
    errors = []
    texts = {}
    for rel in files:
        p = ROOT / rel
        if not p.exists():
            errors.append(f'없음: {rel}')
        else:
            texts[rel] = p.read_text(encoding='utf-8')
    # 2. 폴더 안 명단 밖 파일
    for s in sports(reg):
        d = ROOT / s['file']
        if d.is_dir():
            for f in d.iterdir():
                if f'{s["file"]}/{f.name}' not in files:
                    errors.append(f'명단 밖 파일: {s["file"]}/{f.name}')
    # 3. 링크
    graph = {}
    for rel, t in texts.items():
        graph[rel] = []
        for target in links_of(rel, t):
            if target == CSS or target in NAV_PAGES:  # 머리말의 탐색·갱신 현황 (8-5장)
                continue
            if re.search(r'\.(png|jpe?g|webp|gif|svg|pdf)$', target):  # 이미지·첨부 파일은 허용 (존재만 확인)
                if not (ROOT / target).exists():
                    errors.append(f'{rel}: 없는 파일 → {target}')
                continue
            if target == 'winter' and rel.split('/')[0].removesuffix('.html') in WINTER_LIVE:  # 동계 실시간 센터 (원칙 8장 예외와 같은 성격)
                continue
            if target in MENU_PAGES and rel.startswith('ol') and '/' not in rel:  # 하계 허브의 '대회 결과'가 하계 실시간 페이지로
                continue
            if target in GUIDE_TARGETS and target.startswith(rel.split('/')[0].removesuffix('.html') + '-'):  # 문서 안내에 등록된 그 종목 하위 문서 (8-2장)
                continue
            if target not in files:
                if (files[rel][1] is not None and files[rel][1]['file'] == 'oltaekwondo'
                        and re.fullmatch(r'oltaekwondo-p-[a-z0-9-]+\.html', target)
                        and (ROOT / target).is_file()):
                    continue
                if rel != 'index.html':
                    errors.append(f'{rel}: 관리 대상 밖 내부 링크 → {target}')
            elif not (ROOT / target).exists():
                errors.append(f'{rel}: 끊긴 링크 → {target}')
            else:
                graph[rel].append(target)
    seen, stack = {'index.html'}, ['index.html']
    while stack:
        for t in graph.get(stack.pop(), []):
            if t not in seen:
                seen.add(t)
                stack.append(t)
    errors += [f'index에서 도달 불가: {r}' for r in files if r in texts and r not in seen]
    # 4~6. 형식
    for s in sports(reg):
        if hub_path(s) not in graph.get('index.html', []):
            errors.append(f'index.html: 종목 문서 연결 없음 → {hub_path(s)}')
    for rel, t in texts.items():
        kind, s, e = files[rel]
        if kind == 'index':
            continue
        if f'content="{GEN}"' not in t:
            errors.append(f'{rel}: 관리 툴이 만든 문서가 아님 (build 필요)')
            continue
        css = re.findall(r'<link[^>]+rel="stylesheet"[^>]*>', t)
        if len(css) != 1 or CSS not in css[0]:
            errors.append(f'{rel}: 공통 CSS 하나만 써야 함')
        if '<script' in t:
            errors.append(f'{rel}: JavaScript 사용')
        layout_ids = {k for k, _ in (hub_sections(s) if kind == 'hub' else event_sections(s))}
        ids = [i for i in re.findall(r'<section id="([a-z0-9_]+)"', t) if i == 'intro' or i in layout_ids]
        want = ['intro'] + [k for k, _ in (hub_sections(s) if kind == 'hub' else event_sections(s))]
        if ids != want:
            errors.append(f'{rel}: 섹션 순서 {ids} ≠ {want}')
        # Validate local anchors on the taekwondo pages, including headings
        # that look like links and point to sections that have been removed.
        if s['file'] == 'oltaekwondo':
            page_ids = set(re.findall(r'\bid="([^"]+)"', t))
            for href in re.findall(r'<a\b[^>]*\bhref="([^"]*)"', t):
                if not href or re.match(r'^(?:[a-z]+:|//)', href, re.I):
                    continue
                raw_path, _, fragment = href.partition('#')
                target = (Path(rel).parent / raw_path).as_posix() if raw_path else rel
                target = str(Path(target))
                target_text = texts.get(target)
                if target_text is None and (ROOT / target).is_file():
                    target_text = (ROOT / target).read_text(encoding='utf-8')
                if target_text is None:
                    errors.append(f'{rel}: 끊긴 내부 링크 → {href}')
                    continue
                if fragment and not re.search(r'\bid="' + re.escape(fragment) + r'"', target_text):
                    errors.append(f'{rel}: 없는 내부 문서 위치 → {href}')
        if kind == 'hub':
            lead = re.search(r'<section id="intro".*?</section>', t, re.S).group(0)
            n = len(re.findall(r'<a href="' + re.escape(s['file']) + r'/', lead))
            if n != len(s['events']):
                errors.append(f'{rel}: 도입문 세부종목 링크 {n}개 ≠ 명단 {len(s["events"])}개')
    for x in errors:
        print('✗', x)
    print(f'check: 문서 {len(files)}개, 오류 {len(errors)}개')
    return 1 if errors else 0


def todo():
    reg = load()
    for rel in managed(reg):
        p = ROOT / rel
        if not p.exists():
            continue
        t = p.read_text(encoding='utf-8')
        live = t.count('class="live"')
        add = len(re.findall(r'<!-- 추가:', t))
        if live or add:
            print(f'{rel}\tLIVE {live}\t추가 {add}')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'build'
    if cmd == 'build':
        build()
    elif cmd == 'check':
        sys.exit(check())
    elif cmd == 'todo':
        todo()
    elif cmd == 'winter':  # 동계 실시간 블록이 있는 허브만 다시 쓴다 (tools/winter 워크플로)
        reg = load()
        for sp in sports(reg):
            if sp['file'] in WINTER_LIVE:
                path, text = render_hub(reg, sp)
                path.write_text(text, encoding='utf-8', newline='\n')
    elif cmd == 'index':  # 대문만 다시 쓴다 (하계 실시간 워크플로: '한국 출전권' 상자·임박한 대회)
        path, text = render_index(load())
        if path.read_text(encoding='utf-8') != text:
            path.write_text(text, encoding='utf-8', newline='\n')
    else:
        sys.exit(__doc__)
