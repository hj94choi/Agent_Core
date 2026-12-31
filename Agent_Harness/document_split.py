"""Verify a reviewed root guide partition against the original committed sections."""
import posixpath
import re

from .git_source import SourceError, blob_batch

INDEX = "QUICKSTART.md"
NAV = ("## Command reference\n\n"
       "Run the examples from the repository root unless a section specifies another directory.\n\n"
       "| Topic | Sections |\n| --- | --- |\n")
BACK = "[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)\n\n"


def headings(text):
    """Only accept unambiguous, simple headings outside fenced examples."""
    fence = None
    for line in text.splitlines():
        if line.startswith(("```", "~~~")):
            fence = line[:3] if fence is None else None if line[:3] == fence else fence
        elif not fence and (match := re.fullmatch(r"#{1,6} (.+)", line)):
            title = match[1]
            yield line, title, re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
    if fence:
        raise SourceError("A reference page would split a fenced example.")


def render(original, parts):
    """Create the only accepted contents from an ordered list of section boundaries."""
    sections = {line for line, _, _ in headings(original) if line.startswith("## ")}
    starts = []
    for line in parts.values():
        if line not in sections or original.count("\n" + line + "\n") != 1:
            raise SourceError("Expected a unique original section heading.")
        starts.append(original.index("\n" + line + "\n") + 1)
    if sorted(set(starts)) != starts:
        raise SourceError("Reference sections are out of order.")
    blocks = {INDEX: original[:starts[0]]}
    for name, start, end in zip(parts, starts, starts[1:] + [len(original)], strict=True):
        blocks[name] = original[start:end]
    anchors = {}
    titles = {}
    for name, block in blocks.items():
        for _, title, slug in headings(block):
            if not slug or slug in anchors:
                raise SourceError("Ambiguous heading in split document.")
            anchors[slug], titles[slug] = name, title

    def rebase(name, block):
        def replace(match):
            link = match[1]
            if ":" in link:
                return match[0]
            path, mark, anchor = link.partition("#")
            if not path or path == INDEX:
                if anchor not in anchors:
                    raise SourceError("Unknown anchor in original document.")
                path = anchors[anchor]
            dest = "" if path == name else posixpath.relpath(path, posixpath.dirname(name) or ".")
            return "](" + dest + mark + anchor + ")"

        return re.sub(r"\]\(([^)\s]+)\)", replace, block)

    result = {INDEX: rebase(INDEX, blocks[INDEX]) + NAV}
    for name in parts:
        title = name.split("/")[1][:-3].replace("_", " ")
        if title == "CSharp":
            title = "C#"
        links = [f'<a id="{slug}"></a>[{titles[slug]}]({name}#{slug})'
                 for slug, owner in anchors.items() if owner == name]
        result[INDEX] += f"| {title} | " + " · ".join(links) + " |\n"
        result[name] = f"# {title} guide\n\n" + BACK + rebase(name, blocks[name]).rstrip("\n") + "\n"
    return result


def prove(root, before, after, paths):
    if (not 3 <= len(paths) <= 33 or paths[0] != INDEX or INDEX not in before
            or len(set(paths)) != len(paths) or any(p not in after for p in paths)
            or any(p in before or not re.fullmatch(r"Reference/[A-Za-z][A-Za-z0-9_]*\.md", p)
                   for p in paths[1:]) or before[INDEX][1] > 262144
            or sum(after[p][1] for p in paths) > 524288):
        raise SourceError("Expected the original guide and unique new reference pages in reading order.")
    blobs = blob_batch(root, [before[INDEX][0], *(after[p][0] for p in paths)])
    try:
        original, *texts = [b.decode("utf-8") for b in blobs]
    except UnicodeError as error:
        raise SourceError("Expected UTF-8 guide text.") from error
    actual = dict(zip(paths, texts, strict=True))
    first = {}
    for name in paths[1:]:
        _, found, body = actual[name].partition(BACK)
        if not found:
            raise SourceError("Missing reference navigation.")
        first[name] = body.partition("\n")[0]
    if actual != render(original, first):
        raise SourceError("Split changed text, section order, navigation or link destinations.")
    return f"REVIEWED_SPLIT {INDEX} {before[INDEX][0]} into {len(first)} new reference pages"
