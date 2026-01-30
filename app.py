from datetime import datetime
import base64
import os

import cv2
import numpy as np
from flask import Flask, jsonify, render_template, request, send_file
from flask_cors import CORS

from database import Database
from detector import HorseDetector
from reports import ReportGenerator

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER, RESULTS_FOLDER = 'uploads', 'results'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)

detector = HorseDetector(model_size='n', confidence_threshold=0.4)
db = Database()
report_generator = ReportGenerator()


def _b64(image):
    return base64.b64encode(cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1]).decode()


def _img(b64):
    if ',' in b64:
        b64 = b64.split(',', 1)[1]
    return cv2.imdecode(np.frombuffer(base64.b64decode(b64), np.uint8), cv2.IMREAD_COLOR)


def _save_result(prefix, annotated):
    name = f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    path = os.path.join(RESULTS_FOLDER, name)
    cv2.imwrite(path, annotated)
    return path


def _json_ok(**data):
    data['success'] = True
    return jsonify(data)

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/model-info')
def get_model_info():
    return jsonify(detector.get_model_info())


@app.route('/api/detect/image', methods=['POST'])
def detect_image():
    try:
        image, filename = None, "uploaded_image.jpg"
        if 'file' in request.files:
            f = request.files['file']
            filename = f.filename
            image = cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_COLOR)
        elif request.json and 'image' in request.json:
            image = _img(request.json['image'])
            filename = request.json.get('filename', 'camera_capture.jpg')
        if image is None:
            return jsonify({'error': 'Изображение не предоставлено'}), 400

        r = detector.detect_horses(image)
        result_path = _save_result('result', r['annotated_image'])
        record_id = db.add_record('image', filename, r['count'], r['processing_time'], r['detections'], result_path)
        return _json_ok(
            record_id=record_id,
            horses_count=r['count'],
            processing_time=round(r['processing_time'], 3),
            detections=r['detections'],
            result_image=f"data:image/jpeg;base64,{_b64(r['annotated_image'])}",
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/detect/video', methods=['POST'])
def detect_video():
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'Видео не предоставлено'}), 400

        f = request.files['file']
        filename = f.filename
        temp_path = os.path.join(UPLOAD_FOLDER, f"temp_{filename}")
        f.save(temp_path)
        cap = cv2.VideoCapture(temp_path)
        if not cap.isOpened():
            os.remove(temp_path)
            return jsonify({'error': 'Не удалось открыть видео'}), 400

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frame_skip = max(1, int((fps or 1) / 2))
        dets, max_h, total_t, processed, last = [], 0, 0.0, 0, None

        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % frame_skip == 0:
                r = detector.detect_horses(frame)
                dets.append({'frame': idx, 'time': round(idx / fps, 2) if fps else 0, 'count': r['count']})
                max_h = max(max_h, r['count'])
                total_t += r['processing_time']
                processed += 1
                last = r['annotated_image']
            idx += 1

        cap.release()
        os.remove(temp_path)

        result_path = _save_result('video_result', last) if last is not None else None
        avg_h = (sum(d['count'] for d in dets) / len(dets)) if dets else 0
        record_id = db.add_record('video', filename, max_h, total_t, dets, result_path)
        return _json_ok(
            record_id=record_id,
            video_stats={
                'total_frames': total_frames,
                'processed_frames': processed,
                'fps': round(fps, 2),
                'duration': round(total_frames / fps, 2) if fps else 0,
            },
            detection_stats={'max_horses': max_h, 'avg_horses': round(avg_h, 2), 'frame_detections': dets},
            processing_time=round(total_t, 3),
            result_image=(f"data:image/jpeg;base64,{_b64(last)}" if last is not None else None),
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/detect/camera-frame', methods=['POST'])
def detect_camera_frame():
    try:
        data = request.json or {}
        if 'image' not in data:
            return jsonify({'error': 'Кадр не предоставлен'}), 400
        image = _img(data['image'])
        if image is None:
            return jsonify({'error': 'Ошибка декодирования изображения'}), 400
        r = detector.detect_horses(image)
        record_id = None
        if data.get('save_to_db'):
            record_id = db.add_record('camera', 'camera_stream', r['count'], r['processing_time'], r['detections'])
        return _json_ok(
            record_id=record_id,
            horses_count=r['count'],
            processing_time=round(r['processing_time'], 3),
            detections=r['detections'],
            result_image=f"data:image/jpeg;base64,{_b64(r['annotated_image'])}",
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ==================== ИСТОРИЯ И СТАТИСТИКА ====================

@app.route('/api/history')
def get_history():
    return jsonify({'records': db.get_all_records()})


@app.route('/api/statistics')
def get_statistics():
    return jsonify(db.get_statistics())


@app.route('/api/history/clear', methods=['POST'])
def clear_history():
    db.clear_history()
    return jsonify({'success': True, 'message': 'История очищена'})


@app.route('/api/history/<int:record_id>', methods=['DELETE'])
def delete_record(record_id):
    db.delete_record(record_id)
    return jsonify({'success': True})


# ==================== ОТЧЁТЫ ====================

@app.route('/api/reports/pdf')
def generate_pdf():
    return send_file(report_generator.generate_pdf_report(db.get_all_records(), db.get_statistics()), as_attachment=True)


@app.route('/api/reports/excel')
def generate_excel():
    return send_file(report_generator.generate_excel_report(db.get_all_records(), db.get_statistics()), as_attachment=True)


@app.route('/api/reports/json')
def export_json():
    records, stats = db.get_all_records(), db.get_statistics()
    export_data = {'generated_at': datetime.now().isoformat(), 'statistics': stats, 'records': records}
    filepath = os.path.join('reports', f"export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    import json  # локально, чтобы не держать импорт сверху
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2)
    return send_file(filepath, as_attachment=True)


# ==================== ЗАПУСК ====================

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000, threaded=True)
