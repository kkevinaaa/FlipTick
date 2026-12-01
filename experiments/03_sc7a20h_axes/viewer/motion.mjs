export const norm=v=>Math.hypot(...v);
export const unit=v=>{const n=norm(v);return n>1e-9?v.map(x=>x/n):[0,0,1]};
export const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
export const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
export const qmul=(a,b)=>[
 a[0]*b[0]-a[1]*b[1]-a[2]*b[2]-a[3]*b[3],
 a[0]*b[1]+a[1]*b[0]+a[2]*b[3]-a[3]*b[2],
 a[0]*b[2]-a[1]*b[3]+a[2]*b[0]+a[3]*b[1],
 a[0]*b[3]+a[1]*b[2]-a[2]*b[1]+a[3]*b[0]];
export function rotate(q,v){return qmul(qmul(q,[0,...v]),[q[0],-q[1],-q[2],-q[3]]).slice(1)}
export function between(a,b){
 a=unit(a);b=unit(b);const d=Math.max(-1,Math.min(1,dot(a,b)));
 if(d<-.999999){const axis=unit(cross(a,Math.abs(a[0])<.8?[1,0,0]:[0,1,0]));return [0,...axis]}
 const q=[1+d,...cross(a,b)],n=norm(q);return q.map(x=>x/n);
}

// Render-time interpolation, independent of sampling and gravity estimation.
export function slerp(a,b,t){
 let cosine=dot(a,b);
 if(cosine<0){b=b.map(v=>-v);cosine=-cosine}
 cosine=Math.max(0,Math.min(1,cosine));
 let q;
 if(cosine>.9995)q=a.map((v,i)=>v+(b[i]-v)*t);
 else{
  const angle=Math.acos(cosine),den=Math.sin(angle);
  q=a.map((v,i)=>(v*Math.sin((1-t)*angle)+b[i]*Math.sin(t*angle))/den);
 }
 const length=norm(q);return q.map(v=>v/length);
}

export class DisplayPose{
 constructor(){this.q=[1,0,0,0];this.activeTime=0}
 step(target,elapsed,hold=false){
  if(hold){this.activeTime=0;return this.q}
  // A hidden tab or stalled frame must not cause a catch-up jump.
  const dt=Math.max(0,Math.min(.05,elapsed));
  this.activeTime+=dt;
  const progress=Math.min(1,this.activeTime/.2);
  const ramp=progress*progress*(3-2*progress);
  const angle=2*Math.acos(Math.min(1,Math.abs(dot(this.q,target))));
  // Ease out near the target; cap angular speed even for a 180-degree flip.
  const fraction=Math.min(1-Math.exp(-dt/.18),angle>1e-8?(240*Math.PI/180)*dt*ramp/angle:1);
  this.q=slerp(this.q,target,fraction);
  return this.q;
 }
}
export class TiltEstimator{
 constructor(thresholdScale=1.5){this.thresholdScale=thresholdScale;this.window=[];this.gravity=null;this.q=[1,0,0,0];this.lastT=null;this.holdUntil=0;this.motion=false;this.quality=0}
 update(g,t){
  const dt=this.lastT===null ? .005 : Math.max(.001,Math.min(.05,t-this.lastT));this.lastT=t;
  this.window.push(g);if(this.window.length>32)this.window.shift();
  const mags=this.window.map(norm),mean=mags.reduce((a,b)=>a+b,0)/mags.length;
  const sd=Math.sqrt(mags.reduce((s,x)=>s+(x-mean)**2,0)/mags.length);
  let energy=0;for(let i=1;i<this.window.length;i++)energy+=norm(gDiff(this.window[i],this.window[i-1]))**2;
  const rms=Math.sqrt(energy/Math.max(1,this.window.length-1));
  const scale=Math.max(.5,Math.min(4,this.thresholdScale));
  const unstable=norm(g)<Math.max(.15,1-.45*scale)||norm(g)>1+.65*scale||sd>.075*scale||rms>.09*scale;
  if(unstable)this.holdUntil=t+.25;
  this.motion=t<this.holdUntil;this.quality=this.motion ? .15 : Math.max(.35,Math.min(1,1-(rms*5+sd*4)/scale));
  if(this.window.length<12){this.quality=0;return}
  if(!this.motion){
   if(!this.gravity){this.gravity=g.slice();this.q=between(unit(g),[0,0,1])}
   else{
    const alpha=1-Math.exp(-dt/.24);this.gravity=this.gravity.map((v,i)=>v+alpha*(g[i]-v));
    // Minimal incremental correction: yaw is unobservable, not a measured heading.
    const adjustment=between(rotate(this.q,unit(this.gravity)),[0,0,1]);
    this.q=qmul(adjustment,this.q);const n=norm(this.q);this.q=this.q.map(v=>v/n);
   }
  }
 }
 angles(){if(!this.gravity)return null;const [x,y,z]=this.gravity;return [Math.atan2(y,z)*180/Math.PI,Math.atan2(-x,Math.hypot(y,z))*180/Math.PI]}
}
const gDiff=(a,b)=>a.map((v,i)=>v-b[i]);

// A separate display-only filter; never change the input array or sensor stream.
export class CurveFilter{
 constructor(){this.value=null;this.lastT=null}
 update(g,t){
  const dt=this.lastT===null?0:t-this.lastT;
  if(this.value===null||dt<=0||dt>.075)this.value=g.slice();
  else{
   const alpha=1-Math.exp(-dt/.025);
   this.value=this.value.map((v,i)=>v+alpha*(g[i]-v));
  }
  this.lastT=t;return this.value.slice();
 }
}
