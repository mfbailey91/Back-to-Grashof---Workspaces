"use strict";
(() => {
  const query=new URLSearchParams(location.search);
  if(query.get("lab")==="v2"&&query.get("family")==="A"&&
     query.get("workspace")==="limited"&&query.get("experiment")==="02e"){
    location.replace(new URL(document.currentScript.dataset.entry,location.href));
  }
})();
