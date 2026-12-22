"""A tiny, self-contained Git history for the action test and its CI smoke check."""

from hashlib import sha1
from pathlib import Path
from tempfile import mkdtemp
from zlib import compress


BEFORE = """#[total]
pub fn reserve(used: u8, extra: u8) -> u8
    requires room { used + extra ≤ 16 }
    ensures exact { result ≡ used + extra }
{
    used + extra
}
"""
AFTER = BEFORE.replace("≤ 16", "≤ 15")


class History:
    """Write only new, loose Git objects. Never touch a user's index, refs or worktree."""

    def __init__(self):
        self.root = Path(mkdtemp(prefix="contract-diff-fixture-"))
        self.git = self.root / ".git"
        (self.git / "refs/heads").mkdir(parents=True)
        (self.git / "objects").mkdir()
        (self.git / "HEAD").write_text("ref: refs/heads/topic\n", encoding="ascii")

    def _object(self, kind: str, body: bytes) -> str:
        # Git's loose object format permits independent snapshots without
        # checking out branches, invoking hooks or configuring a Git identity.
        raw = f"{kind} {len(body)}\0".encode("ascii") + body
        oid = sha1(raw, usedforsecurity=False).hexdigest()
        path = self.git / "objects" / oid[:2] / oid[2:]
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(compress(raw))
        return oid

    def snapshot(self, files: dict[str, str | bytes], parent: str | None = None) -> str:
        tree = bytearray()
        for name, contents in sorted(files.items()):
            data = contents.encode("utf-8") if isinstance(contents, str) else contents
            blob = self._object("blob", data)
            tree.extend(f"100644 {name}\0".encode("utf-8") + bytes.fromhex(blob))
        header = "tree " + self._object("tree", bytes(tree)) + "\n"
        if parent:
            header += f"parent {parent}\n"
        identity = "Fixture <test@example.invalid> 1700000000 +0000"
        text = header + f"author {identity}\ncommitter {identity}\n\nContract review fixture\n"
        return self._object("commit", text.encode("ascii"))

    def example(self) -> dict[str, str]:
        base = self.snapshot({"packet.rt": BEFORE, "types.rt": "pub type Size = u8;\n"})
        body = self.snapshot({"packet.rt": BEFORE.replace("    used + extra\n", "    extra + used\n"),
                              "types.rt": "pub type Size = u8;\n"}, base)
        head = self.snapshot({"packet.rt": AFTER, "types.rt": "pub type Size = u16;\n"}, base)
        for branch, oid in (("base", base), ("topic", head), ("body", body)):
            with (self.git / "refs/heads" / branch).open("x", encoding="ascii") as f:
                f.write(oid + "\n")
        return {"base": base, "head": head, "body": body}


if __name__ == "__main__":
    history = History()
    for key, value in history.example().items():
        print(f"{key}={value}")
    print(f"git_dir={history.git}")
