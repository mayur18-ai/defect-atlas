'use strict';
const $ = id => document.getElementById(id);
const names = ['Baseline', 'PatchCore'];
const category = $('category');
const onDevice = Boolean(window.atlasBrowser);
const hosted = !onDevice && !['localhost','127.0.0.1','[::1]'].includes(location.hostname);
$('notice').hidden = !hosted;
const pretty = s => s[0].toUpperCase() + s.slice(1).replaceAll('_', ' ');
const controls = [category, $('normal'), $('defect'), $('drop'), $('toggleCamera'), $('sampleBatch')];
let busy = true, current = null, lastInput = {kind:'defect'};

function changeView(id) {
  mode = id;
  zoom = 1;
  for (const button of $('views').children)
    button.setAttribute('aria-pressed', button.dataset.view === mode);
  $('rise').hidden = document.querySelector('.rotate').hidden = mode !== '3d';
  document.querySelector('.scale').style.visibility = mode === 'photo' ? 'hidden' : 'visible';
  canvas.style.cursor = mode === '3d' ? 'grab' : 'default';
  canvas.style.touchAction = mode === '3d' ? 'none' : 'pan-y';
  $('modelname').textContent = mode === 'photo' ? 'Model input · square view' :
    names[channel] + (mode === '3d' ? ' · Relief' : ' · Intensity');
  repaint();
}
for (const button of $('views').children) button.onclick = () => changeView(button.dataset.view);

function selectModel(i) {
  channel = i;
  updateDecision();
  changeView(mode === 'photo' ? 'heat' : mode);
}

function updateDecision() {
  const i = channel;
  const result = current[i ? 'patchcore' : 'baseline'];
  const label = result.flagged ? 'Possible defect' : 'No defect flagged';
  if ($('decision').textContent !== label) $('decision').textContent = label;
  $('decision').className = result.flagged ? 'bad' : 'positive';
  $('cameraDecision').textContent = label;
  $('cameraDecision').className = $('decision').className;
  $('source').textContent = names[i] + ' · ' + current.source;
  for (const btn of $('models').children) btn.setAttribute('aria-pressed', Number(btn.dataset.channel) === i);
}

function modelButton(i) {
  const btn = document.createElement('button');
  btn.dataset.channel = i;
  btn.innerHTML = '<b></b><strong></strong><small></small><small class="mono"></small><span><i></i></span>';
  btn.onclick = () => selectModel(i);
  return btn;
}

function updateButton(btn, result) {
  const i = Number(btn.dataset.channel);
  const [name, status, caption, values, bar] = btn.children;
  name.textContent = names[i];
  status.className = result.flagged ? 'bad' : 'positive';
  status.textContent = result.flagged ? 'Review' : 'Clear';
  caption.textContent = result.flagged ? 'Above cutoff' : 'Within cutoff';
  values.textContent = result.score.toFixed(3) + ' / ' + result.cutoff.toFixed(3);
  bar.firstChild.style.width = Math.min(100, 50 * result.score / result.cutoff) + '%';
  bar.firstChild.style.background = result.flagged ? '#dd742d' : '';
}
$('models').replaceChildren(modelButton(1), modelButton(0));

async function loadImage(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
}

async function request(url, options) {
  if (onDevice) return window.atlasBrowser.request(url,options);
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const error = Error(typeof body.detail === 'string' ? body.detail : 'Inspection failed. Try another photo.');
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function fail(error) {
  $('loading').textContent = 'Waiting for an image';
  $('message').hidden = false;
  $('message').textContent = error instanceof TypeError ?
    'Cannot reach the inspection server. Reload this page to try again.' : error.message;
}

async function predict(file, signal) {
  if (file.size > 10 * 1024 ** 2) throw Error('Choose an image under 10 MiB.');
  const body = new FormData();
  body.append('category', category.value);
  body.append('file', file);
  return request('/api/predict', {method:'POST', body, signal});
}

async function display(data, kind, file, signal) {
  const [p, m] = await Promise.all([loadImage(data.photo), loadImage(data.maps)]);
  if (signal?.aborted) return;
  lastInput = {kind, file};
  const {photo: preview, maps, ...report} = data;
  const labels = {camera:'Camera frame', upload:'Your photo', normal:'Normal sample', defect:'Defect sample'};
  current = {...report, source: labels[kind]};
  selectedRow = {name: kind === 'upload' ? file.name : labels[kind], result: data};
  $('preview').src = preview;
  $('details').textContent = data.width + ' × ' + data.height + ' · ' + data.inference_ms + ' ms';
  updateButton($('models').children[0], data.patchcore);
  updateButton($('models').children[1], data.baseline);
  $('results').hidden = false;
  $('loading').hidden = true;
  updateDecision();
  setImages(p, m);
}

function clearResult() {
  selectedRow = null;
  $('pdfError').hidden = true;
  lastInput = {kind:'defect'};
  $('results').hidden = $('message').hidden = true;
  $('loading').textContent = 'Inspecting ' + pretty(category.value).toLowerCase() + '…';
  $('loading').hidden = false;
  current = field = photo = null;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  $('preview').removeAttribute('src');
  $('reset').click();
  channel = 1;
  changeView('3d');
}

async function inspect(kind, file) {
  if (busy) return;
  dismissBatch();
  busy = true;
  controls.forEach(c => c.disabled = true);
  $('cameraError').hidden = true;
  clearResult();
  try {
    const data = file ? await predict(file) :
      await request('/api/example/' + category.value + '/' + kind);
    await display(data, kind, file);
  } catch (error) {
    fail(error);
  } finally {
    controls.forEach(c => c.disabled = false);
    busy = false;
  }
}

function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}
$('save').onclick = () => download(new Blob([JSON.stringify(current, null, 2)], {type:'application/json'}),
  'defect-atlas-' + current.category + '.json');
$('normal').onclick = () => inspect('normal');
$('defect').onclick = () => inspect('defect');
category.onchange = () => batchRows.length ? runBatch(batchRows.map(row => row.file)) : inspect(lastInput.kind, lastInput.file);
$('drop').onclick = () => $('file').click();
$('file').onchange = e => {
  chooseFiles(e.target.files);
  e.target.value = '';
};
window.ondragover = e => e.preventDefault();
window.ondrop = e => e.preventDefault();
$('drop').ondragover = () => $('drop').classList.add('over');
$('drop').ondragleave = () => $('drop').classList.remove('over');
$('drop').ondrop = e => {
  e.preventDefault();
  $('drop').classList.remove('over');
  chooseFiles(e.dataTransfer.files);
};

async function start() {
  try {
    const data = await request('/api/health');
    $('lab').hidden = !data.lab;
    if (!data.categories.length) throw Error('No models available. Check your trained model files.');
    for (const cat of data.categories) category.add(new Option(pretty(cat), cat));
    $('health').textContent = (onDevice ? 'On device' : hosted ? 'Hosted' : 'Local') + ' · ' + data.categories.length + ' categories';
    $('health').className = 'ready';
    busy = false;
    await inspect('defect');
  } catch (error) {
    $('health').textContent = 'Unavailable';
    fail(error);
  }
}
