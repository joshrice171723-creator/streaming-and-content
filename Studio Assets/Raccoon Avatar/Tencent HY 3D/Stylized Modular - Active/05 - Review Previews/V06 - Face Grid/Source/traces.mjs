import {read,join,src,dir,write,hash,base,proj} from './local.mjs';
import {study,proof,points,tones,counts,exportCells} from './measure.mjs';
import assert from 'node:assert/strict';
const projection=JSON.parse(read(join(src,'projected.json')));
assert(projection.checkpoint===proof.checkpoint&&projection.restored);
const allGuides=projection.guides;
const coords=(p,a)=>{let [x,y,b,c]=a,dx=b-x,dy=c-y,d=(dx*dx+dy*dy)/24;return [50+((p[0]-x)*dx+(p[1]-y)*dy)/d,58+((p[1]-y)*dx-(p[0]-x)*dy)/d]};
const grid=(p,n)=>coords(p,study.anchors[n]).map(v=>+v.toFixed(3));
const groups=[];
let g;
function group(id,tab,title,view,summary,action) {
 g={id,tab,title,view,summary,action,rows:[]};groups.push(g);
}
const used=new Set();
function trace(id,name,r,v,note,kind='pair'){
 function path(q,side){
  if(!q)return null;
  let points=[];
  if(typeof q==='string'){
   used.add(q);points=allGuides[q].ridge;
  }else for(let i=0;i<q.length;i+=2)points.push([q[i],q[i+1]]);
  const p=points.map(x=>grid(x,side)),tip=p.at(-1);
  let target=3,base=tip,span=0;
  for(let j=p.length-2;j>=0;j--){
    const a=p[j+1],b=p[j],d=Math.hypot(b[0]-a[0],b[1]-a[1]);if(d<.0001)continue;
    const t=Math.min(1,target/d);base=a.map((x,i)=>x+(b[i]-x)*t);span+=d*t;target-=d*t;
    if(target<.0001)break;
  }
  const dir=Math.atan2(tip[1]-base[1],Math.abs(tip[0]-base[0]))*180/Math.PI;
  const angle=span<1.65||kind==='edge'||kind==='covered'||kind==='unclear'?null:Math.round(dir/5)*5;
  return {p,tip,base,angle,source:typeof q==='string'?q:'trace'};
 }
 g.rows.push({id,name,r:path(r,0),v:path(v,1),note,kind});
}
group('mask','Eye mask','Four dark points in the portrait. Three in V06.',[13,49,58,82],
 'The top point turns up. The next three turn progressively down. V06 repeats nearly the same downward slope.',
 'Keep the existing roots. Turn the top tip upward and flatten the second. Retain the third. Add a short fourth return toward the jaw.');
trace('M1','Upper mask',[387,395,365,409,348,414,326.5,406.5],'near Mask sweep Upper','The upper tip bends up into the pale layer. V06 points down.');
trace('M2','Middle mask',[390,431,358,439,315,448,292,451.5],'near Mask sweep Middle','The second tip runs almost level. V06 slopes down too soon.');
trace('M3','Lower mask',[372,449,333,470,302,484,280.5,492],'near Mask sweep Lower','This is the closest match. Keep its slope and ease its outward reach.');
trace('M4','Jaw return',[361,478,329,510,307,531],null,'The fourth tip turns back toward the chin. V06 has a smooth lower border here.','missing');
group('cheek','Near cheek','Three cream points sit behind the mask.',[2,43,49,81],
 'All three pale tips land within one row of the portrait. V06 extends them roughly two columns farther left.',
 'Preserve their order. Flatten the upper finish, ease the lower bend and keep a visible shadow under each crest.');
trace('T1','Slate temple',[366,332,329,355,283,386,247,401],'near Temple sweep','A short point finishes over the pale tier. V06 stretches its highlight further back.');
trace('P1','Upper cream',[342,395,293,411,254,425,226,429],'near Upper cheek','The portrait levels off at the end. V06 continues downward.');
trace('P2','Middle cream',[322,433,281,450,236,463,211.5,466],'near Middle cheek','The return edge is longer and flatter in the portrait.');
trace('P3','Lower cream',[297,464,259,493,212,513,187,521],'near Lower cheek','The broadest point reaches farthest. Its root is partly hidden in the portrait.','partial');
group('jaw','Near jaw','Three smaller tips turn back under the cheek.',[6,64,53,93],
 'The lower silhouette steps inward. The portrait shows mostly the ends of these tufts. Their buried joins cannot be measured.',
 'Keep the step inward. Let the bottom ridge fade into the chin shadow. Check the underside at the front view.');
