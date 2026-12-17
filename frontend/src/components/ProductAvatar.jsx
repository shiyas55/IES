import React from "react";

export const PRODUCT_SVG_PRESETS = [
  { id: "book", label: "Book", bg: "bg-amber-50 border-amber-200" },
  { id: "notebook", label: "Notebook", bg: "bg-blue-50 border-blue-200" },
  { id: "uniform", label: "Uniform", bg: "bg-indigo-50 border-indigo-200" },
  { id: "pants", label: "Pants / Skirt", bg: "bg-slate-100 border-slate-300" },
  { id: "plate", label: "Plate", bg: "bg-teal-50 border-teal-200" },
  { id: "bag", label: "School Bag", bg: "bg-rose-50 border-rose-200" },
  { id: "tie", label: "Tie", bg: "bg-red-50 border-red-200" },
  { id: "belt", label: "Belt", bg: "bg-stone-100 border-stone-300" },
  { id: "stationery", label: "Stationery", bg: "bg-emerald-50 border-emerald-200" },
  { id: "bottle", label: "Bottle", bg: "bg-cyan-50 border-cyan-200" },
  { id: "shoe", label: "Shoes", bg: "bg-orange-50 border-orange-200" },
  { id: "general", label: "General", bg: "bg-slate-50 border-slate-200" },
];

export function resolveProductPreset(product = {}) {
  const img = String(product?.image_url || "").trim();
  if (img.startsWith("svg:")) {
    const key = img.slice(4).toLowerCase();
    if (PRODUCT_SVG_PRESETS.some((p) => p.id === key)) return key;
  }
  const text = `${product?.name || product?.product_name || ""} ${product?.category_name || ""} ${
    product?.product_type || ""
  }`.toLowerCase();

  if (/\b(plate|plat|tiffin|lunch|dish|bowl|tray)\b/.test(text)) return "plate";
  if (/\b(pant|pants|trouser|skirt|short|pinafore)\b/.test(text)) return "pants";
  if (/\b(uniform|shirt|frock|dress|blazer|sweater|tshirt|t-shirt|jersey)\b/.test(text) || product?.product_type === "UNIFORM")
    return "uniform";
  if (/\b(notebook|diary|register|record|copy|pad)\b/.test(text) || product?.product_type === "NOTEBOOK")
    return "notebook";
  if (/\b(book|textbook|reader|workbook|atlas|dictionary|guide)\b/.test(text) || product?.product_type === "TEXTBOOK")
    return "book";
  if (/\b(bag|backpack|satchel|pouch)\b/.test(text)) return "bag";
  if (/\b(tie|necktie)\b/.test(text)) return "tie";
  if (/\b(belt|buckle)\b/.test(text)) return "belt";
  if (/\b(bottle|flask|water)\b/.test(text)) return "bottle";
  if (/\b(shoe|shoes|sock|socks|footwear)\b/.test(text)) return "shoe";
  if (/\b(pen|pencil|eraser|scale|ruler|stationery|geometry|crayon|marker)\b/.test(text)) return "stationery";
  return "general";
}

