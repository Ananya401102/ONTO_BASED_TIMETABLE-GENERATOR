import csv
import io
import os
import shutil
import subprocess
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Dict, List


class ImageParseError(ValueError):
    pass


@dataclass
class OCRWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    block_num: int
    par_num: int
    line_num: int
    conf: float


class ImageTableParser:
    REQUIRED_COLUMNS = [
        'department',
        'semester',
        'section',
        'teacher',
        'subject',
        'room',
        'day',
        'start_time',
        'end_time',
    ]
    IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff'}

    @classmethod
    def is_supported_image(cls, filename: str) -> bool:
        return os.path.splitext(filename.lower())[1] in cls.IMAGE_EXTENSIONS

    @classmethod
    def image_to_csv_text(cls, image_path: str) -> str:
        words = cls._run_tesseract_tsv(image_path)
        if not words:
            raise ImageParseError('Could not read any table text from the image')

        lines = cls._group_lines(words)
        header_words = cls._find_header_line(lines)
        boundaries = cls._build_column_boundaries(header_words)
        rows = cls._extract_rows(lines, header_words, boundaries)
        if not rows:
            raise ImageParseError('No table rows found below the header in the image')

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=cls.REQUIRED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue()

    @classmethod
    def _run_tesseract_tsv(cls, image_path: str) -> List[OCRWord]:
        tesseract_path = shutil.which('tesseract')
        if not tesseract_path:
            raise ImageParseError('Tesseract OCR is not installed on the server')

        result = subprocess.run(
            [tesseract_path, image_path, 'stdout', '--psm', '6', 'tsv'],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise ImageParseError(result.stderr.strip() or 'Tesseract OCR failed')

        reader = csv.DictReader(io.StringIO(result.stdout), delimiter='\t')
        words: List[OCRWord] = []
        for row in reader:
            text = (row.get('text') or '').strip()
            if not text:
                continue
            try:
                conf = float(row.get('conf') or -1)
            except ValueError:
                conf = -1
            if conf < 0:
                continue
            words.append(OCRWord(
                text=text,
                left=int(row['left']),
                top=int(row['top']),
                width=int(row['width']),
                height=int(row['height']),
                block_num=int(row['block_num']),
                par_num=int(row['par_num']),
                line_num=int(row['line_num']),
                conf=conf,
            ))
        return words

    @classmethod
    def _group_lines(cls, words: List[OCRWord]) -> List[List[OCRWord]]:
        grouped: Dict[tuple, List[OCRWord]] = {}
        for word in words:
            key = (word.block_num, word.par_num, word.line_num)
            grouped.setdefault(key, []).append(word)

        lines = []
        for key in sorted(grouped, key=lambda item: (item[0], item[1], item[2])):
            line_words = sorted(grouped[key], key=lambda item: item.left)
            lines.append(line_words)
        return lines

    @classmethod
    def _find_header_line(cls, lines: List[List[OCRWord]]) -> List[OCRWord]:
        best_line = None
        best_score = -1
        for line_words in lines:
            normalized_tokens = [cls._normalize_token(word.text) for word in line_words]
            line_text = ' '.join(normalized_tokens)
            score = sum(
                1 for column in cls.REQUIRED_COLUMNS
                if cls._token_matches(column, line_text) or any(cls._token_matches(column, token) for token in normalized_tokens)
            )
            if score > best_score:
                best_score = score
                best_line = line_words

        if best_score < len(cls.REQUIRED_COLUMNS) - 2:
            raise ImageParseError(
                'Could not detect the required header row in the image. '
                'Use a clear table with the expected columns.'
            )
        return best_line

    @classmethod
    def _build_column_boundaries(cls, header_words: List[OCRWord]) -> Dict[str, Dict[str, int]]:
        normalized_words = [{'word': word, 'token': cls._normalize_token(word.text)} for word in header_words]
        boundaries = {}
        for index, column in enumerate(cls.REQUIRED_COLUMNS):
            match = cls._find_best_header_match(column, normalized_words)
            if not match:
                raise ImageParseError(f'Could not detect header column: {column}')
            boundaries[column] = {
                'left': match.left,
                'right': match.left + match.width,
                'center': match.left + (match.width // 2),
            }

        ordered = sorted(boundaries.items(), key=lambda item: item[1]['center'])
        for idx, (column, metrics) in enumerate(ordered):
            prev_center = ordered[idx - 1][1]['center'] if idx > 0 else None
            next_center = ordered[idx + 1][1]['center'] if idx < len(ordered) - 1 else None
            metrics['min_x'] = 0 if prev_center is None else (prev_center + metrics['center']) // 2
            metrics['max_x'] = 10**9 if next_center is None else (metrics['center'] + next_center) // 2
        return dict(ordered)

    @classmethod
    def _find_best_header_match(cls, column: str, normalized_words: List[Dict]) -> OCRWord | None:
        best_word = None
        best_score = 0.0
        for item in normalized_words:
            score = SequenceMatcher(None, column.replace('_', ''), item['token'].replace('_', '')).ratio()
            if score > best_score:
                best_score = score
                best_word = item['word']
        return best_word if best_score >= 0.58 else None

    @classmethod
    def _extract_rows(
        cls,
        lines: List[List[OCRWord]],
        header_words: List[OCRWord],
        boundaries: Dict[str, Dict[str, int]],
    ) -> List[Dict[str, str]]:
        rows = []
        header_identity = id(header_words)
        started = False
        for line_words in lines:
            if id(line_words) == header_identity:
                started = True
                continue
            if not started:
                continue

            row = {}
            for column, metrics in boundaries.items():
                tokens = [
                    word.text for word in line_words
                    if metrics['min_x'] <= (word.left + word.width // 2) < metrics['max_x']
                ]
                row[column] = ' '.join(tokens).strip()

            if any(row.values()):
                rows.append(row)
        return rows

    @staticmethod
    def _normalize_token(value: str) -> str:
        cleaned = ''.join(ch.lower() if ch.isalnum() else '_' for ch in value.strip())
        while '__' in cleaned:
            cleaned = cleaned.replace('__', '_')
        return cleaned.strip('_')

    @classmethod
    def _token_matches(cls, column: str, token: str) -> bool:
        normalized_column = column.replace('_', '')
        normalized_token = token.replace('_', '')
        return normalized_column in normalized_token or normalized_token in normalized_column
