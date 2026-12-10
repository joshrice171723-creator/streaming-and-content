import {chrome,src,dir,join,png,read} from './local.mjs';
const browser=await chrome();try{
const p=await browser.newPage({viewport:{width:1560,height:990}});
for(const [k,names] of [['near',['cheek','jaw','brow','center','ear','rim']],['far',['farEar','farMask','farPale','farJaw','muzzle','turn']]]){
await p.setContent('<style>body{background:#20292f;margin:0;display:grid;grid-template-columns:repeat(2,780px)}img{width:770px;display:block;margin-top:-84px}div{overflow:hidden;height:330px;border-bottom:1px solid #63928d}</style>'+names.map(n=>'<div><img src="'+png(join(src,'Review '+n+'.png'))+'"></div>').join(''));await p.evaluate(()=>Promise.all(Array.from(document.images).map(i=>i.decode())));await p.screenshot({path:join(src,k+' check.png')})
}
}finally{await browser.close()}
