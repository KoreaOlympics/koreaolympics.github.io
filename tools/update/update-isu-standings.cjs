/* ISU 월드 스탠딩(isu-skating.com/en/{종목}/world-standings/) → data/isu-standings.json
   refresh.yml이 Playwright를 깐 뒤 부른다. 목록 화면에서 이번 시즌 표 목록(제목·번호)을 모으고,
   WANT에 맞는 표만 열어 'View More'를 눌러 가며 행을 읽는다. 카드는 tools/update/isu_sync.py가 만든다.
   node tools/update/update-isu-standings.cjs */
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),BASE='https://isu-skating.com/en/';
// 종목별로 받을 표 (제목 정규식). 목록은 모든 종목을 다 적어 둔다.
const WANT={'short-track':/^(ISU Crystal Globe Classification (Men|Women)|World Tour Classification by discipline .*)\b/i,
            'speed-skating':/^ISU World Cup (500 ?m|1000 ?m|1500 ?m|Long Distances|Mass Start|Team Pursuit|Team Sprint) (Men|Women)\b/i,'figure-skating':/^ISU World Standings (Men|Women|Pairs|Ice Dance) Overall\b/i};
// 헤드리스 표시가 붙은 브라우저에는 'View More'가 행을 더 주지 않는 것으로 보여 보통 크롬처럼 연다
const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const NEED=40;
// Actions의 헤드리스 브라우저에서는 목록이 10개에서 더 펼쳐지지 않는다. 2026/27 시즌 표 번호를 원격 브라우저로 확인해 적어 둔다
// (목록 제목의 시즌이 같을 때만 보탠다. 시즌이 바뀌면 번호를 새로 확인한다).
const KNOWN={season:'2026/2027',
  'short-track':{'team/4269':'World Tour Classification by discipline Women Relay 3000 m','team/4270':'World Tour Classification by discipline Mixed Relay 2000 m'},
  'speed-skating':{'team/4492':'ISU World Cup Team Pursuit Men','4493':'ISU World Cup Mass Start Men','team/4494':'ISU World Cup Team Sprint Men',
    '4476':'ISU World Cup 500m Women','4495':'ISU World Cup 1000m Women','4496':'ISU World Cup 1500m Women','4497':'ISU World Cup Long Distances Women',
    'team/4498':'ISU World Cup Team Pursuit Women','4499':'ISU World Cup Mass Start Women','team/4500':'ISU World Cup Team Sprint Women'}};
