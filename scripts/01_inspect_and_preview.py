"""
检查下载的历史底图（坐标系、范围），并生成一个 folium 叠加预览网页。

运行方式（用 QGIS 自带的 Python）：
    "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" 01_inspect_and_preview.py

输出：
    GIS/预览/overlays/*.png   每幅历史地图的降采样 Web 墨卡托 PNG（带透明通道）
    GIS/预览/preview.html     可在浏览器打开的预览地图（图层可切换、可调透明度）
"""
import json
import sys
from pathlib import Path

import folium
from folium.plugins import Fullscreen
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()

ROOT = Path(__file__).resolve().parents[1]          # .../GIS
MAP_DIR = ROOT / "历史底图"
OUT_DIR = ROOT / "预览"
OVL_DIR = OUT_DIR / "overlays"
OVL_DIR.mkdir(parents=True, exist_ok=True)

PREVIEW_WIDTH = 2400   # 预览 PNG 的宽度（像素）；最终网站会改用瓦片，保留全分辨率


def wgs84_bounds(ds):
    """返回 [[south, west], [north, east]]（WGS84）。"""
    gt = ds.GetGeoTransform()
    w, h = ds.RasterXSize, ds.RasterYSize
    corners = [(gt[0] + x * gt[1] + y * gt[2], gt[3] + x * gt[4] + y * gt[5])
               for x, y in [(0, 0), (w, 0), (0, h), (w, h)]]
    src = osr.SpatialReference(wkt=ds.GetProjection())
    dst = osr.SpatialReference()
    dst.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, dst)
    pts = [tr.TransformPoint(x, y)[:2] for x, y in corners]
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    return [[min(lats), min(lons)], [max(lats), max(lons)]]


def make_overlay(tif: Path, out_png: Path):
    """重投影到 EPSG:3857 并降采样为带透明通道的 PNG，返回 WGS84 范围。"""
    tmp = out_png.with_suffix(".tmp.tif")
    src = gdal.Open(str(tif))
    band_count = src.RasterCount
    has_palette = src.GetRasterBand(1).GetColorTable() is not None
    dtype = src.GetRasterBand(1).DataType

    if has_palette:
        # 调色板图像先展开为 RGB
        src = gdal.Translate("", src, format="VRT", rgbExpand="rgb")
        band_count = src.RasterCount

    # 斯坦福这批 RGBA 图的第 4 波段是透明通道，但没有标注为 Alpha，这里补上
    has_alpha = band_count == 4
    if has_alpha:
        src = gdal.Translate("", src, format="VRT")
        src.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)

    # 非 8 位图像：数值超出 0-255 时才拉伸，否则直接转为 8 位
    scale = None
    if dtype != gdal.GDT_Byte:
        n_color = band_count - 1 if has_alpha else band_count
        ranges = [src.GetRasterBand(i).ComputeRasterMinMax(True) for i in range(1, n_color + 1)]
        if max(mx for _, mx in ranges) > 255:
            scale = [[mn, mx, 0, 255] for mn, mx in ranges]
    if scale:
        src = gdal.Translate("", src, format="VRT", outputType=gdal.GDT_Byte, scaleParams=scale)

    warp_opts = gdal.WarpOptions(
        dstSRS="EPSG:3857", width=PREVIEW_WIDTH, height=0,
        resampleAlg="near" if has_palette else "bilinear",
        dstAlpha=not has_alpha, outputType=gdal.GDT_Byte, format="GTiff",
    )
    gdal.Warp(str(tmp), src, options=warp_opts)
    # 原图配准旋转后留下的黑色边框是"实心"的（透明通道=255），
    # 用 nearblack 从图像四边向内识别近黑色的边框并设为透明
    tmp2 = out_png.with_suffix(".nb.tif")
    gdal.Nearblack(str(tmp2), str(tmp), format="GTiff", setAlpha=True, nearDist=15)
    tmp.unlink(missing_ok=True)
    tmp = tmp2
    warped = gdal.Open(str(tmp))
    bounds = wgs84_bounds(warped)
    gdal.Translate(str(out_png), warped, format="PNG")
    warped = None
    tmp.unlink(missing_ok=True)
    for extra in out_png.parent.glob(out_png.name + ".aux.xml"):
        extra.unlink()
    return bounds, band_count, has_palette


