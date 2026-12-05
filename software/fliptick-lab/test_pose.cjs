// Run with: node software/fliptick-lab/test_pose.cjs
// Exercise the actual browser functions, without a DOM or a board connection.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(`${__dirname}/app.js`,'utf8');
const context=vm.createContext({});
vm.runInContext(`
 let cubeQ=null,cubeTarget=null,cubeNeedsDraw=false,poseFiltered=null,poseSampleMs=null;
 const decisionValues=s=>s.calibrated_g||s.g;
 ${source.slice(source.indexOf('function unit('),source.indexOf('function animateCube('))}
 ${source.slice(source.indexOf('function updatePoseTarget('),source.indexOf('function updateIndicators('))}
 globalThis.pose={gravityQuaternion,rotateQuaternion,interpolateQuaternion,updatePoseTarget,
  target:()=>cubeTarget,filtered:()=>poseFiltered,reset:()=>{cubeQ=cubeTarget=poseFiltered=poseSampleMs=null}};
`,context);
const pose=context.pose;
const rad=degrees=>degrees*Math.PI/180;
const distance=(a,b)=>2*Math.acos(Math.min(1,Math.abs(a.reduce((s,v,i)=>s+v*b[i],0))));
function aligned(q,g){
 assert(q&&q.every(Number.isFinite));
 assert(Math.abs(Math.hypot(...q)-1)<1e-10);
 const n=Math.hypot(...g),world=pose.rotateQuaternion(q,g.map(v=>v/n));
 assert(Math.hypot(world[0],world[1],world[2]-1)<1e-9,JSON.stringify({g,world}));
}
// First connection and incremental updates: all six faces and noisy -Z.
const vectors=[[0,0,1],[0,0,-1],[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[-.051,.018,-1.038],[-.044,.040,-1.031]];
for(const g of vectors)aligned(pose.gravityQuaternion(g),g);
let q=null;
for(const g of vectors){q=pose.gravityQuaternion(g,q);aligned(q,g)}
for(const bad of [null,[],[0,0,0],[NaN,0,1],[0,Infinity,1]])assert.equal(pose.gravityQuaternion(bad,q),null);
// A tiny physical direction change must not turn into a large heading change.
const a=vectors.at(-2),b=vectors.at(-1),qa=pose.gravityQuaternion(a),qb=pose.gravityQuaternion(b,qa);
assert(distance(qa,qb)<rad(1.5));
// Slow full turns through -Z remain aligned and take small steps in either direction.
for(const sign of [1,-1]){
 q=null;
 for(let i=0;i<=720;i++){
  const angle=sign*rad(i*.5),g=[Math.sin(angle),0,Math.cos(angle)];
  const next=pose.gravityQuaternion(g,q);aligned(next,g);
  if(q)assert(distance(q,next)<rad(.51));
  q=next;
 }
}
// An exact opposite input jump must interpolate continuously, without invalid values.
const north=pose.gravityQuaternion([0,0,1]),south=pose.gravityQuaternion([0,0,-1],north);
let previous=north;
for(let i=1;i<=180;i++){
 const next=pose.interpolateQuaternion(north,south,i/180);
 assert(next.every(Number.isFinite));assert(distance(previous,next)<rad(1.01));previous=next;
}
// Real display pipeline: filtered stationary noise stays fixed on all six faces.
for(const axis of vectors.slice(0,6)){
 pose.reset();pose.updatePoseTarget({mode:'real',input_fresh:true,sample_ms:0,g:axis});
 const initial=pose.target();
 for(let i=1;i<250;i++){
  const g=axis.map((v,j)=>v+.008*Math.sin(i*1.7+j));
  pose.updatePoseTarget({mode:'real',input_fresh:true,sample_ms:i*40,g});
  assert.equal(pose.target(),initial);
 }
 // A slow tilt must eventually leave the deadband; it is relative to the accepted pose.
 for(let i=250;i<400;i++)pose.updatePoseTarget({mode:'real',input_fresh:true,sample_ms:i*40,g:[axis[0]+.15,axis[1]+.15,axis[2]+.15]});
 assert(distance(initial,pose.target())>rad(5));
 const held=pose.target();
 pose.updatePoseTarget({mode:'real',input_fresh:false,sample_ms:16000,g:[0,1,0]});
 assert.equal(pose.target(),held);
}
// Pass the same pole-crossing motion through the low-pass and deadband pipeline.
pose.reset();previous=null;
for(let i=0;i<=720;i++){
 const angle=rad(i*.5);
 pose.updatePoseTarget({mode:'real',input_fresh:true,sample_ms:i*40,g:[Math.sin(angle),0,Math.cos(angle)]});
 const next=pose.target();if(previous)assert(distance(previous,next)<rad(2));previous=next;
}
console.log('PASS: six faces, -Z noise, pole crossings, opposite jumps, stationary deadband, slow tilt and stale input');
// Optional read-only replay of captured /api/motion packets.
if(process.argv[2]){
 const samples=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
 pose.reset();let oldPrevious=null,newPrevious=null,oldMax=0,newMax=0,accepted=0;
 for(const sample of samples){
  pose.updatePoseTarget(sample);
  const g=pose.filtered(),n=Math.hypot(...g),a=g.map(v=>v/n);
  const raw=a[2]<-1+1e-10?[0,1,0,0]:[1+a[2],a[1],-a[0],0];
  const old=raw.map(v=>v/Math.hypot(...raw)),next=pose.target();
  if(oldPrevious)oldMax=Math.max(oldMax,distance(oldPrevious,old));
  if(newPrevious){newMax=Math.max(newMax,distance(newPrevious,next));if(next!==newPrevious)accepted++}
  oldPrevious=old;newPrevious=next;
 }
 console.log(JSON.stringify({samples:samples.length,acceptedUpdates:accepted,
  oldMaxTargetStepDeg:oldMax*180/Math.PI,newMaxTargetStepDeg:newMax*180/Math.PI}));
}
