import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';

const [stage, ffmpeg] = process.argv.slice(2);
const work = join(stage, 'Furniture', 'Chair Work in Progress');
const folder = join(work, 'Registered V1');
const stagePath = join(stage,'Rooms and Backgrounds','Reference Match - Wide','Raccoon Studio - Reference Match - Wide.png');
const draftPath = join(work,'Chair-Free Backing - Unregistered Draft.png');
const fixedNames = [
  ['Furniture','Desk Foreground','Desk Front - Exact Plate Holdout.png'],
  ['Desk Props','Boom and Cable','Wide Studio - Movable Boom and Cable.png'],
  ['Desk Props','Foreground','Wide Studio - Foreground Figurine.png'],
  ['Desk Props','Foreground','Wide Studio - Foreground Plant.png']
];
const width=1672, height=941, pixelCount=width*height;
const proofWidth=620, proofHeight=630, proofTop=210, shift=-32;
const digest = path => createHash('sha256').update(readFileSync(path)).digest('hex');
const starting = [digest(stagePath), digest(draftPath)];
function run(args,input) {
  const proc = spawnSync(ffmpeg,['-nostdin','-hide_banner','-loglevel','error',...args],
                         { input,maxBuffer:8*1024*1024,windowsHide:true });
  if (proc.status!==0) {
    throw new Error(String(proc.error??proc.stderr).trim());
  }
  return proc.stdout;
}
function loadPng(path) {
  const b=readFileSync(path);
  if (b.readUInt32BE(16)!==width || b.readUInt32BE(20)!==height) {
    throw new Error('Stage dimensions differ: '+path);
  }
  const raster=run(['-threads','1','-i',path,'-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-threads','1','pipe:1']);
  if(raster.length!==pixelCount*4)throw new Error('Bad decoded source size.');
  return raster;
}
function writePng(name, raster, w=width, h=height) {
  const next=join(folder,name);
  if(existsSync(next))throw new Error('Will not overwrite '+next);
  run(['-n','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,
       '-i','pipe:0','-frames:v','1','-threads','1','-update','1',next],raster);
}
const stagePixels=loadPng(stagePath), draftPixels=loadPng(draftPath);
const fixed=fixedNames.map(p=>loadPng(join(stage,...p)));
const fixedAlpha=new Uint8Array(pixelCount);
for(let p=0;p<pixelCount;p++)for(const rgba of fixed)fixedAlpha[p]=Math.max(fixedAlpha[p],rgba[p*4+3]);

// Verify registration only on regions present in both pictures, not on inpainted pixels.
const anchors=[[9,34,573,190],[578,62,713,187],[616,613,715,703],[781,716,1420,744]];
function registrationError(dx,dy) {
  let total=0, n=0;
  for(const [x1,y1,x2,y2] of anchors)for(let y=y1;y<y2;y+=4)for(let x=x1;x<x2;x+=4){
    const a=(y*width+x)*4, b=((y+dy)*width+x+dx)*4;
    for(let c=0;c<3;c++)total+=Math.min(36,Math.abs(stagePixels[a+c]-draftPixels[b+c]));
    n+=3;
  }
  return total/n;
}
let reg={dx:0,dy:0,error:registrationError(0,0)};
for(let dy=-4;dy<=4;dy++)for(let dx=-4;dx<=4;dx++){
  const error=registrationError(dx,dy);
  if(error+0.02<reg.error)reg={dx,dy,error};
}

