"""Coordinates for candidates, for the website map.

Order of preference:
1. Lat / Lng typed into the Candidates sheet (columns named "Lat" and "Lng", anywhere after R);
2. OpenStreetMap Nominatim (free, no key; at most 1 request a second, results cached in
   site/data/geocache.json so each place is looked up once);
3. the capital of the province named in Place, marked as approximate.
"""
from __future__ import annotations

import json
import os
import re
import time

COUNTRY_CODES = {"china": "cn"}

# Province-level capitals (lat, lng), used when a place cannot be found more precisely.
PROVINCES = {
    "beijing": (39.904, 116.407), "tianjin": (39.125, 117.190), "shanghai": (31.230, 121.473),
    "chongqing": (29.563, 106.551), "hebei": (38.042, 114.514), "shanxi": (37.870, 112.549),
    "inner mongolia": (40.842, 111.749), "liaoning": (41.805, 123.431), "jilin": (43.817, 125.324),
    "heilongjiang": (45.803, 126.535), "jiangsu": (32.060, 118.797), "zhejiang": (30.274, 120.155),
    "anhui": (31.821, 117.227), "fujian": (26.074, 119.296), "jiangxi": (28.682, 115.858),
    "shandong": (36.651, 117.120), "henan": (34.747, 113.625), "hubei": (30.593, 114.305),
    "hunan": (28.228, 112.939), "guangdong": (23.129, 113.264), "guangxi": (22.817, 108.366),
    "hainan": (20.044, 110.199), "sichuan": (30.573, 104.066), "guizhou": (26.647, 106.630),
    "yunnan": (25.038, 102.718), "tibet": (29.652, 91.117), "xizang": (29.652, 91.117),
    "shaanxi": (34.342, 108.940), "gansu": (36.061, 103.834), "qinghai": (36.617, 101.778),
    "ningxia": (38.487, 106.231), "xinjiang": (43.826, 87.617), "hong kong": (22.319, 114.169),
    "macau": (22.199, 113.544), "taiwan": (25.033, 121.565),
}
PROVINCES_ZH = {
    "北京": "beijing", "天津": "tianjin", "上海": "shanghai", "重庆": "chongqing", "河北": "hebei",
    "山西": "shanxi", "内蒙古": "inner mongolia", "辽宁": "liaoning", "吉林": "jilin",
    "黑龙江": "heilongjiang", "江苏": "jiangsu", "浙江": "zhejiang", "安徽": "anhui", "福建": "fujian",
    "江西": "jiangxi", "山东": "shandong", "河南": "henan", "湖北": "hubei", "湖南": "hunan",
    "广东": "guangdong", "广西": "guangxi", "海南": "hainan", "四川": "sichuan", "贵州": "guizhou",
    "云南": "yunnan", "西藏": "tibet", "陕西": "shaanxi", "甘肃": "gansu", "青海": "qinghai",
    "宁夏": "ningxia", "新疆": "xinjiang",
}


def province_of(text: str) -> str | None:
    """The province named in a place string (the last match wins: 'Haidong, Qinghai')."""
    low = (text or "").lower()
    found = None
    best = -1
    for p in PROVINCES:
        i = low.rfind(p)
        # "shanxi" is inside "shaanxi" only if spelled that way; check whole words
        if i >= 0 and re.search(rf"\b{re.escape(p)}\b", low) and i > best:
            found, best = p, i
    for zh, p in PROVINCES_ZH.items():
        i = (text or "").rfind(zh)
        if i >= 0 and found is None:
            found = p
    return found


class Geocoder:
    def __init__(self, cache_path: str, max_lookups: int = 60, fetch=None, pause: float = 1.1):
        self.cache_path = cache_path
        self.cache: dict = {}
        if os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as f:
                self.cache = json.load(f)
        self.max_lookups, self.lookups, self.pause = max_lookups, 0, pause
        self.fetch = fetch or self._nominatim

    @staticmethod
    def _nominatim(query: str, country: str | None):
        import requests

        params = {"q": query, "format": "json", "limit": 1}
        if country:
            params["countrycodes"] = country
        r = requests.get("https://nominatim.openstreetmap.org/search", params=params, timeout=20,
                         headers={"User-Agent": "ffz-agent/0.1 (LINGO Fossil Free Zones map)"})
        r.raise_for_status()
        res = r.json()
        return (float(res[0]["lat"]), float(res[0]["lon"])) if res else None

    def locate(self, name: str, place: str, region: str) -> dict:
        key = f"{name}|{place}|{region}"
        if key in self.cache:
            return self.cache[key]
        country = COUNTRY_CODES.get((region or "").lower())
        local = re.search(r"[（(]([^()（）]+)[)）]", name or "")
        tries = []
        if local:
            tries.append(local.group(1))
        en = re.sub(r"\s*[（(].*$", "", name or "").strip()
        if en and place:
            tries.append(f"{en}, {place}")
        if place:
            tries.append(place)
        hit = None
        for q in tries:
            if self.lookups >= self.max_lookups:
                break
            self.lookups += 1
            try:
                ll = self.fetch(q, country)
            except Exception as e:
                print(f"  geocoding failed for {q!r}: {e}")
                ll = None
            if self.pause:
                time.sleep(self.pause)
            if ll:
                hit = {"lat": round(ll[0], 4), "lng": round(ll[1], 4),
                       "precision": "area" if q == place else "place"}
                break
        if hit is None and self.lookups >= self.max_lookups:
            prov = province_of(f"{place} {name}")
            return self._province(prov)  # not cached: try properly next run
        if hit is None:
            hit = self._province(province_of(f"{place} {name}"))
        self.cache[key] = hit
        return hit

    @staticmethod
    def _province(prov: str | None) -> dict:
        if prov and prov in PROVINCES:
            lat, lng = PROVINCES[prov]
            return {"lat": lat, "lng": lng, "precision": "province"}
        return {"lat": None, "lng": None, "precision": "unknown"}

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.cache_path) or ".", exist_ok=True)
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(self.cache, f, ensure_ascii=False, indent=1, sort_keys=True)
