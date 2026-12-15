# SIIT-CU group1 subject

## How to launch demo app

in the project root,

```
python -m venv .venv
```

Next,

```
(Windows)
.\.venv\Scripts\Activate.ps1

(Mac/Linux)
./.venv/bin/activate
```

Next,

```
pip install -r ./requirements.txt
```

Final,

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
