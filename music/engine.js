/* CETI sound engine — vendored for Mya desktop system 0.7.
   Identity: CETI PlantLab music_engine.js detuned-synth lineage
   (analog synth v3; engine v2 granular cloud), as adapted in
   ceti-pages/jero-terminal/music.js and music-demo2 (Bank B).
   Plantlab voices: detuned pad pairs, brightness filter sweeps with
   drift LFOs, triangle-harmonic piano, inharmonic bells
   (1 / 2.76 / 5.4), generated dark-hall reverb, ping-pong spiral
   echo, 12ms chorus; EMU8000-style sends/voice character emulated
   in WebAudio. In the game path the same presets render through
   FluidSynth + GeneralUser GS (EMU8000 bank): GeneralUser GS
   soundfont by S. Christian Collins (License v2.0, free for music
   creation and use in software projects). GMGSx bank by Kenneth
   Rundt is the second bank in the console player. No soundfont
   binary is bundled here (32MB); the WebAudio engine needs none.
   Deep-space ambient: slow synth pads, detuned EMU8000 character.
   Deterministic seeds per track. */
"use strict";
const TRACKS=[{"t": "Slow Carrier Over The Lake", "preset": "cloud_drift", "scene": "lakeside \u00b7 night", "bpm": 64, "key": "A minor", "density": 0.34, "bright": 760, "wow": 0.4, "arp": 0.16, "drums": 0.3, "motif": "bell", "chords": [["Am9", [45, 52, 55, 59, 64]], ["Fmaj7", [41, 48, 52, 57, 64]], ["Cmaj9", [48, 55, 59, 62, 64]], ["Em9", [40, 47, 54, 59, 62]]]}, {"t": "Mya, Listening", "preset": "shimmer_relay", "scene": "first contact", "bpm": 68, "key": "D minor", "density": 0.36, "bright": 820, "wow": 0.3, "arp": 0.22, "drums": 0.2, "motif": "bell", "chords": [["Dm9", [50, 57, 60, 64, 65]], ["Bbmaj7", [46, 53, 57, 62]], ["Fmaj7", [41, 48, 52, 57, 60]], ["Am9", [45, 52, 55, 59, 64]]]}, {"t": "Glasshouse Orbit", "preset": "cloud_drift", "scene": "night garden \u00b7 high", "bpm": 60, "key": "F major", "density": 0.28, "bright": 680, "wow": 0.6, "arp": 0.12, "drums": 0.1, "motif": "bell", "chords": [["Fmaj9", [41, 48, 55, 57, 64]], ["Dm9", [50, 57, 60, 64, 65]], ["Bbmaj9", [46, 53, 60, 62, 65]], ["Cmaj7", [48, 55, 59, 64]]]}, {"t": "Winter Node Garden", "preset": "tape_cathedral", "scene": "node room \u00b7 snow", "bpm": 66, "key": "E minor", "density": 0.3, "bright": 640, "wow": 0.8, "arp": 0.14, "drums": 0.2, "motif": "piano", "chords": [["Em9", [40, 47, 54, 59, 62]], ["Cmaj7", [48, 55, 59, 64]], ["Gmaj9", [43, 50, 57, 59, 62]], ["Bm7", [47, 54, 57, 62]]]}, {"t": "Phosphor Rain", "preset": "shimmer_relay", "scene": "rain window \u00b7 deep", "bpm": 78, "key": "Bb major", "density": 0.4, "bright": 880, "wow": 0.45, "arp": 0.3, "drums": 0.3, "motif": "bell", "chords": [["Bbmaj9", [46, 53, 60, 62, 65]], ["Gm9", [43, 50, 53, 57, 62]], ["Ebmaj7", [51, 58, 62, 67]], ["Fmaj9", [41, 48, 55, 57, 64]]]}, {"t": "East York Aurora", "preset": "granular_garden", "scene": "dawn \u00b7 east end", "bpm": 80, "key": "G major", "density": 0.44, "bright": 1040, "wow": 0.25, "arp": 0.34, "drums": 0.3, "motif": "piano", "chords": [["Gmaj9", [43, 50, 57, 59, 62]], ["Cmaj9", [48, 55, 59, 62, 64]], ["Em9", [40, 47, 54, 59, 62]], ["Dadd9", [50, 57, 64, 66]]]}, {"t": "Archive Of Warm Machines", "preset": "bell_archive", "scene": "archive \u00b7 dust", "bpm": 62, "key": "C major", "density": 0.26, "bright": 660, "wow": 0.9, "arp": 0.08, "drums": 0.08, "motif": "bell", "chords": [["Cmaj9", [48, 55, 59, 62, 64]], ["Am9", [45, 52, 55, 59, 64]], ["Fmaj7", [41, 48, 52, 57, 60]], ["Em9", [40, 47, 54, 59, 62]]]}, {"t": "Signal In The Snow", "preset": "shimmer_relay", "scene": "mesh \u00b7 winter", "bpm": 74, "key": "E minor", "density": 0.3, "bright": 840, "wow": 0.55, "arp": 0.36, "drums": 0.25, "motif": "bell", "chords": [["Em9", [40, 47, 54, 59, 62]], ["Em9", [40, 47, 54, 59, 62]], ["Cmaj7", [48, 55, 59, 64]], ["Bm7", [47, 54, 57, 62]]]}, {"t": "First Light Mesh", "preset": "cloud_drift", "scene": "mesh \u00b7 dawn", "bpm": 72, "key": "D major", "density": 0.38, "bright": 920, "wow": 0.35, "arp": 0.3, "drums": 0.35, "motif": "bell", "chords": [["Dmaj9", [50, 57, 61, 64, 66]], ["Bm9", [47, 54, 57, 61, 66]], ["Gmaj9", [43, 50, 57, 59, 62]], ["Aadd9", [45, 52, 59, 64]]]}, {"t": "Empty Terminal, Dawn", "preset": "bell_archive", "scene": "ending \u00b7 quiet", "bpm": 58, "key": "A minor", "density": 0.22, "bright": 600, "wow": 0.65, "arp": 0.06, "drums": 0.05, "motif": "bell", "chords": [["Am9", [45, 52, 55, 59, 64]], ["Fmaj7", [41, 48, 52, 57, 60]], ["Cmaj9", [48, 55, 59, 62, 64]], ["Am9", [45, 52, 55, 59, 64]]]}, {"t": "Deep Field Relay", "preset": "cloud_drift", "scene": "deep space \u00b7 slow pads", "bpm": 56, "key": "C minor", "density": 0.24, "bright": 620, "wow": 0.5, "arp": 0.1, "drums": 0.12, "motif": "bell", "chords": [["Cm9", [48, 55, 58, 62, 63]], ["Abmaj9", [44, 51, 55, 58, 63]], ["Ebmaj9", [51, 58, 62, 65, 67]], ["Gm9", [43, 50, 53, 57, 62]]]}, {"t": "Cold Orbit Lullaby", "preset": "tape_cathedral", "scene": "orbit \u00b7 night side", "bpm": 60, "key": "G minor", "density": 0.26, "bright": 640, "wow": 0.7, "arp": 0.08, "drums": 0.1, "motif": "piano", "chords": [["Gm9", [43, 50, 53, 57, 62]], ["Ebmaj9", [51, 58, 62, 65, 67]], ["Bbmaj9", [46, 53, 57, 60, 65]], ["Dm9", [50, 57, 60, 64, 65]]]}, {"t": "Nebula Over The Node Room", "preset": "shimmer_relay", "scene": "node room \u00b7 starfield", "bpm": 66, "key": "A major", "density": 0.32, "bright": 900, "wow": 0.35, "arp": 0.2, "drums": 0.18, "motif": "bell", "chords": [["Amaj9", [45, 52, 56, 59, 64]], ["F#m9", [42, 49, 52, 56, 61]], ["Dmaj9", [50, 57, 61, 64, 66]], ["Emaj9", [40, 47, 51, 54, 59]]]}, {"t": "Slow Light Returning", "preset": "granular_garden", "scene": "dawn \u00b7 long return", "bpm": 70, "key": "E major", "density": 0.34, "bright": 940, "wow": 0.3, "arp": 0.24, "drums": 0.22, "motif": "piano", "chords": [["Emaj9", [40, 47, 51, 54, 59]], ["C#m9", [49, 56, 59, 63, 64]], ["Amaj9", [45, 52, 56, 59, 64]], ["Bmaj9", [47, 54, 58, 61, 66]]]}, {"t": "Docking Lights, Distant", "preset": "drone_pulse", "scene": "approach \u00b7 held breath", "bpm": 76, "key": "D minor", "density": 0.38, "bright": 860, "wow": 0.4, "arp": 0.3, "drums": 0.4, "motif": "piano", "chords": [["Dm9", [50, 57, 60, 64, 65]], ["Dm9", [50, 57, 60, 64, 65]], ["Bbmaj9", [46, 53, 57, 60, 65]], ["Aadd9", [45, 52, 59, 64]]]}, {"t": "The Quiet Between Stars", "preset": "bell_archive", "scene": "deep space \u00b7 stillness", "bpm": 54, "key": "F minor", "density": 0.2, "bright": 580, "wow": 0.6, "arp": 0.05, "drums": 0.04, "motif": "bell", "chords": [["Fm9", [41, 48, 51, 55, 60]], ["Dbmaj9", [49, 56, 60, 63, 68]], ["Abmaj9", [44, 51, 55, 58, 63]], ["Cm9", [48, 55, 58, 62, 63]]]}];

