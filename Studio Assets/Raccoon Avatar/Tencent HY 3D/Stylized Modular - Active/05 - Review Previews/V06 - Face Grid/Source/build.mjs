import {src,dir,base,proj,join,read,write,hash,png} from './local.mjs';
import {study,proof,cells,status,counts,points,tones,ref,r27,r33,front,mouth} from './measure.mjs';
import {groups,rows} from './traces.mjs';
import {measureAll} from './lengths.mjs';
import assert from 'node:assert/strict';
const root=join(proj,'01 - References','Raccoon_Multi_View');
const getjson=n=>JSON.parse(read(join(src,n+'.json')));
const sides=getjson('sides');
assert(sides.restored&&sides.checkpoint===proof.checkpoint);
for(const [name,h] of Object.entries(sides.renders))assert.equal(hash(join(src,name)),h);
const images={r:ref,v:r27,f:front,l:join(src,'Profile -90.png'),rt:join(src,'Profile 90.png'),turn:r33,mouth,
  rf:join(root,'01_front.png'),rl:join(root,'04_left_profile.png'),rr:join(root,'02_right_profile.png')};
const anchors={rf:'a59e4bd2f1f9676e941a08f9a39e8bbf10865d97717a6c06e92a2d44771cfbc7',rl:'5f9bad87fc79673d19fb59426dc20406faae5e0217b6800d6fcbf6a0304399ea'};
for(const [id,h] of Object.entries(anchors))assert.equal(hash(images[id]),h);
const series=(m,c)=>[...m.map(p=>['mask',p]),...c.map(p=>['outer',p])];
const tracks=(d,side)=>{
 const r=getjson('ridges '+d);assert(r.checkpoint===proof.checkpoint);
 const get=n=>r.guides[side+' '+n].ridge;
 return series(['Upper','Middle','Lower'].map(k=>get('Mask sweep '+k)),['Upper','Middle','Lower'].map(k=>get(k+' cheek')));
};
const extra=(id,tab,title,summary,action,aspect,a,b,notes,note='The two crops have independent framing. Compare the projected order and direction of the tips.')=>({
 id,tab,title,summary,action,pair:[a,b],rows:[],view:[0,0,...aspect],captions:['Reference · '+tab,'Frozen V06 · '+tab],
 legend:'<b class="a">→ Dark mask</b> &nbsp; <b class="b">→ Cream layer</b> &nbsp; Lines follow the visible reference and the projected Blender ridges.',notes,note});
const fr=extra('front','Front','The lower return appears on both sides.',
 'The approved front view shows four dark endpoints on each cheek. The model has three on each side. The lower border curves straight toward the muzzle.',
 'Check both fourth tips from the front. Keep them short. They should turn inward below the widest dark point.',[278,145],
 {image:'rf',rect:[176,118,278,145],outline:[[215,153],[227,138],[234,128],[249,133],[301,127],[316,110],[323,110],[336,126],[381,133],[397,128],[410,141],[414,155],[424,164],[416,167],[433,174],[424,180],[442,190],[431,197],[446,208],[431,214],[436,217],[418,218],[429,227],[405,231],[412,239],[393,239],[396,245],[360,249],[328,254],[293,251],[254,246],[216,240],[227,233],[199,229],[205,222],[182,215],[203,197],[188,191],[204,181],[195,174],[211,169],[204,165],[213,160]],
 exclude:[[178,183],[188,185],[192,198],[201,211],[218,224],[229,229],[235,227],[251,232],[256,239],[251,249],[234,246],[226,238],[211,230],[198,217],[187,204]],
 paths:series([[[252,170],[238,173],[223,168.5]],[[242,178],[227,182],[213,186.5]],[[239,190],[221,199],[211.5,204]],[[242,201],[229,211],[222,219.5]],[[379,170],[392,173],[408,168.5]],[[390,178],[407,182],[417,186.5]],[[392,190],[406,199],[420,204]],[[391,201],[403,212],[410,219.5]]],[[[231,165],[214,173],[195,174]],[[221,179],[203,187],[188,191]],[[224,188],[203,204],[183,215]],[[400,166],[418,172],[433,174]],[[409,179],[426,187],[442,190]],[[404,189],[428,201],[446,208]]])},
 {image:'f',rect:[78,298,651,339.55],paths:[...tracks(0,'near'),...tracks(0,'far')]},
 [['Mask','The top points turn slightly up. The bottom points step back toward the mouth.','Preserve the inward return on both sides.'],['Cream fur','The top layer is shallower than the other layers. The model dips earlier.','Keep the three large points separate from the smaller jaw ends.'],['Brows','The pale arches have several changes in direction near the temples.','Avoid a continuous strip across the whole brow.']]);
