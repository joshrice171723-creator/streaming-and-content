import {createServer} from "node:http";
import {existsSync,mkdirSync,readFileSync,renameSync,writeFileSync} from "node:fs";
import {basename,dirname,join,resolve} from "node:path";
import {cueLimit,currentCues,fitPose,fitSampleReady,scorePose} from "./Pose Fit Model.mjs";
import {makePoseComparison} from "./Pose Comparison.mjs";

const poses=["Shock","Glare","Smirk","Tongue"];
const captureRequirements={neutral:8,pose:8};
const starts={jaw:[.018,.91],smile:[.075,.70],gazeX:[.075,1],gazeY:[.075,1],
  browL:[.075,.60],browR:[.075,.60],turn:[0,1],tilt:[0,1],sway:[0,1]};
const motionNames=Object.keys(starts);
const defaults=Object.fromEntries(motionNames.map(name=>[name,1]));
const defaultRanges=Object.fromEntries(Object.entries(starts).map(([name,[start,full]])=>[name,{start,full,speed:1}]));
const amount=value=>Number.isFinite(value) && value>=0 && value<=2;
const isRange=row=>row && Number.isFinite(row.start) && Number.isFinite(row.full) && Number.isFinite(row.speed)
  && row.start>=0 && row.full<=1 && row.full-row.start>=.009999 && row.speed>=.25 && row.speed<=2.5;
const cameraId="cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279";
const cameraStatusUrl="http://127.0.0.1:17849/status";
const channels=[
  "ParamMouthOpenY","ParamMouthSmileL","ParamMouthSmileR","ParamBrowLY","ParamBrowRY",
  "ParamBrowLAngle","ParamBrowRAngle","ParamAngleX","ParamAngleY","ParamAngleZ",
  "ParamEyeBallX","ParamEyeBallY","ParamBodyAngleX","ParamBodyAngleY","ParamBodyAngleZ",
  "ParamShoulderLeft","ParamShoulderRight",
];
const studio=resolve(import.meta.dirname,"../../..");
const defaultProfile=join(studio,"Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active",
  "03 - Character and Rig/V06 Seated - Expression Rig/Face Tracking Profile.json");