// Contours below use the chair pixel guide starting at stage y=209.
const outer=[
  [-5,242],[15,220],[30,188],[41,150],[51,119],[63,85],[77,56],[91,40],
  [109,29],[135,21],[166,18],[198,18],[227,21],[250,25],[269,33],[287,47],
  [298,65],[304,87],[310,120],[316,161],[324,193],[336,211],[353,226],
  [378,245],[399,262],[416,284],[425,305],[428,330],[423,353],[412,380],
  [404,400],[402,421],[404,442],[414,472],[425,499],[434,527],[439,549],
  [441,575],[436,590],[405,603],[241,617],[16,623],[-5,623],[-5,541],
  [29,539],[25,511],[16,471],[3,432],[-5,413]
];
const farArm=[
  [454,519],[461,511],[480,505],[507,503],[535,504],[563,510],[583,518],
  [594,528],[597,539],[592,548],[578,553],[544,556],[538,566],[541,586],
  [468,598],[465,558],[455,547],[452,534]
];
const nearArm=[
  [42,533],[57,527],[84,522],[111,521],[147,521],[177,524],[209,535],
  [222,545],[231,559],[234,572],[231,584],[223,591],[198,596],
  [161,590],[126,582],[72,571],[52,552],[43,541]
];
const vents=[
  [[106,291],[112,273],[123,250],[136,228],[154,223],[160,228],
   [161,251],[161,280],[157,287],[145,290],[122,293],[107,295]],
  [[241,225],[253,222],[265,225],[276,245],[286,265],[296,285],
   [295,292],[287,295],[265,290],[246,286],[241,272],[239,243]]
];
function paintPolygon(layer,polygon,strength=255){
  for(let y=0;y<height;y++){
    const iy=y+0.5-209, xs=[];
    for(let j=0;j<polygon.length;j++){
      const [a,b]=polygon[j], [c,d]=polygon[(j+1)%polygon.length];
      if((b>iy)===(d>iy))continue;
      xs.push(a+(iy-b)*(c-a)/(d-b));
    }
    xs.sort((a,b)=>a-b);
    for(let k=0;k+1<xs.length;k+=2){
      const a=Math.max(0,Math.ceil(xs[k]-.5)), b=Math.min(width,Math.ceil(xs[k+1]-.5));
      if(b>a)layer.fill(strength,y*width+a,y*width+b);
    }
  }
}
const shape=new Uint8Array(pixelCount);
for(const part of [outer,farArm,nearArm])paintPolygon(shape,part);
const chairInterior=shape.slice();
for(const vent of vents)paintPolygon(chairInterior,vent,0);

