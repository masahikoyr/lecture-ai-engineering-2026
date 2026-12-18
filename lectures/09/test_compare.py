"""通信を行わず、テスト用の記録で集計と再開を確認する。"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, AsyncMock, Mock
import asyncio
from contextlib import redirect_stdout
import io

import compare as c


def sample(q, k):
    return dict(question=q, answer="テスト用", elapsed_s=0.2,
                versions=dict(model=c.MODEL, system_prompt_sha256="abc"),
                usage=dict(input_tokens=100, output_tokens=5), citations=[],
                answer_basis={"declared": False},
                tool_calls=[dict(name="keyword_search", results=[
                    dict(title="テスト", visible=True, excerpt="公開しない") for _ in range(k)])])


class Comparison(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.qs = c.questions()
        self.path = self.work / "top5.jsonl"

    def write(self, n=20):
        self.path.write_text("".join(json.dumps(sample(q, 5)) + "\n"
                                    for q in list(self.qs.values())[:n]))
        return c.read_rows(self.path, 5, self.qs)

    def test_resume(self):
        self.write(17)

        def build(k, path):
            return Mock(k=k, path=path)

        async def send(app, question):
            with app.path.open("a") as f:
                f.write(json.dumps(sample(question, app.k)) + "\n")

        out = self.work / "review.json"
        with patch.object(c, "WORK", self.work), patch.object(c, "REVIEW", out), \
             patch.object(c, "build_app", side_effect=build), \
             patch.object(c, "ask", side_effect=send) as sender, \
             patch.object(asyncio, "sleep", new_callable=AsyncMock), redirect_stdout(io.StringIO()):
            old = list(c.sys.path)
            self.addCleanup(setattr, c.sys, "path", old)
            asyncio.run(c.run())
            self.assertEqual(sender.await_count, 23)
            asyncio.run(c.run())
            self.assertEqual(sender.await_count, 23)
        data = json.loads(out.read_text())
        self.assertEqual(data["totals"]["3"], dict(seconds=4.0, blocks=60, input_tokens=2000, output_tokens=100))
        self.assertEqual(data["totals"]["5"]["blocks"], 100)
        self.assertNotIn("公開しない", out.read_text())

    def test_mixed_prompt(self):
        rows = self.write()
        rows[-1]["prompt"] = "xyz"
        with self.assertRaises(ValueError):
            c.report({5: rows, 3: rows})

    def test_limit(self):
        self.write(1)
        with self.assertRaises(ValueError):
            c.read_rows(self.path, 3, self.qs)

    def test_partial(self):
        rows = self.write(19)
        with self.assertRaises(ValueError):
            c.report({5: rows, 3: rows})

    def test_duplicate(self):
        self.write(1)
        self.path.write_text(self.path.read_text() * 2)
        with self.assertRaises(ValueError):
            c.read_rows(self.path, 5, self.qs)


if __name__ == "__main__":
    unittest.main()
