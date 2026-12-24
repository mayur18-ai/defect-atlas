const canvas=document.getElementById('surface'),ctx=canvas.getContext('2d'),viewport=document.getElementById('viewport');
let mode='3d',field=null,photo=null,channel=1,yaw=-.49,pitch=.69,zoom=1,rise=1,showMask=false,drag=null;
const palette=[[29,43,94],[19,105,164],[21,191,209],[47,232,172],[255,225,85],[255,111,44],[255,44,100]];
const colors=Array.from({length:256},(_,i)=>{let a=i*5.999/255,j=Math.floor(a);return palette[j].map((v,k)=>v+(palette[j+1][k]-v)*(a-j))});
const sample=document.createElement('canvas');sample.width=sample.height=64;const sc=sample.getContext('2d',{willReadFrequently:true});
function setImages(p,m){
 photo=p;sc.drawImage(m,0,0,64,64);field=sc.getImageData(0,0,64,64).data;
 const g=document.getElementById('mask').getContext('2d');g.drawImage(p,0,0,256,256);g.fillStyle='#05182785';g.fillRect(0,0,256,256);
 for(let i=0;i<4096;i++){const a=field[4*i+2];if(a){g.fillStyle='rgba(85,255,178,'+Math.min(1,a/152)+')';g.fillRect(i%64*4,Math.floor(i/64)*4,4,4)}}
 draw();
}
function draw(){
 if(!field||!viewport.offsetWidth)return;
 const scale=Math.min(window.devicePixelRatio||1,drag?1:1.65),w=canvas.width=Math.floor(viewport.clientWidth*scale),h=canvas.height=Math.floor(viewport.clientHeight*scale);
 const sa=Math.sin(yaw),ca=Math.cos(yaw),sp=Math.sin(pitch),cp=Math.cos(pitch),k=Math.min(w*.69,h*.825)*zoom;
 function proj(x,y,z=0){const a=x*ca-y*sa,b=x*sa+y*ca;return [w*.5+a*k,h*.55+(b*sp-z*cp)*k,b*cp+z*sp]}
 function line(a,b,color,width=1){ctx.strokeStyle=color;ctx.lineWidth=width*scale;ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.stroke()}
 function maskAt(i){return field[i*4+2]>25}
 function border(i){return maskAt(i)&&(!maskAt(i-1)||!maskAt(i+1)||!maskAt(i+64)||!maskAt(i-64))}
 if(mode!=='3d'){
  const side=Math.min(h*.93,w*.89)*zoom,X=(w-side)/2,Y=(h-side)/2;
  ctx.drawImage(photo,X,Y,side,side);
  const rgba=sc.createImageData(64,64);
  for(let i=0;i<4096;i++){
   let t=field[4*i+channel],edge=showMask&&border(i);
   rgba.data.set(edge?[255,255,255,255]:[...colors[t],mode==='heat'?Math.min(235,90+t*.76):0],4*i);
  }
  sc.putImageData(rgba,0,0);ctx.drawImage(sample,X,Y,side,side);return;
 }
 for(let i=-20;i<=20;i++){
  const color=i%5===0?'#34505b70':'#30445260';
  line(proj(i/10,-2,-.076),proj(i/10,2,-.076),color,.75);
  line(proj(-2,i/10,-.076),proj(2,i/10,-.076),color,.75)
 }
 const shape=[[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]];
 ctx.beginPath();shape.forEach(([x,y])=>{const [u,v]=proj(x,y,-.074);ctx.lineTo(u,v)});ctx.closePath();ctx.fillStyle='#0a1925';ctx.shadowBlur=25*scale;ctx.shadowColor='#000';ctx.fill();ctx.shadowBlur=0;ctx.strokeStyle='#52829a';ctx.stroke();
 // Orthographic projection with per-pixel depth testing. Height is map intensity.
 const pic=ctx.getImageData(0,0,w,h),out=pic.data,zbuf=new Float32Array(w*h).fill(-10),points=[];
 for(let j=0;j<64;j++)for(let i=0;i<64;i++){
  const n=j*64+i,t=field[n*4+channel]/255,x=i/63-.5,y=j/63-.5;
  points.push([...proj(x,y,.48*rise*t**1.8),t*255,i,j]);
  if(i===0||i===63||j===0||j===63){
   line(points[n],proj(x,y,-.074),'#64cce66b',.6)
  }
 }
 function triangle(a,b,c){
  const dx=b[0]-a[0],dy=b[1]-a[1],ex=c[0]-a[0],ey=c[1]-a[1],det=dx*ey-dy*ex;
  if(Math.abs(det)<.001)return;
  const x0=Math.max(0,Math.ceil(Math.min(a[0],b[0],c[0]))),x1=Math.min(w-1,Math.floor(Math.max(a[0],b[0],c[0]))),y0=Math.max(0,Math.ceil(Math.min(a[1],b[1],c[1]))),y1=Math.min(h-1,Math.floor(Math.max(a[1],b[1],c[1])));
  const shade=.76+.24*Math.min(1,Math.abs(det)/(k*k/3969));
  for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
   let u=((x-a[0])*ey-(y-a[1])*ex)/det,v=((y-a[1])*dx-(x-a[0])*dy)/det,r=1-u-v;
   if(u<-.00001||v<-.00001||r<-.00001)continue;
   const p=y*w+x,z=a[2]*r+b[2]*u+c[2]*v;
   if(z<zbuf[p])continue;
   zbuf[p]=z;
   const t=r*a[3]+u*b[3]+v*c[3],color=colors[Math.max(0,Math.min(255,Math.round(t)))],i=r*a[4]+u*b[4]+v*c[4],j=r*a[5]+u*b[5]+v*c[5];
   const grid=(i%2<.073||j%2<.073)?27:0,contour=t%18<1.1?23:0,edge=showMask&&border(Math.round(j)*64+Math.round(i));
   for(let q=0;q<3;q++)out[p*4+q]=edge?255:color[q]*shade+grid+contour;
   out[p*4+3]=255;
  }
 }
 for(let j=0;j<63;j++)for(let i=0;i<63;i++){
  const a=j*64+i;triangle(points[a],points[a+1],points[a+64]);triangle(points[a+64],points[a+1],points[a+65])
 }
 // Composite the side grid behind the surface.
 const bg=ctx.getImageData(0,0,w,h).data;
 for(let i=0;i<zbuf.length;i++)if(zbuf[i]===-10&&bg[4*i+3]!==out[4*i+3]){for(let q=0;q<4;q++)out[4*i+q]=bg[4*i+q]}
 ctx.putImageData(pic,0,0);
}
let scheduled=false;
function repaint(){if(!scheduled){scheduled=true;requestAnimationFrame(()=>{scheduled=false;draw()})}}
function orbit(x,y){yaw+=x;pitch=Math.max(.22,Math.min(1.5,pitch+y));repaint()}
function magnify(f){zoom=Math.max(.55,Math.min(2.15,zoom*f));repaint()}
canvas.onpointerdown=e=>{if(mode!=='3d')return;drag=e;canvas.setPointerCapture(e.pointerId)};
canvas.onpointermove=e=>{if(drag){orbit((e.clientX-drag.clientX)*.009,(e.clientY-drag.clientY)*.007);drag=e}};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=()=>{drag=null;repaint()};
canvas.addEventListener('wheel',e=>{e.preventDefault();magnify(Math.exp(-.001*e.deltaY))},{passive:false});
canvas.onkeydown=e=>{const k=e.key;if(k.startsWith('Arrow')){e.preventDefault();orbit(k==='ArrowLeft'?-.15:k==='ArrowRight'?.15:0,k==='ArrowDown'?.12:k==='ArrowUp'?-.12:0)}else if(k==='+'||k==='=')magnify(1.1);else if(k==='-')magnify(.9)};
document.getElementById('height').oninput=e=>{rise=e.target.value/100;repaint()};
document.getElementById('outline').onchange=e=>{showMask=e.target.checked;repaint()};
document.getElementById('reset').onclick=()=>{yaw=-.49;pitch=.69;rise=zoom=1;document.getElementById('height').value=100;repaint()};
new ResizeObserver(repaint).observe(viewport);

