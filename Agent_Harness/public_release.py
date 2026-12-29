"""Offline checks for reader-facing GitHub releases of downloadable apps."""

import hashlib
import re
import stat
import zipfile


_NUMBER = r"(?:0|[1-9][0-9]*)"
_TAG = rf"v{_NUMBER}\.{_NUMBER}\.{_NUMBER}(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
_REPOSITORY = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/[A-Za-z0-9_.-]{1,100}"
_GENERIC = set("""
    a an and app application are at by download file for free from github in is it new of on
    or project release software that the this to tool version windows with your zip
""".split())
_ENGLISH = set("""
    a an and are by can download extract for from helps in install is it of on open or run
    the this to unzip use using while with you your
""".split())
_LINK = re.compile(r"(?<![!\\])\[([^]\n]+)\]\(([^)\s]+)\)")
_CHECKSUM = re.compile(r"\b(?:sha[- ]?256|checksum|digest)\b", re.IGNORECASE)
_DOWNLOAD = re.compile(r"\b(?:download|zip|installer)\b", re.IGNORECASE)
_GUIDE = re.compile(
    r"\b(?:extract|unzip|unpack)\b.*?\b(?:run|open|launch|install|start)\b"
    r"|\b(?:run|open|launch|start|install)\b.{0,100}(?:\b(?:installer|setup)\b|\.(?:exe|msi|msix|appimage)\b)",
    re.IGNORECASE,
)
_LOCAL_GUIDE = re.compile(r"(?:압축|풀고|해제).{0,100}(?:실행|설치)|(?:展開|解凍).{0,100}(?:実行|起動|インストール)")


def _words(text):
    return re.findall(r"[^\W\d_]+", text.casefold())


def _english(text):
    """Flag likely language drift. A human still reviews clarity and terminology."""
    words = _words(text)
    return bool(_ENGLISH.intersection(words)) and sum(w.isascii() for w in words) > len(words) / 2


def _check_description(description, title, terms, localized, issues):
    words = _words(description)
    # Exclude branding when testing the language and substance of the actual explanation.
    branding = set(_words(title))
    explanation = [word for word in words if word not in branding]
    if len(words) < 3 or not terms.issubset(words) or not explanation:
        issues.append("Explain the app's function in the repository description using the supplied purpose words.")
    elif not localized and (not explanation[0].isascii() or not _english(" ".join(explanation))):
        issues.append("description: lead with English prose or specify an intentional locale exception.")


def _check_links(key, links, download, issues):
    for target in (download, download + ".sha256"):
        labels = [label for label, url in links if url == target]
        if not labels:
            issues.append(f"{key}: add an early direct Markdown link to {target}.")
        for label in labels:
            checksum = _CHECKSUM.search(label)
            if (target == download and checksum) or (target != download and not checksum and _DOWNLOAD.search(label)):
                issues.append(f"{key}: misleading download or checksum label for {target}.")


def _opening(path):
    """Inspect the first 20 nonblank lines within 2,000 characters of the start."""
    if not path.is_file():
        raise FileNotFoundError
    with path.open(encoding="utf-8-sig") as source:
        text = source.read(2000)
    lines = [line for line in text.splitlines() if line.strip()][:20]
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", "\n".join(lines), flags=re.DOTALL)
    text = re.sub(r"<(pre|code)\b[^>]*>.*?(?:</\1\s*>|\Z)", "", text, flags=re.IGNORECASE | re.DOTALL)
    title, links, prose, guidance = "", [], [], []
    fence = None
    for line in text.splitlines():
        mark = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            if line.strip().startswith(fence):
                fence = None
        elif mark:
            fence = mark[1]
        elif line.startswith(("    ", "\t", ">", "|")):
            continue
        elif line.startswith("#"):
            if line.startswith("# ") and not title:
                title = line[2:].strip()
        else:
            # Inline filenames may describe setup. Code examples cannot supply links or purpose words.
            guidance.append(_LINK.sub(" ", line))
            plain = re.sub(r"(`+).*?\1", " ", line)
            links.extend(_LINK.findall(plain))
            plain = _LINK.sub(" ", plain).strip(" *_->")
            if _words(plain):
                prose.append(plain)
    return title, links, prose, " ".join(guidance)


