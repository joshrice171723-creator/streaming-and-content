import {execFile,spawn} from "node:child_process";
import {join,resolve} from "node:path";
import {setTimeout as delay} from "node:timers/promises";
import {promisify} from "node:util";
import {pathToFileURL} from "node:url";

const exec=promisify(execFile);
const trackerOrigin="http://127.0.0.1:17849";
const fitOrigin="http://127.0.0.1:17872";
const avatarOrigin="http://127.0.0.1:17862";
const trackerHash="cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279";
const fitActions=new Set([
  "/preview","/take/start","/take/neutral/stop","/take/active/start","/take/stop","/take/cancel",
  "/fit/save","/fit/discard","/fit/tune","/fit/undo","/motion","/compare/start","/compare/stop",
]);
const referenceNames={
  Shock:"Individual References/02 Shock - Front.png",
  Glare:"Individual References/03 Angry Glare - Front.png",
  Smirk:"Individual References/04 Skeptical Smirk - Front.png",
  Tongue:"V06 Seated - Tongue Out Reference.png",
};

async function local(origin,path,{body,headers,timeout=1500}={}){
  const options={cache:"no-store",signal:AbortSignal.timeout(timeout),headers:headers??{}};
  if(body!==undefined) {
    options.method="POST";
    options.headers={...options.headers,origin,"content-type":"application/json"};
    options.body=JSON.stringify(body);
  }
  const reply=await fetch(origin+path,options);
  const value=await reply.json();
  if(!reply.ok) throw Error(value.error??"The local service did not accept the request.");
  return value;
}

const read=(origin,path)=>local(origin,path).catch(()=>null);

async function ready(origin,path,label,accept=Boolean) {
  for(let i=0;i<28;i++){
    const state=await read(origin,path);
    if(accept(state)) return state;
    await delay(250);
  }
  throw Error(label+" did not start.");
}

