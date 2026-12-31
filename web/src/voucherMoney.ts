// Stock documents store amounts to two decimal places. Work in hundredths so
// multiplying a unit price and adding tax groups never loses a fractional đồng.
export function hundredths(value: number | string): bigint {
  const decimal = typeof value === "number"
    ? value.toLocaleString("en-US", {useGrouping:false, maximumFractionDigits:2}) : value;
  const [whole, fraction = ""] = decimal.split(".");
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0").slice(0, 2)) * (whole.startsWith("-") ? -1n : 1n);
}

const digits = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"];
const units = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ", "tỷ tỷ", "nghìn tỷ tỷ", "triệu tỷ tỷ"];

export function money(value: bigint) {
  const amount = value < 0n ? -value : value;
  const fraction = amount % 100n;
  return (value < 0n ? "-" : "") + (amount / 100n).toLocaleString("en-US")
    + (fraction ? "." + String(fraction).padStart(2, "0") : "");
}

function triplet(n: number, hasHigher: boolean) {
  const hundreds = Math.floor(n / 100), tens = Math.floor(n / 10) % 10, ones = n % 10;
  const words: string[] = [];
  if (hundreds || hasHigher) words.push(digits[hundreds], "trăm");
  if (tens >= 2) words.push(digits[tens], "mươi");
  else if (tens === 1) words.push("mười");
  else if (ones && (hundreds || hasHigher)) words.push("lẻ");
  if (ones) words.push(ones === 1 && tens > 1 ? "mốt" : ones === 5 && tens ? "lăm" : digits[ones]);
  return words.join(" ");
}

export function dongInWords(value: bigint) {
  const amount = value < 0n ? -value : value;
  let whole = amount / 100n;
  const words: string[] = [];
  if (!whole) words.push("không");
  for (let i = 0; whole; i++, whole /= 1000n) {
    const n = Number(whole % 1000n);
    if (!n) continue;
    if (i) words.unshift(units[i]);
    words.unshift(triplet(n, whole >= 1000n));
  }
  if (value < 0n) words.unshift("âm");
  if (amount % 100n) {
    const fraction = String(amount % 100n).padStart(2, "0").replace(/0$/, "");
    words.push("phẩy", ...Array.from(fraction, digit => digits[Number(digit)]));
  }
  const text = words.join(" ") + " đồng";
  return text[0].toLocaleUpperCase("vi") + text.slice(1);
}

// Purchase prices already include VAT. Round once per rate and leave the
// original document total unchanged.
export function purchaseTaxes(lines: {price: number | string; quantity:number; vat:number | string}[]) {
  const groups = new Map<bigint, bigint>();
  for (const line of lines) {
    if (line.vat == null) return [];
    const rate = hundredths(line.vat);
    const gross = hundredths(line.price) * BigInt(line.quantity);
    groups.set(rate, (groups.get(rate) ?? 0n) + gross);
  }
  return [...groups].sort(([a], [b]) => Number(a-b)).map(([rate, gross]) => {
    const divisor = 10000n + rate;
    const net = (gross * 10000n + divisor / 2n) / divisor;
    return {rate, net, tax: gross - net};
  });
}