def _check_files(folder, asset):
    archive = folder / asset
    sidecar = folder / (asset + ".sha256")
    for path in (archive, sidecar):
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Expected a local regular file named {path.name}.")
    try:
        with zipfile.ZipFile(archive) as package:
            if not any(not item.is_dir() and item.file_size > 0
                       and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
                       for item in package.infolist()):
                raise ValueError("The ZIP must contain a nonempty regular file.")
    except (zipfile.BadZipFile, NotImplementedError) as error:
        raise ValueError("The named download is not a ZIP with a readable central directory.") from error
    with sidecar.open(encoding="ascii") as file:
        checksum = file.read(512)
    match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]" + re.escape(asset) + r"\n?", checksum)
    if not match:
        raise ValueError("The checksum must contain one SHA-256 and the exact ZIP filename.")
    digest = hashlib.sha256()
    with archive.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != match[1].lower():
        raise ValueError("The ZIP bytes differ from the supplied SHA-256.")
    return digest.hexdigest()


def check_release(repo, notes, repository, version, asset, description, purpose, *,
                  reviewed_title=None, locale_exception=(), artifacts=None):
    """Check supplied inputs only. No network, account lookup, or publication."""
    issues = []
    report = dict(status="FAIL", issues=issues, repository=repository, version=version, asset=asset,
                  locale_exceptions=sorted(set(locale_exception)), sha256=None)
    if not re.fullmatch(_REPOSITORY, repository) or repository.split("/")[-1] in (".", ".."):
        issues.append("Use the exact GitHub owner/repository.")
    if not re.fullmatch(_TAG, version):
        issues.append("Use a release tag such as v1.2.3 or v1.2.3-rc.1.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*-" + re.escape(version)
                        + r"(?:-[A-Za-z0-9][A-Za-z0-9_.-]*)?\.zip", asset) or len(asset) > 248:
        issues.append("Supply a ZIP basename containing the exact release tag after a hyphen.")
    terms = {word.casefold() for word in purpose}
    if not terms or any(len(word) < 2 or not word.isalpha() or word in _GENERIC for word in terms):
        issues.append("Use a specific purpose word, such as editor or converter.")
    if issues:
        return report

    download = f"https://github.com/{repository}/releases/download/{version}/{asset}"
    for key, path in (("readme", repo / "README.md"), ("notes", notes)):
        try:
            title, links, prose, guidance = _opening(path)
        except (OSError, UnicodeError):
            issues.append(f"{key}: supply a readable UTF-8 Markdown file.")
            continue
        if key == "readme":
            _check_description(description, title, terms, "description" in locale_exception, issues)
            if not title:
                issues.append("readme: start with a # title.")
            elif reviewed_title is not None and title != reviewed_title:
                issues.append("readme: the title differs from the reviewed title.")
            elif reviewed_title is None and not terms.issubset(_words(title)):
                issues.append("readme: put the function in the title or supply the exact reviewed brand title.")
            if not terms.issubset(_words(" ".join(prose[:3]))):
                issues.append("readme: explain the function in the introduction using the supplied purpose words.")
        if key not in locale_exception and (not prose or not _english(prose[0])):
            issues.append(f"{key}: lead with English prose or specify an intentional locale exception.")
        if not _GUIDE.search(guidance) and not (key in locale_exception and _LOCAL_GUIDE.search(guidance)):
            issues.append(f"{key}: explain how to extract and run the download near the top.")
        _check_links(key, links, download, issues)
    if artifacts is not None:
        try:
            report["sha256"] = _check_files(artifacts, asset)
        except (OSError, UnicodeError):
            issues.append("Supply a readable ZIP and ASCII checksum.")
        except ValueError as error:
            issues.append(str(error))
    if not issues:
        report["status"] = "PASS"
    return report