export function createPoseFitService({
  port=17872, cameraUrl=cameraStatusUrl,
  tongueUrl="http://127.0.0.1:17871/tongue", profilePath=defaultProfile,
  windowOwner=null, explicitSave=false,
}={}){
  const origin="http://127.0.0.1:"+port;
  const viewerOrigin="http://127.0.0.1:17862";
  const comparison=makePoseComparison({cameraOrigin:new URL(cameraUrl).origin});
  let profile={}, previous={}, motion={...defaults}, motionRanges={...defaultRanges}, result=null, preview=null, previewStrength=1, recording=null, previewRevision=0;
  let pendingFit=null;
  let camera={state:"offline",face:false,calibrated:false,tongueAvailable:false};
  let latest=null, lastFrame=null, lastPoll=0, busy=false;
  if (existsSync(profilePath)) {
    const saved=JSON.parse(readFileSync(profilePath,"utf8").replace(/^\uFEFF/,""));
    if (saved.version!==1 || !saved.poses || Array.isArray(saved.poses)) throw Error("Unrecognized pose fit format.");
    profile=Object.fromEntries(poses.filter(name=>saved.poses[name]).map(name=>[name,saved.poses[name]]));
    previous=Object.fromEntries(poses.filter(name=>Object.hasOwn(saved.previous??{},name))
      .map(name=>[name,saved.previous[name]]));
    for (const name of motionNames) {
      if (amount(saved.motion?.[name])) motion[name]=saved.motion[name];
      if (isRange(saved.motionRanges?.[name])) motionRanges[name]=saved.motionRanges[name];
    }
  }

  function save(next,undo=previous,gains=motion,ranges=motionRanges) {
    mkdirSync(dirname(profilePath),{recursive:true});
    const temporary=join(dirname(profilePath),"."+basename(profilePath)+".tmp");
    writeFileSync(temporary,JSON.stringify({version:1,poses:next,previous:undo,motion:gains,motionRanges:ranges},null,2)+"\n","utf8");
    renameSync(temporary,profilePath);
  }

  const publicFit=(pose,fit)=>({samples:fit.samples,fittedAt:fit.fittedAt,
    cues:fit.cues.map(cue=>({...cue,max:cueLimit(pose,fit,cue.id)}))});
  const publicProfile=()=>Object.fromEntries(Object.entries(profile).map(([pose,fit])=>[pose,publicFit(pose,fit)]));
  const activeFit=pose=>pendingFit?.pose===pose ? pendingFit.fit : profile[pose];
  const fresh=()=>latest && Date.now()-latest.at<400 ? latest.sample : null;
  const centered=sample=>sample && Math.abs(sample.ParamAngleX??0)<=27;
  const liveInput=()=>{
    const raw=fresh();
    if(!raw) return {};
    const n=name=>Number.isFinite(raw[name]) ? raw[name] : 0;
    const signedMax=(...values)=>values.reduce((best,next)=>Math.abs(best)>=Math.abs(next)?best:next,0);
    return {
      jaw:n("ParamMouthOpenY"),smile:(n("ParamMouthSmileL")+n("ParamMouthSmileR"))*.5,
      gazeX:n("ParamEyeBallX"),gazeY:n("ParamEyeBallY"),
      browL:signedMax(n("ParamBrowLY"),n("ParamBrowLAngle")),browR:signedMax(n("ParamBrowRY"),n("ParamBrowRAngle")),
      turn:n("ParamAngleX")/80,tilt:signedMax(n("ParamAngleY")/21,n("ParamAngleZ")/20),
      sway:signedMax(n("ParamBodyAngleX")/8,n("ParamBodyAngleY")/7,
        (n("ParamBodyAngleZ")+1.7*(n("ParamShoulderRight")-n("ParamShoulderLeft")))/7),
    };
  };
  const canCapture=(pose,sample=fresh())=>centered(sample) && fitSampleReady(pose,sample);
  const captureControls=()=>{
    const sample=fresh();
    const phase=recording?.phase;
    const ready=!!centered(sample);
    return {
      startNeutral:ready && !pendingFit && (!recording || (phase==="awaitPose" && canCapture(recording.pose,sample))),
      stopNeutral:phase==="neutral",
      startPose:phase==="awaitPose" && !!canCapture(recording.pose,sample),
      stopPose:phase==="pose",
      cancel:!!recording,
    };
  };
  const snapshot=()=>({
    comparison:comparison.view(),camera:{...camera,fitReady:!!centered(fresh())},preview,previewStrength,result,profile:publicProfile(),
    motion,motionRanges,motionInput:liveInput(),captureControls:captureControls(),captureRequirements,
    pendingFit:pendingFit && {pose:pendingFit.pose,status:"draft",...publicFit(pendingFit.pose,pendingFit.fit)},
    canUndo:Object.fromEntries(poses.map(name=>[name,Object.hasOwn(previous,name)])),
    currentCues:Object.fromEntries(poses.map(name=>[name,currentCues(name,activeFit(name),fresh())])),
    recording:recording && {pose:recording.pose,count:recording.held.length,
      neutralCount:recording.neutral.length,phase:recording.phase},
  });

  async function read(url) {
    try {
      const response=await fetch(url,{cache:"no-store",signal:AbortSignal.timeout(300)});
      return response.ok ? await response.json() : null;
    } catch {
      return null;
    }
  }

  async function track() {
    if (busy || (!recording && Date.now()-lastPoll>5000)) return;
    busy=true;
    try {
      const observedTake=recording;
      const [packet,tongue]=await Promise.all([read(cameraUrl),read(tongueUrl)]);
      const expected=packet?.avatarHash===cameraId;
      const tongueAvailable=tongue && Number.isFinite(tongue.confidence) && Number.isFinite(tongue.amount);
      const tracked=expected && packet.state==="ready" && packet.face && packet.calibrated &&
        !packet.frames?.stalled && Number.isFinite(packet.faceSequence) && Number.isFinite(packet.pose?.ParamAngleX);
      camera={
        state:expected ? packet.state : "offline",
        face:!!(expected && packet.face),calibrated:!!(expected && packet.calibrated),
        tongueAvailable:!!tongueAvailable,forwardTarget:expected ? packet.forwardTarget : null,
      };
      if (!tracked) {
        latest=null;
        lastFrame=null;
        return;
      }
      if (packet.faceSequence===lastFrame) return;
      const sample=Object.fromEntries(channels.filter(name=>Number.isFinite(packet.pose[name]))
        .map(name=>[name,packet.pose[name]]));
      if(tongueAvailable) {
        sample.tongueConfidence=tongue.confidence;
        sample.tongueAmount=tongue.amount;
      }
      lastFrame=packet.faceSequence;
      latest={sample,at:Date.now()};
      // Each mark replaces the take object. In-flight reads stay with their original phase.
      if (!recording || recording!==observedTake || !canCapture(recording.pose,sample)) return;
      const samples=recording.phase==="neutral" ? recording.neutral : recording.phase==="pose" ? recording.held : null;
      if (samples && samples.length<420) samples.push(sample);
    } finally {
      busy=false;
    }
  }

  function requireReady(pose) {
    const sample=fresh();
    if (!centered(sample)) throw Error("Face the webcam until it says Ready.");
    if (pose==="Tongue" && !camera.tongueAvailable) throw Error("Start the webcam to enable tongue tracking.");
    if (!canCapture(pose,sample)) throw Error("Wait for the pose cues, then start capture.");
  }

  function requireNoDraft() {
    if (pendingFit) throw Error("Save or discard the draft fit before making changes.");
  }

  function begin(pose) {
    requireNoDraft();
    if (!poses.includes(pose)) throw Error("Choose a pose first.");
    if (recording && (recording.phase!=="awaitPose" || recording.pose!==pose))
      throw Error("Stop this capture or cancel the take first.");
    requireReady(pose);
    preview=null;
    previewRevision++;
    result=null;
    recording={pose,phase:"neutral",neutral:[],held:[]};
  }

  function finishNeutral() {
    if (recording?.phase!=="neutral") throw Error("Start neutral capture first.");
    const {pose,neutral}=recording;
    if (neutral.length<captureRequirements.neutral) {
      recording=null;
      result={ok:false,pose,message:"Start neutral capture again. Keep a relaxed, centered face for at least 8 samples."};
      return;
    }
    recording={pose,phase:"awaitPose",neutral:Object.freeze(neutral.slice()),held:[]};
  }

  function beginPose() {
    if (recording?.phase!=="awaitPose") throw Error("Stop neutral capture before starting the active pose.");
    requireReady(recording.pose);
    result=null;
    recording={...recording,phase:"pose",held:[]};
  }

  function finish() {
    if (recording?.phase!=="pose") throw Error("Start active pose capture first.");
    const take=recording;
    recording=null;
    try {
      if (take.held.length<captureRequirements.pose) {
        throw Error("Start active pose again. Hold it for at least 8 samples, then stop.");
      }
      const fit=fitPose(take.pose,take.neutral,take.held);
      if (!explicitSave) {
        setFit(take.pose,fit);
        result={ok:true,pose:take.pose,message:fit.summary || ("Fit saved from "+fit.samples+" pose samples."),
          cues:fit.cues,samples:fit.samples};
        return;
      }
      pendingFit={pose:take.pose,fit};
      const summary=fit.summary || "Fit ready from "+fit.samples+" pose samples.";
      result={ok:true,pose:take.pose,status:"draft",message:summary+" Select Save fit to keep it.",
        cues:fit.cues,samples:fit.samples};
    } catch(error) {
      recording={...take,phase:"awaitPose",held:[]};
      result={ok:false,pose:take.pose,message:error.message,samples:take.held.length};
    }
  }

  function setFit(pose,fit) {
    const next={...profile,[pose]:fit};
    const undo={...previous,[pose]:profile[pose]??null};
    save(next,undo);
    profile=next;
    previous=undo;
  }

  function resolveDraft(pose,keep) {
    if (!pendingFit) throw Error("Capture a fit first.");
    if (pendingFit.pose!==pose) throw Error("Choose "+pendingFit.pose+" to save or discard its draft.");
    const {fit}=pendingFit;
    if (keep) {
      setFit(pose,fit);
      result={ok:true,pose,status:"saved",message:"Fit saved.",cues:fit.cues,samples:fit.samples};
    } else {
      result={ok:true,pose,status:"discarded",message:"Fit discarded."};
    }
    pendingFit=null;
  }

  function editFit(pose, cues) {
    const fit=Object.hasOwn(profile,pose) ? profile[pose] : null;
    if (!fit || !Array.isArray(cues) || cues.length!==fit.cues.length) throw Error("Capture a fit first.");
    const merged=fit.cues.map(cue=>{
      const input=cues.find(row=>row?.id===cue.id);
      if (!Number.isFinite(input?.start) || !Number.isFinite(input?.full) ||
          input.start<Math.max(0,cue.restHigh) || input.full>cueLimit(pose,fit,cue.id)+.000001 || input.full-input.start<.009999)
        throw Error(cue.label+" needs a trigger above the neutral floor and a full value within the reachable range.");
      return {...cue,start:input.start,full:input.full};
    });
    setFit(pose,{...fit,cues:merged,adjustedAt:new Date().toISOString()});
    result={ok:true,pose,message:"Thresholds applied to the raccoon.",cues:merged};
  }

  function undoFit(pose) {
    if (!poses.includes(pose) || !Object.hasOwn(previous,pose)) throw Error("There is no previous fit for this pose.");
    const restored=previous[pose];
    const next={...profile};
    const undo={...previous};
    delete undo[pose];
    if (restored) next[pose]=restored;
    else delete next[pose];
    save(next,undo);
    profile=next;
    previous=undo;
    result={ok:true,pose,message:restored ? "Previous fit restored." : "Original tracking restored."};
  }

  const server=createServer(async(req,res)=>{
    function send(code,data){res.writeHead(code,{"Content-Type":"application/json","Cache-Control":"no-store"});
      res.end(JSON.stringify(data));}
    if (req.headers.host!=="127.0.0.1:"+port) return send(403,{error:"Use Raccoon Studio Face Tracking."});
    const caller=req.headers.origin;
    if(caller===viewerOrigin && req.method==="GET") res.setHeader("Access-Control-Allow-Origin",viewerOrigin);
    else if(caller && caller!==origin) return send(403,{error:"Use Raccoon Studio Face Tracking."});
    if (req.method==="GET" && req.url==="/window-ready") {
      const open=windowOwner?.open===true;
      return send(open ? 200 : 503,{open});
    }
    lastPoll=Date.now();
    if (req.method==="GET" && req.url==="/state") return send(200,snapshot());
    if (req.method==="GET" && req.url==="/compare/frame") {
      if (caller===viewerOrigin || req.headers["x-raccoon-preview"]!=="comparison") return send(403,{error:"Use Raccoon Studio Face Tracking."});
      try { return send(200,await comparison.frame()); }
      catch(error) { return send(409,{error:error.message}); }
    }
    if (req.method==="GET" && req.url==="/viewer-state") {
      const sample=fresh();
      const weights=Object.fromEntries(poses.filter(pose=>activeFit(pose))
        .map(pose=>[pose,sample ? scorePose(pose,activeFit(pose),sample) : 0]));
      return send(200,{preview,previewRevision,previewStrength,weights,motion,motionRanges});
    }
    if (req.method!=="POST" || caller!==origin || !req.headers["content-type"]?.startsWith("application/json"))
      return send(404,{error:"This control is unavailable."});
    try {
      const chunks=[];
      let size=0;
      for await(const chunk of req) {
        size+=chunk.length;
        if(size>2048) return send(413,{error:"This request is too large."});
        chunks.push(chunk);
      }
      const input=JSON.parse(Buffer.concat(chunks).toString("utf8"));
      if(req.url==="/compare/start") await comparison.start();
      else if(req.url==="/compare/stop") await comparison.stop();
      else if(req.url==="/take/start") begin(input.pose);
      else if(req.url==="/take/neutral/stop") finishNeutral();
      else if(req.url==="/take/active/start") beginPose();
      else if(req.url==="/take/stop") finish();
      else if(req.url==="/take/cancel") {
        requireNoDraft();
        recording=null;
        result=null;
      }
      else if(req.url==="/preview") {
        if(recording) throw Error("Stop the take before previewing a pose.");
        if(input.pose!==null && !poses.includes(input.pose)) throw Error("Choose a pose first.");
        const strength=input.strength??1;
        if (!Number.isFinite(strength) || strength<0 || strength>1) throw Error("Preview strength must be between 0 and 100 percent.");
        preview=input.pose;
        previewStrength=strength;
        previewRevision++;
      } else if(req.url==="/fit/save" || req.url==="/fit/discard") {
        resolveDraft(input.pose,req.url==="/fit/save");
      } else if(req.url==="/fit/tune" || req.url==="/fit/undo") {
        requireNoDraft();
        if(recording) throw Error("Stop the take before changing the fit.");
        if(req.url==="/fit/tune") editFit(input.pose,input.cues);
        else undoFit(input.pose);
      } else if(req.url==="/motion") {
        if(input.reset===true) {
          save(profile,previous,defaults,defaultRanges);
          motion={...defaults};
          motionRanges={...defaultRanges};
        } else {
          const {ranges={},...gains}=input;
          if(!ranges || Array.isArray(ranges) || typeof ranges!=="object") throw Error("Enter valid motion ranges.");
          const names=Object.keys(gains), rangeNames=Object.keys(ranges);
          if(!names.length && !rangeNames.length) throw Error("Set a motion value.");
          if(names.some(name=>!motionNames.includes(name) || !amount(gains[name])))
            throw Error("Use strengths between 0 and 200 percent.");
          if(rangeNames.some(name=>!motionNames.includes(name) || !isRange(ranges[name])))
            throw Error("Use start and full between 0 and 100 percent, and speed from 25 to 250 percent.");
          const next={...motion,...gains}, nextRanges={...motionRanges,...ranges};
          save(profile,previous,next,nextRanges);
          motion=next;
          motionRanges=nextRanges;
        }
      } else return send(404,{error:"This control is unavailable."});
      return send(200,snapshot());
    } catch(error) {
      return send(400,{error:error.message});
    }
  });
  const ticker=setInterval(track,70);
  server.once("close",()=>{
    clearInterval(ticker);
    void comparison.stop();
  });
  return server;
}

export function stopTrackingWhenWindowCloses(server,windowOwner,cameraUrl=cameraStatusUrl,input=process.stdin) {
  const origin=new URL(cameraUrl).origin;
  input.once("end",async()=>{
    windowOwner.open=false;
    try {
      const response=await fetch(origin+"/camera/stop",{
        method:"POST",headers:{origin,"content-type":"application/json"},body:"{}",
        signal:AbortSignal.timeout(1200),
      });
      if(!response.ok) throw Error("The webcam did not confirm stop.");
      await response.json();
    } catch(error) {
      console.error(error.message);
      process.exitCode=1;
    } finally {
      server.close();
      server.closeAllConnections();
    }
  });
  input.resume();
}

if(import.meta.main) {
  if(!process.argv.includes("--window-owned")) throw Error("Open Raccoon Studio Face Tracking to use the service.");
  const windowOwner={open:true};
  const server=createPoseFitService({windowOwner}).listen(17872,"127.0.0.1");
  stopTrackingWhenWindowCloses(server,windowOwner);
}



