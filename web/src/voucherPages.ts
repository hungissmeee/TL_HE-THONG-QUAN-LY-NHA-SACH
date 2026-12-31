export type VoucherPage = { start: number; end: number };

// Measure the unscaled A4 layout once. A wrapped product name can take several
// lines. The first page has a full header and later pages have a short one.
export function measureVoucherPages(paper: HTMLElement): VoucherPage[] {
  const bounds = paper.getBoundingClientRect();
  const head = paper.querySelector("thead")!.getBoundingClientRect();
  const continuation = paper.querySelector(".voucher-folio")!.getBoundingClientRect().height;
  const footer = paper.querySelector("footer")!.getBoundingClientRect().height;
  const rows = paper.querySelectorAll("tbody tr");
  // Leave a little space for collapsed borders and printer rounding.
  const capacity = bounds.height - head.height - 6;
  let remaining = capacity - (head.top - bounds.top);
  let start = 0;
  const pages: VoucherPage[] = [];
  rows.forEach((row, index) => {
    // Keep the last item with the totals and signatures whenever possible.
    const height = row.getBoundingClientRect().height + (index === rows.length - 1 ? footer : 0);
    if (index > start && height > remaining) {
      pages.push({start, end:index});
      start = index;
      remaining = capacity - continuation;
    }
    remaining -= height;
  });
  pages.push({start, end:rows.length});
  return pages;
}
