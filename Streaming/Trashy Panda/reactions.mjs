// The model can select an approved line by index. It cannot write on-air speech.
export const lines = Object.freeze({
  chat:["Chat saw that. The replay can sit this one out.","Trash Panda, the plan has excellent potential in an alternate timeline.","I admire the confidence. The aim is still under review."],
  follow:["Another witness. Trash Panda, try to make the next move look intentional.","Welcome in. Trash Panda is about to demonstrate an advanced technique called improvising."],
  sub:["Thanks for supporting the stream. Trash Panda, the budget now covers one more terrible idea.","A subscriber! The quality of the decisions remains wildly unpredictable."],
  tip:["Thanks for supporting the stream. Trash Panda, we can finally afford a backup plan.","That was generous. Trash Panda's strategy is still available free of charge."],
  raid:["A raid approaches. Trash Panda, quick, pretend we rehearsed this.","Welcome in. The plan is sound. The panda is improvising."]
});
const groups=new Map([
  ['chatmessage','chat'],['message','chat'],['follow','follow'],['newsubscriber','follow'],['sub','sub'],['resub','sub'],
  ['subscription','sub'],['resubscription','sub'],['giftsubscription','sub'],['massgiftsubscription','sub'],['giftsub','sub'],['giftbomb','sub'],['newsponsor','sub'],['membershipgift','sub'],
  ['membershipmilestone','sub'],['donation','tip'],['tip','tip'],['superchat','tip'],['supersticker','tip'],
  ['cheer','tip'],['kicksgifted','tip'],['jewelsgifted','tip'],['kicks','tip'],['raid','raid'],['incomingraid','raid']
]);
const tag=v=>String(v??'').toLowerCase().replace(/[^a-z]/g,'');
const channel=v=>({twitch:'Twitch',youtube:'YouTube',kick:'Kick',tiktok:'TikTok',streamlabs:'Streamlabs',stripe:'Stripe'})[tag(v)];
function plain(value,max) {
  return String(value??'').replace(/[\u0000-\u001f\u007f\u202a-\u202e]/g,'').trim().slice(0,max);
}
export function eventOf(envelope) {
  const platform=channel(envelope?.event?.source);
  const kind=groups.get(tag(envelope?.event?.type));
  if(!platform||!kind)return null;
  const data=envelope.data??{};
  const message=typeof data.message==='object'?data.message??{}:data;
  const user=message.user??data.user??data.from??{};
  const name=plain(message.displayName??user.displayName??user.name??message.username??data.name??data.userName,34);
  if(message.isBot||user.isBot||data.isBot||data.isBroadcaster)return null;
  return {platform,kind,name:name||'A viewer',text:kind==='chat'?plain(message.message??message.text??data.text??data.message,160):''};
}
export function commandFor(text,settings) {
  const command=String(text).trim().toLowerCase();
  if(command==='!links')return Object.entries(settings.channels).map(([name,url])=>name+' '+url).join(' | ');
  if(command==='!tip')return Object.entries(settings.tips).map(([name,url])=>name+' '+url).join(' | ');
  return null;
}

export function makeGate({now=Date.now,cooldown=20000}={}) {
  let next=0, mute=false, manualHold=false, micAt=0, micUntil=0, busy=false, program='';
  return {
    scene(value){program=value;},
    meter(power){micAt=now();if(power>=.018)micUntil=micAt+800;},
    mute(value){mute=Boolean(value);},
    hold(value){manualHold=Boolean(value);},
    active:{},
    get state(){return {mute,manualHold,busy,program,micFresh:now()-micAt<2500,talking:now()<micUntil,next};},
    tryStart({main,rehearsal=false,cooldownMs=cooldown}){
      const state=this.state;
      if(state.mute||state.manualHold||state.busy||state.talking||now()<next)return false;
      if(!rehearsal&&(state.program!==main||!state.micFresh))return false;
      busy=true;next=now()+Math.max(20000,cooldownMs);
      return true;
    },
    finish(){busy=false;},
  };
}
