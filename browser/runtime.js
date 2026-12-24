'use strict';
// This script is loaded only by the static edition. The API build uses FastAPI.
window.atlasBrowser = (() => {
  let engine, product, pending;
  const make = (size) => {
    const cv = document.createElement('canvas');
    cv.width = cv.height = size;
    return cv;
  };
  const error = (message,status) => Object.assign(new Error(message),{status});
  async function json(path,signal) {
    const r = await fetch('models/'+path+'.json',{signal});
    if (!r.ok) throw Error('Cannot load example data. Please refresh.');
    return r.json();
  }

  async function prepare(cat,signal) {
    if (engine && product === cat) return;
    if (engine) await engine.release();
    engine = product = null;
    const notice = document.getElementById('loading');
    notice.textContent = 'Loading the ' + cat.replace('_',' ') + ' model…';
    ort.env.wasm.numThreads = 1;
    ort.env.wasm.wasmPaths = new URL('vendor/', location.href).href;
    const res = await fetch('models/'+cat+'.onnx',{signal});
    if (!res.ok) throw Error('Model download failed. Check your connection and retry.');
    const bytes = await res.arrayBuffer();
    signal?.throwIfAborted();
    notice.textContent = 'Starting the detector…';
    engine = await ort.InferenceSession.create(bytes,{executionProviders:['wasm'],graphOptimizationLevel:'all'});
    product = cat;
  }

  // Match the source pipeline's separable bilinear downsampling and byte rounding.
  function weights(n) {
    const step=n/224, span=Math.max(1,step);
    return Array.from({length:224},(_,i)=>{
      const center=(i+.5)*step-.5, start=Math.max(0,Math.floor(center-span)+1);
      const end=Math.min(n,Math.ceil(center+span));
      const values=Array.from({length:end-start},(_,j)=>1-Math.abs(start+j-center)/span);
      const sum=values.reduce((a,b)=>a+b,0);
      return {start, filter:values.map(v=>v/sum)};
    });
  }
  function resize(data,w,h) {
    const temp=new Uint8Array(224*h*3), rgb=new Uint8Array(224*224*3);
    const wx=weights(w), wy=weights(h);
    for(let y=0;y<h;y++) for(let x=0;x<224;x++){
      const {start,filter}=wx[x];
      for(let k=0;k<3;k++) {
        let sum=0;
        for(let j=0;j<filter.length;j++) sum+=filter[j]*data[4*(w*y+start+j)+k];
        temp[3*(224*y+x)+k]=Math.round(sum);
      }
    }
    for(let y=0;y<224;y++){
      const {start,filter}=wy[y];
      for(let x=0;x<224*3;x++){
        let sum=0;
        for(let j=0;j<filter.length;j++) sum+=filter[j]*temp[(start+j)*224*3+x];
        rgb[y*224*3+x]=Math.round(sum);
      }
    }
    return rgb;
  }

  async function infer(file,cat,signal) {
    if (!['image/jpeg','image/png','image/webp'].includes(file.type))
      throw error('Choose a JPEG, PNG or WebP image.',415);
    let im;
    try { im=await createImageBitmap(file); }
    catch { throw error('Choose a readable JPEG, PNG or WebP image.',415); }
    const {width,height}=im;
    if(width*height>16000000||Math.max(width,height)>16384) {
      im.close();
      throw error('Resize the photo to 16 megapixels or fewer.',413);
    }
    const original = make(1);
    original.width=width;
    original.height=height;
    const g=original.getContext('2d');
    g.drawImage(im,0,0);
    im.close();
    const preview = make(448);
    preview.getContext('2d').drawImage(original,0,0,448,448);
    const rgb=resize(g.getImageData(0,0,width,height).data,width,height);
    original.width=1;
    const ref=await json(cat+'-normal',signal);
    await prepare(cat,signal);
    signal?.throwIfAborted();
    document.getElementById('loading').textContent='Inspecting on your device…';
    const start=performance.now();
    const {scores,maps}=await engine.run({pixels:new ort.Tensor('uint8',rgb,[1,224,224,3])});
    const inference_ms=Math.round(performance.now()-start);
    const grid=make(64), ctx=grid.getContext('2d'), pixels=ctx.createImageData(64,64);
    for(let i=0;i<4096;i++){
      pixels.data[4*i]=maps.data[i];
      pixels.data[4*i+1]=maps.data[4096+i];
      pixels.data[4*i+3]=255;
    }
    ctx.putImageData(pixels,0,0);
    const verdict=(score,{cutoff})=>({score,cutoff,flagged:score>cutoff});
    return {category:cat,width,height,inference_ms,photo:preview.toDataURL('image/webp',.9),
      maps:grid.toDataURL(),baseline:verdict(scores.data[0],ref.baseline),
      patchcore:verdict(scores.data[1],ref.patchcore)};
  }

  async function request(path,opts={}) {
    if (path==='/api/health') return json('index');
    if (path.startsWith('/api/example/')) return json(path.split('/').slice(-2).join('-'),opts.signal);
    if (path!=='/api/predict') throw Error('Unknown inspection request.');
    if (pending) await pending.catch(()=>{});
    opts.signal?.throwIfAborted();
    pending=infer(opts.body.get('file'),opts.body.get('category'),opts.signal);
    try { return await pending; } finally { pending=null; }
  }
  return {request,report:payload=>browserPdf(payload)};
})();