trace('J1','Upper jaw',[271,522,241,548,222,558],'near Upper jaw tuft','The upper return sits about two columns farther out in V06.','partial');
trace('J2','Middle jaw',[285,551,263,567,242,577],'near Middle jaw tuft','This end runs flatter in the portrait. Compare the short exposed segment only.','partial');
trace('J3','Lower jaw',[322,573,300,580,281,587],'near Lower jaw tuft','The smallest tip finishes close to the jaw shadow.','partial');
trace('J4','Chin accent',null,'Fur | Right under chin break','The model has a separate short ridge. The portrait does not resolve its root.','covered');
trace('J5','Mask underside',[411,520,394,529,383,539],[663,858,644,880,630,892],'This small color corner lies closer to the muzzle. It is separate from the four outer mask tips.','edge');
group('brow','Near brow','The brow breaks into short opposing points.',[19,39,66,61],
 'The pale brow in V06 flows into one long band. The portrait changes direction in short steps above and below that band.',
 'Keep the eye opening fixed. Use small overlapping breaks at the outer brow and a softer roll at the inner end.');
trace('B1','Upper break',[461,340,431,323,408,321],null,'The upper pale edge has a short backward tip. V06 has a smooth arch.','missing');
trace('B2','Middle break',[446,334,425,338,373,352],null,'A small pale step turns back above the temple. V06 blends through it.','missing');
trace('B3','Outer brow tail',[402,360,356,386,305,395],null,'The pale tail ends separately above the first large cream point. V06 joins them.','missing');
trace('B4','Dark upper notch',[511,357,471,354,441,350],null,'A small dark wedge interrupts the pale lower edge. It is a marking, not another cheek tip.','edge');
trace('B5','Dark lower notch',[451,357,430,366,396.5,378],null,'The second small notch divides the brow from the mask.','edge');
trace('B6','Inner brow',[492,335,526,345,541,352],[690,548,769,559,824,565],'The portrait rounds down next to the bridge. V06 ends in a narrow horizontal flick.','edge');
trace('B7','Temple notch',[281,370,303,363,315,353],null,'A dark seam separates the temple from the upper sweep. It fades sooner on V06.','edge');
group('center','Bridge & far brow','The two brows frame a wider warm bridge.',[46,38,88,63],
 'The pale inner ends sit about twelve columns apart in the portrait and six in V06. The central fur breaks help form the frown.',
 'Taper the inner markings and restore the small warm and pale breaks. Keep the eyes and the warm bridge color.');
trace('B8','Near bridge lock',[548,305,558,334,557,363],null,'A pale downward flick borders the warm bridge. V06 has a smooth transition.','missing');
trace('B9','Far bridge lock',[607,300,607,329,612,358],null,'The second flick is shorter. It borders the far brow.','missing');
trace('B10','Far brow end',[670,340,639,349,623,351],[990,545,935,558,902,565],'V06 extends this end toward the center. Its narrow gap makes the bridge look pinched.','edge');
trace('B11','Far upper notch',[659,318,654,323,649,329],null,'Only a small dark notch is visible above the far brow. Its depth is uncertain.','edge');
trace('B12','Far brow tail',[669,352,680,354,686,360],[994,560,1042,572,1064,590],'The pale sweep runs into the outer temple. V06 has a broader light band.','edge');
trace('B13','Near bridge split',[535,307,547,331,546,349],null,'A finer and shorter point sits just outside the larger near bridge lock.','edge');
trace('B14','Far bridge split',[623,309,617,332,618,350],null,'A narrow second point touches the top of the far brow.','edge');
group('ear','Near ear','The inner ear fan starts too high in V06.',[9,6,48,46],
 'Three main sweeps are visible inside the near ear. The portrait clusters them low near the inner wall. The first V06 tip sits about ten rows higher.',
 'Move the fan down and toward the inner wall. Vary the lengths. Keep the dark cavity open above the fan.');
trace('E1','Upper ear lock',[394,217,366,200,344,191,306.5,186.5],'Fur | Right upper ear sweep','This is the largest vertical error. The reference ends almost horizontally.');
trace('E2','Middle ear lock',[374,232,346,214,311.5,204.5],'Fur | Right middle ear sweep','Shorten the visible reach and lower the middle point.');
trace('E3','Lower ear lock',[341,248,329,237,317,230],'Fur | Right lower ear sweep','The lowest sweep is a small wedge near the base. V06 spans the bowl.');
trace('E4','Bowl corner',[313,272,307,262,298,253],[421,450,408,446,399,445],'A dark-to-pale corner sits below the three locks. Do not count it as a full strand.','edge');
group('rim','Near rim','The small breaks follow the ear contour.',[8,6,46,44],
 'The outline has a tall apex and smaller interruptions on both slopes. Several V06 rim transitions look like square steps.',
 'Keep the apex. Narrow the exposed ledges and vary the spacing. Blend the roots inside the rim.');
