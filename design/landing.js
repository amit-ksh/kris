/* Appearance, reveal-on-scroll, the scroll story and the ribbon. No libraries. */
(()=>{
const $=id=>document.getElementById(id),still=matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp=(v,a=0,b=1)=>Math.min(b,Math.max(a,v));

const setMode=m=>{document.documentElement.dataset.mode=m;try{localStorage.krisMode=m}catch{}dispatchEvent(new Event("modechange"))};
$("mode").onclick=()=>setMode(document.documentElement.dataset.mode==="day"?"night":"day");
let saved="";try{saved=localStorage.krisMode||""}catch{}
saved=new URLSearchParams(location.search).get("mode")||saved;
if(saved==="day")setMode("day");

const seen=new IntersectionObserver(list=>list.forEach(e=>{if(e.isIntersecting){e.target.classList.add("in");seen.unobserve(e.target)}}),{rootMargin:"0px 0px -10% 0px"});
document.querySelectorAll(".reveal").forEach((el,i)=>{el.style.transitionDelay=(i%3)*90+"ms";seen.observe(el)});

/* the demo loads YouTube only when somebody presses play; without scripts it is a plain link */
$("watch").onclick=e=>{
  if(e.ctrlKey||e.metaKey||e.shiftKey)return;
  e.preventDefault();
  const box=document.createElement("div"),film=document.createElement("iframe");
  box.className="watch";film.title="Kris demo";film.allow="autoplay; encrypted-media; picture-in-picture; fullscreen";film.allowFullscreen=true;
  film.referrerPolicy="strict-origin-when-cross-origin";
  film.src=`https://www.youtube-nocookie.com/embed/${e.currentTarget.dataset.video}?autoplay=1&rel=0&playsinline=1`;
  box.append(film);e.currentTarget.replaceWith(box);film.focus();
};

/* Kris's pointer in the illustration is one of the feathers, held by its eye */
const pointer=$("pointer"),px=pointer.getContext("2d");
if(window.krisFeather){px.translate(10,10);px.rotate(-.55);px.drawImage(window.krisFeather,210-236*.3,-236*.3,420*.3,900*.3,-63,-4,420*.3,900*.3);
  px.setTransform(1,0,0,1,0,0);px.clearRect(0,0,84,180);px.translate(20,26);px.rotate(-.5);px.drawImage(window.krisFeather,-210*.22,-236*.22,420*.22,900*.22)}

const story=document.querySelector(".story"),demo=document.querySelector(".demo"),files=[...$("files").children],folders=$("folders"),
  beats=[...document.querySelectorAll(".beats li")],WORDS="Clean up my Downloads";
const at=(el,dx=.5,dy=.5)=>{const a=el.getBoundingClientRect(),b=demo.getBoundingClientRect();return[a.left-b.left+a.width*dx,a.top-b.top+a.height*dy]};
function point(el,dx,dy){const [x,y]=at(el,dx,dy);pointer.style.transform=`translate(${x-10}px,${y-13}px)`}

/* each file flies to the folder of its kind */
function aim(){files.forEach(f=>{if(f.classList.contains("gone"))return;const to=folders.children[+f.dataset.f];
  f.style.setProperty("--dx",to.offsetLeft+folders.offsetLeft-f.offsetLeft-$("files").offsetLeft+(to.offsetWidth-f.offsetWidth)/2+"px");
  f.style.setProperty("--dy",to.offsetTop+folders.offsetTop-f.offsetTop-$("files").offsetTop+"px")})}

function play(p){
  const beat=p<.2?0:p<.46?1:p<.72?2:3;
  beats.forEach((li,i)=>li.classList.toggle("on",i===beat));
  $("said").textContent=WORDS.slice(0,Math.round(clamp(p/.17)*WORDS.length));
  const found=Math.floor(clamp((p-.22)/.2)*files.length+.001);
  files.forEach((f,i)=>f.classList.toggle("seen",beat>0&&beat<3&&i<found));
  $("ask").classList.toggle("show",beat===2);
  $("yes").classList.toggle("press",p>.68&&p<.72);
  aim();
  files.forEach((f,i)=>{f.style.transitionDelay=i*55+"ms";f.classList.toggle("gone",p>=.73)});
  folders.classList.toggle("got",p>=.76);
  $("done").classList.toggle("show",p>=.84);
  if(beat===0)point(demo.querySelector(".bar"),.82,.6);
  else if(beat===1)point(files[Math.min(files.length-1,Math.max(0,found-1))],.66,.55);
  else if(beat===2)point(p<.56?$("ask"):$("yes"),p<.56?.8:.6,p<.56?.25:.55);
  else point(p<.84?folders.children[1]:$("done").querySelector("u"),.55,.5);
}

/* the feathers step back while a long list crosses the middle of the screen */
const reading=new Set(),hush=new IntersectionObserver(list=>{list.forEach(e=>reading[e.isIntersecting?"add":"delete"](e.target));
  $("feathers").classList.toggle("hush",reading.size>0)},{rootMargin:"-45% 0px -45% 0px"});
["can","sarvam"].forEach(id=>hush.observe($(id)));

const ribbon=document.querySelector(".ribbon div");
ribbon.innerHTML+=ribbon.innerHTML;          /* twice, so it loops without a seam */
let drift=0,raf=0,shown=-1;
function frame(){
  const box=story.getBoundingClientRect(),p=clamp(-box.top/(box.height-innerHeight));
  if(Math.abs(p-shown)>.002){shown=p;play(p)}
  if(!still){const half=ribbon.scrollWidth/2;drift=(drift+.45)%half;ribbon.style.transform=`translateX(${-((drift+scrollY*.18)%half)}px)`}
  raf=requestAnimationFrame(frame);
}
if(still){play(1);beats.forEach(li=>li.classList.add("on"))}else raf=requestAnimationFrame(frame);
addEventListener("resize",()=>{shown=-1});
window.krisStory=play;
})();
