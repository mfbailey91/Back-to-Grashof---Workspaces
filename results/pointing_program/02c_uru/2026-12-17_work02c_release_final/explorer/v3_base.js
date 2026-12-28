'use strict';
const $=id=>document.getElementById(id), PI=Math.PI, TWO=2*PI;
const limits={a:[.25,2.7,.01,1],b:[.25,2.7,.01,.8],c:[0,2,.01,.3],rho:[0,3.5,.01,1],az:[-180,180,1,0],el:[-70,70,1,0],theta:[0,180,1,85],phi:[-180,180,1,25]};
const labels={a:'Link 1 · a',b:'Link 2 · b',c:'Terminal link · c',rho:'Target radius · ρ',az:'Target azimuth',el:'Target elevation',theta:'Pointing polar angle',phi:'Pointing azimuth'};
const state={};
let drawArm, drawAtlas, drawWorkspace;
let physicalTarget=null, requestedDirection=null, savedPose=null;
let beforeEdit=()=>{};
for(const [k,range] of Object.entries(limits)){const wrap=document.createElement('div');wrap.className='control';const l=document.createElement('label');l.setAttribute('for',k);l.innerHTML=`<span>${labels[k]}</span><span id="v_${k}"></span>`;const input=document.createElement('input');input.type='range';input.id=k;input.min=range[0];input.max=range[1];input.step=range[2];input.value=range[3];state[k]=range[3];input.addEventListener('input',()=>{beforeEdit(k);state[k]=+input.value;if(['rho','az','el'].includes(k)){physicalTarget=null}render()});wrap.append(l,input);$('sliders').append(wrap)}
const add=(a,b)=>a.map((x,i)=>x+b[i]),sub=(a,b)=>a.map((x,i)=>x-b[i]),mul=(a,t)=>a.map(x=>x*t),norm=a=>Math.hypot(...a),unit=a=>norm(a)<1e-13?[1,0,0]:mul(a,1/norm(a));
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const angle=d=>d*PI/180;
const {shell,atlas}=PointingMath;
const intervalSet=(a,b,c)=>PointingMath.workspaceIntervals(a,b,c).full;
function ik(a,b,c,p,d){
  if(!savedPose)return PointingMath.pose(a,b,c,p,d);
  const query=shell(a,b,c,p,d),measuredValid=Boolean(savedPose.valid);
  return {...query,...savedPose,decision:query.decision,measuredValid,
    valid:measuredValid&&query.decision==='yes'};
}

