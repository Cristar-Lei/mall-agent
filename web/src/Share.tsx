import drawCard from "./shareCard";
import { useEffect, useMemo, useRef, useState } from "react";
import { Download, Link2, MessagesSquare, QrCode, X, Copy, Check, ShoppingBag } from "lucide-react";
import { QRCodeCanvas } from "qrcode.react";
import { deflateSync, inflateSync, strToU8, strFromU8 } from "fflate";

export type Line = [string, string];
function encode(lines: Line[]) {
  const data = strToU8(JSON.stringify(lines));
  if (data.length > 64000) return "";
  const payload = btoa(String.fromCharCode(...deflateSync(data)))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replace(/=+$/, "");
  return location.origin + location.pathname + "#share=" + payload;
}
function decode(): Line[] {
  try {
    const value = location.hash.slice(7);
    if (value.length > 90000) return [];
    const bytes = Uint8Array.from(atob(value.replaceAll("-", "+").replaceAll("_", "/")), (c) =>
      c.charCodeAt(0),
    );
    const data = JSON.parse(strFromU8(inflateSync(bytes, { out: new Uint8Array(64001) })));
    if (
      Array.isArray(data) &&
      data.every(
        (l) =>
          Array.isArray(l) &&
          l.length === 2 &&
          ["我", "恩静", "智选助手"].includes(l[0]) &&
          typeof l[1] === "string",
      )
    )
      return data;
  } catch {
    return [];
  }
  return [];
}
export function SharedView() {
  const [lines] = useState(decode);
  return (
    <div className="min-h-dvh bg-slate-50 px-4 py-8">
      <main className="mx-auto max-w-2xl rounded-3xl p-6 shadow-sm">
        <h1 className="flex gap-2 items-center">
          <ShoppingBag className="text-blue-600" />
          智选 Agent · 会话分享
        </h1>
        {lines.length === 0 && <p className="my-8">分享链接不完整，无法查看内容。</p>}
        {lines.map(([role, text], i) => (
          <div key={i} className="mt-6">
            <strong className="text-blue-600">{role}</strong>
            <p className="mt-2 whitespace-pre-wrap">{text}</p>
          </div>
        ))}
      </main>
    </div>
  );
}
function DownloadPreview({
  wechat,
  lines,
  link,
}: {
  wechat: boolean;
  lines: Line[];
  link: string;
}) {
  const qr = useRef<HTMLCanvasElement>(null);
  const [image, setImage] = useState("");
  const [error, setError] = useState(false);
  useEffect(() => {
    let cancelled = false;
    async function render() {
      try {
        const canvas = wechat ? await drawCard(lines, qr.current) : qr.current!;
        if (!cancelled) setImage(canvas.toDataURL("image/png"));
      } catch {
        if (!cancelled) setError(true);
      }
    }
    render();
    return () => {
      cancelled = true;
    };
  }, [wechat, lines, link]);
  const name = wechat ? "微信分享卡片" : "会话二维码";
  return (
    <>
      {link && (
        <QRCodeCanvas
          className="hidden"
          ref={qr}
          size={768}
          level="M"
          marginSize={4}
          value={link}
        />
      )}
      {error ? (
        <p role="alert">图片生成失败，请复制链接分享。</p>
      ) : image ? (
        <>
          <img
            className="mx-auto max-h-[51dvh] rounded-xl shadow-md"
            style={{ width: "auto", maxWidth: wechat ? "100%" : "72%" }}
            src={image}
            alt={name}
          />
          <p className="text-center">
            {wechat ? "长按或下载卡片，发送给微信好友。" : "扫码查看选中的会话内容。"}
          </p>
          <a
            className="primary flex items-center gap-2"
            href={image}
            download={`智选Agent-${name}.png`}
          >
            <Download size={18} />
            {wechat ? "下载分享卡片" : "下载二维码"}
          </a>
        </>
      ) : (
        <p>正在生成{name}…</p>
      )}
    </>
  );
}
export default function Share({ lines, close }: { lines: Line[]; close: () => void }) {
  const [chosen, set] = useState<number[]>([]),
    [mode, show] = useState(""),
    [copied, copyState] = useState("");
  const selected = useMemo(() => lines.filter((_, i) => chosen.includes(i)), [lines, chosen]);
  const link = mode ? encode(selected) : "";
  const qr = link && link.length < 2200;
  async function shareToPhone() {
    try {
      await navigator.share({ title: "智选 Agent · 会话分享", url: link });
    } catch (error) {
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        await copy();
      }
    }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      copyState("已复制");
    } catch {
      copyState("请选中链接手动复制");
    }
  }
  return (
    <>
      <div className="overflow-y-auto flex-1">
        <div className="wrap py-5">
          {lines.map(([role, text], i) => (
            <label key={i} className={"share-line " + (chosen.includes(i) ? "picked" : "")}>
              <input
                type="checkbox"
                checked={chosen.includes(i)}
                onChange={() =>
                  set(chosen.includes(i) ? chosen.filter((k) => k !== i) : [...chosen, i])
                }
              />
              <div>
                <strong className={role === "我" ? "text-blue-600" : ""}>{role}</strong>
                <p className="whitespace-pre-wrap mt-1">{text}</p>
              </div>
            </label>
          ))}
        </div>
      </div>
      <div className="share-bar">
        <div className="flex items-center justify-between mb-4">
          <label className="flex gap-2 items-center cursor-pointer">
            <input
              type="checkbox"
              checked={chosen.length === lines.length}
              onChange={(e) => set(e.target.checked ? lines.map((_, i) => i) : [])}
            />
            全选 · 已选 {chosen.length} 条
          </label>
          <button onClick={close}>
            <X size={16} />
            取消
          </button>
        </div>
        <div className="flex gap-2 flex-wrap">
          {["分享到微信", "链接分享", "生成二维码"].map((name, i) => {
            const Icon = [MessagesSquare, Link2, QrCode][i];
            return (
              <button
                key={name}
                className="outline-action"
                disabled={!chosen.length}
                onClick={() => {
                  show(name);
                  copyState("");
                }}
              >
                <Icon size={16} />
                {name}
              </button>
            );
          })}
        </div>
      </div>
      {mode && (
        <div className="overlay" onClick={() => show("")}>
          <div
            className="dialog"
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <h2>
              {mode}
              <button aria-label="关闭" onClick={() => show("")}>
                <X />
              </button>
            </h2>
            {mode === "分享到微信" && (
              <DownloadPreview wechat lines={selected} link={qr ? link : ""} />
            )}
            {mode === "生成二维码" && qr && (
              <DownloadPreview wechat={false} lines={selected} link={link} />
            )}
            {!link ? (
              <p>内容过长，请减少勾选的消息后生成链接。</p>
            ) : (
              <>
                {mode !== "链接分享" && !qr && (
                  <p>内容过长，无法生成二维码。请复制链接或减少勾选的消息。</p>
                )}
                <p>
                  链接包含选中的 {chosen.length}{" "}
                  条消息，任何持有链接的人都可查看。删除原会话不会使分享失效。
                </p>
                {(mode === "链接分享" || !qr || copied.startsWith("请")) && (
                  <input
                    aria-label="分享链接"
                    className="w-full rounded-xl bg-slate-100 p-3"
                    readOnly
                    value={link}
                    onFocus={(e) => e.target.select()}
                  />
                )}
                <button
                  className={mode === "链接分享" ? "primary" : "outline-action mx-auto"}
                  onClick={copy}
                >
                  {copied === "已复制" ? <Check /> : <Copy />}
                  {copied || "复制链接"}
                </button>
                {mode === "分享到微信" && typeof navigator.share === "function" && (
                  <button className="outline-action mx-auto mt-3" onClick={shareToPhone}>
                    打开系统分享，选择微信
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
