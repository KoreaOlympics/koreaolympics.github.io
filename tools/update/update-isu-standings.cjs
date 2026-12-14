/* ISU 월드 스탠딩(isu-skating.com/en/{종목}/world-standings/) → data/isu-standings.json
   refresh.yml이 Playwright를 깐 뒤 부른다. 목록 화면에서 이번 시즌 표 목록(제목·번호)을 모으고,
   WANT에 맞는 표만 열어 'View More'를 눌러 가며 행을 읽는다. 카드는 tools/update/isu_sync.py가 만든다.
   node tools/update/update-isu-standings.cjs */
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),BASE='https://isu-skating.com/en/';
// 종목별로 받을 표 (제목 정규식). 목록은 모든 종목을 다 적어 둔다.
const WANT={'short-track':/^(ISU Crystal Globe Classification (Men|Women)|World Tour Classification by discipline .*)\b/,
            'speed-skating':null,'figure-skating':null};
const NEED=40;
async function listing(page,sport){
  await page.goto(`${BASE}${sport}/world-standings/`,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForSelector('main a[href*="world-standings/"], main h3',{timeout:45000}).catch(()=>{});
  await page.waitForTimeout(2500);
  for(let i=0;i<15;i++){const b=page.locator('main button:has-text("View More")');if(!await b.count())break;
    const n=await page.locator('main a h3').count();await b.first().click().catch(()=>{});await page.waitForTimeout(1500);
    if(await page.locator('main a h3').count()===n)break;}
  return page.evaluate(()=>[...document.querySelectorAll('main a')].map(a=>({href:a.getAttribute('href')||'',title:(a.querySelector('h3')?.innerText||'').trim()}))
    .filter(x=>x.title&&/^(team\/)?\d+\/?$|world-standings\/(team\/)?\d+/.test(x.href)));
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
async function table(page,sport,href){
  const url=`${BASE}${sport}/world-standings/${href.replace(/^.*world-standings\//,'').replace(/\/?$/,'/')}`;
  await page.goto(url,{waitUntil:'domcontentloaded',timeout:60000});
  await page.waitForFunction(()=>/\btotal\b/i.test(document.querySelector('main')?.innerText||''),null,{timeout:45000});
  await page.waitForTimeout(1500);
  let t=parse(await page.locator('main').innerText());
  for(let i=0;i<8&&t&&t.rows.length<NEED;i++){const b=page.locator('main button:has-text("View More")');if(!await b.count())break;
    await b.first().click().catch(()=>{});await page.waitForTimeout(1500);const u=parse(await page.locator('main').innerText());
    if(!u||u.rows.length<=t.rows.length)break;t=u;}
  if(!t||!t.rows.length)throw Error('행을 못 읽음 '+url);
  if(t.rows.slice(0,5).some(r=>!/^[A-Z]{3}\d?$/.test(r.noc)))throw Error('NOC 열 검증 실패 '+url);
  return {url,...t};
}
async function run(){let browser;try{
  console.log('isu: 월드 스탠딩 받는 중');
  browser=await chromium.launch({headless:true});const page=await browser.newPage();
  const out={source:BASE,fetchedAt:new Date().toISOString(),sports:{}};
  const dest=path.join(root,'data','isu-standings.json');
  const old=fs.existsSync(dest)?JSON.parse(fs.readFileSync(dest,'utf8')):{sports:{}};
  for(const [sport,want] of Object.entries(WANT)){
    try{
      const list=await listing(page,sport);const tables=[];
      if(want)for(const x of list.filter(x=>want.test(x.title))){try{tables.push({title:x.title,team:/team\//.test(x.href),...await table(page,sport,x.href)});}
        catch(e){console.error('isu: '+sport+' '+x.title+': '+e.message);}}
      out.sports[sport]={list,tables};console.log(`isu: ${sport} 목록 ${list.length}개 · 표 ${tables.length}개`+(tables[0]?` · ${tables[0].title} 1위 ${tables[0].rows[0].name}`:''));
      if(want&&!tables.length&&old.sports?.[sport])out.sports[sport]=old.sports[sport];
    }catch(e){console.error('isu: '+sport+': '+e.message+' — 기존 자료 유지');if(old.sports?.[sport])out.sports[sport]=old.sports[sport];}
  }
  fs.writeFileSync(dest+'.tmp',JSON.stringify(out,null,1)+'\n');fs.renameSync(dest+'.tmp',dest);
}catch(e){console.error('isu: '+e.message+' — 기존 파일 유지');process.exitCode=1;}finally{await browser?.close();}}
setTimeout(()=>{console.error('isu: 5분 초과 — 기존 파일 유지');process.exit(1);},300000).unref();
run();
