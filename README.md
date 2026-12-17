# 英文小说里的上海：历史地图底图（1910s–1940s）

*Place-Names, Space and the Senses in English-Language Fiction about Shanghai, 1910s–1940s: A Corpus-Based Historical GIS Study*

这是一个研究项目的地图部分。我们把 1910–1940 年代英文小说里写到的上海地名，标到当时的历史地图上，再看这些地名落在 **公共租界、法租界还是华界**。

这个仓库目前提供的是 **底图**，也就是小说地名还没放上去之前的那张「地图」：

- 两幅已经对准现代经纬度的历史地图：**1918 年《Map of Shanghai》** 和 **1928 年上海租界扩张图**；
- 租界和华界的分区、黄浦江和苏州河、老县城城墙的位置；
- 一个可以直接打开的 QGIS 工程，**中文版和英文版各一套**。

![底图预览](docs/img/矢量底图.png)

> **English summary.** This repository holds the base map for a study of place-names in English-language fiction about Shanghai. It contains two georeferenced historical maps (1918 and 1928), the boundaries of the International Settlement, the French Concession and the Chinese districts, and ready-made QGIS projects in Chinese and English. See "只想看历史地图" below for the quickest way to open the maps.

---

## 怎么用

### 只想看历史地图（5 分钟）

1. 打开 [Release「历史地图数据包 v1」](https://github.com/simoneding0526/shanghai-literary-gis/releases/tag/data-v1)，下载：
   - `map_1918_ncdn.zip`：1918 年地图（27 MB）
   - `map_1928_corrected.zip`：1928 年地图（21 MB）
2. 解压，把里面的 `.tif` 文件拖进 [QGIS](https://qgis.org/download/)（免费软件）或 ArcGIS。

地图会自动出现在正确的位置，不需要再手动对齐，可以直接和现代地图叠在一起看。

### 想打开完整的项目地图

完整工程里还有租界分区、河流、城墙和英文标注。需要先安装 QGIS，再运行几条命令准备数据，步骤都写在 **[使用教程](docs/使用教程.md)** 里，没有 GIS 基础也能照着做。

---

## 这两幅地图有多准

历史地图本身就有绘制误差，又经过扫描和变形，所以都需要「对准」（配准）到现代坐标上。

| 地图 | 来源 | 对准后的误差 |
|---|---|---|
| 1918 年《Map of Shanghai》（字林西报出版） | 美国国会图书馆高清扫描 | 一般在 6 米左右，九成地方在 11 米以内 |
| 1928 年上海租界扩张图 | Virtual Shanghai / 斯坦福大学 | 大部分地方在 10 米以内 |

做法：拿「1910–1940 年代就有、今天还在的道路」和苏州河岸作为参照，测量历史地图在各处偏了多少，再把它拉回来。1928 年地图原来在曹家渡、长宁路一带偏了 20–50 米，已经校正。浦东和图幅最边缘参照物少，误差会稍大一些。

---

## 分区是怎么划的

| 分区 | 依据 | 状态 |
|---|---|---|
| 公共租界 | 学术数据集（Henriot / 斯坦福），取 1899–1943 年的最终范围 | 可靠 |
| 法租界 | 同上，取 1914–1943 年的最终范围 | 可靠 |
| 南市、闸北、浦东、沪西（华界） | 由我们自己划出的初稿 | **还在核对** |

需要注意：

- 1914 年以前，法租界比图上画的要小。
- 1943 年以后租界已经收回。
- 沪西的「越界筑路」地区（今华山路、番禺路一带）目前算作华界，是否单独列出还没有定。

---

## 文件夹里有什么

```
├─ 上海文学地图.qgz              QGIS 工程（中文版），双击打开
├─ Shanghai_Literary_Map_EN.qgz  QGIS 工程（英文版）
├─ docs/使用教程.md               从安装软件到打开地图的完整教程
├─ scripts/                      准备数据用的脚本（教程里会讲怎么运行）
├─ 矢量底图/底图.gpkg            分区、河流、城墙、研究范围
├─ 边界数据/                     租界历次扩张的边界
├─ 地名/                         以后录入小说地名用的表格模板
└─ 历史底图/、OSM/、预览/         这几个文件夹不在仓库里，运行脚本后会自动下载或生成
```

历史地图没有直接放进仓库，是因为文件太大（1928 年原图有 400 MB），超过了 GitHub 的单个文件上限，不是版权原因。所以把它们放在了 Release 里。

所有图层用的都是同一个坐标系：**EPSG:32651（WGS 84 / UTM 51N）**。

---

## 数据来源与许可

使用或发布本项目的成果时，请注明以下来源：

| 数据 | 来源 | 许可 |
|---|---|---|
| 1918 年《Map of Shanghai》（North-China Daily News & Herald 出版） | 扫描：Library of Congress, Geography and Map Division（G7824.S2 1918 .W3）；配准参考：Virtual Shanghai / Stanford（<https://purl.stanford.edu/wj954zx7303>）；本项目重新配准 | 公共领域 |
| 1928 年上海租界扩张图（及 1926、1931 年参考图） | Virtual Shanghai Project，Stanford Digital Repository（如 <https://purl.stanford.edu/qc372gw5495>）；本项目校正了西北部 | 公共领域 |
| 租界各期边界 | Christian Henriot, Stanford Center for Interdisciplinary Research, *Grave Reform in Modern China*（如 <https://purl.stanford.edu/yp257hp8403>） | CC BY 3.0 |
| 1949 年前主要建筑 | ENP-China Project, Benoît Maré（<https://purl.stanford.edu/pz281fq4592>） | CC BY 4.0 |
| 河流、城墙旧址、道路位置 | © OpenStreetMap contributors，经 Geofabrik 下载 | ODbL 1.0 |
| 新旧路名对照 | Shanghai Story Map（<https://shanghaistorymap.com/concessions/street-names/>），整理自《上海地名志》 | **未获再发布授权，不包含在本仓库中** |

- 从 OpenStreetMap 派生的图层（`底图.gpkg` 里的「河流」「城墙旧址」）按 ODbL 共享。
- 本仓库的代码和文档采用 MIT 许可（见 [LICENSE](LICENSE)），数据按上表各自的许可。
