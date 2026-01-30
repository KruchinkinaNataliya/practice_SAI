from datetime import datetime
import json

from sqlalchemy import Column, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

Base = declarative_base()


class DetectionRecord(Base):
    __tablename__ = 'detection_records'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.now)
    source_type = Column(String(50))  # image/video/camera
    filename = Column(String(255))
    horses_count = Column(Integer, default=0)
    processing_time = Column(Float)
    detections_json = Column(Text)
    image_path = Column(String(500))
    
    def to_dict(self):
        return {
            'id': self.id,
            'timestamp': self.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            'source_type': self.source_type,
            'filename': self.filename,
            'horses_count': self.horses_count,
            'processing_time': round(self.processing_time, 3),
            'detections': json.loads(self.detections_json) if self.detections_json else [],
            'image_path': self.image_path
        }


class Database:
    def __init__(self, db_path='sqlite:///horse_detection.db'):
        self.engine = create_engine(db_path)
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
    
    def add_record(self, source_type, filename, horses_count, processing_time, detections, image_path=None):
        record = DetectionRecord(
            source_type=source_type,
            filename=filename,
            horses_count=horses_count,
            processing_time=processing_time,
            detections_json=json.dumps(detections),
            image_path=image_path
        )
        self.session.add(record)
        self.session.commit()
        return record.id
    
    def get_all_records(self):
        records = self.session.query(DetectionRecord).order_by(DetectionRecord.timestamp.desc()).all()
        return [r.to_dict() for r in records]
    
    def get_statistics(self):
        records = self.session.query(DetectionRecord).all()
        if not records:
            return dict(total_requests=0, total_horses_detected=0, avg_horses_per_request=0, avg_processing_time=0, by_source_type={})

        total_horses = sum(r.horses_count for r in records)
        total_time = sum(r.processing_time for r in records)
        by_source = {}
        for r in records:
            d = by_source.setdefault(r.source_type, {'count': 0, 'horses': 0})
            d['count'] += 1
            d['horses'] += r.horses_count

        return {
            'total_requests': len(records),
            'total_horses_detected': total_horses,
            'avg_horses_per_request': round(total_horses / len(records), 2),
            'avg_processing_time': round(total_time / len(records), 3),
            'by_source_type': by_source
        }
    
    def clear_history(self):
        self.session.query(DetectionRecord).delete()
        self.session.commit()
    
    def delete_record(self, record_id):
        self.session.query(DetectionRecord).filter_by(id=record_id).delete()
        self.session.commit()
