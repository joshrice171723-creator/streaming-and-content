'use strict';
const $=id=>document.getElementById(id);
const data=JSON.parse($('dataset').textContent),{study,groups,counts,points,tones,cells}=data;
const imgs={}, canv=[$('c0'),$('c1'),$('c2')],nav=$('nav'),all=groups.flatMap(g=>g.rows);
let active=0,focus='',mark=null,locked=false,show=true,mode=1,layout='latest',region='';
const get=()=>groups[active],pad=v=>String(v).padStart(2,'0'),lab=(x,y)=>'C'+pad(Math.floor(x))+' R'+pad(Math.floor(y));
const gold='#ffd08b',teal='#87f8db',coral='#ff9d86',gray='#d3dce1';
function line(ctx,ps,ink,w=1,dash=[]){
 if(ps.length<2)return;ctx.beginPath();ps.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.strokeStyle=ink;ctx.lineWidth=w;ctx.setLineDash(dash);ctx.stroke();ctx.setLineDash([]);
}
function loop(c,arr){c.moveTo(...arr[0]);for(let p of arr.slice(1))c.lineTo(...p);c.closePath()}
function disk(c,x,y,r,color,fill,dot=false){
 c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fillStyle=fill;c.fill();c.strokeStyle=color;c.lineWidth=1.5;c.setLineDash(dot?[4,4]:[]);c.stroke();c.setLineDash([]);
}
function face(c,i,at,step){
 if(i){let a=study.anchors[1];let p=at([50,58]);c.save();c.translate(...p);let sf=24*step/(a[2]-a[0]);c.scale(sf,sf);c.drawImage(i===2?imgs.c:imgs.v,-a[0],-a[1]);c.restore();return}
 const a=study.anchors[0],dx=a[2]-a[0],dy=a[3]-a[1],sf=24*step/Math.hypot(dx,dy);
 c.save();c.translate(...at([50,58]));c.rotate(-Math.atan2(dy,dx));c.scale(sf,sf);c.translate(-a[0],-a[1]);
 c.beginPath();study.refPolys.forEach(poly=>loop(c,poly));c.clip();
 c.beginPath();c.rect(0,0,1024,1024);loop(c,study.boom);c.clip('evenodd');
 c.drawImage(imgs.r,0,0);c.restore();
}
function traceLine(c,p,clr,style,wide){
 const end=p.at(-1);const dash=style?[5,4]:[];
 line(c,p,'rgba(7,12,16,.76)',wide+2,dash);line(c,p,clr,wide,dash);
 let i=p.length-2;while(i>0&&Math.hypot(p[i][0]-end[0],p[i][1]-end[1])<11)i--;
 let theta=Math.atan2(end[1]-p[i][1],end[0]-p[i][0]);
 let s=wide>1.55?9:6.8;
 const wings=[-.52,.52].map(a=>[end[0]-Math.cos(theta+a)*s,end[1]-Math.sin(theta+a)*s]);
 line(c,[wings[0],end,wings[1]],'#11171cee',wide+2.7);line(c,[wings[0],end,wings[1]],clr,wide+.65);
}
const fields=['r','v','c'],headers=['Reference','Frozen V06','V06.1'];
const visible=()=>layout==='all'?[0,1,2]:layout==='latest'?[0,2]:[0,1];
const choice={};
const sourceGroup=()=>get().id==='whole'&&region?groups.find(g=>g.id===region):get();
const currentLayer=()=>sourceGroup().layers[choice[sourceGroup().id]||0];
const activeRows=()=>currentLayer()?.rows||[];
function setTabs(){
 const g=sourceGroup();const box=$('layers');box.replaceChildren();box.hidden=g.layers.length<2;
 if(box.hidden)return;
 const tag=document.createElement('span');tag.textContent='Line set';box.append(tag);
 g.layers.forEach((layer,n)=>{
   const b=document.createElement('button');b.type='button';b.textContent=layer.label;b.dataset.layer=n;
   b.setAttribute('aria-pressed',String((choice[g.id]||0)===n));
   b.onclick=()=>{choice[g.id]=n;show=true;select(get().id);$('layers').querySelector('[data-layer="'+n+'"]').focus({preventScroll:true})};
   box.append(b);
 });
}
const num=x=>x.toFixed(2);
function photo(c,g,i,at,step){
 const p=g.pair[Math.min(i,g.pair.length-1)], [x,y,w,h]=p.rect;
 c.save();
 if(g.id==='turn'){
    const a=study.anchors[i?2:1],z=24*step/(a[2]-a[0]);
    c.translate(...at([50,58]));c.scale(z,z);c.translate(-a[0],-a[1]);
    c.drawImage(imgs[i===2?'cturn':p.image],0,0);
 }else{
    const z=94*step/w;
    c.translate(...at([50,50]));c.scale(z,z);c.translate(-x-w/2,-y-h/2);
    c.beginPath();c.rect(x,y,w,h);c.clip();
    if(p.outline){c.beginPath();loop(c,p.outline);c.clip()}
    if(p.exclude){c.beginPath();c.rect(0,0,1024,1024);loop(c,p.exclude);c.clip('evenodd')}
    c.drawImage(imgs[p.image],0,0);
 }
 c.restore();
}
function placements(c,labels,bounds,size){
 const [L,T,R,B]=bounds,h=21,gap=3;const placed=[],samples=[];
 const font='600 '+size+'px Consolas,monospace';c.font=font;
 for(const t of labels){
   t.w=Math.ceil(c.measureText(t.text).width)+14;
   const p=t.pts;samples.push([t.x,t.y,9]);
   for(let k=1;k<p.length;k++){
     const [a,b]=p[k-1],[u,v]=p[k];const n=Math.ceil(Math.hypot(a-u,b-v)/6);
     for(let j=0;j<n;j++)samples.push([a+(u-a)*j/n,b+(v-b)*j/n,3]);
   }
 }
 const sorted=labels.slice().sort((a,b)=>Math.min(a.x-L,R-a.x,a.y-T,B-a.y)-Math.min(b.x-L,R-b.x,b.y-T,B-b.y));
 for(const obj of sorted){
   const {x,y,w,pts}=obj;let best=Infinity,pick;
   const start=pts[0]||[x+1,y],dx=x-start[0],dy=y-start[1],dn=Math.max(1,Math.hypot(dx,dy));
   function test(u,v){
     const a=Math.abs(u-x),b=Math.abs(v-y),hw=w/2;
     if(u<L+hw+3||u>R-hw-3||v<T+12||v>B-12||a<hw+9&&b<19)return;
     if(placed.some(p=>Math.abs(p.u-u)<(p.w+w)/2+gap&&Math.abs(p.v-v)<h+gap))return;
     const d=Math.hypot(a,b);let cost=Math.hypot(Math.max(0,a-hw),Math.max(0,b-h/2))+.27*d-14*((u-x)*dx+(v-y)*dy)/(dn*d)+Math.min(a,b)*.13;
     if(cost>=best)return;
     for(const [sx,sy,r] of samples)if(Math.abs(sx-u)<hw+r&&Math.abs(sy-v)<h/2+r){cost+=r===9?2000:120;if(cost>=best)return}
     for(const p of placed){
       if(Math.abs(p.x-u)<hw+5&&Math.abs(p.y-v)<h/2+5)cost+=500;
       const orient=(a,b,c,d,e,f)=>(c-a)*(f-b)-(d-b)*(e-a);
       if(orient(x,y,u,v,p.x,p.y)*orient(x,y,u,v,p.u,p.v)<0&&orient(p.x,p.y,p.u,p.v,x,y)*orient(p.x,p.y,p.u,p.v,u,v)<0)cost+=60;
     }
     if(cost<best){pick={...obj,u,v};best=cost}
   }
   for(const d of [0,10,23,39,59,83,110,145,180]){
     const xr=w/2+12+d,yr=24+d;
     for(const sign of [-1,1])for(const k of [0,-.45,.45,-.85,.85]){test(x+sign*xr,y+k*yr);test(x+k*xr,y+sign*yr)}
     if(best<d)break;
   }
   if(!pick||best>110)for(let v=T+13;v<B-11;v+=8)for(let u=L+w/2+4;u<=R-w/2-3;u+=10)test(u,v);
   if(!pick){
     for(let v=T+12;v<=B-12;v+=2)for(let u=L+w/2+3;u<=R-w/2-3;u+=3)test(u,v);
   }
   if(!pick)throw Error('No space for '+obj.id+' at '+(R-L));
   placed.push(pick);
 }
 c.save();
 for(const {x,y,u,v,color,missing} of placed){
   const d=Math.hypot(x-u,y-v),k=(missing?9:5)/d,p=[[x+(u-x)*k,y+(v-y)*k],[u,v]];
   line(c,p,'#101519bd',2.6);line(c,p,color,1);
 }
 c.textAlign='center';c.textBaseline='middle';c.font=font;
 for(const {u,v,color,text,w} of placed){
   c.beginPath();c.roundRect(u-w/2,v-h/2,w,h,5);c.fillStyle='#0e171bf7';c.fill();
   c.strokeStyle=color;c.lineWidth=.95;c.stroke();c.fillStyle=color;c.fillText(text,u,v+.25);
 }
 c.restore();return placed;
}

