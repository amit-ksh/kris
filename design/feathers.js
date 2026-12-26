/* Peacock feathers that drift down the page as you scroll. Each is painted once, then only moved. */
(()=>{
const c=document.getElementById("feathers");if(!c)return;
const x=c.getContext("2d"),still=matchMedia("(prefers-reduced-motion: reduce)").matches;
let seed=7;const rnd=(a=1,b=0)=>{seed=(seed*16807)%2147483647;return b+(seed/2147483647)*(a-b)};

function paint(){
  const s=document.createElement("canvas");s.width=420;s.height=900;
  const g=s.getContext("2d");g.lineCap="round";
  const cx=210,cy=236;
  const stem=t=>({x:cx+26*Math.sin(t*2.2)*t,y:cy+t*640});           /* t: 0 at the eye, 1 at the quill */
  /* loose barbs down the stem */
  for(let i=0;i<520;i++){
    const t=rnd(.82),p=stem(t),side=i%2?1:-1,len=(1-t*.6)*rnd(185,80);
    g.strokeStyle=`hsla(${rnd(172,112)},${rnd(68,42)}%,${rnd(52,28)}%,${rnd(.72,.28)})`;g.lineWidth=rnd(2,.8);
    g.beginPath();g.moveTo(p.x,p.y);
    g.quadraticCurveTo(p.x+side*len*.55,p.y-len*.18,p.x+side*len*rnd(.85,.6),p.y-len*rnd(1.05,.7));g.stroke();
  }
  /* the fan round the eye */
  for(let i=0;i<360;i++){
    const a=rnd(Math.PI*2),up=-Math.sin(a),len=rnd(150,96)+Math.max(0,up)*44;
    const ex=cx+Math.cos(a)*len*.92,ey=cy+Math.sin(a)*len;
    const gold=Math.random()<.28;
    g.strokeStyle=gold?`hsla(${rnd(52,34)},62%,${rnd(55,38)}%,${rnd(.55,.22)})`:`hsla(${rnd(176,132)},${rnd(66,44)}%,${rnd(46,26)}%,${rnd(.6,.24)})`;
    g.lineWidth=rnd(1.3,.5);g.beginPath();g.moveTo(cx+Math.cos(a)*40,cy+Math.sin(a)*48);
    g.quadraticCurveTo(cx+Math.cos(a+.18)*len*.6,cy+Math.sin(a+.18)*len*.6,ex,ey);g.stroke();
  }
  /* the eye: bronze, green, turquoise, blue, and the notched centre */
  const ring=(rx,ry,dy,colour,fuzz)=>{
    g.fillStyle=colour;g.beginPath();g.ellipse(cx,cy+dy,rx,ry,0,0,7);g.fill();
    g.strokeStyle=colour;g.lineWidth=1.1;
    for(let i=0;i<fuzz;i++){const a=rnd(Math.PI*2),k=rnd(1.16,.98);g.beginPath();g.moveTo(cx+Math.cos(a)*rx*.9,cy+dy+Math.sin(a)*ry*.9);g.lineTo(cx+Math.cos(a)*rx*k,cy+dy+Math.sin(a)*ry*k);g.stroke()}
  };
  ring(74,94,0,"#8d7630",150);ring(64,80,4,"#c2a44a",90);ring(55,68,8,"#2f8a52",90);ring(44,54,13,"#16b0a0",70);ring(31,36,20,"#135a9e",40);
  g.fillStyle="#0b1446";g.beginPath();
  g.moveTo(cx,cy+2);g.bezierCurveTo(cx+30,cy+2,cx+33,cy+46,cx+12,cy+46);g.bezierCurveTo(cx+5,cy+46,cx+5,cy+34,cx,cy+34);
  g.bezierCurveTo(cx-5,cy+34,cx-5,cy+46,cx-12,cy+46);g.bezierCurveTo(cx-33,cy+46,cx-30,cy+2,cx,cy+2);g.fill();
  /* the stem */
  g.strokeStyle="rgba(176,168,128,.62)";
  for(let i=0;i<34;i++){const a=stem(.12+i/40*.88),b=stem(.12+(i+1)/40*.88);g.lineWidth=3.6-i*.085;g.beginPath();g.moveTo(a.x,a.y);g.lineTo(b.x,b.y);g.stroke()}
  return s;
}

/* a soft copy is the sharp one painted small: it blurs when stretched, at almost no cost */
function softer(source,by){const s=document.createElement("canvas");s.width=Math.round(420/by);s.height=Math.round(900/by);
  const g=s.getContext("2d");g.imageSmoothingQuality="high";g.drawImage(source,0,0,s.width,s.height);return s}
const sharp=paint(),soft=softer(sharp,3),far=softer(sharp,5.5);
/* where each starts (share of the width), how near it is, and how it turns */
const flock=[[.06,.34,.5],[.93,.62,-.6],[.82,.22,.35],[.14,.2,-.3],[.97,.3,.9],[.02,.55,-.8],[.7,.16,-.5],[.31,.15,.7],[.9,.44,.2],[.1,.42,.4],[.58,.13,-.9],[.45,.11,.6]]
  .map(([at,z,turn],i)=>({at,z,turn,phase:i*1.7,lane:i/12+rnd(.06)}));
let W=0,H=0,dpr=1,last=scrollY,speed=0,raf=0;
function size(){dpr=Math.min(devicePixelRatio||1,2);W=innerWidth;H=innerHeight;c.width=W*dpr;c.height=H*dpr;draw(performance.now())}
function draw(ms){
  const t=still?0:ms/1000,y=scrollY;speed=speed*.9+(y-last)*.1;last=y;
  x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,W,H);
  const light=document.documentElement.dataset.mode==="day";
  for(const f of flock){
    const h=H*(.22+f.z*.62),w=h*(420/900),span=H+h;
    /* scrolling down carries them down; they also sink slowly by themselves */
    const fall=((f.lane*span+(still?0:y*(.18+f.z*.7)+t*(7+f.z*16)))%span+span)%span-h;
    const sway=Math.sin(t*.5+f.phase+y*.0017)*(26+f.z*46);
    const img=f.z>.4?sharp:f.z>.2?soft:far;
    x.save();x.translate(f.at*W+sway,fall+h/2);
    x.rotate(f.turn+Math.sin(t*.42+f.phase+y*.0022)*.24+Math.max(-.5,Math.min(.5,speed*.006))*(f.turn>0?1:-1));
    x.scale(Math.cos(t*.35+f.phase+y*.0011)*.22+.82,1);                 /* it turns edge-on as it floats */
    const aside=Math.min(1,Math.max(0,(Math.abs(f.at-.5)-.16)/.26));      /* quieter behind the words */
    x.globalAlpha=(.2+f.z*.85)*(.28+.72*aside)*(light?.8:1)*(W<700?.5:1);
    x.drawImage(img,-w/2,-h/2,w,h);x.restore();
  }
}
function tick(ms){draw(ms);raf=requestAnimationFrame(tick)}
addEventListener("resize",size);
addEventListener("modechange",()=>draw(performance.now()));
document.addEventListener("visibilitychange",()=>{cancelAnimationFrame(raf);if(!document.hidden&&!still)raf=requestAnimationFrame(tick)});
size();if(!still)raf=requestAnimationFrame(tick);
window.krisFeather=sharp;
})();
