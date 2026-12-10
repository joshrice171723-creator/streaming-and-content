import {chrome,ref,src,join,png} from './local.mjs';
const browser=await chrome();
try{
const page=await browser.newPage();
const views=[['Near ear detail',ref,220,70,125,215,4,10],['Far ear detail',ref,635,100,120,90,5,10],['Bridge detail',ref,490,280,215,105,4,10],['Chin detail',ref,555,515,194,110,4,10]];
for(const [name,im,x,y,w,h,z,tick] of views){
const W=Math.ceil(w*z+60),H=Math.ceil(h*z+50);await page.setViewportSize({width:W,height:H});
await page.setContent('<style>body{margin:0}canvas{display:block}</style><canvas width="'+W+'" height="'+H+'"></canvas>');
await page.evaluate(async ([data,x,y,w,h,z,tick])=>{
 const im=new Image(); im.src=data; await im.decode();const g=document.querySelector('canvas').getContext('2d');g.fillStyle='#18262a';g.fillRect(0,0,g.canvas.width,g.canvas.height);g.drawImage(im,x,y,w,h,40,28,w*z,h*z);
 g.font='12px Segoe UI';g.lineWidth=1;
 for(let k=Math.ceil(x/tick)*tick;k<=x+w;k+=tick){let u=(k-x)*z; g.fillStyle='#85e1eb3d';g.fillRect(Math.round(40+u),28,1,h*z);g.fillStyle='#d8efec';g.fillText(k+'',30+u,20);g.fillText(k+'',30+u,h*z+45)}
 for(let k=Math.ceil(y/tick)*tick;k<=y+h;k+=tick){let v=(k-y)*z;g.fillStyle='#85e1eb3d';g.fillRect(40,Math.round(28+v),w*z,1);g.fillStyle='#d8efec';g.fillText(k+'',7,32+v)}
},[png(im),x,y,w,h,z,tick]);await page.screenshot({path:join(src,name+'.png')});
}
}finally{await browser.close()}