function point(){if(physicalTarget)return physicalTarget.slice();let {rho,az,el}=state;return [rho*Math.cos(angle(el))*Math.cos(angle(az)),rho*Math.cos(angle(el))*Math.sin(angle(az)),rho*Math.sin(angle(el))]}
function pointing(){if(requestedDirection)return requestedDirection.slice();let {theta,phi}=state;return [Math.sin(angle(theta))*Math.cos(angle(phi)),Math.sin(angle(theta))*Math.sin(angle(phi)),Math.cos(angle(theta))]}
function ctx(id){let c=$(id),d=window.devicePixelRatio||1,b=c.getBoundingClientRect(),w=Math.max(100,b.width),h=b.height||100;c.width=Math.round(w*d);c.height=Math.round(h*d);let x=c.getContext('2d');x.scale(d,d);return {x,w,h}}
function line(g,a,b,col='#94a3b8',width=1,dash=[]){g.save();g.strokeStyle=col;g.lineWidth=width;g.setLineDash(dash);g.beginPath();g.moveTo(...a);g.lineTo(...b);g.stroke();g.restore()}
function circle(g,p,r,col,fill=true){g.beginPath();g.arc(...p,r,0,TWO);g[fill?'fillStyle':'strokeStyle']=col;fill?g.fill():g.stroke()}
function text(g,s,x,y,color='#334155',sz=12,align='left'){g.fillStyle=color;g.font=`${sz}px system-ui`;g.textAlign=align;g.fillText(s,x,y)}
function drawRadii(g,w,h,x){let M=Math.min(w,h)*.32,center=[w/2,h/2+8],vals=x.x;line(g,[center[0]-M-20,center[1]],[center[0]+M+20,center[1]],'#cbd5e1');line(g,[center[0],center[1]-M-20],[center[0],center[1]+M+20],'#cbd5e1');let pts=[[center[0]+vals[0]*M*2.3,center[1]],[center[0],center[1]-vals[2]*M*2.3],[center[0]-vals[1]*M*2.3,center[1]],[center[0],center[1]+vals[3]*M*2.3]];g.beginPath();pts.forEach((p,i)=>i?g.lineTo(...p):g.moveTo(...p));g.closePath();g.fillStyle='#e4eef0';g.fill();g.strokeStyle='#87b3b5';g.lineWidth=1.8;g.stroke();let names=['a','c','b','ρ'],colors=['#69509b','#c0783f','#14777b','#b8993c'];pts.forEach((p,i)=>{line(g,center,p,colors[i],3);circle(g,p,4,colors[i]);text(g,`${names[i]} ${vals[[0,2,1,3][i]].toFixed(3)}`,p[0]+(i===2?-7:8),p[1]+(i===1?-8:17),colors[i],11,i===2?'right':'left')});circle(g,center,3,'#1f2937');text(g,'link radii are parameter glyphs, not physical joint axes',w/2,h-14,'#697586',10,'center')}
function render(){let {a,b,c}=state;let p=point(),d=pointing(),query=atlas(a,b,c,norm(p)),S=shell(a,b,c,p,d),sol=ik(a,b,c,p,d),bands=intervalSet(a,b,c),alt=PointingMath.radialIntervals(a,b,c);let equal=bands.length===alt.length&&bands.every((x,i)=>x.every((v,j)=>Math.abs(v-alt[i][j])<1e-7));const fmt=n=>n.toFixed(3),controlValue=n=>n!==0&&Math.abs(n)<1e-4?n.toExponential(2):(`${n}`).replace(/\.0+$/,'');for(let k of Object.keys(limits))$('v_'+k).textContent=controlValue(state[k])+(k==='phi'||k==='theta'||k==='az'||k==='el'?'°':'');const sphereState=PointingMath.directionCoverage(a,b,c,p),cStatus=sphereState.status.toUpperCase()+' SPHERE',statusColor={full:'#087e7f',partial:'#b45b39',none:'#9a3446',unknown:'#756516'}[sphereState.status],directionStatus=S.decision==='yes'?'reachable':S.decision==='unknown'?'unresolved inequality':'unreachable';$('status').innerHTML=`<b style="color:${statusColor}">${cStatus}</b><div>Selected direction: ${directionStatus}</div><div>Wrist distance ${fmt(S.L)} in [${fmt(S.inner)}, ${fmt(S.outer)}]</div><div>Atlas / shell independent agreement: <strong>${equal?'PASS':'MISMATCH'}</strong></div>`;
let C=ctx('arm');drawArm(C.x,C.w,C.h,a,b,c,p,d,sol);
if (!PointingLabPreview) $('armread').textContent=`O = (0,0,0) · P = (${p.map(fmt).join(', ')}) · ${sol.valid&&sol.decision==='yes'?'Verified 5R source pose':sol.decision==='unknown'?'No verified pose · feasibility unresolved':'No assembled pose for selected direction'}${sol.valid&&sol.decision==='yes'?' · FK Δp '+sol.positionError.toExponential(1)+' · Δd '+sol.pointingError.toExponential(1)+(sol.singular?' · singular representative':''):''}`;
C=ctx('radii');drawRadii(C.x,C.w,C.h,query);$('radread').textContent=`Ordered normalized (a,b,c,ρ) = (${query.x.map(fmt).join(', ')}) · sum = 1`;
C=ctx('atlas');drawAtlas(C.x,C.w,C.h,query,a,b,c);$('atlasread').textContent=`u=${fmt(query.u)}, v=${fmt(query.v)}, w=${fmt(query.w)} · u≥0 & vw≤0: ${query.full?'yes':'no'} · geometric assemblability: ${query.assembly?'yes':'no'}`;
C=ctx('workspace');drawWorkspace(C.x,C.w,C.h);
$('sphereread').textContent=`Requested pointing (${d.map(fmt).join(', ')}) · ${S.decision==='yes'?'one feasible assembly exists':S.decision==='unknown'?'an analytical inequality remains unresolved':'no assembly for this direction'} · exact equality is shell-limit contact, not necessarily a workspace boundary.`;}
window.addEventListener('resize',()=>render());
document.querySelectorAll('[data-preset]').forEach(btn=>btn.addEventListener('click',()=>{beforeEdit('preset');physicalTarget=null;let v={default:[1,.8,.3,1],equal:[1,1,.3,.3],partial:[1,.8,.3,.3],empty:[2,.5,.2,1.5]}[btn.dataset.preset];['a','b','c','rho'].forEach((k,i)=>{state[k]=v[i];$(k).value=v[i]});state.az=0;state.el=0;$('az').value=0;$('el').value=0;render()}));
