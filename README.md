**中文** | [English](README_EN.md)

# 1910–1940 年代英文上海书写的地名、空间与感官：历史 GIS 底图

本仓库为研究项目「1910–1940 年代英文上海书写的地名、空间与感官」（*Place-Names, Space and the Senses in English-Language Fiction about Shanghai, 1910s–1940s*）的地理信息系统（GIS）部分。项目将英文小说中出现的上海地名定位于同时期的历史地图，并按公共租界、法租界和华界三类区域进行统计与比较。

本仓库目前提供研究所需的底图数据，包括：

1. 已配准至现代坐标的两幅历史地图：1918 年《Map of Shanghai》与 1928 年上海租界扩张图；
2. 公共租界、法租界及华界各区的分区数据，黄浦江、苏州河河道，以及上海县城城墙旧址；
3. 已配置完成的 QGIS 工程文件，分中文版与英文版。

![底图预览](docs/img/矢量底图.png)

## 1. 使用方式

### 1.1 仅查看历史地图

1. 进入本仓库的 [Release「历史地图数据包 v1」](https://github.com/simoneding0526/shanghai-literary-gis/releases/tag/data-v1) 页面，下载以下两个文件：
   - `map_1918_ncdn.zip`：1918 年地图（27 MB）
   - `map_1928_corrected.zip`：1928 年地图（21 MB）
2. 解压后，将其中的 `.tif` 文件加载至 QGIS 或 ArcGIS。

上述文件内含坐标信息，加载后即位于正确的地理位置，无需另行配准，可直接与其他地图图层叠加。

### 1.2 使用完整工程

完整工程另含分区、河流、城墙旧址和历史道路等图层。安装与数据准备步骤详见《[使用手册](docs/使用手册.md)》。

## 2. 历史地图的配准精度

| 地图 | 来源 | 配准误差 |
|---|---|---|
| 1918 年《Map of Shanghai》（字林西报出版） | 美国国会图书馆高清扫描件 | 中位数约 6 米；90% 的检验点在 11 米以内 |
| 1928 年上海租界扩张图 | Virtual Shanghai / 斯坦福大学 | 绝大部分区域在 10 米以内 |

配准以 1910–1940 年代已存在且现今仍在的道路以及苏州河岸为参照。1918 年地图在全图范围内逐区测量偏差并加以校正；1928 年地图仅在曹家渡、长宁路一带存在 20–50 米的偏差，已作局部校正。浦东及图幅边缘参照物较少，误差可能略大。

## 3. 分区说明

| 分区 | 数据依据 | 状态 |
|---|---|---|
| 公共租界 | Henriot / 斯坦福大学边界数据集，取 1899–1943 年范围 | 定稿 |
| 法租界 | 同上，取 1914–1943 年范围 | 定稿 |
| 南市、闸北、浦东、沪西 | 本项目划定 | 初稿，待核对 |

说明：

- 法租界于 1914 年完成最后一次扩张，1910–1914 年间的实际范围小于本表所列范围。
- 1943 年租界收回后，上述租界范围不再适用。
- 沪西越界筑路区域（今华山路、番禺路一带）暂归入华界，是否单独列出尚待研究组确定。

## 4. 仓库内容

```
├─ 上海文学地图.qgz              QGIS 工程（中文版）
├─ Shanghai_Literary_Map_EN.qgz  QGIS 工程（英文版）
├─ docs/                         使用手册（中文、英文）
├─ scripts/                      数据准备脚本
├─ 矢量底图/底图.gpkg            分区、河流、城墙旧址、研究范围
├─ 边界数据/                     租界历次扩张边界
├─ 地名/                         地名录入表格模板
└─ 历史底图/、OSM/、预览/         不含于仓库，运行脚本后下载或生成
```

历史地图文件体积较大（1928 年原图约 400 MB），超出 GitHub 单个文件的大小限制，因此存放于 Release 页面，而非仓库主体。

全部数据采用同一坐标系：EPSG:32651（WGS 84 / UTM 51N）。

## 5. 数据来源与许可

使用或发布本项目成果时，请注明以下数据来源：

| 数据 | 来源 | 许可 |
|---|---|---|
| 1918 年《Map of Shanghai》（North-China Daily News & Herald 出版） | 扫描件：Library of Congress, Geography and Map Division（G7824.S2 1918 .W3）；配准参考：Virtual Shanghai / Stanford（<https://purl.stanford.edu/wj954zx7303>）；本项目重新配准 | 公共领域 |
| 1928 年上海租界扩张图（及 1926、1931 年参考图） | Virtual Shanghai Project，Stanford Digital Repository（如 <https://purl.stanford.edu/qc372gw5495>）；本项目对西北部作局部校正 | 公共领域 |
| 租界各期边界 | Christian Henriot, Stanford Center for Interdisciplinary Research, *Grave Reform in Modern China*（如 <https://purl.stanford.edu/yp257hp8403>） | CC BY 3.0 |
| 1949 年前主要建筑 | ENP-China Project, Benoît Maré（<https://purl.stanford.edu/pz281fq4592>） | CC BY 4.0 |
| 河流、城墙旧址、道路位置 | © OpenStreetMap contributors，经 Geofabrik 获取 | ODbL 1.0 |
| 新旧路名对照 | Shanghai Story Map（<https://shanghaistorymap.com/concessions/street-names/>），整理自《上海地名志》 | 未获再发布授权，不包含于本仓库 |

- 由 OpenStreetMap 派生的图层（`底图.gpkg` 中的「河流」「城墙旧址」）按 ODbL 许可共享。
- 本仓库的代码与文档采用 MIT 许可（见 [LICENSE](LICENSE)）；各项数据适用上表所列许可。
