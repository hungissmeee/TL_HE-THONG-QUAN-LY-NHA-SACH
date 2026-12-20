"""Kiểm tra 5 huyện còn thiếu trên GHN và bổ sung địa chỉ giao hàng vào file 00."""

from __future__ import annotations

import argparse
import codecs
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import HTTPException

from backend import ghn
from scripts.bookhub_seed import locations_sql

FILENAME = "00_BookHub_DiaGioi_GHN.sql"
# Only province IDs are known. Resolve district IDs from the same GHN environment as the SQL.
TARGETS = {
    269: ("Lào Cai", ("Bát Xát",)),
    265: ("Điện Biên", ("Mường Chà", "Tủa Chùa")),
    268: ("Hưng Yên", ("Văn Giang",)),
    262: ("Bình Định", ("Vân Canh",)),
}
TEXT = r"N'((?:[^'\n]|'')*)'"
ROW = re.compile(rf"^    \(([0-9]+), {TEXT}, ([0-9]+), {TEXT}, {TEXT}, {TEXT}\)[,;]$", re.M)
WARNING = re.compile(
    r"-- Danh mục trống /master-data/(?:district|ward) \| province_id=([0-9]+)"
    r"(?: \| district_id=([0-9]+))? \| [A-Z_]+\n"
)


def district_key(name: str) -> str:
    name = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    name = "".join(c for c in name if not unicodedata.combining(c))
    name = re.sub(r"^(?:huyen|h)[.\s-]+", "", name.strip())
    return " ".join(name.replace("-", " ").split())


def read_export(content: bytes, environment: str):
    """Only accept a complete, reproducible bookhub_seed export. Never execute input SQL."""
    sql = content.decode("utf-8-sig").replace("\r\n", "\n")
    warnings = {}
    while found := WARNING.match(sql):
        warnings[found[0]] = (int(found[1]), int(found[2]) if found[2] else None)
        sql = sql[found.end():]
    if f"DECLARE @env VARCHAR(10) = '{environment}';" not in sql:
        raise ValueError(f"File 00 không khớp môi trường GHN {environment}.")
    rows = [(int(pid), province.replace("''", "'"), int(did), district.replace("''", "'"),
             code, ward.replace("''", "'")) for pid, province, did, district, code, ward in ROW.findall(sql)]
    if not rows or sql.rstrip() != locations_sql(environment, rows).rstrip():
        raise ValueError("Cần file 00 nguyên vẹn do bookhub_seed --ghn-only xuất ra.")
    return warnings, rows


def index_rows(rows):
    provinces, districts, wards = {}, {}, {}
    for pid, province, did, district, code, ward in rows:
        if (provinces.setdefault(pid, province) != province
                or districts.setdefault(did, (pid, district)) != (pid, district)):
            raise ValueError(f"Mã tỉnh {pid} hoặc huyện {did} có dữ liệu mâu thuẫn.")
        key = did, code.casefold()
        if key in wards:
            raise ValueError(f"Trùng mã phường/xã trong huyện {did}.")
        wards[key] = code, ward
    for pid, (province, _) in TARGETS.items():
        if provinces.get(pid) != province:
            raise ValueError(f"File 00 thiếu hoặc sai tỉnh {province} ({pid}).")
    return districts, wards


def fetch(config, level, parent):
    field = "province_id" if level == "district" else "district_id"
    for attempt, delay in enumerate((0.25, 2, 5), 1):
        time.sleep(delay)
        try:
            rows = ghn.request(config, "/master-data/" + level, query={field: parent})
            if rows:
                return rows
            reason = "EMPTY_CATALOG"
        except HTTPException as exc:
            status = getattr(exc, "http_status", exc.status_code)
            reason = getattr(exc, "reason", None) or getattr(exc, "ghn_code", None) or f"HTTP {status}"
            if reason != "NULL_DATA" and (status not in (429, 500, 502, 503, 504) or attempt == 3):
                raise ValueError(f"{level} | {field}={parent} | {reason} | {exc.detail}") from None
        print(f"[GHN] {field}={parent} | {reason} | lần {attempt}/3", flush=True)
    return []


def deliverable(row):
    return (type(row.get("Status", 1)) is int and row.get("Status", 1) == 1
            and type(row.get("SupportType")) is int and row["SupportType"] in (2, 3))


def valid_name(row, field):
    name = row.get(field)
    name = name.strip() if isinstance(name, str) else ""
    if not name or not name.isprintable() or len(name.encode("utf-16-le")) > 240:
        raise ValueError(f"GHN trả về {field} không hợp lệ.")
    return name