const le=extra('left','Left-facing profile','The left-facing cheek loses its silhouette.',
 'In the approved profile, each cream layer ends at its rear edge. V06 shows the broad sides of the locks beyond their pointed ends.',
 'Compare the tip with the back edge of its own layer. Move the crest toward the rear contour before sharpening the tip.',[216,140],
 {image:'rl',rect:[147,124,216,140],outline:[[211,155],[216,135],[230,135],[253,135],[263,132],[273,131],[285,137],[304,146],[306,155],[305,166],[308,178],[313,190],[321,194],[339,218],[331,217],[347,236],[308,235],[310,246],[293,243],[292,249],[258,258],[209,257],[201,248],[199,238],[187,236],[175,229],[162,219],[161,207],[166,203],[182,201],[200,191],[211,181],[215,163]],
 paths:series([[[249,170],[262,172],[271,172]],[[251,178],[266,186],[280,189]],[[250,190],[269,199],[286,208]],[[250,202],[267,213],[282,225]]],[[[264,168],[286,174],[308,178]],[[274,183],[300,191],[321,194]],[[277,197],[300,207],[327,218]]])},
 {image:'l',rect:[89,342,514,333.15],paths:tracks(-90,'far')},
 [['Upper cream','The Blender tip ends around x424. The rounded outer edge continues to about x476.','Reorient the ridge so the broad return sits behind the visible tip.'],['Middle cream','The tip is near x418. The visible back edge reaches about x482.','Check the middle tuft on its own and with its neighbors.'],['Lower cream','The tip is near x428. The broad edge continues to about x504.','This is the largest apparent reversal. Inspect the underside at the same time.'],['Dark mask','The reference shows a fourth end near the lower jaw. Its counterpart is absent.','Test the short return together with the outer cream layer.']],
 'Positions use the 928 px Blender profile. The end of each ridge is measured. The visible outline is estimated by eye. Overlay lines can cross hidden surfaces.');
const ri=extra('right','Right-facing profile','The opposite cheek retains its pointed ends.',
 'On this side, all three cream ridges reach the outer edge. The visible layers sweep backward and separate clearly.',
 'Use this side to check how the other cheek should turn. Keep the natural differences between the two sides.',[216,140],
 {image:'rr',rect:[256,123,216,140],outline:[[318,141],[363,120],[375,133],[398,131],[406,132],[410,153],[410,176],[420,185],[441,195],[454,198],[462,201],[463,212],[453,225],[431,232],[424,244],[414,256],[360,258],[330,247],[340,243],[309,243],[318,236],[278,235],[293,216],[285,215],[311,194],[302,190],[320,180],[311,174],[316,164]],
 exclude:[[284,189],[294,186],[305,194],[317,207],[338,220],[360,232],[371,237],[375,235],[392,237],[400,244],[394,256],[373,255],[368,247],[351,242],[325,227],[303,212]],
 paths:series([[[376,170],[363,171],[350,168]],[[376,177],[358,183],[341,186]],[[379,190],[358,199],[336,204]],[[372,201],[351,213],[340,220]]],[[[349,165],[326,173],[311,174]],[[341,181],[317,189],[302,190]],[[339,194],[309,209],[292,215]]])},
 {image:'rt',rect:[339,342,514,333.15],paths:tracks(90,'near')},
 [['Pale layer','All three projected ridges lead to tapered ends.','Use the rearward sweep as a guide for the left-facing profile.'],['Mask','The lower boundary lacks the small final return.','Restore the fourth point without extending the widest part of the face.'],['Jaw','The smaller tips step inward under the longer cheek.','Keep the stagger and check the shadow below it.']]);
const turn=extra('turn','Head turn','The nose moves closer to the target at 33°.',
 'Matching eye spacing puts the portrait nose near C73 R73. At 27° the V06 center is near C71 R72. At 33° it is near C73 R73.',
 'Keep the framing fixed for the sculpt comparison. Treat the two-column offset as sensitive to the camera angle.',[1,1],
 {image:'v',rect:[84.75,-41.25,1212.5,1212.5],paths:[]},{image:'turn',rect:[123.25,7.25,787.5,787.5],paths:[]},
 [['Nose','A six-degree turn accounts for most of the apparent horizontal displacement.','Check the pose before altering muzzle length.'],['Near cheek','The lower tip shifts farther left after registration.','A turn that helps the nose does not correct the cheek.'],['Ear','The far ear moves even farther inward in this test.','Do not use a single feature to choose the camera.']],
 'These two Blender renders use the same frozen geometry and eye spacing. The 33° view is a diagnostic test.');
turn.captions=['V06 · 27°','V06 · 33°'];turn.legend='Matched eye openings · Identical mesh · Different camera angles';
groups.push(fr,le,ri,turn);
const lengths=measureAll(groups,images,study,proof);
const files=Object.fromEntries(Object.entries({points:'Fur points.csv',cells:'Grid cells.csv',marks:'Landmarks.csv',lengths:'Trace lengths.csv'}).map(([i,p])=>[i,read(join(dir,p),'utf8')]));
const jaw=JSON.parse(read(join(base,"V06.1 - Face Study","Checks","Mouth.json")));
const payload={jaw:jaw.samples,study,groups,counts,points,tones,lengths,cells:cells.map(c=>c.map(row=>row.slice(0,2))),files,images:Object.fromEntries(Object.entries(images).map(([k,p])=>[k,png(p)]))};
const html=read(join(src,'template.html'),'utf8').replace('DATA_SLOT',()=>JSON.stringify(payload).replaceAll('<','\\u003c')).replace('APP_SLOT',()=>read(join(src,'viewer.js'),'utf8'));
write(join(src,'Candidate.html'),html);
write(join(src,'audit.json'),JSON.stringify({checkpoint:proof.checkpoint,frame:153,roll:'aligned on the centers of the two eye openings',reviewPositions:cells.length,coverage:counts,areas:groups.map(g=>g.tab),features:rows.length,projectedGuides:28,files:Object.fromEntries(Object.entries(images).map(([id,file])=>[id,{file,sha256:hash(file)}]))},null,2));
console.log(groups.length,'views',rows.length,'features',counts.paired,'matched cells');