function renderPresetSvg(preset) {
  switch (preset) {
    case "book":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <rect x="6" y="5" width="24" height="26" rx="3" fill="#F59E0B" />
          <rect x="6" y="5" width="5" height="26" rx="1.5" fill="#B45309" />
          <rect x="13" y="9" width="13" height="4" rx="1" fill="#FEF3C7" />
          <line x1="13" y1="17" x2="25" y2="17" stroke="#FEF3C7" strokeWidth="1.8" strokeLinecap="round" />
          <line x1="13" y1="21" x2="23" y2="21" stroke="#FEF3C7" strokeWidth="1.8" strokeLinecap="round" />
          <path d="M11 26h18v3H11a1.5 1.5 0 0 1 0-3z" fill="#FFFBEB" />
        </svg>
      );
    case "notebook":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <rect x="8" y="4" width="21" height="28" rx="2.5" fill="#2563EB" />
          <rect x="11" y="6" width="16" height="24" rx="1.5" fill="#EFF6FF" />
          <line x1="14.5" y1="6" x2="14.5" y2="30" stroke="#EF4444" strokeWidth="1.3" />
          <line x1="16.5" y1="12" x2="25" y2="12" stroke="#93C5FD" strokeWidth="1.5" />
          <line x1="16.5" y1="17" x2="25" y2="17" stroke="#93C5FD" strokeWidth="1.5" />
          <line x1="16.5" y1="22" x2="24" y2="22" stroke="#93C5FD" strokeWidth="1.5" />
          {[9, 14, 19, 24, 27].map((cy) => (
            <circle key={cy} cx="8" cy={cy} r="1.6" fill="#1E293B" />
          ))}
        </svg>
      );
    case "uniform":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <path
            d="M11 7l4-2h6l4 2 6 5-3.5 5-3-2V30H11.5V15l-3 2L5 12l6-5z"
            fill="#FFFFFF"
            stroke="#3B82F6"
            strokeWidth="1.6"
            strokeLinejoin="round"
          />
          <path d="M14.5 5.5L18 11l3.5-5.5" fill="none" stroke="#1D4ED8" strokeWidth="1.5" />
          <path d="M18 10l2 3.5-2 10-2-10L18 10z" fill="#1E3A8A" />
          <rect x="20.5" y="15" width="4" height="4.5" rx="0.6" fill="#DBEAFE" stroke="#60A5FA" strokeWidth="1" />
        </svg>
      );
    case "pants":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <path
            d="M10 6h16l1.8 24H21l-3-13-3 13H8.2L10 6z"
            fill="#334155"
            stroke="#0F172A"
            strokeWidth="1.4"
            strokeLinejoin="round"
          />
          <line x1="10" y1="9.5" x2="26" y2="9.5" stroke="#94A3B8" strokeWidth="1.5" />
          <rect x="16.5" y="6.8" width="3" height="3.2" rx="0.5" fill="#CBD5E1" />
        </svg>
      );
    case "plate":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <circle cx="18" cy="18" r="12.5" fill="#E2E8F0" stroke="#475569" strokeWidth="1.6" />
          <circle cx="18" cy="18" r="8.5" fill="#F8FAFC" stroke="#94A3B8" strokeWidth="1.2" />
          <path d="M11 16.5h14" stroke="#CBD5E1" strokeWidth="1.1" />
          <path d="M18 10v6.5" stroke="#CBD5E1" strokeWidth="1.1" />
          <path d="M5.5 11v14" stroke="#0F766E" strokeWidth="2" strokeLinecap="round" />
          <ellipse cx="5.5" cy="10" rx="2" ry="3.2" fill="#14B8A6" />
        </svg>
      );
    case "bag":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <path d="M14 8a4 4 0 0 1 8 0" fill="none" stroke="#9F1239" strokeWidth="2.2" />
          <rect x="8" y="9" width="20" height="21" rx="5" fill="#E11D48" />
          <rect x="10.5" y="18" width="15" height="9.5" rx="2.5" fill="#FFE4E6" />
          <line x1="11" y1="15" x2="25" y2="15" stroke="#881337" strokeWidth="2" strokeLinecap="round" />
          <circle cx="18" cy="15" r="1.6" fill="#FDE047" />
        </svg>
      );
    case "tie":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <polygon points="14,5 22,5 20,10 16,10" fill="#991B1B" />
          <polygon points="16,10 20,10 22.5,25 18,31 13.5,25" fill="#DC2626" />
          <line x1="15" y1="16" x2="21" y2="14" stroke="#FCA5A5" strokeWidth="1.5" />
          <line x1="14.5" y1="22" x2="21.5" y2="20" stroke="#FCA5A5" strokeWidth="1.5" />
        </svg>
      );
    case "belt":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <rect x="4" y="14" width="28" height="8" rx="2" fill="#44403C" />
          <rect x="12" y="12.5" width="9" height="11" rx="1.5" fill="#D4D4D8" stroke="#52525B" strokeWidth="1.5" />
          <rect x="14.5" y="15" width="4" height="6" rx="0.5" fill="#44403C" />
          <circle cx="25.5" cy="18" r="1" fill="#E7E5E4" />
          <circle cx="28.5" cy="18" r="1" fill="#E7E5E4" />
        </svg>
      );
    case "stationery":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <path d="M9 24L23 10l4 4L13 28l-5 1 1-5z" fill="#10B981" stroke="#065F46" strokeWidth="1.3" />
          <path d="M21 12l4 4" stroke="#ECFDF5" strokeWidth="1.5" />
          <rect x="10" y="7" width="6" height="18" rx="1" transform="rotate(-45 13 16)" fill="none" />
          <rect x="7" y="8" width="5" height="18" rx="1" fill="#FBBF24" stroke="#92400E" strokeWidth="1.2" />
          <line x1="7" y1="12" x2="10" y2="12" stroke="#92400E" strokeWidth="1.2" />
          <line x1="7" y1="16" x2="10" y2="16" stroke="#92400E" strokeWidth="1.2" />
          <line x1="7" y1="20" x2="10" y2="20" stroke="#92400E" strokeWidth="1.2" />
        </svg>
      );
    case "bottle":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <rect x="14.5" y="4" width="7" height="4" rx="1" fill="#0E7490" />
          <rect x="11.5" y="9" width="13" height="22" rx="4" fill="#06B6D4" stroke="#0891B2" strokeWidth="1.4" />
          <rect x="12.5" y="15" width="11" height="8" fill="#CFFAFE" />
        </svg>
      );
    case "shoe":
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <path d="M7 22c0-4 2-9 4-10l4 3c2 2 5 2 8 2 4 0 6 2 6 5v3H7v-3z" fill="#1E293B" />
          <rect x="6.5" y="25" width="23" height="3.5" rx="1.5" fill="#EA580C" />
          <line x1="15" y1="15" x2="18" y2="13" stroke="#FFFFFF" strokeWidth="1.5" strokeLinecap="round" />
          <line x1="17" y1="17" x2="20" y2="15" stroke="#FFFFFF" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
      );
    default:
      return (
        <svg viewBox="0 0 36 36" className="w-full h-full" aria-hidden="true">
          <polygon points="18,5 30,11 18,17 6,11" fill="#94A3B8" />
          <polygon points="6,11 18,17 18,31 6,25" fill="#64748B" />
          <polygon points="30,11 18,17 18,31 30,25" fill="#475569" />
        </svg>
      );
  }
}