export async function openFaceTracking({studioDir,runtimeDir,nodeCommand="node.exe"}) {
  const owner={open:true};
  const modelRoot=resolve(studioDir,"../../../Studio Assets/Raccoon Avatar/Tencent HY 3D/Stylized Modular - Active");
  const refRoot=join(modelRoot,"05 - Review Previews/V06 Seated - Expression Concepts");
  const refs=Object.fromEntries(Object.entries(referenceNames).map(([pose,file])=>[pose,pathToFileURL(join(refRoot,file)).href]));
  const delivery=join(studioDir,"Review/V06 - Seated Arm Repair/Delivery");
  const python=join(process.env.LOCALAPPDATA,"WoW Broadcast/Tracking/.venv/Scripts/python.exe");
  const devicesScript=join(runtimeDir,"camera-device.py");
  const ownedChildren=[];
  let cameras={cameras:[],selected:null},closed=false,service,pending=Promise.resolve();

  function startLocal(folder,script,...args){
    const process=spawn(nodeCommand,[join(folder,script),...args,"--studio-parent"],
      {cwd:folder,windowsHide:true,stdio:["pipe","ignore","ignore"]});
    process.on("error",()=>{});
    process.stdin.on("error",()=>{});
    ownedChildren.push(process);
  }
  async function stopChildren(){
    await Promise.all(ownedChildren.map(async child=>{
      if(!child.pid || child.exitCode!==null || child.signalCode!==null) return;
      const exited=new Promise(resolve=>child.once("exit",resolve));
      child.stdin.end();
      await Promise.race([exited,delay(1700,undefined,{ref:false})]);
      if(child.exitCode===null && child.signalCode===null) child.kill();
    }));
  }
  async function cameraList(...args){
    const {stdout}=await exec(python,[devicesScript,...args],{windowsHide:true,timeout:6000,maxBuffer:64000});
    const value=JSON.parse(stdout);
    if(!Array.isArray(value.cameras)) throw Error("Could not read the connected webcams.");
    cameras={cameras:value.cameras,selected:value.selected};
    return cameras;
  }
  const tracker=(path,body={})=>local(trackerOrigin,path,{body,timeout:2600});
  const fit=(path,body={})=>local(fitOrigin,path,{body,timeout:4500});

  try {
    if(await read(fitOrigin,"/state")) {
      throw Error("Close the separate Raccoon Studio Face Tracking window before opening Raccoon Studio.");
    }
    if(!await read(trackerOrigin,"/status")) startLocal(runtimeDir,"serve.mjs","--stylized-v4");
    const status=await ready(trackerOrigin,"/status","The private webcam tracker");
    if(status.avatarHash!==trackerHash || !status.faceTrackingWindowRequired || !status.cameraPreviewAvailable) {
      throw Error("The private webcam tracker needs the Raccoon Studio preview update.");
    }
    if(status.state!=="off" && status.state!=="error") {
      throw Error("Stop the existing webcam session before opening Raccoon Studio.");
    }
    if(!await read(avatarOrigin,"/health")) startLocal(delivery,"Serve Private Studio.mjs");
    await ready(avatarOrigin,"/health","The private raccoon viewer",value=>value?.studio==="V06 Seated Arms");
    const {createPoseFitService}=await import(pathToFileURL(join(studioDir,"Face Tracking Service.mjs")));
    service=createPoseFitService({windowOwner:owner,explicitSave:true});
    await new Promise((resolve,reject)=>{
      service.once("error",reject);
      service.listen(17872,"127.0.0.1",resolve);
    });
    void cameraList("--list").catch(()=>{});
  } catch(error) {
    owner.open=false;
    service?.close();
    await stopChildren();
    throw error;
  }

  async function control(name,body){
    if(closed) throw Error("Raccoon Studio is closing.");
    if(name==="/preview" && body?.pose===null) {
      const state=await read(trackerOrigin,"/status");
      if(state?.expression && state.expression!=="auto") await tracker("/expression",{expression:"auto"});
    }
    if(fitActions.has(name)) return fit(name,body??{});
    if(name==="refresh-cameras") return cameraList("--list");
    if(name==="start-webcam") {
      const id=body?.id ?? cameras.selected?.id;
      if(!cameras.cameras.some(device=>device.id===id)) throw Error("Select a connected webcam.");
      const state=await read(trackerOrigin,"/status");
      if (!["off","error"].includes(state?.state)) throw Error("Stop the webcam before changing devices.");
      await cameraList("--select",id);
      if(closed) throw Error("Raccoon Studio is closing.");
      if(cameras.selected?.id!==id) throw Error("The selected webcam is unavailable.");
      return tracker("/camera/start");
    }
    if(name==="stop-webcam") {
      await fit("/compare/stop").catch(()=>null);
      return tracker("/camera/stop");
    }
    if(name==="recenter") return tracker("/camera/calibrate");
    throw Error("This tracking control is unavailable.");
  }

  return {
    async read(){
      const [tracker,fit]=await Promise.all([read(trackerOrigin,"/status"),read(fitOrigin,"/state")]);
      return {tracker,fit,cameras,refs};
    },
    action(name,body){
      const operation=pending.then(()=>control(name,body));
      pending=operation.catch(()=>{});
      return operation;
    },
    comparisonFrame(){
      return local(fitOrigin,"/compare/frame",{headers:{"x-raccoon-preview":"comparison"},timeout:2000});
    },
    async close(){
      if(closed) return;
      closed=true;
      owner.open=false;
      await Promise.allSettled([fit("/compare/stop"),tracker("/camera/stop")]);
      for(let i=0;i<12;i++){
        if((await read(trackerOrigin,"/status"))?.state==="off") break;
        await delay(120);
      }
      const stopping=new Promise(resolve=>service.close(resolve));
      service.closeAllConnections();
      await stopping;
      await stopChildren();
    },
  };
}
