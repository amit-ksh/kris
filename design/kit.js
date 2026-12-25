/* Kris UI kit. Same structure in every skin; all data is sample data, nothing touches the computer. */
(()=>{
const P={folder:"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",mail:"M4 6h16v12H4zM4 7l8 6 8-6",form:"M7 3h10v18H7zM10 8h4M10 12h4M10 16h2",search:"M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",image:"M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9h.01",note:"M5 4h14v16H5zM8 9h8M8 13h8M8 17h5",gear:"M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 3v3M12 18v3M3 12h3M18 12h3M6 6l2 2M16 16l2 2M6 18l2-2M16 8l2-2",mic:"M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3",check:"M5 12l4 4 10-10",key:"M8 11a4 4 0 1 0 0 .1M11 13l8 8M16 18l2-2",shield:"M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z",clock:"M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4l3 2"};
const ic=n=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${P[n]}"/></svg>`;
const tile=(n,c)=>`<span class="ico" style="--c:${c}">${ic(n)}</span>`;
const kbd=(...k)=>k.map(x=>`<kbd>${x}</kbd>`).join("");
const CMDS=[
 ["Suggested","Clean up Downloads","Downloads folder saaf kar do","folder","#3b82f6",["Read Downloads","Group 42 files","Ask before moving","Move into 5 folders"],"42 files, 5 folders"],
 ["Suggested","Send December invoice","Priya ko invoice bhej do","mail","#f43f5e",["Find the invoice","Write the email","Ask before sending","Send"],"Sent to Priya"],
 ["Suggested","Fill form from resume","Mera form bhar do","form","#8b5cf6",["Read resume.pdf","Match the fields","Fill 14 fields","Leave submit to you"],"14 fields filled"],
 ["Files","Find my presentation","Kal wali presentation kahan hai","search","#10b981",["Search recent files","Check dates","Open the match"],"Opened roadmap.pptx"],
 ["Files","Rename photos by date","Photos ke naam date se rakho","image","#f59e0b",["Read photo dates","Plan new names","Ask before renaming","Rename"],"128 photos renamed"],
 ["Write","Summarise meeting notes","Notes ka summary banao","note","#06b6d4",["Open notes","Write five points","Save a copy"],"Summary saved"],
 ["Kris","Open settings","Settings kholo","gear","#64748b",["Open settings"],"Settings open"]];

function palette(el){
  el.classList.add("pal","surface");
  el.innerHTML=`<div class="pal-top"><span class="orb"></span><input aria-label="Ask Kris" placeholder="Ask Kris anything…" autocomplete="off" role="combobox" aria-expanded="true"><button class="icbtn" aria-label="Speak">${ic("mic")}</button></div><div class="pal-body"><div class="pal-list" role="listbox"></div><div class="pal-run" hidden></div></div><div class="pal-foot"><span class="pal-state"><i></i>Ready</span><span class="keys">Run ${kbd("↵")} Move ${kbd("↑","↓")} Back ${kbd("esc")}</span></div>`;
  const q=el.querySelector("input"),list=el.querySelector(".pal-list"),run=el.querySelector(".pal-run"),state=el.querySelector(".pal-state");
  let sel=0,shown=CMDS,job=0;
  const status=(t,c="")=>{state.className="pal-state "+c;state.innerHTML="<i></i>"+t};
  function draw(){
    const s=q.value.trim().toLowerCase();shown=CMDS.filter(c=>(c[1]+" "+c[2]).toLowerCase().includes(s));sel=Math.min(sel,Math.max(0,shown.length-1));
    let g="";list.innerHTML=shown.map((c,i)=>(c[0]!==g?`<p class="group">${g=c[0]}</p>`:"")+`<div class="item${i===sel?" on":""}" role="option" aria-selected="${i===sel}" data-i="${i}">${tile(c[3],c[4])}<span class="t">${c[1]}<small>${c[2]}</small></span><span class="meta">${i===sel?kbd("↵"):c[0]==="Kris"?"Command":"Task"}</span></div>`).join("")||`<p class="empty">No match. Press ↵ to ask Kris anyway.</p>`;
    list.querySelector(".on")?.scrollIntoView&&(list.scrollTop=Math.max(0,list.querySelector(".on").offsetTop-list.clientHeight/2));
  }
  function back(){job++;run.hidden=true;list.hidden=false;status("Ready")}
  async function start(c){
    if(!c)c=["","Your request",q.value,"search","#10b981",["Read the screen","Plan the steps","Ask before acting"],"Plan ready"];
    const me=++job,wait=ms=>new Promise((ok,no)=>setTimeout(()=>me===job?ok():no(),ms));
    list.hidden=true;run.hidden=false;
    const view=n=>run.innerHTML=`<div class="run-head">${tile(c[3],c[4])}<span class="t">${c[1]}<small>“${c[2].replace(/</g,"&lt;")}”</small></span></div><ul class="trail">${c[5].map((s,i)=>`<li class="${i<n?"done":i===n?"now":""}">${s}</li>`).join("")}</ul><div class="meter"><i style="width:${Math.round(n/c[5].length*100)}%"></i></div>`;
    try{for(let i=0;i<c[5].length;i++){view(i);const ask=c[5][i].startsWith("Ask");status(ask?"Waiting for you (demo approves)":"Working",ask?"wait":"busy");await wait(ask?1500:850)}
      view(c[5].length);run.insertAdjacentHTML("beforeend",`<div class="done-line">${ic("check")} Ho gaya. ${c[6]}.</div>`);status("Done","ok")}catch{}
  }
  q.addEventListener("input",()=>{sel=0;back();draw()});
  q.addEventListener("keydown",e=>{
    if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();if(!shown.length)return;sel=(sel+(e.key==="ArrowDown"?1:-1)+shown.length)%shown.length;draw()}
    else if(e.key==="Enter"){e.preventDefault();start(shown[sel])}else if(e.key==="Escape"){q.value="";back();draw()}});
  list.addEventListener("click",e=>{const i=e.target.closest(".item");if(i){sel=+i.dataset.i;draw();start(shown[sel])}});
  draw();
  addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();q.focus()}});
}
const approval=el=>{el.classList.add("surface","pad");el.innerHTML=`<div class="run-head">${tile("shield","#f59e0b")}<span class="t">Move 42 files?<small>Needs your approval</small></span></div><dl><div><dt>From</dt><dd>Downloads</dd></div><div><dt>Into</dt><dd>5 folders</dd></div><div><dt>Deleted</dt><dd>Nothing</dd></div></dl><div class="btns"><button class="b ghost">Cancel ${kbd("esc")}</button><button class="b primary">Approve ${kbd("↵")}</button></div>`};
const settings=el=>{el.classList.add("surface","pad");const row=(i,c,t,s,end)=>`<div class="set">${tile(i,c)}<span class="t">${t}<small>${s}</small></span>${end}</div>`,sw=(on,l)=>`<button class="sw" role="switch" aria-checked="${on}" aria-label="${l}"></button>`;
  el.innerHTML=`<p class="group">Preferences</p>${row("mic","#f43f5e","Spoken replies","Kris answers aloud",sw(true,"Spoken replies"))}${row("shield","#f59e0b","Ask before moving","Sending and deleting always ask",sw(true,"Ask before moving"))}${row("clock","#8b5cf6","Keep history","On this computer only",sw(false,"Keep history"))}<p class="group">Language</p><div class="seg" role="group"><button class="on">Auto</button><button lang="hi">हिन्दी</button><button>English</button></div>`};
