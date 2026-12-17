"""Window picker. Titles are enumerated here only, never included in model setup."""

from .app import CARD, GREEN, INK, MUTED, PAPER
from .windows import Windows


def choose(panel):
    d, t, tk = panel.d, panel.t, panel.tk
    if d.running or d.pending_start or d.settings_window or d.voice_busy:
        return
    api = Windows()
    items = api.choices()
    w = d.settings_window = tk.Toplevel(panel.win)
    w.title(t("Share with Lowgear", "选择共享范围"))
    w.configure(bg=CARD,padx=18,pady=16)
    w.transient(panel.win)
    w.attributes("-topmost", True)
    w.resizable(False,False)
    def close():
        w.destroy()
        d.settings_window = None

    def apply(selected):
        d.selection = tuple(selected)
        close()
        panel.pick("background" if selected else "dry-run")
        panel.fit()

    def update(_=None):
        selected = [items[i] for i in listing.curselection()]
        n = len(selected)
        action.configure(state="normal" if 0<n<3 else "disabled",
                         text=t("Use selection", "使用所选窗口") + f"  ({n}/2)")
        status.configure(text=t("Both windows will be shared.", "两个所选窗口均会共享。") if n==2 else
                         t("Choose up to two windows.", "最多可选择两个窗口。") if n>2 else
                         t("Other windows stay out of the capture.", "其他窗口不会被截取。"))

    panel.label(w,t("Choose what Lowgear can see","选择 Lowgear 可以看到的窗口"),15,bold=True).pack(fill="x")
    panel.label(w,t("Pick one window for a private task, or two to work across apps. Include only windows you trust.",
                    "单应用任务选一个窗口。跨应用任务选两个。请避免选中包含敏感信息的窗口。"),
                10,MUTED,wraplength=425,justify="left").pack(fill="x",pady=(5,14))
    listing = tk.Listbox(w,selectmode="multiple",exportselection=False,width=49,height=10,bg="white",fg=INK,
                         font=(panel.font,-14),relief="flat",highlightthickness=1,
                         selectbackground=GREEN,selectforeground="white",activestyle="none")
    listing.pack(fill="x")
    for n, item in enumerate(items):
        listing.insert("end","  "+item.title[:58])
        if any(ref.identity==item.identity for ref in d.selection):
            listing.selection_set(n)
    listing.bind("<<ListboxSelect>>",update)
    status = panel.label(w,fg=GREEN)
    status.pack(fill="x",pady=10)
    row = panel.frame(w)
    row.pack(fill="x")
    panel.button(row,t("Entire display","整个主屏"),lambda:apply([]),PAPER).pack(side="left")
    action = panel.button(row,"",lambda:apply([items[i] for i in listing.curselection()]),GREEN,"white")
    action.pack(side="right")
    panel.button(row,t("Cancel","取消"),close).pack(side="right",padx=5)
    w.bind("<Escape>",lambda _:close())
    w.protocol("WM_DELETE_WINDOW",close)
    w.grab_set()
    update()