def find_district(catalog, pid, target):
    # Inspect the unfiltered response so disabled/pickup-only entries are visible.
    matches = []
    found = False
    key = district_key(target)
    for row in catalog:
        name = row.get("DistrictName")
        if not isinstance(name, str) or district_key(name) != key:
            continue
        found = True
        did = row.get("DistrictID")
        if type(did) is not int or not 0 < did <= 2147483647 or row.get("ProvinceID", pid) != pid:
            raise ValueError(f"Sai mã huyện hoặc sai tỉnh khi tra {target}.")
        status, support = row.get("Status", 1), row.get("SupportType")
        if type(status) is not int or type(support) is not int:
            raise ValueError(f"Thiếu trạng thái hoặc loại hỗ trợ hợp lệ ở {target}.")
        print(f"  {target} | DistrictID={did} | Status={status} | SupportType={support}")
        if deliverable(row):
            matches.append((did, valid_name(row, "DistrictName")))
    if not found:
        print(f"  {target} | Không tìm thấy tên huyện trong danh sách GHN trả về.")
        return None
    if len(matches) != 1:
        print(f"  {target} | Có {len(matches)} mã huyện hỗ trợ giao hàng khớp tên, bỏ qua.")
        return None
    return matches[0]


def collect(config, rows):
    districts, wards = index_rows(rows)
    additions = []
    for pid, (province, targets) in TARGETS.items():
        print(f"[GHN] {province} ({pid})", flush=True)
        catalog = fetch(config, "district", pid)
        for target in targets:
            found = find_district(catalog, pid, target)
            if not found:
                continue
            did, name = found
            if districts.setdefault(did, (pid, name)) != (pid, name) or any(
                old_pid == pid and old_id != did and district_key(old_name) == district_key(target)
                for old_id, (old_pid, old_name) in districts.items()
            ):
                raise ValueError(f"Mã hoặc tên huyện {target} khác file 00.")
            data = fetch(config, "ward", did)
            seen = set()
            before = len(additions)
            for item in data:
                if not deliverable(item):
                    continue
                code = item.get("WardCode")
                if (item.get("DistrictID", did) != did or not isinstance(code, str)
                        or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code) or not code.strip("0")):
                    raise ValueError(f"GHN trả về mã phường/xã hoặc huyện không hợp lệ ở {target}.")
                ward = valid_name(item, "WardName")
                key = did, code.casefold()
                if key in seen or (key in wards and wards[key] != (code, ward)):
                    raise ValueError(f"Mã phường/xã trùng hoặc mâu thuẫn ở {target} ({code}).")
                seen.add(key)
                if key not in wards:
                    additions.append((pid, province, did, name, code, ward))
                    wards[key] = code, ward
            print(f"  {target} | {len(data)} phường/xã, {len(seen)} hỗ trợ giao, {len(additions) - before} mới.")
    return additions


def save(path, original, updated):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = path.with_name(f"{path.name}.{stamp}.bak")
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    pending = Path(tmp.name)
    try:
        with tmp:
            tmp.write(updated)
        if path.read_bytes() != original:
            raise ValueError("File 00 đã thay đổi trong lúc tra GHN. Hãy chạy lại.")
        with backup.open("xb") as out:
            out.write(original)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
    return backup


def recheck(path: Path, config: ghn.Config, *, dry_run=False):
    if path.is_dir():
        path = path / FILENAME
    original = path.read_bytes()
    warnings, rows = read_export(original, config.environment)
    print(f"[GHN] {config.environment} | {path} | {len(rows)} dòng hiện có.")
    additions = collect(config, rows)
    if not additions:
        print("[GHN] Không có địa chỉ mới hỗ trợ giao hàng. Giữ nguyên file 00.")
        return
    recovered = {(pid, did) for pid, _, did, *_ in additions}
    remaining = "".join(line for line, pair in warnings.items() if pair not in recovered)
    merged = rows + additions
    sql = remaining + locations_sql(config.environment, merged)
    if b"\r\n" in original:
        sql = sql.replace("\n", "\r\n")
    updated = sql.encode("utf-8-sig" if original.startswith(codecs.BOM_UTF8) else "utf-8")
    _, checked = read_export(updated, config.environment)
    index_rows(checked)
    if checked != merged:
        raise ValueError("Không xác minh được nội dung file 00 sau khi ghép.")
    print(f"[GHN] {len(additions)} dòng mới thuộc {len(recovered)} huyện. Tổng sau khi ghép {len(merged)} dòng.")
    if dry_run:
        print("[GHN] --dry-run | Chỉ kiểm tra, giữ nguyên file 00.")
        return
    backup = save(path, original, updated)
    print(f"[GHN] Đã cập nhật {path}\n[GHN] Bản sao lưu {backup}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=Path("../BookHub-SQL"), help="File 00 hoặc thư mục chứa file")
    parser.add_argument("--dry-run", action="store_true", help="Tra GHN và kiểm tra kết quả ghép nhưng không ghi file")
    args = parser.parse_args()
    config, missing = ghn.read_config()
    if not config:
        parser.error("Kiểm tra cấu hình .env của BookHub cho " + ", ".join(missing))
    try:
        recheck(args.path, config, dry_run=args.dry_run)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"[GHN] Chưa cập nhật file 00. {exc}\n")


if __name__ == "__main__":
    main()