const signin=el=>{el.classList.add("surface","pad");el.innerHTML=`<div class="sign-head"><span class="orb big"></span><h3>Welcome to Kris</h3><p>Choose how to start</p></div><button class="b primary wide">${ic("key")} Use my Sarvam key</button><button class="b ghost wide">Use SARVAM_API_KEY</button><button class="b ghost wide">Explore the demo</button><p class="fine">Your key stays in this computer's keychain.</p>`};
const toasts=el=>{el.classList.add("stack");el.innerHTML=[["check","#10b981","Ho gaya","42 files sorted into 5 folders","Undo"],["clock","#f59e0b","Waiting for you","Send the invoice to Priya?","Review"],["key","#f43f5e","Key not accepted","Copy it again from the dashboard","Fix"]].map(([i,c,t,s,a])=>`<div class="toast surface">${tile(i,c)}<span class="t">${t}<small>${s}</small></span><button class="b ghost sm">${a}</button></div>`).join("")};
const bar=el=>{el.classList.add("stack");el.innerHTML=[["","Bataiye, kya karna hai?"],["busy","Grouping 42 files…"],["wait","Move kar doon?"],["ok","Ho gaya. 42 files."]].map(([s,t])=>`<div class="pill surface ${s}"><span class="orb"></span><span class="t">${t}</span><button class="icbtn" aria-label="${s?"Stop":"Speak"}">${s&&s!=="ok"?"■":ic("mic")}</button></div>`).join("")};
const buttons=el=>{el.classList.add("surface","pad");el.innerHTML=`<p class="group">Buttons</p><div class="btns"><button class="b primary">Primary</button><button class="b ghost">Secondary</button><button class="b danger">Stop</button><button class="b ghost" disabled>Disabled</button></div><p class="group">Keys</p><div class="btns keys">${kbd("Ctrl","Alt","K")}</div><p class="group">Field</p><input class="field" placeholder="Type a task…" aria-label="Task"><p class="group">Icons</p><div class="btns">${Object.keys(CMDS.reduce((o,c)=>(o[c[3]]=c[4],o),{})).map(n=>tile(n,CMDS.find(c=>c[3]===n)[4])).join("")}</div>`};
const K={palette,approval,settings,signin,toasts,bar,buttons};
addEventListener("DOMContentLoaded",()=>{
  document.querySelectorAll("[data-kit]").forEach(e=>K[e.dataset.kit](e));
  document.addEventListener("click",e=>{const s=e.target.closest(".sw");if(s)s.setAttribute("aria-checked",s.getAttribute("aria-checked")!=="true");const g=e.target.closest(".seg button");if(g)[...g.parentNode.children].forEach(b=>b.classList.toggle("on",b===g))});
  /* soft light that follows the pointer across surfaces */
  document.addEventListener("pointermove",e=>{const s=e.target.closest?.(".surface");if(!s)return;const r=s.getBoundingClientRect();s.style.setProperty("--mx",e.clientX-r.left+"px");s.style.setProperty("--my",e.clientY-r.top+"px")},{passive:true});
});
})();
