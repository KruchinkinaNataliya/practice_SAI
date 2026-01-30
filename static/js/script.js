let cameraStream, autoDetectionInterval, totalCaptured = 0;
const $ = (s) => document.getElementById(s);

function toast(message, type = 'success') {
    const t = $('toast');
    t.textContent = message;
    t.className = `toast ${type} show`;
    setTimeout(() => t.classList.remove('show'), 3000);
}

async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    return r.json();
}

function bindUpload(areaId, inputId, mimePrefix, onFile) {
    const area = $(areaId), input = $(inputId);
    area.onclick = () => input.click();
    area.ondragover = (e) => (e.preventDefault(), area.classList.add('dragover'));
    area.ondragleave = () => area.classList.remove('dragover');
    area.ondrop = (e) => {
        e.preventDefault();
        area.classList.remove('dragover');
        const f = e.dataTransfer.files[0];
        if (f && f.type.startsWith(mimePrefix)) onFile(f);
    };
    input.onchange = (e) => e.target.files[0] && onFile(e.target.files[0]);
}

document.querySelectorAll('.tab-btn').forEach(b => b.onclick = () => {
    document.querySelectorAll('.tab-btn').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    $(`tab-${b.dataset.tab}`).classList.add('active');
    if (b.dataset.tab === 'history') (loadHistory(), loadStatistics());
});

async function processImage(file) {
    const spin = $('image-spinner'), preview = $('image-preview-container'), stats = $('image-stats'), list = $('detections-list');
    new FileReader().onload = (e) => ($('original-image').src = e.target.result);
    const r = new FileReader();
    r.onload = (e) => ($('original-image').src = e.target.result);
    r.readAsDataURL(file);
    spin.classList.add('active');
    preview.style.display = stats.style.display = list.style.display = 'none';
    try {
        const fd = new FormData();
        fd.append('file', file);
        const data = await fetchJson('/api/detect/image', { method: 'POST', body: fd });
        if (!data.success) return toast(data.error || 'Ошибка обработки', 'error');
        $('result-image').src = data.result_image;
        $('horses-count').textContent = data.horses_count;
        $('processing-time').textContent = data.processing_time;
        $('confidence-avg').textContent = data.detections.length
            ? ((data.detections.reduce((s, d) => s + d.confidence, 0) / data.detections.length) * 100).toFixed(0) + '%'
            : '—';
        if (data.detections.length) {
            list.innerHTML = data.detections.map((d, i) =>
                `<div class="detection-item"><span class="detection-number">Лошадь #${i + 1}</span><span class="detection-confidence">Уверенность: ${(d.confidence * 100).toFixed(1)}%</span></div>`
            ).join('');
            list.style.display = 'block';
        }
        preview.style.display = stats.style.display = 'grid';
        toast(`Обнаружено ${data.horses_count} лошадей!`);
    } catch {
        toast('Ошибка соединения с сервером', 'error');
    } finally {
        spin.classList.remove('active');
    }
}

async function processVideo(file) {
    const spin = $('video-spinner'), res = $('video-results');
    spin.classList.add('active');
    res.style.display = 'none';
    toast('Обработка видео... Это может занять некоторое время');
    try {
        const fd = new FormData();
        fd.append('file', file);
        const data = await fetchJson('/api/detect/video', { method: 'POST', body: fd });
        if (!data.success) return toast(data.error || 'Ошибка обработки видео', 'error');
        if (data.result_image) $('video-result-image').src = data.result_image;
        $('video-max-horses').textContent = data.detection_stats.max_horses;
        $('video-avg-horses').textContent = data.detection_stats.avg_horses;
        $('video-total-time').textContent = data.processing_time;
        $('video-info').innerHTML = `Обработано ${data.video_stats.processed_frames} из ${data.video_stats.total_frames} кадров<br>Длительность видео: ${data.video_stats.duration} сек | FPS: ${data.video_stats.fps}`;
        res.style.display = 'block';
        toast(`Видео обработано! Максимум ${data.detection_stats.max_horses} лошадей`);
    } catch {
        toast('Ошибка соединения с сервером', 'error');
    } finally {
        spin.classList.remove('active');
    }
}

