"""
下载本项目用到的原始数据（已存在的会自动跳过）。

  历史底图/   斯坦福 Virtual Shanghai 配准历史地图（公共领域）+ 1949 前主要建筑（CC BY 4.0）
  边界数据/   Henriot 租界各期边界（CC BY 3.0）——仓库里已自带，缺失时才下载
  OSM/        Geofabrik 上海 OpenStreetMap 数据（ODbL）

运行（用 QGIS 自带的 Python）：
  "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" -X utf8 00_download_data.py
默认只下载两幅底本（1918、1928）和建筑数据，约 180 MB，优先从本仓库的 GitHub Release 下载，
失败时自动改从斯坦福下载。加 --all 参数会再下载不再作底本的 1926、1931 年图和 1918 年图的斯坦福参考版。
"""
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STACKS = "https://stacks.stanford.edu/object/{}"
UA = {"User-Agent": "Mozilla/5.0 (research script)"}

MAPS = {   # 文件夹名: (斯坦福 druid, 本仓库 Release 里的数据包)
    # 底本：1918 年图用的是国会图书馆高清扫描、本项目配准的版本（只在 Release 里）；
    # Release 下载失败时，改从斯坦福下载 Virtual Shanghai 的低分辨率配准版（放到 1918_斯坦福配准参考/）
    "1918_上海地图": (None, "map_1918_ncdn.zip"),
    "1928_租界扩张图": ("qc372gw5495", "map_1928_concessions.zip"),
    "1949前主要建筑_矢量": ("pz281fq4592", "buildings_pre1949.zip"),
}
OLD_MAPS = {   # 已不再作为底本，只在加 --all 参数时下载，供查对
    "1926_中区与法租界街道图": ("ph802gv3518", "map_1926_central_french.zip"),
    "1926_北区东区街道图": ("mm029kc5411", "map_1926_north_east.zip"),
    "1931_新上海地图": ("xx177jt7908", "map_1931_new_shanghai.zip"),
}
STANFORD_1918 = ("1918_斯坦福配准参考", "wj954zx7303")   # 04 脚本配准时用作参考
# 本仓库 Release 中已整理好的数据包（体积约为斯坦福原始下载的一半），失败时改从斯坦福下载
RELEASE = "https://github.com/simoneding0526/shanghai-literary-gis/releases/download/data-v1/{}"
BOUNDARIES = {
    "公共租界_1846-1848": "xf355fd0495",
    "公共租界_1848-1863": "vx021mh6661",
    "公共租界_1863-1899": "kc273nh3472",
    "公共租界_1899-1943扩张区": "yp257hp8403",
    "法租界_1849-1861": "hg271jy4530",
    "法租界_1861-1900": "dd431bc0012",
    "法租界_1900-1914": "rc288nn2534",
    "法租界_1914-1943": "tm120yc5978",
}
OSM_URL = "https://download.geofabrik.de/asia/china/shanghai-latest.osm.pbf"
DUPLICATE_SUFFIXES = ("_cog.tif", ".jp2", ".fgb", ".pmtiles")   # 同一数据的其他格式，不需要


def fetch(url, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(tmp, "wb") as fh:
        done = 0
        while chunk := r.read(1 << 20):
            fh.write(chunk)
            done += len(chunk)
            print(f"\r    {done / 1e6:,.0f} MB", end="", flush=True)
    print()
    tmp.replace(dest)


def get_druid(folder: Path, druid: str):
    if folder.exists() and (any(folder.glob("*.tif")) or any(folder.glob("*.shp"))):
        print(f"  已存在，跳过：{folder.name}")
        return
    print(f"  下载 {folder.name}（{druid}）")
    z = folder / f"{druid}.zip"
    fetch(STACKS.format(druid), z)
    with zipfile.ZipFile(z) as zf:
        zf.extractall(folder)
    z.unlink()
    for f in folder.iterdir():
        if f.name.endswith(DUPLICATE_SUFFIXES):
            f.unlink()


def get_map(folder: Path, druid: str, asset: str):
    if folder.exists() and (any(folder.glob("*.tif")) or any(folder.glob("*.shp"))):
        print(f"  已存在，跳过：{folder.name}")
        return
    z = folder.parent / asset
    try:
        print(f"  从 GitHub Release 下载 {folder.name}")
        fetch(RELEASE.format(asset), z)
        with zipfile.ZipFile(z) as zf:          # 数据包里自带同名文件夹
            zf.extractall(folder.parent)
        z.unlink()
    except Exception as e:                       # 网络问题等：改从斯坦福下载
        print(f"  GitHub 下载失败（{e}），改从斯坦福下载")
        z.unlink(missing_ok=True)
        if druid:
            get_druid(folder, druid)
        else:
            get_druid(ROOT / "历史底图" / STANFORD_1918[0], STANFORD_1918[1])


def _report_has(path: Path, key: str):
    return path.exists() and key in path.read_text(encoding="utf-8")


# 底本的更新版：旧版已下载过时，按标志文件判断是否需要补下（覆盖旧文件）
UPDATES = [
    ("1918_上海地图", "map_1918_ncdn.zip",          # 2026-12：增加「对照现代地理校正」
     lambda d: _report_has(d / "配准报告.json", "第二步_对照现代地理校正"), "04_georef_1918.py"),
    ("1928_租界扩张图", "map_1928_corrected.zip",   # 2026-12：校正西北部偏差
     lambda d: (d / "Shanghai_1928_corrected.tif").exists(), "05_refine_1928.py"),
]


def get_updates():
    for name, asset, ok, script in UPDATES:
        folder = ROOT / "历史底图" / name
        if not folder.exists() or ok(folder):
            continue
        z = folder.parent / asset
        try:
            print(f"  下载更新版 {name}")
            fetch(RELEASE.format(asset), z)
            with zipfile.ZipFile(z) as zf:
                zf.extractall(folder.parent)
            z.unlink()
        except Exception as e:
            z.unlink(missing_ok=True)
            print(f"  更新版下载失败（{e}）；可以稍后重试，或自己运行 scripts/{script} 生成")


def main():
    print("历史底图：")
    maps = dict(MAPS, **OLD_MAPS) if "--all" in sys.argv else MAPS
    for name, (druid, asset) in maps.items():
        get_map(ROOT / "历史底图" / name, druid, asset)
    get_updates()
    if "--all" in sys.argv:
        get_druid(ROOT / "历史底图" / STANFORD_1918[0], STANFORD_1918[1])
    print("边界数据：")
    for name, druid in BOUNDARIES.items():
        get_druid(ROOT / "边界数据" / name, druid)
    print("OSM：")
    pbf = ROOT / "OSM" / "shanghai-latest.osm.pbf"
    if pbf.exists():
        print("  已存在，跳过")
    else:
        fetch(OSM_URL, pbf)
    print("完成。")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("已中断；再次运行会从未完成的文件继续（已完成的会跳过）。")
