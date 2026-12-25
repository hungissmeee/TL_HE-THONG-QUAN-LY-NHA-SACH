import { useMemo } from "react";

const labels = {
  categories: "Danh mục", publisher: "Nhà xuất bản", brand: "Thương hiệu",
  genres: "Thể loại", authors: "Tác giả",
};
type Field = keyof typeof labels;
export type ProductTags = Partial<Record<Field,string>>;
type Product = Partial<Record<Field,string[] | string | null>>;
const fields = Object.keys(labels) as Field[];

function values(product: Product, field: Field) {
  const value = product[field];
  return Array.isArray(value) ? value : value ? [value] : [];
}

export function matchesTags(product: Product, tags: ProductTags) {
  return fields.every(key => !tags[key] || values(product,key).includes(tags[key]!));
}

export function ProductTagFilters({products, tags, onChange, withBookDetails = false, kind = ""}: {
  products: Product[]; tags: ProductTags; onChange: (next: ProductTags) => void;
  withBookDetails?: boolean; kind?: string;
}) {
  const choices = useMemo(() => fields.map(field => ({
    field, options: [...new Set(products.flatMap(p => values(p,field)))].sort((a,b)=>a.localeCompare(b,"vi")),
  })), [products]);

  function select(field: Field, value: string) {
    // Một sản phẩm có thể có nhiều danh mục sách. Thương hiệu chỉ dành cho hàng khác.
    if (field === "brand" && value) onChange({brand:value});
    else onChange({...tags, ...(value ? {brand:""} : {}), [field]:value});
  }

  return <>{choices.map(({field,options}) => {
    if (!withBookDetails && (field === "genres" || field === "authors")) return null;
    if (kind && (field === "brand" ? kind !== "Sản phẩm khác" : kind !== "Sách")) return null;
    const value = tags[field] ?? "";
    return <select key={field} aria-label={labels[field]} value={value} onChange={e=>select(field,e.target.value)}>
      <option value="">Tất cả {labels[field].toLowerCase()}</option>
      {value && !options.includes(value) && <option>{value}</option>}
      {options.map(name => <option key={name}>{name}</option>)}
    </select>;
  })}</>;
}
