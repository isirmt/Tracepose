# DTW用の骨格時系列

患者側での利用方法は [1回ごとのDTW評価の設計案](dtw-design.md) を参照。

## 保存と互換性

医師画面の Finish で、切り出した MP4 をバックグラウンドで再解析する。録画中のプレビューでは推論待ちのフレームが抜けるため、保存用の入力には使わない。処理中は保存画面で待機する。動画の長さに応じて保存に時間がかかる。

- dataset/routine-<id>.template は圧縮 NPZ。対応する JSON の template が true になる。登録の削除時には一緒に消える。
- 有効な3D座標が1つもない場合や推論エラー時には動画のみを登録する。医師画面で Video only と表示する。旧データも引き続き Review できる。旧データを自動変換する処理はない。
- Open Video は録画済み動画の登録用。Review は2D確認用でテンプレートを書き込まない。live_counts は切り出し前の集計なので3Dの有効数と異なる。
- extract_from_video と一括抽出はDTW用の PoseSequence とは有効フレームの扱いが異なるので混ぜない。

## 比較入力の例

リポジトリ直下の Python から実行する例。アプリ内で src がインポートパスの場合は core.pose_sequence から読み込む。

```python
from src.core.dtw import calculate_dtw
from src.core.pose_sequence import PoseSequence, extract_sequence

reference = PoseSequence.load(template_path)
patient = extract_sequence(patient_video_path)
joints = [23, 25, 27]  # 本人の左腰・左膝・左足首
x = reference.features(joints, rate_hz=30)
y = patient.features(joints, rate_hz=30)
# x.shape == (T1, 9), y.shape == (T2, 9)
distance = calculate_dtw(x, y)  # 小さいほど動きが似ている
```

両動画は比較したい動作区間に切り出しておく。各行は指定順に x, y, z を並べた float32。rate_hz を省略すると取得時刻を維持する。指定した場合は先頭から最終時刻以下の等間隔グリッドに線形補間する。動画ごとの長さは揃えない。

features は選択した関節ごとに、先頭・末尾の欠損と連続する有効点の間隔を検査する。100 ms を超える間隔では ValueError を返す。取得自体の停止も検出するため、10 fps 未満の入力では max_gap_ms の見直しが必要。100 ms は初期設定で、評価精度を保証する値ではない。生の時系列は書き換えない。保存できたことだけでは比較可能と判断できない。

ライブ取得では LivePreview.start() の後に worker.sample から推論したフレームを受け取る。患者画面の [スクワット反復検出](squat-counter.md) では SquatTracker が区間ごとに SequenceBuilder.finish() で系列を得る。登録したスクワットでは [PracticeWorker](../src/ui/practice_worker.py) が区間ごとのDTW距離を計算する。

## ファイル形式 v1

| キー | 型と形状 | 内容 |
|---|---|---|
| timestamp_ms | int64 (T,) | 先頭0から単調増加。動画では OpenCV の表示時刻を優先し、不正時は FPS、FPS も不明なら30 fps で推定 |
| pose | float32 (T,12,3) | world landmarks を正規化した座標。無効点は3軸とも NaN |
| confidence | float32 (T,12) | 画像上の visibility と presence の小さい方。未検出時は0 |
| valid | bool (T,12) | 画面内、信頼度、基準点、座標の有限性を考慮した使用可否 |
| metadata | JSON文字列 | 形式版、モデル名、関節順、正規化方式、信頼度閾値、時刻の取得方法、任意の [motion_profile](motion-profile.md) |

関節IDは [11,12,13,14,15,16,23,24,25,26,27,28]。肩・肘・手首・腰・膝・足首の各左右。左右は本人基準。2Dと同じく画面内で信頼度0.5以上を採用する。

腰の中点を原点に移し、腰の向きを合わせ、胴長を1とし、低い方の足首を y=0 とする。下向きが +y。両肩・両腰・両足首のどれかが無効、胴長または腰幅の水平成分がほぼゼロの場合はフレーム全体を無効にする。上半身だけを撮影した映像には適さない。位置移動や旋回そのものを評価する場合は別の正規化が必要。

直立フレームを仮定する傾き補正、固定枚数への変換、平滑化は行わない。比較する2系列には同じ関節順・時間間隔・補間設定を使う。
