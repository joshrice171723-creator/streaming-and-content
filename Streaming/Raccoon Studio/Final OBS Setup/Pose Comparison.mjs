import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";

const localCamera="http://127.0.0.1:17849";
const avatarName="V06 seated viewer";
const avatarUrl="http://127.0.0.1:17862/capture";
const sha=value=>createHash("sha256").update(value).digest("base64");

async function connectAvatarPreview(file) {
  const config=JSON.parse(await readFile(file,"utf8"));
  if (!config.server_enabled || !Number.isInteger(config.server_port)) {
    throw Error("Enable OBS WebSocket to see the raccoon preview.");
  }
  const socket=new WebSocket("ws://127.0.0.1:"+config.server_port);
  const pending=new Map();
  let sequence=0;
  const connected=new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error("OBS preview connection timed out.")),1300);
    const settle=error=>{
      clearTimeout(timer);
      if (error) reject(error);
      else resolve();
    };
    socket.addEventListener("error",()=>settle(Error("Open your private OBS scene to see the raccoon.")),{once:true});
    socket.addEventListener("message",event=>{
      const {op,d}=JSON.parse(event.data);
      if(op===0){
        const identify={rpcVersion:1,eventSubscriptions:0};
        if(d.authentication) identify.authentication=sha(sha(config.server_password+d.authentication.salt)+d.authentication.challenge);
        socket.send(JSON.stringify({op:1,d:identify}));
      } else if(op===2) {
        settle();
      } else if(op===7) {
        const request=pending.get(d.requestId);
        if(!request) return;
        clearTimeout(request.timer);
        pending.delete(d.requestId);
        if(d.requestStatus.result) request.resolve(d.responseData??{});
        else request.reject(Error("OBS could not provide the raccoon preview."));
      }
    });
    socket.addEventListener("close",()=>{
      const error=Error("The OBS preview disconnected.");
      settle(error);
      for (const request of pending.values()) {
        clearTimeout(request.timer);
        request.reject(error);
      }
      pending.clear();
    },{once:true});
  });

  function get(requestType,requestData={}){
    if(socket.readyState!==WebSocket.OPEN) return Promise.reject(Error("Open your private OBS scene to see the raccoon."));
    return new Promise((resolve,reject)=>{
      const requestId=String(++sequence);
      const timer=setTimeout(()=>{
        pending.delete(requestId);
        reject(Error("OBS preview did not return a frame."));
      },1100);
      pending.set(requestId,{resolve,reject,timer});
      socket.send(JSON.stringify({op:6,d:{requestType,requestData,requestId}}));
    });
  }

  try {
    await connected;
    const [collection,input]=await Promise.all([get("GetSceneCollectionList"),get("GetInputSettings",{inputName:avatarName})]);
    const source=input.inputSettings?.url?.split("?")[0];
    if(!/^Raccoon Studio - V06 .*Private/.test(collection.currentSceneCollectionName) ||
        input.inputKind!=="browser_source" || source!==avatarUrl || input.inputSettings?.is_local_file) {
      throw Error("Open the Raccoon Studio private OBS scene to see the raccoon.");
    }
  } catch(error) {
    socket.close();
    throw error;
  }

  return {
    async frame(){
      const response=await get("GetSourceScreenshot",
        {sourceName:avatarName,imageFormat:"png",imageWidth:768,imageHeight:432});
      return response.imageData?.startsWith("data:image/png;base64,") ? response.imageData : null;
    },
    close(){socket.close();},
  };
}

async function openAvatarPreview() {
  const configPath="obs-studio/plugin_config/obs-websocket/config.json";
  const configs=[join(process.env.APPDATA,configPath),join(import.meta.dirname,"Private OBS","config",configPath)];
  for(const file of configs){
    try { return await connectAvatarPreview(file); } catch {}
  }
  throw Error("Open a local Raccoon Studio private scene with OBS WebSocket enabled to see the raccoon.");
}

export function makePoseComparison({cameraOrigin=localCamera,openAvatar=openAvatarPreview}={}) {
  let session=null, revision=0, expiry=null;
  const view=()=>({active:!!session});
  async function camera(path,body,headers={}){
    const init=body===undefined ? {headers} : {
      method:"POST",headers:{origin:cameraOrigin,"content-type":"application/json"},body:JSON.stringify(body),
    };
    return fetch(cameraOrigin+path,{...init,cache:"no-store",signal:AbortSignal.timeout(550)});
  }
  async function stop(){
    revision++;
    clearTimeout(expiry);
    const old=session;
    session=null;
    if(old) {
      old.avatar.close();
      await camera("/camera/preview/stop",{token:old.token}).catch(()=>null);
    }
  }
  function renew(){
    clearTimeout(expiry);
    expiry=setTimeout(()=>void stop(),2300);
    expiry.unref();
  }
  async function start(){
    if (session) return view();
    const started=++revision;
    let avatar;
    let token;
    try {
      avatar=await openAvatar();
      const result=await camera("/camera/preview/start",{});
      if (!result.ok) throw Error("Start the webcam before starting preview.");
      ({token}=await result.json());
      if (started!==revision) throw Error("The preview stopped.");
      session={token,avatar};
      renew();
      return view();
    } catch(error) {
      avatar?.close();
      if(token) await camera("/camera/preview/stop",{token}).catch(()=>null);
      throw error;
    }
  }
  async function frame(){
    const current=session;
    if(!current) return {active:false,camera:null,avatar:null};
    renew();
    const [cameraImage,avatarImage]=await Promise.allSettled([
      (async()=>{
        const result=await camera("/camera/preview.jpg",undefined,{"x-raccoon-preview-session":current.token});
        if(result.status===403) throw Error("The webcam preview stopped.");
        if(result.status!==200 || result.headers.get("content-type")!=="image/jpeg") return null;
        return "data:image/jpeg;base64,"+Buffer.from(await result.arrayBuffer()).toString("base64");
      })(),
      current.avatar.frame(),
    ]);
    if(session!==current) return {active:false,camera:null,avatar:null};
    if(cameraImage.status==="rejected" || avatarImage.status==="rejected") {
      await stop();
      throw Error("The preview disconnected. Start preview to reconnect.");
    }
    return {active:true,camera:cameraImage.value,avatar:avatarImage.value};
  }
  return {view,start,stop,frame};
}
