"""Match a confirmed former Huế ward to GHN's own delivery directory.

The crosswalk is between public administrative names, never national and GHN IDs.
Sources: NQ 1314/NQ-UBTVQH15 and 1675/NQ-UBTVQH15 (links in docs/GHN_SETUP.md).
"""
from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from fastapi import HTTPException

from backend import ghn

# New commune -> former district -> constituent wards. Several communes span
# districts. Hương Phong and Hương Xuân in particular have namesakes in Huế.
FORMER_AREAS = {
    "Phường Thuận Hóa": {"Thuận Hóa": ("Phú Hội", "Phú Nhuận", "Phường Đúc", "Vĩnh Ninh", "Phước Vĩnh", "Trường An")},
    "Phường Phú Xuân": {"Phú Xuân": ("Gia Hội", "Phú Hậu", "Tây Lộc", "Thuận Lộc", "Thuận Hòa", "Đông Ba")},
    "Phường Vỹ Dạ": {"Thuận Hóa": ("Thủy Vân", "Xuân Phú", "Vỹ Dạ")},
    "Phường An Cựu": {"Thuận Hóa": ("An Đông", "An Tây", "An Cựu")},
    "Phường Thủy Xuân": {"Thuận Hóa": ("Thủy Biều", "Thủy Bằng", "Thủy Xuân")},
    "Phường Dương Nỗ": {"Thuận Hóa": ("Dương Nỗ",)},
    "Phường Kim Long": {"Phú Xuân": ("Long Hồ", "Hương Long", "Kim Long")},
    "Phường Hương An": {"Phú Xuân": ("An Hòa", "Hương Sơ", "Hương An")},
    "Phường Thuận An": {"Thuận Hóa": ("Thuận An",), "Phú Vang": ("Phú Hải", "Phú Thuận")},
    "Phường Hóa Châu": {"Thuận Hóa": ("Hương Phong",), "Phú Xuân": ("Hương Vinh",), "Quảng Điền": ("Quảng Thành",)},
    "Phường Mỹ Thượng": {"Thuận Hóa": ("Phú Thượng",), "Phú Vang": ("Phú An", "Phú Mỹ")},
    "Phường Phong Điền": {"Phong Điền": ("Phong Thu", "Phong Mỹ", "Phong Xuân")},
    "Phường Phong Thái": {"Phong Điền": ("Phong An", "Phong Hiền", "Phong Sơn")},
    "Phường Phong Dinh": {"Phong Điền": ("Phong Hòa", "Phong Bình", "Phong Chương")},
    "Phường Phong Phú": {"Phong Điền": ("Phong Phú", "Phong Thạnh")},
    "Phường Phong Quảng": {"Phong Điền": ("Phong Hải",), "Quảng Điền": ("Quảng Công", "Quảng Ngạn")},
    "Phường Hương Trà": {"Hương Trà": ("Tứ Hạ", "Hương Văn", "Hương Vân")},
    "Phường Kim Trà": {"Hương Trà": ("Hương Xuân", "Hương Chữ", "Hương Toàn")},
    "Phường Thanh Thủy": {"Hương Thủy": ("Thủy Dương", "Thủy Phương", "Thủy Thanh")},
    "Phường Hương Thủy": {"Hương Thủy": ("Thủy Lương", "Thủy Châu", "Thủy Tân")},
    "Phường Phú Bài": {"Hương Thủy": ("Phú Bài", "Thủy Phù", "Phú Sơn", "Dương Hòa")},
    "Xã Đan Điền": {"Quảng Điền": ("Quảng Thái", "Quảng Lợi", "Quảng Vinh", "Quảng Phú")},
    "Xã Quảng Điền": {"Quảng Điền": ("Sịa", "Quảng Phước", "Quảng An", "Quảng Thọ")},
    "Xã Bình Điền": {"Hương Trà": ("Hương Bình", "Bình Thành", "Bình Tiến")},
    "Xã Phú Vinh": {"Phú Vang": ("Phú Diên", "Vinh Xuân", "Vinh An", "Vinh Thanh")},
    "Xã Phú Hồ": {"Phú Vang": ("Phú Xuân", "Phú Lương", "Phú Hồ")},
    "Xã Phú Vang": {"Phú Vang": ("Phú Đa", "Phú Gia", "Vinh Hà")},
    "Xã Vinh Lộc": {"Phú Lộc": ("Vinh Hưng", "Vinh Mỹ", "Giang Hải", "Vinh Hiền")},
    "Xã Hưng Lộc": {"Phú Lộc": ("Lộc Sơn", "Lộc Bổn", "Xuân Lộc")},
    "Xã Lộc An": {"Phú Lộc": ("Lộc Hòa", "Lộc Điền", "Lộc An")},
    "Xã Phú Lộc": {"Phú Lộc": ("Phú Lộc", "Lộc Trì", "Lộc Bình")},
    "Xã Chân Mây - Lăng Cô": {"Phú Lộc": ("Lăng Cô", "Lộc Tiến", "Lộc Vĩnh", "Lộc Thủy")},
    "Xã Long Quảng": {"Phú Lộc": ("Thượng Quảng", "Thượng Long", "Hương Hữu")},
    "Xã Nam Đông": {"Phú Lộc": ("Hương Xuân", "Thượng Nhật", "Hương Sơn")},
    "Xã Khe Tre": {"Phú Lộc": ("Khe Tre", "Hương Phú", "Hương Lộc", "Thượng Lộ")},
    "Xã A Lưới 1": {"A Lưới": ("Hồng Thủy", "Hồng Vân", "Trung Sơn", "Hồng Kim")},
    "Xã A Lưới 2": {"A Lưới": ("A Lưới", "Hồng Bắc", "Quảng Nhâm", "A Ngo")},
    "Xã A Lưới 3": {"A Lưới": ("Sơn Thủy", "Hồng Thượng", "Phú Vinh", "Hồng Thái")},
    "Xã A Lưới 4": {"A Lưới": ("Hương Phong", "A Roàng", "Đông Sơn", "Lâm Đớt")},
    "Xã A Lưới 5": {"A Lưới": ("Hương Nguyên", "Hồng Hạ")},
}


