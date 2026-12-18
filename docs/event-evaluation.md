# 実験②　反復の完了時刻を評価する

プロジェクト直下の PowerShell で実行する。Auto用の1周期のお手本と、連続動画を用意する。動画とお手本の組ごとに別フォルダを使う。下記の例はローカルの撮影データを使用する。

```powershell
$env:PYTHONPATH = "src"
$py = ".\.venv\Scripts\python.exe"
$out = "dataset/evaluation/experiment2/Kenta01_45"
$video = "dataset/raw_videos/squats/Squat_10times_Kenta01_45.mp4"
$ref = "dataset/dtw-validation/Squat_Pai01_45.template"

& $py -m core.event_eval annotate $out $video
& $py -m core.event_eval detect $out $video $ref
& $py -m core.event_eval score $out
```

## 正解を登録する

画面下に動画先頭からのミリ秒、登録済み件数、編集中の時刻が出る。検出結果を見る前に、目標姿勢と復帰範囲を決める。左右で1セットなら両側の完了で1回とする。

|キー|操作|
|---|---|
|Space|再生・停止。再生速度は目安|
|A / D|前後1フレーム。巻き戻しは直近60フレーム内|
|S|開始姿勢から離れた最初のフレーム|
|T|目標姿勢に到達した時点。任意、複数可|
|E|開始姿勢に復帰した最初のフレーム。1回を確定|
|U|直前の印を取り消す。確定後は終了時刻から戻る|
|W|ground_truth.csv を保存。0回でも押す|
|Q|終了。未保存なら確認後に X で破棄|

休憩・未達・別種目は登録しない。途中まで印を付けた場合は U で戻す。ウィンドウを直接閉じると未保存の変更は失われる。再起動時は保存済みの印を読み込み、動画の先頭から再生する。CSVを手で作る場合は start_ms,turns_ms,end_ms の列を用意し、完了時刻順に1行ずつ記録する。turns_ms は空欄可。複数の時刻はセミコロンで区切る。

## 検出と集計

detect は全フレームを Auto で処理し、目標回数では停止しない。detections.csv の各行が1検出で、DTW距離と評価不能理由は参考情報。inputs.csv に入力ファイル名を記録する。動画の取り違えは video.sha256 で検査する。再実行すると同名ファイルを更新するため、正解や検出を変更したら必ず score を再実行する。

- events.csv は許容幅ごとの TP（対応）、FP（余分）、FN（見逃し）を記録する。IDは各CSVのデータ行を1から数えた番号。許容幅以内の完了時刻を1対1で対応させ、対応数最大、次に絶対誤差合計最小を選ぶ。
- summary.csv は各許容幅での件数、Precision、Recall、F1、対応分の開始・終了の平均絶対誤差と終了時刻の平均符号付き誤差を示す。誤差は検出−正解で、正なら遅い。分母0は空欄。開始時刻には検出器の予備区間、終了には姿勢保持確認が含まれる。表示遅延は測定しない。
- 主評価を±500 msとする場合、±250、±1000 msも感度分析として併記できる。任意の幅は `& $py -m core.event_eval score $out --ms 200 500` で変更できる。再推論は不要。

## Processing times

Run the app or event evaluation as usual. Each completed top-level operation writes
a new JSON file in `timings/` under the working directory. Set `SIIT_TIMING_DIR`
to choose another directory. Names include a UTC timestamp, operation and UUID.
Files are opened exclusively. A write failure is logged and evaluation continues.
Existing event CSV outputs retain their original behavior.

- `elapsed_ms` measures wall time including nested calls and waits, excluding the
  report write. Camera and practice totals include time waiting for the user.
- `stages` contains cumulative `total_ms` and `calls`. Divide to get mean call time.
  Decode calls include the final end-of-stream read. Use `decoded_frames` for frame counts.
- `children` contains nested measurements such as DTW within an assessment.
  Parent totals already include these times. Separate workers write separate files.
- `parameters` varies by operation. Video reports estimate duration from decoded
  frames and FPS (30 if unavailable). For interrupted runs this covers only the
  decoded portion. `last_timestamp_ms` is the last sampled frame time.
  DTW reports both sequence lengths and the feature dimension.
- `status` records completion or an exception escaping the operation. A successful
  measurement can include an unscorable repetition. Reports are written on exit
  from each operation and may be lost if the process is killed.

### マージ後の計測区間

| operation | 計測範囲と集計時の注意 |
| --- | --- |
| export_clip | FFmpeg 起動要求から終了通知まで。切り出し指定長を duration_ms に記録する。 |
| create_template / combine_templates | 前者は各動画の解析、後者は複数回の統合・動画コピー・登録・レポート作成。template_created と published で保存結果を確認する。 |
| average_reps | 統合時の子計測。反復数を N とすると pairwise_dtw は N² 組、closest_dtw は N 組の合計。各区間の calls はバッチ数。 |
| timeline_thumbnails / routine_thumbnails | タイムライン用のシーク・デコードと、一覧用の代表画像取得。バックグラウンドで実行する。 |
| camera / live_preview | 前者は推論ワーカー、後者は画面側の変換・ミラー表示準備。capture_span_ms は推論対象の先頭と末尾の時刻差。queue_full は待ち行列が満杯で受け付けなかったフレーム数。 |
| practice | 練習開始から終了要求まで。track は判定、review_capture は間引き判定を含む保存処理、review_clip は反復区間の切り出し。 |
| practice_results | 採点が揃ってから履歴記録・グラフ更新・画面切替の呼び出し完了まで。parameters.assessment_wait_ms は終了処理後に採点が揃うまでの待ち時間で、elapsed_ms の外にある。 |
| practice_review | 復習画面の滞在時間。decode_jpeg は患者側の画像を実際に読み直した回数と累積時間。 |
| practice_csv | 結果 CSV の書き込み。保存先の選択時間は含まない。 |

並行するワーカーの経過時間を合算すると重複する。画面側の計測は同期処理のみで、
OS が実際に画面を描画するまでの遅延は含まない。カメラの last_timestamp_ms は
単調時計の値なので、動画長や練習時間として使わない。
