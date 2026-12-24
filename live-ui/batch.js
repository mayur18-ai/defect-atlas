'use strict';

let batchRows = [], selectedRow = null;
const issues = {unreadable:'Unreadable image', oversize:'Too large', cancelled:'Stopped', failed:'Inspection failed'};
const review = data => data.patchcore.flagged || data.baseline.flagged;

function dismissBatch() {
  batchRows = [];
  $('queue').replaceChildren();
  $('batch').hidden = $('batchError').hidden = true;
}

function chooseFiles(list) {
  if (busy || !list.length) return;
  if (list.length > 25) {
    $('batchError').textContent = 'Choose up to 25 images of the same category. No new files were processed.';
    $('batchError').hidden = false;
    return;
  }
  if (list.length === 1) inspect('upload', list[0]);
  else runBatch(Array.from(list));
}

function renderRow(row, index) {
  const {result, issue, name} = row;
  const btn = $('queue').children[index];
  const number = String(index+1).padStart(2, '0');
  const icon = document.createElement(result ? 'img' : 'span');
  if (result) {
    icon.src = result.photo;
    icon.alt = '';
  } else {
    icon.className = 'mono';
    icon.textContent = number;
  }
  const desc = document.createElement('div');
  const label = document.createElement('b');
  const summary = document.createElement('small');
  const status = document.createElement('strong');
  label.textContent = (result ? number + '  ' : '') + name;
  btn.title = name;
  if (result) {
    status.textContent = review(result) ? 'Review' : 'Clear';
    status.className = review(result) ? 'bad' : 'positive';
    summary.textContent = result.baseline.flagged !== result.patchcore.flagged ?
      (result.patchcore.flagged ? 'PatchCore only' : 'Baseline only') : 'Models agree';
  } else {
    summary.textContent = issues[issue] || 'Waiting';
    status.textContent = issue ? 'Skipped' : '';
  }
  desc.append(label,summary);
  btn.replaceChildren(icon,desc,status);
}

function updateTotals(done) {
  const checked = batchRows.filter(r => r.result);
  const flagged = checked.filter(r => review(r.result)).length;
  const skipped = batchRows.filter(r => r.issue).length;
  $('progress').value = done;
  $('totals').textContent = checked.length + ' inspected · ' + flagged + ' review · ' +
    (checked.length - flagged) + ' clear · ' + skipped + ' skipped';
}

async function selectRow(index) {
  const row = batchRows[index];
  if (!row?.result || busy) return;
  busy = true;
  controls.forEach(c => c.disabled = true);
  $('clearBatch').disabled = true;
  clearResult();
  try {
    await display(row.result, row.file.sample || 'upload', row.file.sample ? null : row.file);
    current.source = row.file.sample ? row.name : 'Photo ' + (index + 1);
    updateDecision();
    Array.from($('queue').children).forEach((btn,i) => btn.setAttribute('aria-pressed', i === index));
  } catch (error) {
    fail(error);
  } finally {
    busy = false;
    controls.forEach(c => c.disabled = false);
    $('clearBatch').disabled = false;
  }
}

async function runBatch(files) {
  if (busy) return;
  dismissBatch();
  clearResult();
  busy = true;
  controls.forEach(c => c.disabled = true);
  $('cameraError').hidden = true;
  const controller = new AbortController();
  $('cancelBatch').onclick = () => controller.abort();
  $('batch').hidden = $('cancelBatch').hidden = false;
  $('clearBatch').hidden = $('batchPdf').hidden = true;
  $('progress').hidden = false;
  $('progress').max = files.length;
  batchRows = files.map(file => ({file, name:file.name}));
  batchRows.forEach((row,i) => {
    const btn = document.createElement('button');
    btn.disabled = true;
    btn.onclick = () => selectRow(i);
    $('queue').append(btn);
    renderRow(row,i);
  });
  updateTotals(0);
  for (const [i,row] of batchRows.entries()) {
    const title = 'Inspecting ' + (i+1) + ' of ' + files.length;
    $('loading').textContent = $('batchTitle').textContent = title;
    const signal = controller.signal;
    if (signal.aborted) row.issue = 'cancelled';
    else if (row.file.size > 10 * 1024 ** 2) row.issue = 'oversize';
    else {
      try {
        const deadline = AbortSignal.any([signal, AbortSignal.timeout(onDevice ? 240000 : 30000)]);
        row.result = row.file.sample ?
          await request('/api/example/' + category.value + '/' + row.file.sample, {signal:deadline}) :
          await predict(row.file, deadline);
      } catch (error) {
        row.issue = signal.aborted ? 'cancelled' : error.status === 413 ? 'oversize' :
          error.status === 415 ? 'unreadable' : 'failed';
      }
    }
    renderRow(row,i);
    updateTotals(i+1);
  }
  busy = false;
  controls.forEach(c => c.disabled = false);
  $('batchTitle').textContent = pretty(category.value) + ' · ' + files.length + ' files' +
    (controller.signal.aborted ? ' · Stopped' : '');
  $('cancelBatch').hidden = $('progress').hidden = true;
  $('clearBatch').hidden = $('batchPdf').hidden = false;
  Array.from($('queue').children).forEach((btn,i) => btn.disabled = !batchRows[i].result);
  const first = batchRows.findIndex(r => r.result);
  if (first >= 0) await selectRow(first);
  else $('loading').textContent = 'No images inspected';
}

async function exportPdf(rows, button, alert) {
  const original = button.textContent;
  const product = category.value;
  button.disabled = true;
  button.textContent = 'Preparing PDF…';
  alert.hidden = true;
  try {
    const payload = {category:product,rows:rows.map(({name,result,issue}) => ({name,result,issue}))};
    if (onDevice) {
      const pdf = await window.atlasBrowser.report(payload);
      download(pdf, 'defect-atlas-' + product + (rows.length>1 ? '-batch' : '') + '.pdf');
      return;
    }
    const response = await fetch('/api/report', {
      method:'POST',headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
    });
    if (!response.ok || !response.headers.get('content-type')?.includes('application/pdf'))
      throw Error('PDF creation failed. Check the inspection server and retry.');
    download(await response.blob(), 'defect-atlas-' + product + (rows.length>1 ? '-batch' : '') + '.pdf');
  } catch (error) {
    alert.textContent = error.message;
    alert.hidden = false;
  } finally {
    button.textContent = original;
    button.disabled = false;
  }
}

$('sampleBatch').onclick = () => runBatch([
  {sample:'normal', name:'Normal sample'},
  {sample:'defect', name:'Defect sample'}
]);
$('clearBatch').onclick = () => {
  if (!busy) {
    dismissBatch();
    inspect('defect');
  }
};
$('batchPdf').onclick = () => exportPdf(batchRows,$('batchPdf'),$('batchError'));
$('pdf').onclick = () => exportPdf([selectedRow],$('pdf'),$('pdfError'));
