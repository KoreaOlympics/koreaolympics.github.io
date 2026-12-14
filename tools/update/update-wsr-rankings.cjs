/* World Skate 월드 스케이트보딩 랭킹(WSR, wyldata.com/iframes/wsr) → data/wsr-rankings.json
   refresh.yml이 Playwright를 깐 뒤 부른다. 남녀 파크·스트리트 4개 표를 받는다 (스크롤로 최대 200위).
   카드는 tools/update/skate_sync.py가 만든다.  node tools/update/update-wsr-rankings.cjs */
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../..'),URL='https://wyldata.com/iframes/wsr';
async function read(page){
  return page.evaluate(()=>{const m=document.querySelector('main');if(!m)return[];
    const out=[];for(const r of m.querySelectorAll(':scope > div > div, :scope > div')){const t=r.innerText.split('\n').map(s=>s.trim()).filter(Boolean);
      if(t.length<4||!/^\d+$/.test(t[0])||!/^[\d,]+$/.test(t[1]))continue;const noc=t.find(s=>/^[A-Z]{3}$/.test(s));
      out.push({rank:+t[0],points:+t[1].replace(/,/g,''),name:t[2],noc:noc||''});}
    const seen=new Set();return out.filter(r=>!seen.has(r.rank)&&seen.add(r.rank));});
}
async function list(page){
  await page.waitForFunction(()=>/\n1\n[\d,]+\n/.test('\n'+(document.querySelector('main')?.innerText||'')),null,{timeout:45000});
  let rows=await read(page),n=0;
  for(let i=0;i<25&&rows.length<200;i++){await page.mouse.wheel(0,6000);await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));await page.waitForTimeout(700);
    const more=await read(page);if(more.length===rows.length&&++n>=3)break;if(more.length>rows.length)n=0;rows=more;}
  return rows;
}
function check(rows,label){if(rows.length<25||rows.slice(0,25).some((r,i)=>r.rank!==i+1||!r.name||!r.noc))throw Error(label+' 25위 검증 실패 ('+rows.length+'행)');}
async function run(){let browser;try{
  console.log('skate: WSR 받는 중');
  browser=await chromium.launch({headless:true});const page=await browser.newPage();
  await page.goto(URL,{waitUntil:'domcontentloaded',timeout:60000});
  const data={source:URL,fetchedAt:new Date().toISOString(),events:{}};
  // 첫 화면은 남자 스트리트. 필터를 바꾼 뒤에는 1위 이름이 바뀔 때까지 기다린다 (안 바뀌면 검증에서 걸린다).
  let prev=null;
  for(const [g,gv,d,dv] of [['men','Male','street','Street'],['men','Male','park','Park'],['women','Female','park','Park'],['women','Female','street','Street']]){
    const sel=page.locator('select');await sel.nth(0).selectOption({label:gv});await sel.nth(1).selectOption({label:dv});
    await page.evaluate(()=>window.scrollTo(0,0));
    if(prev)await page.waitForFunction(p=>{const m=document.querySelector('main');return m&&m.innerText.trim()&&!m.innerText.slice(0,200).includes(p);},prev,{timeout:30000}).catch(()=>{});
    await page.waitForTimeout(2000);
    const rows=await list(page);prev=rows[0]?.name;check(rows,g+' '+d);data.events[g+'_'+d]=rows;console.log(`skate: ${g} ${d} ${rows.length}행 · 1위 ${rows[0].name}`);
  }
  const first=Object.values(data.events).map(r=>r[0].name);if(new Set(first).size<4)throw Error('필터가 바뀌지 않음: '+first.join(', '));
  const dest=path.join(root,'data','wsr-rankings.json');fs.writeFileSync(dest+'.tmp',JSON.stringify(data,null,1)+'\n');fs.renameSync(dest+'.tmp',dest);
}catch(e){console.error('skate: '+e.message+' — 기존 파일 유지');process.exitCode=1;}finally{await browser?.close();}}
setTimeout(()=>{console.error('skate: 4분 초과 — 기존 파일 유지');process.exit(1);},240000).unref();
run();
