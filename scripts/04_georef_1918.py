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


def make_cutline(tr, srs):
    """把原图像素多边形（图框内、去掉插图）加密后用给定变换转到 UTM，写成裁剪线"""
    cut = ogr.Geometry(ogr.wkbLinearRing)
    pts = MAP_POLY_PX + [MAP_POLY_PX[0]]
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        for t in np.linspace(0, 1, 40, endpoint=False):
            _, (X, Y, _) = tr.TransformPoint(0, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            cut.AddPoint_2D(X, Y)
    cut.CloseRings()
    cpoly = ogr.Geometry(ogr.wkbPolygon)
    cpoly.AddGeometry(cut)
    path = "/vsimem/cut.geojson"
    cds = ogr.GetDriverByName("GeoJSON").CreateDataSource(path)
    lyr = cds.CreateLayer("cut", srs, ogr.wkbPolygon)
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(cpoly)
    lyr.CreateFeature(f)
    cds = None
    return path


# ---------------------------------------------------------------- 第二步：测量局部偏差
ROADS_GPKG = ROOT / "矢量底图" / "历史道路.gpkg"     # 02 脚本生成：1910–43 年就有、今天仍在的道路
BASE_GPKG = ROOT / "矢量底图" / "底图.gpkg"
M_RES, M_SEARCH, M_HALF = 2.0, 160, 700             # 米/像素；搜索 ±160 m；窗口 1.4 km


def _reference_lines(xmin, ymin, xmax, ymax):
    """把历史道路中心线 + 河岸线栅格化（2 m），作为「正确位置」"""
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(EPSG)
    w, h = int(round((xmax - xmin) / M_RES)), int(round((ymax - ymin) / M_RES))
    ds = gdal.GetDriverByName("MEM").Create("", w, h, 1, gdal.GDT_Byte)
    ds.SetGeoTransform((xmin, M_RES, 0, ymax, 0, -M_RES))
    ds.SetProjection(srs.ExportToWkt())
    rds = ogr.Open(str(ROADS_GPKG))
    gdal.RasterizeLayer(ds, [1], rds.GetLayer(0), burn_values=[255], options=["ALL_TOUCHED=TRUE"])
    bds = ogr.Open(str(BASE_GPKG))
    mem = ogr.GetDriverByName("MEM").CreateDataSource("b")
    bl = mem.CreateLayer("b", srs, ogr.wkbMultiLineString)
    for f in bds.GetLayerByName("河流"):
        nf = ogr.Feature(bl.GetLayerDefn())
        nf.SetGeometry(f.GetGeometryRef().GetBoundary())
        bl.CreateFeature(nf)
    gdal.RasterizeLayer(ds, [1], bl, burn_values=[255], options=["ALL_TOUCHED=TRUE"])
    return ds.GetRasterBand(1).ReadAsArray()


def _measure_one(path, cx, cy):
    """窗口内：历史图上的墨线（道路双线、河岸）与参考线做相关，求平移量（参考 − 历史图）"""
    m, H = M_SEARCH, M_HALF
    big = _reference_lines(cx - H - m, cy - H - m, cx + H + m, cy + H + m)
    dist = cv2.distanceTransform((big == 0).astype(np.uint8), cv2.DIST_L2, 5) * M_RES
    tgt = np.exp(-(dist / 8.0) ** 2).astype(np.float32)
    ds = gdal.Warp("", str(path), format="MEM", outputBounds=(cx - H, cy - H, cx + H, cy + H),
                   xRes=M_RES, yRes=M_RES, resampleAlg="average", dstAlpha=False)
    g = np.dstack([ds.GetRasterBand(i + 1).ReadAsArray() for i in range(3)]).astype(np.float32).mean(2)
    valid = g > 8
    bh = cv2.morphologyEx(g.astype(np.uint8), cv2.MORPH_BLACKHAT,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    tpl = ((bh > 25) & valid).astype(np.float32)
    if valid.mean() < 0.9 or tpl.sum() < 500:
        return None
    res = cv2.matchTemplate(tgt, tpl, cv2.TM_CCORR) / tpl.sum()
    _, mx, _, loc = cv2.minMaxLoc(res)
    r2 = res.copy()
    cv2.circle(r2, loc, int(40 / M_RES), float(res.min()), -1)
    base = float(np.median(res))
    ratio = (mx - base) / max(float(r2.max()) - base, 1e-6)
    sx, sy = loc[0] - m / M_RES, loc[1] - m / M_RES
    if ratio < 1.15 or abs(sx) >= m / M_RES - 1 or abs(sy) >= m / M_RES - 1:
        return None                                   # 峰值不明显或碰到搜索边界：不可靠
    return {"x": cx, "y": cy, "dx": sx * M_RES, "dy": -sy * M_RES}


def measure_field(path, step=600):
    """在整幅图上每 600 m 测一次偏差，剔除与邻近测量不一致（> 20 m）的点"""
    info = gdal.Info(str(path), format="json")["cornerCoordinates"]
    x0, y1 = info["upperLeft"]
    x1, y0 = info["lowerRight"]
    pts = []
    for x in np.arange(x0 + 800, x1 - 800, step):
        for y in np.arange(y0 + 800, y1 - 800, step):
            r = _measure_one(path, x, y)
            if r:
                pts.append(r)
        print(".", end="", flush=True)
    P = np.array([[p["x"], p["y"]] for p in pts])
    V = np.array([[p["dx"], p["dy"]] for p in pts])
    good = np.ones(len(pts), bool)
    for _ in range(3):
        new = good.copy()
        for i in range(len(pts)):
            d = np.hypot(*(P[good] - P[i]).T)
            nb = (d < 1300) & (d > 1)
            new[i] = nb.sum() >= 3 and np.hypot(*(V[i] - np.median(V[good][nb], axis=0))) < 20
        good = new
    return [p for p, g in zip(pts, good) if g]


def fit_correction(field):
    """用二次多项式拟合校正量（平滑、在没有测量点的浦东和图边也能合理外推），迭代剔除离群点"""
    P = np.array([[e["x"], e["y"]] for e in field])
    V = np.array([[e["dx"], e["dy"]] for e in field])
    c0 = P.mean(0)
    X, Y = (P[:, 0] - c0[0]) / 1e4, (P[:, 1] - c0[1]) / 1e4

    def robust_fit(idx, order):
        keep = idx.copy()
        for _ in range(4):
            A = poly_terms(X[keep], Y[keep], order)
            cx = np.linalg.lstsq(A, V[keep, 0], rcond=None)[0]
            cy = np.linalg.lstsq(A, V[keep, 1], rcond=None)[0]
            Aall = poly_terms(X, Y, order)
            r = np.hypot(Aall @ cx - V[:, 0], Aall @ cy - V[:, 1])
            keep = idx & (r < max(2.5 * np.median(r[idx]) * 1.4826, 8.0))
        return cx, cy, keep, r

    # 5 折交叉验证选阶数（2 或 3）
    folds = np.random.default_rng(0).permutation(len(P)) % 5
    cv = {}
    for order in (2, 3):
        errs = []
        for k in range(5):
            cx, cy, keep, _ = robust_fit(folds != k, order)
            te = (folds == k)
            A = poly_terms(X[te], Y[te], order)
            e = np.hypot(A @ cx - V[te, 0], A @ cy - V[te, 1])
            errs.append(e[e < np.percentile(e, 90)])       # 去掉每折最差的 10%（测量离群）
        cv[order] = float(np.sqrt((np.concatenate(errs) ** 2).mean()))
    order = min(cv, key=cv.get)
    cx, cy, keep, r = robust_fit(np.ones(len(P), bool), order)

    def model(x, y):
        a = poly_terms(np.array([(x - c0[0]) / 1e4]), np.array([(y - c0[1]) / 1e4]), order)
        return float((a @ cx)[0]), float((a @ cy)[0])

    mag = np.hypot(*V.T)
    return model, {"测量点数": int(len(P)), "用于拟合": int(keep.sum()), "校正面阶数": order,
                   "交叉验证_RMSE_米": {str(k): round(v, 1) for k, v in cv.items()},
                   "校正前_中位数_米": round(float(np.median(mag)), 1),
                   "校正前_P90_米": round(float(np.percentile(mag, 90)), 1),
                   "拟合残差_RMSE_米": round(float(np.sqrt((r[keep] ** 2).mean())), 1)}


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

    n_stage1 = len(px)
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
    cut_path = make_cutline(tr, srs)

    tmp = OUT.with_suffix(".tmp.tif")
    gdal.Warp(str(tmp), vrt, dstSRS=f"EPSG:{EPSG}", xRes=OUT_RES, yRes=OUT_RES,
              polynomialOrder=order, resampleAlg="cubic", cutlineDSName=cut_path,
              cropToCutline=True, dstAlpha=True, multithread=True,
              warpOptions=["NUM_THREADS=ALL_CPUS"], creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"],
              callback=gdal.TermProgress_nocb)

    # ---- 第二步：以现代地理为准校正（Stanford 版配准在图幅边缘有 40–60 m 偏差）
    refine = {}
    if ROADS_GPKG.exists():
        print("\n第二步：对照 1910–1943 年已存在的道路（OSM 几何）和河岸，测量局部偏差 …")
        f0 = measure_field(tmp)
        model, refine["拟合"] = fit_correction(f0)
        print(f"  可用测量点 {len(f0)} 个；校正前偏差中位数 {refine['拟合']['校正前_中位数_米']} m，"
              f"90% 分位 {refine['拟合']['校正前_P90_米']} m；拟合残差 RMSE {refine['拟合']['拟合残差_RMSE_米']} m")
        # 在原图上取规则网格，先用第一步的变换算坐标，再加上校正量，作为最终控制点（TPS 变换）
        grid = [(x, y) for x in range(250, src.RasterXSize, 350) for y in range(250, src.RasterYSize, 350)
                if poly.Contains(ogr.CreateGeometryFromWkt(f"POINT ({x} {y})"))]
        g2 = []
        for x, y in grid:
            _, (X, Y, _) = tr.TransformPoint(0, x, y)
            dx, dy = model(X, Y)
            g2.append((X + dx, Y + dy))
        gcps2 = [gdal.GCP(float(X), float(Y), 0, float(x), float(y)) for (x, y), (X, Y) in zip(grid, g2)]
        vrt = gdal.Translate("/vsimem/src2.vrt", src, format="VRT", GCPs=gcps2, outputSRS=srs.ExportToWkt())
        tr = gdal.Transformer(vrt, None, ["METHOD=GCP_TPS"])
        cut_path = make_cutline(tr, srs)
        tmp.unlink()
        gdal.Warp(str(tmp), vrt, dstSRS=f"EPSG:{EPSG}", xRes=OUT_RES, yRes=OUT_RES, tps=True,
                  resampleAlg="cubic", cutlineDSName=cut_path, cropToCutline=True, dstAlpha=True,
                  multithread=True, warpOptions=["NUM_THREADS=ALL_CPUS"],
                  creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"],
                  callback=gdal.TermProgress_nocb)
        f1 = measure_field(tmp)
        m1 = np.hypot([e["dx"] for e in f1], [e["dy"] for e in f1])
        refine["校正后"] = {"测量点数": len(f1), "偏差中位数_米": round(float(np.median(m1)), 1),
                         "偏差P90_米": round(float(np.percentile(m1, 90)), 1)}
        print(f"\n  校正后：偏差中位数 {refine['校正后']['偏差中位数_米']} m，90% 分位 {refine['校正后']['偏差P90_米']} m")
        px, geo = np.array(grid, float), np.array(g2)
    else:
        print("（没有 矢量底图/历史道路.gpkg，跳过第二步校正；先运行 02 脚本）")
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
        "原图": SRC.name,
        "第一步_转移Stanford配准": {
            "参考": "Stanford wj954zx7303 / Virtual Shanghai ID 72", "匹配点数": int(n_stage1),
            "选用多项式阶数": order,
            "相对Stanford版的交叉验证误差_米": {str(o): {"RMSE": round(v[0], 2), "P90": round(v[1], 2)}
                                        for o, v in stats.items()}},
        "第二步_对照现代地理校正": refine or "未执行",
        "最终控制点数": int(len(px)), "最终变换": "TPS" if refine else f"多项式 {order} 阶",
        "输出分辨率_米": OUT_RES, "坐标系": f"EPSG:{EPSG}",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完成：{OUT}  {OUT.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
