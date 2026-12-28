const {createCanvas}=require('@napi-rs/canvas'),path=require('node:path'),fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const out=path.resolve(process.argv[2]),h=fs.readFileSync(out+'/URU_02B_Sections.html','utf8');
const data=h.match(/<script id="data".*?>(.*?)<\/script>/s)[1],code=h.match(/<script>(.*?)<\/script>/s)[1];
const nodes={data:{textContent:data},slice:{value:'0'},arm:{options:[],add(v){this.options.push(v)}}};
for(let i=0;i<3;i++)nodes["c"+i]=createCanvas(652,652);
const context=vm.createContext({document:{getElementById(s){return nodes[s]??={}}},Option:class{constructor(t,v){this.value=v;}}});
vm.runInContext(code,context);
assert.equal(nodes.arm.options.length,11);
console.log(nodes.n0.textContent,nodes.n1.textContent,nodes.n2.textContent);
nodes.jump.onclick();console.log(nodes.point.textContent);
for(let i=0;i<3;i++)fs.writeFileSync(out+"/panel"+i+".png",nodes["c"+i].toBuffer("image/png"));
for(let i=0;i<11;i++)for(let axes of ['012','021','120']){
 nodes.arm.value=String(i); nodes.plane.value=axes;nodes.arm.onchange();
 nodes.slice.value='26';nodes.slice.oninput();assert(nodes.n1.textContent.includes('0 unresolved'));
 nodes.jump.onclick();assert(nodes.point.textContent.includes('Recovered position'));
 nodes.center.onclick();assert.equal(nodes.slice.value,"0");
 const t=nodes.c2;t.getBoundingClientRect=()=>({left:0,top:0,width:652,height:652}); t.onclick({currentTarget:t,clientX:326,clientY:326});assert(nodes.point.textContent.includes('(0.00000, 0.00000, 0.00000)'));
}
console.log("PASS 11 arms x 3 planes, selection, pose, reset and canvas rendering in Node.");
nodes.arm.value="7";nodes.plane.value="120";nodes.arm.onchange();
const fig=createCanvas(1620,962),ctx=fig.getContext('2d');
ctx.fillStyle='#f6f8fa';ctx.fillRect(0,0,1620,962);
function label(x,y,txt,col='#182d42',size=28,weight=500,align='left'){ctx.fillStyle=col;ctx.font=weight+" "+size+"px Helvetica Neue, Arial, sans-serif";ctx.textAlign=align;ctx.fillText(txt,x,y)}
label(55,54,"WORK 02B     /     ARM 08     /     YZ SECTION AT X = 0     /     FIVE JOINT LIMITS","#006b60",23,700);
label(54,118,"Every unresolved point in this section has a valid pose","#182d42",48,700);
for(let k=0;k<2;k++){
 const x=72+775*k;ctx.fillStyle='white';ctx.fillRect(x-18,161,744,716);
 label(x+353,214,k?"Replay     /     325 recovered":"Release     /     325 unresolved","#244f72",33,600,"center");
 ctx.drawImage(nodes['c'+(k+1)],x+40,230,626,626)
}
const names=['Prior witness','Unresolved','Recovered witness','Outside first screen'];
['#244f72','#eda844','#00a383','#e5e9ee'].forEach((c,i)=>{const x=[137,455,770,1180][i];ctx.fillStyle=c;ctx.fillRect(x,911,24,24);label(x+38,934,names[i],'#263e53',26,500)});
fs.writeFileSync(out+"/URU_02B_Arm08.png",fig.toBuffer("image/png"));
