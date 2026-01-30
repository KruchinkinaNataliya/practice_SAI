# Генерация отчётов PDF/Excel 

from datetime import datetime
import os

import openpyxl
from openpyxl.styles import Font

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


class ReportGenerator:
    def __init__(self, output_dir: str = 'reports'):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        self._pdf_font = self._init_pdf_font()

    def _init_pdf_font(self) -> str:
        fonts_dir = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
        for name in ('arial.ttf', 'calibri.ttf', 'times.ttf'):
            path = os.path.join(fonts_dir, name)
            if os.path.exists(path):
                try:
                    pdfmetrics.registerFont(TTFont('AppCyrillic', path))
                    return 'AppCyrillic'
                except Exception:
                    break
        return 'Helvetica'

    def _pdf_styles(self):
        base = getSampleStyleSheet()
        fn = self._pdf_font
        return {
            'title': ParagraphStyle('t', parent=base['Heading1'], fontName=fn, fontSize=18, alignment=1, spaceAfter=10),
            'h': ParagraphStyle('h', parent=base['Heading2'], fontName=fn, fontSize=13, spaceBefore=10, spaceAfter=6),
            'n': ParagraphStyle('n', parent=base['Normal'], fontName=fn, fontSize=10, spaceAfter=4),
        }

    def _pdf_table(self, data, col_widths=None):
        t = Table(data, colWidths=col_widths)
        t.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), self._pdf_font),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        return t

    def generate_pdf_report(self, records, statistics, filename=None) -> str:
        if filename is None:
            filename = f"horse_detection_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        filepath = os.path.join(self.output_dir, filename)

        st = self._pdf_styles()
        doc = SimpleDocTemplate(filepath, pagesize=A4)
        elements = [
            Paragraph("ОТЧЁТ ПО ДЕТЕКТИРОВАНИЮ ЛОШАДЕЙ", st['title']),
            Paragraph("Система учёта лошадей на ипподроме", st['n']),
            Paragraph(f"Дата создания: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}", st['n']),
            Spacer(1, 10),
        ]

        elements.append(Paragraph("ОБЩАЯ СТАТИСТИКА", st['h']))
        elements.append(self._pdf_table([
            ["Параметр", "Значение"],
            ["Всего запросов", statistics.get('total_requests', 0)],
            ["Обнаружено лошадей", statistics.get('total_horses_detected', 0)],
            ["Среднее на запрос", statistics.get('avg_horses_per_request', 0)],
            ["Среднее время (сек)", statistics.get('avg_processing_time', 0)],
        ]))

        by_source = statistics.get('by_source_type') or {}
        if by_source:
            elements += [Spacer(1, 10), Paragraph("ПО ТИПУ ИСТОЧНИКА", st['h'])]
            src_names = {'image': 'Изображения', 'video': 'Видео', 'camera': 'Камера'}
            rows = [["Источник", "Запросов", "Лошадей"]]
            for src, data in by_source.items():
                rows.append([src_names.get(src, src), data.get('count', 0), data.get('horses', 0)])
            elements.append(self._pdf_table(rows))

        if records:
            elements += [Spacer(1, 10), Paragraph("ИСТОРИЯ ЗАПРОСОВ (последние 20)", st['h'])]
            rows = [["#", "Дата/Время", "Источник", "Лошадей", "Время (сек)"]]
            for i, r in enumerate(records[:20], 1):
                rows.append([i, r.get('timestamp', ''), r.get('source_type', ''), r.get('horses_count', 0), r.get('processing_time', 0)])
            elements.append(self._pdf_table(rows))

        elements += [
            Spacer(1, 12),
            Paragraph("ИНФОРМАЦИЯ О СИСТЕМЕ", st['h']),
            Paragraph("Модель: YOLOv8 (Ultralytics)", st['n']),
            Paragraph("Архитектура: CSPDarknet + PANet + Decoupled Head", st['n']),
            Paragraph("Обучающий набор: COCO Dataset", st['n']),
            Paragraph("Целевой класс: horse (id=17)", st['n']),
        ]

        doc.build(elements)
        return filepath

    def _append_row(self, ws, values, bold=False):
        ws.append(list(values))
        if bold:
            for c in ws[ws.max_row]:
                c.font = Font(bold=True)

    def generate_excel_report(self, records, statistics, filename=None) -> str:
        if filename is None:
            filename = f"horse_detection_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        filepath = os.path.join(self.output_dir, filename)

        wb = openpyxl.Workbook()

        ws = wb.active
        ws.title = "Статистика"
        self._append_row(ws, ["Отчёт по детектированию лошадей"], bold=True)
        self._append_row(ws, [f"Дата создания: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"])
        self._append_row(ws, [])
        self._append_row(ws, ["Параметр", "Значение"], bold=True)
        self._append_row(ws, ["Всего запросов", statistics.get('total_requests', 0)])
        self._append_row(ws, ["Обнаружено лошадей", statistics.get('total_horses_detected', 0)])
        self._append_row(ws, ["Среднее на запрос", statistics.get('avg_horses_per_request', 0)])
        self._append_row(ws, ["Среднее время (сек)", round(statistics.get('avg_processing_time', 0), 3)])

        ws = wb.create_sheet("История")
        self._append_row(ws, ["ID", "Дата/Время", "Источник", "Файл", "Лошадей", "Время (сек)"], bold=True)
        for r in records:
            self._append_row(ws, [
                r.get('id'),
                r.get('timestamp'),
                r.get('source_type'),
                r.get('filename'),
                r.get('horses_count', 0),
                r.get('processing_time', 0),
            ])

        ws = wb.create_sheet("Детекции")
        self._append_row(ws, ["ID записи", "# детекции", "Уверенность", "X1", "Y1", "X2", "Y2"], bold=True)
        for r in records:
            for i, det in enumerate(r.get('detections', []) or [], 1):
                bbox = det.get('bbox') or {}
                self._append_row(ws, [
                    r.get('id'),
                    i,
                    det.get('confidence', 0),
                    bbox.get('x1', 0),
                    bbox.get('y1', 0),
                    bbox.get('x2', 0),
                    bbox.get('y2', 0),
                ])

        wb.save(filepath)
        return filepath
