'use strict';
const {summary:{base:b,pc:p,transitions:t},categories,rows,sizes}=ATLAS;
const $=id=>document.getElementById(id),txt=(i,x)=>$(i).textContent=x,fmt=x=>x.toFixed(2),pct=n=>(n*100).toFixed(1)+'%',pretty=s=>s[0].toUpperCase()+s.slice(1).replaceAll('_',' ');
const names=['Baseline','PatchCore'],cat=$('category'),outcome=$('outcome'),defect=$('defect'),cache={},pending={};
let cases=[],pos=0,version=0;
function selectOptions(el,opts,start){
 el.replaceChildren(...opts.map(([v,n])=>new Option(n,v)));if(opts.some(([v])=>v===start))el.value=start
}
function loadCategory(c,data){cache[c]=data;pending[c]?.(data)}
function readCategory(c){return cache[c]||new Promise((resolve,reject)=>{
 const script=document.createElement('script');script.src=c+'.js';pending[c]=resolve;script.onerror=reject;document.body.append(script)
})}
function page(id){
 for(const item of document.querySelectorAll('main>section'))item.hidden=item.id!==id;
 for(const btn of $('nav').children)btn.setAttribute('aria-pressed',btn.dataset.page===id);
 if(id==='inspect')repaint();window.scrollTo(0,0);
}
for(const btn of $('nav').children)btn.onclick=()=>page(btn.dataset.page);
$('help').onclick=()=>$('about').showModal();$('close').onclick=()=>$('about').close();
function view(id){
 mode=id;zoom=1;
 for(const btn of $('views').children)btn.setAttribute('aria-pressed',btn.dataset.view===mode);
 $('rise').hidden=mode!=='3d';document.querySelector('.rotate').hidden=mode!=='3d';canvas.style.cursor=mode==='3d'?'grab':'default';
 canvas.style.touchAction=mode==='3d'?'none':'pan-y';document.querySelector('.scale').style.visibility=mode==='photo'?'hidden':'visible';
 txt('modelname',mode==='photo'?'Source image':names[channel]+' · '+(mode==='3d'?'Relief':'Intensity'));repaint();
}
for(const btn of $('views').children)btn.onclick=()=>view(btn.dataset.view);
function showModels(r){
 $('models').replaceChildren();
 for(const [i,key] of ['baseline','patchcore'].entries()){
  const val=r[key],lim=r[key+'_cutoff'],flag=val>lim,btn=document.createElement('button');
  const state=flag?(r.actual?'Detected':'False alarm'):(r.actual?'Missed':'Cleared');
  btn.setAttribute('aria-pressed',i===channel);
  btn.innerHTML='<b>'+names[i]+' &nbsp; <small class="'+(flag===!!r.actual?'positive':'bad')+'">'+state+'</small></b><span class="mono">'+fmt(val)+' / '+fmt(lim)+'</span><span><i style="width:'+Math.min(100,50*val/lim)+'%"></i></span>';
  btn.onclick=()=>{channel=i;showModels(r);view(mode==='photo'?'3d':mode)};$('models').append(btn)
 }
}
async function choose(i){
 const serial=++version;pos=(i+cases.length)%cases.length;
 const r=cases[pos],c=r.category;txt('title',pretty(c)+' · '+(r.actual?pretty(r.defect):'Normal'));
 txt('path',r.file);txt('position',(pos+1)+' / '+cases.length);txt('tag',r.outcome);
 $('tag').className=['Both missed','Regression','New false alarm','Both flagged'].includes(r.outcome)?'warn':'';
 showModels(r);field=null;ctx.clearRect(0,0,canvas.width,canvas.height);$('original').removeAttribute('src');$('mask').getContext('2d').clearRect(0,0,256,256);
 $('loading').hidden=false;txt('loading','Loading sample…');
 try{
  const data=await readCategory(c);if(serial!==version)return;
  const [src,map]=data[r.file];
  const photo=new Image(),img=new Image();img.src=map;photo.src=src;
  await Promise.all([img.decode(),photo.decode()]);if(serial!==version)return;
  $('original').src=src;$('loading').hidden=true;setImages(photo,img);
  if($('film').children.length!==cases.length||$('film').dataset.first!==c+cases[0].file){
   $('film').replaceChildren();$('film').dataset.first=c+cases[0].file;
   cases.forEach((row,j)=>{
    const btn=document.createElement('button'),im=new Image(),num=document.createElement('span');
    im.alt=row.file;im.src=data[row.file][0];num.textContent=row.file.split('/').at(-1).slice(0,-4);
    btn.title=pretty(row.defect)+' · '+row.outcome;btn.onclick=()=>choose(j);btn.append(im,num);$('film').append(btn)
   })
  }
  const film=$('film');[...film.children].forEach((el,j)=>el.setAttribute('aria-pressed',j===pos));
  const a=film.children[pos];film.scrollLeft+=a.getBoundingClientRect().left-film.getBoundingClientRect().left-film.clientWidth/2+50
 }catch(err){if(serial===version)txt('loading','Image unavailable. Reload to try again.');console.error(err)}
}
function filter(group='',kind='',file=''){
 let set=rows.filter(r=>r.category===cat.value);
 const opts=[['','All outcomes'],...Object.keys(t).map(k=>[k,k+' ('+set.filter(r=>r.outcome===k).length+')']).filter(([k])=>set.some(r=>r.outcome===k))];
 selectOptions(outcome,opts,group);
 if(outcome.value)set=set.filter(r=>r.outcome===outcome.value);
 selectOptions(defect,[['','All labels'],...[...new Set(set.map(r=>r.defect))].sort().map(k=>[k,k==='good'?'Normal':pretty(k)])],kind);
 cases=set.filter(r=>!defect.value||r.defect===defect.value);$('film').replaceChildren();$('prev').disabled=$('next').disabled=cases.length===1;
 choose(Math.max(0,cases.findIndex(r=>r.file===file)));
}
cat.onchange=()=>filter();outcome.onchange=()=>filter(outcome.value);defect.onchange=()=>filter(outcome.value,defect.value);
$('prev').onclick=()=>choose(pos-1);$('next').onclick=()=>choose(pos+1);
function cards(id,list){$(id).innerHTML=list.map(([a,b,c])=>'<div class="stat"><span class="kicker">'+a+'</span><strong>'+b+'</strong><p>'+c+'</p></div>').join('')}
function button(c,label,g=''){return '<button data-cat="'+c+'" data-group="'+g+'">'+label+'</button>'}
function cell(r,k){return r[k]?button(r.category,r[k],k):'0'}
function row(data){return '<tr>'+data.map(v=>'<td>'+v+'</td>').join('')+'</tr>'}
function recall(c,m){return c[m+'_tp']/c.base_anomalous}
function gain(c){return recall(c,'pc')-recall(c,'base')}
function rank(){
 const sort=$('sort').value,ordered=[...categories].sort((x,y)=>sort==='alpha'?x.category.localeCompare(y.category):(sort==='gain'?1:-1)*(gain(y)-gain(x)));
 $('ranking').innerHTML=ordered.map(r=>{
 const a=recall(r,'base'),v=recall(r,'pc'),d=gain(r);
 return row([button(r.category,pretty(r.category)),'<div class="bars"><i style="width:'+pct(a)+'"></i><i style="width:'+pct(v)+'"></i></div>',pct(a),pct(v),'<b class="'+(d<0?'bad':'positive')+'">'+(d>0?'+':'')+(100*d).toFixed(1)+' pp</b>',r.base_fp+' / '+r.pc_fp,r.base_image_auroc.toFixed(3)+' / '+r.pc_image_auroc.toFixed(3)])
 }).join('')
}
$('sort').onchange=rank;
$('errors').innerHTML=[...categories].sort((x,y)=>y.base_fn-x.base_fn).map(r=>row([button(r.category,pretty(r.category)),r.base_fn,cell(r,'Recovered'),cell(r,'Both missed'),cell(r,'Regression'),r.pc_fn])).join('');
document.addEventListener('click',e=>{const a=e.target.closest('[data-cat]');if(a){cat.value=a.dataset.cat;channel=1;page('inspect');view('3d');filter(a.dataset.group)}});
cards('stats',[['PatchCore recall',pct(p.tp/1258),'Baseline '+pct(b.tp/1258)],['False alarm rate',pct(p.fp/467),'Baseline '+pct(b.fp/467)],['Image AUROC',p.image_auroc.toFixed(4),'Baseline '+b.image_auroc.toFixed(4)],['Pixel AUROC',p.pixel_auroc_224.toFixed(4),'Baseline '+b.pixel_auroc_224.toFixed(4)]]);
txt('take','PatchCore caught '+p.tp+' of 1,258 defects compared with '+b.tp+' for the baseline. False alarms rose from '+b.fp+' to '+p.fp+' among 467 normal images.');
cards('flow',[['Original misses',b.fn,'Baseline'],['Recovered',t.Recovered,pct(t.Recovered/b.fn)+' of original misses'],['Still missed',t['Both missed'],'Neither model flagged these'],['New misses',t.Regression,p.fn+' total PatchCore misses']]);
cards('sizes',sizes.map((s,i)=>[['Below 1%','1% to under 5%','5% or more'][i],s.recovered+' / '+s.baseline_misses,pct(s.recovered/s.baseline_misses)+' recovered']));
selectOptions(cat,categories.map(r=>[r.category,pretty(r.category)]),'pill');page('inspect');view('3d');filter('Recovered','','test/crack/004.png');
rank();
