import {traced,asPoints} from './depth-traces.mjs';
import assert from 'node:assert/strict';
import near from './detail-near.mjs';
import brows from './detail-brows.mjs';
import ears from './detail-ears.mjs';
import far from './detail-far.mjs';
import muzzle from './detail-muzzle.mjs';
import profiles from './detail-profiles.mjs';
import {read,write,join,base,dir,src,hash,proj,existsSync} from './local.mjs';
const work=join(base,'V06.1 - Face Study'), checks=join(work,'Checks');
const get=(k)=>JSON.parse(read(join(checks,k+'.json'),'utf8'));
const keys=['r','v','c'];
function length(q){
 if(!q)return null;
 assert(q.p.length>=2 && q.p.flat().every(Number.isFinite));
 const total=q.p.slice(1).reduce((s,[x,y],i)=>s+Math.hypot(x-q.p[i][0],y-q.p[i][1]),0);
 assert(total>0);q.length=total;return total;
}
function strand(path,source,axis=true){
 if(!path)return null;
 const p=path.map(pt=>pt.map(n=>+n.toFixed(3))),tip=p.at(-1);
 let left=3,base=tip;
 for(let i=p.length-1;i>0&&left>.0001;i--){
   const a=p[i],b=p[i-1],d=Math.hypot(b[0]-a[0],b[1]-a[1]);if(!d)continue;
   base=a.map((v,j)=>v+(b[j]-v)*Math.min(1,left/d));left-=Math.min(left,d);
 }
 const angle=axis&&3-left>=1.65?Math.round(Math.atan2(tip[1]-base[1],Math.abs(tip[0]-base[0]))*36/Math.PI)*5:null;
 return {p,tip,base,source,angle};
}
// Traced on the corrected 1282 x 1106 bare render. Do not copy a missing feature across views.
const painted={
 B1:[[680,531],[644,520],[614,517],[581,522]],B2:[[593,544],[555,552],[516,570]],
 B3:[[512,601],[477,626],[441,644],[400,651]],B4:[[752,578],[693,568],[631,565]],
 B5:[[620,576],[583,589],[561,599]],B6:[[678,549],[736,555],[767,564],[788,565]],
 B7:[[352,610],[391,596],[415,576]],B8:[[787,501],[806,521],[817,544],[820,587]],
 B9:[[895,499],[898,524],[904,553],[910,582]],B10:[[1009,544],[974,553],[947,560],[927,565]],
 B11:[[1022,524],[1012,536],[1002,546]],B12:[[1006,551],[1038,565],[1061,589]],
 B13:[[770,506],[783,527],[792,548],[796,569]],B14:[[916,508],[914,524],[916,546],[921,563]],
 I1:[[349,131],[382,150],[406,180]],I2:[[336,131],[346,143],[356,165]],
 I3:[[320,144],[329,157],[335,171]],I4:[[315,184],[315,203],[314,218]],
 I5:[[296,210],[303,230],[309,250]],I6:[[295,268],[306,300],[319,331]],
 I7:[[299,343],[324,375],[351,415]],I8:[[294,292],[285,301],[266,306]],
 U1:[[997,145],[1016,127],[1029,117]],U2:[[1049,133],[1035,144],[1020,164]],U3:[[1053,160],[1049,183],[1047,217]],
 J5:[[684,849],[665,866],[645,895]],E4:[[416,421],[393,439],[366,442]]
};
const fixed=/^(R[1-7]|F[1-59])$/;
const col=x=>x==null?'':Number(x).toFixed(3);
const csv=all=>'\uFEFF'+all.map(row=>row.map(x=>'"'+String(x??'').replaceAll('"','""')+'"').join(',')).join('\r\n')+'\r\n';
const pathText=q=>q?q.p.map(p=>p.map(col).join(',')).join(' | '):'';
export function measureAll(groups,images,study,proof){
 const v=get('verify'),s=get('stage'),p=get('Projected'),speech=get('Mouth'),assembled=get('Assembly');
 const rig=join(proj,'03 - Character and Rig','V06.1 - Face Study');
 const file=existsSync(join(rig,'V06.1 - Face Study.blend'))?'V06.1 - Face Study.blend':'Stage.blend';
 assert.equal(hash(join(rig,file)),v.fileHash);assert.equal(v.fileHash,s.fileHash);
 assert.equal(p.checkpoint,v.fileHash);assert.equal(v.source,proof.checkpoint);assert.equal(v.source,speech.source);
 assert.equal(speech.faceHash,v.fileHash);assert.equal(speech.fileHash,assembled.fileHash);assert.equal(hash(join(rig,'V06.1 - Studio.blend')),assembled.fileHash);assert.equal(v.version,'Depth');assert.equal(s.rootCount,1300);
 assert.equal(s.eyes,v.eyes);assert.deepEqual(s.protected,v.protected);
 const names={rest:'Mouth Rest',slight:'Mouth Slight',open:'Mouth Open',straight:'Mouth Front',wide:'Mouth Wide',c:'Bare',cf:'Front',cl:'Left',crt:'Right',cturn:'Turn',speech:'Speech study',gear:'Face'};
 for(const [key,name] of Object.entries(names)){
   const f=name+'.png';images[key]=join(work,'Review',f);
   assert.equal(hash(images[key]),(key==='speech'||name.startsWith('Mouth ')?speech:v).renders[f]);
 }
 assert.equal(hash(images.c),'675b072fcb8b3b21c52f36566644b972019f8a5c9ade9bb867551a46b8bd444a','Retrace painted details for a different render');
 images.oldgear=join(base,'V06 - Cheek Tips T01','Review','Face.png');
 const [ex,ey,fx,fy]=study.anchors[1];assert.equal(ey,fy);
 const scale=24/(fx-ex),grid=([x,y])=>[50+(x-ex)*scale,58+(y-ey)*scale];
 for(const row of groups.flatMap(g=>g.rows)){
   const id=row.id,guide=id==='M4'?'near Mask sweep Return':id==='D4'?'far Mask sweep Return':row.v?.source;
   const ridge=p.guides[guide]?.ridge;
   row.c=(id in traced)?strand(asPoints(traced[id])?.map(grid),'visible boundary',false):ridge?strand(ridge.map(grid),guide):painted[id]?strand(painted[id].map(grid),'visible boundary',false):
       fixed.test(id)&&row.v?{...row.v,source:'unchanged contour'}:null;
 }
 const order=['Upper','Middle','Lower','Return'];
 for(const g of groups.filter(g=>g.pair&&g.id!=='turn')){
   const view=g.id==='front'?'Front':g.id==='left'?'Left':'Right';
   const fresh=get('Projected '+view);assert.equal(fresh.checkpoint,v.fileHash);
   const [a,b]=g.pair;
   g.pair.push({image:'c'+b.image,rect:b.rect});
   const align=(q,path)=>{
      if(!path)return null;
      const [x,y,w,h]=q.rect;
      return path.map(([u,t])=>[50+(u-x-w/2)*94/w,50+(t-y-h/2)*94/w]);
   };
   const n=g.id==='front'?2:1;
   const ranges=['Left','Right'];
   g.measureRows=[];
   for(let side=0;side<n;side++){
    const prefix=n===2?(side?'R':'L'):'';
    const face=g.id==='left'||side?'far':'near';
    for(const kind of ['mask','outer']){
     const dark=kind==='mask',size=dark?4:3;
     for(let j=0;j<size;j++){
      const label=order[j],guide=face+' '+(dark?'Mask sweep '+label:label+' cheek');
      const id=prefix+(dark?'M':'P')+(j+1);
      const refSeg=a.paths[(dark?0:4*n)+side*size+j];
      const oldSeg=dark&&j===3?null:b.paths[6*side+(dark?0:3)+j];
      assert(refSeg[0]===kind&&(!oldSeg||oldSeg[0]===kind));
      const updated=fresh.guides[guide].ridge;
      const title=(prefix?ranges[side]+' · ':'')+(dark?'Mask ':'Cream ')+label.toLowerCase();
      const row={id,name:title,kind:'pair',tone:kind,
        r:strand(align(a,refSeg[1]),'visible trace'),v:oldSeg?strand(align(b,oldSeg[1]),guide):null,c:strand(align(b,updated),guide)};
      g.measureRows.push(row);
     }
    }
   }
   g.gridView=[0,g.id==='front'?21:17,100,g.id==='front'?79:83];
 }
 const registry=new Set();
 for(const g of groups){
   g.layers=[];
   if(g.measureRows?.length||g.rows.length)g.layers.push({label:'Main lines',rows:g.measureRows||g.rows,main:true});
 }
 for(const {group,label,rows} of [...near,...brows,...ears,...far,...muzzle,...profiles]){
   const g=groups.find(x=>x.id===group);
   assert(g&&rows.length&&!g.layers.some(l=>l.label===label),label);
   const records=rows.map(([id,name,...curves])=>{
     assert(curves.length===3&&curves.some(Boolean)&&!registry.has(id),id);registry.add(id);
     const result={id,name,kind:'manual'};
     for(const [i,arr] of curves.entries()){
       const k=keys[i];if(i===2 && id in traced)curves[i]=traced[id];if(!curves[i]){result[k]=null;continue}
       assert(curves[i].length>=4&&curves[i].length%2===0&&curves[i].every(Number.isFinite),id);
       const xy=asPoints(curves[i]);
       let track;
       if(g.pair){
         const [x,y,w,h]=g.pair[i].rect;
         track=xy.map(([u,t])=>[50+(u-x-w/2)*94/w,50+(t-y-h/2)*94/w]);
       }else{
         const [x,y,b,c]=study.anchors[i?1:0],dx=b-x,dy=c-y,scale=24/(dx*dx+dy*dy);
         track=xy.map(([u,t])=>[50+((u-x)*dx+(t-y)*dy)*scale,58+((t-y)*dx-(u-x)*dy)*scale]);
       }
       result[k]=strand(track,'visible edge');
     }
     return result;
   });
   g.layers.push({label,rows:records,main:false});
 }
 const views=groups.flatMap(g=>g.layers.flatMap(l=>l.rows.map(r=>[g,r,l.label])));
 for(const g of groups.filter(z=>z.layers.length)){
   const range=(g.gridView||g.view).slice();
   for(const layer of g.layers)for(const record of layer.rows)for(const k of keys)for(const [x,y] of (record[k]?.p||[])){
     assert(x>=0&&y>=0&&x<=100&&y<=100,record.id);
     range[0]=Math.min(range[0],Math.max(0,Math.floor(x)-2));
     range[1]=Math.min(range[1],Math.max(0,Math.floor(y)-2));
     range[2]=Math.max(range[2],Math.min(100,Math.ceil(x)+2));
     range[3]=Math.max(range[3],Math.min(100,Math.ceil(y)+2));
   }
   g.gridView=range;
 }
 const counts=[0,0,0];
 for(const [,r] of views)for(const [i,k] of keys.entries())if(r[k]){length(r[k]);counts[i]++}
 const columns=['View','ID','Feature','Evidence','Grid',...['Reference','Frozen V06','V06.1'].flatMap(k=>[k+' cells',k+' tip degrees',k+' method',k+' path C,R']),'Frozen minus reference (cells)','Revised minus reference (cells)'];
 const delta=(a,b)=>a&&b?col(b.length-a.length):'';
 const values=views.map(([g,r])=>[g.tab,r.id,r.name,r.kind,g.pair?'94 cells across crop':'24 cells between eyes',...keys.flatMap(k=>[col(r[k]?.length),r[k]?.angle??'',r[k]?.source??'',pathText(r[k])]),delta(r.r,r.v),delta(r.r,r.c)]);
 columns.splice(1,0,'Line set');
 values.forEach((row,i)=>row.splice(1,0,views[i][2]));
 const body=csv([columns,...values]);write(join(dir,'Trace lengths.csv'),body);
 const legacy=groups.flatMap(g=>g.rows);
 const data=legacy.map(({id,name,r,v,c,note,kind})=>[id,name,kind,...[r,v].flatMap(q=>q?[...q.tip.map(n=>n.toFixed(1)),q.angle??'',q.source,pathText(q)]:['','','','','']),note,col(r?.length),col(v?.length),col(c?.length),delta(r,v),delta(r,c),c?.angle??'',c?.source??'',pathText(c)]);
 write(join(dir,'Fur points.csv'),csv([['ID','Feature','Evidence','Portrait column','Portrait row','Portrait tip degrees','Portrait method','Portrait path C,R','V06 column','V06 row','V06 tip degrees','V06 method','V06 path C,R','Observation','Portrait cells','V06 cells','Revised cells','Frozen minus portrait (cells)','Revised minus portrait (cells)','Revised tip degrees','Revised method','Revised path C,R'],...data]));
 const summary={checkpoint:v.fileHash,bare:hash(images.c),rows:views.length,addedRows:registry.size,sets:groups.reduce((s,g)=>s+g.layers.length,0),counts,lines:counts.reduce((x,y)=>x+y),csv:hash(join(dir,'Trace lengths.csv'))};
 write(join(src,'lengths.json'),JSON.stringify(summary,null,2));
 console.log(summary);
 return summary;
}
