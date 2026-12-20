"""Extract a trusted TeX source archive once, keeping the original archive intact."""
import tempfile
from pathlib import Path, PurePosixPath
import shutil
from zipfile import ZipFile, BadZipFile
from tex_base import BASE, digest, ensure


def unpack(archive):
    dest = BASE / "work" / "imports" / digest(archive.read_bytes())[:24]
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            stage = Path(tmp) / "source"
            stage.mkdir()
            try:
                with ZipFile(archive) as z:
                    ensure(
                        len(z.infolist()) <= 12000
                        and sum(i.file_size for i in z.infolist()) <= 2**31,
                        "项目过大，请解压后指定目录。",
                    )
                    for item in z.infolist():
                        rel = PurePosixPath(item.filename.replace("\\", "/"))
                        ensure(
                            not rel.is_absolute() and ".." not in rel.parts and ":" not in str(rel),
                            "压缩包包含无效路径。",
                        )
                        if item.is_dir() or "__MACOSX" in rel.parts:
                            continue
                        path = stage.joinpath(*rel.parts)
                        ensure(
                            path.resolve().is_relative_to(stage) and not path.is_reserved(), "无效文件名。"
                        )
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(item) as src, path.open("xb") as out:
                            shutil.copyfileobj(src, out)
            except BadZipFile as exc:
                raise ValueError("无法读取 ZIP 文件。") from exc
            stage.rename(dest)
    children = list(dest.iterdir())
    return children[0] if len(children) == 1 and children[0].is_dir() else dest
