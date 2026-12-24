"""The Files screen lists what there is, and not the newest two hundred of it."""
from primnox2.assets import service as assets
from primnox2.storage import db


def test_more_than_two_hundred_files_are_all_listed():
    # With 800 files neither the screen nor Search could reach the older 600, and nothing said so.
    with db.tx() as c:
        cols = {r[1]: r for r in c.execute("PRAGMA table_info(assets)")}
        for i in range(260):
            row = {"id": f"a{i}", "kind": "text", "source": "upload", "original_name": f"File {i}.txt",
                   "bytes": 1, "status": "ready", "created_at": i}
            for name, info in cols.items():
                if name not in row and info[3] and info[4] is None:
                    row[name] = f"{name}{i}"
            c.execute(f"INSERT INTO assets ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
    names = [a["original_name"] for a in assets.list_assets()]
    assert len(names) == 260 and names[0] == "File 259.txt" and names[-1] == "File 0.txt"
