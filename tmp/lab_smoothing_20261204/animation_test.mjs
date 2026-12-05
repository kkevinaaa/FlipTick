import {gravityQuaternion,interpolateQuaternion} from './math.mjs';
let cubeQ=null,cubeTarget=null,cubeNeedsDraw=true,lastCubeTime=0;
const snapshot={connected:true,stale:false},state={input_fresh:true},document={hidden:false};
const frames=[];function requestAnimationFrame(){} function drawCube(){frames.push(cubeQ?.slice());cubeNeedsDraw=false;}
function setCubeTarget(g,immediate=false){
 const q=gravityQuaternion(g);if(!q)return;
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

export function verify(){
setCubeTarget([0,0,1],true);
for(let i=1;i<=120;i++){if(i%12===1){const a=Math.floor(i/12)*.22;setCubeTarget([Math.sin(a),0,Math.cos(a)])}animateCube(i*1000/60)}
const smoothFrames=frames.length;if(smoothFrames<90)throw Error('Animation stayed at telemetry rate: '+smoothFrames);
const held=cubeQ.slice();snapshot.connected=false;setCubeTarget([1,0,0]);for(let i=121;i<150;i++)animateCube(i*1000/60);
if(cubeQ.some((v,i)=>v!==held[i]))throw Error('Disconnected pose moved');
snapshot.connected=true;snapshot.stale=true;for(let i=150;i<180;i++)animateCube(i*1000/60);
if(cubeQ.some((v,i)=>v!==held[i]))throw Error('Stale pose moved');
snapshot.stale=false;document.hidden=true;animateCube(10000);if(lastCubeTime!==0)throw Error('Hidden elapsed time retained');document.hidden=false;animateCube(20000);
if(cubeQ.some((v,i)=>Math.abs(v-held[i])>1e-10))throw Error('Resume catch-up jump');
setCubeTarget([0,0,-1],true);const drag=cubeQ.slice();if(Math.abs(cubeQ[1])<.99999)throw Error('Drag is delayed');setCubeTarget([0,0,-1]);animateCube(20017);if(cubeQ.some((v,i)=>Math.abs(v-drag[i])>1e-10))throw Error('Release mismatch');
return {inputUpdates:10,durationSeconds:2,drawFrames:smoothFrames,disconnectHold:true,staleHold:true,hiddenResume:true,immediateDrag:true};}