"use strict";
/* Engine v2 data: new spacious progressions (add9/maj7/min9), plantlab voice design.
   chords: [name, [midi...]] — root first. */
const LAYERS=[["cloud","CLOUD","#5fd4ff","−8/+7¢ grains"],["drone","DRONE","#ffb347","±3¢ beating + wow"],
 ["motif","MOTIF","#ff7ab0","piano/bell tails"],["arp","ARP FRAG","#8affd1","distant tracker"],
 ["pulse","PULSE","#ff5470","sidechain breath"],["texture","TEXTURE","#b48cff","tape + air"]];
const NAMES=["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"];
const nname=n=>NAMES[((n%12)+12)%12]+(Math.floor(n/12)-1);
const freq=n=>440*Math.pow(2,(n-69)/12);
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
let AC=null,master,musicBus,verbIn,echoIn,chIn,shimmerIn,analyser,onTrack=null,volume=.55,ducked=false;
let playing=false,trackIdx=0,pattern=[],step=0,barCount=0,nextTime=0,timer=null,cycle=0;
let tension=0.3,levels={},lastNote={},activeVoices=0;
/* 0.8 full synthesis parameters - every knob is a real control.
   Note-level params apply to new voices; bus params apply live. */
const PARAM_SPECS={
 detune:{label:"Pad detune",unit:"c",min:0,max:25,def:7.5,group:"PADS"},
 brightness:{label:"Brightness",unit:"Hz",min:200,max:2400,def:800,group:"PADS"},
 driftRate:{label:"Drift LFO rate",unit:"Hz",min:0,max:.3,def:.06,group:"PADS"},
 driftDepth:{label:"Drift depth",unit:"%",min:0,max:40,def:14,group:"PADS"},
 wow:{label:"Wow (tape)",unit:"",min:0,max:1,def:.45,group:"PADS"},
 grainDensity:{label:"Grain density",unit:"",min:0,max:1,def:.55,group:"PADS"},
 density:{label:"Motif density",unit:"",min:0,max:1,def:.34,group:"MOTIF"},
 tension:{label:"Tension",unit:"",min:0,max:1,def:.3,group:"MOTIF"},
 pianoDecay:{label:"Piano decay",unit:"s",min:.5,max:9,def:4.6,group:"MOTIF"},
 pianoHarmonics:{label:"Piano harmonics",unit:"",min:0,max:1,def:.5,group:"MOTIF"},
 bellRatio2:{label:"Bell partial 2",unit:"x",min:1.5,max:4,def:2.76,group:"MOTIF"},
 bellRatio3:{label:"Bell partial 3",unit:"x",min:3,max:8,def:5.4,group:"MOTIF"},
 bellDecay:{label:"Bell decay",unit:"s",min:1,max:12,def:6,group:"MOTIF"},
 ghostLevel:{label:"Shimmer ghost",unit:"",min:0,max:1,def:.32,group:"MOTIF"},
 arpLevel:{label:"Arp level",unit:"",min:0,max:1,def:.3,group:"MOTIF"},
 reverbMix:{label:"Hall mix",unit:"",min:0,max:1,def:.38,group:"SPACE"},
 reverbDecay:{label:"Hall decay",unit:"s",min:.5,max:9,def:4.5,group:"SPACE"},
 echoTime:{label:"Echo time",unit:"s",min:.05,max:1.2,def:.42,group:"SPACE"},
 echoFeedback:{label:"Echo feedback",unit:"",min:0,max:.85,def:.42,group:"SPACE"},
 echoMix:{label:"Echo mix",unit:"",min:0,max:1,def:.3,group:"SPACE"},
 chorusRate:{label:"Chorus rate",unit:"Hz",min:0,max:1,def:.17,group:"SPACE"},
 chorusDepth:{label:"Chorus depth",unit:"ms",min:0,max:12,def:4,group:"SPACE"},
 chorusMix:{label:"Chorus mix",unit:"",min:0,max:1,def:.28,group:"SPACE"},
 shimmerMix:{label:"Shimmer mix",unit:"",min:0,max:1,def:.26,group:"SPACE"},
 shimmerFeedback:{label:"Shimmer feedback",unit:"",min:0,max:.85,def:.48,group:"SPACE"},
 sidechain:{label:"Sidechain breath",unit:"",min:0,max:1,def:.3,group:"PULSE"},
 pulseLevel:{label:"Pulse level",unit:"",min:0,max:1,def:.3,group:"PULSE"},
 tempoScale:{label:"Tempo scale",unit:"x",min:.5,max:1.6,def:1,group:"PULSE"},
 master:{label:"Master",unit:"",min:0,max:1,def:.55,group:"MASTER"}};