@dataclass(frozen=True)
class DeliveryArea:
    province: str
    district: str
    ward: str
    district_id: int
    ward_code: str

    @property
    def key(self):
        return f"{self.district_id}:{self.ward_code}"

    def route(self):
        return {"is_new_to_address": False, "to_district_id": self.district_id,
                "to_ward_code": self.ward_code}


def _key(name: str) -> str:
    name = unicodedata.normalize("NFC", " ".join(name.casefold().split()))
    # Keep tone marks (Thuận Hòa and Thuận Hóa are different).
    return name.replace("oá", "óa").replace("oà", "òa").replace("uỷ", "ủy")


def _area_name(name: str) -> str:
    return re.sub(r"^(?:quận|huyện|thị xã|thành phố|tp\.?|tỉnh|tx\.?)\s+", "", _key(name))


def _ward_name(name: str) -> str:
    name = _key(name)
    if name == "phường đúc":  # The word Phường belongs to the proper name.
        return name
    return re.sub(r"^(?:phường|xã|thị trấn|p\.|tt\.)\s+", "", name)


@lru_cache(maxsize=64)
def _catalog(config, level, parent, hour):
    query = {"district_id" if level == "Ward" else "province_id": parent} if parent else None
    rows = ghn.request(config, "/master-data/" + level.lower(), query=query)
    result = []
    for row in rows:
        if row.get("Status", 1) != 1 or (parent and row.get("SupportType") not in (2, 3)):
            continue
        if parent and row.get("DistrictID" if level == "Ward" else "ProvinceID", parent) != parent:
            continue
        name = row.get(level + "Name")
        if not isinstance(name, str) or not 0 < len(name.strip()) <= 150 or not name.isprintable():
            continue
        if level == "Ward":
            code = row.get("WardCode")
            if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code) or not code.strip("0"):
                continue
        else:
            code = row.get(level + "ID")
            if type(code) is not int or code <= 0:
                continue
        result.append((name.strip(), code))
    return result


def delivery_areas(config, province, commune) -> list[DeliveryArea]:
    """Offer only confirmed members of the selected commune, never a nearby ward."""
    if _area_name(province) != "huế" or commune not in FORMER_AREAS:
        return []
    hour = int(time.time()) // 3600
    provinces = [(name, code) for name, code in _catalog(config, "Province", None, hour)
                 if _area_name(name) in {"huế", "thừa thiên huế", "thừa thiên - huế"}]
    if len(provinces) != 1:
        return []
    city, city_id = provinces[0]
    targets = {}
    for district, wards in FORMER_AREAS[commune].items():
        names = {_key(name) for name in wards}
        targets[_key(district)] = names
        # Some directories predate the split of TP Huế or the merger of Nam Đông.
        if district in ("Thuận Hóa", "Phú Xuân"):
            targets.setdefault("huế", set()).update(names)
        if commune in ("Xã Long Quảng", "Xã Nam Đông", "Xã Khe Tre"):
            targets["nam đông"] = names
    areas = []
    for district, district_id in _catalog(config, "District", city_id, hour):
        allowed = targets.get(_area_name(district))
        if not allowed:
            continue
        for ward, ward_code in _catalog(config, "Ward", district_id, hour):
            if _ward_name(ward) in allowed:
                areas.append(DeliveryArea(city, district, ward, district_id, ward_code))
    # Never use a code that selects multiple names or a name with multiple codes.
    keys = [item.key for item in areas]
    labels = [(_area_name(item.district), _ward_name(item.ward)) for item in areas]
    return sorted((item for item, label in zip(areas, labels) if keys.count(item.key) == labels.count(label) == 1),
                  key=lambda item: (item.ward, item.district))


def resolve(config, province, commune, key):
    for area in delivery_areas(config, province, commune):
        if area.key == key:
            return area
    raise HTTPException(422, "Phường/xã cũ không khớp địa chỉ giao hàng. Hãy chọn lại địa chỉ.")
