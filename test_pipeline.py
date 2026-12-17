import csv
import io
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import execute_approved_action
from classifier import classify_screen
from config import EXPORTS_DIR
from llm import LocalLlmClient, boxes_to_csv
from ocr import OcrBox


class PipelineTests(unittest.TestCase):
    def test_loopback_enforced(self):
        with self.assertRaises(ValueError):
            LocalLlmClient(host="https://api.openai.com")
        client = LocalLlmClient(host="http://127.0.0.1:11434")
        self.assertEqual(client.host, "http://127.0.0.1:11434")

    def test_boxes_to_csv(self):
        boxes = [
            OcrBox("Quarter", 1.0, 10, 10, 80, 30),
            OcrBox("Revenue", 1.0, 200, 10, 290, 30),
            OcrBox("Q1", 1.0, 10, 60, 40, 80),
            OcrBox("$100", 1.0, 200, 60, 250, 80),
        ]
        csv_text, rows, cols = boxes_to_csv(boxes)
        self.assertEqual((rows, cols), (2, 2))
        parsed = list(csv.reader(io.StringIO(csv_text)))
        self.assertEqual(parsed, [["Quarter", "Revenue"], ["Q1", "$100"]])

    def test_classifier_routes_three_tasks(self):
        c1 = classify_screen(
            {"title": "PowerShell", "process": "WindowsTerminal.exe"},
            "ModuleNotFoundError: No module named 'pandas'",
            [],
        )
        self.assertEqual(c1.task_type, "terminal_error")

        table_boxes = [
            OcrBox("ColA", 1.0, 10, 10, 50, 30),
            OcrBox("ColB", 1.0, 150, 10, 200, 30),
            OcrBox("ColC", 1.0, 300, 10, 350, 30),
            OcrBox("1", 1.0, 10, 60, 30, 80),
            OcrBox("2", 1.0, 150, 60, 170, 80),
            OcrBox("3", 1.0, 300, 60, 320, 80),
            OcrBox("4", 1.0, 10, 110, 30, 130),
            OcrBox("5", 1.0, 150, 110, 170, 130),
            OcrBox("6", 1.0, 300, 110, 320, 130),
        ]
        c2 = classify_screen(
            {"title": "report.pdf", "process": "Acrobat.exe"},
            "ColA ColB ColC",
            table_boxes,
        )
        self.assertEqual(c2.task_type, "pdf_table")

        c3 = classify_screen(
            {"title": "Microsoft Teams", "process": "ms-teams.exe"},
            "From: Alex\nHi! Can we meet at 4pm? Type a message...",
            [],
        )
        self.assertEqual(c3.task_type, "reply_draft")

    def test_csv_export_action(self):
        with patch("actions.copy_to_clipboard") as mock_clip:
            res = execute_approved_action("pdf_table", "A,B\n1,2", suggested_name="unit_test")
        self.assertTrue(res.executed)
        mock_clip.assert_called_once()
        p = Path(res.saved_path)
        self.assertTrue(p.exists())
        p.unlink()

    def test_empty_approval_does_nothing(self):
        res = execute_approved_action("terminal_error", "   ")
        self.assertFalse(res.executed)


if __name__ == "__main__":
    unittest.main()
