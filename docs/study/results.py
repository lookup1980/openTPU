"""Check the selected pytest inventory against complete JUnit files from regress.py."""
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET


def read(path):
    records = {}
    for case in ET.parse(path).iter("testcase"):
        node = case.attrib["classname"].replace(".", "/") + ".py::" + case.attrib["name"]
        if node in records:
            raise SystemExit(f"{path}: duplicate {node}")
        issue = next((c for c in case if c.tag in ("error", "failure", "skipped")), None)
        if issue is None:
            records[node] = ("passed", "")
        else:
            status = "xfailed" if issue.get("type") == "pytest.xfail" else issue.tag
            records[node] = (status, issue.get("message", ""))
    return records


def summarize(out, groups, retries):
    manifest = (out / "collect.log").read_text().splitlines()
    nodes = [n for n in manifest if n.startswith("tests/") and "::" in n]
    if not nodes or len(nodes) != len(set(nodes)) or not any(
            line.startswith(f"{len(nodes)}/") and "1 deselected" in line for line in manifest):
        raise SystemExit("Check collect.log for missing or duplicate nodes or a changed selection")
    records = {}
    owner = {str(path): group for group, paths in groups.items() for path in paths}
    expected = {n: owner[n.split("::")[0]] for n in nodes}
    for group in groups:
        path = out / f"{group}.xml"
        if path.exists():
            for n, result in read(path).items():
                if expected.get(n) != group:
                    raise SystemExit(f"{path}: unexpected {n}")
                records[n] = result
    for path in retries:
        for n, result in read(Path(path)).items():
            if n not in records:
                raise SystemExit(f"{path}: no original result for {n}")
            if records[n][0] != result[0]:
                print(path, n, records[n][0], "->", result[0])
            records[n] = result
    columns = ("passed", "failure", "error", "xfailed", "skipped", "missing")
    print("group", "selected", *columns)
    for group in [*groups, "total"]:
        counts = Counter(records.get(n, ("missing", ""))[0] for n in nodes
                         if group == "total" or expected[n] == group)
        print(group, sum(counts.values()), *(counts[k] for k in columns))
    for n, (status, detail) in records.items():
        if status in ("failure", "error", "xfailed"):
            print(status, n, detail[:120])
    for reason, count in Counter(d for s, d in records.values() if s == "skipped").most_common():
        print("skipped", count, reason)
    return int(any(counts[k] for k in ("missing", "failure", "error")))
