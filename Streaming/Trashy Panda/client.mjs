const events=new EventSource('/events');
const post=(path,value)=>fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
const audio=document.querySelector('audio');
if(audio){
  events.addEventListener('speech',e=>{
    audio.src='data:audio/wav;base64,'+JSON.parse(e.data).wav;
    audio.play().catch(console.error);
  });
  events.addEventListener('silence',()=>audio.pause());
  audio.addEventListener('playing',()=>post('/speaker',{type:'play'}));
  audio.addEventListener('pause',()=>post('/speaker',{type:'pause'}));
}
const alerts=document.getElementById('alerts');
if(alerts){
  const platform=new URL(location.href).searchParams.get('platform');
  const showChat=new URL(location.href).searchParams.get('chat')!=='off';
  const rows=document.getElementById('chat');
  let timeout;
  events.addEventListener('activity',e=>{
    const item=JSON.parse(e.data);
    if(platform&&item.platform!==platform)return;
    if(item.kind!=='chat'){
      const source=document.createElement('small');
      source.textContent=item.rehearsal?'TEST · '+item.platform:item.platform;
      const name=document.createElement('strong');
      name.textContent=item.label+' · '+item.name;
      alerts.replaceChildren(source,name);
      alerts.hidden=false;
      clearTimeout(timeout);
      timeout=setTimeout(()=>alerts.hidden=true,6500);
      return;
    }
    if(!showChat||!item.text)return;
    const row=document.createElement('div');
    const who=document.createElement('b');
    who.textContent=item.name+' ';
    row.append(who,document.createTextNode(item.text));
    rows.append(row);
    while(rows.childNodes.length>3)rows.firstChild.remove();
    setTimeout(()=>row.remove(),18000);
  });
}
const status=document.querySelector('output');
if(status){
  const update=async()=>{
    const s=await fetch('/status').then(r=>r.json());
    status.textContent=(s.botConnected?'Streamer.bot connected':'Streamer.bot disconnected')+'\n'+(s.gate.mute?'Toaster muted':s.gate.manualHold?'Cutscene hold on':'Toaster ready')+(s.lastLine?'\n'+s.lastLine:'');
  };
  for(const button of document.querySelectorAll('button'))button.addEventListener('click',async()=>{
    await post(button.dataset.route,JSON.parse(button.dataset.value));
    await update();
  });
  setInterval(update,1300);
  update();
}