const params={};for(const k in PARAM_SPECS)params[k]=PARAM_SPECS[k].def;
const layerOn={pads:true,drone:true,motif:true,arp:true,pulse:true,texture:true,grains:true,ghosts:true};
let bus={};
function clampParam(k,v){const sp=PARAM_SPECS[k];if(!sp)return null;
 return Math.max(sp.min,Math.min(sp.max,Number(v)));}
function applyBus(){
 if(!AC)return;const t=AC.currentTime;
 if(bus.verbWet)bus.verbWet.gain.setTargetAtTime(params.reverbMix,t,.05);
 if(bus.echoWet)bus.echoWet.gain.setTargetAtTime(params.echoMix,t,.05);
 if(bus.dlyL){bus.dlyL.delayTime.setTargetAtTime(params.echoTime,t,.05);
  bus.dlyR.delayTime.setTargetAtTime(params.echoTime*1.5,t,.05);
  bus.fbL.gain.value=params.echoFeedback;bus.fbR.gain.value=params.echoFeedback;}
 if(bus.chWet){bus.chWet.gain.setTargetAtTime(params.chorusMix,t,.05);
  bus.chLfo.frequency.value=params.chorusRate;
  bus.chLfoG.gain.value=params.chorusDepth/1000;}
 if(bus.shWet){bus.shWet.gain.setTargetAtTime(params.shimmerMix,t,.05);
  bus.shFb.gain.value=params.shimmerFeedback;}
 volume=params.master;applyGain();
}
function rebuildHall(){
 if(!AC||!bus.conv)return;
 const len=Math.floor(AC.sampleRate*params.reverbDecay);
 const ir=AC.createBuffer(2,len,AC.sampleRate);
 for(let c=0;c<2;c++){const d=ir.getChannelData(c);let lp=0;
  for(let i=0;i<len;i++){const w=(Math.random()*2-1)*Math.pow(1-i/len,2.4);
   lp+=.1*(w-lp);d[i]=lp*2.4}}
 bus.conv.buffer=ir;
}
function trackPreset(i){const tr=TRACKS[i];return{name:tr.t+" preset",track:i,
 params:{brightness:tr.bright,wow:tr.wow,density:tr.density,
  arpLevel:tr.arp,pulseLevel:tr.drums,tension:.3},
 layers:Object.assign({},layerOn)};}
