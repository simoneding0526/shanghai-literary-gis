"""
05  校正 1928 年租界扩张图（Stanford qc372gw5495 / Virtual Shanghai ID 33）的西北部

Stanford 版配准在市中心、虹口、杨树浦、法租界都在 10 m 以内，但在曹家渡、长宁路（Brenan Road）、
万航渡路（Jessfield Road）一带整体偏西北 20–50 m。本脚本：

1. 读 scripts/1928_校正点.csv：人工在 0.5 m/像素 对照图上读出的偏差（历史图位置 − 真实位置，米），
   真实位置取 1910–1943 年已存在、今天仍在的道路交叉口（OSM 几何）和苏州河河道；
2. 在全图其余部分（距最近的非零测量点 > 1.5 km）补 0 偏差锚点——这些区域已逐点核对过，不需要改；
3. 用带平滑的薄板样条（scipy RBF）插值出平滑校正面；
4. 在原图像素网格上生成控制点（原坐标 + 校正量），用 TPS 从 ID_33.tif 重采样一次。

输出：历史底图/1928_租界扩张图/Shanghai_1928_corrected.tif（8 位 JPEG + 内部掩膜）、1928_校正报告.json
用法：python 05_refine_1928.py
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal, osr
from scipy.interpolate import RBFInterpolator

gdal.UseExceptions()
ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "历史底图" / "1928_租界扩张图"
SRC = DIR / "ID_33.tif"
OUT = DIR / "Shanghai_1928_corrected.tif"
REPORT = DIR / "1928_校正报告.json"
PTS = Path(__file__).with_name("1928_校正点.csv")
EPSG = 32651
ANCHOR_STEP, ANCHOR_CLEAR = 1500.0, 1500.0     # 0 偏差锚点间距、离非零点的最小距离（米）
GCP_STEP = 120                                 # 控制点网格间距（原图像素，约 330 m）


def correction_model():
    rows = list(csv.DictReader(PTS.open(encoding="utf-8")))
    P = np.array([[float(r["x_utm51n"]), float(r["y_utm51n"])] for r in rows])
    D = np.array([[float(r["偏差东_米"]), float(r["偏差北_米"])] for r in rows])
    src = gdal.Open(str(SRC))
    gt = src.GetGeoTransform()
    x0, x1 = gt[0], gt[0] + gt[1] * src.RasterXSize
    y1, y0 = gt[3], gt[3] + gt[5] * src.RasterYSize
    moved = P[np.hypot(*D.T) > 10]
    anchors = [(x, y) for x in np.arange(x0, x1 + 1, ANCHOR_STEP) for y in np.arange(y0, y1 + 1, ANCHOR_STEP)
               if np.hypot(*(moved - (x, y)).T).min() > ANCHOR_CLEAR]
    A = np.array(anchors)
    allP = np.vstack([P, A])
    allC = np.vstack([-D, np.zeros((len(A), 2))])          # 校正量 = 真实 − 历史图 = −偏差
    rbf = RBFInterpolator(allP / 1000.0, allC, kernel="thin_plate_spline", smoothing=0.5)
    fit = rbf(P / 1000.0)
    resid = np.hypot(*(fit + D).T)
    return rbf, rows, resid, len(A)


def main():
    rbf, rows, resid, n_anchor = correction_model()
    print(f"校正点 {len(rows)} 个 + 0 偏差锚点 {n_anchor} 个；平滑后残差中位数 {np.median(resid):.1f} m，最大 {resid.max():.1f} m")

    src = gdal.Open(str(SRC))
    gt = src.GetGeoTransform()
    W, H = src.RasterXSize, src.RasterYSize
    # 先转成 8 位，并把扫描黑边标成透明
    byte = gdal.Translate("/vsimem/b.vrt", src, format="VRT", outputType=gdal.GDT_Byte, bandList=[1, 2, 3], noData="none")
    nb = "/vsimem/nb.tif"
    gdal.Nearblack(nb, byte, format="GTiff", setAlpha=True, nearDist=15)

    px = np.array([(x, y) for x in list(range(0, W, GCP_STEP)) + [W] for y in list(range(0, H, GCP_STEP)) + [H]], float)
    geo = np.c_[gt[0] + px[:, 0] * gt[1], gt[3] + px[:, 1] * gt[5]]
    corr = rbf(geo / 1000.0)
    g2 = geo + corr
    mag = np.hypot(*corr.T)
    print(f"控制点 {len(px)} 个；校正量最大 {mag.max():.1f} m，超过 10 m 的面积约 {(mag > 10).mean() * 100:.1f}% 图幅")

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(EPSG)
    gcps = [gdal.GCP(float(X), float(Y), 0, float(x), float(y)) for (x, y), (X, Y) in zip(px, g2)]
    vrt = gdal.Translate("/vsimem/g.vrt", nb, format="VRT", GCPs=gcps, outputSRS=srs.ExportToWkt())
    tmp = OUT.with_suffix(".tmp.tif")
    print("重采样（TPS）…")
    gdal.Warp(str(tmp), vrt, dstSRS=f"EPSG:{EPSG}", xRes=gt[1], yRes=abs(gt[5]), tps=True,
              resampleAlg="cubic", srcAlpha=True, dstAlpha=True, multithread=True,
              warpOptions=["NUM_THREADS=ALL_CPUS"], creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=YES"],
              callback=gdal.TermProgress_nocb)
    gdal.Translate(str(OUT), str(tmp), bandList=[1, 2, 3], maskBand=4,
                   creationOptions=["TILED=YES", "COMPRESS=JPEG", "JPEG_QUALITY=90", "PHOTOMETRIC=YCBCR", "BIGTIFF=IF_SAFER"])
    tmp.unlink()
    ds = gdal.Open(str(OUT), gdal.GA_Update)
    ds.BuildOverviews("AVERAGE", [2, 4, 8, 16, 32])
    ds = None

    REPORT.write_text(json.dumps({
        "原图": "Stanford qc372gw5495 / Virtual Shanghai ID 33（ID_33.tif）",
        "方法": "人工对照 1910–43 年已存在道路交叉口（OSM 几何）与苏州河河道读偏差；平滑薄板样条校正面；TPS 重采样",
        "校正点": [{**r, "平滑后残差_米": round(float(e), 1)} for r, e in zip(rows, resid)],
        "零偏差锚点数": n_anchor, "锚点间距_米": ANCHOR_STEP,
        "最大校正量_米": round(float(mag.max()), 1), "坐标系": f"EPSG:{EPSG}",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完成：{OUT}  {OUT.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    sys.exit(main())
