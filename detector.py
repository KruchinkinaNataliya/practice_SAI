import cv2
import numpy as np
from ultralytics import YOLO
import time


class HorseDetector:
    HORSE_CLASS_ID = 17
    HORSE_CLASS_NAME = 'horse'
    
    def __init__(self, model_size='n', confidence_threshold=0.4): 
        self.model_name = f'yolov8{model_size}.pt'
        self.confidence_threshold = confidence_threshold
        self.model = YOLO(self.model_name)
    
    def detect_horses(self, image):
        start_time = time.time()
        if isinstance(image, str):
            image = cv2.imread(image)
        res = self.model(image, conf=self.confidence_threshold, verbose=False)
        dets, out = [], image.copy()
        color, font, fs, th = (0, 200, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2

        for r in res:
            for b in r.boxes:
                if int(b.cls[0]) != self.HORSE_CLASS_ID:
                    continue
                conf = float(b.conf[0])
                x1, y1, x2, y2 = map(int, b.xyxy[0])
                dets.append({
                    'class': self.HORSE_CLASS_NAME,
                    'confidence': round(conf, 3),
                    'bbox': {'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'width': x2 - x1, 'height': y2 - y1},
                })
                cv2.rectangle(out, (x1, y1), (x2, y2), color, 3)
                label = f"Horse #{len(dets)} ({conf:.0%})"
                (tw, tht), _ = cv2.getTextSize(label, font, fs, th)
                cv2.rectangle(out, (x1, y1 - tht - 10), (x1 + tw + 10, y1), color, -1)
                cv2.putText(out, label, (x1 + 5, y1 - 5), font, fs, (255, 255, 255), th)

        proc = time.time() - start_time
        out = self._add_info_panel(out, len(dets), proc)
        return {'detections': dets, 'count': len(dets), 'processing_time': proc, 'annotated_image': out}
    
    def _add_info_panel(self, image, count, proc_time):
        h, w = image.shape[:2]
        panel = np.full((50, w, 3), (40, 40, 40), dtype=np.uint8)
        cv2.putText(panel, f"Обнаружено лошадей: {count} | Время обработки: {proc_time:.3f} сек", (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        return np.vstack([panel, image])
    
    def process_video_frame(self, frame):
        return self.detect_horses(frame)
    
    def get_model_info(self):
        return {
            'name': 'YOLOv8',
            'variant': self.model_name,
            'architecture': 'CSPDarknet + PANet + Decoupled Head',
            'pretrained_dataset': 'COCO',
            'target_class': 'horse (class_id=17)',
            'confidence_threshold': self.confidence_threshold,
            'framework': 'Ultralytics / PyTorch'
        }
