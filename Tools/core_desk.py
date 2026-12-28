"""Core Desk. Optional local controls for trusted, idle project checkouts."""
from datetime import datetime
import json
from pathlib import Path
import queue
import sys
from threading import Thread
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Agent_Harness.feedback import from_receipt, observation, record
from Agent_Harness.git_source import SourceError, git, resolve_commit
from Agent_Harness.verification import _unique_fields, audit_files
from Agent_Harness.workspace import audit_workspace, recovery_copy

LABELS = {
    "scope": "변경 범위 · 허용 파일과 대조",
    "workspace": "작업 폴더 · 삭제와 축소", "source": "커밋 · 파일과 호출 경로",
    "test": "테스트 · 실패 항목 재검증", "test_exit": "프로세스 · 종료 코드 확인",
    "coverage": "테스트 · 누락과 건너뛰기", "build": "빌드 · 입력과 산출물",
    "update": "업데이트 · 구버전과 실행 중 파일", "recovery": "복구 · 충돌과 무결성",
    "interaction": "화면 · 사용자 동작", "performance": "성능 · 같은 조건 비교",
    "tool": "도구 · 응답과 실제 결과", "correction": "정정 · 최초 요구사항 대조",
}
STATES = {"PASS": "통과", "REVIEW": "검토 필요", "FAIL": "실패", "BLOCKED": "차단",
          "UNVERIFIED": "미확인", "NOT_RUN": "미실행", "PREVIEW": "복구 전 확인"}
ORIGINS = {"local": "로컬", "native": "실환경", "reported": "보고", "simulation": "모의"}
FINDINGS = {"DESKTOP_CONTROLS": "창 버튼 검증 실패", "INDEX_REMOVED": "스테이징 삭제", "INDEX_SHRUNK": "스테이징 축소",
            "WORKTREE_REMOVED": "작업 파일 삭제", "WORKTREE_SHRUNK": "작업 파일 축소"}


def recommendations(summary):
    lines = []
    for t in summary["topics"]:
        tag = "반복 확인" if t["repeated"] else "점검"
        ms = t["median_ms"]
        elapsed = f" · 통과 중앙값 {ms:g} ms" if ms is not None else ""
        lines.append(f'{tag}   {LABELS[t["category"]]}   [{ORIGINS[t["origin"]]}]   '
                     f'{t["samples"]}건 · 문제 발생 {t["affected_revisions"]}개 버전 · '
                     f'최근 {STATES[t["latest_observation"]]}{elapsed}')
    return lines


def save_copy(root, folder, names):
    # Keep the local path list with its own recovery material, never in feedback.
    if folder.resolve().is_relative_to(root.resolve()):
        raise SourceError("프로젝트 밖의 비공개 폴더를 고르세요.")
    target = folder / ("Backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    target.mkdir(mode=0o700)
    receipt = recovery_copy(root, target / "files", names)
    data = {k: receipt[k] for k in ("paths", "sha256")}
    path = target / "backup.json"
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False)
    if read_copy(path) != data:
        raise SourceError("백업 기록을 다시 확인할 수 없습니다.")
    return path, receipt


def read_copy(path):
    if path.name != "backup.json" or path.is_symlink() or not path.is_file():
        raise SourceError("백업 폴더 안의 backup.json을 선택하세요.")
    with path.open("rb") as stream:
        data = stream.read(1_048_577)
    if len(data) > 1_048_576:
        raise SourceError("백업 목록 크기를 확인하세요.")
    info = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_fields)
    if (not isinstance(info, dict) or set(info) != {"paths", "sha256"}
            or not isinstance(info["paths"], list) or not all(isinstance(p, str) for p in info["paths"])
            or not isinstance(info["sha256"], str) or len(info["sha256"]) != 64):
        raise SourceError("올바른 백업 기록이 아닙니다.")
    return info


def restore_plan(root, path, approved=None):
    info = read_copy(path)
    files = path.parent / "files"
    if files.is_symlink() or getattr(files.lstat(), "st_file_attributes", 0) & 0x400:
        raise SourceError("연결된 백업 폴더는 사용할 수 없습니다.")
    plan = recovery_copy(root, files, info["paths"], restore=info["sha256"], preview=True)
    if approved is None:
        return plan
    if plan != approved or not plan["missing"]:
        raise SourceError("복구 대상이 달라졌습니다. 다시 미리보기를 실행하세요.")
    return recovery_copy(root, files, info["paths"], restore=info["sha256"])


