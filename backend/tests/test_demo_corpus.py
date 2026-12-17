import itertools
import json
import re
import unittest
from pathlib import Path

from benchmarks.runner import validate
from services.retrieval import build_index, rank
from storage.indexes import MODES


ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = {
    "": "Что важно знать?",
    "Характеристики объекта": "Какие характеристики у объекта?",
    "Оплата и ипотека": "Какие условия ипотеки?",
    "Документы и договор": "Какие документы нужны?",
    "Работа с возражениями": "Что ответить, если клиент говорит дорого?",
    "Внутренние процедуры": "Что записать в CRM?",
    "Обучение менеджеров": "Как обучить менеджера?",
}


@unittest.skipUnless((ROOT / "Web/index.html").exists(), "Requires the full repository")
class DemoCorpusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.indexes = {
            mode: build_index(json.loads((ROOT / "data/corpus" / f"{mode}.json").read_bytes()))
            for mode in MODES
        }

    def test_context_in_top_five(self):
        html = (ROOT / "Web/index.html").read_text(encoding="utf-8")
        fields = re.findall(r'<select [^>]*aria-label="([^"]+)"[^>]*>(.*?)</select>', html, re.S)
        self.assertEqual([name for name, _ in fields], ["Тип объекта", "Этап сделки", "Тема вопроса"])
        options = [[""] + re.findall(r"<option>(.*?)</option>", body) for _, body in fields]
        self.assertEqual(list(map(len, options)), [5, 6, 7])

        for values in itertools.product(*options):
            context = [f"{name}: {value}" for (name, _), value in zip(fields, values) if value]
            if not context:
                continue

            question = QUESTIONS[values[-1]] + "\n\nКонтекст: " + " · ".join(context)
            for mode, index in self.indexes.items():
                with self.subTest(mode=mode, question=question):
                    hits = rank(index, question)[:5]
                    titles = [index["docs"][key]["title"] for key in hits]
                    for field in context:
                        self.assertTrue(any(field + "." in title for title in titles), field)

    def test_original_relevance_labels(self):
        cases = json.loads((ROOT / "evaluation/cases.json").read_bytes())
        validate(cases, self.indexes)

        for case in cases:
            hits = rank(self.indexes[case["mode"]], case["question"])[:5]
            if case["relevant"]:
                self.assertIn(hits[0], case["relevant"])
                self.assertTrue(set(case["relevant"]).issubset(hits), case["id"])
