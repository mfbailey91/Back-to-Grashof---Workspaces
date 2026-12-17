/* Usage: node audit_02b.cjs /path/to/Back-to-Grashof-URU-02B /path/to/output */
const fs=require("fs"), path=require("path");
const base=path.resolve(process.argv[2]), out=path.resolve(process.argv[3]);
fs.mkdirSync(out,{recursive:true});
const lab=path.join(base,'docs/paper/interactive/pointing_lab');
const M=require(lab+'/uru_model.js'), P=require(lab+'/uru_position.js'), I=require(lab+'/uru_inverse.js');
const atlas=fs.readFileSync(path.join(base,'results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_verified_release/meshes/atlas.csv'),'utf8').trim().split(/\r?\n/).slice(1);
const limits=M.profiles.five;
const records=[];

let maxResidual=0;
for(const row of atlas){
 const [id,name,a,b,c,n,count,ir,ifv,lr,lf,yes,unknown]=row.split(',');
 const l=[+a,+b,+c], m=M.fields(l,limits), h=2*(m.scale*1.035)/n, dirs=M.directions(+count),probe=I.makeProbe(l,limits);
 const t={id,yes:0,no:0,unknown:0,recovered:0,negHeadingTested:0,negHeadingFeasible:0,correctedFeasible:0,correctedUnknown:0};
 for(let k=-n/2;k<=n/2;k++)for(let j=-n/2;j<=n/2;j++)for(let i=-n/2;i<=n/2;i++){
  const p=[i*h,j*h,k*h];if(m.reach(...p)<=0)continue;
  const pos=P.decide(l,p,limits); t[pos.decision.toLowerCase()]++;
  if(pos.decision==="UNKNOWN"){
   let q=null;
   for(const d of dirs)if(probe(...p,...d)){
    const result=I.solve(l,p,d,limits);
    if(result.status==="YES"){
     q=result.q; const alt=P.independentPosition(l,q);
     const err=Math.hypot(...alt.map((v,i)=>v-p[i]));
     maxResidual=Math.max(maxResidual,result.residual,err);
     if(err>1e-9 || q.some((x,i)=>x<limits[i][0]*Math.PI/180-1e-14||x>limits[i][1]*Math.PI/180+1e-14)) throw Error("Invalid witness");
     t.recovered++; break;
    }
   }
  }
  if(i<0 && m.full(...p)>m.eps){
   const d=P.fiveStopFullExclusion(l,limits,p).missing_direction;
   if(!d)continue;
   t.negHeadingTested++;
   if(I.solve(l,p,d,limits).status==="YES")t.negHeadingFeasible++;
   const correct=P.fiveStopFullExclusion(l,limits,p.map(x=>-x)).missing_direction.map(x=>-x);
   const result=I.solve(l,p,correct,limits);
   if(result.status==="YES")t.correctedFeasible++;
   if(result.status==="UNKNOWN")t.correctedUnknown++;
  }
 }
 if(t.unknown!==+unknown||t.yes!==+yes)throw Error("Atlas mismatch on "+id);
 console.log(t);records.push(t);
}
console.log({maxResidual});fs.writeFileSync(path.join(out,"audit.json"),JSON.stringify({records,maxResidual},null,2));