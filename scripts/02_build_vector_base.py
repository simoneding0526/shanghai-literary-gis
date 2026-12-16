"""
第 2-3 步：构建矢量底图数据（GeoPackage）

输入
  GIS/边界数据/            斯坦福 Henriot 租界边界（公共租界 1899-1943；法租界 4 个时期）
  GIS/OSM/shanghai-latest.osm.pbf   Geofabrik 上海 OSM 数据（ODbL）
  GIS/地名/streetnames_page.html     Shanghai Story Map 新旧路名表（来源：《上海地名志》）

输出
  GIS/地名/历史路名表.csv            解析后的新旧路名表
  GIS/地名/道路匹配_未匹配清单.csv    今名在 OSM 里找不到的路
  GIS/矢量底图/底图.gpkg              图层：研究范围、分区、租界分期、河流、城墙旧址
  GIS/矢量底图/历史道路.gpkg          图层：历史道路（含旧路名；不放进公开仓库，运行本脚本即可生成）
  （新旧路名网页若不存在，会自动从 Shanghai Story Map 下载）
所有图层坐标系：EPSG:32651（WGS84 / UTM 51N，与历史底图一致）

运行：
  "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" -X utf8 02_build_vector_base.py
"""
import csv
import html
import re
from pathlib import Path

from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()

ROOT = Path(__file__).resolve().parents[1]
BND_DIR = ROOT / "边界数据"
OSM_PBF = ROOT / "OSM" / "shanghai-latest.osm.pbf"
STREET_HTML = ROOT / "地名" / "streetnames_page.html"
OUT_DIR = ROOT / "矢量底图"
OUT_GPKG = OUT_DIR / "底图.gpkg"
# 历史道路单独存放：其中的旧路名来自 Shanghai Story Map，未获公开再发布授权，不放进公开仓库
OUT_ROADS = OUT_DIR / "历史道路.gpkg"
NAME_DIR = ROOT / "地名"
STREET_URL = "https://shanghaistorymap.com/concessions/street-names/"
OUT_DIR.mkdir(exist_ok=True)
NAME_DIR.mkdir(exist_ok=True)

UTM = osr.SpatialReference()
UTM.ImportFromEPSG(32651)
UTM.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
WGS = osr.SpatialReference()
WGS.ImportFromEPSG(4326)
WGS.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
TO_UTM = osr.CoordinateTransformation(WGS, UTM)

PERIOD = (1910, 1943)          # 研究时段
FRAME_BUFFER_M = 2500          # 研究范围 = 两租界外扩 2.5 km（初稿）

# 华界细分用的"种子点"（WGS84 经纬度）：落在哪块碎片里，那块就归哪个分区
SEEDS = {
    "南市": (121.488, 31.215),
    "闸北": (121.465, 31.262),
    "浦东": (121.515, 31.225),
    "沪西": (121.425, 31.215),
}
# 切分华界的两条辅助线（WGS84），初稿，需对照 1928/1931 年地图核对
CUT_LINES = {
    # 起点故意伸进租界内部，保证切线与租界边界闭合（租界内的部分不影响结果）
    "闸北|沪西": [(121.4445, 31.2320), (121.4445, 31.3200)],
    "沪西|南市": [(121.4660, 31.2220), (121.4660, 31.1300)],
}


# ---------------------------------------------------------------- 工具函数
def pt_utm(lon, lat):
    g = ogr.Geometry(ogr.wkbPoint)
    g.AddPoint_2D(lon, lat)
    g.Transform(TO_UTM)
    return g


def line_utm(coords):
    g = ogr.Geometry(ogr.wkbLineString)
    for lon, lat in coords:
        g.AddPoint_2D(lon, lat)
    g.Transform(TO_UTM)
    return g


def read_polys(shp: Path):
    ds = ogr.Open(str(shp))
    lyr = ds.GetLayer(0)
    src = lyr.GetSpatialRef()
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, UTM)
    out = []
    for f in lyr:
        g = f.GetGeometryRef().Clone()
        g.Transform(tr)
        out.append(g.MakeValid() if not g.IsValid() else g)
    return out


