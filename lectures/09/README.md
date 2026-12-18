# 第9回の測定方法

[回答と20問](answer.md)の検索上限5件・3件を比較する。講座リポジトリの既存のCodespaceを利用する。[open-quri の公式 demo-api](https://github.com/matsuolab/open-quri/tree/88206147a73e37035c9e6450423b03b5d17ca4cb/apps/demo-api) を固定した版で別ディレクトリに取得し、画面と同じ ChatUseCase を直接呼ぶ。Webサーバーやポート公開は不要。open-quri 本体のファイルは書き換えない。

## 実行

1. 講座のforkで `lec09` を開く。Codespacesに `GEMINI_API_KEY` が登録済みであることを確認する。キーを表示したりファイルに貼ったりしない。
2. 講座の[第9回の配布先](problem.md)から `aie-index-gemini.zip` を取得し、Codespacesのエクスプローラーで講座リポジトリの最上位（`pyproject.toml` と同じ階層）に置く。GitHubの「Upload files」は使わない。
3. ルートで以下を実行する。初回は依存環境を用意する。Gemini API を利用するため、契約と利用枠を確認する。

```bash
bash lectures/09/run.sh
```

32秒以上の間隔で計40問を送る。待機時間は集計から外し、demo-api が記録した秒数を使う。429・503等で停止した場合は時間を置き、同じコマンドを実行する。成功済みの分は再送しない。日次の上限に達した場合は翌日以降に続ける。

## 確認

- `.cache/lec09/top5.jsonl` と `top3.jsonl` に条件ごとの生のトレースが残る。引用の表示と検索結果の本文を照合する。取得件数は同じブロックの再取得を含む延べ数。
- `lec09-review.json` に、確認用の回答・資料名・取得数・指示文のハッシュと計測値をまとめる。トレースの抜粋やスレッドIDは転記しない。確認用ファイルにも回答があるため公開しない。
- 各回答を採点し、一言メモ・失敗分類・条件別の集計・考察を `lectures/09/answer.md` に反映する。APIの応答が成功しただけでは○にしない。
- ZIP、確認用ファイル、作業フォルダはこのブランチのGit管理対象外。別ブランチに切り替える前にリポジトリ外に退避する。提出時は `git add lectures/09/answer.md` で対象を限定する。

APIを使わない集計テストは `python3 lectures/09/test_compare.py -v` で実行できる。
