/* moonlit (or daytime) grove: soft, layered and painted once; only water, mist and light move */
(()=>{
const c=document.getElementById("grove");if(!c)return;
const x=c.getContext("2d"),calm=matchMedia("(prefers-reduced-motion: reduce)").matches;
const R=n=>{const v=Math.sin(n*127.1+1.7)*43758.5453;return v-Math.floor(v)};
const PAL={night:{far:["#15302F","#214241"],mid:["#10271F","#1A392F"],near:["#081714","#12291F"],water:["#dffcf5","#4E958F","#0c3b40"],mist:"170,235,220",rim:"#2C5C4C"},
  day:{far:["#a9d3bd","#cfe9da"],mid:["#4f9668","#8cc48d"],near:["#13503c","#4a8f4e"],water:["#ffffff","#9fe0da","#2f8f92"],mist:"255,255,255",rim:"#c3e79a"}};
let W=0,H=0,layers,mode,raf,last=0,visible=true;
const make=(w,h)=>{const e=document.createElement("canvas");e.width=w;e.height=h;return e};
function tuft(base,light,rim,seed){ /* one soft clump of small leaves, lit from the upper left */
  const s=make(160,160),g=s.getContext("2d");
  for(let i=0;i<1100;i++){const k=seed*997+i,a=R(k)*6.283,d=Math.pow(R(k+1),.62)*(58+Math.sin(a*3+seed)*14),px=80+Math.cos(a)*d,py=80+Math.sin(a)*d*.78,
      lit=((80-px)*.6+(80-py))/90+R(k+2)*.55-.2;
    g.globalAlpha=1;g.fillStyle=lit>.78?rim:lit>.3?light:base;g.beginPath();g.ellipse(px,py,3.4+R(k+3)*3,1.5+R(k+4)*1.3,R(k+5)*3.14,0,7);g.fill()}
  return s}
function ridge(p,tint,side,cfg,seed){
  const g=p.getContext("2d"),X=u=>W/2+side*(W*cfg.gap+u*W*(.56-cfg.gap));
  const Y=u=>H*(cfg.y0-(cfg.y0-cfg.y1)*Math.pow(u,.6));
  g.fillStyle=tint[0];g.beginPath();g.moveTo(X(0),H);for(let u=0;u<=1.001;u+=.04)g.lineTo(X(u),Y(u)+H*.045+Math.sin(u*17+seed)*H*.012);g.lineTo(X(1.1),H*cfg.y1+H*.05);g.lineTo(X(1.1),H);g.fill();
  const clumps=[0,1,2,3,4,5,6].map(k=>tuft(tint[0],tint[1],PAL[mode].rim,seed+k));
  const size=Math.max(70,W*cfg.size);
  for(let i=0;i<cfg.n;i++){const k=seed+i*7.31,u=i<cfg.n*.35?i/(cfg.n*.35):R(k)*1.05,depth=i<cfg.n*.35?R(k+1)*.08:Math.pow(R(k+1),1.4),
      px=X(u)+(R(k+2)-.5)*size*.4,py=Y(u)+size*.2+depth*(H-Y(u))+(R(k+3)-.5)*size*.35,s=size*(.6+R(k+4)*.75);
    g.save();g.translate(px,py);if(R(k+5)>.5)g.scale(-1,1);g.rotate((R(k+6)-.5)*.7);g.globalAlpha=1;g.drawImage(clumps[i%7],-s/2,-s/2,s,s);g.restore()}
}
function build(){
  mode=document.documentElement.dataset.mode==="day"?"day":"night";const P=PAL[mode];
  layers=[0,1,2].map(()=>make(W,H));
  const conf=[{gap:.022,y0:.34,y1:.17,size:.07,n:300},{gap:.07,y0:.52,y1:.27,size:.085,n:320},{gap:.15,y0:.94,y1:.52,size:.11,n:240}];
  [P.far,P.mid,P.near].forEach((tint,i)=>[-1,1].forEach(s=>ridge(layers[i],tint,s,conf[i],i*1000+(s+2)*377)));
}
function glow(cx,cy,r,rgb,a){const g=x.createRadialGradient(cx,cy,0,cx,cy,r);g.addColorStop(0,`rgba(${rgb},${a})`);g.addColorStop(1,`rgba(${rgb},0)`);x.fillStyle=g;x.fillRect(cx-r,cy-r,r*2,r*2)}
function mist(y,a,t,seed){for(let i=0;i<9;i++){const px=((R(seed+i)*W+t*(6+R(seed+i+1)*10))%(W*1.4))-W*.2;x.save();x.translate(px,y+(R(seed+i+2)-.5)*H*.05);x.scale(3.2,1);glow(0,0,W*.06,PAL[mode].mist,a);x.restore()}}
function frame(t){
  const P=PAL[mode];x.clearRect(0,0,W,H);
  if(mode==="night"){
    for(let i=0;i<110;i++){x.fillStyle=`rgba(220,255,245,${.15+.6*Math.max(0,Math.sin(t*.7+i*2.3))*R(i+9)})`;x.fillRect(R(i+1)*W,R(i+2)*H*.45,1.4,1.4)}
    const mx=W*.8,my=H*.2,mr=Math.min(W,H)*.045;x.fillStyle="#E4F5EE";x.beginPath();x.arc(mx,my,mr,0,7);x.fill();
  }
  x.drawImage(layers[0],0,0);
  const top=H*.33,fw=Math.max(54,W*.065);
  x.fillStyle=P.water[1];x.beginPath();x.moveTo(W/2-fw/2,top);x.bezierCurveTo(W/2-fw*.6,H*.75,W/2-fw*.8,H*.9,W/2-fw*1.05,H);x.lineTo(W/2+fw*1.05,H);x.bezierCurveTo(W/2+fw*.8,H*.9,W/2+fw*.6,H*.75,W/2+fw/2,top);x.fill();
  x.save();x.globalCompositeOperation="destination-out";const lip=x.createLinearGradient(0,top,0,top+H*.07);lip.addColorStop(0,"rgba(0,0,0,.95)");lip.addColorStop(1,"rgba(0,0,0,0)");x.fillStyle=lip;x.fillRect(W/2-fw,top-2,fw*2,H*.07+2);x.restore();
  x.globalCompositeOperation="destination-over";x.drawImage(layers[0],0,0);x.globalCompositeOperation="source-over";for(let i=0;i<5;i++)glow(W/2+(i-2)*fw*.3,top+8+Math.sin(t*1.4+i)*3,fw*.5,P.mist,.2);
  x.lineCap="round";for(let i=0;i<140;i++){const u=R(i)-.5,p=(R(i+1)+t*(.22+R(i+2)*.3))%1,y=top+p*p*(H-top),len=10+p*46,px=W/2+u*fw*(.85+p*1.1);
    const s=x.createLinearGradient(0,y,0,y+len);s.addColorStop(0,"rgba(255,255,255,0)");s.addColorStop(.7,`rgba(255,255,255,${.2+R(i+3)*.5})`);s.addColorStop(1,"rgba(255,255,255,0)");x.strokeStyle=s;x.lineWidth=1+R(i+4)*2.4;x.beginPath();x.moveTo(px,y);x.lineTo(px+u*3,y+len);x.stroke()}
  mist(H*.45,mode==="day"?.05:.035,t,40);x.drawImage(layers[1],0,0);
  mist(H*.7,mode==="day"?.04:.025,t*1.4,80);x.drawImage(layers[2],0,0);
  for(let i=0;i<14;i++)glow(W/2+(R(i+70)-.5)*fw*4+Math.sin(t+i)*12,H-R(i+71)*H*.07,18+R(i+72)*34,P.mist,.22);
  for(let i=0;i<30;i++){const px=(R(i+20)*W+Math.sin(t*.35+i)*40+W)%W,py=H*.5+R(i+21)*H*.45+Math.cos(t*.5+i*2)*18,a=Math.max(0,Math.sin(t*1.3+i*2.1));
    glow(px,py,9,mode==="day"?"255,190,90":"255,232,140",a*.8);x.fillStyle=`rgba(255,250,210,${a})`;x.fillRect(px-1,py-1,2,2)}
}
const size=()=>{const w=c.clientWidth,h=c.clientHeight;if(!w||(w===W&&h===H&&layers))return;W=c.width=w;H=c.height=h;build();frame(3)};
const tick=ms=>{if(ms-last>32){last=ms;frame(ms/1000)}if(visible&&!calm)raf=requestAnimationFrame(tick)};
new ResizeObserver(size).observe(c);
new IntersectionObserver(([e])=>{visible=e.isIntersecting;cancelAnimationFrame(raf);if(visible&&!calm)raf=requestAnimationFrame(tick)}).observe(c);
addEventListener("modechange",()=>{build();frame(performance.now()/1000)});
size();
})();
