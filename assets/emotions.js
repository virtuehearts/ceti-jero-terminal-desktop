// Render one opaque pose at a time. Coordinates are in the registered 224px crops.
function paintEmotion(ctx, img, name, ms, rms) {
  const a = ms % 6000 * Math.PI / 3000;
  const sin = Math.sin, pulse = (1-Math.cos(a))/2;
  const bump = (center,width) => Math.max(0,1-Math.abs(a-center)/width)**2;
  const bounce = Math.abs(sin(2*a)), glint = .3+.7*pulse;
  let dx=0, dy=0, tilt=.016*sin(a), scale=1, glance=0;
  let blink = bump(1.6,.16)+bump(5,.13);
  switch(name){
    case "joy": dy=-9*bounce; tilt+=.045*sin(2*a); break;
    case "sadness": dy=8*pulse; tilt+=.07*pulse; break;
    case "anger": dx=4*sin(28*a)*pulse; scale+=.05*pulse; break;
    case "surprise": scale+=.1*bump(1,.8); dy=-10*bump(1,.8); break;
    case "fear": dx=3*sin(19*a); dy=2*sin(23*a); break;
    case "disgust": dx=-8*pulse; tilt-=.085*pulse; break;
    case "smug": blink=bump(3,.78); tilt-=.06*pulse; break;
    case "confused": tilt=.12*sin(2*a); break;
    case "excited": dy=-13*Math.abs(sin(3*a)); tilt=.06*sin(4*a); break;
    case "worried": glance=2*Math.tanh(4*sin(3*a)); break;
    case "shy": glance=-3*pulse; tilt=.08*pulse; dx=-5*pulse; break;
    case "tired": blink=bump(3,1.4); tilt=-.08*pulse; break;
    case "determined": scale+=.045*pulse; tilt=0; break;
    case "mischievous": tilt=-.07*pulse; break;
    case "love": dx=6*sin(a); tilt=.065*sin(a); break;
  }
  ctx.fillStyle="#08141c"; ctx.fillRect(0,0,224,224);
  ctx.save();
  ctx.translate(112+dx,224+dy);
  ctx.rotate(tilt);
  ctx.scale(scale,scale+.026*pulse);
  ctx.translate(-112,-224);
  // Anchor the ponytail at its root. Extend the hoodie hem below the crop.
  ctx.drawImage(img,0,0);
  ctx.drawImage(img,0,221,224,3,0,224,224,24);
  for(let y=54;y<214;y+=4){
    const w=68-24*(y-54)/160;
    const sway=5*(y-54)/160*sin(2*a-y/60);
    ctx.drawImage(img,0,y,w,4,0,y,w+sway,4);
  }
  function oval(x,y,w,h,color){
    ctx.fillStyle=color;
    ctx.beginPath(); ctx.ellipse(x,y,w,h,0,0,Math.PI*2); ctx.fill();
  }
  for(const far of [false,true]){
    const x=far?166:135, y=far?95:97, w=far?7:12;
    if(glance) ctx.drawImage(img,x-5,y-4,10,9,x-5+glance,y-4,10,9);
    if(name==="mischievous" && !far){
      // The source already winks. Open it between winks using her other iris.
      const open=1-Math.max(blink,Math.min(1,4*bump(3,.75)));
      if(open) ctx.drawImage(img,159,91,13,10,125,97-5*open,20,10*open);
    } else if(blink>.01){
      ctx.save();
      ctx.translate(x,y); ctx.rotate(-.1);
      const h=6* Math.min(1,blink*3);
      oval(0,h-6,w,h,"#da9070");
      oval(0,2*h-6,w,1.6,"#381c25");
      ctx.restore();
    }
  }
  if(name==="shy") oval(133,110,14,6,"rgba(255,60,80,"+pulse*.42+")");
  if(name==="sadness") oval(131,104+24*pulse,1.7,3,"rgba(189,242,255,"+glint+")");
  if(name==="love"){
    ctx.save(); ctx.translate(192,57-10*pulse); ctx.scale(glint,glint);
    ctx.fillStyle="#ff92b0";ctx.beginPath();ctx.moveTo(0,9);
    ctx.bezierCurveTo(-22,-7,-5,-13,0,-5);
    ctx.bezierCurveTo(5,-13,22,-7,0,9);ctx.fill();
    oval(-5,-5,2,1.5,"white");ctx.restore();
  }
  const mouth=name==="tired"?pulse:0;
  if(rms || mouth) oval(154,125,7,1+6*Math.max(mouth,Math.min(1,rms*6)),"#53202c");
  ctx.restore();
}

