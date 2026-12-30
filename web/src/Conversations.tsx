import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  Archive,
  ArchiveRestore,
  ChevronRight,
  Ellipsis,
  FolderInput,
  Folder,
  FolderPlus,
  Check,
  ChevronDown,
  FolderOpen,
  ListChecks,
  MessageSquare,
  Pencil,
  Pin,
  Share2,
  Trash2,
  X,
} from "lucide-react";

export type Chat = {
  name: string;
  title: string;
  ask: string;
  analysis?: string;
  answer: string;
  nextQuestions?: string[];
  type: number;
  archived?: boolean;
  pinned?: boolean;
  group?: string;
  removed?: boolean;
  renamed?: boolean;
};
export type ChatPage = "归档" | "文件夹";
interface Options {
  chats: Chat[];
  active: number;
  page: ChatPage | null;
  patch: (ids: number[], fields: Partial<Chat>) => void;
  remove: (ids: number[]) => void;
  showPage: (page: ChatPage) => void;
  choose: (i: number, keepPanel?: boolean) => void;
  share: (i: number) => void;
}
function DeletePrompt({
  anchor,
  title,
  description,
  cancel,
  confirm,
}: {
  anchor: HTMLElement;
  title: string;
  description: string;
  cancel: () => void;
  confirm: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const box = ref.current!;
    box.showModal();
    function place() {
      const rect = anchor.getBoundingClientRect();
      const { offsetWidth: w, offsetHeight: h } = box;
      const center = rect.top + rect.height / 2;
      const side =
        rect.right + w + 22 <= innerWidth ? "right" : rect.left >= w + 22 ? "left" : "center";
      const top =
        side === "center"
          ? (innerHeight - h) / 2
          : Math.max(10, Math.min(center - h / 2, innerHeight - h - 10));
      box.dataset.side = side;
      box.style.left = `${side === "right" ? rect.right + 10 : side === "left" ? rect.left - w - 10 : (innerWidth - w) / 2}px`;
      box.style.top = `${top}px`;
      box.style.setProperty("--arrow", `${Math.max(22, Math.min(center - top, h - 22))}px`);
    }
    place();
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("resize", place);
      box.close();
    };
  }, [anchor]);
  return (
    <dialog
      ref={ref}
      className="delete-prompt"
      aria-labelledby="delete-title"
      aria-describedby="delete-description"
      onCancel={cancel}
      onClick={(e) => {
        if (e.target === e.currentTarget) cancel();
      }}
    >
      <div>
        <h2 id="delete-title" className="break-all">
          {title}
        </h2>
        <p id="delete-description">{description}</p>
        <div className="flex justify-end gap-3">
          <button onClick={cancel}>取消</button>
          <button onClick={confirm}>删除</button>
        </div>
      </div>
    </dialog>
  );
}

