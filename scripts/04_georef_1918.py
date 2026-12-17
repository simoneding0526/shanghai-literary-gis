"""
04  配准 1918 年《Map of Shanghai》高清增强版

原理：Stanford / Virtual Shanghai 已经配准过同一张图（分辨率较低，druid wj954zx7303）。
本脚本用 SIFT 特征匹配在「高清版」和「Stanford 配准版」之间自动找几百个同名点，
把 Stanford 版的坐标转移到高清版上，再用多项式变换重采样到 EPSG:32651。
左上角的 Rubicon 道路插图（比例尺和位置都不同）以及图框外的纸边会被裁掉。

用法（QGIS 自带 Python）：
  python-qgis-ltr.bat -X utf8 04_georef_1918.py [高清原图路径]
默认原图路径：仓库上一级文件夹里的「1918年上海地图(英文) 增强.tiff」
"""
import sys
import json
from pathlib import Path

import numpy as np
import cv2
from osgeo import gdal, osr, ogr

gdal.UseExceptions()
ROOT = Path(__file__).resolve().parents[1]
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "1918年上海地图(英文) 增强.tiff"
REF = ROOT / "历史底图" / "1918_斯坦福配准参考" / "ID_72.tif"
OUT_DIR = ROOT / "历史底图" / "1918_上海地图"
OUT = OUT_DIR / "Shanghai_1918_NCDN.tif"
REPORT = OUT_DIR / "配准报告.json"
EPSG = 32651
OUT_RES = 1.2          # 输出分辨率（米/像素）；原图约 1.1 m
WORK_W = 6000          # 匹配时把高清图缩到这个宽度

# 原图像素坐标（17835×9103）中的有效地图范围：图框以内，去掉左上角插图
MAP_POLY_PX = [(200, 2600), (2950, 2600), (3360, 2390), (3360, 390),
               (17620, 390), (17620, 8655), (200, 8655)]


def read_gray(ds, width=None):
    w = width or ds.RasterXSize
    h = round(ds.RasterYSize * w / ds.RasterXSize)
    bands = [ds.GetRasterBand(i + 1).ReadAsArray(buf_xsize=w, buf_ysize=h) for i in range(3)]
    rgb = np.dstack(bands).astype(np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), w / ds.RasterXSize


def sift(img, n):
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    det = cv2.SIFT_create(nfeatures=n)
    return det.detectAndCompute(clahe.apply(img), None)


def poly_terms(x, y, order):
    t = [np.ones_like(x)]
    for o in range(1, order + 1):
        for i in range(o + 1):
            t.append(x ** (o - i) * y ** i)
    return np.stack(t, 1)


def cv_rmse(px, geo, order, k=5):
    """k 折交叉验证的残差（米）：衡量在没参与拟合的点上的精度"""
    idx = np.random.default_rng(0).permutation(len(px))
    errs = []
    sx, sy = px[:, 0] / 1e4, px[:, 1] / 1e4
    for f in range(k):
        te = idx[f::k]
        tr = np.setdiff1d(idx, te)
        A = poly_terms(sx[tr], sy[tr], order)
        cx = np.linalg.lstsq(A, geo[tr, 0], rcond=None)[0]
        cy = np.linalg.lstsq(A, geo[tr, 1], rcond=None)[0]
        B = poly_terms(sx[te], sy[te], order)
        errs.append(np.hypot(B @ cx - geo[te, 0], B @ cy - geo[te, 1]))
    e = np.concatenate(errs)
    return float(np.sqrt((e ** 2).mean())), float(np.percentile(e, 90))


