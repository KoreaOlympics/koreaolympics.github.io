/* IGF 올림픽 골프 랭킹 트래커(rankings.igfdigital.com) → data/igf-golf-rankings.json
   refresh.yml이 Playwright를 깐 뒤 부른다. 남녀 OGR 표(국가 상한을 적용한 올림픽 순번, 60위가 출전선)를 그대로 받는다.
   카드는 tools/update/golf_sync.py가 만든다.  node tools/update/update-igf-rankings.cjs */
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),URL='https://rankings.igfdigital.com/rankings';
const MON={Jan:1,Feb:2,Mar:3,Apr:4,May:5,Jun:6,Jul:7,Aug:8,Sep:9,Oct:10,Nov:11,Dec:12};
async function rows(page){
  await page.waitForFunction(()=>[...document.querySelectorAll('table tr')].filter(r=>r.querySelectorAll('td').length>=7).length>=20,null,{timeout:45000});
  return page.evaluate(()=>[...document.querySelectorAll('table tr')].map(r=>[...r.querySelectorAll('td')].map(td=>td.innerText.replace(/\s+/g,' ').trim())).filter(c=>c.length>=7)
    .map(c=>({rank:parseInt(c[0]),name:c[3].replace(/^[A-Z] (?=[A-Z])/,''),owgr:parseInt(c[4].replace('#','')),points:parseFloat(c[5]),noc:c[6].trim()})));
}
function check(list,label){if(list.length<60||list.slice(0,60).some((r,i)=>r.rank!==i+1||!r.name||!/^[A-Z]{3}$/.test(r.noc)))throw Error(label+' 60위 검증 실패 ('+list.length+'행)');}
async function run(){let browser;try{
  console.log('golf: IGF 트래커 받는 중');
  browser=await chromium.launch({headless:true});const page=await browser.newPage();const apis=[];
  page.on('response',r=>{const u=r.url();if(/api|rank/i.test(u)&&(r.headers()['content-type']||'').includes('json'))apis.push(u.split('?')[0]);});
  await page.goto(URL,{waitUntil:'domcontentloaded',timeout:60000});
  const men=await rows(page);check(men,'남자');
  const body=await page.locator('body').innerText();const m=body.match(/As of\s+(\d{1,2}) (\w{3}) (\d{4})/i);if(!m)throw Error('기준일 없음');
  const asOf=`${m[3]}-${String(MON[m[2][0].toUpperCase()+m[2].slice(1,3).toLowerCase()]).padStart(2,'0')}-${m[1].padStart(2,'0')}`;
  const first=men[0].name;await page.getByRole('tab',{name:/women/i}).click();
  await page.waitForFunction(f=>{const r=[...document.querySelectorAll('table tr')].find(r=>r.querySelectorAll('td').length>=7);return r&&!r.innerText.includes(f);},first,{timeout:30000});
  await page.waitForTimeout(1500);const women=await rows(page);check(women,'여자');
  const dest=path.join(root,'data','igf-golf-rankings.json');
  fs.writeFileSync(dest+'.tmp',JSON.stringify({source:URL,fetchedAt:new Date().toISOString(),asOf,apis:[...new Set(apis)],men,women},null,1)+'\n');fs.renameSync(dest+'.tmp',dest);
  console.log(`golf: IGF OGR ${asOf} 남 ${men.length} · 여 ${women.length}행`);
}catch(e){console.error('golf: '+e.message+' — 기존 파일 유지');process.exitCode=1;}finally{await browser?.close();}}
setTimeout(()=>{console.error('golf: 4분 초과 — 기존 파일 유지');process.exit(1);},240000).unref();
run();
