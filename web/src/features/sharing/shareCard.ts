import type { Line } from "./Share";

// Draw at triple resolution so the exported image stays sharp in WeChat.
export default async function drawCard(lines: Line[], qr: HTMLCanvasElement | null) {
  const answer = lines.find(
    ([role, text]) =>
      ["恩静", "智选助手"].includes(role) &&
      /^为你筛选出 \d+ 款符合需求的笔记本，推荐如下：\n/.test(text),
  );
  const products = answer?.[1].split("\n").slice(1) ?? [];
  const snippets = lines.filter((line) => line !== answer).slice(0, products.length ? 1 : 2);
  const text = lines.map((line) => line[1]).join(" ");
  const title = /笔记本|RTX|拯救者|天选|暗影精灵/.test(text)
    ? "笔记本选购指南"
    : /空调|变频挂机/.test(text)
      ? "空调选购指南"
      : /订单|物流/.test(text)
        ? "订单与物流咨询"
        : "我的选购笔记";
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d")!;
  const font = (size: number, weight = 400) => {
    ctx.font = `${weight} ${size}px "PingFang SC", "Microsoft YaHei", sans-serif`;
  };
  function wrap(text: string) {
    font(14);
    const rows: string[] = [];
    let row = "";
    for (const char of text.trim()) {
      if (char === "\n" || ctx.measureText(row + char).width > 280) {
        rows.push(row);
        if (rows.length === 4) {
          rows[3] = Array.from(row).slice(0, -1).join("") + "…";
          return rows;
        }
        row = "";
      }
      if (char !== "\n") row += char;
    }
    return [...rows, row];
  }
  const quotes = snippets.map(([role, value]) => ({ role, rows: wrap(value) }));
  const footer =
    142 + quotes.reduce((h, q) => h + 49 + q.rows.length * 22, 0) + products.length * 61;
  const height = footer + 161;
  canvas.width = 1080;
  canvas.height = height * 3;
  ctx.scale(3, 3);
  function label(value: string, x: number, y: number, size: number, color: string, weight = 400) {
    font(size, weight);
    ctx.fillStyle = color;
    ctx.fillText(value, x, y);
  }
  function box(x: number, y: number, w: number, h: number, r: number, color: string) {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, r);
    ctx.fillStyle = color;
    ctx.fill();
  }
  function star(x: number, y: number, r: number) {
    ctx.beginPath();
    ctx.moveTo(x, y - r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.quadraticCurveTo(x, y, x, y + r);
    ctx.quadraticCurveTo(x, y, x - r, y);
    ctx.quadraticCurveTo(x, y, x, y - r);
    ctx.fillStyle = "#fff";
    ctx.fill();
  }
  const bg = ctx.createLinearGradient(0, 0, 330, height);
  bg.addColorStop(0, "#1846bc");
  bg.addColorStop(0.34, "#4c80ff");
  bg.addColorStop(0.64, "#adbcff");
  bg.addColorStop(1, "#def8ff");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 360, height);
  for (let i = 0; i < 12; i++) {
    ctx.beginPath();
    ctx.ellipse(341, 91, 48 + i * 9, 83 + i * 10, 0.75, 0, Math.PI * 2);
    ctx.strokeStyle = "#ffffff30";
    ctx.stroke();
  }
  star(295, 68, 28);
  star(323, 39, 10);
  star(263, 88, 7);
  box(25, 23, 24, 24, 7, "#fff");
  label("智", 30, 40, 14, "#315fea", 700);
  label("智选 Agent", 57, 40, 14, "white", 650);
  label(title, 24, 90, 27, "white", 700);
  label(`会话分享   /   已选 ${lines.length} 条消息`, 26, 114, 12, "#ecf3ff");
  box(15, 130, 330, height - 145, 19, "#fff");
  let y = 142;
  for (const quote of quotes) {
    box(34, y + 9, 4, 12, 2, "#386ff8");
    label(quote.role, 45, y + 20, 12, "#3864cf", 650);
    y += 45;
    for (const row of quote.rows) {
      label(row, 34, y, 14, "#243656");
      y += 22;
    }
    y += 4;
  }
  const productImages = [
    "/assets/products/lenovo-y7000p.webp",
    "/assets/products/asus-tuf5-pro.webp",
    "/assets/products/hp-omen-10.webp",
  ];
  const photos = await Promise.all(
    products.map(async (_, i) => {
      const img = new Image();
      img.src = productImages[i % productImages.length];
      try {
        await img.decode();
        return img;
      } catch {
        return null;
      }
    }),
  );
  products.forEach((line, i) => {
    const [name, cpu, gpu, , , price] = line.split(" · ");
    const img = photos[i];
    if (img) ctx.drawImage(img, 32, y + 6, 56, 46);
    label(name, 95, y + 24, 13, "#192c4e", 650);
    label(`${cpu} · ${gpu}`, 95, y + 43, 11, "#64758e");
    ctx.textAlign = "right";
    label(price, 327, y + 24, 13, "#ef5c36", 700);
    ctx.textAlign = "left";
    y += 61;
  });
  ctx.strokeStyle = "#d8e2f7";
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  ctx.moveTo(34, footer + 6);
  ctx.lineTo(326, footer + 6);
  ctx.stroke();
  label(qr ? "微信扫一扫" : "智选 Agent", 34, footer + 63, 17, "#1c3259", 700);
  label(qr ? "查看完整分享内容" : "节选自导购会话", 34, footer + 87, 13, "#687895");
  if (qr) {
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(qr, 205, footer + 12, 128, 128);
  }
  return canvas;
}