LAYERS.forEach(([k])=>levels[k]=0);
const rollNotes=[];
function rng(seed){let s=seed>>>0;return()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296}}
function sectionOf(bar){
 const b=bar%56;
 if(b<8)return{name:"intro",i:.35};
 if(b<24)return{name:"build",i:.65};
 if(b<40)return{name:"peak",i:1};
 return{name:"dissolve",i:.45};
}
function chordAt(tr,bar){return tr.chords[Math.floor(bar/2)%tr.chords.length]}
function genPattern(){
 const tr=TRACKS[trackIdx],R=rng(9001+trackIdx*104729+cycle*7919+barCount*131),rows=[];
 for(let bar=0;bar<4;bar++){
  const absBar=barCount+bar,sec=sectionOf(absBar),[cname,chord]=chordAt(tr,absBar);
  const density=clamp(tr.density*sec.i*(0.7+1.1*tension),.04,1);
  const arpBar=R()<tr.arp*sec.i*(0.6+tension);
  for(let s=0;s<16;s++){
   const row={cloud:null,drone:null,motif:null,arp:null,pulse:null,texture:null,chord:cname,sec:sec.name};
   if(s===0&&bar%2===0)row.cloud={notes:chord.map(n=>n+12),vel:Math.round(44+30*sec.i+16*tension)};
   if(s===0&&bar%2===0)row.drone={note:chord[0],vel:Math.round(40+26*sec.i)};
   if(s%4===2&&R()<density*.85)row.motif={note:chord[Math.floor(R()*chord.length)]+24,vel:Math.round(46+R()*30)};
   if(arpBar&&s%2===0&&R()<.75){const seq=[0,2,1,3,2,4,3,1];
     row.arp={note:chord[seq[(s/2)%seq.length]%chord.length]+24,vel:Math.round(30+22*sec.i)}}
   if(tr.drums>0&&sec.i>.4){
     const d=[];
     if(s===0||(sec.i>.9&&s===10))d.push("KICK");
     if(s===8&&sec.i>.6)d.push("SNR");
     if(s%4===2&&R()<tr.drums)d.push("HAT");
     if(d.length)row.pulse={hits:d,vel:Math.round((34+44*tr.drums)*sec.i*(0.75+0.5*tension))};
   }
   if(s===0&&bar===0)row.texture={note:chord[0]+24,vel:36};
   rows.push(row);
  }
 }
 return rows;
}
/* --- audio graph --- */
function voiceOn(dur){activeVoices=Math.min(32,activeVoices+1);
 setTimeout(()=>{activeVoices=Math.max(0,activeVoices-1)},dur*1000)}
