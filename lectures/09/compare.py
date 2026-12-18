"""第9回。open-quri の検索上限だけを変えて、同じ質問を独立に送る。"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from functools import partial
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / ".cache" / "lec09"
INDEX = WORK / "index.sqlite"
MODEL = "gemini-3.5-flash-lite"
LIMITS = (5, 3)
REVIEW = ROOT / "lec09-review.json"


def questions():
    table = (HERE / "answer.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d\d) \| ([^|]+?) \|", table, flags=re.M)
    if [i for i, _ in rows] != [f"{n:02}" for n in range(1, 21)] or len(set(dict(rows).values())) != 20:
        raise ValueError("質問01〜20の重複または欠落")
    return dict(rows)


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def prepare():
    WORK.mkdir(parents=True, exist_ok=True)
    if not INDEX.exists():
        archive = ROOT / "aie-index-gemini.zip"
        if not archive.is_file():
            raise SystemExit("講座リポジトリの直下に aie-index-gemini.zip を置いて再実行してください。")
        with ZipFile(archive) as z:
            entries = [s for s in z.namelist() if s == "index.sqlite" or s.endswith("/index.sqlite")]
            if len(entries) != 1:
                raise SystemExit("ZIP内に index.sqlite が一つ必要です。")
            tmp = INDEX.with_suffix(".tmp")
            with z.open(entries[0]) as src, tmp.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            tmp.replace(INDEX)
    with INDEX.open("rb") as fp:
        h = hashlib.sha256()
        for buf in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(buf)
    spec = {"index": h.hexdigest(), "model": MODEL, "questions": questions(),
            "code": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    manifest = WORK / "manifest.json"
    if manifest.exists() and json.loads(manifest.read_text()) != spec:
        raise SystemExit("前回の条件と違います。.cache/lec09 を非公開の別の場所に退避してください。")
    save(manifest, spec)
    print("索引と20問を確認しました。")


def read_rows(path, limit, qs):
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        t = json.loads(line)
        i = f"{len(rows)+1:02}"
        if i not in qs or t["question"] != qs[i] or not t["answer"].strip():
            raise ValueError(f"上限{limit} 問{i}の順序、重複または回答に異常")
        if t["versions"]["model"] != MODEL or not t["versions"]["system_prompt_sha256"]:
            raise ValueError("モデルまたは指示文を確認してください")
        calls = t["tool_calls"]
        if any(len(call["results"]) > limit for call in calls):
            raise ValueError("取得上限の超過")
        metrics = dict(seconds=t["elapsed_s"], input_tokens=t["usage"]["input_tokens"],
                       output_tokens=t["usage"]["output_tokens"])
        if not all(isinstance(v, (float, int)) and v >= 0 for v in metrics.values()):
            raise ValueError("計測値の欠落")
        basis = t["answer_basis"]
        rows.append(dict(
            id=i, **metrics, question=qs[i], answer=t["answer"],
            prompt=t["versions"]["system_prompt_sha256"],
            sources=[c["title"] for c in t["citations"]],
            searches=[{"name": c["name"], "count": len(c["results"]),
                       "titles": [r["title"] for r in c["results"] if r["visible"]]}
                      for c in calls],
            basis=basis.get("answer_type"), rejected=[r["reason"] for r in basis.get("rejected", [])],
            blocks=sum(len(c["results"]) for c in calls)))
    return rows


def report(groups):
    if set(groups) != set(LIMITS) or any(len(rows) != 20 for rows in groups.values()):
        raise ValueError("各条件20件の完了が必要です")
    if len({r["prompt"] for rows in groups.values() for r in rows}) != 1:
        raise ValueError("指示文が異なるため集計を中断しました")
    totals = {k: {m: round(sum(r[m] for r in rows), 1)
                  for m in ("seconds", "input_tokens", "output_tokens", "blocks")}
              for k, rows in groups.items()}
    return dict(model=MODEL, totals=totals, results=groups)


def build_app(limit, trace):
    import src.main as demo
    from src.config import AgentSettings

    settings = AgentSettings(
        _env_file=None, llm_provider="gemini", answer_agent_model_name=MODEL,
        index_db_path=str(INDEX), chat_db_path=str(trace.with_suffix(".sqlite")),
        quri_trace=True, quri_trace_file=str(trace))
    # demo-api が検索器を組み立てる時だけ共通の top_k を渡す。既定値は両方とも5。
    with patch.object(demo, "SqliteKeywordRetriever", partial(demo.SqliteKeywordRetriever, top_k=limit)), \
         patch.object(demo, "SqliteVectorRetriever", partial(demo.SqliteVectorRetriever, top_k=limit)):
        return demo.create_app(settings)


async def ask(app, question):
    from src.application.chat import ChatInput
    from src.presentation.rest.dependencies import SINGLE_USER
    from quri_chat_core.domain.value_objects.message_id import MessageId

    data = ChatInput(user_sub=SINGLE_USER, thread_id=None, message=question)
    async for _ in app.state.chat_use_case.execute(data, assistant_message_id=MessageId(value=uuid4())):
        pass


async def run():
    sys.path.insert(0, str(WORK / "open-quri/apps/demo-api"))
    qs = questions()
    groups = {}
    next_start = 0
    for k in LIMITS:
        path = WORK / f"top{k}.jsonl"
        rows = read_rows(path, k, qs)
        if len(rows) < len(qs):
            app = build_app(k, path)
            while len(rows) < len(qs):
                i = f"{len(rows)+1:02}"
                await asyncio.sleep(max(0, next_start - time.monotonic()))
                print(f"上限{k} 問{i}/20 を送信")
                next_start = time.monotonic() + 32
                try:
                    await ask(app, qs[i])
                except Exception as exc:
                    # 例外の本文やヘッダーには秘密情報が含まれる場合がある。
                    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                    raise SystemExit(f"問{i} で停止 ({type(exc).__name__}, {status})。時間を置いて再実行してください。") from None
                updated = read_rows(path, k, qs)
                if len(updated) != len(rows) + 1:
                    raise SystemExit("トレースの追記を確認できません。再実行してください。")
                rows = updated
            app.state.chat_conn.close()
            app.state.index_conn.close()
        groups[k] = rows
        print(f"上限{k} 完了 {len(rows)}件")
    data = report(groups)
    save(REVIEW, data)
    print("40件完了。人による判定は未実施です。", data["totals"])
    print("確認用ファイル", REVIEW.name)


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["run"]:
        asyncio.run(run())
    else:
        raise SystemExit("bash lectures/09/run.sh で実行してください。")
