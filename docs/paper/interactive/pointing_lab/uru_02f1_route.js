"use strict";
(() => {
  const q=new URLSearchParams(location.search);
  if(q.get("lab")==="v2"&&q.get("family")==="A"&&q.get("workspace")==="limited"&&q.get("experiment")==="02f1"){
    location.replace(new URL(document.currentScript.dataset.entry,location.href));
  }
})();