def execute(action, root, folder=None, data=None):
    """Run a button action off the UI thread, never import or execute the project."""
    start = time.monotonic_ns()
    head = resolve_commit(root, "HEAD")
    category, plan, event = None, None, None
    if action == "diagnose":
        result = audit_workspace(root)
        status = result["status"]
        lines = [f"{FINDINGS[kind]}   {name}" for kind, name in result["findings"]]
        lines = lines or ["스테이징과 작업 파일에서 삭제 또는 큰 축소가 발견되지 않았습니다."]
        lines.append("추적 파일 기준입니다. 프로젝트 테스트는 실행하지 않았습니다.")
        event = from_receipt(root, result, elapsed_ms=(time.monotonic_ns() - start) // 1_000_000)
    elif action == "verify":
        parents = git(root, "rev-list", "--parents", "-n", "1", head).split()
        category = "source"
        if len(parents) < 2:
            status, lines = "UNVERIFIED", ["비교할 부모 커밋이 없습니다. 첫 커밋이나 얕은 복제인지 확인하세요."]
        else:
            output, code = audit_files(root, parents[1], head)
            status = "REVIEW" if code else "PASS"
            changes = output.splitlines()[1:]
            lines = [f"첫 부모 {parents[1][:10]} → HEAD {head[:10]} · 커밋 간 파일 손실 검사",
                     *(changes or ["삭제 또는 큰 축소가 발견되지 않았습니다."]),
                     "미커밋 파일은 진단에서 확인하세요. 앱 실행과 테스트는 별도입니다."]
    elif action == "backup":
        path, receipt = save_copy(root, *data)
        status, lines = "PASS", [f'{len(receipt["copied"])}개 파일의 복사본을 검증했습니다.', str(path)]
    elif action == "preview":
        preview = restore_plan(root, data)
        missing = preview["missing"]
        status, lines = "PREVIEW", [f"복구 예정 {len(missing)}개 · 기존 동일 파일 {len(preview['paths'])-len(missing)}개",
                                    *missing, "변경된 파일은 덮어쓰지 않습니다."]
        if missing:
            plan = (data, preview)
    elif action == "restore":
        result = restore_plan(root, *data)
        status, lines = "PASS", [f'복구 및 내용 확인 {len(result["copied"])}개', *result["copied"]]
        category = "recovery"
    elif action == "history":
        return "PASS", ["이 프로젝트의 로컬 기록을 읽었습니다."], None, record(root, folder)
    else:
        raise SourceError("알 수 없는 작업입니다.")
    summary = None
    if folder and (category or event):
        try:
            if category:
                event = observation(root, head, category, status, origin="local",
                                    workload=action, proof=json.dumps(lines, ensure_ascii=True),
                                    symptoms=([line.split(" (", 1)[0] for line in changes
                                               if line.startswith(("REMOVED ", "SHRUNK "))]
                                              if status == "REVIEW" else []),
                                    elapsed_ms=(time.monotonic_ns() - start) // 1_000_000)
            summary = record(root, folder, event)
        except Exception as error:
            lines.append(f"기록 저장 미확인 · {type(error).__name__}. 작업을 다시 실행하지 마세요.")
    return status, lines, plan, summary


def run_action(action, root, folder=None, data=None):
    try:
        return execute(action, root, folder, data)
    except Exception as error:
        # Preserve the operation's error even if evidence storage is also unavailable.
        lines = [f"{type(error).__name__} · {error}"]
        summary = None
        if action in ("backup", "preview", "restore"):
            lines.append("덮어쓰지 않습니다. 기존 파일과 백업을 보존하고 양쪽을 확인하세요.")
        if folder and action != "history":
            category = {"verify": "source", "diagnose": "workspace"}.get(action, "recovery")
            try:
                event = observation(root, resolve_commit(root, "HEAD"), category, "BLOCKED",
                                    origin="local", workload=action, proof=type(error).__name__)
                summary = record(root, folder, event)
            except Exception:
                lines.append("로컬 기록 저장 미확인")
        return "BLOCKED", lines, None, summary


class Desk:
    def __init__(self, window):
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
        from tkinter.scrolledtext import ScrolledText
        self.window, self.dialog, self.message = window, filedialog, messagebox
        self.root = self.folder = self.plan = None
        self.results = queue.Queue()
        self.buttons, self.busy, self.notes = {}, False, []
        window.title("Core Desk")
        canvas, ink, muted = "#f4f6fa", "#172b44", "#465c73"
        window.configure(bg=canvas)
        window.geometry("820x540")
        window.columnconfigure(0, weight=1)
        window.rowconfigure(2, weight=1)
        font = "Malgun Gothic" if sys.platform == "win32" else "Noto Sans CJK KR"
        self.font = (font, 10)
        style = ttk.Style(window)
        style.theme_use("clam")
        style.configure("TButton", padding=(10, 4), background="white", foreground=ink,
                        font=self.font, bordercolor="#bdc9d8", relief="flat")
        style.map("TButton", background=[("disabled", "#edf1f6"), ("pressed", "#d2e2fc"),
                                         ("active", "#e5f0ff")], foreground=[("disabled", "#5c6b80")],
                  bordercolor=[("focus", "#1756ad")])
        style.configure("Main.TButton", background="#174fab", foreground="white", focuscolor="white")
        style.map("Main.TButton", background=[("disabled", "#dde5ed"), ("pressed", "#0d3476"),
                                              ("active", "#2463c4")])
        style.configure("TNotebook", background=canvas, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(12, 5), font=self.font, background="#e6ebf2",
                        foreground=muted)
        style.map("TNotebook.Tab", background=[("selected", "white")],
                  foreground=[("selected", "#134c9c")])
        header = tk.Frame(window, bg="white", padx=12, pady=8)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        tk.Label(header, text="Core Desk", bg="white", fg=ink,
                 font=(font, 14, "bold")).grid(row=0, column=0)
        self.project = tk.Label(header, text="프로젝트를 선택하세요", bg="white", fg=muted,
                                font=self.font, anchor="w", width=12)
        self.project.grid(row=0, column=1, sticky="ew", padx=12)
        self.button(header, "open", "프로젝트 열기", self.choose_project).grid(row=0, column=2)
        tools = tk.Frame(window, bg=canvas)
        tools.grid(row=1, column=0, sticky="ew", padx=12, pady=8)
        tools.columnconfigure(1, weight=1)
        checks = tk.Frame(tools, bg=canvas)
        checks.grid(row=0, column=0, sticky="w")
        files = tk.Frame(tools, bg=canvas)
        files.grid(row=0, column=2, sticky="e")
        self.button(checks, "diagnose", "진단", lambda: self.start("diagnose")).pack(side="left")
        self.button(checks, "verify", "커밋 검증", lambda: self.start("verify")).pack(side="left", padx=(4, 0))
        self.button(files, "backup", "선택 백업", self.backup).pack(side="left")
        self.button(files, "preview", "복구 미리보기", self.preview).pack(side="left", padx=4)
        self.button(files, "restore", "복구 실행", self.restore).pack(side="left")
        self.tabs = ttk.Notebook(window)
        self.tabs.grid(row=2, column=0, sticky="nsew", padx=12)
        def panel(title):
            box = ScrolledText(self.tabs, font=self.font, width=42, height=6, wrap="word",
                               bg="white", fg=ink, padx=12, pady=10, spacing3=4,
                               relief="flat", state="disabled", takefocus=True)
            self.tabs.add(box.frame, text=title)
            return box
        self.output = panel("작업 결과")
        self.insights = panel("다음 점검")
        self.write(self.output, ["프로젝트 열기  ·  Ctrl+O", "신뢰하는 Git 폴더를 열면 진단이 시작됩니다. 작업 중에는 편집을 멈춰 주세요.", "",
            "진단  ·  F5     작업 파일과 스테이징의 삭제·축소를 확인합니다.",
            "커밋 검증     최근 커밋과 첫 부모를 비교합니다.", "",
            "선택 백업으로 파일을 보관하세요. 신뢰하는 백업을 미리 보고 누락 파일만 복구할 수 있습니다."])
        self.write(self.insights, ["기록을 연결하면 이후 진단과 검증 결과를 이 PC에 요약합니다.",
            "동일한 검사를 여러 번 눌러도 반복 문제로 집계하지 않습니다. 자동 전송하지 않습니다."])
        bottom = tk.Frame(window, bg=canvas)
        bottom.grid(row=3, column=0, sticky="ew", padx=12, pady=8)
        self.state = tk.Label(bottom, text="대기", font=(font, 10, "bold"), fg=ink, bg=canvas)
        self.state.pack(side="left")
        self.progress = ttk.Progressbar(bottom, mode="indeterminate", length=72)
        records = tk.Frame(bottom, bg=canvas)
        records.pack(side="right")
        self.storage = tk.Label(records, text="기록 꺼짐", font=self.font, fg=muted, bg=canvas)
        self.storage.pack(side="left", padx=(0, 8))
        self.button(records, "folder", "기록 연결", self.connect).pack(side="left")
        self.button(records, "copy", "요약 복사", self.copy).pack(side="left", padx=(4, 0))
        # Allow space for both groups, long status and a busy indicator at the current font scale.
        window.update_idletasks()
        window.minsize(max(580, tools.winfo_reqwidth() + 40, header.winfo_reqwidth(),
                           records.winfo_reqwidth() + self.progress.winfo_reqwidth()
                           + self.buttons["preview"].winfo_reqwidth() * 2 + 64),
                       max(380, window.winfo_reqheight()))
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Control-o>", lambda e: self.buttons["open"].invoke())
        window.bind("<F5>", lambda e: self.buttons["diagnose"].invoke())
        self.refresh()

    def button(self, parent, name, label, command):
        from tkinter import ttk
        button = ttk.Button(parent, text=label, width=-4, command=command)
        self.buttons[name] = button
        return button

    def write(self, widget, lines):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", "\n".join(lines))
        widget.configure(state="disabled")

    def refresh(self):
        for name, button in self.buttons.items():
            active = (not self.busy and (name == "open" or self.root is not None)
                      and (name != "restore" or self.plan is not None)
                      and (name != "copy" or bool(self.notes)))
            button.configure(state="normal" if active else "disabled")
        primary = "open" if self.root is None else "diagnose"
        for name in ("open", "diagnose"):
            self.buttons[name].configure(style="Main.TButton" if name == primary else "TButton")
        self.buttons["folder"].configure(text="연결 해제" if self.folder else "기록 연결")
        self.storage.configure(text="기록 켜짐" if self.folder else "기록 꺼짐")

    def choose_project(self):
        selected = self.dialog.askdirectory(title="신뢰하는 Git 프로젝트의 최상위 폴더", mustexist=True)
        if selected:
            self.root, self.folder, self.plan, self.notes = Path(selected).resolve(), None, None, []
            self.project.configure(text=self.root.name)
            self.write(self.insights, ["이 프로젝트의 비공개 기록 폴더를 연결하세요."])
            self.start("diagnose")

    def connect(self):
        if self.folder:
            self.folder, self.plan, self.notes = None, None, []
            self.write(self.insights, ["연결을 해제했습니다. 저장된 기록은 삭제되지 않습니다."])
            self.refresh()
            return
        chosen = self.dialog.askdirectory(title="프로젝트 밖의 비공개 로컬 기록 폴더", mustexist=True)
        if chosen:
            self.folder = Path(chosen).resolve()
            self.start("history")

    def backup(self):
        selected = self.dialog.askopenfilenames(title="백업할 작업 파일 선택", initialdir=self.root)
        if not selected:
            return
        try:
            paths = [Path(p).relative_to(self.root).as_posix() for p in selected]
        except ValueError:
            self.message.showwarning("파일 선택", "현재 프로젝트 안의 파일만 선택하세요.")
            return
        target = self.dialog.askdirectory(title="프로젝트 밖의 비공개 백업 폴더", mustexist=True)
        if target:
            self.start("backup", (Path(target), paths))

    def preview(self):
        path = self.dialog.askopenfilename(title="신뢰하는 백업의 backup.json 선택",
                                            filetypes=[("백업 기록", "backup.json")])
        if path:
            self.start("preview", Path(path))

    def restore(self):
        if self.plan and self.message.askokcancel("누락 파일 복구",
                f'{self.root}\n\n미리보기의 누락 파일 {len(self.plan[1]["missing"])}개를 복구합니다.'):
            self.start("restore", self.plan)

    def start(self, action, data=None):
        if self.busy:
            return
        self.plan, self.busy = None, True
        self.refresh()
        self.tabs.select(0)
        self.write(self.output, [str(self.root), "작업 중…"])
        self.progress.pack(side="left", after=self.state, padx=8)
        self.progress.start(15)
        root, folder = self.root, self.folder
        self.started = time.monotonic()
        def run():
            self.results.put(run_action(action, root, folder, data))
        Thread(target=run, daemon=False).start()
        self.poll(action)

    def poll(self, action):
        try:
            status, lines, plan, summary = self.results.get_nowait()
        except queue.Empty:
            self.state.configure(text=f"진행 중   {time.monotonic()-self.started:.1f}초")
            self.window.after(120, self.poll, action)
            return
        self.busy, self.plan = False, plan
        self.progress.stop()
        self.progress.pack_forget()
        self.state.configure(text=f"{STATES[status]}   {time.monotonic()-self.started:.1f}초")
        self.write(self.output, [str(self.root), "", STATES[status], *lines])
        if action == "history":
            if summary is None:
                self.folder = None
            else:
                self.tabs.select(1)
        if summary is not None:
            self.notes = recommendations(summary)
            self.write(self.insights, [f'최근 관측 {summary["observations"]}건  ·  로컬 전용',
                "같은 조건에서 동일한 문제가 서로 다른 두 커밋 이상에 나타나면 반복으로 표시합니다.",
                "다음 작업의 점검 후보입니다. 원인이나 해결을 확정하지 않습니다.", "",
                *(self.notes or ["아직 기록이 없습니다. 다음 진단부터 수집합니다."])])
        self.refresh()

    def copy(self):
        self.window.clipboard_clear()
        self.window.clipboard_append("\n".join(self.notes))
        self.state.configure(text="요약 복사됨")

    def close(self):
        if self.busy:
            self.message.showinfo("작업 진행 중", "파일을 보호하기 위해 작업이 끝난 뒤 닫아 주세요.")
        else:
            self.window.destroy()


if __name__ == "__main__":
    import tkinter as tk
    app = tk.Tk()
    Desk(app)
    app.mainloop()
