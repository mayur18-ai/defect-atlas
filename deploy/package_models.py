from pathlib import Path
import zipfile
import hashlib

root = Path("data/mvtec")
target = Path("atlas-models-v1.zip")
with zipfile.ZipFile(
    target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1
) as bundle:

    def add(path, name):
        info = zipfile.ZipInfo(str(name).replace("\\", "/"))
        info.compress_type = zipfile.ZIP_DEFLATED
        bundle.writestr(info, path.read_bytes(), compresslevel=1)

    for folder in ["benchmark", "patchcore"]:
        models = list(sorted(Path("artifacts", folder).glob("*/model.pt")))
        assert len(models) == 15
        for p in models:
            add(p, p)
    for cat in sorted(p for p in root.iterdir() if p.is_dir()):
        for good in [True, False]:
            image = next(
                p
                for p in sorted((cat / "test").glob("*/*.png"))
                if (p.parent.name == "good") == good
            )
            add(image, Path("data/mvtec") / image.relative_to(root))
    add(root / "license.txt", "data/mvtec/license.txt")
    for p in sorted(Path("Lab").iterdir()):
        assert p.suffix in [".js", ".css", ".html", ".csv", ".woff2", ".txt"]
        add(p, p)
with target.open("rb") as f:
    digest = hashlib.file_digest(f, "sha256").hexdigest()
print(target.stat().st_size, digest)
Path("models.sha256").write_text(f"{digest}  {target.name}\n", encoding="ascii")