trace('R1','Apex',[306,133,273,103,253,77],[448,166,385,117,342,88],'Apex positions are close. A large pinch would overcorrect the change.');
trace('R2','Outer upper rim',[247,142,246,113,241,94],[308,191,308,151,312,119],'The outer break is shorter than the main peak.');
trace('R3','Outer middle rim',[243,166,237,142,234,133],[287,266,283,212,277,195],'The model has a conspicuous step at this point.','edge');
trace('R4','Outer lower rim',[252,242,239,221,229,206],[294,390,282,337,264,308],'This edge should follow the ear wall rather than project like a shelf.');
trace('R5','Base step',null,[323,463,292,441,275,422],'The reference base is obscured. V06 exposes a separate rim step.','covered');
trace('R6','Inner slope',[340,127,306,99,287,86],[573,232,525,199,496,164],'The reference has a fine secondary spike close to the apex. The model break sits lower.','edge');
trace('R7','Crown-side break',[418,186,405,160,384,145],[634,271,593,224,569,205],'A small sweep leads toward the crown. Its base is partly covered.','partial');
group('inner','Inner rim','Small rim tips point into the dark ear.',[10,7,37,43],
 'Inside the near ear, the pale rim breaks into a fine fringe. These small color changes sit apart from the three larger inner locks.',
 'Retain the deep central cavity. Test the tiny breaks in the color map first. Only model the ones that visibly change the rim.');
trace('I1','Upper slope',[290,109,300,120,310,126],null,'A long, thin pale streak returns to the upper slope. The V06 edge is smooth.','edge');
trace('I2','Upper fringe',[269,97,277,108,284,115],null,'This small tooth alternates with a dark cut. It has no distinct V06 endpoint.','edge');
trace('I3','Short fringe',[262,104,266,111,272,117],null,'The second pale tooth turns slightly more downward.','edge');
trace('I4','Wall tip',[259,121,259,137,261,145],null,'This nearly vertical light tip hangs inside the outer rim.','edge');
trace('I5','Middle tip',[250,140,253,157,256,164],null,'A short inward tip interrupts the otherwise dark ear wall.','edge');
trace('I6','Lower tip',[250,174,256,194,260.5,212],null,'The longest lower rim tip narrows above the base. V06 has a continuous border.','edge');
trace('I7','Base taper',[251,218,264,246,279,260],null,'A pale sliver curls inward at the bottom. The reference does not establish its thickness.','edge');
trace('I8','Outer split',[244,211,236,199,232,190],null,'This small split above R4 gives the outer rim a second step.','edge');
group('farEar','Far ear & crown','The portrait hides most of the far ear bowl.',[37,4,96,44],
 'Only the upper rim has a reliable portrait outline. The side views show how the ear fan folds inward and how crown locks overlap.',
 'Use the extra views for construction. Do not mirror exact tip coordinates into hidden areas.');
trace('F1','Far apex',[682,150,704,125,719,110],[959,169,1005,117,1027,88],'V06 projects higher and farther inward. The camera angle affects both offsets.');
trace('F2','Upper rim',[714,151,725,129,733,115],[1036,169,1045,141,1052,119],'The secondary tip sits near the peak in both views.');
trace('F3','Middle rim',[724,175,733,158,739,150],[1052,258,1066,218,1074,194],'The reference shows a short edge. The lower contour is hidden.');
trace('F4','Lower rim',null,[1040,358,1065,329,1081,308],'The lower rim cannot be matched to this portrait.','covered');
trace('F5','Ear base',null,[1017,487,1047,439,1063,421],'This small outward ledge appears on the bare model.','covered');
trace('F6','Upper ear lock',null,'Fur | Left upper ear sweep','Visible in the bare model. The portrait hides its endpoints.','covered');
trace('F7','Middle ear lock',null,'Fur | Left middle ear sweep','The foreshortened tip is visible. Its root turns back into the bowl.','covered');
trace('F8','Lower ear lock',null,'Fur | Left lower ear sweep','The lower lock projects behind its rounded base.','covered');
trace('F9','Crown peak',null,[638,279,666,271,695,261],'The bare model has a low central peak. The front reference shows several short locks.','covered');
group('insideFar','Far rim','Only a few warm edge marks are visible.',[68,8,95,36],
 'The portrait exposes a small triangle of inner ear. The remaining bowl is hidden. Treat these three light and dark transitions as markings.',
 'Check the rim at the full head scale. Keep the shadow large enough to separate the ear wall from the inner locks.');
