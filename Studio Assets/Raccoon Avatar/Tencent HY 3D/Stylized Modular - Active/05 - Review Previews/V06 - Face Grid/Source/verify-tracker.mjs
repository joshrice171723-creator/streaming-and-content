import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {src,dir,base,chrome,join,url,write,hash,read} from './local.mjs';
const fixture=process.argv.includes('--installed')?join(dir,'Face grid.html'):join(src,'Candidate.html');
const folder=join(base,'V06.1 - Face Study','Checks','Tracker');
mkdirSync(folder,{recursive:true});
const browser=await chrome();
const faults=[],checks=[];
try{
 const page=await browser.newPage({viewport:{width:1400,height:980},deviceScaleFactor:1});
 page.on('pageerror',e=>faults.push(e.message));page.on('console',m=>{if(m.type()==='error')faults.push(m.text())});
 await page.goto(url(fixture)); await page.waitForFunction(()=>window.ready===true,undefined,{timeout:55000});
 await page.locator('#dentalButton').click();
 for(const [i,w] of [0,25,62,62,100].entries()){
   await page.locator('#jawChoices button').nth(i).click();
   assert((await page.locator('#poseTitle').innerText()).includes(w+'% open'));
   await page.locator('#poseView').evaluate(el=>el.decode());
   assert.equal(await page.locator('#poseView').evaluate(el=>el.naturalWidth),684);
 }
 await page.locator('#jawChoices button').nth(2).click();
 await page.locator('#mouthPanel').screenshot({path:join(folder,'Mouth and teeth.png')});
 await page.keyboard.press('Escape');
 assert.equal(await page.locator('#mouthPanel').isVisible(),false);
 const data=await page.evaluate(()=>({views:groups.map(g=>[g.id,g.layers.length]),summary:data.lengths,grid:mode}));
 console.log(data.summary);
 assert.equal(data.grid,1);assert.equal(data.views.length,19);
 await page.locator('[data-id="M1"] button').click();assert.equal(await page.evaluate(()=>focus),'M1');
 await page.locator('[data-id="M1"] button').click();assert.equal(await page.evaluate(()=>focus),'');
 await page.locator('#home').click();assert.equal(await page.evaluate(()=>region),'mask');
 await page.locator('#c0').click({position:{x:236,y:275}});assert(await page.evaluate(()=>locked&&!!mark));
 await page.locator('#c0').click({position:{x:236,y:275}});await page.selectOption('#grid','0');
 assert.equal(await page.evaluate(()=>mode),0);
 await page.locator('#show').click();assert.equal(await page.evaluate(()=>show),false);await page.locator('#show').click();
 await page.selectOption('#grid','1');await page.locator('button[data-name="center"]').click();
 await page.locator('button[data-layer="1"]').click();
 assert.equal(await page.evaluate(()=>currentLayer().rows[0].id),'Z5');
 await page.locator('#home').click();assert.equal(await page.evaluate(()=>currentLayer().rows[0].id),'Z5');
 await page.locator('#next').click();assert.equal(await page.evaluate(()=>mode),1);
 for(const [id,filename] of Object.entries({points:'Fur points.csv',cells:'Grid cells.csv',marks:'Landmarks.csv',lengths:'Trace lengths.csv'})){
  const loading=page.waitForEvent('download');await page.locator('#'+id).click();const f=await loading;
  assert.equal(f.suggestedFilename(),filename);assert.equal(hash(await f.path()),hash(join(dir,filename)));await f.delete();
 }
 await page.mouse.move(1,1);
 for(const width of [1450,1040,850,726,390,320]){
  await page.setViewportSize({width,height:900});
  const audit=await page.evaluate(()=>{
   const issues=[];let count=0,lines=0;
   for(const size of ['all','latest','frozen']){
    layout=size;
    for(const g of groups)for(let j=0;j<Math.max(1,g.layers.length);j++){
     try{
      region='';choice[g.id]=j;select(g.id);count++;
      if(document.documentElement.scrollWidth>innerWidth)throw Error('page overflow');
      if(g.id==='whole'||g.id==='turn')continue;
      if($('detail').querySelectorAll('tr[data-id]').length!==activeRows().length)throw Error('rows');
      for(const i of visible()){
        const a=canv[i]._labels;
        const labels=a.filter(x=>!x.missing),records=activeRows().filter(r=>r[fields[i]]);
        if(labels.length!==records.length)throw Error('line count '+i);
        if(size==='all')lines+=labels.length;
        for(const row of records){
          const q=row[fields[i]],p=q.p;
          let value=0;for(let m=1;m<p.length;m++)value+=Math.sqrt((p[m][0]-p[m-1][0])**2+(p[m][1]-p[m-1][1])**2);
          if(Math.abs(value-q.length)>1e-8||!labels.find(x=>x.id===row.id&&x.text.endsWith(value.toFixed(2))))throw Error('length '+row.id);
        }
        for(const [a1,z] of a.entries()){
          if(z.u-z.w/2<0||z.u+z.w/2>canv[i].clientWidth||z.v<10||z.v+10>canv[i].clientHeight)throw Error('cut label '+z.id);
          for(const other of a.slice(a1+1))if(Math.abs(z.u-other.u)<(z.w+other.w)/2&&Math.abs(z.v-other.v)<21)throw Error('label overlap '+z.id);
        }
      }
     }catch(e){issues.push([size,g.id,j,e.message])}
    }
   }
   return {width:innerWidth,count,lines,issues};
  });checks.push(audit);console.log(JSON.stringify(audit));if(audit.lines!==data.summary.lines||audit.issues.length)faults.push(audit);
 }
 await page.setViewportSize({width:1440,height:930});
 await page.evaluate(()=>{document.body.classList.add('print');$('current').hidden=true;layout='all';setMode(1);region='';show=true});
 const pictures=[];
 for(const [id,depth] of data.views)for(let n=0;n<Math.max(1,depth);n++){
   await page.evaluate(([id,n])=>{choice[id]=n;select(id)},[id,n]);
   const dest=join(folder,id+'-'+n+'.png');await page.locator('#plots').screenshot({path:dest});pictures.push([id,n,dest]);
 }
 const sheet=await browser.newPage({viewport:{width:1520,height:980}});
 for(let j=0;j<pictures.length;j+=8){
   const body=pictures.slice(j,j+8).map(([id,n,p])=>'<section>'+id+' · '+n+'<img src="'+url(p)+'"></section>').join('');
   const frame=join(folder,'index-'+j+'.html');
   write(frame,'<!doctype html><meta charset="utf-8"><style>body{display:grid;grid-template-columns:1fr 1fr;align-items:start;gap:10px;background:#0e1519;color:white;font:15px Segoe UI}section{min-width:0}img{display:block;width:100%}</style>'+body);
   await sheet.goto(url(frame));await sheet.screenshot({path:join(folder,'Overview '+j+'.png'),fullPage:true});
 }
 await sheet.close();
 const saved={mask:'Eye mask',whole:'Face grid',front:'Front',left:'Left profile',right:'Right profile',center:'Bridge measurements',cheek:'Cheek measurements'};
 for(const [id,file] of Object.entries(saved)){
  await page.evaluate(id=>{layout='latest';choice[id]=id==='cheek'?1:0;select(id)},id);
  await page.locator('main').screenshot({path:join(folder,file+'.png')});
 }
 await page.evaluate(()=>{document.body.classList.remove('print');$('current').hidden=false;choice.center=0;layout='latest';select('center')});
 await page.screenshot({path:join(folder,'Desktop.png')});
 await page.setViewportSize({width:390,height:850});await page.waitForTimeout(120);
 await page.screenshot({path:join(folder,'Mobile.png'),fullPage:true});
 assert.deepEqual(faults,[]);
 const record={digest:hash(fixture),views:data.views,summary:data.summary,checks,downloadsVerified:4,errors:faults};
 write(join(src,'checked.json'),JSON.stringify(record,null,2));console.log('Tracker passed');
}finally{await browser.close()}