function ensureAudio(){
 if(AC)return;
 AC=new (window.AudioContext||window.webkitAudioContext)({latencyHint:"playback"});
 const comp=AC.createDynamicsCompressor();comp.threshold.value=-18;
 master=AC.createGain();master.gain.value=volume;
 master.connect(comp);comp.connect(AC.destination);
 analyser=AC.createAnalyser();analyser.fftSize=256;master.connect(analyser);
 musicBus=AC.createGain();musicBus.gain.value=1;musicBus.connect(master);
 /* generated dark hall reverb — plantlab recipe, longer tail */
 const conv=AC.createConvolver(),len=Math.floor(AC.sampleRate*params.reverbDecay);
 const ir=AC.createBuffer(2,len,AC.sampleRate);
 for(let c=0;c<2;c++){const d=ir.getChannelData(c);let lp=0;
  for(let i=0;i<len;i++){const w=(Math.random()*2-1)*Math.pow(1-i/len,2.4);lp+=.1*(w-lp);d[i]=lp*2.4}}
 conv.buffer=ir;
 const wet=AC.createGain();wet.gain.value=params.reverbMix;conv.connect(wet);wet.connect(master);bus.conv=conv;bus.verbWet=wet;
 verbIn=conv;
 /* shimmer: feedback delay network, bandpassed, octave ghosts feed it */
 const shD=AC.createDelay(2);shD.delayTime.value=.42;
 const shF=AC.createBiquadFilter();shF.type="bandpass";shF.frequency.value=2400;shF.Q.value=.6;
 const shFb=AC.createGain();shFb.gain.value=params.shimmerFeedback;
 const shWet=AC.createGain();shWet.gain.value=params.shimmerMix;bus.shWet=shWet;bus.shFb=shFb;
 shimmerIn=AC.createGain();shimmerIn.connect(shD);
 shD.connect(shF);shF.connect(shFb);shFb.connect(shD);
 shD.connect(shWet);shWet.connect(master);shWet.connect(conv);
 /* ping-pong spiral echo — plantlab */
 const dlyL=AC.createDelay(2),dlyR=AC.createDelay(2);dlyL.delayTime.value=params.echoTime;dlyR.delayTime.value=params.echoTime*1.5;
 const fbL=AC.createGain(),fbR=AC.createGain();fbL.gain.value=params.echoFeedback;fbR.gain.value=params.echoFeedback;bus.dlyL=dlyL;bus.dlyR=dlyR;bus.fbL=fbL;bus.fbR=fbR;
 const dwet=AC.createGain();dwet.gain.value=params.echoMix;bus.echoWet=dwet;
 echoIn=AC.createGain();echoIn.connect(dlyL);
 dlyL.connect(fbL);fbL.connect(dlyR);dlyR.connect(fbR);fbR.connect(dlyL);
 [[dlyL,-.55],[dlyR,.55]].forEach(([d,pan])=>{
  const p=AC.createStereoPanner();p.pan.value=pan;d.connect(p);p.connect(dwet)});
 dwet.connect(master);dwet.connect(conv);
 /* chorus 12ms / 0.17Hz — plantlab */
 const chD=AC.createDelay(.05);chD.delayTime.value=.012;
 const chWet=AC.createGain();chWet.gain.value=params.chorusMix;bus.chWet=chWet;
 const lfo=AC.createOscillator();lfo.frequency.value=params.chorusRate;bus.chLfo=lfo;
 const lfoG=AC.createGain();lfoG.gain.value=params.chorusDepth/1000;bus.chLfoG=lfoG;
 lfo.connect(lfoG);lfoG.connect(chD.delayTime);lfo.start();
 chIn=AC.createGain();chIn.connect(chD);chD.connect(chWet);chWet.connect(master);
}
function out(node,pan,opts){
 opts=opts||{};
 const p=AC.createStereoPanner();p.pan.value=pan||0;
 node.connect(p);p.connect(opts.dry?master:musicBus);
 if(opts.verb)p.connect(verbIn);
 if(opts.chorus)p.connect(chIn);
 if(opts.echo)p.connect(echoIn);
 if(opts.shimmer)p.connect(shimmerIn);
 return p;
}
/* granular cloud: long detuned pad pair (plantlab, widened) */
function cloudPad(t,note,vel,dur,bright,idx,wow){
 [-params.detune,params.detune*.875].forEach(det=>{
  const o=AC.createOscillator();o.type=idx%2?"sawtooth":"square";
  o.frequency.value=freq(note);o.detune.value=det+(Math.random()*4-2);
  if(wow>0){const wl=AC.createOscillator();wl.frequency.value=.06+Math.random()*.05;
   const wg=AC.createGain();wg.gain.value=9*wow;wl.connect(wg);wg.connect(o.detune);
   wl.start(t);wl.stop(t+dur+1)}
  const f=AC.createBiquadFilter();f.type="lowpass";f.Q.value=.9;
  f.frequency.setValueAtTime(bright*.55,t);
  f.frequency.linearRampToValueAtTime(bright,t+dur*.45);
  f.frequency.linearRampToValueAtTime(bright*.45,t+dur);
  const drift=AC.createOscillator();drift.frequency.value=params.driftRate*(0.7+Math.random()*.6);
  const dg=AC.createGain();dg.gain.value=bright*params.driftDepth/100;
  drift.connect(dg);dg.connect(f.frequency);drift.start(t);drift.stop(t+dur+1);
  const g=AC.createGain(),amp=.024*(vel/55);
  g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(amp,t+dur*.35);
  g.gain.setValueAtTime(amp,t+dur*.6);g.gain.linearRampToValueAtTime(0,t+dur);
  o.connect(f);f.connect(g);out(g,(idx-2)*.18,{verb:true,chorus:true});
  o.start(t);o.stop(t+dur+.2);voiceOn(dur);
 });
}
/* one grain of the cloud */
function grain(t,note,vel){
 const dur=.7+Math.random()*1.3;
 const o=AC.createOscillator();o.type=Math.random()<.5?"sine":"triangle";
 o.frequency.value=freq(note);o.detune.value=(Math.random()*2-1)*params.detune*1.9;
 const g=AC.createGain(),amp=.05*(vel/60);
 g.gain.setValueAtTime(0,t);
 g.gain.linearRampToValueAtTime(amp,t+dur*.5);
 g.gain.linearRampToValueAtTime(0,t+dur);
 o.connect(g);out(g,Math.random()*1.4-.7,{verb:true,shimmer:Math.random()<.4});
 o.start(t);o.stop(t+dur+.1);voiceOn(dur);
 rollNotes.push({n:note,color:"#b48cff",t:performance.now()+(t-AC.currentTime)*1000});
 levels.cloud=Math.max(levels.cloud,vel/110);
}
function droneVoice(t,note,vel,dur,wow){
 [[note-12,"sine",.13],[note-5,"triangle",.045]].forEach(([n,type,amp0])=>{
  [-params.detune*.4,params.detune*.4].forEach(det=>{
   const o=AC.createOscillator();o.type=type;o.frequency.value=freq(n);o.detune.value=det;
   if(wow>0){const wl=AC.createOscillator();wl.frequency.value=.05;
    const wg=AC.createGain();wg.gain.value=7*wow;wl.connect(wg);wg.connect(o.detune);
    wl.start(t);wl.stop(t+dur+1)}
   const g=AC.createGain(),amp=amp0*(vel/55);
   g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(amp,t+Math.min(4,dur*.3));
   g.gain.setValueAtTime(amp,t+dur*.7);g.gain.linearRampToValueAtTime(0,t+dur);
   o.connect(g);out(g,0,{});o.start(t);o.stop(t+dur+.2);voiceOn(dur);
  });
 });
}
function pianoVoice(t,note,vel,ghost){
 [[1,.5],[2,.36*params.pianoHarmonics],[3,.14*params.pianoHarmonics]].forEach(([mult,amp])=>{
  const o=AC.createOscillator();o.type="triangle";o.frequency.value=freq(note)*mult;
  const g=AC.createGain();g.gain.setValueAtTime(amp*vel/127,t);
  g.gain.exponentialRampToValueAtTime(.0001,t+params.pianoDecay/mult);
  o.connect(g);out(g,0,{verb:true,echo:true,shimmer:!!ghost});
  o.start(t);o.stop(t+params.pianoDecay+.2);
 });
 voiceOn(params.pianoDecay);
}
function bellVoice(t,note,vel,ghost){
 [[1,.16],[params.bellRatio2,.05],[params.bellRatio3,.02]].forEach(([mult,amp])=>{
  const o=AC.createOscillator();o.type="sine";o.frequency.value=freq(note)*mult;
  const g=AC.createGain();g.gain.setValueAtTime(amp*vel/80,t);
  g.gain.exponentialRampToValueAtTime(.0001,t+params.bellDecay/mult);
  o.connect(g);out(g,.1,{verb:true,echo:true,shimmer:!!ghost});
  o.start(t);o.stop(t+params.bellDecay+.2);
 });
 voiceOn(params.bellDecay);
}
function motifVoice(t,note,vel,kind){
 if(kind==="piano")pianoVoice(t,note,vel,false);else bellVoice(t,note,vel,false);
 /* shimmer ghost: quiet octave-up into the feedback network */
 if(!layerOn.ghosts||params.ghostLevel<=0)return;
 const gt=t+.02;
 if(kind==="piano")pianoVoice(gt,note+12,Math.round(vel*params.ghostLevel),true);
 else bellVoice(gt,note+12,Math.round(vel*params.ghostLevel),true);
}
function arpVoice(t,note,vel){
 const o=AC.createOscillator();o.type="square";o.frequency.value=freq(note);
 const f=AC.createBiquadFilter();f.type="lowpass";
 f.frequency.setValueAtTime(1800,t);f.frequency.exponentialRampToValueAtTime(300,t+.2);
 const g=AC.createGain();g.gain.setValueAtTime(.16*params.arpLevel*vel/55,t);
 g.gain.exponentialRampToValueAtTime(.0001,t+.26);
 o.connect(f);f.connect(g);out(g,-.25,{echo:true,verb:true});
 o.start(t);o.stop(t+.3);voiceOn(.3);
}
function textureSwell(t,vel,wow){
 const dur=8+Math.random()*6;
 const nb=AC.createBuffer(1,Math.floor(AC.sampleRate*dur),AC.sampleRate);
 const nd=nb.getChannelData(0);let lp=0;
 for(let i=0;i<nd.length;i++){const w=Math.random()*2-1;lp+=.02*(w-lp);
  nd[i]=lp*Math.sin(Math.PI*i/nd.length)}
 const src=AC.createBufferSource();src.buffer=nb;
 const f=AC.createBiquadFilter();f.type="lowpass";f.frequency.value=360;
 const g=AC.createGain();g.gain.value=.055*(vel/40);
 src.connect(f);f.connect(g);out(g,0,{verb:true});src.start(t);
 if(wow>.5){ /* tape crackle */
  for(let i=0;i<7;i++){
   const ct=t+Math.random()*dur,cb=AC.createBuffer(1,Math.floor(AC.sampleRate*.012),AC.sampleRate);
   const cd=cb.getChannelData(0);
   for(let j=0;j<cd.length;j++)cd[j]=(Math.random()*2-1)*(1-j/cd.length);
   const cs=AC.createBufferSource();cs.buffer=cb;
   const cg=AC.createGain();cg.gain.value=.05;
   cs.connect(cg);out(cg,Math.random()*.8-.4,{});cs.start(ct);
  }
 }
 voiceOn(dur);
}
function pulseHit(t,kind,vel,duck){
 const v=vel/127;voiceOn(.25);
 if(kind==="KICK"){
  const o=AC.createOscillator(),g=AC.createGain();
  o.frequency.setValueAtTime(112,t);o.frequency.exponentialRampToValueAtTime(40,t+.14);
  g.gain.setValueAtTime(v*.62,t);g.gain.exponentialRampToValueAtTime(.001,t+.26);
  o.connect(g);g.connect(master);o.start(t);o.stop(t+.3);
  if(duck){ /* sidechain breathing */
   musicBus.gain.cancelScheduledValues(t);
   musicBus.gain.setValueAtTime(musicBus.gain.value,t);
   musicBus.gain.linearRampToValueAtTime(1-params.sidechain,t+.03);
   musicBus.gain.linearRampToValueAtTime(1,t+.5);
  }
  return;
 }
 const len=kind==="HAT"?.05:.16,buf=AC.createBuffer(1,Math.floor(AC.sampleRate*len),AC.sampleRate);
 const d=buf.getChannelData(0);for(let i=0;i<d.length;i++)d[i]=(Math.random()*2-1)*(1-i/d.length);
 const src=AC.createBufferSource();src.buffer=buf;
 const f=AC.createBiquadFilter();f.type=kind==="HAT"?"highpass":"bandpass";
 f.frequency.value=kind==="HAT"?7200:1700;
 const g=AC.createGain();g.gain.value=v*(kind==="HAT"?.13:.34);
 src.connect(f);f.connect(g);out(g,0,{dry:true,verb:kind==="SNR"});src.start(t);
}
function playRow(row,t,stepDur,absBar){
 const tr=TRACKS[trackIdx],sec=sectionOf(absBar);
 tension=params.tension;
 const bright=params.brightness*(0.65+0.9*tension)*(0.7+0.5*sec.i);
 const chord=chordAt(tr,absBar)[1];
 if(layerOn.pads&&row.cloud)row.cloud.notes.forEach((n,i)=>
  cloudPad(t,n,row.cloud.vel,stepDur*64,bright,i,params.wow));
 if(layerOn.drone&&row.drone)droneVoice(t,row.drone.note,row.drone.vel,stepDur*64,params.wow);
 /* grains: cloud weather between rows */
 const grainP=layerOn.grains?clamp(params.grainDensity*(.3+.7*sec.i)*(0.5+tension),0,.95):0;
 if(Math.random()<grainP){
  const n=chord[Math.floor(Math.random()*chord.length)]+12+(Math.random()<.35?12:0);
  grain(t+Math.random()*stepDur,n,Math.round(30+34*sec.i+20*tension));
  if(sec.i>.85&&Math.random()<.5)
   grain(t+Math.random()*stepDur,chord[Math.floor(Math.random()*chord.length)]+24,40);
 }
 if(layerOn.motif&&row.motif&&Math.random()<params.density*2.2)motifVoice(t,row.motif.note,row.motif.vel,tr.motif);
 if(layerOn.arp&&row.arp)arpVoice(t,row.arp.note,row.arp.vel);
 if(layerOn.pulse&&row.pulse)row.pulse.hits.forEach(h=>pulseHit(t,h,row.pulse.vel*(0.3+params.pulseLevel),sec.i>.55));
 if(layerOn.texture&&row.texture)textureSwell(t,row.texture.vel,params.wow);
}
function scheduler(){
 const tr=TRACKS[trackIdx],stepDur=60/(tr.bpm*params.tempoScale*(1+0.06*(params.tension-0.3)))/4;
 while(nextTime<AC.currentTime+0.35){
  if(step>=pattern.length){barCount+=4;step=0;
   if(barCount%56===0&&barCount>0)cycle++;
   pattern=genPattern()}
  const absBar=barCount+Math.floor(step/16);
  playRow(pattern[step],nextTime,stepDur,absBar);
  const s=step,when=nextTime,b=absBar;
  
  step++;nextTime+=stepDur;
 }
}
function startTrack(i){
 ensureAudio();if(AC.state==="suspended")AC.resume();
 trackIdx=i;barCount=0;step=0;cycle=0;pattern=genPattern();
 nextTime=AC.currentTime+0.1;playing=true;
 clearInterval(timer);timer=setInterval(scheduler,90);scheduler();
 if(onTrack)onTrack(trackIdx);
}
function stopAll(){
 playing=false;clearInterval(timer);
 
}
/* --- UI --- */

