import re
import uuid
from storage import read,save,digest,REVISION,Path


# return a verified snapshot without relying on mutable working files
def snapshot(folder: Path, names):
    pointer=read(folder/"current.json")
    if not re.fullmatch("B[a-f0-9]{32}",pointer["id"]):
        raise ValueError("invalid generation")
    generation=folder/pointer["id"]
    manifest=read(generation/"manifest.json")
    if digest(manifest)!=pointer["hash"] or set(manifest["files"])!=set(names):
        raise ValueError("snapshot mismatch")
    values={}
    for name,sha in manifest["files"].items():
        values[name]=read(generation/(name+".json"))
        if digest(values[name])!=sha:
            raise ValueError("snapshot hash")
    return values


# make complete generations visible through a single atomic pointer replacement
def publish(folder: Path, payload: dict):
    hashes={name:digest(value) for name,value in payload.items()}
    if (folder/"current.json").exists():
        try:
            if snapshot(folder,payload.keys())==payload:
                return read(folder/"current.json")["id"]
        except (OSError,ValueError,TypeError,KeyError):
            pass
    key="B"+uuid.uuid4().hex
    stage=folder/key
    for name,value in payload.items():
        target=stage/(name+".json")
        save(target,value)
        if digest(read(target))!=hashes[name]:
            raise ValueError("incomplete staged artifact")
    manifest=dict(version=REVISION,files=hashes)
    save(stage/"manifest.json",manifest)
    save(folder/"current.json",dict(id=key,hash=digest(manifest)))
    return key
