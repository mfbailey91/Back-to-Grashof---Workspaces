/* Carry the reviewed cut selection independently of the physical request. */
"use strict";
const Uru02D2Route = (() => {
  const params=new URLSearchParams(location.search);
  const token=params.get("review02d2");
  const valid=typeof token==="string"&&/^[a-zA-Z0-9-]{1,28}:(?:B2|B2-cut|C-seeded|A-refined|Physical):(?:52|76):[0-3]:(?:T|4T):[0-9]$/.test(token);
  let original=null;
  if(valid){
    try{original=UruRequest.fromSearch(location.search);}catch{original=null;}
  }
  const fields=q=>JSON.stringify([q.lengths,q.limits,q.target,q.target_provenance,q.target_construction||null,
    q.direction,q.direction_provenance,q.coverage_mode||null,q.frame,q.units,q.solver_version]);
  const fingerprint=original&&fields(original);
  const hasOriginal=q=>Boolean(original&&q&&fields(q)===fingerprint);
  function link(href,request){
    if(!hasOriginal(request))return href;
    const url=new URL(href,location.href);
    url.searchParams.set("review02d2",token);
    return url.href;
  }
  function render(request=original){
    const host=document.getElementById("review02d2Context");
    if(!host||!original)return;
    const root=new URL(host.dataset.root,location.href);
    root.hash=token;
    const anchor=host.querySelector("a");
    anchor.href=root.href;
    host.querySelector("span").textContent=hasOriginal(request)
      ? "The Lab uses the physical reference. Candidate geometry is examined in the review."
      : "The live request has changed. Return to the reviewed request to inspect its archived evidence.";
    host.hidden=false;
  }
  if (original)document.addEventListener("DOMContentLoaded",()=>render(),{once:true});
  return {link,render};
})();
