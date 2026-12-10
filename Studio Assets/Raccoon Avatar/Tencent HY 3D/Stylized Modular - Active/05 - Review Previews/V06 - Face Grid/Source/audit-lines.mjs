import {src,read,join} from './local.mjs';
const {groups,study}=JSON.parse(read(join(src,'Candidate.html'),'utf8').split('<script id="dataset" type="application/json">')[1].split('</script>')[0]);
function contains([x,y],poly){
 let inside=false;
 for(let i=0,j=poly.length-1;i<poly.length;j=i++){
 const [a,b]=poly[j],[c,d]=poly[i];
 if((b>y)!==(d>y) && x<(c-a)*(y-b)/(d-b)+a) inside=!inside;
 }return inside;
}
function boundary(pt,poly){
 let d=1e5;
 for(let i=0;i<poly.length;i++){
  const [x,y]=poly[i],[a,b]=poly[(i+1)%poly.length],dx=a-x,dy=b-y;
  const t=Math.min(1,Math.max(0,((pt[0]-x)*dx+(pt[1]-y)*dy)/(dx**2+dy**2||1)));
  d=Math.min(d,Math.hypot(pt[0]-x-dx*t,pt[1]-y-dy*t));
 }
 return d;
}
let total=0,problems=[];
for(const g of groups)for(const layer of g.layers.filter(l=>!l.main))for(const row of layer.rows){
 if(!row.r)continue;
 const r=g.pair?.[0];
 const [x,y,b,c]=study.anchors[0];
 const srcPoint=r?([u,v])=>[r.rect[0]+r.rect[2]/2+(u-50)*r.rect[2]/94,r.rect[1]+r.rect[3]/2+(v-50)*r.rect[2]/94]:
    ([u,v])=>[x+((u-50)*(b-x)-(v-58)*(c-y))/24,y+((u-50)*(c-y)+(v-58)*(b-x))/24];
 const borders=r?[r.outline]:study.refPolys,cut=r?r.exclude:study.boom;
 const pts=row.r.p.map(srcPoint);const violations=[];
 let d=0,where=null;
 for(let j=1;j<pts.length;j++){
  const [u,v]=pts[j-1],[a,z]=pts[j],n=Math.ceil(Math.hypot(a-u,z-v));
  for(let t=0;t<=n;t++){const pt=[u+(a-u)*t/n,v+(z-v)*t/n];total++;
    const outside=!borders.some(poly=>contains(pt,poly)),behind=cut&&contains(pt,cut);
    if(outside||behind){const gap=behind?boundary(pt,cut):Math.min(...borders.map(poly=>boundary(pt,poly)));if(gap>d){d=gap;where=[pt.map(Math.round),behind?'hidden':'out']}}
  }
 }
 if(d>1.45)problems.push([row.id,+d.toFixed(2),...where]);
}
console.log('Reference samples',total,'off-image or obstructed by more than 1.45 source pixels',problems.length,JSON.stringify(problems));
if(problems.length)process.exitCode=1;

