"""Portable routine presets; practice history is deliberately excluded."""

import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

from models.app_state import Routine


FORMAT = "routine-preset"
VERSION = 1
MAX_UNPACKED = 2 * 1024 * 1024 * 1024
MAX_MANIFEST = 1024 * 1024
MAX_ROUTINES = 100
MAX_REPS = 500


def _clips(routine):
    folder = routine.video_path.parent / "reps" / routine.routine_id
    files = [p for p in folder.glob("rep*.mp4") if re.fullmatch(r"rep[1-9][0-9]*\.mp4", p.name)]
    return sorted(files, key=lambda p: int(p.stem[3:]))


def export_presets(path, routines):
    routines = list(routines)
    if not routines or len(routines) > MAX_ROUTINES:
        raise ValueError("Select between 1 and 100 routines.")
    manifest = {"format": FORMAT, "version": VERSION, "routines": []}
    destination = Path(path)
    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".tmp", delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with zipfile.ZipFile(temporary, "w", allowZip64=True) as archive:
            total_size = 0

            def add_file(source, target, compression):
                nonlocal total_size
                size = source.stat().st_size
                if not size:
                    raise ValueError(f"Cannot export an empty file: {source.name}")
                total_size += size
                if total_size > MAX_UNPACKED:
                    raise ValueError("Preset is too large to import.")
                archive.write(source, target, compress_type=compression)

            for index, routine in enumerate(routines):
                prefix = f"routines/{index}"
                if not isinstance(routine.name, str) or not routine.name.strip() or len(routine.name) > 256:
                    raise ValueError("A routine name is empty or too long.")
                if routine.live_counts is not None and (len(routine.live_counts) != 4 or
                        any(type(value) is not int or value < 0 for value in routine.live_counts)):
                    raise ValueError(f"Invalid recording counts for {routine.name}.")
                if not routine.video_path.is_file() or routine.video_path.stat().st_size == 0:
                    raise ValueError(f"The video for {routine.name} is missing or empty.")
                clips = _clips(routine)
                if len(clips) > MAX_REPS:
                    raise ValueError("Too many repetitions in one routine.")
                template = routine.motion_template
                if template is not None and not template.is_file():
                    raise ValueError(f"The motion data for {routine.name} is missing.")
                entry = {"name": routine.name, "exercise": routine.exercise,
                         "target_reps": routine.target_reps, "dtw_threshold": routine.dtw_threshold,
                         "live_counts": routine.live_counts, "template": template is not None, "reps": []}
                add_file(routine.video_path, f"{prefix}/video.mp4", zipfile.ZIP_STORED)
                if template:
                    add_file(template, f"{prefix}/motion.template", zipfile.ZIP_DEFLATED)
                for number, clip in enumerate(clips, 1):
                    add_file(clip, f"{prefix}/reps/rep{number}.mp4", zipfile.ZIP_STORED)
                    rep_template = clip.with_suffix(".template")
                    entry["reps"].append(rep_template.is_file())
                    if rep_template.is_file():
                        add_file(rep_template, f"{prefix}/reps/rep{number}.template", zipfile.ZIP_DEFLATED)
                manifest["routines"].append(entry)
            payload = json.dumps(manifest, ensure_ascii=False).encode("utf-8")
            if len(payload) > MAX_MANIFEST or total_size + len(payload) > MAX_UNPACKED:
                raise ValueError("Preset is too large to import.")
            archive.writestr("manifest.json", payload, compress_type=zipfile.ZIP_DEFLATED)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def import_presets(path, state):
    """Validate and stage all files before publishing any routines to the app."""
    root = state.directory
    root.mkdir(parents=True, exist_ok=True)
    moved = []
    with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory(dir=root, prefix=".preset-") as temporary:
        infos = archive.infolist()
        names = [item.filename for item in infos]
        if (len(names) > 1 + MAX_ROUTINES * (2 + 2 * MAX_REPS) or len(set(names)) != len(names)
                or sum(item.file_size for item in infos) > MAX_UNPACKED):
            raise ValueError("Invalid or oversized preset.")
        try:
            info = archive.getinfo("manifest.json")
            if info.file_size > MAX_MANIFEST:
                raise ValueError("Preset manifest is too large.")
            manifest = json.loads(archive.read(info))
        except (KeyError, UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
            raise ValueError("Preset manifest is missing or invalid.") from error
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT or manifest.get("version") != VERSION:
            raise ValueError("Unsupported preset format or version.")
        routines = manifest.get("routines")
        if not isinstance(routines, list) or not 1 <= len(routines) <= MAX_ROUTINES:
            raise ValueError("Preset must contain between 1 and 100 routines.")
        staged = Path(temporary)
        expected = {"manifest.json"}
        pending = []
        generated_ids = set()
        for index, data in enumerate(routines):
            if not isinstance(data, dict):
                raise ValueError("Invalid routine metadata.")
            name, reps, template = data.get("name"), data.get("reps"), data.get("template")
            if not isinstance(name, str) or not name.strip() or len(name) > 256:
                raise ValueError("Invalid routine name.")
            if not isinstance(reps, list) or len(reps) > MAX_REPS or any(type(v) is not bool for v in reps) or type(template) is not bool:
                raise ValueError("Invalid repetition metadata.")
            counts = data.get("live_counts")
            if counts is not None and (not isinstance(counts, list) or len(counts) != 4
                                       or any(type(value) is not int or value < 0 for value in counts)):
                raise ValueError("Invalid recording counts.")
            routine_id = uuid4().hex
            if routine_id in state._routines or routine_id in generated_ids:
                raise ValueError("A generated routine ID already exists.")
            generated_ids.add(routine_id)
            video = root / f"routine-{routine_id}.mp4"
            try:
                routine = Routine(routine_id, name, video, exercise=data["exercise"],
                                  target_reps=data["target_reps"], dtw_threshold=data["dtw_threshold"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"Invalid settings for {name}.") from error
            prefix = f"routines/{index}"
            files = [(f"{prefix}/video.mp4", Path(f"routine-{routine_id}.mp4"))]
            if template:
                files.append((f"{prefix}/motion.template", Path(f"routine-{routine_id}.template")))
            for number, has_template in enumerate(reps, 1):
                target = Path("reps") / routine_id / f"rep{number}"
                files.append((f"{prefix}/reps/rep{number}.mp4", target.with_suffix(".mp4")))
                if has_template:
                    files.append((f"{prefix}/reps/rep{number}.template", target.with_suffix(".template")))
            for source, target in files:
                expected.add(source)
                try:
                    member = archive.getinfo(source)
                except KeyError as error:
                    raise ValueError(f"Preset is missing a file for {name}.") from error
                if member.is_dir() or member.file_size <= 0:
                    raise ValueError(f"Preset contains an empty file for {name}.")
                dest = staged / target
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
            metadata = {"name": routine.name, "exercise": routine.exercise,
                        "target_reps": routine.target_reps, "dtw_threshold": routine.dtw_threshold,
                        "template": template}
            if counts is not None:
                metadata["live_counts"] = counts
            meta_path = Path(f"routine-{routine_id}.json")
            (staged / meta_path).write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")
            pending.append((routine_id, [target for _, target in files] + [meta_path]))
        if set(names) != expected:
            raise ValueError("Preset contains unexpected files.")
        try:
            for routine_id, files in pending:
                for relative in files:
                    target = root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        raise FileExistsError("A generated routine ID already exists.")
                    (staged / relative).replace(target)
                    moved.append(target)
            for routine_id, _ in pending:
                state._load(root, f"routine-{routine_id}.json")
                if routine_id not in state._routines:
                    raise ValueError("Could not load an imported routine.")
        except Exception:
            for file in reversed(moved):
                file.unlink(missing_ok=True)
            for routine_id, _ in pending:
                state._routines.pop(routine_id, None)
                folder = root / "reps" / routine_id
                if any(file.parent == folder for file in moved) and folder.is_dir():
                    try:
                        folder.rmdir()
                    except OSError:
                        pass
            raise
    state.routines_changed.emit()
    return len(pending)
