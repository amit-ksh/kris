/* Kris interface. Everything from the model or the screen is inserted as escaped text only. */
(()=>{
const $=id=>document.getElementById(id);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const P={folder:"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",mail:"M4 6h16v12H4zM4 7l8 6 8-6",form:"M7 3h10v18H7zM10 8h4M10 12h4M10 16h2",search:"M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4",image:"M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4",note:"M5 4h14v16H5zM8 9h8M8 13h8M8 17h5",mic:"M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3",key:"M8 11a4 4 0 1 0 0 .1M11 13l8 8M16 18l2-2",term:"M4 5h16v14H4zM8 10l3 2-3 2M13 15h4",play:"M8 5l11 7-11 7z",shield:"M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z",globe:"M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM4 12h16M12 4c2.5 2.5 2.5 13.5 0 16M12 4c-2.5 2.5-2.5 13.5 0 16",spark:"M12 4l1.8 6.2L20 12l-6.2 1.8L12 20l-1.8-6.2L4 12l6.2-1.8z",lines:"M5 7h14M5 12h14M5 17h9",plug:"M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4",wave:"M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4"};
const svg=n=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${P[n]}"/></svg>`;
const ico=(n,c)=>`<span class="ico" style="--c:${c}">${svg(n)}</span>`;
const tick=`<svg viewBox="0 0 24 24"><path d="M5 12.500l4.500 4.500L19 7.500"/></svg>`;
const dark=matchMedia("(prefers-color-scheme: dark)");
function paint(){const t=S?.settings.theme||"auto";document.documentElement.dataset.mode=t==="auto"?(dark.matches?"night":"day"):t}
dark.addEventListener("change",paint);
/* the window is only as tall as what is in it */
let lastHeight=0;
function fit(){if(document.body.classList.contains("compact"))return;const h=Math.ceil($("win").offsetHeight)+32;if(h>60&&h!==lastHeight){lastHeight=h;call("resize",{h})}}
const title=text=>{$("slot").innerHTML=`<span class="title">${esc(text)}</span>`};
const SUGGEST=[
 ["Clean up Downloads","Sort my Downloads folder into folders by file type","folder","#3b82f6"],
 ["Find a file","Find my resume in Documents","search","#10b981"],
 ["Write in Notepad","Open Notepad and write today's to-do list","note","#06b6d4"],
 ["Fill this form","Fill in the form in this window, but do not submit it","form","#8b5cf6"],
 ["Organise photos","Sort my Pictures into folders by year","image","#f59e0b"],
 ["Draft an email","Write a polite follow-up email in this window","mail","#f43f5e"]];
const COPIED=["Translate copied text","Whatever you last copied","globe","#14a38c"];
const DOCS=[{action:"document",name:"Read a document",sub:"Summarise or question a PDF, bill or photo",icon:"note",c:"#0a84ff"},
 {action:"document",fill:true,name:"Fill the form in front from a document",sub:"You check every value before it is typed",icon:"form",c:"#8b5cf6"}];
let doc=null;             // the document being worked with
let song=null,songTimers=[];
let routines=[],offer=null,board={jobs:[],queued:[],limit:3};
let text=null;            // the translation, explanation or plan being shown
let how="do";             // do it, show me, or preview

let api=null,S=null,view="",run=null,recording=false,micTimer=0;
function micOff(){recording=false;clearTimeout(micTimer);const m=$("mic"),w=$("wave");if(m){m.classList.remove("rec");m.disabled=false}if(w)w.hidden=true}
function cancelMic(){if(recording){micOff();mark();state("Ready");call("mic_cancel")}}
const call=(name,data={})=>{if(name==="stop"&&run&&!run.result){state("Stopping…","wait");$("pilltext").textContent="Stopping…"}return new Promise(ok=>api.call(name,JSON.stringify(data),r=>ok(r?JSON.parse(r):null)))};

function state(){}          // the status line was removed; the pointer and the feather say what is happening
function mark(cls=""){$("mark").className="mark "+cls}
function toast(text,action){
  const t=document.createElement("div");t.className="toast";t.innerHTML=`<span>${esc(text)}</span>`;
  if(action){const b=document.createElement("button");b.className="b sm";b.textContent=action[0];b.onclick=()=>{action[1]();t.remove()};t.append(b)}
  $("toasts").append(t);setTimeout(()=>{t.classList.add("out");setTimeout(()=>t.remove(),320)},action?12000:4000);
}
function burst(){
  if(matchMedia("(prefers-reduced-motion: reduce)").matches)return;
  for(let i=0;i<14;i++){const f=document.createElement("i"),a=i/14*6.283;f.className="burst";f.style.cssText=`left:${innerWidth/2}px;top:${innerHeight*.6}px;--x:${Math.cos(a)*(90+i%3*50)}px;--y:${Math.sin(a)*(60+i%4*30)-40}px;--r:${i*47}deg`;document.body.append(f);setTimeout(()=>f.remove(),950)}
}

function show(name){
  cancelMic();
  if((view==="board")!==(name==="board"))call("board_view",{open:name==="board"});
  view=name;
  document.querySelectorAll("#tabs button").forEach(b=>b.classList.toggle("on",b.dataset.go===name||((name==="run"||name==="board")&&b.dataset.go==="home")));
  $("tabs").hidden=!S.signed_in;
  $("slot").innerHTML="";
  $("view").innerHTML=`<div class="view"></div>`;
  ({welcome,home,run:drawRun,history,settings,text:drawText,doc:drawDoc,routines:drawRoutines,offer:drawOffer,board:drawBoard,song:drawSong})[name]($("view").firstChild);
}

/* ---------- sign in ---------- */
function welcome(el,mode="choose",error=""){
  title("");
  const opt=(m,i,c,t,s)=>`<button class="item" data-way="${m}">${ico(i,c)}<span class="t">${t}<small>${s}</small></span><span class="chev"></span></button>`;
  let head="",body="";
  if(mode==="choose"){head=`<h2>Welcome to Kris</h2><p class="sub">How would you like to start?</p>`;body=`<div class="box stagger">
    ${opt("key","key","#14a38c","Use my Sarvam API key","Recommended. Stored in your system keychain")}
    ${S.env_key?opt("env","term","#0a84ff","Use SARVAM_API_KEY","Found in your environment or .env file"):""}
    ${opt("custom","plug","#a259e6","Connect my own agent","Any OpenAI-compatible model, local or hosted")}
    ${opt("demo","play","#f08c00","Explore the demo","Practice files only. No key needed")}</div>`}
  if(mode==="key"){head=`<h2>Your Sarvam key</h2><p class="sub">It is kept in your system keychain.</p>`;body=`<form><input class="field" id="k" type="password" autocomplete="off" placeholder="Paste your API key" aria-label="API key"><button class="b primary wide" id="go">Verify and continue</button></form>
    <p class="fine"><a class="link" data-open="keys">Get a key from the Sarvam dashboard ↗</a></p>`}
  if(mode==="custom"){const c=S.settings.custom;head=`<h2>Your own agent</h2><p class="sub">Tasks and the text on screen are sent to this server.</p>`;body=`<form>
    <label class="lbl" for="u">Server address</label><input class="field" id="u" value="${esc(c.base_url)}" placeholder="http://localhost:11434/v1">
    <label class="lbl" for="m">Model name (it must support tool calling)</label><input class="field" id="m" value="${esc(c.model)}" placeholder="llama3.1">
    <label class="lbl" for="ck">API key (leave empty for a local server)</label><input class="field" id="ck" type="password" autocomplete="off">
    <div class="box"><div class="set"><span class="t">Model can read screenshots</span><button type="button" class="sw" id="vis" role="switch" aria-checked="${c.vision}" aria-label="Model can read screenshots"></button></div></div>
    <button class="b primary wide" id="go">Test and connect</button></form>`}
  el.innerHTML=`<div class="welcome"><div class="appicon"></div>${head}${body}${error?`<p class="error">✕ ${esc(error)}</p>`:""}${mode!=="choose"?`<button class="b sm back" data-way="choose">Back</button>`:""}</div>`;
  el.onclick=e=>{const m=e.target.closest("[data-way]");
    if(e.target.closest("#vis")){const v=e.target.closest("#vis");v.setAttribute("aria-checked",v.getAttribute("aria-checked")!=="true");return}
    if(e.target.closest("[data-open]"))return call("open_keys");
    if(!m)return;const v=m.dataset.way;
    if(v==="env"||v==="demo"){m.disabled=true;call("signin",{mode:v})}else welcome(el,v)};
  const f=el.querySelector("form");
  if(f){f.querySelector("input").focus();f.onsubmit=e=>{e.preventDefault();const go=$("go");
    const data=mode==="key"?{mode,key:$("k").value.trim()}:{mode,base_url:$("u").value.trim(),model:$("m").value.trim(),key:$("ck").value.trim(),vision:$("vis").getAttribute("aria-checked")==="true"};
    if(mode==="key"&&!data.key){$("k").classList.add("shake");setTimeout(()=>$("k").classList.remove("shake"),450);return}
    go.disabled=true;go.classList.add("loading");pending={el,mode};call("signin",data)}}
}
let pending=null;

/* ---------- ask ---------- */
let sel=-1,rows=[];
function home(el){
  $("slot").innerHTML=`<input id="q" placeholder="Ask Kris anything…" autocomplete="off" aria-label="Task" spellcheck="false">
    <button class="icbtn" id="mic" aria-label="Speak your task" title="${S.voice?"Speak (click again when done)":"Voice needs a Sarvam key"}" ${S.voice?"":"disabled"}>${svg("mic")}</button>
    <button class="icbtn" id="talk" aria-label="Talk with Kris" title="${S.voice?"Talk with Kris (Ctrl Alt T)":"Voice needs a Sarvam key"}" ${S.voice?"":"disabled"}>${svg("wave")}</button>`;
  $("talk").onclick=()=>call("talk");
  const picked=S.selection||"",lang=()=>S.settings.translate_to;
  const options=Object.entries(S.languages||{}).map(([code,name])=>`<option value="${esc(code)}" ${code===lang()?"selected":""}>${esc(name)}</option>`).join("");
  const modes=[["auto","Auto","Pointer only when visible"],["watch","Watch","Always show the pointer"],["background","Background","Quiet, reports in the corner"]];
  const hows=[["do","Do it","Kris does the task"],["guide","Show me","Kris points, you do it"],["preview","Preview","Plan only, nothing is touched"],["ask","Ask","A question about the window"]];
  const practice=S.signed_in==="demo";if(practice)how="do";
  const hint=()=>how==="do"?modes.find(x=>x[0]===S.settings.work_mode)?.[2]||"":hows.find(x=>x[0]===how)[2];
  const pills=(list,attr,on)=>list.map(([v,n,d])=>`<button role="radio" data-${attr}="${v}" aria-checked="${on===v}" title="${d}">${n}</button>`).join("");
  const live=board.jobs.filter(j=>j.status==="working"||j.status==="waiting").length||(run&&!run.result?1:0);
  el.innerHTML=`${live||board.jobs.length||board.queued.length?`<button class="running" id="viewtasks"><span class="mark thinking"></span><span class="t">${live?`${live} task${live>1?"s":""} running`:"Tasks finished"}<small>${live?"Type another and a clone takes it":"See what they did"}</small></span><span class="chev"></span></button>`:""}<div class="modes">${practice?"":`<span class="grp" role="radiogroup" aria-label="What Kris does">${pills(hows,"how",how)}</span>`}<span class="grp" id="workgrp" role="radiogroup" aria-label="How Kris works" ${how==="do"?"":"hidden"}>${pills(modes,"work",S.settings.work_mode)}</span><span id="modehint">${hint()}</span></div>
  <div class="wave" id="wave" hidden>${"<i></i>".repeat(40)}</div>${picked?`<div class="selection"><span class="quote">${esc(picked)}</span><select class="field" id="lang" aria-label="Translate to">${options}</select><button class="x" id="dropsel" aria-label="Forget selected text" title="Forget selected text"><svg viewBox="0 0 24 24"><path d="M7 7l10 10M17 7L7 17"/></svg></button></div>`:""}<p class="group" id="heading"></p><div class="list" id="list"></div>`;
  const q=$("q"),demo=S.signed_in==="demo",DEMO="Clean up the practice Downloads folder";
  const glide=()=>{const hl=$("hl"),on=$("list").querySelectorAll(".item")[sel];if(!hl)return;
    $("list").querySelectorAll(".item").forEach((b,i)=>{b.classList.toggle("on",i===sel);b.querySelector(".enter").hidden=i!==sel});
    if(on){hl.style.opacity=1;hl.style.height=on.offsetHeight+"px";hl.style.transform=`translateY(${on.offsetTop}px)`;on.scrollIntoView({block:"nearest"})}else hl.style.opacity=0};
  const draw=()=>{const typed=q.value.trim(),s=typed.toLowerCase();
    if(demo){rows=[{task:DEMO,name:"Sort the practice Downloads folder",sub:"Real safety checks on throwaway files",icon:"folder",c:"#0a84ff"}];sel=0;$("heading").textContent="Demo"}
    else{rows=SUGGEST.filter(x=>(x[0]+x[1]).toLowerCase().includes(s)).map(x=>({task:x[1],name:x[0],sub:x[1],icon:x[2],c:x[3]}));
      const name=(S.languages||{})[lang()]||"Hindi";
      const about=picked?[{action:"translate",name:"Translate to "+name,sub:"Selected text",icon:"globe",c:"#14a38c"},
        {action:"explain",name:"Explain this",sub:"Selected text",icon:"spark",c:"#a259e6"},
        {action:"summarise",name:"Summarise this",sub:"Selected text",icon:"lines",c:"#0a84ff"}]
        :[...DOCS,{action:"translate",source:"clipboard",name:COPIED[0]+" to "+name,sub:COPIED[1],icon:COPIED[2],c:COPIED[3]}];
      const matching=about.filter(r=>(r.name+r.sub).toLowerCase().includes(s));
      const saved=routines.filter(r=>r.name.toLowerCase().includes(s)).map(r=>({task:r.task,name:r.name,sub:"Routine · "+r.task,icon:"spark",c:"#f08c00"}));
      rows=picked?(typed?matching.concat(rows):matching):saved.concat(rows,matching);
      if(typed){rows.unshift({task:typed,name:typed,sub:"Ask Kris",icon:"play",c:"#14a38c"});sel=0}
      else sel=picked?0:-1;                         // an empty Enter never starts a task; reading your selection is safe
      $("heading").textContent=typed?"Top hit":picked?"Selected text":"Suggestions"}
    $("list").innerHTML=`<div class="hl" id="hl"></div>`+rows.map((r,i)=>`<button class="item" style="--i:${i}">${ico(r.icon,r.c)}<span class="t">${esc(r.name)}<small>${esc(r.sub)}</small></span><kbd class="enter" hidden>↵</kbd></button>`).join("");
    glide()};
  q.oninput=()=>{$("list").classList.remove("stagger");draw()};
  q.onkeydown=e=>{if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();if(rows.length){const d=e.key==="ArrowDown"?1:-1;sel=sel<0?(d>0?0:rows.length-1):(sel+d+rows.length)%rows.length;glide()}}
    if(e.key==="Enter"&&!e.ctrlKey){e.preventDefault();if(rows[sel])choose(rows[sel])}};
  const at=e=>[...$("list").querySelectorAll(".item")].indexOf(e.target.closest(".item"));
  $("list").onclick=e=>{const i=at(e);if(i>=0)choose(rows[i])};
  if(picked){$("dropsel").onclick=()=>{S.selection="";call("forget_selection");show("home")};
    $("lang").onchange=async e=>{S=await call("settings",{values:{translate_to:e.target.value}});draw();q.focus()}}
  $("list").onpointermove=e=>{const i=at(e);if(i>=0&&i!==sel){sel=i;glide()}};
  const finish=()=>{recording=false;clearTimeout(micTimer);$("mic").classList.remove("rec");$("mic").disabled=true;mark("thinking");state("Turning speech into text","busy");call("mic_stop")};
  $("mic").onclick=()=>{if(recording)return finish();
    recording=true;$("mic").classList.add("rec");$("wave").hidden=false;mark("listening");state("Listening. Click the mic when done","busy");
    micTimer=setTimeout(finish,29000);call("mic_start")};
  el.querySelectorAll("[data-work]").forEach(b=>b.onclick=async()=>{
    el.querySelectorAll("[data-work]").forEach(x=>x.setAttribute("aria-checked",x===b));
    S=await call("settings",{values:{work_mode:b.dataset.work}});$("modehint").textContent=hint();q.focus()});
  el.querySelectorAll("[data-how]").forEach(b=>b.onclick=()=>{how=b.dataset.how;
    el.querySelectorAll("[data-how]").forEach(x=>x.setAttribute("aria-checked",x===b));$("workgrp").hidden=how!=="do";$("modehint").textContent=hint();q.placeholder=how==="ask"?"Ask about the window in front…":"Ask Kris anything…";q.focus()});
  if($("viewtasks"))$("viewtasks").onclick=()=>show(board.jobs.length||board.queued.length?"board":"run");
  $("list").classList.add("stagger");draw();q.focus();
  call("routines").then(r=>{if(r&&view==="home"&&r.routines.length!==routines.length){routines=r.routines;draw()}else if(r)routines=r.routines});
}
function level(v){const bars=document.querySelectorAll("#wave i");bars.forEach((b,i)=>{const mid=1-Math.abs(i-20)/22;b.style.height=4+v*30*mid*(.5+Math.random()*.7)+"px"})}

/* ---------- running ---------- */
function start(task,spoken=false,scheduled=false){
  if(!task)return;
  if(/\bsing\b|gaana|गाना|गीत/i.test(task)&&run&&!run.result)return call("sing",{task});
  if(run&&!run.result){                      // busy: a clone takes it
    if(how!=="do"&&!spoken)return toast("Finish or stop the running task first.");
    return call("add_task",{task}).then(r=>{if(!r.ok)toast("That could not be started.");else if(!r.offered)show("board")})}
  const way=spoken&&how==="preview"?"do":how;       // something said aloud is meant to happen
  if((way==="preview"||way==="ask")&&S.signed_in!=="demo")return look(way,task);
  run={task,steps:[],notes:[],card:null,result:null,thinking:true,undo:false};mark("thinking");state("Working","busy");$("pilltext").textContent="Thinking…";$("pillsub").textContent=task;
  show("run");call("run",{task,how:way,spoken,scheduled});
}
/* a plan or an answer: text only, nothing on the computer changes */
function look(action,task){run=null;text={action,task,waiting:true};mark("thinking");show("text");return call(action,{task})}
function drawRun(el){
  if(!run)return home(el);
  title(run.result?"Finished":"Working on it");
  el.innerHTML=`<div class="task">${ico("play","#14a38c")}<span class="t">${esc(run.task)}${run.notes.map(n=>`<small>+ ${esc(n)}</small>`).join("")}</span>${run.result?"":`<button class="b sm" id="more">Add a task</button><button class="b sm danger" id="stop">Stop</button>`}</div><ul class="trail" id="trail"></ul><div id="live"></div>
    ${run.result?"":`<form class="note" id="noteform"><input class="field" id="note" autocomplete="off" aria-label="Correct or add something" placeholder="Correct or add something while Kris works…"><button class="b sm">Send</button></form>`}`;
  run.steps.forEach((s,i)=>step(i,s));live();
  const s=$("stop");if(s)s.onclick=()=>call("stop");
  if($("more"))$("more").onclick=()=>show("home");
  const f=$("noteform");if(f)f.onsubmit=e=>{e.preventDefault();const v=$("note").value.trim();$("note").value="";
    if(!v)return call("resume");
    if(run.card?.type==="approval"){run.card=null;live()}
    call("note",{text:v});toast("Got it. I will use that before the next step.")};
}
function step(n,s){
  const trail=$("trail");if(!trail)return;
  let li=trail.children[n];if(!li){li=document.createElement("li");trail.append(li)}
  li.className=s.state;li.innerHTML=(s.state==="done"?`<svg class="tick" viewBox="0 0 24 24"><path d="M4 12l5 5L20 6"/></svg>`:"")+esc(s.text)+(s.note?`<small>${esc(s.note)}</small>`:"");
  li.scrollIntoView({block:"nearest"});
}
function live(){
  const el=$("live");if(!el)return;const c=run.card,r=run.result;el.innerHTML="";
  const printed=(run.output||[]).map(o=>`<pre class="output"><b>${esc(o.command)}</b>\n${esc(o.text)}</pre>`).join("");
  if(c?.type==="approval"){
    el.innerHTML=`<div class="card ask-card" role="alertdialog" aria-label="Approval needed"><div class="head">${ico("shield","#f08c00")}<h3>${esc(c.title)}</h3></div><ul>${c.detail.map(d=>`<li>${esc(d)}</li>`).join("")}</ul><div class="countdown"><i style="animation-duration:${c.seconds}s"></i></div>
      <div class="two"><button class="b" id="no">Cancel <kbd>esc</kbd></button><button class="b primary" id="yes">Approve <kbd>Ctrl ↵</kbd></button></div></div>`;
    $("no").onclick=()=>answer(false);$("yes").onclick=()=>answer(true);
  }else if(c?.type==="question"){
    el.innerHTML=`<div class="card"><div class="head">${ico("note","#0a84ff")}<h3>${esc(c.text)}</h3></div><form class="row"><input class="field" id="ans" style="flex:1" autocomplete="off" aria-label="Your answer"><button class="b primary">Reply</button></form></div>`;
    el.querySelector("form").onsubmit=e=>{e.preventDefault();answer($("ans").value.trim())};$("ans").focus();
  }else if(r){
    $("noteform")?.remove();
    const heading=r.status==="stopped"?"Stopped":r.status!=="done"?"That did not work":run.steps.some(s=>s.state==="refused")?"Finished without that step":"Done";
    const glyph=r.status==="done"?"M5 12.500l4.500 4.500L19 7.500":r.status==="stopped"?"M9 9h6v6H9z":"M8 8l8 8M16 8l-8 8";
    title(r.status==="done"?"Finished":r.status==="stopped"?"Stopped":"Problem");
    el.innerHTML=`<div class="result ${r.status}"><span class="badge"><svg class="check" viewBox="0 0 24 24"><path d="${glyph}"/></svg></span><b>${heading}</b><p>${esc(r.summary)}</p></div>
      <div class="actions"><button class="b primary" id="again">New task <kbd>↵</kbd></button>${run.undo?`<button class="b" id="undo">Undo file moves</button>`:""}</div>`;
    $("again").onclick=()=>{run=null;show("home")};const u=$("undo");if(u)u.onclick=async()=>{u.disabled=true;toast((await call("undo")).message);run.undo=false;u.remove()};
    $("again").focus();
  }else if(run.thinking)el.innerHTML=`<span class="dots" aria-label="Thinking"><i></i><i></i><i></i></span>`;
  if(printed)el.insertAdjacentHTML("afterbegin",printed);
  el.scrollIntoView({block:"end"});
}
function answer(value){const c=run?.card;if(!c)return;run.card=null;run.thinking=true;mark("thinking");state("Working","busy");live();call("reply",{id:c.id,value})}

/* ---------- translate, explain, summarise ---------- */
function choose(row){
  if(!row.action)return start(row.task);
  if(row.action==="document")return call("pick_document",{fill:!!row.fill});
  text={action:row.action,source:row.source,waiting:true};mark("thinking");state("Working","busy");show("text");
  call("text",{action:row.action,source:row.source,language:S.settings.translate_to});
}
function drawText(el){
  if(!text)return home(el);
  const titles={translate:"Translation",explain:"Explanation",summarise:"Summary",preview:"The plan",ask:"Answer"};title(titles[text.action]);
  if(text.waiting){el.innerHTML=`<span class="dots" aria-label="Working"><i></i><i></i><i></i></span>`;return}
  el.innerHTML=`<div class="card"><div class="answer ${text.ok?"":"bad"}" id="answer">${esc(text.text)}</div></div>${text.cut?`<p class="below">Only the first 4,000 characters were translated.</p>`:""}
    <div class="actions">${text.ok?`${text.action==="preview"?`<button class="b primary" id="doit">Do it</button>`:""}<button class="b ${text.action==="preview"?"":"primary"}" id="copy">Copy</button>${text.replace?`<button class="b" id="replace">Replace selection</button>`:""}${text.speak?`<button class="b" id="say">Speak</button>`:""}`:""}<button class="b" id="back">Done</button></div>`;
  $("back").onclick=()=>show("home");
  if(!text.ok)return;
  $("copy").onclick=async()=>{await call("copy");toast("Copied")};$("copy").focus();
  if($("doit")){$("doit").onclick=()=>{how="do";const task=text.task;text=null;start(task)};$("doit").focus()}
  if($("say"))$("say").onclick=()=>call("speak");
  if($("replace"))$("replace").onclick=()=>{S.selection="";call("replace");show("home")};
}

/* ---------- documents ---------- */
function drawDoc(el){
  if(!doc)return home(el);
  title(doc.step==="plan"?"Check before filling":doc.name);
  const dots=`<span class="dots" aria-label="Working"><i></i><i></i><i></i></span>`,bad=doc.error?`<p class="error">✕ ${esc(doc.error)}</p>`:"";
  const leave=()=>{doc=null;call("forget_document");show("home")};
  if(doc.step==="offer"){
    el.innerHTML=`<div class="card"><div class="head">${ico("shield","#f08c00")}<h3>${doc.sent?"Send this file to Sarvam to be read?":"Open this file?"}</h3></div>
      <p class="pad">${esc(doc.name)} · ${doc.size.toLocaleString()} KB</p><p class="pad below">${doc.sent?"Up to 20 pages, ₹0.50 a page. ":"It is read on this computer. "}${doc.own?"The text then goes to your own agent.":"Its text then goes to Sarvam's chat model."}</p>
      <div class="two"><button class="b" id="no">Cancel</button><button class="b primary" id="yes">${doc.sent?"Send and read":"Open"}</button></div></div>${bad}`;
    $("no").onclick=leave;$("yes").onclick=()=>{doc.step="reading";doc.error="";call("open_document");show("doc")};$("yes").focus();return}
  if(doc.step==="reading"){el.innerHTML=`<p class="group">Reading ${esc(doc.name)}…</p>${dots}`;return}
  if(doc.step==="planning"){el.innerHTML=`<p class="group">Looking at the form…</p>${dots}`;return}
  if(doc.step==="filling"){el.innerHTML=`<p class="group">Filling…</p>${dots}`;return}
  if(doc.step==="plan"){
    el.innerHTML=`<p class="group">${esc(doc.window)}</p>${doc.rows.length?`<div class="box">${doc.rows.map((r,i)=>`<label class="set fillrow"><input type="checkbox" data-on="${i}" ${r.on?"checked":""}><span class="t">${esc(r.field)}${r.note?`<small class="warn">${esc(r.note)}</small>`:""}</span><input class="field" data-val="${i}" value="${esc(r.value)}" aria-label="${esc(r.field)}"></label>`).join("")}</div>`:`<p class="pad">Nothing in this form can be filled from the document.</p>`}
      ${doc.left.length?`<p class="group">Left for you</p><ul class="left">${doc.left.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:""}
      <p class="below">Kris only types. It does not press Submit.</p><div class="actions">${doc.rows.length?`<button class="b primary" id="go">Fill the ticked boxes</button>`:""}<button class="b" id="no">Back</button></div>`;
    $("no").onclick=()=>{doc.step="ready";show("doc")};
    if($("go"))$("go").onclick=()=>{const rows=doc.rows.map((r,i)=>({id:r.id,value:el.querySelector(`[data-val="${i}"]`).value,on:el.querySelector(`[data-on="${i}"]`).checked})).filter(r=>r.on);
      doc.step="filling";call("fill",{rows});show("doc")};return}
  el.innerHTML=`<p class="group">${doc.pages?`${doc.pages} page${doc.pages>1?"s":""} read`:"Read"}${doc.cut?" · only the first part is used":""}</p>
    <form class="note" id="qform"><input class="field" id="dq" autocomplete="off" aria-label="Question about the document" placeholder="Ask about this document…"><button class="b sm">Ask</button></form>
    ${doc.busy?dots:doc.answer?`<div class="card"><div class="answer">${esc(doc.answer)}</div></div>`:""}${bad}
    <div class="actions"><button class="b primary" id="sum">Summarise</button><button class="b" id="fillit">Fill the form in front</button>${doc.answer&&!doc.busy?`<button class="b" id="copy">Copy</button>${doc.speak?`<button class="b" id="say">Speak</button>`:""}`:""}<button class="b" id="back">Done</button></div>`;
  const ask=question=>{doc.busy=true;doc.error="";call("ask_document",{question});show("doc")};
  $("qform").onsubmit=e=>{e.preventDefault();const v=$("dq").value.trim();if(v)ask(v)};
  $("sum").onclick=()=>ask("");$("back").onclick=leave;
  $("fillit").onclick=()=>{doc.step="planning";doc.error="";call("plan_fill");show("doc")};
  if($("copy"))$("copy").onclick=async()=>{await call("copy");toast("Copied")};
  if($("say"))$("say").onclick=()=>call("speak");
}
function docEvent(ev){
  if(ev.type==="document_offer"){run=null;doc={...ev,step:"offer"};mark();return show("doc")}
  if(!doc)return;
  if(ev.type==="document"){Object.assign(doc,{step:"ready",pages:ev.pages,cut:ev.cut,answer:""});if(ev.fill){doc.step="planning";call("plan_fill")}}
  if(ev.type==="document_answer")Object.assign(doc,{busy:false,answer:ev.text,speak:ev.speak});
  if(ev.type==="fill_plan")Object.assign(doc,{step:"plan",window:ev.window,rows:ev.rows,left:ev.left});
  if(ev.type==="document_error"){doc.error=ev.text;doc.busy=false;doc.step=ev.during==="read"?"offer":"ready"}
  if(ev.type==="filled"){doc.step="ready";doc.answer=(ev.done.length?`Filled: ${ev.done.join(", ")}.`:"Nothing was filled.")+(ev.failed.length?`\nNot filled: ${ev.failed.join("; ")}`:"")+"\nCheck the form, then submit it yourself.";doc.speak=false}
  mark(ev.type==="document_error"?"":"done");show("doc");
}

/* ---------- singing ---------- */
function drawSong(el){
  if(!song)return home(el);
  title(song.state==="writing"?"Writing a song…":song.state==="failed"?"No song":"Kris sings");
  const busy=song.state==="writing"||song.state==="singing";
  el.innerHTML=`${song.state==="writing"?`<span class="dots" aria-label="Writing"><i></i><i></i><i></i></span>`:song.state==="failed"?`<p class="error">✕ ${esc(song.text)}</p>`:""}
    <div class="lyrics">${(song.lines||[]).map((l,i)=>`<p class="${i===song.at?"now":""}">${esc(l)}</p>`).join("")}</div>
    <div class="actions">${busy?`<button class="b danger" id="hush">Stop</button>`:`<button class="b primary" id="again">Another one</button><button class="b" id="back">Done</button>`}</div>`;
  if($("hush"))$("hush").onclick=()=>call("stop_song");
  if($("again"))$("again").onclick=()=>call("sing",{task:song.task});
  if($("back"))$("back").onclick=()=>{song=null;show(run&&!run.result?"run":"home")};
}
function songEvent(ev){
  songTimers.forEach(clearTimeout);songTimers=[];
  if(ev.state==="writing"){if(run?.result)run=null;song={task:ev.task,state:"writing",at:-1};mark("thinking");return show("song")}
  if(!song)return;
  song.state=ev.state;song.at=-1;
  if(ev.state==="failed")song.text=ev.text;
  if(ev.state==="singing"){song.lines=ev.lines;mark("listening");
    ev.starts.forEach((t,i)=>songTimers.push(setTimeout(()=>{song.at=i;document.querySelectorAll(".lyrics p").forEach((p,k)=>p.classList.toggle("now",k===i))},t*1000)))}
  else mark("");
  if(view==="song")show("song");
}

/* ---------- clones ---------- */
const STATUS={working:"Working",waiting:"Needs you",done:"Done",failed:"Problem",stopped:"Stopped"};
/* each part is rewritten only when it changes, so nothing flickers, a button cannot vanish under your
   click, and what you are typing stays put */
function drawBoard(el){
  title("Tasks");
  if(!$("bcard")){
    el.innerHTML=`<div id="bcard"></div><div id="blist"></div><form class="note" id="addform"><input class="field" id="addtask" autocomplete="off" aria-label="Another task" placeholder="Another task… up to ${board.limit} run at once"><button class="b sm primary">Add</button></form><div id="bacts" class="actions"></div>`;
    $("addform").onsubmit=async e=>{e.preventDefault();const task=$("addtask").value.trim();if(!task)return;$("addtask").value="";const r=await call("add_task",{task});if(!r.ok)toast("That could not be started.")};
    el.onclick=async e=>{const t=e.target.closest("button");if(!t)return;const d=t.dataset;
      if(t.id==="byes"||t.id==="bno")return boardReply(t.id==="byes");
      if(t.id==="stopall")return call("stop_all");
      if(t.id==="clearb"){await call("clear_board");board={...board,jobs:[]};run=null;return show("home")}
      if(d.stop!==undefined)return +d.stop?call("clone_stop",{job:+d.stop}):call("stop");
      if(d.undo!==undefined){t.disabled=true;return toast((await call("clone_undo",{job:+d.undo})).message)}
      if(d.unqueue!==undefined)call("unqueue",{index:+d.unqueue})};
    el.addEventListener("submit",e=>{if(e.target.id==="bask"){e.preventDefault();boardReply($("bans").value.trim())}});
  }
  const jobs=board.jobs,waiting=jobs.filter(j=>j.card),first=waiting[0],live=jobs.filter(j=>j.status==="working"||j.status==="waiting");
  put("bcard",!first?"":first.card.type==="approval"
    ?`<div class="card ask-card" role="alertdialog" aria-label="Approval needed"><div class="head">${ico("shield","#f08c00")}<h3>${esc(first.name)}: ${esc(first.card.title)}</h3></div><p class="pad below">For “${esc(first.task)}”${waiting.length>1?` · ${waiting.length-1} more waiting`:""}</p><ul>${first.card.detail.map(d=>`<li>${esc(d)}</li>`).join("")}</ul><div class="two"><button class="b" id="bno">Cancel</button><button class="b primary" id="byes">Approve <kbd>Ctrl ↵</kbd></button></div></div>`
    :`<div class="card"><div class="head">${ico("note","#0a84ff")}<h3>${esc(first.name)}: ${esc(first.card.text)}</h3></div><form class="row" id="bask"><input class="field" id="bans" style="flex:1" autocomplete="off" aria-label="Your answer"><button class="b primary">Reply</button></form></div>`);
  put("blist",(jobs.length?`<div class="box">${jobs.map(j=>`<div class="set job"><i class="dot" style="--c:${esc(j.colour)}"></i><span class="t">${esc(j.name)} · ${esc(j.task)}<small>${esc(j.status==="working"?j.step:j.status==="waiting"?"Waiting for you":j.summary)}</small></span><span class="meta ${esc(j.status)}">${STATUS[j.status]||""}</span>${j.status==="working"||j.status==="waiting"?`<button class="b sm danger" data-stop="${j.job}">Stop</button>`:j.undo&&j.job?`<button class="b sm" data-undo="${j.job}">Undo</button>`:""}</div>`).join("")}</div>`:`<p class="below">No tasks running.</p>`)
    +(board.queued.length?`<p class="group">Waiting for a free clone</p><div class="box">${board.queued.map((t,i)=>`<div class="set"><span class="t">${esc(t)}</span><button class="b sm" data-unqueue="${i}">Remove</button></div>`).join("")}</div>`:""));
  put("bacts",live.length?`<button class="b danger" id="stopall">Stop all</button>`:`<button class="b" id="clearb">Clear finished</button>`);
}
function put(id,html){const part=$(id);if(part.dataset.html!==html){part.dataset.html=html;part.innerHTML=html}}
function boardReply(value){
  const first=board.jobs.find(j=>j.card);if(!first)return;const id=first.card.id;first.card=null;
  if(first.job)call("clone_reply",{job:first.job,id,value});else{if(run?.card?.id===id){run.card=null;run.thinking=true}call("reply",{id,value})}
  drawBoard($("view").firstChild);
}

/* ---------- routines and schedules ---------- */
async function drawRoutines(el){
  title("Routines");
  const data=await call("routines");if(view!=="routines")return;routines=data.routines;
  el.innerHTML=`<p class="group">Saved routines</p>${data.routines.length?`<div class="box">${data.routines.map((r,i)=>`<div class="set rrow"><span class="t">${esc(r.name)}<small>${esc(r.task)}</small></span><button class="b sm primary" data-run="${i}">Run</button><button class="b sm" data-when="${i}">Schedule</button><button class="b sm" data-drop="${i}">Delete</button></div>`).join("")}</div>`:`<p class="below">Open a task in History and choose Save as routine. Then type or say its name to run it.</p>`}
    <div id="whenbox"></div>
    <p class="group">Scheduled</p>${data.schedules.length?`<div class="box">${data.schedules.map((s,i)=>`<div class="set rrow"><span class="t">${esc(s.task)}<small>${esc(s.when)}${s.kind==="reminder"?" · reminder":""}</small></span><button class="sw" role="switch" data-on="${i}" aria-checked="${s.on}" aria-label="Schedule on"></button><button class="b sm" data-gone="${i}">Delete</button></div>`).join("")}</div>`:`<p class="below">Try “clean up Downloads every Friday at 6pm” or “remind me to call home in 20 minutes”.</p>`}
    <p class="below">Schedules run only while Kris is running. A missed one is reported, not run late.</p>`;
  el.onclick=async e=>{const t=e.target.closest("button");if(!t)return;const d=t.dataset;
    if(d.run!==undefined){how="do";return start(data.routines[+d.run].task)}
    if(d.drop!==undefined){await call("forget_routine",{name:data.routines[+d.drop].name});return show("routines")}
    if(d.gone!==undefined){await call("remove_schedule",{id:data.schedules[+d.gone].id});return show("routines")}
    if(d.on!==undefined){const s=data.schedules[+d.on];await call("switch_schedule",{id:s.id,on:!s.on});return show("routines")}
    if(d.when!==undefined){const r=data.routines[+d.when];$("whenbox").innerHTML=`<form class="note" id="whenform"><input class="field" id="when" autocomplete="off" aria-label="When" placeholder="every friday at 6pm · every day at 9am"><button class="b sm primary">Set</button></form>`;$("when").focus();
      $("whenform").onsubmit=async x=>{x.preventDefault();const made=await call("schedule",{task:r.task,when:$("when").value});if(made.ok){toast("Scheduled");show("routines")}else toast("Try “every friday at 6pm” or “every day at 9am”.")}}};
}
function drawOffer(el){
  if(!offer)return home(el);
  title(offer.kind==="reminder"?"Set a reminder?":"Schedule this?");
  el.innerHTML=`<div class="card"><div class="head">${ico("note","#0a84ff")}<h3>${esc(offer.task)}</h3></div><p class="pad">${esc(offer.when)}</p>
    <p class="pad below">${offer.kind==="reminder"?"Kris shows a notification then.":"Risky steps will wait for your OK."} Kris must be running.</p>
    <div class="two"><button class="b" id="no">Cancel</button><button class="b primary" id="yes">${offer.kind==="reminder"?"Remind me":"Schedule"}</button></div></div>`;
  $("no").onclick=()=>{offer=null;show("home")};
  $("yes").onclick=async()=>{await call("confirm_schedule");offer=null;toast("Saved");show("routines")};$("yes").focus();
}

/* ---------- history ---------- */
async function history(el){
  title("History");
  const items=await call("history");if(view!=="history")return;
  const day=t=>{const d=new Date(t*1000),now=new Date(),y=new Date(now-864e5);return d.toDateString()===now.toDateString()?"Today":d.toDateString()===y.toDateString()?"Yesterday":d.toLocaleDateString([],{day:"numeric",month:"long"})};
  let last="";
  el.innerHTML=items.length?`<div class="hist stagger">${items.map((h,i)=>{const d=day(h.when),head=d!==last?`<p class="group">${esc(last=d)}</p>`:"";return head+`<button class="item" data-i="${i}" style="--i:${Math.min(i,12)}">${ico("note",h.status==="done"?"#1f9d55":h.status==="stopped"?"#f08c00":"#e5484d")}<span class="t">${esc(h.task)}<small>${esc(h.summary)}</small></span><span class="meta">${esc(new Date(h.when*1000).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"}))}</span></button>`}).join("")}</div>
    <div class="row" style="padding:10px 8px 0;justify-content:space-between"><span class="fine" style="margin:0">Kept only on this computer. Click a task to see what was done.</span><button class="b sm" id="clear">Clear history</button></div>`
    :`<div class="empty"><div class="mark"></div>No tasks yet.${S.signed_in==="demo"?"<br><small>Demo tasks are not saved.</small>":""}</div>`;
  el.onclick=async e=>{
    const again=e.target.closest("[data-again]");if(again)return start(items[+again.dataset.again].task);
    const save=e.target.closest("[data-save]");
    if(save){const task=items[+save.dataset.save].task,f=document.createElement("form");f.className="note";
      f.innerHTML=`<input class="field" autocomplete="off" aria-label="Routine name" placeholder="Name it, such as start my day"><button class="b sm primary">Save</button>`;
      save.parentNode.append(f);save.disabled=true;const name=f.querySelector("input");name.focus();
      f.onsubmit=async x=>{x.preventDefault();const r=await call("save_routine",{name:name.value,task});if(r.ok){toast("Saved. Type or say its name to run it.");f.remove()}};return}
    if(e.target.closest("form"))return;
    const b=e.target.closest(".item");
    if(b){const open=b.nextElementSibling?.classList.contains("detail");el.querySelectorAll(".detail").forEach(d=>d.remove());
      if(!open){const h=items[+b.dataset.i],d=document.createElement("div");d.className="detail";
        d.innerHTML=`<ul>${(h.steps||[]).map(x=>`<li>${esc(x)}</li>`).join("")||"<li>No actions were taken.</li>"}</ul><p>${esc(h.summary)}</p><button class="b sm primary" data-again="${+b.dataset.i}">Run again</button> <button class="b sm" data-save="${+b.dataset.i}">Save as routine</button>`;b.after(d)}
      return}
    if(e.target.closest("#clear")){await call("clear_history");show("history")}};
}

/* ---------- settings ---------- */
function settings(el){
  title("Settings");
  const s=S.settings,u=S.usage,l=s.limits,custom=s.provider==="custom",demo=S.signed_in==="demo";
  const sw=(k,t,d)=>`<div class="set"><span class="t">${t}<small>${d}</small></span><button class="sw" role="switch" data-sw="${k}" aria-checked="${s[k]}" aria-label="${t}"></button></div>`;
  const meter=(k,label,key)=>`<div class="set"><span class="t">${label}<small>${u[k].toLocaleString()} of ${l[key].toLocaleString()} today</small><div class="meter"><i class="${u[k]>=l[key]?"full":""}" data-w="${Math.min(100,u[k]/l[key]*100)}"></i></div></span><input class="field num" type="number" min="1" data-limit="${key}" value="${l[key]}" aria-label="${label} daily limit"></div>`;
  const themes=["auto","day","night"],picked=Math.max(0,themes.indexOf(s.theme));
  el.innerHTML=`<p class="group">AI provider</p><div class="box">
    <div class="set">${ico(custom?"plug":"key",custom?"#a259e6":"#14a38c")}<span class="t">${demo?"Demo":custom?"Your own agent":"Sarvam (default)"}<small>${demo?"Practice mode":custom?esc(s.custom.model+" at "+s.custom.base_url):"sarvam-105b-conversations, gemma4 for screenshots"}</small></span></div>
    <div class="set row">${custom&&S.has_sarvam?`<button class="b sm" data-act="use_sarvam">Switch to Sarvam</button>`:""}<button class="b sm" data-act="custom">${custom?"Change agent":"Connect my own agent"}</button><button class="b sm" data-act="signout">${demo?"Leave demo":"Sign out"}</button></div></div>
    ${custom||demo?"":`<p class="group">Daily limits</p><div class="box">${meter("tasks","Tasks","tasks")}${meter("requests","Model requests","requests")}${meter("tokens","Tokens","tokens")}${meter("doc_pages","Document pages","pages")}</div><p class="below">These protect your Sarvam credits. Voice today: ${Math.round(u.stt_seconds)}s heard, ${u.tts_chars} spoken and ${u.translate_chars||0} translated characters.</p>`}
    <p class="group">General</p><div class="box">
    <div class="set"><span class="t">Appearance</span><div class="seg"><i class="thumb" style="transform:translateX(${picked*100}%)"></i>${[["auto","Auto"],["day","Light"],["night","Dark"]].map(([v,n])=>`<button data-theme="${v}">${n}</button>`).join("")}</div></div>
    <div class="set"><span class="t">Microphone</span><select class="field" id="micpick" style="width:250px" aria-label="Microphone"><option value="">System default</option>${(S.microphones||[]).map(n=>`<option value="${esc(n)}" ${n===s.microphone?"selected":""}>${esc(n)}</option>`).join("")}</select></div>
    <div class="set"><span class="t">Translate into</span><select class="field" id="langpick" style="width:250px" aria-label="Translate into">${Object.entries(S.languages||{}).map(([code,name])=>`<option value="${esc(code)}" ${code===s.translate_to?"selected":""}>${esc(name)}</option>`).join("")}</select></div>
    <div class="set"><span class="t">Steps per task<small>Kris gives up after this many actions</small></span><input class="field num" type="number" min="1" max="60" data-limit="steps" value="${l.steps}" aria-label="Steps per task"></div></div>
    <p class="group">Behaviour</p><div class="box">
    ${sw("glow","Screen glow","A light round the edges while Kris works")}${sw("speak","Spoken replies","Kris reads the result aloud (uses Sarvam)")}${sw("ask_moves","Ask before moving files","Sending and deleting always ask")}${sw("vision","Allow screenshots","Used only when the screen text is not enough")}${sw("history","Keep history","On this computer only")}</div>
    <p class="group">Terminal</p><div class="box">
    ${sw("terminal","Let Kris run commands","Developer tools only, such as git, Python and npm. Off unless you turn it on")}
    ${s.terminal?`<div class="set"><span class="t">Commands run in<small class="select">${esc(S.terminal_folder)}</small></span><button class="b sm" id="termfolder">Change</button></div>`:""}</div>
    ${s.terminal?`<p class="below">Destructive and system commands are refused. Anything that changes something asks first. An approved script can do whatever your account can, so read what you approve. What a command prints goes to your AI provider.</p>`:""}
    <p class="group">Phone remote</p><div class="box" id="phonebox"></div>
    <p class="below">Anywhere: hold Ctrl Alt K to give a task, hold Ctrl Alt D to dictate, tap Ctrl Alt T to talk, Ctrl Alt . to stop.</p>`;
  call("remote").then(phoneBox);
  requestAnimationFrame(()=>requestAnimationFrame(()=>el.querySelectorAll(".meter i").forEach(i=>i.style.width=i.dataset.w+"%")));
  const save=async values=>{S=await call("settings",{values});paint();if("terminal" in values)show("settings")};
  if($("termfolder"))$("termfolder").onclick=async e=>{e.stopPropagation();S=await call("pick_terminal_folder");show("settings")};
  el.onclick=async e=>{const t=e.target.closest("[data-sw],[data-theme],[data-act]");if(!t)return;
    if(t.dataset.sw){const on=t.getAttribute("aria-checked")!=="true";t.setAttribute("aria-checked",on);return save({[t.dataset.sw]:on})}
    if(t.dataset.theme){t.parentNode.querySelector(".thumb").style.transform=`translateX(${themes.indexOf(t.dataset.theme)*100}%)`;return save({theme:t.dataset.theme})}
    if(t.dataset.act==="signout"){S=await call("signout");run=null;show("welcome")}
    if(t.dataset.act==="use_sarvam"){S=await call("use_sarvam");toast("Using Sarvam");show("settings")}
    if(t.dataset.act==="custom"){view="welcome";welcome(el,"custom")}};
  el.onchange=async e=>{if(e.target.id==="micpick")return save({microphone:e.target.value});if(e.target.id==="langpick")return save({translate_to:e.target.value});const k=e.target.dataset.limit;if(k){await save({limits:{[k]:Math.max(1,parseInt(e.target.value)||1)}});show("settings")}};
}

function phoneBox(r){
  const box=$("phonebox");if(!box||view!=="settings")return;
  box.innerHTML=`<div class="set"><span class="t">Let my phone send tasks<small>Over your own network only. Off unless you turn it on</small></span><button class="sw" role="switch" id="phoneon" aria-checked="${r.on}" aria-label="Phone remote"></button></div>
    ${r.on?`<div class="set"><span class="t">On your phone, open<small class="select">${esc(r.address)}</small></span><button class="b sm" id="paircode">Show a pairing code</button></div>
    <div class="set"><span class="t"><small class="wrap">Your phone will warn about the certificate the first time. Accept only if its SHA-256 fingerprint is ${esc(r.fingerprint)}. If Windows asks, allow Kris on private networks only.</small></span></div>`:""}
    ${r.phones.map(p=>`<div class="set"><span class="t">${esc(p.name)}<small>Paired ${esc(new Date(p.added*1000).toLocaleDateString())}</small></span><button class="b sm" data-phone="${esc(p.id)}">Remove</button></div>`).join("")}
    ${r.problem?`<div class="set"><span class="t"><small class="warn">${esc(r.problem)}</small></span></div>`:""}`;
  $("phoneon").onclick=async e=>{e.stopPropagation();phoneBox(await call("remote_switch",{on:!r.on}))};
  if($("paircode"))$("paircode").onclick=async e=>{e.stopPropagation();const {code}=await call("pair_code");e.target.outerHTML=`<b class="code">${esc(code)}</b>`;setTimeout(()=>{if(view==="settings")call("remote").then(phoneBox)},30000)};
  box.querySelectorAll("[data-phone]").forEach(b=>b.onclick=async e=>{e.stopPropagation();phoneBox(await call("remove_phone",{id:b.dataset.phone}))});
}

/* ---------- events from the app ---------- */
function on(ev){
  if(ev.type==="signin"){if(ev.ok){S=ev.state;run=null;toast("You are in");show("home");mark("done")}else if(pending){welcome(pending.el,pending.mode,ev.error)}else toast(ev.error);pending=null;return}
  if(ev.type==="window"){S.window=ev.title;return}
  if(/^(document|fill)/.test(ev.type))return docEvent(ev);
  if(ev.type==="level"){const p=$("pill");if(p.classList.contains("listening")){p.querySelectorAll(".beats i").forEach((b,i)=>b.style.transform=`scaleY(${Math.min(1,.22+ev.value*(1.1-Math.abs(i-1.5)*.25)*(.6+Math.random()*.7))})`);return}return level(ev.value)}
  if(ev.type==="island"){if(!run||run.result)$("pillsub").textContent=ev.talking?"Conversation":"";$("pill").classList.toggle("listening",ev.listening);$("pill").classList.toggle("talking",!!ev.talking);$("pilltext").textContent=ev.text;if(!ev.listening)$("pill").querySelectorAll(".beats i").forEach(b=>b.style.transform="");return}
  if(ev.type==="schedule_offer"){run=null;offer=ev;mark();return show("offer")}
  if(ev.type==="scheduled"){run=null;how="do";return start(ev.task,false,!!ev.scheduled)}
  if(ev.type==="board"){board=ev;if(view==="board")drawBoard($("view").firstChild);return}
  if(ev.type==="show_board"){if(view!=="board")show("board");return}
  if(ev.type==="selection"){S.selection=ev.selection;if(view==="home"){const typed=$("q")?.value||"";show("home");if(typed){$("q").value=typed;$("q").dispatchEvent(new Event("input"))}}else if(ev.selection&&(!run||run.result)){if(run)run=null;show("home")}return}
  if(ev.type==="text_result"){if(!text)return;text={...text,...ev,waiting:false};mark(ev.ok?"done":"");state(ev.ok?"Done":"Failed",ev.ok?"ok":"bad");if(view==="text")show("text");return}
  if(ev.type==="heard"){micOff();mark();state("Ready");
    if(ev.error)return toast(ev.error);if(!ev.text)return toast("I did not catch that. Try again.");const q=$("q");if(q)q.value=ev.text;if(run?.result)run=null;return start(ev.text,true)}
  if(ev.type==="song"){if(ev.state==="writing"&&run&&!run.result&&!run.steps.length)run=null;return songEvent(ev)}
  if(ev.type==="asked"){run=null;text={action:"ask",task:ev.task,waiting:true};mark("thinking");show("text");return}
  if(ev.type==="answered"){if(run?.card?.id===ev.id){run.card=null;run.thinking=true;mark("thinking");live()}return}
  if(ev.type==="mic_cancelled"){micOff();mark();state("Ready");return}
  if(ev.type==="compact"){document.body.classList.toggle("compact",ev.on);$("pill").hidden=!ev.on;if(!ev.on){$("pill").classList.remove("listening");lastHeight=0;fit()}return}
  if(ev.type==="focus"){const w=$("win");w.classList.remove("appear");void w.offsetWidth;w.classList.add("appear");if(view==="home")$("q")?.focus();return}
  if(ev.type==="notice")return toast(ev.text);
  if(ev.type==="stop_pressed"&&run&&!run.result)return call("stop");
  if(!run)return;
  if(ev.type==="guide"){const n=$("pillnext");$("pilltext").textContent=ev.text+" · your turn";n.hidden=false;n.onclick=()=>{n.hidden=true;call("reply",{id:ev.id,value:true})};return}
  if(["thinking","step","done"].includes(ev.type))$("pillnext").hidden=true;
  if(ev.type==="waiting"){$("pilltext").textContent=ev.on?"Waiting for you to pause…":"Carrying on…";return}
  if(ev.type==="typing"){$("pilltext").textContent="Typing “"+ev.text+"”";return}
  if(ev.type==="thinking"){run.thinking=true;mark("thinking");state("Thinking","busy");$("pilltext").textContent="Thinking…";live()}
  if(ev.type==="step"){run.thinking=false;run.steps[ev.n]=ev;step(ev.n,ev);$("pillsub").textContent=`Step ${ev.n+1} · ${run.task}`;const p=$("pilltext");p.textContent=ev.text;p.classList.remove("swap");void p.offsetWidth;p.classList.add("swap");if(ev.state==="now")live()}
  if(ev.type==="output"){run.output=(run.output||[]).concat(ev).slice(-3);if(view==="run")live();return}
  if(ev.type==="noted"){run.notes.push(ev.text);if(view==="run")show("run")}
  if(ev.type==="correct"){show("run");$("note")?.focus();state("Paused. Type a correction, or press Enter to carry on","wait")}
  if(ev.type==="undo_available")run.undo=true;
  if(ev.type==="expired"&&run.card?.id===ev.id){run.card=null;run.thinking=true;mark("thinking");state("Working","busy");live();toast(ev.kind==="approval"?"No answer, so I did not do it.":"No answer to my question.")}
  if(ev.type==="approval"||ev.type==="question"){run.card=ev;run.thinking=false;mark("asking");state("Waiting for you","wait");view==="board"?0:view==="run"?live():show("run")}
  if(ev.type==="done"){run.result=ev;run.card=null;run.thinking=false;mark("done");state(ev.status==="done"?"Done":ev.status==="stopped"?"Stopped":"Failed",ev.status==="done"?"ok":"bad");
    if(view!=="board")show("run");if(ev.status==="done")burst();call("state").then(s=>S=s)}
}

document.addEventListener("keydown",e=>{
  if((e.ctrlKey||e.metaKey)&&S?.signed_in&&(e.key===","||e.key.toLowerCase()==="h")){e.preventDefault();return show(e.key===","?"settings":"history")}
  if(e.key==="Escape"){if(e.target.id==="note"){if(e.target.value){e.target.value="";return}if(run&&!run.result&&!run.card){call("resume");state("Working","busy");e.target.blur();return}}if(view==="board")return show("home");if(run?.card?.type==="approval")return answer(false);if(run&&!run.result&&view==="run")return call("stop");if(view!=="home"&&S.signed_in){if(run?.result)run=null;return show("home")}return call("hide")}
  if(e.key==="Enter"&&e.ctrlKey){if(view==="board")return $("byes")?.click();if(run?.card?.type==="approval")answer(true)}
});
$("tabs").onclick=e=>{const b=e.target.closest("button");if(b){if(b.dataset.go==="home"&&view!=="run"&&run&&!run.result)return show("run");show(b.dataset.go)}};
$("close").onclick=()=>call("hide");$("pillstop").onclick=()=>call("stop");$("pillfix").onclick=()=>call("correct");
for(const id of ["head","pill"])$(id).addEventListener("mousedown",e=>{if(e.button===0&&!e.target.closest("button,input,select"))call("drag")});

new QWebChannel(qt.webChannelTransport,async channel=>{
  api=channel.objects.kris;api.event.connect(j=>on(JSON.parse(j)));
  S=await call("state");paint();show(S.signed_in?"home":"welcome");new ResizeObserver(fit).observe($("win"));$("win").classList.add("appear");window.krisReady=true;
});
window.kris={show,start};
})();
