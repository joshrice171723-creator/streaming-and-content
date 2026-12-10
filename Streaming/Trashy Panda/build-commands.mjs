import {readFile,writeFile} from 'node:fs/promises';
import {randomUUID} from 'node:crypto';
import {gzipSync,gunzipSync} from 'node:zlib';
import {commandFor} from './reactions.mjs';
const config=JSON.parse(await readFile(new URL('./brand.json',import.meta.url),'utf8'));
const group='Trashy Panda';
const id=()=>randomUUID();
const actions=[];
const commands=[];
function add(name,body,trigger){
  const code='using System;\r\npublic class CPHInline\r\n{\r\n  public bool Execute()\r\n  {\r\n'+body+'\r\n  }\r\n}\r\n';
  const step={id:id(),type:99999,name,description:'',references:[],byteCode:Buffer.from(code).toString('base64'),precompile:true,delayStart:false,saveResultToVariable:false,saveToVariable:'',weight:0,parentId:null,enabled:true,index:0};
  const triggers=trigger?[{...trigger,id:id(),enabled:true,exclusions:[]}]:[];
  actions.push({id:id(),queue:null,enabled:true,excludeFromHistory:false,excludeFromPending:false,name,group,alwaysRun:false,randomAction:false,concurrent:false,triggers,subActions:[step],collapsedGroups:[]});
}
for(const command of ['!links','!tip']){
  const commandId=id();
  const links=commandFor(command,config);
  // YouTube's chat message size is smaller than the combined list.
  const youtubeParts=command==='!links'
    ?[links.split(' | ').slice(0,2).join(' | '),links.split(' | ').slice(2).join(' | ')]
    :[links];
  commands.push({id:commandId,name:command,enabled:true,include:true,mode:0,command,regexExplicitCapture:false,location:0,ignoreBotAccount:true,ignoreInternal:true,sources:2098177,persistCounter:false,persistUserCounter:false,caseSensitive:false,globalCooldown:12,userCooldown:24,group,grantType:0,permittedUsers:[],permittedGroups:[]});
  add('Trashy Panda '+command,`    if (CPH.TryGetArg("trashyPandaDryRun", out bool dryRun) && dryRun)
    {
      CPH.LogInfo("Trashy Panda command rehearsal ready.");
      return true;
    }
    if (!CPH.TryGetArg("commandSource", out string source)) return false;
    if (!CPH.TryGetArg("commandType", out string kind) || kind != "message") return false;
    const string reply = ${JSON.stringify(links)};
    switch (source.ToLowerInvariant())
    {
      case "twitch": ${command==="!tip"?"CPH.SendMessage(reply, false, true);":"CPH.SendMessage(\"Find Trashy Panda here on Twitch: https://www.twitch.tv/joshriceplays171723\", false, true);"} break;
      case "youtube":
${youtubeParts.map(part=>'        CPH.SendYouTubeMessageToLatestMonitored('+JSON.stringify(part)+', false, true);').join('\n')}
        break;
      case "kick": CPH.SendKickMessage(reply, false, true); break;
      default: return false;
    }
    return true;`,{type:401,commandId});
}
const meta={name:'Trashy Panda chat commands',author:'Trashy Panda',version:'1.0.0',description:'Reply to !links and !tip on the platform that received the command.',autoRunAction:null,minimumVersion:null};
const data={actions,commands,queues:[],websocketServers:[],websocketClients:[],timers:[]};
const bundle=Buffer.concat([Buffer.from('SBAE'),gzipSync(JSON.stringify({meta,data,version:23,exportedFrom:'1.0.7',minimumVersion:'1.0.0-alpha.1'}))]);
JSON.parse(gunzipSync(bundle.subarray(4)));
await writeFile(new URL('./Trashy Panda - Streamer.bot.sb',import.meta.url),bundle.toString('base64'));
console.log(actions.map(a=>a.name).join(', '));