async function consent(page){ // 쿠키 창이 버튼을 가리면 'View More'가 눌리지 않는다. 필수 쿠키만 남긴다.
  const d=page.locator('#CybotCookiebotDialogBodyButtonDecline, button:has-text("Deny")');
  if(await d.count())await d.first().click({timeout:5000}).catch(()=>{});
}
async function more(page,count){ // 'View More'를 누르고 행 수가 늘 때까지 최대 8초 기다린다
  const b=page.locator('main button:has-text("View More")');if(!await b.count())return false;
  const n=await count();await b.first().evaluate(el=>el.click()).catch(()=>{}); // 고정 머리글이 가려도 눌리도록 DOM click
  for(let i=0;i<16;i++){await page.waitForTimeout(500);if(await count()>n)return true;}return false;
}
async function listing(page,sport){
  await page.goto(`${BASE}${sport}/world-standings/`,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForSelector('main a[href*="world-standings/"], main h3',{timeout:45000}).catch(()=>{});
  await page.waitForTimeout(2500);await consent(page);
  for(let i=0;i<15;i++)if(!await more(page,()=>page.locator('main a h3').count()))break;
  return page.evaluate(()=>[...document.querySelectorAll('main a')].map(a=>({href:a.getAttribute('href')||'',title:(a.querySelector('h3')?.innerText||'').trim()}))
    .filter(x=>x.title&&/^((team|pairs)\/)?\d+\/?$|world-standings\/((team|pairs)\/)?\d+/.test(x.href)));
}
function parse(text){
  const L=text.split('\n').map(s=>s.trim()).filter(Boolean);
  const a=L.findIndex(s=>/^rank$/i.test(s));if(a<0)return null;
  const b=L.findIndex((s,i)=>i>a&&/^total$/i.test(s));if(b<0)return null;
  const heads=L.slice(a,b+1),n=heads.length,rows=[];
  for(let i=b+1;i+n<=L.length;i+=n){const g=L.slice(i,i+n);
    if(!/^\d+$/.test(g[0])||!/^\d+$/.test(g[n-1]))break;
    rows.push({rank:+g[0],name:g[1],noc:g[2],cols:g.slice(3,n-1),total:+g[n-1]});}
  return {heads:heads.slice(3,-1),rows};
}
async function figure(page,url){ // 피겨 표는 Rank·Name·Nation·Points만 있고 행마다 h2 하나다 (페어·아이스댄스는 이름 두 줄)
  await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForSelector('main h2',{timeout:45000});await page.waitForTimeout(1500);await consent(page);
  const rows=(await page.$$eval('main h2',hs=>hs.map(h=>h.innerText.split('\n').map(s=>s.trim()).filter(Boolean))))
    .filter(g=>g.length>=4&&/^\d+$/.test(g[0])&&/^\d+$/.test(g.at(-1))&&/^[A-Z]{3}$/.test(g.at(-2)))
    .map(g=>({rank:+g[0],name:g.slice(1,-2).join(' / '),noc:g.at(-2),cols:[],total:+g.at(-1)}));
  if(!rows.length)throw Error('행을 못 읽음 '+url);
  return {url,heads:[],rows};
}
async function table(page,sport,href){
  const url=`${BASE}${sport}/world-standings/${href.replace(/^.*world-standings\//,'').replace(/\/?$/,'/')}`;
  if(sport==='figure-skating')return figure(page,url);
  await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForFunction(()=>/\btotal\b/i.test(document.querySelector('main')?.innerText||''),null,{timeout:45000});
  await page.waitForTimeout(1500);await consent(page);
  const rows=async()=>(parse(await page.locator('main').innerText())||{rows:[]}).rows.length;
  const r0=await rows();for(let i=0;i<8&&await rows()<NEED;i++)if(!await more(page,rows))break;
  if(!table.logged){table.logged=1;console.log(`isu: View More 버튼 ${await page.locator('main button:has-text("View More")').count()}개, 행 ${r0} → ${await rows()}`);}
  const t=parse(await page.locator('main').innerText());
  if(!t||!t.rows.length)throw Error('행을 못 읽음 '+url);
  if(t.rows.slice(0,5).some(r=>!/^[A-Z]{3}\d?$/.test(r.noc)))throw Error('NOC 열 검증 실패 '+url);
  return {url,...t};
}
async function run(){let browser;try{
  console.log('isu: 월드 스탠딩 받는 중');
  browser=await chromium.launch({headless:true});
  const page=await (await browser.newContext({userAgent:UA,viewport:{width:1366,height:900},locale:'en-US'})).newPage();
  const out={source:BASE,fetchedAt:new Date().toISOString(),sports:{}};
  const dest=path.join(root,'data','isu-standings.json');
  const old=fs.existsSync(dest)?JSON.parse(fs.readFileSync(dest,'utf8')):{sports:{}};
  for(const [sport,want] of Object.entries(WANT)){
    try{
      const list=await listing(page,sport);const tables=[];
      if(list.some(x=>x.title.includes(KNOWN.season)))for(const [href,t] of Object.entries(KNOWN[sport]||{}))
        if(!list.some(x=>x.href.replace(/\/$/,'')===href))list.push({href,title:`${t} ${KNOWN.season}`});
      if(want)for(const x of list.filter(x=>want.test(x.title))){try{tables.push({title:x.title,team:/team\//.test(x.href),...await table(page,sport,x.href)});}
        catch(e){console.error('isu: '+sport+' '+x.title+': '+e.message);}}
      out.sports[sport]={list,tables};console.log(`isu: ${sport} 목록 ${list.length}개 · 표 ${tables.length}개`+(tables[0]?` · ${tables[0].title} 1위 ${tables[0].rows[0].name}`:''));
      if(want&&!tables.length&&old.sports?.[sport])out.sports[sport]=old.sports[sport];
    }catch(e){console.error('isu: '+sport+': '+e.message+' — 기존 자료 유지');if(old.sports?.[sport])out.sports[sport]=old.sports[sport];}
  }
  fs.writeFileSync(dest+'.tmp',JSON.stringify(out,null,1)+'\n');fs.renameSync(dest+'.tmp',dest);
}catch(e){console.error('isu: '+e.message+' — 기존 파일 유지');process.exitCode=1;}finally{await browser?.close();}}
setTimeout(()=>{console.error('isu: 9분 초과 — 기존 파일 유지');process.exit(1);},540000).unref();
run();