def main():
    report = []
    rasters = sorted(MAP_DIR.rglob("*.tif"))
    vectors = sorted(MAP_DIR.rglob("*.shp"))
    if not rasters and not vectors:
        sys.exit(f"在 {MAP_DIR} 下没有找到 .tif 或 .shp")

    m = folium.Map(location=[31.23, 121.47], zoom_start=13, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="现代地图 (OSM)").add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles &copy; Esri", name="现代地图 (浅灰)", max_zoom=16,
    ).add_to(m)

    all_bounds = []
    for tif in rasters:
        label = tif.parent.name if tif.parent != MAP_DIR else tif.stem
        ds = gdal.Open(str(tif))
        srs = osr.SpatialReference(wkt=ds.GetProjection())
        epsg = srs.GetAuthorityCode(None)
        info = {
            "文件": str(tif.relative_to(ROOT)),
            "像素": f"{ds.RasterXSize} x {ds.RasterYSize}",
            "波段": ds.RasterCount,
            "坐标系": f"EPSG:{epsg}" if epsg else srs.GetName(),
        }
        ds = None
        png = OVL_DIR / f"{label}.png"
        bounds, _, has_palette = make_overlay(tif, png)
        info["WGS84范围"] = bounds
        info["调色板"] = has_palette
        report.append(info)
        all_bounds.extend(bounds)
        ovl = folium.raster_layers.ImageOverlay(
            image=str(png), bounds=bounds, name=f"历史图：{label}",
            opacity=0.75, interactive=False, cross_origin=False, zindex=1,
            show=(label.startswith("1926_中区")),
        )
        # folium 默认把图片以 base64 内嵌进 HTML；改为引用相对路径，网页文件更小
        ovl.url = f"overlays/{png.name}"
        ovl.add_to(m)

    for shp in vectors:
        label = shp.parent.name if shp.parent != MAP_DIR else shp.stem
        ds = ogr.Open(str(shp))
        lyr = ds.GetLayer(0)
        srs = lyr.GetSpatialRef()
        dst = osr.SpatialReference()
        dst.ImportFromEPSG(4326)
        dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        if srs is not None:
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        tr = osr.CoordinateTransformation(srs, dst) if srs is not None else None
        defn = lyr.GetLayerDefn()
        fields = [defn.GetFieldDefn(i).GetName() for i in range(defn.GetFieldCount())]
        feats = []
        for f in lyr:
            g = f.GetGeometryRef()
            if g is None:
                continue
            g = g.Clone()
            if tr is not None:
                g.Transform(tr)
            feats.append({
                "type": "Feature",
                "geometry": json.loads(g.ExportToJson()),
                "properties": {k: f.GetField(k) for k in fields},
            })
        report.append({
            "文件": str(shp.relative_to(ROOT)),
            "要素数": len(feats),
            "字段": fields,
            "坐标系": srs.GetName() if srs is not None else "未知",
            "前2条": [ft["properties"] for ft in feats[:2]],
        })
        gj = {"type": "FeatureCollection", "features": feats}
        (OUT_DIR / f"{label}.geojson").write_text(json.dumps(gj, ensure_ascii=False), encoding="utf-8")
        folium.GeoJson(
            gj, name=f"矢量：{label}",
            marker=folium.CircleMarker(radius=3, color="#b03a2e", fill=True, fill_opacity=0.8, weight=1),
            tooltip=folium.GeoJsonTooltip(fields=fields[:4]) if fields else None,
            show=False,
        ).add_to(m)

    if all_bounds:
        lats = [b[0] for b in all_bounds]
        lons = [b[1] for b in all_bounds]
        m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])

    folium.LayerControl(collapsed=False).add_to(m)
    Fullscreen().add_to(m)

    # 透明度滑块：作用于所有历史图层
    slider = """
    <div style="position:fixed;bottom:24px;left:12px;z-index:9999;background:#fff;padding:8px 12px;
                border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.3);font:13px sans-serif">
      历史图透明度 <input id="opa" type="range" min="0" max="100" value="75" style="vertical-align:middle">
    </div>
    <script>
      document.addEventListener('DOMContentLoaded', function () {
        document.getElementById('opa').addEventListener('input', function (e) {
          document.querySelectorAll('img.leaflet-image-layer').forEach(function (img) {
            img.style.opacity = e.target.value / 100;
          });
        });
      });
    </script>
    """
    m.get_root().html.add_child(folium.Element(slider))

    out_html = OUT_DIR / "preview.html"
    m.save(str(out_html))
    (OUT_DIR / "检查报告.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("预览已生成：", out_html)


if __name__ == "__main__":
    main()
