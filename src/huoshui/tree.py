from .storage import component, require, valid_id


def validate_tree(record):
    sizes = {}
    dirs = record["dirs"]
    files = record["files"]
    require(isinstance(dirs, list) and isinstance(files, dict), "malformed tree")
    paths = set()
    parents = {""}
    for path in [*dirs, *files]:
        require(isinstance(path, str), "invalid path")
        normalized = "/".join(component(part) for part in path.split("/"))
        require(
            normalized not in paths and path.rpartition("/")[0] in parents,
            "duplicate or missing parent",
        )
        paths.add(normalized)
        if path not in files:
            parents.add(path)
    for meta in files.values():
        require(
            isinstance(meta, dict)
            and set(meta) == {"sha256", "size"}
            and type(meta["size"]) is int
            and meta["size"] >= 0,
            "invalid object metadata",
        )
        key = valid_id(meta["sha256"])
        require(
            sizes.setdefault(key, meta["size"]) == meta["size"],
            "conflicting object sizes",
        )