function emotionFor(pose,task,pending,event,idle){
  if(task==="withheld" || task==="invalid") return "disgust";
  if(["policy_refused","blocked","refused"].includes(task)) return "anger";
  if(["conflict","review","needs_input","no match"].includes(task)) return "confused";
  if(task==="approval") return "worried";
  if(pose==="parked" || task==="parked") return "fear";
  if(pose==="error" || ["failed","provider_failed","error"].includes(task)) return "sadness";
  if(task?.startsWith("invalid configuration")) return "disgust";
  if(task==="bridge unavailable" || task?.includes("model offline")) return "sadness";
  if(pose==="offline" || pose==="stale") return "neutral";
  if(pending) return "worried";
  if(pose==="alert" || event==="message") return "surprise";
  if(event==="started") return "excited";
  if(["thinking","checking"].includes(pose) || task==="running") return "determined";
  return ({done:"joy",verified:"smug",failed:"sadness",greeting:"shy",
    suggestion:"mischievous",thanks:"love",message:"surprise"})[event] ||
    (idle && ["empty","idle","empty_queue"].includes(pose)?"tired":"neutral");
}

function installEmotions(){
  const canvas=document.createElement("canvas"), small=canvas.cloneNode();
  canvas.width=canvas.height=small.width=small.height=224;
  canvas.id="emotionFace"; small.className="vn-head";
  canvas.hidden=small.hidden=true;
  $("ccHeadStage").append(canvas);
  $("vnHead").after(small);
  const ctx=canvas.getContext("2d"), copy=small.getContext("2d");
  const cache=new Map();
  function sprite(name){
    if(!cache.has(name)){
      const img=new Image();
      img.src="assets/emotions/"+name+".webp";
      cache.set(name,img);
    }
    return cache.get(name);
  }
  let event="", until=0, scope=false, activity=performance.now();
  function signal(kind,chat=false,duration=6000){
    event=kind; scope=chat; activity=performance.now(); until=activity+duration;
  }
  for(const type of ["pointerdown","keydown"]) document.addEventListener(type,()=>activity=performance.now());
  let last=0, elapsed=0, shown="neutral", frame, previous="", fading=0;
  function tick(now){
    if(document.hidden) return;
    frame=requestAnimationFrame(tick);
    const dt=last?now-last:0; last=now;
    const chat=!!window.__chatPresence?.();
    const task=chat?brainState?.state:ccState?.mya_home?.task_state;
    const pose=derivePresenceState();
    if(["thinking","checking","speaking"].includes(pose)) activity=now;
    const kind=now<until && chat===scope?event:"";
    const target=emotionFor(pose,task,!chat && ccState?.pending,kind,now-activity>300000);
    const calm=motionLimited() || ["stale","unknown"].includes(pose);
    const next=sprite(target);
    if(!next.complete) return;
    if(!next.naturalWidth){
      previous="";
      canvas.hidden=small.hidden=true;
      $("vnHead").hidden=false;
      $("ccHeadStage").classList.remove("rigged");
      $("vnMood").textContent=$("railMood").textContent="";
      return;
    }
    // Fade through a neutral frame with a luminance dip at each swap.
    const direct=calm || target==="surprise";
    const goal=!direct && shown!=="neutral" && target!==shown?"neutral":target;
    if(!sprite(goal).naturalWidth) return;
    if(goal!==shown){
      fading=direct?1:Math.min(1,fading+dt/100);
      if(fading===1){ shown=goal; elapsed=0; fading=direct?0:-1; }
    }else fading=Math.min(0,fading+dt/110);
    elapsed=calm?0:(elapsed+dt)%6000;
    if(calm) fading=0;
    if(calm && previous===shown) return;
    previous=calm?shown:"";
    const level=calm?0:chatLevel(VoiceWave);
    paintEmotion(ctx,sprite(shown),shown,elapsed,level);
    if(fading){
      ctx.fillStyle="rgba(8,20,28,"+Math.abs(fading)*.72+")";
      ctx.fillRect(0,0,224,224);
    }
    copy.drawImage(canvas,0,0);
    canvas.hidden=small.hidden=false;
    $("vnHead").hidden=true;
    $("ccHeadStage").classList.add("rigged");
    if(canvas.dataset.emotion!==shown) canvas.dataset.emotion=shown;
    const label=shown+" · "+(calm?"still":(Math.floor(elapsed/100)/10).toFixed(1)+" / 6.0s")+(level?" · TTS":"");
    if($("vnMood").textContent!==label) $("vnMood").textContent=$("railMood").textContent=label;
  }
  function resume(){
    cancelAnimationFrame(frame); last=0;
    if(!document.hidden) frame=requestAnimationFrame(tick);
  }
  document.addEventListener("visibilitychange",resume);
  resume();
  return signal;
}
