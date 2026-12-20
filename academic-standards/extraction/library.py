import csv
from storage import file_hash
import math
import sys
from storage import BASE, DATA, PRIVATE, VERSION, Path, digest, read, save

sys.path.insert(0, str(BASE / ".local"))
import pymupdf as pdf


# keep physical numbering independent of changing transcription and review state
def page_id(source, number):
    if type(number) is not int or number < 1:
        raise ValueError("invalid physical page")
    return f"{source}-{number:04d}"


# reconcile the two registry generations without counting aliases twice
def documents():
    db = read(DATA / "Sources.json")
    legacy = db["documents"][0]
    original = dict(db["AS031"]["priorSource"], localPath=legacy["location"] + legacy["filename"],
                    physicalPages=legacy["physicalPages"], sha256=legacy["sha256"],
                    bytes=legacy["bytes"], rights=legacy["rights"], year="2023 claimed")
    rows = [original] + [r for r in db["AS031"]["records"] if r["availability"] == "acquired"]
    with (DATA / "SourceRegister.csv").open(encoding="utf-8-sig") as stream:
        registry = {r["ID"]: r for r in csv.DictReader(stream)}
    groups = {}
    ids = [r["id"] for r in rows]
    if len(ids)!=len(set(ids)):
        raise ValueError("repeated registry id")
    for r in rows:
        key = r["id"]
        path = Path(r["localPath"])
        if not path.is_absolute():
            path = DATA.parent / path
        if key not in registry or path.stat().st_size != r["bytes"]:
            raise ValueError(f"registry mismatch {key}")
        sha = file_hash(path)
        if sha != r["sha256"].lower() or registry[key]["AS031 sha256"].lower() not in ("", sha):
            raise ValueError(f"checksum mismatch {key}")
        if sha in groups:
            groups[sha]["aliases"].append(key)
            continue
        with pdf.open(path) as doc:
            if doc.page_count != r["physicalPages"] or doc.needs_pass or doc.is_repaired:
                raise ValueError(f"invalid source {key}")
        groups[sha] = dict(version=VERSION, id=key, aliases=[], filename=path.name,
                           remoteFilename=(r.get("downloadUrl") or "").split("/")[-1] or None,
                           path=r["localPath"], sha256=sha, documentVersion=sha, pages=r["physicalPages"],
                           title=r["title"], type=r["type"], year=r["year"], stream=r["stream"],
                           grade=r.get("grade"), publicationYear=r.get("publicationYear") or None,
                           adoption="unconfirmed", authentication=r["authentication"], rights=r["rights"])
    aliases = {tuple([r["id"],*r["aliases"]]) for r in groups.values() if r["aliases"]}
    if aliases!={tuple(group) for group in read(DATA/"DuplicateDocuments.json")["exactGroups"]}:
        raise ValueError("review changed duplicate groups")
    return {r["id"]: r for r in groups.values()}


# resolve existing local paths and reject changed bytes before use
def source_path(doc):
    path = DATA.parent / doc["path"]
    if file_hash(path) != doc["sha256"]:
        raise ValueError("source changed, review register and rebuild")
    return path


# read geometry only and carry forward explicit printed pagination
def index(docs):
    known = {r["id"]: r["printedPages"] for r in read(DATA / "Sources.json")["documents"]}
    pages = {}
    for key, doc in docs.items():
        with pdf.open(source_path(doc)) as file:
            for i in range(file.page_count):
                p = file[i]
                pid = page_id(key, i + 1)
                pages[pid] = dict(version=VERSION, id=pid, source=key, physical=i+1,
                                  printed=known[key][i] if key in known else None,
                                  width=p.rect.width, height=p.rect.height, rotation=p.rotation,
                                  rendering="pending", extraction="pending", review="pending",
                                  aliases=[page_id(a, i+1) for a in doc["aliases"]], imageHash=None,
                                  processingVersion=VERSION)
    return pages


# reject nonfinite or inverted crop coordinates and unbounded resolutions
def settings(dpi, rotation, crop):
    if type(dpi) is not int or not 72 <= dpi <= 600 or rotation not in (0, 90, 180, 270):
        raise ValueError("invalid rendering settings")
    if len(crop) != 4 or not (0 <= crop[0] < crop[2] <= 1 and 0 <= crop[1] < crop[3] <= 1):
        raise ValueError("invalid crop")
    return dict(dpi=dpi, rotation=rotation, crop=crop, renderer=pdf.VersionBind, version=VERSION)


# render bounded rgb crops and verify cached images before reuse
def render(doc, page, config, limit_mb=160):
    config = settings(config["dpi"], config["rotation"], config["crop"])
    if page["id"] != page_id(doc["id"], page["physical"]):
        raise ValueError("page mismatch")
    path = source_path(doc)
    key = digest([doc["sha256"], page["id"], config])
    folder = PRIVATE / "images"
    image = folder / (key + ".png")
    meta = image.with_suffix(".json")
    if meta.exists() and image.exists() and digest(image.read_bytes()) == read(meta)["sha256"]:
        return image, read(meta)
    with pdf.open(path) as file:
        p = file[page["physical"]-1]
        w, h = p.rect.width, p.rect.height
        rect = pdf.Rect(*(v*s for v, s in zip(config["crop"], [w, h, w, h])))
        scale = config["dpi"]/72
        if (math.ceil(rect.width*scale)+2)*(math.ceil(rect.height*scale)+2) > 18000000:
            raise ValueError("use smaller crop or lower resolution")
        pix = p.get_pixmap(matrix=pdf.Matrix(scale, scale).prerotate(config["rotation"]), clip=rect)
        data = pix.tobytes("png")
        result = dict(config=config, sha256=digest(data), width=pix.width, height=pix.height,
                      bytes=len(data), blank=pix.color_topusage()[0] > .999 and min(pix.samples) > 245)
    if sum(f.stat().st_size for f in folder.glob("*.png")) + len(data) > limit_mb*1048576:
        raise ValueError("image cache ceiling")
    save(image, data)
    save(meta, result)
    return image, result