const SIZE_CLASSES = {
  xs: "w-6 h-6 p-0.5 rounded-sm",
  sm: "w-8 h-8 p-1 rounded-sm",
  md: "w-10 h-10 p-1 rounded-md",
  lg: "w-12 h-12 p-1.5 rounded-md",
};

export default function ProductAvatar({ product, presetOverride = "", size = "sm" }) {
  const sizeCls = SIZE_CLASSES[size] || SIZE_CLASSES.sm;
  const img = String(product?.image_url || "").trim();

  if (!presetOverride && (img.startsWith("http://") || img.startsWith("https://") || img.startsWith("data:image/"))) {
    return (
      <img
        src={img}
        alt={product?.name || product?.product_name || "Product"}
        className={`${sizeCls} object-cover border border-slate-200 bg-white shrink-0`}
      />
    );
  }

  const presetKey = presetOverride || resolveProductPreset(product);
  const meta = PRODUCT_SVG_PRESETS.find((p) => p.id === presetKey) || PRODUCT_SVG_PRESETS[PRODUCT_SVG_PRESETS.length - 1];

  return (
    <div
      className={`${sizeCls} ${meta.bg} border flex items-center justify-center shrink-0`}
      title={meta.label}
    >
      {renderPresetSvg(presetKey)}
    </div>
  );
}
