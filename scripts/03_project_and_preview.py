"""
用 底图.gpkg 生成：
  1) GIS/上海文学地图.qgz           QGIS 工程（已配好样式，可直接打开编辑/核对）
  2) GIS/预览/矢量底图预览.html      白底矢量底图网页预览（folium）

运行：
  "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" -X utf8 03_project_and_preview.py
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GPKG = ROOT / "矢量底图" / "底图.gpkg"
ROADS_GPKG = ROOT / "矢量底图" / "历史道路.gpkg"   # 由 02 脚本生成，不在公开仓库中
MAP_DIR = ROOT / "历史底图"
PREVIEW = ROOT / "预览"
PROJECT = ROOT / "上海文学地图.qgz"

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


# ====================================================================== QGIS 工程
def build_qgis_project():
    from qgis.core import (
        QgsApplication, QgsProject, QgsVectorLayer, QgsRasterLayer, QgsCoordinateReferenceSystem,
        QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsFillSymbol, QgsLineSymbol,
        QgsPalLayerSettings, QgsTextFormat, QgsVectorLayerSimpleLabeling, QgsTextBufferSettings,
        QgsSingleSymbolRenderer,
    )
    from qgis.PyQt.QtGui import QColor, QFont

    qgs = QgsApplication([], False)
    qgs.initQgis()
    proj = QgsProject.instance()
    proj.clear()
    proj.setCrs(QgsCoordinateReferenceSystem("EPSG:32651"))
    proj.setFileName(str(PROJECT))
    root = proj.layerTreeRoot()

    def vlayer(name, title, path=GPKG):
        lyr = QgsVectorLayer(f"{path}|layername={name}", title, "ogr")
        assert lyr.isValid(), name
        return lyr

    def label(lyr, expr, size=8, color="#333333", italic=False, placement=None):
        s = QgsPalLayerSettings()
        s.fieldName = expr
        s.isExpression = True
        fmt = QgsTextFormat()
        f = QFont("Microsoft YaHei")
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
        if placement is not None:
            s.placement = placement
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
        lyr.setLabelsEnabled(True)

    # --- 分区
    zones = vlayer("分区", "分区（租界=权威数据；华界=初稿待核对）")
    cats = []
    for name, color in ZONE_COLORS.items():
        dashed = name not in ("公共租界", "法租界")
        sym = QgsFillSymbol.createSimple({
            "color": color, "outline_color": EDGE, "outline_width": "0.4",
            "outline_style": "dash" if dashed else "solid",
        })
        cats.append(QgsRendererCategory(name, sym, name))
    zones.setRenderer(QgsCategorizedSymbolRenderer("分区", cats))
    label(zones, '"分区"', size=12, color="#444444")

    periods = vlayer("租界分期", "租界扩张分期（参考）")
    periods.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
        "color": "0,0,0,0", "outline_color": "#c0392b", "outline_width": "0.3", "outline_style": "dot"})))
    label(periods, '"租界" || \' \' || "时期"', size=7, color="#c0392b")

    water = vlayer("河流", "河流（OSM 现代河道）")
    water.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
        "color": WATER, "outline_style": "no"})))

    wall = vlayer("城墙旧址", "上海县城城墙旧址")
    wall.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({
        "line_color": "#8e5a2b", "line_width": "0.6", "line_style": "dash"})))

    roads = vlayer("历史道路", "历史道路（1910-1943 在用的旧名）", ROADS_GPKG)
    roads.setSubsetString("\"研究时段内\" = '是'")
    roads.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({
        "line_color": ROAD, "line_width": "0.35"})))
    label(roads, 'coalesce(nullif("旧名_外文", \'\'), "旧名_中文")', size=6.5, color="#555555", italic=True)

    frame = vlayer("研究范围", "研究范围（初稿）")
    frame.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
        "color": "0,0,0,0", "outline_color": "#999999", "outline_width": "0.3", "outline_style": "dash"})))

    g_vec = root.addGroup("矢量底图")
    for lyr in (roads, wall, water, zones, frame):
        proj.addMapLayer(lyr, False)
        g_vec.addLayer(lyr)
    proj.addMapLayer(periods, False)
    node = g_vec.addLayer(periods)
    node.setItemVisibilityChecked(False)

    g_ras = root.addGroup("历史地图（参考，默认隐藏）")
    for tif in sorted(MAP_DIR.rglob("*.tif")):
        r = QgsRasterLayer(str(tif), tif.parent.name)
        if r.isValid():
            r.renderer().setOpacity(0.7)
            proj.addMapLayer(r, False)
            g_ras.addLayer(r).setItemVisibilityChecked(False)
    bld = QgsVectorLayer(str(next((MAP_DIR / "1949前主要建筑_矢量").glob("*.shp"))), "1949前主要建筑（ENP-China, CC BY 4.0）", "ogr")
    proj.addMapLayer(bld, False)
    g_ras.addLayer(bld).setItemVisibilityChecked(False)

    osm = QgsRasterLayer("type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0",
                         "现代地图 OSM（默认隐藏）", "wms")
    proj.addMapLayer(osm, False)
    root.addLayer(osm).setItemVisibilityChecked(False)

    # 脚本生成的工程没有"上次的地图视图"，要指定打开时的默认范围，否则画布是空白
    from qgis.core import QgsReferencedRectangle
    ext = frame.extent()
    if ext.isEmpty():               # 偶发 gpkg 读取失败时退回到分区图层的范围
        ext = zones.extent()
    ext.grow(500)
    proj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(ext, proj.crs()))

    proj.writeEntry("Paths", "/Absolute", False)   # 使用相对路径，整个 GIS 文件夹可以拷走
    ok = proj.write()
    print("QGIS 工程：", PROJECT, "OK" if ok else "写入失败")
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
    if where:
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


def build_preview():
    import folium
    from folium.plugins import Fullscreen
    from osgeo import gdal

    zones = to_geojson("分区", simplify=2)
    rivers = to_geojson("河流", simplify=3)
    wall = to_geojson("城墙旧址", simplify=2)
    roads = to_geojson("历史道路", where="\"研究时段内\" = '是'", simplify=3,
                       keep={"旧名_外文", "旧名_中文", "使用年代", "今名", "匹配状态"}, path=ROADS_GPKG)
    periods = to_geojson("租界分期", simplify=2)
    frame = to_geojson("研究范围", simplify=5)

    m = folium.Map(location=[31.235, 121.47], zoom_start=13, tiles=None, control_scale=True,
                   prefer_canvas=True)
    m.get_root().header.add_child(folium.Element(
        "<style>.leaflet-container{background:#ffffff !important}</style>"))

    folium.TileLayer("OpenStreetMap", name="现代地图 (OSM)", show=False, overlay=True).add_to(m)

    # 历史扫描图（第 1 步生成的预览 PNG），默认隐藏
    report_file = PREVIEW / "检查报告.json"     # 由 01 脚本生成；没有就不加历史图
    report = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else []
    for item in report:
        if "WGS84范围" not in item:
            continue
        name = Path(item["文件"]).parent.name
        png = PREVIEW / "overlays" / f"{name}.png"
        if png.exists():
            ovl = folium.raster_layers.ImageOverlay(
                image=str(png), bounds=item["WGS84范围"], name=f"历史图：{name}",
                opacity=0.7, show=False, zindex=1)
            ovl.url = f"overlays/{png.name}"
            ovl.add_to(m)

    def zone_style(feat):
        p = feat["properties"]
        draft = p.get("大类") == "华界"
        return {"fillColor": ZONE_COLORS.get(p["分区"], "#eeeeee"), "fillOpacity": 0.85,
                "color": EDGE, "weight": 1.2, "dashArray": "6 4" if draft else None}

    folium.GeoJson(frame, name="研究范围（初稿）",
                   style_function=lambda f: {"fill": False, "color": "#aaaaaa", "weight": 1,
                                             "dashArray": "4 4"}).add_to(m)
    folium.GeoJson(zones, name="分区", style_function=zone_style,
                   tooltip=folium.GeoJsonTooltip(["分区", "大类", "状态", "面积_km2", "来源"],
                                                 aliases=["分区", "大类", "状态", "面积 km²", "来源"])).add_to(m)
    folium.GeoJson(periods, name="租界扩张分期（参考）", show=False,
                   style_function=lambda f: {"fill": False, "color": "#c0392b", "weight": 1,
                                             "dashArray": "2 3"},
                   tooltip=folium.GeoJsonTooltip(["租界", "时期"])).add_to(m)
    folium.GeoJson(rivers, name="河流",
                   style_function=lambda f: {"fillColor": WATER, "fillOpacity": 1, "stroke": False},
                   tooltip=folium.GeoJsonTooltip(["名称"])).add_to(m)
    folium.GeoJson(wall, name="上海县城城墙旧址",
                   style_function=lambda f: {"color": "#8e5a2b", "weight": 2, "dashArray": "5 4"},
                   tooltip=folium.GeoJsonTooltip(["说明"])).add_to(m)
    folium.GeoJson(roads, name="历史道路（1910-1943）",
                   style_function=lambda f: {"color": ROAD, "weight": 1.3, "opacity": 0.9},
                   highlight_function=lambda f: {"color": "#d35400", "weight": 4},
                   tooltip=folium.GeoJsonTooltip(["旧名_外文", "旧名_中文", "使用年代", "今名", "匹配状态"],
                                                 aliases=["旧名", "旧中文名", "使用年代", "今名", "匹配"])
                   ).add_to(m)

    # 分区名称标注
    from osgeo import ogr
    for ft in zones["features"]:
        g = ogr.CreateGeometryFromJson(json.dumps(ft["geometry"])).PointOnSurface()
        folium.Marker([g.GetY(), g.GetX()], icon=folium.DivIcon(
            html=f'<div style="font:600 14px \'Microsoft YaHei\',sans-serif;color:#444;'
                 f'text-shadow:0 0 3px #fff,0 0 3px #fff;white-space:nowrap;'
                 f'transform:translate(-50%,-50%)">{ft["properties"]["分区"]}</div>')).add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    Fullscreen().add_to(m)
    m.get_root().html.add_child(folium.Element("""
    <div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:#fff;padding:8px 12px;
                border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.3);font:12px 'Microsoft YaHei',sans-serif;
                line-height:1.6">
      实线边框 = 租界（Henriot/Stanford 数据）　虚线边框 = 华界分区初稿（待核对）<br>
      历史图透明度 <input id="opa" type="range" min="0" max="100" value="70" style="vertical-align:middle">
    </div>
    <script>
      document.addEventListener('DOMContentLoaded', function () {
        document.getElementById('opa').addEventListener('input', function (e) {
          document.querySelectorAll('img.leaflet-image-layer').forEach(function (img) {
            img.style.opacity = e.target.value / 100; });
        });
      });
    </script>"""))
    out = PREVIEW / "矢量底图预览.html"
    m.save(str(out))
    print("预览：", out, f"{out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    import sys
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("all", "preview"):
        build_preview()
    if what in ("all", "project"):
        build_qgis_project()
