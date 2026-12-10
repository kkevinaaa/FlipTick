export function initRecording({getDevice,notify,onActive=()=>{}}){
 const $=id=>document.getElementById(id);
 let data={active:null,sessions:[]},selected='',working=false,polling=false,signature='';
 const request=async(path,body)=>{
  const response=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const value=await response.json();if(!response.ok)throw Error(value.error||'操作失败');return value;
 };
 function render(){
  const {snapshot,state,busy}=getDevice(),active=data.sessions.find(s=>s.id===data.active);
  const current=data.sessions.find(s=>s.id===selected),shown=active||current;
  const ready=snapshot.connected&&!snapshot.sleeping&&!snapshot.stale&&state?.input_fresh&&state.capture_schema===1;
  $('recordToggle').disabled=working||busy||(!active&&!ready);
  $('recordToggle').classList.toggle('recording',!!active);
  $('recordToggle').title=active?'停止录制并保存':!snapshot.connected?'连接开发板后录制':state?.capture_schema!==1?'请更新采集固件':'开始录制整段三轴、INT1及状态数据';
  $('recordToggle').setAttribute('aria-label',active?'停止录制':'开始录制');
  $('recordToggle').querySelector('use').setAttribute('href',`/icons.svg#${active?'square':'circle'}`);
  $('recordMark').disabled=working||!active||!active.samples;
  $('recordMark').setAttribute('aria-pressed',String(!!active?.action_started_utc));
  $('recordMark').title=active?.action_started_utc?'更新动作开始标记':'标记动作开始时间';
  $('recordAction').disabled=working||!!active;
  if(active)$('recordAction').value=active.action;
  $('recordSelect').disabled=working||!!active||!data.sessions.length;
  $('recordExport').disabled=working||!!active||!current;
  $('recordExport').title=active?'停止录制后导出':'导出整段录制及备注';
  $('recordState').textContent=active?'REC':current?(current.reason==='user'?'已保存':'已结束'):'待录制';
  $('recordState').classList.toggle('active',!!active);
  $('recordState').title=current?`结束原因：${current.reason||'录制中'}`:'选择动作并开始录制';
  const seconds=Math.floor(shown?.duration_s||0),hz=shown?.actual_hz||0;
  $('recordStats').textContent=`${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')} · ${(shown?.samples||0).toLocaleString()} 点${hz?' · '+hz.toFixed(1)+' Hz':''}`;
  $('recordStats').title=shown?`实际采集频率 ${hz.toFixed(2)} Hz · 序号缺失 ${shown.sequence_gaps} · 队列丢样 ${shown.capture_dropped} · 最大间隔 ${shown.max_sample_gap_ms} ms`:'录制时长 · 样本数 · 实际采集频率';
 }
 async function poll(){
  if(polling)return;polling=true;
  try{
   data=await request('/api/recordings');
   onActive(!!data.active);
   if(data.active)selected=data.active;
   if(!data.sessions.some(s=>s.id===selected))selected=data.sessions[0]?.id||'';
   const next=data.sessions.map(s=>s.id+s.state+s.action).join('|');
   if(signature!==next){
    signature=next;
    $('recordSelect').replaceChildren(...(data.sessions.length?data.sessions.map(s=>new Option(`${new Date(s.started_utc).toLocaleTimeString('zh-CN',{hour12:false,timeZone:'Asia/Shanghai'})} · ${s.action||'自由动作'}`,s.id)):[new Option('暂无录制','')]));
   }
   $('recordSelect').value=selected;
  }catch{/* Existing captures stay selected during a transient HTTP failure. */}
  finally{polling=false;render()}
 }
 async function run(action){
  if(working)return;working=true;render();
  try{await action()}catch(error){notify(error.message)}finally{working=false;await poll()}
 }
 $('recordToggle').onclick=()=>run(async()=>{
  if(data.active)await request('/api/recordings/stop',{});
  else selected=(await request('/api/recordings/start',{action:$('recordAction').value})).id;
 });
 $('recordMark').onclick=()=>run(()=>request('/api/recordings/mark',{}));
 $('recordSelect').onchange=()=>{selected=$('recordSelect').value;render()};
 $('recordExport').onclick=()=>{
  const current=data.sessions.find(s=>s.id===selected);if(!current)return;
  $('recordNote').value=current.note||'';$('recordDialog').showModal();
 };
 $('recordDialogClose').onclick=()=>$('recordDialog').close();
 $('recordDownload').onclick=async()=>{
  const button=$('recordDownload');button.disabled=true;
  try{
   const format=$('recordFormat').value;
   const response=await fetch('/api/recordings/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:selected,format,note:$('recordNote').value})});
   if(!response.ok)throw Error((await response.json()).error||'导出失败');
   const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');
   a.href=url;a.download=`fliptick-${selected}.${format}`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
   $('recordDialog').close();await poll();
  }catch(error){notify(error.message)}finally{button.disabled=false}
 };
 poll();setInterval(poll,1000);
}