function applyGain(){if(master&&AC){const target=volume*(ducked?0.22:1);
 master.gain.cancelScheduledValues(AC.currentTime);
 master.gain.setTargetAtTime(target,AC.currentTime,0.12);}}
window.MyaMusic={
 tracks:TRACKS.map((t,i)=>({index:i,title:t.t,scene:t.scene,bpm:t.bpm,key:t.key,preset:t.preset,seed:9001+i*104729})),
 play(i){startTrack(((i||0)%TRACKS.length+TRACKS.length)%TRACKS.length);applyGain();return this.state();},
 pause(){stopAll();return this.state();},
 toggle(){return playing?this.pause():this.play(trackIdx);},
 next(){return this.play(trackIdx+1);},
 prev(){return this.play(trackIdx-1);},
 setVolume(v){volume=Math.max(0,Math.min(1,v));params.master=volume;applyGain();return volume;},
 duck(on){ducked=!!on;applyGain();return ducked;},
 setTension(v){tension=Math.max(0,Math.min(1,v));return tension;},
 onTrack(fn){onTrack=fn;},
 level(){if(!analyser||!playing)return 0;const a=new Uint8Array(analyser.frequencyBinCount);
  analyser.getByteFrequencyData(a);let s=0;for(const v of a)s+=v;return s/a.length/255;},
 state(){return {playing:playing,index:trackIdx,title:TRACKS[trackIdx].t,
  volume:volume,ducked:ducked,ctx:AC?AC.state:"none",voices:activeVoices};},
 paramSpecs:PARAM_SPECS,
 params(){return Object.assign({},params);},
 setParam(k,v){const c=clampParam(k,v);if(c===null)return null;
  params[k]=c;if(k==="tension")tension=c;
  if(k==="reverbDecay")rebuildHall();applyBus();return c;},
 layers(){return Object.assign({},layerOn);},
 setLayer(k,on){if(!(k in layerOn))return null;layerOn[k]=!!on;return layerOn[k];},
 trackPreset(i){return trackPreset(i==null?trackIdx:i);},
 exportPreset(name){return{name:name||"user preset",track:trackIdx,
  params:Object.assign({},params),layers:Object.assign({},layerOn)};},
 applyPreset(p){if(!p)return null;
  for(const k in (p.params||{}))this.setParam(k,p.params[k]);
  for(const k in (p.layers||{}))this.setLayer(k,p.layers[k]);
  return this.exportPreset(p.name);},
 mutate(amount,seed){const R=rng(seed||12345),a=amount==null?.18:amount;
  for(const k in PARAM_SPECS){if(k==="master")continue;const sp=PARAM_SPECS[k];
   this.setParam(k,params[k]+(R()*2-1)*(sp.max-sp.min)*a);}
  return this.params();},
 randomize(seed){const R=rng(seed||999);
  for(const k in PARAM_SPECS){if(k==="master")continue;const sp=PARAM_SPECS[k];
   this.setParam(k,sp.min+(sp.max-sp.min)*(.15+.7*R()));}
  return this.params();},
 spectrum(){if(!analyser)return new Array(32).fill(0);
  const a=new Uint8Array(analyser.frequencyBinCount);
  analyser.getByteFrequencyData(a);const out=[];
  for(let i=0;i<32;i++){let sm=0;const lo=Math.floor(i*a.length/32),
   hi=Math.max(lo+1,Math.floor((i+1)*a.length/32));
   for(let j=lo;j<hi;j++)sm+=a[j];out.push(sm/(hi-lo)/255);}return out;},
 waveform(){if(!analyser)return new Array(64).fill(0);
  const a=new Uint8Array(analyser.fftSize);
  analyser.getByteTimeDomainData(a);const out=[];
  for(let i=0;i<64;i++)out.push((a[Math.floor(i*a.length/64)]-128)/128);
  return out;}
};