function spread(input,radius,axis,soft){
  const output=new Uint8Array(pixelCount);
  const m=axis===1?width:height, n=axis===1?height:width;
  const locate=(j,k)=>axis===1?j*width+k:k*width+j;
  for(let j=0;j<n;j++){
    let total=0;
    for(let k=0;k<=radius;k++)total+=input[locate(j,k)];
    for(let k=0;k<m;k++){
      const divisor=Math.min(m-1,k+radius)-Math.max(0,k-radius)+1;
      output[locate(j,k)]=soft?Math.round(total/divisor):(total>0?255:0);
      if(k>=radius)total-=input[locate(j,k-radius)];
      if(k+radius+1<m)total+=input[locate(j,k+radius+1)];
    }
  }
  return output;
}
const patchAlpha=spread(spread(spread(spread(shape,11,1,false),11,0,false),9,1,true),9,0,true);
const softChair=spread(spread(chairInterior,1,1,true),1,0,true);
const plate=Buffer.from(stagePixels);
const chair=Buffer.alloc(pixelCount*4);
const mask=Buffer.alloc(pixelCount*4);
let patchCount=0, changed=0, chairOpaque=0, occluded=0;
const blend=(back,front,alpha)=>Math.round(back+(front-back)*(alpha/255));
for(let p=0;p<pixelCount;p++){
  const i=p*4, x=p%width, y=(p-x)/width;
  const protection=1-fixedAlpha[p]/255;
  const a=Math.round(patchAlpha[p]*protection);
  const cx=Math.max(0,Math.min(width-1,x+reg.dx));
  const cy=Math.max(0,Math.min(height-1,y+reg.dy));
  const src=(cy*width+cx)*4;
  const ca=Math.round(softChair[p]*protection);
  if(a>0){
    patchCount++;
    for(let c=0;c<3;c++)plate[i+c]=blend(stagePixels[i+c],draftPixels[src+c],a);
  }
  if(plate[i]!==stagePixels[i]||plate[i+1]!==stagePixels[i+1]||plate[i+2]!==stagePixels[i+2]){
    changed++;
    if(a===0||x>630||y<198||y>855)throw new Error('Room patch changed pixels beyond the chair area.');
  }
  if(ca>0){
    chair[i]=stagePixels[i];chair[i+1]=stagePixels[i+1];chair[i+2]=stagePixels[i+2];chair[i+3]=ca;
  }
  if(ca===255)chairOpaque++;
  if(softChair[p]>250&&fixedAlpha[p]>245)occluded++;
  mask[i]=a;mask[i+1]=a;mask[i+2]=a;mask[i+3]=255;
}
function proofAt(dx){
  const out=Buffer.from(plate);
  for(let p=0;p<pixelCount;p++){
    const x=p%width, y=(p-x)/width, i=p*4;
    const src=(y*width+x-dx)*4;
    if(x-dx>=0&&x-dx<width&&chair[src+3]>0){
      for(let c=0;c<3;c++)out[i+c]=blend(out[i+c],chair[src+c],chair[src+3]);
    }
    for(const layer of fixed)if(layer[i+3]>0){
      for(let c=0;c<3;c++)out[i+c]=blend(out[i+c],layer[i+c],layer[i+3]);
    }
  }
  return out;
}
const defaultProof=proofAt(0),shiftedProof=proofAt(shift);
const proofOutWidth=proofWidth*2+8, duo=Buffer.alloc(proofOutWidth*proofHeight*4);
for(let y=0;y<proofHeight;y++){
  const input=(proofTop+y)*width*4, out=y*proofOutWidth*4;
  defaultProof.copy(duo,out,input,input+proofWidth*4);
  shiftedProof.copy(duo,out+(proofWidth+8)*4,input,input+proofWidth*4);
  for(let x=proofWidth;x<proofWidth+8;x++){
    const i=out+x*4;
    duo[i]=19;duo[i+1]=43;duo[i+2]=43;duo[i+3]=255;
  }
}
writePng('Wide Studio - Registered Chair-Free Backing.png',plate);
writePng('Wide Studio - Movable Chair - Visible Upholstery.png',chair);
writePng('Wide Studio - Chair Backing Patch Matte.png',mask);
writePng('QA - Chair Default and Shifted.png',duo,proofOutWidth,proofHeight);
const line = pts => pts.map(([x,y])=>x+','+(y+209)).join(' ');
const svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1672 941" width="1672" height="941">'+
  '<title>Chair outline, armrests and open vents</title><desc>Subtract separate fixed foreground mattes for the final visible-plate export.</desc>'+
  '<mask id="chair"><rect width="1672" height="941" fill="black"/>'+
  [outer,nearArm,farArm].map(p=>'<polygon points="'+line(p)+'" fill="white"/>').join('')+
  vents.map(p=>'<polygon points="'+line(p)+'" fill="black"/>').join('')+
  '</mask><rect width="1672" height="941" fill="white" mask="url(#chair)"/></svg>';
writeFileSync(join(folder,'Wide Studio - Chair Shape.svg'),svg,{flag:'wx'});
if(starting[0]!==digest(stagePath)||starting[1]!==digest(draftPath))throw new Error('An original changed.');
const report={sourceCanvas:[width,height],draftOffsetSamplesFrom:[reg.dx,reg.dy],
              meanRgbError:Number(reg.error.toFixed(3)),changedPixels:changed,patchPixels:patchCount,
              chairOpaquePixels:chairOpaque,heldOutUpholsteryPixels:occluded,
              proof:{left:[0,0],right:[shift,0]},sourceHashes:starting};
writeFileSync(join(folder,'Wide Studio - Chair Test Results.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(report));