export default function useConversations({
  chats,
  active,
  page,
  patch,
  remove,
  showPage,
  choose,
  share,
}: Options) {
  const [menu, setMenu] = useState<{
    id: number;
    x: number;
    y: number;
    anchor: HTMLElement;
  } | null>(null);
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const [batchIds, setBatch] = useState<number[] | null>(null);
  const [expanded, expand] = useState<string[]>([]);
  const [created, create] = useState<string[]>([]);
  const [more, setMore] = useState(false);
  const [submenu, showSub] = useState(false);
  const [target, setTarget] = useState<number[]>([]),
    [dialog, open] = useState(""),
    [value, edit] = useState(""),
    [folder, setFolder] = useState(""),
    [checks, check] = useState<number[]>([]);
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") {
        if (dialog) open("");
        else if (menu) setMenu(null);
        else setBatch(null);
      }
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [dialog, menu]);
  useEffect(() => {
    check([]);
  }, [page, folder]);
  const ids = chats.map((_, i) => i).filter((i) => !chats[i].removed);
  const recent = ids
    .filter((i) => !chats[i].archived)
    .sort((a, b) => Number(!!chats[b].pinned) - Number(!!chats[a].pinned));
  const archived = ids.filter((i) => chats[i].archived);
  const groups = [
    ...new Set([...created, ...ids.map((i) => chats[i].group || "").filter(Boolean)]),
  ];
  const ungrouped = recent.filter((i) => !chats[i].group);
  const selected = recent.filter((i) => batchIds?.includes(i));
  const limited = ungrouped.length > 5 && !more;
  const visible = limited ? ungrouped.slice(0, 5) : ungrouped;
  function assign(items: number[], name: string) {
    manage(items, { group: name });
    if (name) {
      create((prev) => (prev.includes(name) ? prev : [...prev, name]));
      expand((prev) => (prev.includes(name) ? prev : [...prev, name]));
    }
    if (page === "文件夹") setFolder(name);
  }
  function checkbox(items: number[], label: string) {
    const count = items.filter((i) => selected.includes(i)).length;
    return (
      <input
        type="checkbox"
        aria-label={label}
        disabled={!items.length}
        checked={!!count && count === items.length}
        ref={(node) => {
          if (node) node.indeterminate = !!count && count < items.length;
        }}
        onChange={(e) =>
          setBatch(
            e.target.checked
              ? [...new Set([...selected, ...items])]
              : selected.filter((i) => !items.includes(i)),
          )
        }
      />
    );
  }
  const shown =
    page === "归档"
      ? archived
      : page === "文件夹"
        ? recent.filter((i) => (chats[i].group || "") === folder)
        : recent;
  const checked = shown.filter((i) => checks.includes(i));
  function prompt(name: string, items: number[], text = "") {
    setTarget(items);
    edit(text);
    open(name);
  }
  function requestDelete(items: number[], element: HTMLElement, clear = false) {
    setAnchor(element);
    prompt(clear ? "清空归档" : "永久删除", items);
  }
  function deleteGroup(name: string) {
    // Remove archived references too, without changing the archive status.
    patch(
      ids.filter((i) => chats[i].group === name),
      { group: "" },
    );
    create(created.filter((g) => g !== name));
    expand(expanded.filter((g) => g !== name));
    if (folder === name) setFolder("");
    if (target.length) setMore(true);
    open("");
  }
  function manage(items: number[], fields: Partial<Chat>) {
    patch(items, fields);
    check([]);
  }
  function thread(i: number) {
    if (batchIds)
      return (
        <label key={i} className={"batch-row " + (selected.includes(i) ? "chosen-row" : "")}>
          {checkbox([i], chats[i].name)}
          <span className="truncate">{chats[i].name}</span>
        </label>
      );
    const c = chats[i];
    return (
      <div key={i} className={"thread-wrap " + (menu?.id === i ? "opened" : "")}>
        <button
          title={c.name}
          className={
            "thread " +
            (i === active ? "active" : "") +
            (dialog === "永久删除" && target.includes(i) ? " deleting" : "")
          }
          onClick={() => choose(i)}
        >
          {c.pinned ? <Pin /> : <MessageSquare />}
          <span className="truncate">{c.name}</span>
          {i === active && <em />}
        </button>
        <button
          aria-label={`${c.name} 更多操作`}
          className="dots"
          onClick={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            showSub(false);
            setMenu({
              id: i,
              anchor: e.currentTarget.parentElement!,
              x: Math.max(6, Math.min(r.right + 5, innerWidth - 208)),
              y: Math.max(6, Math.min(r.top, innerHeight - 394)),
            });
          }}
        >
          <Ellipsis />
        </button>
      </div>
    );
  }
  const list = (
    <div
      className="overflow-y-auto min-h-0 conversation-list"
      onScroll={() => setMenu(null)}
    >
      {batchIds && (
        <label className="batch-row batch-heading">{checkbox(ungrouped, "选择最近会话")}最近</label>
      )}
      {visible.map(thread)}
      {!ungrouped.length && <div className="px-4 py-2 opacity-65 text-sm">暂无最近会话</div>}
      {ungrouped.length > 5 && (
        <button className="more-chats" onClick={() => setMore(!more)}>
          {limited ? `查看更多 (${ungrouped.length - 5})` : "收起"}
        </button>
      )}
      {(!batchIds || groups.length > 0) && (
        <div className="group-heading flex items-center justify-between">
          分组
          {!batchIds && (
            <button title="新建分组" onClick={() => prompt("新建分组", [])}>
              <FolderPlus />
            </button>
          )}
        </div>
      )}
      {groups.map((name) => {
        const members = recent.filter((i) => chats[i].group === name);
        const opened = expanded.includes(name);
        return (
          <div key={name}>
            <div className="group-row">
              {batchIds && checkbox(members, `选择分组 ${name}`)}
              <button
                title={name}
                aria-expanded={opened}
                onClick={() =>
                  expand(opened ? expanded.filter((g) => g !== name) : [...expanded, name])
                }
              >
                <Folder />
                <span className="truncate">{name}</span>
                {opened ? (
                  <ChevronDown className="ml-auto" />
                ) : (
                  <ChevronRight className="ml-auto" />
                )}
              </button>
              {!batchIds && (
                <button
                  className="delete-group"
                  title={`删除分组「${name}」`}
                  onClick={(e) => {
                    setAnchor(e.currentTarget.parentElement!);
                    prompt("删除分组", members, name);
                  }}
                >
                  <Trash2 />
                </button>
              )}
            </div>
            {opened && (
              <div className="pl-3">
                {members.length ? (
                  members.map(thread)
                ) : (
                  <div className="text-xs px-4 py-2 opacity-70">暂无会话</div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
  const batch = batchIds && (
    <>
      {list}
      <div className="batch-footer">
        <div className="flex items-center justify-between">
          <label className="flex items-center gap-2 cursor-pointer">
            {checkbox(recent, "全选")}全选 ({selected.length})
          </label>
          <button aria-label="退出批量操作" onClick={() => setBatch(null)}>
            <X />
          </button>
        </div>
        <div className="batch-buttons">
          <button
            className="danger"
            disabled={!selected.length}
            onClick={(e) => requestDelete(selected, e.currentTarget.parentElement!)}
          >
            <Trash2 />
            永久删除
          </button>
          <button
            disabled={!selected.length}
            onClick={() => {
              patch(selected, { archived: true });
              setBatch(null);
            }}
          >
            <Archive />
            归档
          </button>
        </div>
      </div>
    </>
  );
  const id = menu?.id ?? 0,
    c = chats[id];
  const popup = (
    <>
      {menu && (
        <div className="thread-overlay fixed inset-0 z-20" onClick={() => setMenu(null)}>
          <div
            className="thread-menu"
            onMouseOver={(e) => {
              if ((e.target as Element).closest("button:not(.sub-active):not([aria-expanded])"))
                showSub(false);
            }}
            style={{ top: menu.y, left: menu.x }}
          >
            <div className="sheet-heading">{c.name}</div>
            <button onClick={() => patch([id], { pinned: !c.pinned })}>
              <Pin />
              {c.pinned ? "取消置顶" : "置顶"}
            </button>
            <button onClick={() => prompt("重命名", [id], c.name)}>
              <Pencil />
              重命名
            </button>
            <button onClick={() => share(id)}>
              <Share2 />
              分享任务
            </button>
            <hr />
            <button
              aria-expanded={submenu}
              className={submenu ? "sub-active" : ""}
              onMouseEnter={() => {
                if (innerWidth >= menu.x + 422) showSub(true);
              }}
              onClick={(e) => {
                e.stopPropagation();
                showSub(true);
              }}
            >
              <FolderInput />
              分组
              <ChevronRight className="ml-auto" />
            </button>
            <button
              onClick={() => {
                setFolder(c.group || "");
                showPage("文件夹");
              }}
            >
              <FolderOpen />
              打开文件夹
            </button>
            <button
              onClick={() => {
                setBatch([id]);
                if (ungrouped.indexOf(id) >= 5) setMore(true);
              }}
            >
              <ListChecks />
              批量操作
            </button>
            <hr />
            <button onClick={() => patch([id], { archived: true })}>
              <Archive />
              归档
            </button>
            <button className="danger" onClick={() => requestDelete([id], menu.anchor)}>
              <Trash2 />
              永久删除
            </button>
          </div>
          {submenu && (
            <div
              className="thread-menu group-menu"
              style={{
                left: Math.max(6, Math.min(menu.x + 198, innerWidth - 224)),
                top: Math.max(
                  6,
                  Math.min(
                    menu.y + 143,
                    innerHeight - Math.min(320, 80 + 42 * (groups.length + (c.group ? 1 : 0))),
                  ),
                ),
              }}
            >
              <button
                className="sheet-heading"
                onClick={(e) => {
                  e.stopPropagation();
                  showSub(false);
                }}
              >
                返回会话操作
              </button>
              {groups.map((name) => (
                <button key={name} title={name} onClick={() => assign([id], name)}>
                  <Folder />
                  <span className="truncate">{name}</span>
                  {c.group === name && <Check className="ml-auto" />}
                </button>
              ))}
              {c.group && (
                <button onClick={() => assign([id], "")}>
                  <FolderInput />
                  移出分组
                </button>
              )}
              {groups.length > 0 && <hr />}
              <button onClick={() => prompt("新建分组", [id])}>
                <FolderPlus />
                新建分组
              </button>
            </div>
          )}
        </div>
      )}
      {anchor && dialog === "删除分组" ? (
        <DeletePrompt
          anchor={anchor}
          title={`删除分组「${value}」？`}
          description={
            target.length
              ? `组内的 ${target.length} 个会话将移回「最近会话」，聊天记录会保留。`
              : "该分组为空，只会删除分组文件夹。"
          }
          cancel={() => open("")}
          confirm={() => deleteGroup(value)}
        />
      ) : anchor && (dialog === "永久删除" || dialog === "清空归档") ? (
        <DeletePrompt
          anchor={anchor}
          title={
            dialog === "清空归档"
              ? "清空归档？"
              : target.length === 1
                ? "永久删除该任务？"
                : `永久删除这 ${target.length} 个任务？`
          }
          description={`永久删除后，${dialog === "清空归档" ? `归档中的 ${target.length} 个任务` : target.length === 1 ? "该任务" : "所选任务"}及其会话记录将被移除，且无法恢复。`}
          cancel={() => open("")}
          confirm={() => {
            remove(target);
            setBatch(null);
            check([]);
            open("");
          }}
        />
      ) : (
        dialog && (
          <div className="overlay" onClick={() => open("")}>
            <div role="dialog" className="dialog" onClick={(e) => e.stopPropagation()}>
              <h2>
                {dialog}
                <button aria-label="关闭" onClick={() => open("")}>
                  <X />
                </button>
              </h2>

              {dialog === "分组" && (
                <div className="flex flex-wrap gap-2 my-3">
                  {["", ...groups].map((g) => (
                    <button className="outline-action" key={g} onClick={() => edit(g)}>
                      {g || "未分组"}
                    </button>
                  ))}
                </div>
              )}
              <input
                autoFocus
                aria-label={dialog}
                className="w-full border border-slate-200 p-3 rounded-xl"
                maxLength={50}
                placeholder={dialog === "重命名" ? "输入会话名称" : "输入分组名称"}
                value={value}
                onChange={(e) => edit(e.target.value)}
              />
              <div className="flex justify-end gap-3 mt-5">
                <button className="outline-action" onClick={() => open("")}>
                  取消
                </button>
                <button
                  className="rounded-full text-white hover:text-white px-5 py-2 bg-blue-600"
                  disabled={(dialog === "重命名" || dialog === "新建分组") && !value.trim()}
                  onClick={() => {
                    if (dialog === "重命名")
                      patch(target, { name: value.trim(), title: value.trim(), renamed: true });
                    else if (dialog === "分组" || dialog === "新建分组") {
                      assign(target, value.trim());
                    }
                    open("");
                  }}
                >
                  保存
                </button>
              </div>
            </div>
          </div>
        )
      )}
    </>
  );
  const archive = page === "归档";
  const content = page && (
    <>
      {page === "文件夹" && (
        <select
          aria-label="选择文件夹"
          className="w-full p-3 mb-3 rounded-xl border border-slate-200 bg-white"
          value={folder}
          onChange={(e) => setFolder(e.target.value)}
        >
          {["", ...new Set([...groups, folder])].map((g) => (
            <option value={g} key={g}>
              {g || "未分组"}
            </option>
          ))}
        </select>
      )}
      {shown.length ? (
        <>
          <div className="flex items-center gap-3 mb-4 text-sm">
            <label className="flex gap-2 items-center cursor-pointer">
              <input
                type="checkbox"
                checked={shown.length === checked.length}
                onChange={(e) => check(e.target.checked ? shown : [])}
              />
              全选 ({checked.length})
            </label>
            {archive && (
              <button
                className="ml-auto danger"
                onClick={(e) => requestDelete(shown, e.currentTarget, true)}
              >
                清空
              </button>
            )}
          </div>
          {shown.map((i) => (
            <section key={i} className={checks.includes(i) ? "order-checked" : ""}>
              <div className="flex gap-3 items-center">
                <input
                  type="checkbox"
                  aria-label={`选择${chats[i].name}`}
                  checked={checks.includes(i)}
                  onChange={() =>
                    check(checks.includes(i) ? checked.filter((j) => j !== i) : [...checked, i])
                  }
                />
                <button
                  className={"min-w-0 flex-1 text-left " + (active === i ? "text-blue-600" : "")}
                  onClick={() => choose(i, true)}
                >
                  <span className="truncate font-semibold">{chats[i].name}</span>
                  <ChevronRight size={15} className="ml-auto" />
                </button>
              </div>
              <div className="flex gap-4 mt-4 items-center">
                <span className="truncate mr-auto text-slate-500">
                  {chats[i].group || "未分组"}
                </span>
                <button onClick={() => manage([i], { archived: !archive })}>
                  {archive ? <ArchiveRestore size={15} /> : <Archive size={15} />}
                  {archive ? "恢复" : "归档"}
                </button>
                <button
                  className="danger"
                  onClick={(e) => requestDelete([i], e.currentTarget.closest("section")!)}
                >
                  <Trash2 size={15} />
                  删除
                </button>
              </div>
            </section>
          ))}
        </>
      ) : (
        <div className="text-center text-slate-500 py-20">
          <Archive className="mx-auto mb-3" />
          {archive ? "暂无归档会话" : "暂无会话"}
        </div>
      )}
    </>
  );
  const actions = page && checked.length > 0 && (
    <div className="p-4 flex gap-3 justify-around bg-white border-t border-slate-200">
      {!archive && <button onClick={() => prompt("分组", checked)}>分组</button>}
      <button className="outline-action" onClick={() => manage(checked, { archived: !archive })}>
        {archive ? "恢复" : "归档"} ({checked.length})
      </button>
      <button className="danger" onClick={(e) => requestDelete(checked, e.currentTarget)}>
        删除 ({checked.length})
      </button>
    </div>
  );
  return { list, batch, popup, content, actions };
}