def union_all(geoms):
    """面：融合为一个（多）面；线：收集为一个多线。"""
    if all(ogr.GT_Flatten(g.GetGeometryType()) in (ogr.wkbPolygon, ogr.wkbMultiPolygon) for g in geoms):
        mp = ogr.Geometry(ogr.wkbMultiPolygon)
        for g in geoms:
            for p in parts(g):
                mp.AddGeometry(p)
        return mp.UnionCascaded()
    ml = ogr.Geometry(ogr.wkbMultiLineString)
    for g in geoms:
        gt = ogr.GT_Flatten(g.GetGeometryType())
        if gt == ogr.wkbLineString:
            ml.AddGeometry(g)
        elif gt == ogr.wkbMultiLineString:
            for i in range(g.GetGeometryCount()):
                ml.AddGeometry(g.GetGeometryRef(i))
    return ml


def close_slivers(g, d=1.0):
    """闭合拼接缝隙：外扩 d 米再内收 d 米。"""
    return g.Buffer(d, 2).Buffer(-d, 2)


def parts(g):
    """拆成单个面（递归处理多面和几何集合，并修复无效几何）。"""
    if g is None or g.IsEmpty():
        return []
    gt = ogr.GT_Flatten(g.GetGeometryType())
    if gt == ogr.wkbPolygon:
        if not g.IsValid():
            return parts(g.MakeValid()) if ogr.GT_Flatten(g.MakeValid().GetGeometryType()) != ogr.wkbPolygon \
                else [g.MakeValid()]
        return [g.Clone()]
    if gt in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection):
        out = []
        for i in range(g.GetGeometryCount()):
            out.extend(parts(g.GetGeometryRef(i)))
        return out
    return []


def as_multi(g, kind="polygon"):
    if g is None or g.IsEmpty():
        return g
    gt = ogr.GT_Flatten(g.GetGeometryType())
    if kind == "polygon":
        if gt == ogr.wkbPolygon:
            return ogr.ForceToMultiPolygon(g)
        if gt == ogr.wkbMultiPolygon:
            return g
        # GeometryCollection：只保留面
        mp = ogr.Geometry(ogr.wkbMultiPolygon)
        for p in parts(g) if gt != ogr.wkbGeometryCollection else [
                g.GetGeometryRef(i) for i in range(g.GetGeometryCount())]:
            for q in parts(p):
                mp.AddGeometry(q)
        return mp
    if gt == ogr.wkbLineString:
        return ogr.ForceToMultiLineString(g)
    if gt == ogr.wkbMultiLineString:
        return g
    ml = ogr.Geometry(ogr.wkbMultiLineString)
    for i in range(g.GetGeometryCount()):
        sub = g.GetGeometryRef(i)
        st = ogr.GT_Flatten(sub.GetGeometryType())
        if st == ogr.wkbLineString:
            ml.AddGeometry(sub)
        elif st == ogr.wkbMultiLineString:
            for j in range(sub.GetGeometryCount()):
                ml.AddGeometry(sub.GetGeometryRef(j))
    return ml


def new_layer(ds, name, gtype, fields):
    lyr = ds.CreateLayer(name, UTM, gtype, options=["OVERWRITE=YES"])
    for fname, ftype in fields:
        lyr.CreateField(ogr.FieldDefn(fname, ftype))
    return lyr


def add_feat(lyr, geom, **attrs):
    f = ogr.Feature(lyr.GetLayerDefn())
    for k, v in attrs.items():
        f.SetField(k, v)
    f.SetGeometry(geom)
    lyr.CreateFeature(f)


# ---------------------------------------------------------------- 1. 路名表
def parse_year(s, is_start):
    s = s.strip()
    if not s:
        return None
    m = re.search(r"(1[6-9]\d\d|20\d\d)", s)
    if m:
        return int(m.group(1))
    century = 1800 if "19世纪" in s else 1900 if ("20世纪" in s or "本世纪" in s) else None
    if century is None:
        return None
    m = re.search(r"(\d)0年代", s)
    if m:
        return century + int(m.group(1)) * 10
    if "初" in s:
        return century + 5
    if "中" in s:
        return century + 50
    if "末" in s:
        return century + 95
    return century + (0 if is_start else 99)


