'use strict';

const video = $('camera');
const toggleCamera = $('toggleCamera');
let session = null;

function cameraUI(active) {
  busy = active;
  category.disabled = active;
  $('still').hidden = active;
  $('capture').hidden = !active;
  toggleCamera.classList.toggle('active', active);
  toggleCamera.querySelector('span').textContent = active ? 'Cancel' : 'Start camera';
  $('cameraState').classList.remove('on');
  $('cameraState').textContent = 'Starting camera…';
  $('guidance').textContent = 'Allow camera access in your browser. Audio stays off.';
  $('count').textContent = '';
  $('cameraDecision').textContent = '';
  $('cameraError').hidden = true;
}

function stopCamera(reason) {
  if (!session) return;
  session.abort();
  session = null;
  video.srcObject?.getTracks().forEach(track => track.stop());
  video.srcObject = null;
  cameraUI(false);
  if (!current) $('loading').textContent = 'Waiting for an image';
  if (reason) {
    $('cameraError').textContent = reason;
    $('cameraError').hidden = false;
  }
}

function frameFile() {
  const {videoWidth: w, videoHeight: h} = video;
  const side = Math.min(w,h);
  if (!side || video.readyState < 2) throw Error('Camera image unavailable. Try starting the camera again.');
  // Match the centered, square preview and keep local requests small.
  const frame = document.createElement('canvas');
  frame.width = frame.height = Math.min(side, 720);
  frame.getContext('2d').drawImage(video,(w-side)/2,(h-side)/2,side,side,0,0,frame.width,frame.height);
  return new Promise((resolve, reject) => frame.toBlob(blob => {
    if (blob) resolve(new File([blob], 'frame.jpg', {type:blob.type}));
    else reject(Error('Could not capture this frame. Try again.'));
  }, 'image/jpeg', .94));
}

async function scan(signal, count = 0) {
  if (signal.aborted) return;
  const started = performance.now();
  const timeout = setTimeout(() => stopCamera('Inspection timed out. Please try again.'), onDevice ? 240000 : 15000);
  signal.onabort = () => clearTimeout(timeout);
  try {
    const file = await frameFile();
    if (signal.aborted) return;
    const data = await predict(file, signal);
    await display(data, 'camera', file, signal);
    if (signal.aborted) return;
    count++;
    $('count').textContent = count + (count === 1 ? ' frame' : ' frames') + ' checked';
    // Only one request in flight. Limit CPU use to at most two checks per second.
    const timer = setTimeout(() => scan(signal, count), Math.max(0, 500 - (performance.now() - started)));
    signal.onabort = () => clearTimeout(timer);
  } catch (error) {
    if (!signal.aborted) stopCamera('Camera stopped. ' + (error instanceof TypeError ?
      'Check the inspection server and try again.' : error.message));
  } finally {
    clearTimeout(timeout);
  }
}

async function startCamera() {
  if (busy) return;
  session = new AbortController();
  const {signal} = session;
  cameraUI(true);
  try {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw Error('Camera access is unavailable here. Open this page in Chrome or Edge.');
    }
    const stream = await navigator.mediaDevices.getUserMedia({
      audio:false, video:{facingMode:{ideal:'environment'}, width:{ideal:1280}, height:{ideal:720}}
    });
    // The permission prompt may outlive a cancellation or a tab change.
    if (signal.aborted) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    video.srcObject = stream;
    stream.getVideoTracks()[0].addEventListener('ended', () => stopCamera('Camera disconnected. Reconnect and try again.'), {signal});
    await video.play();
    if (signal.aborted) return;
    dismissBatch();
    clearResult();
    $('cameraState').textContent = hosted ? 'Scanning online' : 'Scanning locally';
    $('cameraState').classList.add('on');
    $('guidance').textContent = category.value === 'bottle' ?
      'Point at the bottle rim from above. Keep it centered and steady.' :
      'Center the product and match the sample angle and lighting.';
    toggleCamera.querySelector('span').textContent = 'Stop camera';
    scan(signal);
  } catch (error) {
    if (signal.aborted) return;
    const messages = {
      NotAllowedError:'Camera access was blocked. Allow it in your browser settings or upload a photo.',
      NotFoundError:'No camera found. Connect one or upload a photo.',
      NotReadableError:'Camera unavailable. Close other apps using it and try again.'
    };
    stopCamera(messages[error.name] || error.message);
  }
}

toggleCamera.onclick = () => {
  if (session) stopCamera();
  else if (!hosted || confirm('Send camera frames to this demo server up to twice per second? Keep private information out of view.')) startCamera();
};
start();
window.addEventListener('pagehide', () => stopCamera());
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopCamera('Camera stopped when you left the tab. Start it again when ready.');
});