def main():
    print("读取图像 …")
    src = gdal.Open(str(SRC))
    ref = gdal.Open(str(REF))
    g_src, s_src = read_gray(src, WORK_W)
    g_ref, _ = read_gray(ref)
    # Stanford 版图外是黑色，去掉其关键点
    ref_mask = (g_ref > 20).astype(np.uint8) * 255
    ref_mask = cv2.erode(ref_mask, np.ones((25, 25), np.uint8))

    print("提取 SIFT 特征 …")
    kp1, d1 = sift(g_src, 60000)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    kp2, d2 = cv2.SIFT_create(nfeatures=60000).detectAndCompute(clahe.apply(g_ref), ref_mask)
    print(f"  高清图 {len(kp1)} 个特征点，参考图 {len(kp2)} 个")

    matcher = cv2.FlannBasedMatcher({"algorithm": 1, "trees": 5}, {"checks": 64})
    pairs = matcher.knnMatch(d1, d2, k=2)
    good = [m for m, n in pairs if m.distance < 0.75 * n.distance]
    p1 = np.float32([kp1[m.queryIdx].pt for m in good])
    p2 = np.float32([kp2[m.trainIdx].pt for m in good])
    H, inl = cv2.findHomography(p1, p2, cv2.RANSAC, 8.0, maxIters=20000)
    inl = inl.ravel().astype(bool)
    p1, p2 = p1[inl], p2[inl]
    print(f"  比值检验后 {len(good)} 对，几何一致的 {len(p1)} 对")

    # 高清图全分辨率像素坐标，参考图像素 → UTM
    px = p1 / s_src
    gt = ref.GetGeoTransform()
    geo = np.stack([gt[0] + p2[:, 0] * gt[1] + p2[:, 1] * gt[2],
                    gt[3] + p2[:, 0] * gt[4] + p2[:, 1] * gt[5]], 1)

    # 只用有效地图范围内的点
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in MAP_POLY_PX + [MAP_POLY_PX[0]]:
        ring.AddPoint_2D(x, y)
    poly = ogr.Geometry(ogr.wkbPolygon)
    poly.AddGeometry(ring)
    keep = np.array([poly.Contains(ogr.CreateGeometryFromWkt(f"POINT ({x} {y})")) for x, y in px])
    px, geo = px[keep], geo[keep]

    # 用三阶多项式剔除残差大的匹配（> 3 倍中位数）
    for _ in range(3):
        A = poly_terms(px[:, 0] / 1e4, px[:, 1] / 1e4, 3)
        cx = np.linalg.lstsq(A, geo[:, 0], rcond=None)[0]
        cy = np.linalg.lstsq(A, geo[:, 1], rcond=None)[0]
        r = np.hypot(A @ cx - geo[:, 0], A @ cy - geo[:, 1])
        ok = r < max(3 * np.median(r), 6.0)
        px, geo = px[ok], geo[ok]

    # 网格均匀抽稀，避免点集中在密集街区
    cell = 400
    key = (px[:, 0] // cell).astype(int) * 1000 + (px[:, 1] // cell).astype(int)
    _, first = np.unique(key, return_index=True)
    px, geo = px[first], geo[first]
    print(f"  最终控制点 {len(px)} 个")

    stats = {o: cv_rmse(px, geo, o) for o in (1, 2, 3)}
    for o, (rm, p90) in stats.items():
        print(f"  多项式 {o} 阶：交叉验证 RMSE {rm:.1f} m，90% 分位 {p90:.1f} m")
    order = min(stats, key=lambda o: stats[o][0])

    print(f"重采样（多项式 {order} 阶，{OUT_RES} m）…")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gcps = [gdal.GCP(float(g[0]), float(g[1]), 0, float(p[0]), float(p[1])) for p, g in zip(px, geo)]
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(EPSG)
    vrt = gdal.Translate("/vsimem/src.vrt", src, format="VRT", GCPs=gcps, outputSRS=srs.ExportToWkt())

    # 裁剪线：把像素多边形加密后用同一变换转到 UTM
    tr = gdal.Transformer(vrt, None, ["METHOD=GCP_POLYNOMIAL", f"MAX_GCP_ORDER={order}"])
    cut = ogr.Geometry(ogr.wkbLinearRing)
    pts = MAP_POLY_PX + [MAP_POLY_PX[0]]
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        for t in np.linspace(0, 1, 40, endpoint=False):
            ok, (X, Y, _) = tr.TransformPoint(0, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            cut.AddPoint_2D(X, Y)
    cut.CloseRings()
    cpoly = ogr.Geometry(ogr.wkbPolygon)
    cpoly.AddGeometry(cut)
    cut_path = "/vsimem/cut.geojson"
    drv = ogr.GetDriverByName("GeoJSON")
    cds = drv.CreateDataSource(cut_path)
    lyr = cds.CreateLayer("cut", srs, ogr.wkbPolygon)
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(cpoly)
    lyr.CreateFeature(f)
    cds = None

    tmp = OUT.with_suffix(".tmp.tif")
    gdal.Warp(str(tmp), vrt, dstSRS=f"EPSG:{EPSG}", xRes=OUT_RES, yRes=OUT_RES,
              polynomialOrder=order, resampleAlg="cubic", cutlineDSName=cut_path,
              cropToCutline=True, dstAlpha=True, multithread=True,
              warpOptions=["NUM_THREADS=ALL_CPUS"], creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"],
              callback=gdal.TermProgress_nocb)
    # JPEG 压缩 + 内部掩膜，体积约为无损的 1/8
    gdal.Translate(str(OUT), str(tmp), bandList=[1, 2, 3], maskBand=4,
                   creationOptions=["TILED=YES", "COMPRESS=JPEG", "JPEG_QUALITY=88",
                                    "PHOTOMETRIC=YCBCR", "BIGTIFF=IF_SAFER"],
                   callback=gdal.TermProgress_nocb)
    gdal.Unlink(str(tmp)) if str(tmp).startswith("/vsimem") else tmp.unlink()
    ds = gdal.Open(str(OUT), gdal.GA_Update)
    ds.BuildOverviews("AVERAGE", [2, 4, 8, 16, 32])
    ds = None

    # 控制点另存一份，方便在 QGIS 里检查
    gpkg = OUT_DIR / "控制点.gpkg"
    if gpkg.exists():
        gpkg.unlink()
    gds = ogr.GetDriverByName("GPKG").CreateDataSource(str(gpkg))
    gl = gds.CreateLayer("控制点", srs, ogr.wkbPoint)
    for n in ("原图X", "原图Y"):
        gl.CreateField(ogr.FieldDefn(n, ogr.OFTReal))
    for p, g in zip(px, geo):
        f = ogr.Feature(gl.GetLayerDefn())
        f["原图X"], f["原图Y"] = float(p[0]), float(p[1])
        f.SetGeometry(ogr.CreateGeometryFromWkt(f"POINT ({g[0]} {g[1]})"))
        gl.CreateFeature(f)
    gds = None

    REPORT.write_text(json.dumps({
        "原图": SRC.name, "参考": "Stanford wj954zx7303 / Virtual Shanghai ID 72",
        "控制点数": int(len(px)), "选用多项式阶数": order,
        "交叉验证误差_米": {str(o): {"RMSE": round(v[0], 2), "P90": round(v[1], 2)} for o, v in stats.items()},
        "输出分辨率_米": OUT_RES, "坐标系": f"EPSG:{EPSG}",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完成：{OUT}  {OUT.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
