import {chrome,ref,src,join,png} from './local.mjs';
const browser=await chrome();
try{
const page=await browser.newPage({viewport:{width:1200,height:1060}});
await page.setContent('<html><style>body{margin:0}canvas{display:block}</style><canvas width="1200" height="1060"></canvas></html>');
await page.evaluate(async data=>{
 const im=new Image(); im.src=data; await im.decode();const g=document.querySelector('canvas').getContext('2d');g.fillStyle='#15222a';g.fillRect(0,0,1200,1060);g.drawImage(im,190,50,283,255,40,30,1132,1020);
 g.font='12px Segoe UI';g.lineWidth=1;
 for(let x=0;x<29;x++){g.fillStyle='#0002';g.fillRect(40+x*40,30,1,1020);g.fillStyle='#d8efec';g.fillText(190+x*10+'',30+x*40,20)}
 for(let y=0;y<26;y++){g.fillStyle='#ffffff21';g.fillRect(40,30+y*40,1132,1);g.fillStyle='#d8efec';g.fillText(50+y*10+'',7,34+y*40)}
},png(ref));await page.screenshot({path:join(src,'Portrait coordinates.png')});
}finally{await browser.close()}
