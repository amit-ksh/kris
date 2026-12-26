/* Small looping illustrations. Each runs only while you can see it, and starts from the beginning each time.
   With reduced motion, each shows one still moment. */
(()=>{
const still=matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp=(v,a=0,b=1)=>Math.min(b,Math.max(a,v));
const ramp=(t,a,b)=>clamp((t-a)/(b-a));
const on=(el,yes,cls="on")=>el.classList.toggle(cls,!!yes);
const text=(el,value)=>{if(el.textContent!==value)el.textContent=value};
const typed=(el,value,t,a,b)=>text(el,value.slice(0,Math.round(ramp(t,a,b)*value.length)));

/* Kris's pointer is a small feather held by its eye */
function feather(canvas){
  const g=canvas.getContext("2d");if(!window.krisFeather)return;
  g.translate(20,26);g.rotate(-.5);g.drawImage(window.krisFeather,-210*.22,-236*.22,420*.22,900*.22);
}
function point(k,target,dx,dy){
  const a=target.getBoundingClientRect(),b=k.root.getBoundingClientRect();
  k.tip.style.transform=`translate(${a.left-b.left+a.width*dx-10}px,${a.top-b.top+a.height*dy-13}px)`;
}
function bars(el,n){el.innerHTML="<i></i>".repeat(n);return[...el.children]}

const SCENES={
  do:{period:8,rest:6.6,setup:k=>feather(k.tip),draw(t,k){
    typed(k.name,"Asha Verma",t,1,2.2);typed(k.email,"asha@example.com",t,3,4.6);
    on(k.namebox,t>.9&&t<2.6,"focus");on(k.emailbox,t>=2.6&&t<5,"focus");
    on(k.save,t>5.4&&t<5.75,"press");on(k.said,t>5.8);
    if(t<2.5)point(k,k.namebox,.6,.55);else if(t<4.8)point(k,k.emailbox,.72,.55);else point(k,k.save,.66,.6);
  }},
  talk:{period:10,rest:9,setup:k=>{k.lines=bars(k.wave,27)},draw(t,k){
    const you=(t>.3&&t<2.1)||(t>4.6&&t<6.2),me=(t>2.4&&t<4.3)||(t>6.6&&t<8.8),loud=you?1:me?.7:.08;
    on(k.wave,you,"you");
    k.lines.forEach((bar,i)=>{const middle=1-Math.abs(i-13)/18;bar.style.height=4+loud*44*middle*Math.abs(Math.sin(t*9+i*.7)*Math.sin(t*3.1+i*1.9))+"px"});
    on(k.q1,t>.4);on(k.a1,t>2.3);on(k.q2,t>4.7);on(k.a2,t>6.5);
    typed(k.a1,"Maine 6 files teen folders mein rakh di.",t,2.4,3.9);
    typed(k.a2,"Your disk is full. Free some space, then try again.",t,6.6,8.4);
  }},
  read:{period:9,rest:8,draw(t,k){
    on(k.beam,t>.3&&t<2.6);k.beam.style.top=ramp(t,.3,2.6)*100+"%";
    on(k.total,t>1.9,"found");on(k.ask,t>2.8);on(k.answer,t>3.7);
    typed(k.answer,"The total is ₹1,240, and it is due on 5 January.",t,3.8,5.4);
    on(k.tr,t>6);
  }},
  files:{period:8.5,rest:4,draw(t,k){
    const chips=[...k.tray.children],away=t>1&&t<5.4;
    chips.forEach((f,i)=>{
      const bin=k.bins.children[+f.dataset.f];
      f.style.setProperty("--dx",bin.offsetLeft+k.bins.offsetLeft-f.offsetLeft-k.tray.offsetLeft+(bin.offsetWidth-f.offsetWidth)/2+"px");
      f.style.setProperty("--dy",bin.offsetTop+k.bins.offsetTop-f.offsetTop-k.tray.offsetTop+"px");
      f.style.transitionDelay=i*70+"ms";on(f,away,"gone");
    });
    on(k.bins,t>1.6&&t<5.4,"got");on(k.undo,t>2.6&&t<6);on(k.undo,t>5&&t<5.4,"press");
    on(k.said,(t>1.8&&t<5.4)||t>6.2);text(k.said,t<5.8?"I sorted 6 files into 3 folders.":"I put all 6 back.");
  }},
  everyday:{period:9,rest:4.6,setup:k=>{k.levels=bars(k.vol,8);k.beat=bars(k.eq,24)},draw(t,k){
    const playing=t>1.3&&t<6.4;
    text(k.cmd,t<3?"play the morning bhajan on youtube":t<5.6?"volume up":"pause the video");
    on(k.player,playing,"playing");k.prog.style.width=ramp(Math.min(t,6.4),1.3,11)*100+"%";
    k.levels.forEach((bar,i)=>on(bar,i<(t>3.7?7:3)));
    k.beat.forEach((bar,i)=>bar.style.height=(playing?8+46*Math.abs(Math.sin(t*6+i*.9)*Math.cos(t*2.3+i*.4)):5)+"px");
    on(k.said,(t>1.7&&t<3)||(t>3.9&&t<5.5)||t>6.6);
    text(k.said,t<3?"I am playing it.":t<5.6?"I turned the volume up.":"I paused it.");
  }},
  create:{period:8*((window.KRIS_ART||[]).length||1),rest:6.8,setup:k=>{k.shown=-1},draw(t,k){
    const art=window.KRIS_ART||[];if(!art.length)return;
    const which=Math.floor(t/8)%art.length,local=t%8;
    if(k.shown!==which){k.shown=which;
      k.sheet.innerHTML=art[which].lines.map(points=>`<polyline points="${points}" pathLength="1"/>`).join("");}
    const reached=ramp(local,.5,5.8)*art[which].lines.length;
    [...k.sheet.children].forEach((line,i)=>{const part=clamp(reached-i);line.style.strokeDashoffset=1-part;line.style.opacity=part?1:0});
    typed(k.ask,art[which].say,local,0,.6);on(k.said,local>6);
    const sung=Math.floor(t/2)%2;on(k.l1,!sung,"sung");on(k.l2,sung,"sung");
  }},
  later:{period:9,rest:7.2,draw(t,k){
    [[k.p0,.4,4.6],[k.p1,.8,6.2],[k.p2,1.4,5.2]].forEach(([bar,a,b])=>{const done=ramp(t,a,b);bar.style.width=done*100+"%";on(bar.closest(".job"),done>=1,"done")});
    k.hand.style.transform=`rotate(${t*40}deg)`;on(k.said,t>6.5);
  }},
  builders:{period:11,rest:9.6,draw(t,k){
    typed(k.c1,"git status",t,.4,1.2);on(k.o1,t>1.6);
    typed(k.c2,"del /s C:\\Windows",t,2.6,4);on(k.o2,t>4.4);
    typed(k.c3,"npm run build",t,5.8,6.8);on(k.o3,t>7.2);
    on(k.ok,t>8.6&&t<8.95,"press");text(k.ok,t>8.9?"Approved":"Approve");
  }},
  phone:{period:9,rest:1.5,draw(t,k){
    text(k.first,t<2.4?"Opening YouTube…":"Playing now");
    on(k.approve,t>4.4&&t<4.75,"press");
    on(k.ask,t<4.9,"open");
    text(k.state,t<4.9?"Needs you":t<6.6?"Working":"Done");on(k.state,t<4.9,"wants");
    text(k.after,t<6.6?"Moving 6 files…":"I sorted 6 files into 3 folders.");
  }},
};

const scenes=[...document.querySelectorAll("[data-scene]")].map(root=>{
  const k={root};root.querySelectorAll("[data-k]").forEach(e=>k[e.dataset.k]=e);
  const spec=SCENES[root.dataset.scene];spec.setup?.(k);
  return{root,k,spec,begun:0,seen:false};
});
if(still){scenes.forEach(s=>{s.root.classList.add("still");s.spec.draw(s.spec.rest,s.k)});return}
const watch=new IntersectionObserver(list=>list.forEach(e=>{const s=scenes.find(x=>x.root===e.target);s.seen=e.isIntersecting;if(e.isIntersecting)s.begun=performance.now()}),{threshold:.15});
scenes.forEach(s=>{watch.observe(s.root);s.spec.draw(0,s.k)});
function frame(now){
  requestAnimationFrame(frame);          /* asked for first, so one scene's fault cannot stop the others */
  for(const s of scenes)if(s.seen){
    const t=window.krisSceneTime??(Math.max(0,now-s.begun)/1000)%s.spec.period;    /* a frame can be stamped just before it */
    s.spec.draw(t,s.k);
  }
}
requestAnimationFrame(frame);
})();
