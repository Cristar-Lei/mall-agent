import { useEffect, useRef } from "react";
import { ChevronRight, Heart } from "lucide-react";

import { currency, storageLabel, type UiProduct } from "./model";

export default function RecommendationRail({
  items,
  catalog,
  ariaLabel,
  favoriteIndices,
  detailOpen,
  selectedIndex,
  onInspect,
  onFavorite,
}: {
  items: UiProduct[];
  catalog: UiProduct[];
  ariaLabel: string;
  favoriteIndices: number[];
  detailOpen: boolean;
  selectedIndex: number;
  onInspect: (productIndex: number) => void;
  onFavorite: (productIndex: number) => void;
}) {
  const rail = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const container = rail.current;
    if (!container) return;
    const foundScroller = container.querySelector<HTMLDivElement>(".cards");
    if (!foundScroller) return;
    const scroller: HTMLDivElement = foundScroller;
    function moveHorizontally(event: WheelEvent) {
      if (scroller.scrollWidth <= scroller.clientWidth) return;
      if (!event.deltaY && !event.deltaX) return;
      const unit =
        event.deltaMode === 1
          ? 24
          : event.deltaMode === 2
            ? scroller.clientWidth
            : 1;
      const delta =
        Math.abs(event.deltaX) > Math.abs(event.deltaY)
          ? event.deltaX
          : event.deltaY;
      scroller.scrollLeft += delta * unit;
      event.preventDefault();
    }
    container.addEventListener("wheel", moveHorizontally, { passive: false });
    return () => container.removeEventListener("wheel", moveHorizontally);
  }, []);

  return (
    <div
      ref={rail}
      className="product-rail"
      tabIndex={0}
      aria-label={`${ariaLabel}，鼠标在卡片区域内滚动即可左右浏览`}
    >
      <div className="cards">
        {items.map((item) => {
          const productIndex = catalog.findIndex((product) => product.id === item.id);
          const favorite = favoriteIndices.includes(productIndex);
          return (
            <article
              key={item.id}
              className={
                detailOpen && productIndex >= 0 && selectedIndex === productIndex
                  ? "viewing"
                  : ""
              }
            >
              <div className="flex items-center justify-between">
                <small>{item.label}</small>
                {productIndex >= 0 && (
                  <button
                    aria-label="收藏商品"
                    aria-pressed={favorite}
                    onClick={() => onFavorite(productIndex)}
                  >
                    <Heart size={17} fill={favorite ? "#fa6578" : "none"} />
                  </button>
                )}
              </div>
              <button
                onClick={() => {
                  if (productIndex >= 0) onInspect(productIndex);
                }}
                className="product-link block w-full text-left"
                disabled={productIndex < 0}
              >
                <img src={item.image} alt={item.name} />
                <h3>{item.name}</h3>
                <div className="spec">
                  {item.cpu} · {item.gpu}
                  <br />
                  {item.memoryGb}GB · {storageLabel(item)} SSD
                </div>
                <div className="flex justify-between items-center">
                  <b>{currency(item.price)}</b>
                  <ChevronRight size={16} />
                </div>
              </button>
            </article>
          );
        })}
      </div>
    </div>
  );
}