function paint(i){
 const g=get(),canvas=canv[i],pair=g.pair,W=canvas.parentElement.getBoundingClientRect().width-2;
 if(W<20)return;
 const [x0,y0,x1,y1]=g.id==='front'&&W<520?[0,0,100,100]:g.gridView||(g.id==='turn'?[0,0,100,100]:g.view);
 const l=28,t=22,b=8,r=14,step=(W-l-r)/(x1-x0),H=Math.round(step*(y1-y0)+t+b);
 const dpr=Math.max(1.5,window.devicePixelRatio||1);
 canvas.width=Math.round(W*dpr);canvas.height=Math.round(H*dpr);canvas.style.height=H+'px';
 const c=canvas.getContext('2d');c.setTransform(canvas.width/W,0,0,canvas.height/H,0,0);c.fillStyle='#1a1e21';c.fillRect(0,0,W,H);c.lineJoin='round';c.lineCap='round';c.imageSmoothingQuality='high';
 const at=([x,y])=>[l+(x-x0)*step,t+(y-y0)*step];canvas._view={step,x0,y0,x1,y1,l,t};canvas._labels=[];
 c.save();c.beginPath();c.rect(l,t,step*(x1-x0),step*(y1-y0));c.clip();
 if(pair)photo(c,g,i,at,step);else face(c,i,at,step);
 if(mode){
  for(let j=x0;j<=x1;j++)if(j%mode===0)line(c,[at([j,y0]),at([j,y1])],j%10===0?'#cfe3f048':j%5===0?'#cee5f027':'#c6e3ed15',j%10===0?1:.72);
  for(let j=y0;j<=y1;j++)if(j%mode===0)line(c,[at([x0,j]),at([x1,j])],j%10===0?'#cfe3f048':j%5===0?'#cee5f027':'#c6e3ed15',j%10===0?1:.72);
 }
 if(mark){
   const [x,y]=mark,[px,py]=at([x+.5,y+.5]);line(c,[[l,py],[W-r,py]],'#f5ecad91',1,[5,4]);line(c,[[px,t],[px,H-b]],'#f5ecad91',1,[5,4]);
   c.strokeStyle='#f5ecad';c.lineWidth=1.5;c.strokeRect(...at(mark),step,step);
 }
 c.restore();c.font='11px Consolas,monospace';c.fillStyle='#a5b6bf';c.textAlign='center';c.textBaseline='middle';
 let tick=step>=8?5:step<4?20:10;
 for(let j=Math.ceil(x0/tick)*tick;j<=x1;j+=tick)c.fillText(pad(j),at([j,y0])[0],11);
 c.textAlign='right';for(let j=Math.ceil(y0/tick)*tick;j<=y1;j+=tick)c.fillText(pad(j),l-7,at([x0,j])[1]);
 c.strokeStyle='#54636c8a';c.lineWidth=1;c.strokeRect(l,t,step*(x1-x0),step*(y1-y0));if(!show)return;
 const whole=g.id==='whole'&&!region,rows=whole?all:activeRows(),labels=[];
 for(const row of rows){
   if(focus&&row.id!==focus)continue;
   const q=row[fields[i]],weak=['partial','covered','unclear','edge'].includes(row.kind);
   const clr=g.measureRows&&currentLayer()?.main?(row.tone==='mask'?gold:teal):[gold,gray,teal][i];
   if(!q){
     if(!whole&&i===1&&row.r&&(row.kind==='missing'||(g.measureRows&&row.id.endsWith('M4')))){
       const [x,y]=at(row.r.tip);disk(c,x,y,7,coral,'#32120f65',true);
       labels.push({id:row.id,text:row.id+' —',x,y,color:coral,missing:true,pts:[]});
     }
     continue;
   }
   const [x,y]=at(q.tip);
   if(whole){disk(c,x,y,weak?2.3:3.0,'#121619',weak?'#cacfcc':clr);continue}
   const pts=q.p.map(at);traceLine(c,pts,clr,weak,focus?2.8:W>500?2:1.55);
   disk(c,...pts[0],2.35,'#0b171a',clr);
   labels.push({id:row.id,text:row.id+' '+num(q.length),x,y,color:clr,missing:false,pts});
 }
 if(!whole&&labels.length)canvas._labels=placements(c,labels,[l,t,W-r,H-b],W>=530?13:11);
}
function repaint(){for(const i of visible())paint(i)}
const degrees=s=>s===null?'':s===0?'level':Math.abs(s)+'° '+(s>0?'down':'up');
const diff=(r,q)=>{if(!r||!q)return '—';const n=q.length-r.length;return (n>=.005?'+':n<=-.005?'−':'')+num(Math.abs(n))};
function val(q,row,i){
 if(!q)return i===1&&row.kind==='missing'?'No point':i?'No trace':'Hidden';
 const type=['trace','visible boundary','unchanged contour','visible trace','visible edge'].includes(q.source)?'trace':'ridge';
 return '<b>'+num(q.length)+'</b> <span>cells</span><small>'+lab(...q.tip)+(q.angle===null?'':' · '+degrees(q.angle))+'</small><small>'+type+'</small>';
}
function th(titles){return '<table><thead><tr>'+titles.map(s=>'<th>'+s+'</th>').join('')+'</tr></thead><tbody>'}
const simple=(titles,items)=>th(titles)+items.map(row=>'<tr>'+row.map((v,k)=>'<td data-label="'+(k?titles[k]:'')+'">'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';

function readout(){
 if(!mark){$('readout').textContent='Click a cell to pin it';return}
 const [x,y]=mark;let note='';
 if(!get().pair){
   const s=cells[y*100+x];note=' · '+visible().map(i=>s[i][0]==='face'?s[i][1]:s[i][0]).join(' / ');
 }
 $('readout').textContent=lab(x,y)+note+(locked?' · pinned':'');
}
function setMode(n){mode=Number(n);$('grid').value=String(n)}
function isolate(id){
 focus=focus===id?'':id;show=true;updateShow();
 for(const tr of $('detail').querySelectorAll('tr[data-id]')){
  const on=focus===tr.dataset.id;tr.classList.toggle('focus',on);
  tr.querySelector('button').setAttribute('aria-pressed',String(on));
 }
 repaint();
}

function mouthView(){
 const modal=$('mouthPanel'), choices=$('jawChoices');
 const list=[['rest','Rest',0,'27°'],['slight','Slight opening',.25,'27°'],['open','Open',.62,'27°'],['straight','Front',.62,'Front'],['wide','Wide',1,'Front']];
 $('portraitView').src=imgs.speech.src;
 function display(n){
  const [key,label,jaw,view]=list[n],row=data.jaw.find(s=>s.jaw===jaw);
  const text=label+' · '+view+' · '+Math.round(jaw*100)+'% open';
  $('poseView').src=imgs[key].src;$('poseView').alt='Rendered mouth and teeth. '+text;
  $('poseTitle').textContent=text;
  $('jawStats').innerHTML=[['Upper teeth',row.travelMm[2]],['Lower teeth',row.travelMm[1]],['Inner lip',row.travelMm[3]]].map(([title,num])=>'<span>'+title+' moved <b>'+num.toFixed(2)+' mm</b></span>').join('');
  for(const [i,btn] of Array.from(choices.children).entries())btn.setAttribute('aria-pressed',String(i===n));
 }
 for(const [i,a] of list.entries()){
  const b=document.createElement('button');b.textContent=a[1];b.onclick=()=>display(i);choices.append(b);
 }
 $('dentalButton').onclick=()=>{display(2);modal.showModal()};
 $('dismissMouth').onclick=()=>modal.close();
 modal.addEventListener('close',()=>{if(location.hash==='#mouth')history.replaceState(null,'','#muzzle')});
}
function mouthLink(){
 const link=document.createElement('button');link.className='oralButton';link.textContent='Compare the jaw and teeth in five poses';
 link.onclick=()=>$('dentalButton').click();$('evidence').append(link);
}
const insights={
 mask:'Follow the four dark ends from the upward bend to the short return at the jaw.',
 cheek:'Compare the three cream tips and the gaps above and below each tip.',
 jaw:'Check the stagger below the cheek. Only the exposed ends are clear in the portrait.',
 brow:'Follow each break from the pale brow to the darker fur beneath it.',
 center:'Compare the two bridge locks and the distance between the inner brow ends.',
 ear:'Compare the three ear locks and their spacing inside the ear.',
 rim:'Check the outer rim and the changes of direction below the apex.',
 inner:'Compare the fine markings on the inside edge of the ear.',
 farEar:'The portrait hides most of the ear bowl. Only the exposed rim is directly comparable.',
 insideFar:'These short edges show the color changes near the ear tip.',
 farMask:'The turn hides part of the far mask. A whisker crosses the lower return.',
 farPale:'Follow the temple and three pale points down to the widest part of the cheek.',
 farJaw:'Compare how the shorter points turn back toward the jaw.',
 muzzle:'Compare the bridge, nose, whiskers and resting mouth at the same eye spacing.',
 whole:'Select a region to see its line lengths on the full 100 × 100 grid.',
 front:'Compare three cream points and four dark points on each cheek. L and R follow the viewer.',
 left:'Check how far each cream point extends behind the rounded part of its layer.',
 right:'Compare the rearward reach and taper of each cream tip.',
 turn:'Compare the 27° and 33° views at the same eye spacing.'
};
function select(id){
 const idx=groups.findIndex(g=>g.id===id);active=idx>=0?idx:0;
 const g=get(),whole=g.id==='whole',turn=g.id==='turn',crop=!!g.measureRows;
 focus='';locked=false;mark=null;
 for(const b of nav.children)b.setAttribute('aria-pressed',String(b.dataset.name===g.id));
 $('fullTools').hidden=!whole;$('region').value=region;
 $('frozenFig').hidden=layout==='latest';$('newFig').hidden=layout==='frozen';
 $('plots').classList.toggle('triple',layout==='all');$('compare').value=layout;
 setTabs();$('show').disabled=turn;$('grid').disabled=false;
 $('label').textContent='100 × 100 · '+(whole?'All regions':g.tab);
 $('current').textContent=pad(active+1)+' / '+groups.length;
 const rows=activeRows(),vis=visible();
 const layer=currentLayer(),manual=layer&&!layer.main;
 $('title').textContent=whole?(region?sourceGroup().tab+' on the full grid':'Full face grid'):turn?'Head turn':g.tab;
 $('label').textContent='100 × 100 · '+(layer?layer.label:whole?'All regions':g.tab);
 $('summary').textContent=manual?'Follow the visible edges from the start dot to each arrow tip. Gaps in the table mark unclear or hidden features.':insights[g.id];
 const captions=turn?['Frozen V06 · 27°','Frozen V06 · 33°','V06.1 · 33°']:[g.pair?'Reference':'Reference portrait','Frozen V06','V06.1'];
 for(let i=0;i<3;i++){
   const count=rows.filter(r=>r[fields[i]]).length;
   const badge=turn?'':rows.length?count+' '+(count===1?'line':'lines'):i?'27° · Blender':'Eye alignment';
   $('cap'+i).innerHTML=captions[i]+'<span>'+badge+'</span>';
   canv[i].setAttribute('aria-label',captions[i]+', '+g.tab+(count?', '+count+' lengths in cells. See table below.':''));
 }
 $('key').innerHTML=turn?'Matched eye spacing':rows.length?(crop&&!manual?'<b class="a">Mask</b> &nbsp; <b class="b">Cream</b> &nbsp; · &nbsp; ':'')+'<b>Lengths in cells</b> &nbsp; · &nbsp; Dot to arrow tip'+(rows.some(r=>!['missing','pair','manual'].includes(r.kind))?' &nbsp; · &nbsp; Dashed lines show partial traces or edges.':'')+(rows.some(r=>String(r.c?.source).includes('cheek')||String(r.c?.source).includes('sweep')||String(r.c?.source).includes('tuft'))?' &nbsp; · &nbsp; Ridges can extend beneath the visible fur.':''):whole?'Dots mark traced endpoints.':'Both eyes serve as alignment landmarks.';
 $('detail').replaceChildren();$('notes').replaceChildren();$('evidence').replaceChildren();$('caption').textContent='';
 $('action').hidden=true;
 const source=sourceGroup();
 if(rows.length){
  const last=vis.at(-1),label=last===2?'V06.1':'Frozen';
  const titles=['Line',...vis.map(i=>headers[i]),label+' − ref.'];
  $('detail').innerHTML=th(titles)+rows.map(row=>'<tr data-id="'+row.id+'"><td><button type="button" class="focusToggle" aria-pressed="false"><span class="num">'+row.id+'</span>'+row.name+'</button></td>'+vis.map(i=>'<td class="val" data-label="'+headers[i]+'">'+val(row[fields[i]],row,i)+'</td>').join('')+'<td class="change" data-label="'+label+' − ref.">'+diff(row.r,row[fields[last]])+'</td></tr>').join('')+'</tbody></table>';
  for(const tr of $('detail').querySelectorAll('[data-id]'))tr.onclick=()=>isolate(tr.dataset.id);
  $('caption').textContent='Select a row to isolate a line. Each length follows every bend. A positive difference means a longer line. '+(crop?'Each crop spans 94 cells. ':'The eye centers are 24 cells apart. ')+(manual?'These lines follow hand-marked image edges. Zoom and grid visibility do not change the measurements.':'Blender ridges can start under another layer. Compare the start dots before judging visible fur length.');
  if(source.id==='muzzle')mouthLink();
  if(!manual)$('notes').innerHTML='<details><summary>Frozen V06 observations</summary><p>'+source.title+' '+source.summary+'</p>'+(crop?simple(['Area','Observation','What to check'],g.notes):simple(['Point','Frozen checkpoint'],rows.map(r=>[r.id+' · '+r.name,r.note])))+'<p>'+source.action+'</p></details>';
 }else if(whole){
  $('detail').innerHTML=simple(['Sample','Cells',...vis.map(i=>headers[i]+' luma')],tones.map(v=>[v.label,'C'+v.box[0]+'–'+v.box[2]+' · R'+v.box[1]+'–'+v.box[3],...vis.map(i=>v.means[i])]));
  $('caption').textContent='Luma runs from 0 to 255. Each sample uses the same face cells in all three images. Pin a cell to compare colors.';
 }else if(turn){
  $('detail').innerHTML=simple(['Area','Frozen V06 observation','What to check'],g.notes);$('caption').textContent='The left panel uses the frozen 27° view. The other panels use 33°.';
 }else{
 $('detail').innerHTML=simple(['Area','Observation','What to check'],[
 ['Muzzle','The upper white marking begins at C60 R62 in both views. The V06 boundary runs straighter.','Preserve its start. Break the long diagonal near the whisker pad.'],
 ['Nose','The visible widths are about 11 and 10 cells. The V06 highlights cover more of the nose.','Try a softer highlight. The view angle accounts for much of the sideways offset.'],
 ['Whiskers','Both cheeks have whiskers. The pale strands fade across the light pads.','Check contrast at studio size before adding strands.'],
 ['Mouth','The portrait shows a thin upper tooth line. The V06 checkpoint is at rest.','Use Mouth and teeth to compare five positions.'],
 ['Chin and neck','The chin ends near R87 in the portrait and R86 in V06. The head-only crop hides the collar.','Check the lower shadow in the seated scene. Do not infer missing anatomy from the crop.']]);
 $('caption').textContent='The registered portrait excludes pixels behind the original accessories. The full whisker length is not measurable at every edge.';
 mouthLink();
 }

 if(innerWidth<800)nav.children[active].scrollIntoView({block:'nearest',inline:'nearest'});
 updateShow();readout();repaint();
}
function updateShow(){
 $('show').setAttribute('aria-pressed',String(show&&!$('show').disabled));$('show').textContent=$('show').disabled?'No lines':show?'Lines on':'Lines off';
}
async function init(){
 await Promise.all(Object.entries(data.images).map(async([k,v])=>{const im=new Image();im.src=v;await im.decode();imgs[k]=im}));
 $('region').add(new Option('All endpoints',''));
 groups.forEach(g=>{
   const b=document.createElement('button');b.textContent=g.tab;b.dataset.name=g.id;
   b.onclick=()=>{if(g.id==='whole')region='';navigate(g.id)};nav.append(b);
   if(g.layers.length&&!g.pair)$('region').add(new Option(g.tab,g.id));
 });
 $('coverage').textContent='The grid covers 10,000 positions. '+counts.paired.toLocaleString('en-US')+' cells contain usable face pixels in all three images. The length export includes '+data.lengths.lines+' individual lines. Empty values mean no trace.';
 for(const [i,c] of canv.entries()){
   c.onpointermove=e=>{
     if(locked)return;const r=c.getBoundingClientRect(),a=c._view;if(!a)return;
     const x=a.x0+Math.floor((e.clientX-r.left-a.l)/a.step),y=a.y0+Math.floor((e.clientY-r.top-a.t)/a.step);
     if(x<a.x0||x>=a.x1||y<a.y0||y>=a.y1)return;
     if(mark&&mark[0]===x&&mark[1]===y)return;mark=[x,y];readout();
     if(!window.pendingPaint)window.pendingPaint=requestAnimationFrame(()=>{window.pendingPaint=0;repaint()});
   };
   c.onclick=e=>{
     const box=c.getBoundingClientRect(),hit=c._labels.find(z=>Math.abs(e.clientX-box.left-z.u)<=z.w/2&&Math.abs(e.clientY-box.top-z.v)<=11);
     if(hit){mark=null;locked=false;readout();isolate(hit.id);return}
     if(!locked)c.onpointermove(e);locked=!locked&&!!mark;readout();
   };
   c.onpointerleave=()=>{if(!locked){mark=null;readout();repaint()}};
 }
 function navigate(id){history.replaceState(null,'','#'+id);select(id)}
 $('grid').onchange=e=>{setMode(e.target.value);repaint()};$('show').onclick=()=>{show=!show;updateShow();repaint()};
 $('compare').onchange=e=>{layout=e.target.value;select(get().id)};
 $('region').onchange=e=>{region=e.target.value;show=true;select('whole')};
 $('home').onclick=()=>{region=get().layers.length&&!get().pair?get().id:'';setMode(1);show=true;navigate('whole')};
 $('previous').onclick=()=>navigate(groups[(active+groups.length-1)%groups.length].id);
 $('next').onclick=()=>navigate(groups[(active+1)%groups.length].id);
 for(const [id,filename] of Object.entries({points:'Fur points.csv',cells:'Grid cells.csv',marks:'Landmarks.csv',lengths:'Trace lengths.csv'}))$(id).onclick=()=>{
   const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data.files[id]],{type:'text/csv;charset=utf-8'}));a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 };
 window.addEventListener('resize',repaint);window.addEventListener('hashchange',()=>{if(location.hash==='#mouth'){$('dentalButton').click()}else{if($('mouthPanel').open)$('mouthPanel').close();select(location.hash.slice(1))}});
 if(location.search.includes('all'))layout='all';
 mouthView();
 const dental=location.hash==='#mouth';
 setMode(1);select(dental?'muzzle':location.hash.slice(1)||'mask');
 if(dental)$('dentalButton').click();
 window.ready=true;
}
init().catch(e=>{$('title').textContent='Cannot load the comparison.';console.error(e)});