const video = $('camera-video'), canvas = $('camera-canvas'), ctx = canvas.getContext('2d');
const btnStart = $('start-camera'), btnStop = $('stop-camera'), btnCap = $('capture-frame'), btnAuto = $('toggle-detection');

async function startCamera() {
    try {
        cameraStream = await navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 } });
        video.srcObject = cameraStream;
        btnStart.disabled = true;
        btnStop.disabled = btnCap.disabled = btnAuto.disabled = false;
        toast('Камера включена');
    } catch {
        toast('Не удалось получить доступ к камере', 'error');
    }
}

function stopCamera() {
    cameraStream?.getTracks().forEach(t => t.stop());
    cameraStream = null;
    video.srcObject = null;
    if (autoDetectionInterval) clearInterval(autoDetectionInterval);
    autoDetectionInterval = null;
    btnStart.disabled = false;
    btnStop.disabled = btnCap.disabled = btnAuto.disabled = true;
    btnAuto.textContent = 'Авто-детектирование';
    toast('Камера остановлена');
}

async function captureFrame(saveToDb = true) {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    ctx.drawImage(video, 0, 0);
    try {
        const t0 = performance.now();
        const data = await fetchJson('/api/detect/camera-frame', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ image: canvas.toDataURL('image/jpeg', 0.9), save_to_db: saveToDb }),
        });
        if (!data.success) return null;
        $('camera-horses').textContent = data.horses_count;
        $('camera-fps').textContent = (1000 / (performance.now() - t0)).toFixed(1);
        if (saveToDb) {
            $('camera-total').textContent = (++totalCaptured);
            $('camera-result-image').src = data.result_image;
            $('camera-result-box').style.display = 'block';
        }
        return data;
    } catch {
        return null;
    }
}

function toggleAutoDetection() {
    if (autoDetectionInterval) {
        clearInterval(autoDetectionInterval);
        autoDetectionInterval = null;
        btnAuto.textContent = 'Авто-детектирование';
        toast('Авто-детектирование выключено');
    } else {
        autoDetectionInterval = setInterval(() => captureFrame(false), 500);
        btnAuto.textContent = 'Остановить авто';
        toast('Авто-детектирование включено (2 FPS)');
    }
}

async function loadHistory() {
    try {
        const { records } = await fetchJson('/api/history');
        const tbody = $('history-table-body');
        if (!records.length) return (tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: #999;">История пуста</td></tr>');
        tbody.innerHTML = records.map(r => `<tr><td>${r.id}</td><td>${r.timestamp}</td><td><span class="badge badge-${r.source_type}">${r.source_type}</span></td><td>${r.filename || '—'}</td><td><strong style="color: #2196f3;">${r.horses_count}</strong></td><td>${r.processing_time}</td></tr>`).join('');
    } catch {}
}

async function loadStatistics() {
    try {
        const d = await fetchJson('/api/statistics');
        $('total-requests').textContent = d.total_requests;
        $('total-horses').textContent = d.total_horses_detected;
        $('avg-horses').textContent = d.avg_horses_per_request;
        $('avg-time').textContent = d.avg_processing_time + 's';
    } catch {}
}

async function clearHistory() {
    if (!confirm('Вы уверены, что хотите очистить всю историю?')) return;
    try {
        await fetch('/api/history/clear', { method: 'POST' });
        toast('История очищена');
        loadHistory(); loadStatistics();
    } catch {
        toast('Ошибка при очистке истории', 'error');
    }
}

function downloadReport(type) {
    window.location.href = `/api/reports/${type}`;
    toast(`Скачивание ${type.toUpperCase()} отчёта...`);
}

btnStart.onclick = startCamera;
btnStop.onclick = stopCamera;
btnCap.onclick = () => captureFrame(true);
btnAuto.onclick = toggleAutoDetection;

bindUpload('image-upload-area', 'image-input', 'image/', processImage);
bindUpload('video-upload-area', 'video-input', 'video/', processVideo);
document.addEventListener('DOMContentLoaded', () => (loadHistory(), loadStatistics()));