trace('U1','Upper notch',[703,151,713,140,721,134],null,'A dark taper approaches the pale upper rim.','edge');
trace('U2','Rim tooth',[726,134,722,140,717,146],null,'A narrow pale tooth separates two dark cuts near the apex.','edge');
trace('U3','Wall tooth',[729,148,724,159,720,165],null,'The lower light edge angles toward the cavity. Its lower end is partly hidden.','edge');
group('farMask','Far mask','Three dark ends turn around the far cheek.',[66,49,99,78],
 'The far mask meets the pale contour at a steep angle. The portrait compresses this side. Its fourth lower edge is hard to separate.',
 'Keep the top and middle ends short. Test the contour at both turns before adding or extending a fourth tip.');
trace('D1','Upper mask',[678,398,697,413,717,416],'far Mask sweep Upper','The portrait rolls outward at the top. V06 exposes a steeper dark ledge.','partial');
trace('D2','Middle mask',[693,431,708,444,729,462],'far Mask sweep Middle','The second edge sits inside the pale tip. Keep the two layers separate.','partial');
trace('D3','Lower mask',[702,470,718,489,728,507],'far Mask sweep Lower','The model ridge doubles back in projection. Its silhouette extends beyond its apex.','partial');
trace('D4','Lower return',[712,507,720,519,724,526],null,'A whisker crosses this transition. The image does not establish a fourth separate volume here.','unclear');
group('farPale','Far cheek','Keep the pale tips outside the short dark ends.',[66,48,99,78],
 'The portrait has one short temple point followed by three pale points. The lower two end slightly higher than V06.',
 'Retain the length order. Bring the last two tips up a little in projection and avoid an even staircase.');
trace('Q1','Temple',[696,370,708,393,729,403],'far Temple sweep','The temple is nearly covered by the top mask edge at this turn.','partial');
trace('Q2','Upper cream',[691,390,720,411,746,422],'far Upper cheek','The first pale point is shallow. V06 turns down steeply near the end.');
trace('Q3','Middle cream',[713,433,740,452,764.5,458],'far Middle cheek','The middle tip flattens out before the end in the portrait.');
trace('Q4','Lower cream',[716,476,748,492,772,500],'far Lower cheek','The widest pale point sits above the lower jaw steps. V06 finishes lower.');
group('farJaw','Far jaw','The contour turns inward below the widest point.',[59,65,99,90],
 'Small lower points compress toward the chin. The lowest shapes appear nearly vertical when this cheek turns away.',
 'Check the silhouette from the front before reshaping any lower tips. Keep a dark separation at the neck.');
trace('K1','Upper return',[719,504,729,518,736,528],null,'A tiny pale corner is visible between whiskers. The image does not prove a separate lock.','edge');
trace('K2','Upper jaw',[696,515,716,538,733,549],'far Upper jaw tuft','A short wedge steps inward under the lowest cream point.');
trace('K3','Middle jaw',[682,536,694,558,698,574],'far Middle jaw tuft','This is a rounded end on the portrait. It appears pointed in V06.','partial');
trace('K4','Lower jaw',[650,554,667,570,673,590],'far Lower jaw tuft','The last pale tuft is tucked close to the chin.','partial');
trace('K5','Chin accent',[646,571,634,588,624,600],'Fur | Left under chin break','The visible contour overlaps the chin. Its individual root is uncertain.','unclear');
group('muzzle','Muzzle & mouth','The nose position changes with head turn.',[33,54,97,93],
 'The upper muzzle begins at almost the same cell. V06 has a brighter paired nose highlight and a closed mouth. Whiskers are present on both sides.',
 'Keep the muzzle start and eye openings. Test the existing parted mouth. Reduce the broad nose reflections before changing its width.');
group('whole','100 × 100 grid','Compare the registered faces.',[0,0,100,100],
 'The eye openings are fixed landmarks. The four dark mask points, the compact ear fan and the broken brow matter most.',
 'Trace the local direction of each layer first. Compare surface shading only after the ends and overlaps agree.');
assert.equal(used.size,28);
assert.equal(Object.keys(allGuides).length,28);
const rows=groups.flatMap(g=>g.rows);assert(new Set(rows.map(r=>r.id)).size===rows.length);
const windows=groups.filter(g=>g.id!=='whole').map(g=>({name:g.tab,box:g.view.map((v,i)=>v-(i>=2?1:0))}));
exportCells(windows);
const serial=rows.map(({id,name,r,v,note,kind})=>[id,name,kind,...[r,v].flatMap(s=>s?[...s.tip.map(n=>n.toFixed(1)),s.angle??'',s.source,s.p.map(p=>p.map(n=>n.toFixed(2)).join(',')).join(' | ')]:['','','','','']),note]);
let csv=[['ID','Feature','Evidence','Portrait column','Portrait row','Portrait tip degrees','Portrait method','Portrait path C,R','V06 column','V06 row','V06 tip degrees','V06 method','V06 path C,R','Observation'],...serial];
write(join(dir,'Fur points.csv'),'\uFEFF'+csv.map(r=>r.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n')+'\r\n');
export {groups,rows};

