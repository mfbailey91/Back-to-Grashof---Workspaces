/* Physical FK and parent descriptors. The existing Family A route is independent. */
(function (root) {
  "use strict";
  const spec = {
    A: {groups:"URU", axes:"zyyzy", slots:[0,0,1,2,2], parent:"SURU", child:"UURU"},
    B: {groups:"RUU", axes:"zzyzy", slots:[0,1,1,2,2], parent:"SRUU", child:"URUU"},
    C: {groups:"UUR", axes:"zyzyy", slots:[0,0,1,1,2], parent:"SUUR", child:"UUUR"},
    D: {groups:"SRR", axes:"zyzyy", slots:[0,0,0,1,2], parent:"SSRR", child:"USRR"},
    F: {groups:"RSR", axes:"zzyxy", slots:[0,1,1,1,2], parent:"SRSR", child:"URSR"},
    G: {groups:"RRS", axes:"zyzyz", slots:[0,1,2,2,2], parent:"SRRS", child:"URRS"}
  };
  const dot = (a,b) => a.reduce((s,x,i) => s+x*b[i],0);
  const add = (a,b) => a.map((x,i) => x+b[i]);
  const sub = (a,b) => a.map((x,i) => x-b[i]);
  const scale = (a,s) => a.map(x => x*s);
  const norm = a => Math.hypot(...a);
  const cross = ([x,y,z],[a,b,c]) => [y*c-z*b,z*a-x*c,x*b-y*a];
  const unit = a => scale(a,1/norm(a));
  const column = (M,j) => M.map(row => row[j]);
  const product = (A,B) => A.map(row => B[0].map((_,j) => dot(row,column(B,j))));
  const rz = q => [[Math.cos(q),-Math.sin(q),0],[Math.sin(q),Math.cos(q),0],[0,0,1]];
  const ry = q => [[Math.cos(q),0,Math.sin(q)],[0,1,0],[-Math.sin(q),0,Math.cos(q)]];

  const rx = q => [[1,0,0],[0,Math.cos(q),-Math.sin(q)],[0,Math.sin(q),Math.cos(q)]];
  const rotations={x:rx,y:ry,z:rz}, columns={x:0,y:1,z:2};

  function fk(family,lengths,q) {
    const {slots, axes:axisLetters} = spec[family];
    let rotation = [[1,0,0],[0,1,0],[0,0,1]];
    let position = [0,0,0];
    const centers = [position], axisPoints = [], axes = [];
    let i = 0;
    for (const [slot,length] of lengths.entries()) {
      while (slots[i] === slot) {
        const axis = axisLetters[i];
        axes.push(column(rotation,columns[axis]));
        axisPoints.push(position);
        rotation = product(rotation,rotations[axis](q[i]));
        i++;
      }
      position = add(position,scale(column(rotation,0),length));
      centers.push(position);
    }
    return {position,direction:column(rotation,0),rotation,centers,axes,axisPoints};
  }

  function query(family,lengths,p) {
    const r = Math.hypot(p[0],p[1]), z = p[2], rho = norm(p);
    const size = lengths.reduce((x,y) => x+y,rho);
    const meridional = family !== "A" && family !== "D";
    const values = [...lengths,...(meridional ? [r,z] : [rho])].map(x => x/size);
    return {values,size,r,z,rho,meridional,axisSignature:spec[family].axes,
      groundZero:rho === 0,azimuth:r ? Math.atan2(p[1],p[0]) : 0};
  }
  root.PointingFamiliesSource = {fk,query,spec,add,sub,scale,dot,norm,cross,unit};
})(globalThis);
