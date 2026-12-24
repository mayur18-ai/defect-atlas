'use strict';

async function browserPdf({category,rows}) {
  const doc = new jspdf.jsPDF({unit:'mm',format:'a4',compress:true});
  const pages = Math.ceil(rows.length/4);
  const checked = rows.filter(row=>row.result);
  const flagged = checked.filter(row=>review(row.result)).length;
  const ink='#102e2f', green='#007558', brown='#a53e12', gray='#4b6264';
  const label = (value,x,y,size=10,color=ink,bold=false,right=false) => {
    doc.setTextColor(color).setFont('helvetica',bold?'bold':'normal').setFontSize(size);
    doc.text(String(value),x,y,{align:right?'right':'left'});
  };
  async function pictures(result,y) {
    const [pic,grid]=await Promise.all([loadImage(result.photo),loadImage(result.maps)]);
    const cv=document.createElement('canvas');
    cv.width=cv.height=256;
    const g=cv.getContext('2d',{willReadFrequently:true});
    g.drawImage(grid,0,0,256,256);
    const data=g.getImageData(0,0,256,256).data;
    for(let i=0;i<3;i++) {
      g.drawImage(pic,0,0,256,256);
      if(i>0){
        const layer=g.getImageData(0,0,256,256),rgba=layer.data;
        for(let j=0;j<rgba.length;j+=4) {
          const t=data[j+2-i],a=Math.min(235,90+.76*t)/255;
          for(let k=0;k<3;k++) rgba[j+k]=rgba[j+k]*(1-a)+colors[t][k]*a;
        }
        g.putImageData(layer,0,0);
      }
      const size=rows.length===1?58:28, x=12+i*(size+4);
      doc.addImage(cv.toDataURL('image/jpeg',.9),'JPEG',x,y,size,size);
      label(['Input','PatchCore','Baseline'][i],x,y+size+4,8,gray);
    }
  }
  for(let page=0;page<pages;page++){
    if(page) doc.addPage();
    doc.setFillColor(ink).rect(0,0,210,33,'F');
    label('DEFECT ATLAS    /    ON-DEVICE INSPECTION',12,10,9,'#99edce',true);
    label('Inspection report',12,25,21,'#ffffff',true);
    label(pretty(category),198,25,15,'#ffffff',true,true);
    label(new Date().toISOString().slice(0,10),198,10,9,'#ffffff',false,true);
    const counts=[['Total',rows.length,ink],['Review',flagged,brown],['Clear',checked.length-flagged,green],['Skipped',rows.length-checked.length,gray]];
    counts.forEach(([name,count,color],i)=>{
      doc.setFillColor('#eff5f2').roundedRect(12+i*47,39,44,15,2,2,'F');
      label(count,16+i*47,49,15,color,true);
      label(name,52+i*47,48.5,9,color,true,true);
    });
    for(let i=0;i<4;i++){
      const index=page*4+i,row=rows[index];
      if(!row) break;
      const y=65+47*i, r=row.result;
      const name=row.name.replace(/[^\x20-\x7e]/g,'?');
      label((index+1)+'.  '+(name.length>48?name.slice(0,36)+'...'+name.slice(-9):name),12,y,10,ink,true);
      label(!r?'Skipped':review(r)?'Review':'Clear',198,y,10,!r?gray:review(r)?brown:green,true,true);
      if(r) {
        await pictures(r,y+4);
        const left=rows.length===1?12:111, top=y+(rows.length===1?85:9);
        label('Model',left,top,8,gray,true);
        label('Score / cutoff',198,top,8,gray,true,true);
        [r.patchcore,r.baseline].forEach((m,j)=>{
          const line=top+9*(j+1);
          label(j?'Baseline':'PatchCore',left,line,9,ink,true);
          label(m.flagged?'Review':'Clear',left+24,line,8,m.flagged?brown:green);
          label(m.score.toFixed(3)+' / '+m.cutoff.toFixed(3),198,line,9,ink,false,true);
        });
      } else label(issues[row.issue],12,y+12,10,gray);
      doc.setDrawColor('#ccdcd8').line(12,y+(rows.length===1?116:40),198,y+(rows.length===1?116:40));
    }
    label('Review if either model exceeds its cutoff. Inspect flagged images manually.',12,263,10,ink,true);
    label('Heatmaps show relative intensity within each image. A clear result can still miss defects.',12,270,9,gray);
    label('Defect Atlas   /   MVTec AD (c) 2019 MVTec Software GmbH   /   CC BY-NC-SA 4.0',12,287,8,gray);
    label((page+1)+' / '+pages,198,287,8,ink,true,true);
  }
  return doc.output('blob');
}
