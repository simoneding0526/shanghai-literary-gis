"""
用 底图.gpkg 和两幅历史底本（1918、1928）生成：
  中文版  GIS/上海文学地图.qgz                    + GIS/预览/矢量底图预览.html
  英文版  GIS/Shanghai_Literary_Map_EN.qgz         + GIS/预览/Shanghai_basemap_EN.html
网页预览里的历史地图用瓦片（GIS/预览/tiles/），放大时能看到原图细节；第一次运行会自动切瓦片。

运行：
  "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" -X utf8 03_project_and_preview.py [all|tiles|preview|project] [zh|en|both]
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GPKG = ROOT / "矢量底图" / "底图.gpkg"
ROADS_GPKG = ROOT / "矢量底图" / "历史道路.gpkg"   # 由 02 脚本生成，不在公开仓库中
MAP_DIR = ROOT / "历史底图"
PREVIEW = ROOT / "预览"
TILES = PREVIEW / "tiles"
TILE_ZOOM = "11-17"

# 历史底本：只用这两幅（1926、1931 年的图仍在 历史底图/ 里，但不再放进工程和预览）
BASE_MAPS = [
    {"key": "1918", "file": next((p for p in (MAP_DIR / "1918_上海地图" / "Shanghai_1918_NCDN.tif",
                                              MAP_DIR / "1918_斯坦福配准参考" / "ID_72.tif")   # 高清版缺失时退回斯坦福版
                                   if p.exists()), MAP_DIR / "1918_上海地图" / "Shanghai_1918_NCDN.tif"),
     "zh": "1918 上海地图（字林西报，工部局许可出版）",
     "en": "Map of Shanghai, 1918 (North-China Daily News & Herald)"},
    {"key": "1928", "file": next((p for p in (MAP_DIR / "1928_租界扩张图" / "Shanghai_1928_corrected.tif",
                                              MAP_DIR / "1928_租界扩张图" / "ID_33.tif")   # 校正版缺失时退回 Stanford 原版
                                   if p.exists()), MAP_DIR / "1928_租界扩张图" / "ID_33.tif"),
     "zh": "1928 上海租界扩张图",
     "en": "Plan of Shanghai, 1928 (concession extensions)"},
]

ZONE_COLORS = {          # 分区浅色填充
    "公共租界": "#cfe2f3",
    "法租界": "#f4d9e5",
    "南市": "#fbe6c4",
    "闸北": "#e1edcd",
    "浦东": "#e5dff1",
    "沪西": "#d3ede7",
}
EDGE = "#5b5b5b"
WATER = "#bcdcf0"
ROAD = "#9a9a9a"

# ---------------------------------------------------------------- 英文名称（采用 1910–40 年代英文文献的通行拼法）
EN_ZONE = {
    "公共租界": "International Settlement",
    "法租界": "French Concession",
    "南市": "Nantao (Chinese City)",
    "闸北": "Chapei",
    "浦东": "Pootung",
    "沪西": "Western District",
}
EN_VALUE = {
    "租界": "Foreign settlement", "华界": "Chinese-administered",
    "权威数据": "Authoritative (Henriot / Stanford)", "初稿·待核对": "Draft, to be checked",
    "据 1928/1931 年地图绘制": "Drawn from the 1928/1931 maps",
    "黄浦江": "Whangpoo River", "苏州河": "Soochow Creek", "吴淞江": "Woosung River",
}

TEXT = {
    "zh": {
        "project": ROOT / "上海文学地图.qgz",
        "html": PREVIEW / "矢量底图预览.html",
        "font": "Microsoft YaHei",
        "grp_vec": "矢量底图", "grp_ras": "历史底本（默认隐藏，可调透明度）",
        "zones": "分区（租界=权威数据；华界=初稿待核对）", "periods": "租界扩张分期（参考）",
        "water": "河流（OSM 现代河道）", "wall": "上海县城城墙旧址",
        "roads": "历史道路（1910-1943 在用的旧名）", "frame": "研究范围（初稿）",
        "bld": "1949前主要建筑（ENP-China, CC BY 4.0）", "osm": "现代地图 OSM（默认隐藏）",
        "zone_label": '"分区"',
        "period_label": '"租界" || \' \' || "时期"',
        "road_label": 'coalesce(nullif("旧名_外文", \'\'), "旧名_中文")',
        "osm_web": "现代地图 (OSM)", "zones_web": "分区", "periods_web": "租界扩张分期（参考）",
        "water_web": "河流", "wall_web": "上海县城城墙旧址", "roads_web": "历史道路（1910-1943）",
        "frame_web": "研究范围（初稿）",
        "zone_tip": (["分区", "大类", "状态", "面积_km2", "来源"], ["分区", "大类", "状态", "面积 km²", "来源"]),
        "road_tip": (["旧名_外文", "旧名_中文", "使用年代", "今名", "匹配状态"], ["旧名", "旧中文名", "使用年代", "今名", "匹配"]),
        "legend": "实线边框 = 租界（Henriot/Stanford 数据）　虚线边框 = 华界分区初稿（待核对）",
        "opacity": "历史底本透明度",
        "attr": "历史地图：Virtual Shanghai / Stanford（公共领域）；1918 年图扫描：美国国会图书馆",
    },
    "en": {
        "project": ROOT / "Shanghai_Literary_Map_EN.qgz",
        "html": PREVIEW / "Shanghai_basemap_EN.html",
        "font": "Segoe UI",
        "grp_vec": "Vector base map", "grp_ras": "Historical base maps (hidden by default)",
        "zones": "Districts (settlements = authoritative; Chinese districts = draft)",
        "periods": "Settlement extensions by period (reference)",
        "water": "Rivers (modern course, OSM)", "wall": "Site of the old city wall",
        "roads": "Historical streets (names in use 1910–1943)", "frame": "Study area (draft)",
        "bld": "Major buildings before 1949 (ENP-China, CC BY 4.0)",
        "osm": "Modern map, OSM (hidden by default)",
        "zone_label": '"name_en"',
        "period_label": '"name_en"',
        "road_label": '"旧名_外文"',
        "osm_web": "Modern map (OSM)", "zones_web": "Districts", "periods_web": "Settlement extensions (reference)",
        "water_web": "Rivers", "wall_web": "Old city wall (demolished 1912–14)",
        "roads_web": "Historical streets (1910–1943)", "frame_web": "Study area (draft)",
        "zone_tip": (["name_en", "category_en", "status_en", "面积_km2"], ["District", "Type", "Status", "Area km²"]),
        "road_tip": (["旧名_外文", "使用年代", "今名", "匹配状态"], ["Historical name", "In use", "Present-day name", "OSM match"]),
        "legend": "Solid outline = foreign settlements (Henriot / Stanford data) &nbsp; "
                  "Dashed outline = Chinese districts (draft, to be checked)",
        "opacity": "Historical map opacity",
        "attr": "Historical maps: Virtual Shanghai / Stanford (public domain); 1918 scan: Library of Congress",
    },
}


def period_en(zh_name, period):
    return ("International Settlement " if zh_name == "公共租界" else "French Concession ") + \
        period.replace("扩张区", " extension").replace("-", "–")


# ====================================================================== 瓦片
def build_tiles(force=False):
    """把两幅历史底本切成 XYZ 瓦片（WebP），供网页预览使用"""
    import shutil
    import tempfile
    from osgeo import gdal
    from osgeo_utils import gdal2tiles
    gdal.UseExceptions()
    for bm in BASE_MAPS:
        out = TILES / bm["key"]
        if out.exists() and not force:
            print("瓦片已存在，跳过：", bm["key"])
            continue
        if not bm["file"].exists():
            print("缺少底本，跳过：", bm["file"])
            continue
        tmp = PREVIEW / f"_tiles_src_{bm['key']}.tif"
        src = gdal.Open(str(bm["file"]))
        b1 = src.GetRasterBand(1)
        if b1.GetMaskFlags() & gdal.GMF_PER_DATASET:          # 1918：内部掩膜 → alpha
            vrt = gdal.Translate("/vsimem/a.vrt", src, format="VRT", bandList=[1, 2, 3, "mask"])
            vrt.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
            gdal.Translate(str(tmp), vrt, creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=YES"])
        else:                                                 # 1928：16 位、黑边 → 8 位 + alpha
            vrt = gdal.Translate("/vsimem/b.vrt", src, format="VRT", outputType=gdal.GDT_Byte,
                                 bandList=[1, 2, 3], noData="none")
            gdal.Nearblack(str(tmp), vrt, format="GTiff", setAlpha=True, nearDist=15,
                           creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=YES"])
        print(f"切瓦片 {bm['key']}（{TILE_ZOOM} 级）…")
        # gdal2tiles 在含中文的路径下建不了文件夹：先切到系统临时目录（纯英文路径），再整体移过来
        work = Path(tempfile.mkdtemp(prefix="tiles_"))
        gdal2tiles.main(["gdal2tiles", "--xyz", "-z", TILE_ZOOM, "-w", "none", "-r", "average",
                         "--tiledriver=WEBP", "--webp-quality=82", "--processes=6", "-q",
                         str(tmp), str(work / bm["key"])])
        TILES.mkdir(parents=True, exist_ok=True)
        if out.exists():
            shutil.rmtree(out)
        shutil.move(str(work / bm["key"]), str(out))
        shutil.rmtree(work, ignore_errors=True)
        tmp.unlink()
        n = sum(1 for _ in out.rglob("*.webp"))
        size = sum(f.stat().st_size for f in out.rglob("*.webp")) / 1e6
        print(f"  {n} 张瓦片，{size:.0f} MB")


# ====================================================================== QGIS 工程
def build_qgis_project(lang):
    from qgis.core import (
        QgsApplication, QgsProject, QgsVectorLayer, QgsRasterLayer, QgsCoordinateReferenceSystem,
        QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsFillSymbol, QgsLineSymbol,
        QgsPalLayerSettings, QgsTextFormat, QgsVectorLayerSimpleLabeling, QgsTextBufferSettings,
        QgsSingleSymbolRenderer, QgsReferencedRectangle, QgsField,
    )
    from qgis.PyQt.QtGui import QColor, QFont
    from qgis.PyQt.QtCore import QMetaType

    T = TEXT[lang]
    qgs = QgsApplication([], False)
    qgs.initQgis()
    proj = QgsProject.instance()
    proj.clear()
    proj.setCrs(QgsCoordinateReferenceSystem("EPSG:32651"))
    proj.setFileName(str(T["project"]))
    root = proj.layerTreeRoot()

    def vlayer(name, title, path=GPKG):
        lyr = QgsVectorLayer(f"{path}|layername={name}", title, "ogr")
        assert lyr.isValid(), name
        return lyr

    def add_virtual(lyr, name, expr):
        """英文版用「虚拟字段」显示英文名，不改动 gpkg 数据本身"""
        lyr.addExpressionField(expr, QgsField(name, QMetaType.Type.QString))

    def case_expr(field, mapping, default=None):
        parts = " ".join(f"WHEN \"{field}\" = '{k}' THEN '{v}'" for k, v in mapping.items())
        return f"CASE {parts} ELSE {default or chr(34) + field + chr(34)} END"

    def label(lyr, expr, size=8, color="#333333", italic=False):
        s = QgsPalLayerSettings()
        s.fieldName = expr
        s.isExpression = True
        fmt = QgsTextFormat()
        f = QFont(T["font"])
        f.setItalic(italic)
        fmt.setFont(f)
        fmt.setSize(size)
        fmt.setColor(QColor(color))
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(0.8)
        buf.setColor(QColor("white"))
        fmt.setBuffer(buf)
        s.setFormat(fmt)
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
        lyr.setLabelsEnabled(True)

    # --- 分区
    zones = vlayer("分区", T["zones"])
    if lang == "en":
        add_virtual(zones, "name_en", case_expr("分区", EN_ZONE))
        add_virtual(zones, "category_en", case_expr("大类", EN_VALUE))
        add_virtual(zones, "status_en", case_expr("状态", EN_VALUE))
    cats = []
    for name, color in ZONE_COLORS.items():
        dashed = name not in ("公共租界", "法租界")
        sym = QgsFillSymbol.createSimple({
            "color": color, "outline_color": EDGE, "outline_width": "0.4",
            "outline_style": "dash" if dashed else "solid",
        })
        cats.append(QgsRendererCategory(name, sym, EN_ZONE[name] if lang == "en" else name))
    zones.setRenderer(QgsCategorizedSymbolRenderer("分区", cats))
    label(zones, T["zone_label"], size=12, color="#444444")

    periods = vlayer("租界分期", T["periods"])
    if lang == "en":
        add_virtual(periods, "name_en",
                    "CASE WHEN \"租界\" = '公共租界' THEN 'International Settlement ' ELSE 'French Concession ' END"
                    " || replace(replace(\"时期\", '扩张区', ' extension'), '-', '–')")
    periods.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
        "color": "0,0,0,0", "outline_color": "#c0392b", "outline_width": "0.3", "outline_style": "dot"})))
    label(periods, T["period_label"], size=7, color="#c0392b")

    water = vlayer("河流", T["water"])
    if lang == "en":
        add_virtual(water, "name_en", case_expr("名称", EN_VALUE))
    water.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
        "color": WATER, "outline_style": "no"})))

    wall = vlayer("城墙旧址", T["wall"])
    wall.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({
        "line_color": "#8e5a2b", "line_width": "0.6", "line_style": "dash"})))

    frame = vlayer("研究范围", T["frame"])
    frame.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
        "color": "0,0,0,0", "outline_color": "#999999", "outline_width": "0.3", "outline_style": "dash"})))

    vec_layers = [wall, water, zones, frame]
    if ROADS_GPKG.exists():
        roads = vlayer("历史道路", T["roads"], ROADS_GPKG)
        roads.setSubsetString("\"研究时段内\" = '是'")
        roads.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({
            "line_color": ROAD, "line_width": "0.35"})))
        label(roads, T["road_label"], size=6.5, color="#555555", italic=True)
        vec_layers.insert(0, roads)
    else:
        print("  （没有 历史道路.gpkg，先运行 02 脚本；本次工程里不含道路图层）")

    g_vec = root.addGroup(T["grp_vec"])
    for lyr in vec_layers:
        proj.addMapLayer(lyr, False)
        g_vec.addLayer(lyr)
    proj.addMapLayer(periods, False)
    g_vec.addLayer(periods).setItemVisibilityChecked(False)

    g_ras = root.addGroup(T["grp_ras"])
    bld_shp = next((MAP_DIR / "1949前主要建筑_矢量").glob("*.shp"), None)
    if bld_shp:
        bld = QgsVectorLayer(str(bld_shp), T["bld"], "ogr")
        proj.addMapLayer(bld, False)
        g_ras.addLayer(bld).setItemVisibilityChecked(False)
    for bm in BASE_MAPS:
        if not bm["file"].exists():
            print("  缺少底本：", bm["file"])
            continue
        r = QgsRasterLayer(str(bm["file"]), bm[lang])
        if r.isValid():
            r.renderer().setOpacity(0.75)
            proj.addMapLayer(r, False)
            g_ras.addLayer(r).setItemVisibilityChecked(False)

    osm = QgsRasterLayer("type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0",
                         T["osm"], "wms")
    proj.addMapLayer(osm, False)
    root.addLayer(osm).setItemVisibilityChecked(False)

    # 脚本生成的工程没有"上次的地图视图"，要指定打开时的默认范围，否则画布是空白
    ext = frame.extent()
    if ext.isEmpty():               # 偶发 gpkg 读取失败时退回到分区图层的范围
        ext = zones.extent()
    ext.grow(500)
    proj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(ext, proj.crs()))

    proj.writeEntry("Paths", "/Absolute", False)   # 使用相对路径，整个 GIS 文件夹可以拷走
    ok = proj.write()
    print("QGIS 工程：", T["project"].name, "OK" if ok else "写入失败")
    qgs.exitQgis()


# ====================================================================== folium 预览
_DS = {}


def to_geojson(layer_name, where=None, simplify=0.0, keep=None, path=GPKG):
    from osgeo import ogr, osr
    ogr.UseExceptions()
    if path not in _DS:                 # 每个 gpkg 只打开一次，避免反复打开句柄
        _DS[path] = ogr.Open(str(path))
    lyr = _DS[path].GetLayerByName(layer_name)
    lyr.ResetReading()
    lyr.SetAttributeFilter(where)
    src = lyr.GetSpatialRef()
    dst = osr.SpatialReference()
    dst.ImportFromEPSG(4326)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, dst)
    defn = lyr.GetLayerDefn()
    fields = [defn.GetFieldDefn(i).GetName() for i in range(defn.GetFieldCount())]
    feats = []
    for f in lyr:
        g = f.GetGeometryRef().Clone()
        if simplify:
            g = g.SimplifyPreserveTopology(simplify)
        g.Transform(tr)
        props = {k: f.GetField(k) for k in fields if keep is None or k in keep}
        feats.append({"type": "Feature", "geometry": json.loads(g.ExportToJson(["COORDINATE_PRECISION=6"])),
                      "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def build_preview(lang):
    import folium
    from folium.plugins import Fullscreen
    from osgeo import ogr

    T = TEXT[lang]
    en = lang == "en"
    zones = to_geojson("分区", simplify=2)
    rivers = to_geojson("河流", simplify=3)
    wall = to_geojson("城墙旧址", simplify=2)
    periods = to_geojson("租界分期", simplify=2)
    frame = to_geojson("研究范围", simplify=5)
    roads = None
    if ROADS_GPKG.exists():
        roads = to_geojson("历史道路", where="\"研究时段内\" = '是'", simplify=3,
                           keep={"旧名_外文", "旧名_中文", "使用年代", "今名", "匹配状态"}, path=ROADS_GPKG)
    if en:   # 网页里加英文属性
        for ft in zones["features"]:
            p = ft["properties"]
            p["name_en"] = EN_ZONE[p["分区"]]
            p["category_en"] = EN_VALUE.get(p["大类"], p["大类"])
            p["status_en"] = EN_VALUE.get(p["状态"], p["状态"])
        for ft in rivers["features"]:
            ft["properties"]["名称"] = EN_VALUE.get(ft["properties"]["名称"], ft["properties"]["名称"])
        for ft in wall["features"]:
            ft["properties"]["说明"] = "Site of the Shanghai county-town wall (demolished 1912–14; " \
                                     "today Renmin Road and Zhonghua Road)"
        for ft in periods["features"]:
            p = ft["properties"]
            p["租界"], p["时期"] = period_en(p["租界"], p["时期"]).rsplit(" ", 1)
        if roads:
            seg_en = {"东段": "east", "西段": "west", "南段": "south", "北段": "north", "中段": "middle"}
            roads["features"] = [ft for ft in roads["features"] if ft["properties"]["旧名_外文"]]
            for ft in roads["features"]:
                p = ft["properties"]
                s = p["匹配状态"] or ""
                if s == "整条匹配":
                    p["匹配状态"] = "whole street"
                elif "需裁剪" in s:     # 「整条匹配·需裁剪为东段」：只对应今天这条路的一段
                    p["匹配状态"] = f"needs trimming to {seg_en.get(s[-2:], s[-2:])} section"

    m = folium.Map(location=[31.235, 121.47], zoom_start=13, tiles=None, control_scale=True,
                   prefer_canvas=True, max_zoom=18)
    m.get_root().header.add_child(folium.Element(
        "<style>.leaflet-container{background:#ffffff !important}</style>"))
    if en:
        m.get_root().header.add_child(folium.Element('<meta http-equiv="Content-Language" content="en">'))

    folium.TileLayer("OpenStreetMap", name=T["osm_web"], show=False, overlay=True).add_to(m)

    # 历史底本瓦片（默认隐藏，统一用 histmap 类名，方便透明度滑块控制）
    for bm in BASE_MAPS:
        if (TILES / bm["key"]).exists():
            folium.TileLayer(tiles=f"tiles/{bm['key']}/{{z}}/{{x}}/{{y}}.webp", attr=T["attr"],
                             name=bm[lang], overlay=True, show=False, opacity=0.75,
                             min_zoom=11, max_zoom=18, max_native_zoom=17, className="histmap").add_to(m)

    def zone_style(feat):
        p = feat["properties"]
        draft = p.get("大类") == "华界"
        return {"fillColor": ZONE_COLORS.get(p["分区"], "#eeeeee"), "fillOpacity": 0.85,
                "color": EDGE, "weight": 1.2, "dashArray": "6 4" if draft else None}

    folium.GeoJson(frame, name=T["frame_web"],
                   style_function=lambda f: {"fill": False, "color": "#aaaaaa", "weight": 1,
                                             "dashArray": "4 4"}).add_to(m)
    zf, za = T["zone_tip"]
    folium.GeoJson(zones, name=T["zones_web"], style_function=zone_style,
                   tooltip=folium.GeoJsonTooltip(zf, aliases=za)).add_to(m)
    folium.GeoJson(periods, name=T["periods_web"], show=False,
                   style_function=lambda f: {"fill": False, "color": "#c0392b", "weight": 1,
                                             "dashArray": "2 3"},
                   tooltip=folium.GeoJsonTooltip(["租界", "时期"],
                                                 aliases=["Settlement", "Period"] if en else None)).add_to(m)
    folium.GeoJson(rivers, name=T["water_web"],
                   style_function=lambda f: {"fillColor": WATER, "fillOpacity": 1, "stroke": False},
                   tooltip=folium.GeoJsonTooltip(["名称"], aliases=["River"] if en else None)).add_to(m)
    folium.GeoJson(wall, name=T["wall_web"],
                   style_function=lambda f: {"color": "#8e5a2b", "weight": 2, "dashArray": "5 4"},
                   tooltip=folium.GeoJsonTooltip(["说明"], aliases=["Note"] if en else None)).add_to(m)
    if roads:
        rf, ra = T["road_tip"]
        folium.GeoJson(roads, name=T["roads_web"],
                       style_function=lambda f: {"color": ROAD, "weight": 1.3, "opacity": 0.9},
                       highlight_function=lambda f: {"color": "#d35400", "weight": 4},
                       tooltip=folium.GeoJsonTooltip(rf, aliases=ra)).add_to(m)

    # 分区名称标注
    for ft in zones["features"]:
        g = ogr.CreateGeometryFromJson(json.dumps(ft["geometry"])).PointOnSurface()
        text = ft["properties"]["name_en"] if en else ft["properties"]["分区"]
        folium.Marker([g.GetY(), g.GetX()], icon=folium.DivIcon(
            html=f'<div style="font:600 14px \'{T["font"]}\',sans-serif;color:#444;'
                 f'text-shadow:0 0 3px #fff,0 0 3px #fff;white-space:nowrap;'
                 f'transform:translate(-50%,-50%)">{text}</div>')).add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    Fullscreen().add_to(m)
    m.get_root().html.add_child(folium.Element(f"""
    <div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:#fff;padding:8px 12px;
                border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.3);font:12px '{T["font"]}',sans-serif;
                line-height:1.6">
      {T["legend"]}<br>
      {T["opacity"]} <input id="opa" type="range" min="0" max="100" value="75" style="vertical-align:middle">
    </div>
    <script>
      document.addEventListener('DOMContentLoaded', function () {{
        document.getElementById('opa').addEventListener('input', function (e) {{
          document.querySelectorAll('.histmap').forEach(function (el) {{
            el.style.opacity = e.target.value / 100; }});
        }});
      }});
    </script>"""))
    m.save(str(T["html"]))
    print("预览：", T["html"].name, f"{T['html'].stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    import sys
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    langs = {"zh": ["zh"], "en": ["en"]}.get(sys.argv[2] if len(sys.argv) > 2 else "both", ["zh", "en"])
    if what in ("all", "tiles"):
        build_tiles(force="--force" in sys.argv)
    if what in ("all", "preview"):
        for lg in langs:
            build_preview(lg)
    if what in ("all", "project"):
        if len(langs) == 1:
            build_qgis_project(langs[0])
        else:   # QGIS 在一个进程里只能初始化一次：每种语言单独开一个进程
            import subprocess
            for lg in langs:
                subprocess.run([sys.executable, "-X", "utf8", __file__, "project", lg], check=True)
