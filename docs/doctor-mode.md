# 医師モードの実装

**Finish** でお手本1周期の特徴も抽出する。**Review** で主に動いた関節と折り返し候補を確認できる。[Phase 5 の操作手順と検証条件](motion-profile.md)

## 操作と確認ポイント

| 画面 | 操作 | 結果 |
| --- | --- | --- |
| S01 Home | For Doctor | S04 に保存済みの運動を表示する |
| S04 管理 | Register a Routine | 新しい下書きで S07 を開く |
| S07 名前入力 | 運動名だけを入力して Next | 前後の空白を除き、S05 に名前を渡す。空白だけでは進めない |
| S05 撮影 | Recording 表示後に動作を撮影し、Stop Record | 録画停止を確認して S06 に進む |
| S06 切り出し | Start と End を調整し、Play selection | 選択した区間を確認する。開始が終了以降なら保存できない |
| S06 切り出し | Finish | 動画と登録情報の保存に成功すると S04 に戻る。失敗時は区間を保持して再試行できる |
| S04 管理 | 対象行の × を押して削除を承認 | ローカルの動画と登録情報を削除し、両モードの一覧を更新する |

撮影は既定カメラの起動時に自動で開始し、音声は録音しない。カメラが見つからない場合は接続と Windows のアクセス許可を確認し、Back で名前入力に戻る。Retake でも元の運動名を保持して S07 に戻る。S07 の Back で登録を中止する。

新規登録ではどの運動も自動検出（Auto）を使う。目標回数は[患者画面](patient-practice.md)で演習を選んだ後に指定する。DTW距離の上限はアプリ内部で管理する。

## データの流れ

`src/app.py` が生成した単一の [AppState](../src/models/app_state.py) を [MainWindow](../src/ui/main_window.py) が各画面に渡す。画面遷移には既存の `navigate(Page)` を使う。データを遷移引数に追加せず、再表示時に共有状態から読み取る。

1. [DoctorPage と RoutineNamePage](../src/views/doctor_page.py) が `begin_registration()` で下書きを初期化し、`state.registration.name` に入力値を設定する。
2. [RegisterCameraPage](../src/views/register_camera_page.py) は Qt Multimedia で撮影し、録画完了後の実ファイルを `registration.recording` に設定する。録画状態は Windows の PyQt6 6.12.1 でシグナル接続に失敗するため、100 ms 間隔で確認する。
3. [ClippingPage](../src/views/clipping_page.py) は `start_ms` と `end_ms` を更新する。保存時に [export_clip](../src/core/clip.py) を呼び、QProcess で FFmpeg を非同期実行する。保存中は二重送信とウィンドウ終了を抑止する。
4. 成功後に `state.publish(video, template)` が登録情報を確定し、下書きを初期化して `routines_changed` を発行する。`delete_routine(routine_id)` による削除時も同じ通知を使う。
5. 医師・[患者](../src/views/patient_page.py)の両画面は初期化時と通知受信時に `state.routines` を読み直す。患者側は各項目の `Qt.ItemDataRole.UserRole` に ID を保持する。同名の運動も ID で区別する。[患者の練習とDTW評価](patient-practice.md)も参照。

## 暫定仕様と担当モジュールの接続

- 初回保存時にプロジェクト直下に `dataset/` を作成する。動画は `dataset/routine-<UUID>.mp4`、登録情報は `dataset/routine-<UUID>.json` に保存し、Git の追跡対象から除外する。プロジェクト直下と `%LOCALAPPDATA%\Workshop group1 demo app\routines` の旧登録も移動せずに読み込む。原録画は一時ディレクトリに置き、撮り直し・保存完了時に削除する。強制終了時にはファイルが残る可能性がある。
- 保存データは端末内の平文で、アクセス制御や暗号化は未実装。動作確認にはテスト用の映像を使う。
- 動画担当の実装が入るまでは `imageio-ffmpeg` の FFmpeg で実際に切り出す。置き換え時は入力パス、開始・終了ミリ秒、出力 MP4 パス、完了・失敗通知を接続する。
- 切り出し成功後に3D骨格を抽出し、`publish(video, template)` で同じ ID の `.template` を保存する。抽出に失敗した場合や有効な座標がない場合は、`Routine.motion_template` が `None` のまま動画のみ登録する。

## テスト

リポジトリ直下のテスト用 PowerShell で実行する。環境変数はこのシェル内で有効なため、通常起動には別のシェルを使う。

```powershell
$env:PYTHONPATH = 'src'
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

[自動テスト](../tests/test_doctor.py) ではカメラの未接続と録画完了を模擬し、合成動画を実際に切り出す。実機では S05 の自動録画、停止後のプレビュー、撮り直し、カメラ解放を別途確認する。

## 骨格の確認

Finish 時には切り出した動画から3D骨格を抽出します。動画のみ保存された場合は一覧に Video only と表示します。[DTW用の骨格時系列と読み込み方法](dtw-skeleton.md)も参照してください。

録画中は肩・肘・手首・腰・膝・足首の左右12点をプレビューに重ねます。録画ファイルに骨格は含まれません。Finish 後に一覧の Review を押すと、保存した区間を先頭から解析します。解析終了後、Play / Pause とスライダーで位置を確認できます。スライダーにフォーカスすると左右キーで1フレームずつ移動できます。Skeleton で重畳表示を切り替えます。

- Live は切り出し前のプレビュー全体です。Received は受信数で、推論待ちの間に間引いたフレームも含みます。集計のみを登録 JSON に保存します。
- Offline は保存した区間の全デコードフレームです。Review を開くたびに再計算します。
- Detected は1点以上、All 12 joints は全12点が画面内にあり visibility と presence がともに 0.5 以上だったフレーム数です。分母は各方式の解析数です。
- 比較時は切り出し範囲を全体にすると条件が近づきます。両方式の対象フレームは完全には一致しません。検出率は関節位置の正解率ではありません。位置誤差の定量評価には正解座標が必要です。

## PC に保存済みの動画を登録する

1. プロジェクトのルートで PowerShell から `.\.venv\Scripts\python.exe src\app.py` を実行します。
2. **for doctor** → **Open Video…**（医師画面で Ctrl+O）から動画を選択します。サンプルは `dataset/raw_videos/squats/Squat 1.mp4` です。
3. 運動名と設定を入力して **Next** を押します。1回分を切り出して **Finish** で保存し、登録後に **Review** で確認します。

元動画は変更しません。**Next** で複数区間を指定したときは、各区間が個別の演習として登録されます。
