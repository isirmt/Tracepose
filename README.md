# Workshop Group 1 在宅リハビリテーション支援アプリ

## 起動方法

Windows の PowerShell で、リポジトリ直下から実行します。[uv](https://docs.astral.sh/uv/getting-started/installation/) を使用します。

```powershell
# 初回のみ
uv venv --python 3.13 .venv
# 初回と requirements.txt の更新時
uv pip install -r requirements.txt
# 起動
.\.venv\Scripts\python.exe .\src\app.py
```

## 医師モード

「For Doctor」からお手本動画を登録・削除できます。運動名を入力して「Next」を押すと、カメラの準備ができ次第、録画が始まります。

```
(Windows)
python .\src\app.py

(Mac/Linux)
python ./src/app.py
```


## Video Skeleton Extractor Section
This is how to extract skeleton value into an npz file.
python -m src.core.extract_skeleton_value in console

Run this to view how it mapped.
view python src/core/view_skeleton.py
[操作手順、画面間のデータ共有、保存先、テスト方法](docs/doctor-mode.md)
