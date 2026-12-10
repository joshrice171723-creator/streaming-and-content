import {outline,upperOutline} from './depth-traces.mjs';
import {dep,require,read,write,join,src,dir,base,proj,ref,face,hash} from './local.mjs';
import assert from 'node:assert/strict';
const {PNG}=require(join(dep,'pngjs'));
const readJSON=p=>JSON.parse(read(p,'utf8'));
const study=readJSON(join(src,'landmarks.json'));
const proof=readJSON(join(src,'render-check.json'));
const prev=join(base,'V06 - Cheek Tips T01','Checks');
const prior=readJSON(join(prev,'final02.json')), verify=readJSON(join(prev,'Verified check.json'));
assert.equal(hash(verify.model),prior.fileHash);
assert.equal(prior.fileHash,proof.checkpoint);
assert.equal(hash(face),prior.renders['Face.png']);
assert.equal(hash(ref),'43eee279dde8fa268bf6b578f76acc0a7615efc5773c6eeccf7117bf4171d398');
assert(proof.restored && proof.frame===153);
Object.entries(proof.renders).forEach(([name,h])=>assert.equal(hash(join(src,name)),h));
const mouth=join(base,'V06 - Mouth and Teeth','Fixed - Parted.png');
const speech=readJSON(join(base,'V06 - Mouth and Teeth','Fixed checks.json'));
assert.equal(hash(mouth),speech.renders['Fixed - Parted.png']);assert.equal(speech.source,proof.checkpoint);
const r27=join(src,'V06 27.png'),r33=join(src,'V06 33.png'),front=join(src,'V06 0.png');
const revised=join(base,'V06.1 - Face Study','Review','Bare.png');
const im=[ref,r27,revised].map(f=>PNG.sync.read(read(f)));
assert.equal(im[1].width,im[2].width);assert.equal(im[1].height,im[2].height);
// The eye positions and the camera are fixed. Replace the changed cheek outlines
// before measuring the same cells in the revised frame.
const contour=study.modPolys[0],oldIndex=x=>contour.findIndex(([px,py])=>px===x[0]&&py===x[1]);
const from=oldIndex([1020,510]),chin=oldIndex([972,956]),start=oldIndex([431,967]),end=oldIndex([266,677]);
assert(0<from&&from<chin&&chin<start&&start<end);
const revisedPoly=[...upperOutline,...outline.slice(1),
 ...contour.slice(chin,start+1),[365,970],[382,956],[295,960],[327,929],[258,923],[298,867],[274,854],[248,855],[195,865],[242,827],[270,776],[234,766],[267,742],[267,710],[260,707],[269,704],
 [266,677]];
