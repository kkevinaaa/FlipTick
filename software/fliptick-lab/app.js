import {initRecording} from './recording-ui.js';
const $=id=>document.getElementById(id);
const names=['—','面 1','面 2','面 3','面 4','朝上','朝下'];
const states={Clock:'时钟',Ready:'确认',Countdown:'计时',Paused:'暂停',Alarm:'完成',Settings:'设置',Cancelled:'取消'};
const axes=['X','Y','Z'];
const canvasFont=getComputedStyle(document.documentElement).fontFamily;
const calibration={source:'20261201_224944_6797c87d',bias:[-.01171875,.126953125,.138671875],scale:[1,.994140625,.994140625]};
const calibratedValues=g=>g.map((v,i)=>(v-calibration.bias[i])/calibration.scale[i]);
const decisionValues=s=>s?.calibrated_g||(s?.mode==='real'?calibratedValues(s.g):s?.g);
let calibratedSource=true;
let snapshot={},state=null,cursor=0,generation=-1,rows=[],busy=false,vector=[0,0,1],lastEvents='',lastPixels='',drag=null,dragVector=null,hitFaces=[],vectorSentAt=0,pendingVector=null,parametersDirty=false,pendingParameters=null,parametersLoaded=false,lastBoardMs=null;
let motionSnapshot=null,motionReceived=0,motionPolling=false;
let volumeDirty=false,pendingVolume=null,recordingActive=false;
let intCount=null,intObserved=null,intEpoch=null,intFlashTimer=null,intWakeCount=null;
function updateIntPulse(m,valid){
 const indicator=$('intPulse');
 const ready=valid&&m?.int1_configured===true&&Number.isInteger(m.int1_rise_count)&&Number.isFinite(m.int1_observed_us);
 if(!ready||intEpoch!==generation){
  if(intEpoch!==generation||!snapshot.connected)intWakeCount=null;
  clearTimeout(intFlashTimer);indicator.classList.remove('detected');indicator.setAttribute('aria-label','INT1中断指示：未触发');
  intCount=null;intObserved=null;intEpoch=generation;
 }
 if(!ready)return;
 // Establish a baseline without flashing old edges on page load/reconnect.
 const newEdge=intCount!==null&&m.int1_observed_us>intObserved&&m.int1_rise_count>intCount&&
    Number.isFinite(m.int1_last_rise_us)&&m.int1_observed_us-m.int1_last_rise_us<=500000;
 // The edge ISR is detached during Light-sleep; GPIO wake cause is independent
 // hardware evidence. Keep its baseline through the expected USB suspension.
 const newWake=intWakeCount!==null&&state?.sleep_count>intWakeCount&&state.wake_cause===7&&state.ms-state.sleep_woke_ms<1500;
 if(newEdge||newWake){
  indicator.classList.add('detected');indicator.setAttribute('aria-label','INT1中断指示：刚刚触发');
  clearTimeout(intFlashTimer);intFlashTimer=setTimeout(()=>{indicator.classList.remove('detected');indicator.setAttribute('aria-label','INT1中断指示：未触发')},500);
 }
 if(intObserved===null||m.int1_observed_us>=intObserved||m.int1_rise_count<intCount){intCount=m.int1_rise_count;intObserved=m.int1_observed_us}
 if(Number.isInteger(state?.sleep_count))intWakeCount=state.sleep_count;
}
function shownMotion(){return motionSnapshot?.connected&&!motionSnapshot.stale&&performance.now()-motionReceived<300&&motionSnapshot.generation===snapshot.generation&&motionSnapshot.motion?.mode===state?.mode?motionSnapshot.motion:state}
let poseFiltered=null,poseSampleMs=null;
function updatePoseTarget(m){
 if(!m?.input_fresh)return;
 const g=decisionValues(m);
 if(!Array.isArray(g)||g.length!==3||!g.every(Number.isFinite))return;
 if(m.mode!=='real'){poseFiltered=null;poseSampleMs=null;setCubeTarget(g,true);return}
 const stamp=m.sample_ms??m.ms;
 if(!Number.isFinite(stamp))return;
 // Each measurement updates the filter once, regardless of HTTP/render rate.
 if(poseSampleMs!==null&&stamp===poseSampleMs)return;
 if(poseSampleMs===null||stamp<poseSampleMs||stamp-poseSampleMs>300){poseFiltered=[...g]}
 else{
  const alpha=1-Math.exp(-(stamp-poseSampleMs)/100);
  poseFiltered=poseFiltered.map((v,i)=>v+alpha*(g[i]-v));
 }
 poseSampleMs=stamp;
 // Hold through the near-zero midpoint of a 180-degree turn; quaternion
 // interpolation handles the subsequent direction change without NaNs.
 if(Math.hypot(...poseFiltered)>.1)setCubeTarget(poseFiltered,false,Math.PI/180);
}
function updateIndicators(){
 const m=shownMotion(),valid=!!(snapshot.connected&&!snapshot.stale&&m?.mode==='real'&&m.input_fresh&&motionSnapshot?.connected&&!motionSnapshot.stale&&performance.now()-motionReceived<300);
 updateIntPulse(m,valid);
 for(const el of document.querySelectorAll('.pose-target')){const active=valid&&m.stable_ms>=250&&Number(el.dataset.face)===m.face;el.classList.toggle('detected',active);el.setAttribute('aria-pressed',String(active))}
 for(const [id,on] of Object.entries({tap:valid&&m.tap_ms>0&&m.ms-m.tap_ms<450,shake:valid&&m.shake_ms>0&&m.ms-m.shake_ms<450,settled:valid&&m.settled,exit:valid&&state?.state==='Settings'})){$(id).classList.toggle('detected',!!on);$(id).setAttribute('aria-pressed',String(!!on))}
}
function renderMotion(){const m=shownMotion();if(!m)return;const cal=decisionValues(m);['x','y','z'].forEach((id,i)=>{$(id).textContent=Number(m.g[i]).toFixed(3);$('raw'+id).textContent=String(m.raw[i])+' raw';$('cal'+id).textContent=Number(cal[i]).toFixed(3)});$('normRaw').textContent=Math.hypot(...m.g).toFixed(3);$('normCal').textContent=Math.hypot(...cal).toFixed(3)}
async function pollMotion(){if(motionPolling)return;motionPolling=true;try{motionSnapshot=await api('/api/motion');motionReceived=performance.now();const m=shownMotion();if(m===motionSnapshot.motion&&m.input_fresh&&snapshot.connected){renderMotion();updateIndicators();if(!drag&&!pendingVector)updatePoseTarget(m)}}catch{motionSnapshot=null}finally{motionPolling=false}}
let cubeQ=null,cubeTarget=null,cubeNeedsDraw=true,lastCubeTime=0;
const icon=name=>`<svg aria-hidden="true"><use href="/icons.svg#${name}"/></svg>`;
for(const [key,label] of Object.entries(states)){
 const span=document.createElement('span');span.textContent=label;span.dataset.state=key;span.title=key;$('states').append(span);
}
for(let i=1;i<=6;i++){const span=document.createElement('span');span.textContent=names[i];span.dataset.face=i;$('faceChips').append(span)}
const targetVectors=[[0,0,1],[0,0,-1],[0,1,0],[-1,0,0],[0,-1,0],[1,0,0]];
const targetNames=['屏幕朝上','屏幕朝下','侧面 1','侧面 2','侧面 3','侧面 4'];
targetNames.forEach((name,i)=>{
 const b=document.createElement('button');b.className='pose-target';b.dataset.face=[5,6,1,2,3,4][i];b.innerHTML=icon(i<2?'box':'rotate-3d');
 const label=document.createElement('span');label.textContent=name;b.append(label);
 b.title=`将${name.replace('朝上','面').replace('朝下','背面')}翻到上方`;b.setAttribute('aria-label',name);
 b.onclick=()=>sendVector([...targetVectors[i]]);$('rotations').append(b);
});
function rotateVector(v,axis,a){const o=[...v],b=(axis+1)%3,c=(axis+2)%3;o[b]=v[b]*Math.cos(a)-v[c]*Math.sin(a);o[c]=v[b]*Math.sin(a)+v[c]*Math.cos(a);return o.map(n=>Math.abs(n)<1e-8?0:n)}
function notify(text){$('toast').textContent=text;$('toast').classList.add('show');clearTimeout(notify.timer);notify.timer=setTimeout(()=>$('toast').classList.remove('show'),3500)}
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||'请求失败');return d}
async function command(body){if(busy)return false;busy=true;controls();try{await api('/api/command',body);return true}catch(e){notify(e.message);return false}finally{busy=false;controls()}}
async function sendVector(v){
 if(busy)return;
 if(v.some(n=>!Number.isFinite(n)||Math.abs(n)>8)){notify('XYZ范围为 −8 至 8 g');return}
 pendingVector=[...v];setCubeTarget(v,true);drawCube();
 if(await command({cmd:'vector',value:v})){vector=[...v];vectorSentAt=performance.now();['gx','gy','gz'].forEach((id,i)=>$(id).value=v[i].toFixed(3))}
 else{pendingVector=null;setCubeTarget(decisionValues(shownMotion()),true);drawCube()}
}
async function ports(){try{const d=await api('/api/ports'),old=$('port').value;$('port').replaceChildren(new Option('选择串口',''),...d.ports.map(p=>new Option(p,p)));if(d.ports.includes(old))$('port').value=old;else if(d.ports.length===1)$('port').value=d.ports[0]}catch(e){notify(e.message)}}
$('ports').onclick=ports;
$('dataSource').onclick=()=>{calibratedSource=!calibratedSource;update();};
$('connect').onclick=async()=>{if(busy)return;busy=true;controls();try{await api(snapshot.connected?'/api/disconnect':'/api/connect',snapshot.connected?{}:{port:$('port').value})}catch(e){notify(e.message)}finally{busy=false;await poll();controls()}};
for(const mode of ['real','sim'])$(mode).onclick=()=>command({cmd:'mode',value:mode});
$('reset').onclick=()=>command({cmd:'reset'});
$('clock').onclick=()=>command({cmd:'clock',epoch:Math.floor(Date.now()/1000)});
$('bindUp').onclick=()=>command({cmd:'bind',value:'up'});
$('bindRead').onclick=()=>command({cmd:'bind',value:'reading'});
for(const action of ['tap','shake','settled','exit'])$(action).onclick=()=>command({cmd:'action',value:action});
$('inject').onclick=()=>sendVector(['gx','gy','gz'].map(id=>Number($(id).value)));
$('soundVolume').oninput=()=>{volumeDirty=true;pendingVolume=null;$('soundVolumeValue').textContent=`${$('soundVolume').value}%`};
$('soundVolume').onchange=async()=>{
 const volume=Math.min(100,Math.max(1,Math.round(Number($('soundVolume').value))));
 pendingVolume=volume;
 if(await command({cmd:'sound',volume}))notify('音量已保存到设备');
 else{volumeDirty=false;pendingVolume=null}
};
const parameterFields={screenOffSeconds:'screen_off_seconds',oledHz:'oled_hz',mirrorHz:'mirror_hz',tapThreshold:'tap_threshold_mg',intThreshold:'int_threshold_mg'};
function showTapThreshold(){$('intThresholdValue').textContent=`INT 阈值 ${(Number($('intThreshold').value)/1000).toFixed(3)} g`;$('tapThresholdValue').textContent=`触发阈值 ${(Number($('tapThreshold').value)/1000).toFixed(2)} g`}
function clampParameter(id){
 const input=$(id),number=Number(input.value),fallback=state?.[parameterFields[id]]??Number(input.min);
 const value=input.value.trim()!==''&&Number.isFinite(number)?Math.round(number):fallback;
 const step=Number(input.step)||1,min=Number(input.min);
 input.value=Math.min(Number(input.max),Math.max(min,min+Math.round((value-min)/step)*step));
 return Number(input.value);
}
for(const id of Object.keys(parameterFields)){
 $(id).oninput=()=>{parametersDirty=true;pendingParameters=null;showTapThreshold()};
 $(id).onchange=()=>{parametersDirty=true;pendingParameters=null;clampParameter(id)};
}
$('applyParameters').onclick=async()=>{
 const values={screen_off_seconds:clampParameter('screenOffSeconds'),oled_hz:clampParameter('oledHz'),mirror_hz:clampParameter('mirrorHz'),tap_threshold_mg:clampParameter('tapThreshold'),int_threshold_mg:clampParameter('intThreshold')};
 parametersDirty=true;pendingParameters=values;
 if(await command({cmd:'rates',oled:values.oled_hz,mirror:values.mirror_hz,screen_off_seconds:values.screen_off_seconds,tap_threshold_mg:values.tap_threshold_mg,int_threshold_mg:values.int_threshold_mg}))notify('参数已保存到设备');
 else pendingParameters=null;
};
$('export').onclick=()=>{const blob=new Blob([JSON.stringify({exported:new Date().toISOString(),calibration,data_source:calibratedSource?'calibrated':'raw',snapshot,rows:rows.map(r=>({...r,...(r.mode==='real'?{calibrated_g:decisionValues(r)}:{})}))},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='fliptick-lab-'+new Date().toISOString().replace(/[:.]/g,'-')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
function controls(){
 const ready=snapshot.connected&&!snapshot.sleeping&&!snapshot.stale&&!!state;
 $('connect').disabled=busy;$('ports').disabled=busy;$('port').disabled=busy||snapshot.connected;
 for(const id of ['real','sim','reset','clock'])$(id).disabled=busy||!ready;
 // Keep recovery settings usable while telemetry is late.
 for(const id of ['applyParameters',...Object.keys(parameterFields)])$(id).disabled=busy||recordingActive||!snapshot.connected||snapshot.sleeping||snapshot.recovering||!parametersLoaded;
 $('soundVolume').disabled=busy||recordingActive||!snapshot.connected||snapshot.sleeping||snapshot.recovering||!Number.isInteger(state?.sound_volume);
 for(const el of [...document.querySelectorAll('.pose-target'),...['tap','shake','settled','exit','inject','gx','gy','gz'].map($)])el.disabled=busy||!ready||state?.mode!=='sim';
 $('bindUp').disabled=busy||recordingActive||!ready||state?.mode!=='real'||!state?.sensor_fresh;
 $('bindRead').disabled=$('bindUp').disabled||!state?.bound_up;
}
const signedAxis=n=>n?`${n>0?'+':'−'}${axes[Math.abs(n)-1]}`:'—';
function update(){
 state=snapshot.state;const ready=snapshot.connected&&!snapshot.stale;
 document.body.classList.toggle('stale',!ready);
 $('connectionState').textContent=snapshot.connected?(snapshot.sleeping?'浅睡中':snapshot.recovering?'自动恢复中':snapshot.stale?'等待数据':'已连接'):'未连接';
 $('mcuSleep').textContent=snapshot.sleeping?'MCU 浅睡':snapshot.recovering?'MCU 等待回应':state?`MCU 运行 · 醒${state.sleep_count??0}次`:'MCU —';
 $('mcuSleep').title=state?`计时空闲 ${state.countdown_sleep_idle_seconds??'—'} 秒进入浅睡；最近睡眠 ${((state.sleep_duration_us??0)/1e6).toFixed(3)} 秒，唤醒原因 ${state.wake_cause===7?'GPIO':state.wake_cause===4?'定时器':state.wake_cause??'—'}，返回码 ${state.sleep_error??'—'}；未代表电流验收`:'等待设备状态';
 $('connect').classList.toggle('primary',!snapshot.connected);
 $('timerKind').textContent=state?(state.short_timers?'短时测试':'正常时长'):'—';
 for(const mode of ['real','sim'])$(mode).classList.toggle('selected',state?.mode===mode);
 $('modeLabel').textContent=state?(state.mode==='real'?'传感器输入':'网页输入'):'—';
 $('source').textContent=state?(state.mode==='real'?'SC7A20H':'模拟XYZ'):'—';
 const intReady=ready&&state?.mode==='real'&&state?.int1_configured===true;
 $('intStatus').textContent=intReady?`INT1 ${state.int1_level?'H':'L'} · ↑${state.int1_rise_count} ↓${state.int1_fall_count}`:!ready?'INT1 —':state?.mode==='sim'?'INT1 模拟不采集':state?.int1_configured===false?'INT1 未就绪':'INT1 需更新固件';
 $('intStatus').title=intReady?`GPIO1 · 运动阈值 ${state.int1_threshold_mg} mg · ${state.int1_odr_hz} Hz · 非锁存；计数自开机累计，录制和导出保留边沿时间。INT不等同于已识别轻拍或已验证睡眠唤醒。`:'实物模式记录INT1；模拟及旧录制缺失值不按0处理';
 $('poseStatus').textContent=!ready?'等待输入':!state.input_fresh?'输入中断':!state.bound_reading?'待绑定':state.stable_ms>=250?'稳定':'运动中';
 $('binding').textContent=state?`${signedAxis(state.bound_up)} / ${signedAxis(state.bound_reading)}`:'— / —';
 $('binding').title='屏幕朝上轴 / 正向阅读时的朝上轴';
 $('candidate').textContent=names[state?.candidate||0];$('stable').textContent=names[state?.face||0];
 $('stableTime').textContent=state?`${Math.floor(state.stable_ms)} ms`:'— ms';
 $('armed').textContent=state?(state.armed?'可接受摇晃':'等待静稳'):'—';
 for(const el of $('faceChips').children)el.classList.toggle('active',ready&&Number(el.dataset.face)===state?.face);
 for(const el of $('states').children)el.classList.toggle('active',ready&&el.dataset.state===state?.state);
 if(ready&&state) {
  if(lastBoardMs!==null&&state.ms<lastBoardMs){parametersLoaded=false;parametersDirty=false;pendingParameters=null;volumeDirty=false;pendingVolume=null}
  lastBoardMs=state.ms;
  if(!parametersLoaded&&Object.values(parameterFields).every(key=>Number.isInteger(state[key]))) {
   for(const [id,key] of Object.entries(parameterFields))$(id).value=state[key];
   parametersLoaded=true;
  }
 }
 if(state){
  if(state.mode!=='sim')pendingVector=null;
  if(pendingVector&&state.g.every((v,i)=>Math.abs(v-pendingVector[i])<.002))pendingVector=null;
  if(pendingParameters&&Object.entries(pendingParameters).every(([key,value])=>state[key]===value)){pendingParameters=null;parametersDirty=false}
  if(!parametersDirty)for(const [id,key] of Object.entries(parameterFields))if(document.activeElement!==$(id)&&Number.isInteger(state[key]))$(id).value=state[key];
  showTapThreshold();
  if(pendingVolume===state.sound_volume){volumeDirty=false;pendingVolume=null}
  if(!volumeDirty&&Number.isInteger(state.sound_volume))$('soundVolume').value=state.sound_volume;
  $('soundVolumeValue').textContent=`${$('soundVolume').value}%`;
  $('soundState').textContent=typeof state.alarm_enabled==='boolean'?(state.alarm_enabled?'响铃':'静音'):'等待声音参数';
  if(state.sound_storage_error)$('soundState').textContent+=' · 保存失败';
  $('screenOffCurrent').textContent=Number.isInteger(state.screen_off_seconds)?`当前 ${state.screen_off_seconds} 秒`:'等待板端参数';
  const seconds=Math.ceil(state.remaining_ms/1000);$('remaining').textContent=['Ready','Countdown','Paused'].includes(state.state)?`${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`:states[state.state];
  $('readyTime').textContent=state.state==='Ready'?`${Math.ceil(state.ready_ms/1000)} s`:'';
  renderMotion();
  if(!busy&&!drag&&!pendingVector&&state.mode==='sim'&&performance.now()-vectorSentAt>1000)vector=[...state.g];
 }
 $('rawLabel').textContent=state?.mode==='sim'?'模拟输入':'原始';
 $('calibratedReadings').hidden=state?.mode==='sim';

 $('dataSource').disabled=state?.mode==='sim';$('dataSource').setAttribute('aria-pressed',String(calibratedSource));$('dataSource').querySelector('span').textContent=calibratedSource?'校准曲线':'原始曲线';
 $('sensorHealth').textContent=state?`SC7 ${state.sensor_ok?Number(state.sample_hz).toFixed(1)+' Hz':'未就绪'}`:'SC7 — Hz';
 $('oledHealth').textContent=state?`OLED ${!state.oled_ok?'未就绪':state.oled_frame_valid===false?'通信异常':Number(state.frame_hz).toFixed(1)+' fps'}`:'OLED — fps';
 $('errors').textContent=state?(Number.isInteger(state.oled_errors)?`I²C OLED ${state.oled_errors} / 传感器 ${state.sensor_errors}`:`I²C ${state.i2c_errors}`):'I²C —';
 $('age').textContent=snapshot.age==null?'— ms':`${Math.round(snapshot.age*1000)} ms`;
 const frame=snapshot.frame;
 const invalidFrame=state?.oled_frame_valid===false;
 $('oled').classList.toggle('frame-invalid',invalidFrame);
 $('screenStatus').textContent=!ready?'等待板端画面':!state.oled_ok?'OLED未就绪':invalidFrame?'OLED通信异常 · 旧画面':frame?.age>2?'回传过期':!frame?'等待画面':frame.on?'板端镜像':'息屏';
 if(frame){
  const signature=frame.pixels+frame.on+frame.rotation;
  if(signature!==lastPixels){lastPixels=signature;paintFrame(frame)}
 }
 const events=snapshot.events||[],signature=events.length?events.at(-1).id:0;
 if(signature!==lastEvents){lastEvents=signature;$('events').replaceChildren(...events.slice(-70).reverse().map(e=>{const li=document.createElement('li');li.className=e.kind;const time=document.createElement('time');time.textContent=new Date(e.time*1000).toLocaleTimeString('zh-CN',{hour12:false,timeZone:'Asia/Shanghai'});const text=document.createElement('span');text.textContent=e.text;li.append(time,text);return li}))}
 controls();updateIndicators();
 if(!cubeQ&&state?.g)setCubeTarget(decisionValues(shownMotion()),true);
 if(ready&&state?.input_fresh!==false){
  if(!drag&&!pendingVector)updatePoseTarget(shownMotion());
 }else if(cubeQ)cubeTarget=[...cubeQ]; // Hold the last shown pose when input stops.
 cubeNeedsDraw=true;drawChart();
}
function paintFrame(frame){
 const ctx=$('oled').getContext('2d'),image=ctx.createImageData(128,64);
 for(let y=0;y<64;y++)for(let x=0;x<128;x++){
  const byte=parseInt(frame.pixels.slice((Math.floor(y/8)*128+x)*2,(Math.floor(y/8)*128+x)*2+2),16);
  const lit=frame.on&&((byte>>(y%8))&1),i=(y*128+x)*4;
  image.data.set(lit?[222,241,229,255]:[17,27,32,255],i);
 }
 ctx.putImageData(image,0,0);$('oled').style.transform=`rotate(${-90*frame.rotation}deg)`;
 document.querySelector('.screen-panel').classList.toggle('portrait',frame.rotation%2===1);
}
function canvasSize(canvas){
 const rect=canvas.getBoundingClientRect(),dpr=devicePixelRatio||1,w=rect.width,h=rect.height;
 const width=Math.round(w*dpr),height=Math.round(h*dpr);
 if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height}
 const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);return {ctx,w,h};
}
function unit(v){const n=Math.hypot(...v);return n>1e-6?v.map(x=>x/n):[0,0,1]}
function cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
function multiplyQuaternion(a,b){
 return [a[0]*b[0]-a[1]*b[1]-a[2]*b[2]-a[3]*b[3],
  a[0]*b[1]+a[1]*b[0]+a[2]*b[3]-a[3]*b[2],
  a[0]*b[2]-a[1]*b[3]+a[2]*b[0]+a[3]*b[1],
  a[0]*b[3]+a[1]*b[2]-a[2]*b[1]+a[3]*b[0]];
}
// Transport the previous pose by the smallest gravity correction. Gravity
// cannot measure heading; rebuilding a fixed-reference pose near -Z made
// tiny XY noise choose a very different 180-degree rotation axis each time.
function gravityQuaternion(g,previous=null){
 if(!g||g.length!==3||g.some(v=>!Number.isFinite(v))||Math.hypot(...g)<1e-6)return null;
 const a=unit(g);
 // Start in the nearer hemisphere, so even a first sample near -Z is safe.
 const base=previous||(a[2]<0?[0,1,0,0]:[1,0,0,0]);
 const world=unit(rotateQuaternion(base,a));
 const sine=Math.hypot(world[0],world[1]),cosine=Math.max(-1,Math.min(1,world[2]));
 let correction;
 if(sine<1e-12){
  // An isolated exact reversal has no measured turn axis. Pick a repeatable
  // half-turn; animation interpolation still follows a continuous arc.
  correction=cosine<0?[0,1,0,0]:[1,0,0,0];
 }else{
  const half=Math.atan2(sine,cosine)/2,scale=Math.sin(half)/sine;
  correction=[Math.cos(half),world[1]*scale,-world[0]*scale,0];
 }
 const q=multiplyQuaternion(correction,base),n=Math.hypot(...q);
 return q.map(v=>v/n);
}
function rotateQuaternion(q,p){
 const v=q.slice(1),t=cross(v,p).map(n=>2*n),u=cross(v,t);
 return p.map((n,i)=>n+q[0]*t[i]+u[i]);
}
function interpolateQuaternion(a,b,t){
 let dot=a.reduce((s,v,i)=>s+v*b[i],0);
 if(dot<0){b=b.map(v=>-v);dot=-dot}
 dot=Math.min(1,Math.max(0,dot));
 if(dot>1-1e-8)return [...b];
 const angle=Math.acos(dot),den=Math.sin(angle);
 const q=a.map((v,i)=>(v*Math.sin((1-t)*angle)+b[i]*Math.sin(t*angle))/den);
 const n=Math.hypot(...q);return q.map(v=>v/n);
}
function setCubeTarget(g,immediate=false,deadband=0){
 if(deadband&&cubeTarget&&Array.isArray(g)&&g.length===3&&g.every(Number.isFinite)&&Math.hypot(...g)>1e-6){
  const world=rotateQuaternion(cubeTarget,unit(g));
  // Compare with the last accepted pose, so slow intentional tilts accumulate.
  if(Math.atan2(Math.hypot(world[0],world[1]),world[2])<=deadband)return;
 }
 const q=gravityQuaternion(g,cubeTarget);if(!q)return;
 cubeTarget=q;if(!cubeQ||immediate)cubeQ=[...q];cubeNeedsDraw=true;
}
function animateCube(now){
 requestAnimationFrame(animateCube);
 if(document.hidden){lastCubeTime=0;return}
 if(lastCubeTime&&now-lastCubeTime<16)return;
 const dt=lastCubeTime?Math.min(.05,(now-lastCubeTime)/1000):0;
 lastCubeTime=now;
 if(cubeQ&&cubeTarget&&snapshot.connected&&!snapshot.stale&&state?.input_fresh!==false){
  const next=interpolateQuaternion(cubeQ,cubeTarget,1-Math.exp(-dt/.08));
  if(next.some((v,i)=>Math.abs(v-cubeQ[i])>1e-7)){cubeQ=next;cubeNeedsDraw=true}
 }
 if(cubeNeedsDraw)drawCube();
}
// Ray/box intersection in sensor coordinates, matching the Motion Lab viewer.
function cubeOccludes(point,camera){
 let near=0,far=1;
 for(let i=0;i<3;i++){
  const direction=camera[i]-point[i];
  if(Math.abs(direction)<1e-8){if(Math.abs(point[i])>1)return false;continue}
  let a=(-1-point[i])/direction,b=(1-point[i])/direction;
  if(a>b)[a,b]=[b,a];near=Math.max(near,a);far=Math.min(far,b);
  if(near>=far)return false;
 }
 return far>1e-5&&near<1-1e-5;
}
function drawCube(){
 const {ctx,w,h}=canvasSize($('cube')),q=cubeQ||gravityQuaternion([.3,.2,1]),size=Math.min(w*.22,h*.28);
 cubeNeedsDraw=false;
 const points=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]];
 const transform=p=>rotateVector(rotateVector(rotateQuaternion(q,p),2,-.6),0,.85);
 const world=points.map(transform);
 const project=p=>[w/2+p[0]*size*(5/(5+p[1])),h/2-p[2]*size*(5/(5+p[1]))];
 const faceDefs=[{i:[0,3,2,1],a:-3},{i:[4,5,6,7],a:3},{i:[0,1,5,4],a:-2},{i:[3,7,6,2],a:2},{i:[0,4,7,3],a:-1},{i:[1,2,6,5],a:1}];
 faceDefs.sort((a,b)=>b.i.reduce((s,i)=>s+world[i][1],0)-a.i.reduce((s,i)=>s+world[i][1],0));
 hitFaces=[];ctx.lineJoin='round';
 for(const face of faceDefs){
  const corners=face.i.map(i=>project(world[i])),center=face.i.reduce((p,i)=>p.map((v,j)=>v+world[i][j]/4),[0,0,0]);
  ctx.beginPath();corners.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();
  const isScreen=face.a===(state?.bound_up||3),isBack=face.a===-(state?.bound_up||3);hitFaces.push({corners,axis:face.a});
  ctx.fillStyle=isScreen?'#d5e8df':isBack?'#f1effa':face.a>0?'#e7edf0':'#d8e1e6';ctx.fill();ctx.strokeStyle='#a9bbc5';ctx.lineWidth=1.3;ctx.stroke();
  const [x,y]=project(center);ctx.fillStyle=isScreen?'#40715d':isBack?'#8177ad':'#728994';ctx.font=`13px ${canvasFont}`;ctx.textAlign='center';ctx.fillText(isScreen?'屏幕':face.a===-(state?.bound_up||3)?'背面':faceLabel(face.a),x,y+4);
 }
 // Camera is (0,-5,0); inverse rotation is the transpose of its basis.
 const camera=[[1,0,0],[0,1,0],[0,0,1]].map(v=>-5*transform(v)[1]);
 const colors=['#df875d','#399e94','#7b79cf'];
 for(let axis=0;axis<3;axis++){
  const point=t=>{const p=[0,0,0];p[axis]=t;return p};
  const paths=[new Path2D(),new Path2D()],start=1.06,end=1.65;
  for(let i=0;i<32;i++){
   const a=start+(end-start)*i/32,b=start+(end-start)*(i+1)/32;
   const hidden=Number(cubeOccludes(point((a+b)/2),camera));
   paths[hidden].moveTo(...project(transform(point(a))));paths[hidden].lineTo(...project(transform(point(b))));
  }
  for(let hidden=0;hidden<2;hidden++){
   ctx.save();ctx.globalAlpha=hidden?.22:1;ctx.filter=hidden?'blur(0.5px)':'none';
   ctx.strokeStyle=colors[axis];ctx.lineWidth=1.8;ctx.stroke(paths[hidden]);ctx.restore();
  }
  const p=project(transform(point(end))),hidden=cubeOccludes(point(end),camera);
  ctx.save();ctx.globalAlpha=hidden?.22:1;ctx.filter=hidden?'blur(0.5px)':'none';ctx.fillStyle=colors[axis];
  ctx.beginPath();ctx.arc(...p,2.5,0,Math.PI*2);ctx.fill();ctx.font=`600 12px ${canvasFont}`;ctx.textAlign='left';
  ctx.fillText(axes[axis],p[0]+7,p[1]-7);ctx.restore();
 }
 ctx.fillStyle='#8a9ba5';ctx.font=`12px ${canvasFont}`;ctx.textAlign='left';ctx.fillText(state?.mode==='sim'?'拖动翻转 · 点选朝上面':'',20,h-16);
}
function drawChart(){
 const {ctx,w,h}=canvasSize($('chart'));ctx.strokeStyle='#edf1f3';ctx.lineWidth=1;
 for(let i=1;i<5;i++){const y=i*h/5;ctx.beginPath();ctx.moveTo(20,y);ctx.lineTo(w-20,y);ctx.stroke()}
 if(!rows.length){ctx.fillStyle='#9aabb5';ctx.font=`13px ${canvasFont}`;ctx.textAlign='center';ctx.fillText('等待数据',w/2,h/2);return}
 const end=rows.at(-1).ms,start=end-15000,visible=rows.filter(r=>r.ms>=start).map(r=>({...r,g:calibratedSource?decisionValues(r):r.g})),range=Math.max(1.3,...visible.flatMap(r=>r.g.map(Math.abs)));
 for(let a=0;a<3;a++){ctx.beginPath();ctx.strokeStyle=['#df875d','#399e94','#7b79cf'][a];ctx.lineWidth=1.5;visible.forEach((r,i)=>{const x=20+(w-40)*(r.ms-start)/15000,y=h/2-r.g[a]/range*(h/2-15);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});ctx.stroke()}
}
function faceLabel(axis){
 const up=state?.bound_up||3,read=state?.bound_reading||2;
 const u=[0,0,0],r=[0,0,0];u[Math.abs(up)-1]=Math.sign(up);r[Math.abs(read)-1]=Math.sign(read);
 const c=cross(u,r),ci=c.findIndex(x=>x!==0),side=(ci+1)*c[ci],index=[read,side,-read,-side].indexOf(axis);
 return index>=0?'面 '+(index+1):signedAxis(axis);
}
function inside(x,y,polygon){let hit=false;for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){
 const [xi,yi]=polygon[i],[xj,yj]=polygon[j];if(((yi>y)!==(yj>y))&&(x<(xj-xi)*(y-yi)/(yj-yi)+xi))hit=!hit;
}return hit}
$('cube').addEventListener('pointerdown',e=>{
 if(state?.mode!=='sim'||!snapshot.connected||snapshot.stale||busy)return;
 drag={x:e.clientX,y:e.clientY,base:unit(pendingVector||vector),moved:false};$('cube').setPointerCapture(e.pointerId);
});
$('cube').addEventListener('pointermove',e=>{
 if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
 if(Math.hypot(dx,dy)>5)drag.moved=true;
 if(drag.moved){dragVector=rotateVector(rotateVector(drag.base,0,-dy/90),1,-dx/90);setCubeTarget(dragVector,true);drawCube()}
});
$('cube').addEventListener('pointerup',e=>{
 if(!drag)return;let target=dragVector;
 if(!drag.moved){const box=$('cube').getBoundingClientRect(),face=[...hitFaces].reverse().find(f=>inside(e.clientX-box.left,e.clientY-box.top,f.corners));
  if(face){target=[0,0,0];target[Math.abs(face.axis)-1]=Math.sign(face.axis)}
 }
 drag=null;dragVector=null;if(target)sendVector(target);drawCube();
});
$('cube').addEventListener('pointercancel',()=>{drag=null;dragVector=null;setCubeTarget(pendingVector||decisionValues(state),true);drawCube()});
window.addEventListener('resize',()=>{drawCube();drawChart()});
let polling=false;
async function poll(){if(polling)return;polling=true;try{const next=await api(`/api/state?after=${cursor}`);if(next.generation!==generation){generation=next.generation;volumeDirty=false;pendingVolume=null;motionSnapshot=null;poseFiltered=null;poseSampleMs=null;cubeQ=null;cubeTarget=null;drag=null;dragVector=null;rows=[];cursor=0;lastPixels='';lastEvents='';vector=[0,0,1];pendingVector=null;parametersDirty=false;pendingParameters=null;parametersLoaded=false;lastBoardMs=null;$('oled').getContext('2d').clearRect(0,0,128,64)}snapshot=next;for(const r of next.rows||[]){if(r.id>cursor){rows.push(r);cursor=r.id}}rows=rows.slice(-600);update()}catch{pendingVector=null;snapshot={...snapshot,connected:false,stale:true};update()}finally{polling=false}}
document.addEventListener('visibilitychange',()=>{lastCubeTime=0;cubeNeedsDraw=true});
requestAnimationFrame(animateCube);
await ports();await poll();setInterval(poll,200);await pollMotion();setInterval(pollMotion,40);

initRecording({getDevice:()=>({snapshot,state,busy}),notify,onActive:active=>{recordingActive=active;controls()}});
