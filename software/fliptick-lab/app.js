const $=id=>document.getElementById(id);
const names=['—','面 1','面 2','面 3','面 4','朝上','朝下'];
const states={Clock:'时钟',Ready:'确认',Countdown:'计时',Paused:'暂停',Alarm:'完成',Settings:'设置'};
const axes=['X','Y','Z'];
const calibration={source:'20261201_224944_6797c87d',bias:[-.01171875,.126953125,.138671875],scale:[1,.994140625,.994140625]};
const calibratedValues=g=>g.map((v,i)=>(v-calibration.bias[i])/calibration.scale[i]);
let calibratedSource=false;
let snapshot={},state=null,cursor=0,generation=-1,rows=[],busy=false,vector=[0,0,1],lastEvents='',lastPixels='',drag=null,dragVector=null,hitFaces=[],vectorSentAt=0;
const icon=name=>`<svg aria-hidden="true"><use href="/icons.svg#${name}"/></svg>`;
for(const [key,label] of Object.entries(states)){
 const span=document.createElement('span');span.textContent=label;span.dataset.state=key;span.title=key;$('states').append(span);
}
for(let i=1;i<=6;i++){const span=document.createElement('span');span.textContent=names[i];span.dataset.face=i;$('faceChips').append(span)}
const targetVectors=[[0,0,1],[0,0,-1],[0,1,0],[-1,0,0],[0,-1,0],[1,0,0]];
const targetNames=['屏幕朝上','屏幕朝下','侧面 1','侧面 2','侧面 3','侧面 4'];
targetNames.forEach((name,i)=>{
 const b=document.createElement('button');b.className='pose-target';b.innerHTML=icon(i<2?'box':'rotate-3d');
 const label=document.createElement('span');label.textContent=name;b.append(label);
 b.title=`将${name.replace('朝上','面').replace('朝下','背面')}翻到上方`;b.setAttribute('aria-label',name);
 b.onclick=()=>sendVector([...targetVectors[i]]);$('rotations').append(b);
});
function rotateVector(v,axis,a){const o=[...v],b=(axis+1)%3,c=(axis+2)%3;o[b]=v[b]*Math.cos(a)-v[c]*Math.sin(a);o[c]=v[b]*Math.sin(a)+v[c]*Math.cos(a);return o.map(n=>Math.abs(n)<1e-8?0:n)}
function notify(text){$('toast').textContent=text;$('toast').classList.add('show');clearTimeout(notify.timer);notify.timer=setTimeout(()=>$('toast').classList.remove('show'),3500)}
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||'请求失败');return d}
async function command(body){if(busy)return false;busy=true;controls();try{await api('/api/command',body);return true}catch(e){notify(e.message);return false}finally{busy=false;controls()}}
async function sendVector(v){if(v.some(n=>!Number.isFinite(n)||Math.abs(n)>8)){notify('XYZ范围为 −8 至 8 g');return}if(await command({cmd:'vector',value:v})){vector=v;vectorSentAt=performance.now();['gx','gy','gz'].forEach((id,i)=>$(id).value=v[i].toFixed(3))}}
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
$('rates').onclick=()=>command({cmd:'rates',oled:Number($('oledHz').value),mirror:Number($('mirrorHz').value)});
$('export').onclick=()=>{const blob=new Blob([JSON.stringify({exported:new Date().toISOString(),calibration,data_source:calibratedSource?'calibrated':'raw',snapshot,rows:rows.map(r=>({...r,...(r.mode==='real'?{calibrated_g:calibratedValues(r.g)}:{})}))},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='fliptick-lab-'+new Date().toISOString().replace(/[:.]/g,'-')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
function controls(){
 const ready=snapshot.connected&&!snapshot.stale&&!!state;
 $('connect').disabled=busy;$('ports').disabled=busy;$('port').disabled=busy||snapshot.connected;
 for(const id of ['real','sim','reset','clock','rates'])$(id).disabled=busy||!ready;
 for(const el of [...document.querySelectorAll('.pose-target'),...['tap','shake','settled','exit','inject','gx','gy','gz'].map($)])el.disabled=busy||!ready||state?.mode!=='sim';
 $('bindUp').disabled=busy||!ready||state?.mode!=='real'||!state?.sensor_fresh;
 $('bindRead').disabled=$('bindUp').disabled||!state?.bound_up;
}
const signedAxis=n=>n?`${n>0?'+':'−'}${axes[Math.abs(n)-1]}`:'—';
function update(){
 state=snapshot.state;const ready=snapshot.connected&&!snapshot.stale;
 document.body.classList.toggle('stale',!ready);
 $('connectionState').textContent=snapshot.connected?(snapshot.stale?'等待数据':'已连接'):'未连接';
 $('connect').classList.toggle('primary',!snapshot.connected);
 $('timerKind').textContent=state?(state.short_timers?'短时测试':'正常时长'):'—';
 for(const mode of ['real','sim'])$(mode).classList.toggle('selected',state?.mode===mode);
 $('modeLabel').textContent=state?(state.mode==='real'?'传感器输入':'网页输入'):'—';
 $('source').textContent=state?(state.mode==='real'?'SC7A20H':'模拟XYZ'):'—';
 $('poseStatus').textContent=!ready?'等待输入':!state.input_fresh?'输入中断':!state.bound_reading?'待绑定':state.stable_ms>=250?'稳定':'运动中';
 $('binding').textContent=state?`${signedAxis(state.bound_up)} / ${signedAxis(state.bound_reading)}`:'— / —';
 $('binding').title='屏幕朝上轴 / 正向阅读时的朝上轴';
 $('candidate').textContent=names[state?.candidate||0];$('stable').textContent=names[state?.face||0];
 $('stableTime').textContent=state?`${Math.floor(state.stable_ms)} ms`:'— ms';
 $('armed').textContent=state?(state.armed?'可接受摇晃':'等待静稳'):'—';
 for(const el of $('faceChips').children)el.classList.toggle('active',ready&&Number(el.dataset.face)===state?.face);
 for(const el of $('states').children)el.classList.toggle('active',ready&&el.dataset.state===state?.state);
 if(state){
  const seconds=Math.ceil(state.remaining_ms/1000);$('remaining').textContent=['Ready','Countdown','Paused'].includes(state.state)?`${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`:states[state.state];
  $('readyTime').textContent=state.state==='Ready'?`${Math.ceil(state.ready_ms/1000)} s`:'';
  const calibrated=calibratedValues(state.g);
  ['x','y','z'].forEach((id,i)=>{$(id).textContent=Number(state.g[i]).toFixed(3);$('raw'+id).textContent=String(state.raw[i])+' raw';$('cal'+id).textContent=Number(calibrated[i]).toFixed(3)});
  $('normRaw').textContent=Math.hypot(...state.g).toFixed(3);$('normCal').textContent=Math.hypot(...calibrated).toFixed(3);
  if(!busy&&!drag&&state.mode==='sim'&&performance.now()-vectorSentAt>1000)vector=[...state.g];
  if(!['oledHz','mirrorHz'].includes(document.activeElement?.id)){$('oledHz').value=state.oled_hz;$('mirrorHz').value=state.mirror_hz}
 }
 $('rawLabel').textContent=state?.mode==='sim'?'模拟输入':'原始';
 $('calibratedReadings').hidden=state?.mode==='sim';
 if(state?.mode==='sim')calibratedSource=false;
 $('dataSource').disabled=state?.mode==='sim';$('dataSource').setAttribute('aria-pressed',String(calibratedSource));$('dataSource').querySelector('span').textContent=calibratedSource?'校准曲线':'原始曲线';
 $('sensorHealth').textContent=state?`SC7 ${state.sensor_ok?Number(state.sample_hz).toFixed(1)+' Hz':'未就绪'}`:'SC7 — Hz';
 $('oledHealth').textContent=state?`OLED ${state.oled_ok?Number(state.frame_hz).toFixed(1)+' fps':'未就绪'}`:'OLED — fps';
 $('errors').textContent=state?`I²C ${state.i2c_errors}`:'I²C —';
 $('age').textContent=snapshot.age==null?'— ms':`${Math.round(snapshot.age*1000)} ms`;
 const frame=snapshot.frame;
 $('screenStatus').textContent=!ready?'等待板端画面':!state.oled_ok?'OLED未就绪':frame?.age>2?'画面过期':!frame?'等待画面':frame.on?'板端镜像':'息屏';
 if(frame){
  const signature=frame.pixels+frame.on+frame.rotation;
  if(signature!==lastPixels){lastPixels=signature;paintFrame(frame)}
 }
 const events=snapshot.events||[],signature=events.length?events.at(-1).id:0;
 if(signature!==lastEvents){lastEvents=signature;$('events').replaceChildren(...events.slice(-70).reverse().map(e=>{const li=document.createElement('li');li.className=e.kind;const time=document.createElement('time');time.textContent=new Date(e.time*1000).toLocaleTimeString('zh-CN',{hour12:false});const text=document.createElement('span');text.textContent=e.text;li.append(time,text);return li}))}
 controls();drawCube();drawChart();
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
function canvasSize(canvas){const rect=canvas.getBoundingClientRect(),dpr=devicePixelRatio||1,w=rect.width,h=rect.height;canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);return {ctx,w,h}}
function unit(v){const n=Math.hypot(...v);return n>1e-6?v.map(x=>x/n):[0,0,1]}
function cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
function gravityRotation(p,g){
 const a=unit(g),b=[0,0,1],c=a[2],axis=cross(a,b);
 if(c<-.9999)return [p[0],-p[1],-p[2]];
 const t=cross(axis,p),u=cross(axis,t);return p.map((x,i)=>x+t[i]+u[i]/(1+c));
}
function drawCube(){
 const {ctx,w,h}=canvasSize($('cube')),g=dragVector||state?.g||[.3,.2,1],size=Math.min(w*.22,h*.28);
 const points=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]];
 const world=points.map(p=>{let q=gravityRotation(p,g);q=rotateVector(q,2,-.6);q=rotateVector(q,0,.85);return q});
 const project=p=>[w/2+p[0]*size*(5/(5+p[1])),h/2-p[2]*size*(5/(5+p[1]))];
 const faceDefs=[{i:[0,3,2,1],a:-3},{i:[4,5,6,7],a:3},{i:[0,1,5,4],a:-2},{i:[3,7,6,2],a:2},{i:[0,4,7,3],a:-1},{i:[1,2,6,5],a:1}];
 faceDefs.sort((a,b)=>b.i.reduce((s,i)=>s+world[i][1],0)-a.i.reduce((s,i)=>s+world[i][1],0));
 hitFaces=[];ctx.lineJoin='round';
 for(const face of faceDefs){
  const corners=face.i.map(i=>project(world[i])),center=face.i.reduce((p,i)=>p.map((v,j)=>v+world[i][j]/4),[0,0,0]);
  ctx.beginPath();corners.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();
  const isScreen=face.a===(state?.bound_up||3);hitFaces.push({corners,axis:face.a});
  ctx.fillStyle=isScreen?'#d5e8df':face.a>0?'#e7edf0':'#d8e1e6';ctx.fill();ctx.strokeStyle='#a9bbc5';ctx.lineWidth=1.3;ctx.stroke();
  const [x,y]=project(center);ctx.fillStyle=isScreen?'#40715d':'#728994';ctx.font='13px Segoe UI';ctx.textAlign='center';ctx.fillText(isScreen?'屏幕':face.a===-(state?.bound_up||3)?'背面':faceLabel(face.a),x,y+4);
 }
 ctx.fillStyle='#8a9ba5';ctx.font='12px Segoe UI';ctx.textAlign='left';ctx.fillText(state?.mode==='sim'?'拖动翻转 · 点选朝上面':'',20,h-16);
}
function drawChart(){
 const {ctx,w,h}=canvasSize($('chart'));ctx.strokeStyle='#edf1f3';ctx.lineWidth=1;
 for(let i=1;i<5;i++){const y=i*h/5;ctx.beginPath();ctx.moveTo(20,y);ctx.lineTo(w-20,y);ctx.stroke()}
 if(!rows.length){ctx.fillStyle='#9aabb5';ctx.font='13px Segoe UI';ctx.textAlign='center';ctx.fillText('等待数据',w/2,h/2);return}
 const end=rows.at(-1).ms,start=end-15000,visible=rows.filter(r=>r.ms>=start).map(r=>({...r,g:calibratedSource?calibratedValues(r.g):r.g})),range=Math.max(1.3,...visible.flatMap(r=>r.g.map(Math.abs)));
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
 if(state?.mode!=='sim'||snapshot.stale||busy)return;
 drag={x:e.clientX,y:e.clientY,base:unit(vector),moved:false};$('cube').setPointerCapture(e.pointerId);
});
$('cube').addEventListener('pointermove',e=>{
 if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
 if(Math.hypot(dx,dy)>5)drag.moved=true;
 if(drag.moved){dragVector=rotateVector(rotateVector(drag.base,0,dy/90),1,dx/90);drawCube()}
});
$('cube').addEventListener('pointerup',e=>{
 if(!drag)return;let target=dragVector;
 if(!drag.moved){const box=$('cube').getBoundingClientRect(),face=[...hitFaces].reverse().find(f=>inside(e.clientX-box.left,e.clientY-box.top,f.corners));
  if(face){target=[0,0,0];target[Math.abs(face.axis)-1]=Math.sign(face.axis)}
 }
 drag=null;dragVector=null;if(target)sendVector(target);drawCube();
});
$('cube').addEventListener('pointercancel',()=>{drag=null;dragVector=null;drawCube()});
window.addEventListener('resize',()=>{drawCube();drawChart()});
let polling=false;
async function poll(){if(polling)return;polling=true;try{const next=await api(`/api/state?after=${cursor}`);if(next.generation!==generation){generation=next.generation;rows=[];cursor=0;lastPixels='';lastEvents='';vector=[0,0,1];$('oled').getContext('2d').clearRect(0,0,128,64)}snapshot=next;for(const r of next.rows||[]){if(r.id>cursor){rows.push(r);cursor=r.id}}rows=rows.slice(-600);update()}catch{snapshot={...snapshot,connected:false,stale:true};update()}finally{polling=false}}
await ports();await poll();setInterval(poll,200);
