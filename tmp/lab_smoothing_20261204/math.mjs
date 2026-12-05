function unit(v){const n=Math.hypot(...v);return n>1e-6?v.map(x=>x/n):[0,0,1]}
function cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}
// Display interpolation only: raw readings and board-side recognition stay untouched.
function gravityQuaternion(g){
 if(!g||g.length!==3||g.some(v=>!Number.isFinite(v))||Math.hypot(...g)<1e-6)return null;
 const a=unit(g);
 if(a[2]<-1+1e-10)return [0,1,0,0];
 const q=[1+a[2],a[1],-a[0],0],n=Math.hypot(...q);return q.map(v=>v/n);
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

export {gravityQuaternion,rotateQuaternion,interpolateQuaternion};