import {TiltEstimator,DisplayPose,CurveFilter,rotate,dot,cross,unit,norm} from '/motion.mjs';
const $=id=>document.getElementById(id),colors=['#df875d','#399e94','#7b79cf'];
// Second six-face recording: 20261201_224944_6797c87d.
// per-axis (g - bias) / half-span; retains gravity and dynamic acceleration.
const calibration={bias:[-.01171875,.126953125,.138671875],scale:[1,.994140625,.994140625]};
const calibratedValues=g=>g.map((value,i)=>(value-calibration.bias[i])/calibration.scale[i]);
let motionThreshold=1.5;
try{const saved=Number(localStorage.getItem('fliptick.motionThreshold'));if(Number.isFinite(saved)&&saved>=.5&&saved<=4)motionThreshold=saved}catch{}
let data=[],cursor=0,generation=-1,estimator=new TiltEstimator(motionThreshold),latest=null,serverState={},paused=false,frozen=null,windowSeconds=15,split=false;
let pulseUntil=0,lastRises=null,cameraYaw=-.95,cameraElevation=.48,hoverX=null,drag=null,displayRate=0;
const cube=$('cube'),chart=$('chart');
const displayPose=new DisplayPose();
let curveFilter=new CurveFilter(),smoothCurves=true;
try{smoothCurves=localStorage.getItem('fliptick.smoothCurves')!=='off'}catch{}
$('smoothCurves').checked=smoothCurves;
$('smoothCurves').onchange=()=>{
 smoothCurves=$('smoothCurves').checked;
 try{localStorage.setItem('fliptick.smoothCurves',smoothCurves?'on':'off')}catch{}
};
let calibratedSource=false;
try{calibratedSource=localStorage.getItem('fliptick.dataSource')==='calibrated'}catch{}
const curveValues=row=>{const g=smoothCurves?row.plotG:row.g;return calibratedSource?calibratedValues(g):g};
function updateDataSource(){
 $('dataSource').textContent=calibratedSource?'⇄ 校准':'⇄ 原始';
 $('dataSource').setAttribute('aria-pressed',String(calibratedSource));
 $('dataSource').title='切换曲线和导出的数据来源；校准导出附加校准列，保留原值';
 $('download').title=`导出整段${calibratedSource?'校准':'原始'}数据 CSV（不含曲线平滑）`;
 $('chart').setAttribute('aria-label',`${calibratedSource?'校准':'原始'} X Y Z加速度随时间变化曲线`);
}
$('dataSource').onclick=()=>{calibratedSource=!calibratedSource;try{localStorage.setItem('fliptick.dataSource',calibratedSource?'calibrated':'raw')}catch{}updateDataSource()};
updateDataSource();
function updateMotionThreshold(){
 $('motionThreshold').value=String(motionThreshold);
 $('motionThreshold').style.setProperty('--position',`${(motionThreshold-.5)/3.5*100}%`);
 $('motionThresholdValue').textContent=`${motionThreshold.toFixed(1)}×`;
 $('motionThreshold').setAttribute('aria-valuetext',`${motionThreshold.toFixed(1)}倍，越大越不易触发运动`);
}
$('motionThreshold').oninput=()=>{
 motionThreshold=Number($('motionThreshold').value);estimator.thresholdScale=motionThreshold;
 try{localStorage.setItem('fliptick.motionThreshold',String(motionThreshold))}catch{}
 updateMotionThreshold();
};
updateMotionThreshold();
let recordingState={active:null,sessions:[]},selectedRecording='',requestedSelection='',recordBusy=false;
const noteTimers=new Map();
const reasonText={user:'已结束',disconnected:'连接中断',serial_closed:'串口中断',data_timeout:'数据中断',service_interrupted:'服务中断',write_error:'存储异常'};
function notify(text){$('toast').textContent=text;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),3000)}
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});const v=await r.json();if(!r.ok)throw Error(v.error||'请求失败');return v}
async function ports(){try{const v=await api('/api/ports'),current=$('port').value;$('port').replaceChildren(...v.ports.map(p=>new Option(p,p)));if(v.ports.includes(current))$('port').value=current;else if(v.ports.includes('COM7'))$('port').value='COM7'}catch{}}
$('connect').onclick=async()=>{const b=$('connect');b.disabled=true;try{if(serverState.connected)await api('/api/disconnect',{});else{await ports();await api('/api/connect',{port:$('port').value})}}catch(e){notify(e.message)}finally{b.disabled=false}};
$('resetView').onclick=()=>{cameraYaw=-.95;cameraElevation=.48};
$('layout').onclick=()=>{split=!split;$('layout').classList.toggle('active',split);$('layout').setAttribute('aria-pressed',String(split))};
$('pause').onclick=()=>{
 paused=!paused;frozen=paused?{data:data.slice(),latest,q:displayPose.q.slice(),angles:estimator.angles(),motion:estimator.motion,quality:estimator.quality}:null;
 $('pause').textContent=paused?'▷':'Ⅱ';$('pause').classList.toggle('active',paused);$('pause').setAttribute('aria-label',paused?'恢复显示':'暂停显示');
 $('liveText').textContent=paused?'PAUSED':'LIVE';
};
document.querySelectorAll('[data-window]').forEach(b=>b.onclick=()=>{windowSeconds=Number(b.dataset.window);document.querySelectorAll('[data-window]').forEach(x=>x.classList.toggle('active',x===b));$('windowText').textContent=`${windowSeconds}秒 · 自动量程`});
$('record').onclick=async()=>{
 if(recordBusy)return;recordBusy=true;updateRecording();
 try{
  if(recordingState.active){await api('/api/recordings/stop',{});notify('录制已结束，可以添加备注并导出')}
  else{const result=await api('/api/recordings/start',{});requestedSelection=result.id;notify('开始记录原始数据')}
 }catch(e){notify(e.message)}finally{recordBusy=false}
};
$('recordingSelect').onchange=()=>{
 selectedRecording=$('recordingSelect').value;
 $('recordNote').value=recordingState.sessions.find(s=>s.id===selectedRecording)?.note||'';
 updateRecording();
};
$('recordNote').oninput=()=>{
 // Capture the session identity now, so switching sessions cannot misassign a note.
 const id=selectedRecording,note=$('recordNote').value;clearTimeout(noteTimers.get(id));
 noteTimers.set(id,setTimeout(()=>{noteTimers.delete(id);api('/api/recordings/note',{id,note}).catch(e=>notify(e.message))},400));
};
// Accept the older running bridge too, without interrupting an active recording.
// CSV quoted notes may contain commas/newlines, so do not split records by line.
function csvRecords(text){
 const rows=[];let row=[],cell='',quoted=false;
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(c==='"'){
   if(quoted&&text[i+1]==='"'){cell+='"';i++}else quoted=!quoted;
  }else if(!quoted&&(c===','||c==='\r'||c==='\n')){
   row.push(cell);cell='';
   if(c!==','){rows.push(row);row=[];if(c==='\r'&&text[i+1]==='\n')i++}
  }else cell+=c;
 }
 if(cell||row.length){row.push(cell);rows.push(row)}
 return rows;
}
function compactRecordingCsv(text,meta){
 text=text.replace(/^\uFEFF/,'');
 if(text.startsWith('sep=,'))return '\uFEFF'+text;
 const rows=csvRecords(text),fields=rows.shift();
 const repeated=['recording_id','started_utc','end_reason','note'];
 const keep=fields.map((field,i)=>repeated.includes(field)?-1:i).filter(i=>i>=0);
 const sampleRows=rows.filter(row=>row.length===fields.length);
 if(sampleRows.length!==meta.samples)throw Error('样本数量不一致，未导出');
 // Reuse the server-escaped note to keep formula-like text safe in spreadsheets.
 const note=sampleRows[0]?.[fields.indexOf('note')]||'';
 const header={format_version:'fliptick-sc7-v2',recording_name:'SC7 '+meta.id,
  recording_id:meta.id,started_utc:meta.started_utc,ended_utc:meta.ended_utc||'',
  end_reason:meta.reason,note,samples:meta.samples,duration_s:meta.duration,
  sensor:meta.sensor,port:meta.port,odr_hz:meta.odr_hz,poll_us:meta.poll_us,
  range_g:meta.range_g,raw_per_g:meta.raw_per_g,calibrated:'false'};
 const cell=value=>{const s=String(value??'');return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s};
 const lines=Object.entries(header).map(([key,value])=>['# '+key,value]);
 lines.push([],keep.map(i=>fields[i]));
 for(const row of sampleRows)lines.push(keep.map(i=>row[i]));
 return '\uFEFFsep=,\r\n'+lines.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n';
}
function exportCsvForSource(csv,useCalibration){
 if(!useCalibration)return csv;
 const rows=csvRecords(csv.replace(/^\uFEFF/,'')),header=rows.findIndex(row=>row[0]==='time_s');
 if(header<0)throw Error('缺少数据列名');
 const fields=rows[header],indices=['x_g','y_g','z_g'].map(k=>fields.indexOf(k));
 if(indices.some(i=>i<0))throw Error('缺少原始三轴数据');
 const prefix=rows.slice(1,header).filter(row=>row.length&&row[0]!=='# calibrated');
 prefix.push(['# calibrated','true'],['# data_source','calibrated'],['# selected_columns','calibrated_x_g;calibrated_y_g;calibrated_z_g'],
  ['# calibration_id','20261201_224944_6797c87d'],['# calibration_formula','(g-bias)/scale'],
  ['# calibration_bias_g',calibration.bias.join(';')],['# calibration_scale',calibration.scale.join(';')],['# curve_smoothing_applied','false'],[]);
 prefix.push([...fields,'calibrated_x_g','calibrated_y_g','calibrated_z_g']);
 for(const row of rows.slice(header+1)){
  if(row.length!==fields.length)throw Error('样本列数不一致，未导出');
  const g=indices.map(i=>Number(row[i]));if(!g.every(Number.isFinite))throw Error('无效三轴数值');
  prefix.push([...row,...calibratedValues(g)]);
 }
 const cell=v=>{const s=String(v);return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s};
 return '\uFEFFsep=,\r\n'+prefix.map(row=>row.map(cell).join(',')).join('\r\n')+'\r\n';
}
$('download').onclick=async()=>{
 const id=selectedRecording;if(!id)return;
 const useCalibration=calibratedSource;
 $('download').disabled=true;
 try{
  clearTimeout(noteTimers.get(id));noteTimers.delete(id);
  const result=await fetch('/api/recordings/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,note:$('recordNote').value})});
  if(!result.ok)throw Error((await result.json()).error||'导出失败');
  const csv=exportCsvForSource(compactRecordingCsv(await result.text(),recordingState.sessions.find(s=>s.id===id)),useCalibration);
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');
  a.href=url;a.download=`sc7-recording-${id}${useCalibration?'-calibrated':''}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notify(`整段${useCalibration?'校准':'原始'}数据已导出`);
 }catch(e){notify(e.message)}finally{updateRecording()}
};
function updateRecording(){
 const sessions=recordingState.sessions,active=sessions.find(s=>s.id===recordingState.active);
 if(requestedSelection&&sessions.some(s=>s.id===requestedSelection)){
  selectedRecording=requestedSelection;requestedSelection='';$('recordNote').value=sessions.find(s=>s.id===selectedRecording).note;
 }
 if(!sessions.some(s=>s.id===selectedRecording)){
  selectedRecording=active?.id||sessions[0]?.id||'';
  $('recordNote').value=sessions.find(s=>s.id===selectedRecording)?.note||'';
 }
 const selector=$('recordingSelect');
 const signature=sessions.map(s=>s.id+s.state+s.note).join('|');
 if(selector.dataset.signature!==signature){
  selector.replaceChildren(...(sessions.length?sessions.map(s=>new Option(`${new Date(s.started_utc).toLocaleTimeString('zh-CN',{hour12:false})}${s.state==='recording'?' · REC':''}${s.note?' · '+s.note.slice(0,18):''}`,s.id)):[new Option('暂无录制','')]));
  selector.dataset.signature=signature;
 }
 selector.value=selectedRecording;selector.disabled=!sessions.length;
 const selected=sessions.find(s=>s.id===selectedRecording),shown=active||selected;
 const seconds=Math.floor(shown?.duration||0),clock=`${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`;
 $('recordTime').textContent=clock;$('recordCount').textContent=`${(shown?.samples||0).toLocaleString()} 点`;
 $('recordState').textContent=active?'录制中':selected?(reasonText[selected.reason]||'已结束'):'待录制';
 $('recordState').title=active?'记录全部原始样本，暂停画面不影响录制':selected?.reason==='user'?'已保存，可反复导出':selected?'录制中断，已收到的样本仍可导出':'点击圆点开始，再次点击结束';
 $('record').classList.toggle('recording',!!active);
 $('record').setAttribute('aria-label',active?'结束录制':'开始录制');
 $('record').setAttribute('aria-pressed',String(!!active));
 $('record').title=active?'结束本段录制':'开始新一段原始数据录制';
 $('record').disabled=recordBusy||(!active&&(!serverState.connected||serverState.stale));
 $('recordBar').classList.toggle('is-recording',!!active);
 $('recordNote').disabled=!selected;
 $('download').disabled=!selected||selected.state==='recording'||!selected.samples;
}
async function poll(){
 try{
  let reply=await api(`/api/data?after=${cursor}`);
  if(generation!==reply.generation){generation=reply.generation;cursor=0;data=[];latest=null;lastRises=null;estimator=new TiltEstimator(motionThreshold);curveFilter=new CurveFilter();if(paused)$('pause').click();reply=await api('/api/data?after=0')}
  serverState=reply.state;
  if(reply.recordings)recordingState=reply.recordings;
  for(const r of reply.rows){
   if(r.id<=cursor)continue;
   if(latest&&r.t-latest.t>.5)estimator=new TiltEstimator(motionThreshold);
   data.push({...r,plotG:curveFilter.update(r.g,r.t)});cursor=r.id;latest=r;estimator.update(r.g,r.t);
   if(lastRises!==null&&r.rises!==lastRises)pulseUntil=performance.now()+150;lastRises=r.rises;
  }
  if(data.length>6000)data.splice(0,data.length-6000);
  updateReadings();
 }catch{serverState={...serverState,stale:true,connected:false,error:'本地服务未连接'};updateReadings()}
 setTimeout(poll,45);
}
function updateReadings(){
 const stale=serverState.stale||!serverState.connected,shown=paused?frozen?.latest:latest;
 document.body.classList.toggle('disconnected',stale);$('connectionDot').classList.toggle('on',!stale);
 $('connectionText').textContent=serverState.error?'连接异常':!serverState.connected?'未连接':stale?'等待数据':'已连接';
 $('connectionText').title=serverState.error||'数据由本地串口采集';$('connect').setAttribute('aria-label',serverState.connected?'断开串口':'连接串口');
 if(serverState.port&&Array.from($('port').options).some(o=>o.value===serverState.port))$('port').value=serverState.port;
 $('port').disabled=!!serverState.connected;
 $('noSignal').hidden=!stale&&!!shown;
 if(shown){
  ['x','y','z'].forEach((axis,i)=>{$(axis+'Value').textContent=(shown.g[i]>=0?'+':'')+shown.g[i].toFixed(3);$(axis+'Raw').textContent=`${shown.raw[i]} raw`});
  calibratedValues(shown.g).forEach((value,i)=>{$('xyz'[i]+'Calibrated').textContent=(value>=0?'+':'')+value.toFixed(3)});
  $('normValue').textContent=norm(shown.g).toFixed(3);$('intLamp').classList.toggle('high',shown.int1===1);
  $('intLevel').textContent=shown.int1?'HIGH':'LOW';$('statusByte').textContent='0x'+shown.status.toString(16).toUpperCase().padStart(2,'0');
 }else{
  for(const axis of 'xyz')$(axis+'Calibrated').textContent='—';
 }
 const ang=paused?frozen?.angles:estimator.angles();if(ang){$('roll').innerHTML=`${ang[0].toFixed(1)}<small>°</small>`;$('pitch').innerHTML=`${ang[1].toFixed(1)}<small>°</small>`}
 const motion=paused?frozen?.motion:estimator.motion,quality=paused?frozen?.quality:estimator.quality;
 const badge=$('motionBadge');badge.classList.toggle('motion',!stale&&motion);badge.classList.toggle('still',!stale&&!motion&&quality>0);
 badge.lastElementChild.textContent=stale?'等待数据':paused?'画面暂停':motion?'运动 · 保持姿态':quality>0?'平稳':'估计中';
 $('qualityBar').style.width=stale?'0%':`${quality*100}%`;$('qualityBar').style.background=motion?'#d6ad6a':'#70aa98';
 $('qualityText').textContent=stale?'—':motion?'暂缓更新':'平滑跟随';
 displayRate=serverState.hz||0;$('rate').textContent=stale?'— Hz':`${displayRate.toFixed(1)} Hz`;
 $('age').textContent=serverState.age===null||serverState.age===undefined?'— ms':`${Math.round(serverState.age*1000)} ms`;
 const se=serverState.status_errors||0,xe=serverState.xyz_errors||0;$('faults').textContent=`I²C ${se+xe}`;
 $('faults').title=`状态读取 ${se} · XYZ读取 ${xe} · 串口序列间断 ${serverState.sequence_gaps||0}`;
 $('faults').style.color=se+xe?'#b99a66':'';
 $('chartEmpty').hidden=!!shown;
 updateRecording();
}
function canvasContext(canvas){const rect=canvas.getBoundingClientRect(),dpr=Math.min(2,devicePixelRatio||1),w=rect.width,h=rect.height;
 if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)}
 const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);return {ctx,w,h};}
const vertices=[[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]];
const faces=[{ids:[1,2,6,5],n:[1,0,0],label:'+X',color:'#e8ad8f',edge:colors[0]},
 {ids:[0,4,7,3],n:[-1,0,0],label:'−X',color:'#f0cfbb',edge:colors[0]},
 {ids:[3,7,6,2],n:[0,1,0],label:'+Y',color:'#91c5b9',edge:colors[1]},
 {ids:[0,1,5,4],n:[0,-1,0],label:'−Y',color:'#bcdcd1',edge:colors[1]},
 {ids:[4,5,6,7],n:[0,0,1],label:'+Z',color:'#b4b5dc',edge:colors[2]},
 {ids:[0,3,2,1],n:[0,0,-1],label:'−Z',color:'#d1d2e8',edge:colors[2]}];
// Segment-to-box intersection in sensor coordinates: does the cube hide this point?
function cubeOccludes(point,camera){
 let near=0,far=1;
 for(let i=0;i<3;i++){
  const direction=camera[i]-point[i];
  if(Math.abs(direction)<1e-8){if(Math.abs(point[i])>1)return false;continue}
  let a=(-1-point[i])/direction,b=(1-point[i])/direction;
  if(a>b)[a,b]=[b,a];
  near=Math.max(near,a);far=Math.min(far,b);
  if(near>=far)return false;
 }
 return far>1e-5&&near<1-1e-5;
}
function drawCube(){
 const {ctx,w,h}=canvasContext(cube);if(w<1||h<1)return;
 const q=displayPose.q,view=[Math.cos(cameraYaw)*Math.cos(cameraElevation),Math.sin(cameraYaw)*Math.cos(cameraElevation),Math.sin(cameraElevation)];
 const right=[-Math.sin(cameraYaw),Math.cos(cameraYaw),0],up=cross(view,right),scale=Math.min(w,h)*1.6;
 const project=p=>{const f=scale/(6.5-dot(p,view));return [w*.5+dot(p,right)*f,h*.47-dot(p,up)*f]};
 ctx.save();ctx.strokeStyle='#edf1f5';ctx.lineWidth=.8;
 for(let i=-4;i<=4;i++){for(const pair of [[[-4,i,-1.8],[4,i,-1.8]],[[i,-4,-1.8],[i,4,-1.8]]]){const a=project(pair[0]),b=project(pair[1]);ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke()}}
 const shadow=project([0,0,-1.75]);ctx.filter='blur(14px)';ctx.fillStyle='#253a5018';ctx.beginPath();ctx.ellipse(shadow[0],shadow[1],Math.min(w,h)*.24,Math.min(w,h)*.055,0,0,Math.PI*2);ctx.fill();ctx.filter='none';
 if(!latest)ctx.globalAlpha=.18;else if(serverState.stale)ctx.globalAlpha=.45;
 const rv=vertices.map(v=>rotate(q,v));
 const visible=faces.map(f=>({...f,normal:rotate(q,f.n)})).filter(f=>dot(f.normal,view)>.01).sort((a,b)=>dot(a.normal,view)-dot(b.normal,view));
 for(const f of visible){const pts=f.ids.map(i=>project(rv[i]));ctx.beginPath();pts.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.closePath();
  const gradient=ctx.createLinearGradient(pts[0][0],pts[0][1],pts[2][0]+.1,pts[2][1]+.1);gradient.addColorStop(0,f.color);gradient.addColorStop(1,'#f4f5f5');ctx.fillStyle=gradient;ctx.fill();ctx.lineWidth=1.6;ctx.strokeStyle='#ffffffd9';ctx.stroke();
  const center=project(f.normal.map(v=>v*1.006));ctx.font='500 17px "Segoe UI",sans-serif';ctx.fillStyle=f.edge;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(f.label,...center);
 }
 // Test real cube occlusion, rather than dimming an entire rear-facing axis.
 const camera=rotate([q[0],-q[1],-q[2],-q[3]],view.map(v=>v*6.5));
 for(let i=0;i<3;i++){
  const point=t=>{const v=[0,0,0];v[i]=t;return v};
  const segments=[new Path2D(),new Path2D()],start=1.68*.68,end=1.68;
  for(let j=0;j<32;j++){
   const a=start+(end-start)*j/32,b=start+(end-start)*(j+1)/32;
   const hidden=Number(cubeOccludes(point((a+b)/2),camera));
   segments[hidden].moveTo(...project(rotate(q,point(a))));
   segments[hidden].lineTo(...project(rotate(q,point(b))));
  }
  for(let hidden=0;hidden<2;hidden++){
   ctx.save();ctx.globalAlpha*=hidden?.22:1;ctx.filter=hidden?'blur(0.5px)':'none';
   ctx.strokeStyle=colors[i];ctx.lineWidth=1.7;ctx.stroke(segments[hidden]);ctx.restore();
  }
  const p=project(rotate(q,point(end))),hidden=cubeOccludes(point(end),camera);
  ctx.save();ctx.globalAlpha*=hidden?.22:1;ctx.filter=hidden?'blur(0.5px)':'none';
  ctx.fillStyle=colors[i];ctx.beginPath();ctx.arc(...p,2.5,0,Math.PI*2);ctx.fill();
  ctx.font='600 11px sans-serif';ctx.fillText('XYZ'[i],p[0]+8,p[1]-8);ctx.restore();
 }
 ctx.restore();
}
cube.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY,cameraYaw,cameraElevation];cube.setPointerCapture(e.pointerId)});
cube.addEventListener('pointermove',e=>{if(drag){cameraYaw=drag[2]-(e.clientX-drag[0])*.008;cameraElevation=Math.max(.05,Math.min(1.35,drag[3]+(e.clientY-drag[1])*.005))}});
cube.addEventListener('pointerup',()=>drag=null);cube.addEventListener('pointercancel',()=>drag=null);
chart.addEventListener('pointermove',e=>{hoverX=e.clientX-chart.getBoundingClientRect().left});chart.addEventListener('pointerleave',()=>{hoverX=null;$('chartTooltip').hidden=true});
function drawChart(){
 const {ctx,w,h}=canvasContext(chart);if(w<1||h<1)return;const source=paused&&frozen?frozen.data:data;
 const shown=[0,1,2].filter(i=>$('show'+'XYZ'[i]).checked),end=source.length?source.at(-1).t:windowSeconds,start=end-windowSeconds;
 const rows=source.filter(r=>r.t>=start),left=48,right=w-12,top=8,bottom=h-24,width=right-left;
 const tx=t=>left+(t-start)/windowSeconds*width;
 ctx.font='10px "Segoe UI",sans-serif';ctx.textBaseline='middle';ctx.lineWidth=1;
 const panels=split?shown.map(i=>[i]):[shown];
 panels.forEach((axes,index)=>{
  const panelHeight=(bottom-top)/Math.max(1,panels.length),y0=top+index*panelHeight+5,y1=top+(index+1)*panelHeight-8;
  const extent=rows.reduce((a,r)=>Math.max(a,...axes.map(i=>Math.abs(curveValues(r)[i]))),1.2);const max=Math.ceil(extent*1.16*2)/2;
  const ty=v=>y0+(max-v)/(max*2)*(y1-y0);
  for(let i=-1;i<=1;i++){const v=i*max,y=ty(v);ctx.strokeStyle=i===0?'#e8edf1':'#f0f3f6';ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(right,y);ctx.stroke();ctx.fillStyle='#aab3bf';ctx.textAlign='right';ctx.fillText(v.toFixed(1),left-9,y)}
  for(let i=0;i<=4;i++){const x=left+width*i/4;ctx.strokeStyle='#f0f3f6';ctx.beginPath();ctx.moveTo(x,y0);ctx.lineTo(x,y1);ctx.stroke()}
  for(const axis of axes){ctx.strokeStyle=colors[axis];ctx.lineWidth=1.5;ctx.beginPath();let previous=null;
   for(const row of rows){if(previous===null||row.t-previous>.075)ctx.moveTo(tx(row.t),ty(curveValues(row)[axis]));else ctx.lineTo(tx(row.t),ty(curveValues(row)[axis]));previous=row.t}ctx.stroke();
   if(split){ctx.fillStyle=colors[axis];ctx.textAlign='left';ctx.font='600 10px sans-serif';ctx.fillText('XYZ'[axis],left+5,y0+8);ctx.font='10px "Segoe UI",sans-serif'}
  }
 });
 ctx.fillStyle='#aab3bf';ctx.textAlign='center';for(let i=0;i<=4;i++)ctx.fillText(i===4?'现在':`−${Math.round(windowSeconds*(1-i/4))}s`,left+width*i/4,h-9);
 const tip=$('chartTooltip');if(hoverX!==null&&hoverX>=left&&hoverX<=right&&rows.length){
  const target=start+(hoverX-left)/width*windowSeconds;let best=rows.reduce((a,b)=>Math.abs(a.t-target)<Math.abs(b.t-target)?a:b);
  const x=tx(best.t);ctx.strokeStyle='#bac4cf';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(x,top);ctx.lineTo(x,bottom);ctx.stroke();ctx.setLineDash([]);
  tip.hidden=false;tip.textContent=`${calibratedSource?'校准':'原始'}${smoothCurves?' · 平滑':''} · ${(best.t-end).toFixed(2)}s  ·  ${shown.map(i=>'XYZ'[i]+' '+curveValues(best)[i].toFixed(3)).join('  /  ')} g`;tip.style.left=`${Math.max(4,Math.min(w-tip.offsetWidth-4,x+12))}px`;tip.style.top='8px';
 }else tip.hidden=true;
}
let lastDraw=0;
function frame(now){
 if(now-lastDraw>25){
  const hold=paused||serverState.stale||!serverState.connected||estimator.motion||!estimator.gravity;
  displayPose.step(estimator.q,lastDraw?(now-lastDraw)/1000:0,hold);
  drawCube();drawChart();$('intLamp').classList.toggle('pulse',!paused&&now<pulseUntil);lastDraw=now;
 }
 requestAnimationFrame(frame);
}
ports();poll();requestAnimationFrame(frame);