def parse_streets():
    if not STREET_HTML.exists():
        import urllib.request
        print("下载新旧路名表：", STREET_URL)
        req = urllib.request.Request(STREET_URL, headers={"User-Agent": "Mozilla/5.0 (research script)"})
        STREET_HTML.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    text = STREET_HTML.read_text(encoding="utf-8")
    tbody = text[text.index("<tbody"):text.index("</tbody>")]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tbody, flags=re.S)
    out = []
    for i, r in enumerate(rows, 1):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", r, flags=re.S)
        if len(tds) != 3:
            continue
        spans0 = [html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
                  for s in re.findall(r"<span[^>]*>(.*?)</span>", tds[0], flags=re.S)]
        foreign, chinese = "", ""
        for s in spans0:
            if re.search(r"[A-Za-z]", s) and re.search(r"[\u4e00-\u9fff]", s):
                # 如 "爱多亚路 Avenue Eduard Ⅶ"
                m = re.match(r"([^A-Za-z]+?)\s+([A-Za-z].*)", s)
                if m:
                    chinese, foreign = m.group(1).strip(), m.group(2).strip()
                else:
                    chinese = s
            elif re.search(r"[A-Za-z]", s):
                foreign = s
            else:
                chinese = s
        years = html.unescape(re.sub(r"<[^>]+>", "", tds[1])).strip()
        spans2 = [html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
                  for s in re.findall(r"<span[^>]*>(.*?)</span>", tds[2], flags=re.S)]
        today = spans2[0] if spans2 else ""
        district = spans2[1] if len(spans2) > 1 else ""
        m = re.match(r"(.+?)（(.+?)）$", today)
        today_base, seg = (m.group(1), m.group(2)) if m else (today, "")
        ys, ye = (years.split("～") + [""])[:2] if "～" in years else (years, "")
        y0, y1 = parse_year(ys, True), parse_year(ye, False)
        in_period = (y0 is None or y0 < PERIOD[1]) and (y1 is None or y1 >= PERIOD[0])
        out.append({
            "序号": i, "旧名_外文": foreign, "旧名_中文": chinese, "使用年代": years,
            "起始年": y0 or "", "结束年": y1 or "", "研究时段内": "是" if in_period else "否",
            "今名": today, "今名_主名": today_base, "路段": seg, "今属区": district,
        })
    with open(NAME_DIR / "历史路名表.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    return out


# ---------------------------------------------------------------- 2. OSM
def load_osm(frame_wgs_bbox):
    """把 pbf 中研究范围内的 lines / multipolygons 转为临时 gpkg 再读取。"""
    tmp = OUT_DIR / "_osm_tmp.gpkg"
    if tmp.exists():
        tmp.unlink()
    gdal.SetConfigOption("OSM_USE_CUSTOM_INDEXING", "NO")
    gdal.VectorTranslate(
        str(tmp), str(OSM_PBF), format="GPKG", layers=["lines", "multipolygons"],
        spatFilter=frame_wgs_bbox, dstSRS="EPSG:32651", reproject=True,
    )
    return tmp


# ---------------------------------------------------------------- 主流程
def main():
    # ---- 路名表
    streets = parse_streets()
    print(f"路名表：{len(streets)} 条，研究时段内 {sum(s['研究时段内'] == '是' for s in streets)} 条")

    # ---- 租界边界
    # 斯坦福数据按扩张分期存放：各期合并才是 1899-1943 年的完整公共租界
    is_periods = {}
    for d in sorted(BND_DIR.glob("公共租界_*")):
        is_periods[d.name.split("_", 1)[1]] = union_all(read_polys(next(d.glob("*.shp"))))
    intl = close_slivers(union_all(list(is_periods.values())))
    fc_periods = {}
    for d in sorted(BND_DIR.glob("法租界_*")):
        fc_periods[d.name.split("_", 1)[1]] = union_all(read_polys(next(d.glob("*.shp"))))
    french = close_slivers(union_all(list(fc_periods.values())))
    overlap = intl.Intersection(french).GetArea()
    print(f"公共租界 {intl.GetArea() / 1e6:.2f} km²，法租界 {french.GetArea() / 1e6:.2f} km²，"
          f"两者重叠 {overlap:.0f} m²")
    french = french.Difference(intl)   # 防止边界数据重叠

    # ---- 研究范围
    concessions = intl.Union(french)
    frame = concessions.Buffer(FRAME_BUFFER_M, 8)
    env = frame.GetEnvelope()
    to_wgs = osr.CoordinateTransformation(UTM, WGS)
    ll = to_wgs.TransformPoint(env[0], env[2])[:2]
    ur = to_wgs.TransformPoint(env[1], env[3])[:2]
    bbox_wgs = [ll[0] - 0.01, ll[1] - 0.01, ur[0] + 0.01, ur[1] + 0.01]

    # ---- OSM
    tmp = load_osm(bbox_wgs)
    osm = ogr.Open(str(tmp))

    # 河流：OSM 的河流水面多边形多数没有中文名，
    # 先取全部河流水面，再用名为黄浦江/苏州河的河道中心线挑出相连的水面
    centre = {"黄浦江": [], "苏州河": []}
    ln = osm.GetLayerByName("lines")
    ln.SetAttributeFilter("waterway IS NOT NULL AND name IN ('黄浦江', '苏州河', '吴淞江')")
    for f in ln:
        centre["苏州河" if f.GetField("name") != "黄浦江" else "黄浦江"].append(f.GetGeometryRef().Clone())
    ln.SetAttributeFilter(None)
    mp = osm.GetLayerByName("multipolygons")
    mp.SetAttributeFilter("natural = 'water' AND other_tags LIKE '%\"water\"=>\"river\"%'")
    river_polys = [f.GetGeometryRef().Clone() for f in mp]
    # 逐块保留（不先合并），否则交汇处相连的水面会被整体归给一条河
    river_parts = [p for g in river_polys for p in parts(g) if p.Intersects(frame)]
    centre_geom = {nm: union_all(ls).Intersection(frame) for nm, ls in centre.items() if ls}
    owner = {}
    for idx, p in enumerate(river_parts):
        hits = [nm for nm, cl in centre_geom.items() if p.Intersects(cl)]
        if hits:
            owner[idx] = "黄浦江" if "黄浦江" in hits else hits[0]
    rivers = {}
    for nm, cl in centre_geom.items():
        picked = [river_parts[i] for i, o in owner.items() if o == nm]
        geom = union_all(picked) if picked else None
        # 水面多边形没覆盖到的河段，用中心线外扩补上（苏州河约 50-70 m 宽）
        cl_buf = cl.Buffer(30 if nm == "苏州河" else 150, 4)
        geom = cl_buf if geom is None else geom.Union(cl_buf.Difference(geom.Buffer(60, 4)))
        rivers[nm] = geom.Intersection(frame)
    if "黄浦江" in rivers and "苏州河" in rivers:
        rivers["苏州河"] = rivers["苏州河"].Difference(rivers["黄浦江"])
    print("河流：", {k: f"{v.GetArea() / 1e6:.2f} km²" for k, v in rivers.items()})
    water = union_all([g for g in rivers.values() if g and not g.IsEmpty()])

    # 道路：按名称汇总 OSM 线
    roads_by_name = {}
    ln = osm.GetLayerByName("lines")
    ln.SetAttributeFilter("highway IS NOT NULL AND name IS NOT NULL")
    for f in ln:
        g = f.GetGeometryRef().Clone()
        roads_by_name.setdefault(f.GetField("name"), []).append(g)

    # ---- 华界初稿
    rest = frame.Difference(concessions).Difference(water)
    cutter = union_all([line_utm(c).Buffer(2, 2) for c in CUT_LINES.values()])
    rest = rest.Difference(cutter)
    zones = {k: [] for k in SEEDS}
    unassigned = []
    seed_pts = {k: pt_utm(*v) for k, v in SEEDS.items()}
    for p in parts(rest):
        hit = [k for k, s in seed_pts.items() if p.Contains(s)]
        if hit:
            zones[hit[0]].append(p)
        else:
            unassigned.append(p)
    # 未命中种子的小碎片并入相邻面积最大的分区
    for p in unassigned:
        best, best_len = None, 0
        for k, ps in zones.items():
            if not ps:
                continue
            shared = p.Buffer(5, 2).Intersection(union_all(ps)).GetArea()
            if shared > best_len:
                best, best_len = k, shared
        if best:
            zones[best].append(p)
    zones = {k: close_slivers(union_all(v), 3) for k, v in zones.items() if v}
    for k, v in zones.items():
        print(f"华界·{k}：{v.GetArea() / 1e6:.2f} km²")

    # ---- 写 GeoPackage
    if OUT_GPKG.exists():
        OUT_GPKG.unlink()
    out = ogr.GetDriverByName("GPKG").CreateDataSource(str(OUT_GPKG))

    lyr = new_layer(out, "研究范围", ogr.wkbMultiPolygon, [("说明", ogr.OFTString)])
    add_feat(lyr, as_multi(frame), 说明=f"两租界外扩 {FRAME_BUFFER_M} m（初稿）")

    lyr = new_layer(out, "分区", ogr.wkbMultiPolygon, [
        ("分区", ogr.OFTString), ("大类", ogr.OFTString), ("来源", ogr.OFTString),
        ("状态", ogr.OFTString), ("面积_km2", ogr.OFTReal)])
    src_h = "Henriot, Stanford CIDR (CC BY 3.0)"
    add_feat(lyr, as_multi(intl), 分区="公共租界", 大类="租界", 来源=src_h + " 1899-1943",
             状态="权威数据", 面积_km2=round(intl.GetArea() / 1e6, 2))
    add_feat(lyr, as_multi(french), 分区="法租界", 大类="租界", 来源=src_h + " 1849-1943 各期合并",
             状态="权威数据", 面积_km2=round(french.GetArea() / 1e6, 2))
    for k, g in zones.items():
        add_feat(lyr, as_multi(g), 分区=k, 大类="华界", 来源="据 1928/1931 年地图绘制",
                 状态="初稿·待核对", 面积_km2=round(g.GetArea() / 1e6, 2))

    lyr = new_layer(out, "租界分期", ogr.wkbMultiPolygon, [("租界", ogr.OFTString), ("时期", ogr.OFTString)])
    for k, g in is_periods.items():
        add_feat(lyr, as_multi(g), 租界="公共租界", 时期=k)
    for k, g in fc_periods.items():
        add_feat(lyr, as_multi(g), 租界="法租界", 时期=k)

    lyr = new_layer(out, "河流", ogr.wkbMultiPolygon, [("名称", ogr.OFTString), ("来源", ogr.OFTString)])
    for k, g in rivers.items():
        add_feat(lyr, as_multi(g), 名称=k, 来源="OpenStreetMap (ODbL)，现代河道")

    # 城墙旧址：人民路 + 中华路（上海县城城墙 1912-1914 拆除后筑路）
    wall = [g for nm in ("人民路", "中华路") for g in roads_by_name.get(nm, [])]
    if wall:
        lyr = new_layer(out, "城墙旧址", ogr.wkbMultiLineString, [("说明", ogr.OFTString)])
        add_feat(lyr, as_multi(union_all(wall), "line"),
                 说明="上海县城城墙旧址（1912-1914 拆城筑路，今人民路、中华路）")

    # 历史道路（单独的 gpkg）
    out = None
    if OUT_ROADS.exists():
        OUT_ROADS.unlink()
    out = ogr.GetDriverByName("GPKG").CreateDataSource(str(OUT_ROADS))
    lyr = new_layer(out, "历史道路", ogr.wkbMultiLineString, [
        ("旧名_外文", ogr.OFTString), ("旧名_中文", ogr.OFTString), ("使用年代", ogr.OFTString),
        ("研究时段内", ogr.OFTString), ("今名", ogr.OFTString), ("路段", ogr.OFTString),
        ("匹配状态", ogr.OFTString), ("路名表序号", ogr.OFTInteger)])
    unmatched = []
    n_ok = n_seg = 0
    for s in streets:
        geoms = roads_by_name.get(s["今名_主名"])
        if not geoms:
            unmatched.append(s)
            continue
        g = as_multi(union_all(geoms), "line").Intersection(frame)
        if g.IsEmpty():
            unmatched.append(s)
            continue
        status = "整条匹配" if not s["路段"] else f"整条匹配·需裁剪为{s['路段']}"
        n_ok += 1
        n_seg += bool(s["路段"])
        add_feat(lyr, as_multi(g, "line"), 旧名_外文=s["旧名_外文"], 旧名_中文=s["旧名_中文"],
                 使用年代=s["使用年代"], 研究时段内=s["研究时段内"], 今名=s["今名"],
                 路段=s["路段"], 匹配状态=status, 路名表序号=s["序号"])
    with open(NAME_DIR / "道路匹配_未匹配清单.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(streets[0].keys()))
        w.writeheader()
        w.writerows(unmatched)
    print(f"历史道路：匹配 {n_ok} 条（其中 {n_seg} 条只对应部分路段），未匹配 {len(unmatched)} 条；"
          f"研究时段内未匹配 {sum(u['研究时段内'] == '是' for u in unmatched)} 条")

    out = None
    osm = None
    tmp.unlink(missing_ok=True)
    print("已写出：", OUT_GPKG, "和", OUT_ROADS)


if __name__ == "__main__":
    main()