const toGrid=(p,a)=>{let [x,y,b,c]=a,dx=b-x,dy=c-y,d=(dx*dx+dy*dy)/24;return [50+((p[0]-x)*dx+(p[1]-y)*dy)/d,58+((p[1]-y)*dx-(p[0]-x)*dy)/d]};
const toLocal=(x,y,a)=>[a[0]+((x-50)*(a[2]-a[0])-(y-58)*(a[3]-a[1]))/24,a[1]+((x-50)*(a[3]-a[1])+(y-58)*(a[2]-a[0]))/24];
function contains([x,y],poly){
 let inside=false;
 for(let i=0,j=poly.length-1;i<poly.length;j=i++){
 const [a,b]=poly[j],[c,d]=poly[i];
 if((b>y)!==(d>y) && x<(c-a)*(y-b)/(d-b)+a) inside=!inside;
 }return inside;
}
function label(ax,ay,n){
 const [x,y]=toLocal(ax,ay,study.anchors[n?1:0]);
 if(study.eyes[n?1:0].some(([xc,yc,rx,ry])=>((x-xc)/rx)**2+((y-yc)/ry)**2<1))return 'eye';
 if(!n&&contains([x,y],study.boom))return 'hidden';
 if(!(n===2?[revisedPoly]:n?study.modPolys:study.refPolys).some(p=>contains([x,y],p)))return 'outside';
 return 'face';
}
function sample(x,y,n){
 const labels=new Set();
 for(let j=0;j<3;j++)for(let i=0;i<3;i++)labels.add(label(x+i/2,y+j/2,n));
 if(labels.has('eye'))return ['eye'];
 if(labels.has('hidden'))return ['hidden'];
 if(!labels.has('face'))return ['outside'];
 if(labels.size!==1)return ['edge'];
 const a=study.anchors[n?1:0],b=toLocal(x,y,a),c=toLocal(x+1,y+1,a);
 const px=im[n],rgb=[0,0,0];let N=0;
 for(let sy=Math.floor(b[1])-1;sy<=Math.ceil(c[1])+1;sy++)for(let sx=Math.floor(b[0])-1;sx<=Math.ceil(c[0])+1;sx++){
 const [u,v]=toGrid([sx+.5,sy+.5],a);
 if(u<x||v<y||u>=x+1||v>=y+1)continue;
 assert(sx>=0&&sy>=0&&sx<px.width&&sy<px.height);
 const id=(sy*px.width+sx)*4;N++;for(let k=0;k<3;k++)rgb[k]+=px.data[id+k];
 }
 assert(N);const mean=rgb.map(k=>Math.round(k/N));const lum=Math.round(mean[0]*.2126+mean[1]*.7152+mean[2]*.0722);
 return ['face','#'+mean.map(c=>c.toString(16).padStart(2,'0')).join('').toUpperCase(),lum,N];
}
const cells=Array.from({length:10000},(_,k)=>[sample(k%100,Math.floor(k/100),0),sample(k%100,Math.floor(k/100),1),sample(k%100,Math.floor(k/100),2)]);
const status=cells.map(row=>row.every(v=>v[0]==='face')?'paired':row.some(v=>v[0]==='eye')?'protected':row.some(v=>v[0]==='hidden')?'occluded':row.some(v=>v[0]==='edge')?'boundary':row[0][0]==='face'?'portrait only':row.some(v=>v[0]==='face')?'model only':'outside');
const counts=status.reduce((o,v)=>(o[v]=(o[v]||0)+1,o),{});
const points=study.points.map(([n,...p])=>[n,...p.map((q,i)=>q?toGrid(q,study.anchors[i]).map(v=>Math.round(v*10)/10):[null,null])]);
const csv=rows=>'\uFEFF'+rows.map(row=>row.map(x=>'"'+String(x??'').replaceAll('"','""')+'"').join(',')).join('\r\n')+'\r\n';
function exportCells(areas){
 let rows=[['Column','Row','Coverage','Portrait status','Portrait sRGB','Portrait luma','Portrait pixels','Frozen status','Frozen sRGB','Frozen luma','Frozen pixels','Revised status','Revised sRGB','Revised luma','Revised pixels','Review windows']];
 cells.forEach((row,i)=>{const x=i%100,y=Math.floor(i/100);
 const regions=areas.filter(({box:[x0,y0,x1,y1]})=>x>=x0&&x<=x1&&y>=y0&&y<=y1).map(a=>a.name);
 rows.push([x,y,status[i],...row.flatMap(v=>Array.from({length:4},(_,j)=>v[j]??'')),regions.join(' | ')]);});
 assert(rows.length===10001&&new Set(rows.slice(1).map(r=>r[0]+':'+r[1])).size===10000);
 write(join(dir,'Grid cells.csv'),csv(rows));
 let mark=[['Landmark','Portrait C','Portrait R','V06 C','V06 R','33 deg C','33 deg R','Portrait source x','Portrait source y','V06 source x','V06 source y','33 deg source x','33 deg source y']];
 points.forEach(([name,...p],i)=>mark.push([name,...p.flat(),...study.points[i].slice(1).flatMap(q=>q||[null,null])]));
 write(join(dir,'Landmarks.csv'),csv(mark));
}
const tones=study.controlSamples.map(([label,box])=>{
 const [x0,y0,x1,y1]=box;
 let values=[[],[],[]];
 for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
 const id=y*100+x;if(status[id]==='paired')cells[id].forEach((v,k)=>values[k].push(v[2]));
 }
 return {label,box,n:values[0].length,means:values.map(v=>Math.round(v.reduce((a,b)=>a+b,0)/v.length))};
});
if(process.argv[1]===join(src,'measure.mjs'))console.log(counts,tones,points);
export {study,proof,cells,status,counts,points,tones,exportCells,ref,r27,r33,front,mouth};

