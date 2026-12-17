# 1910–1940 年代英文上海书写的地名、空间与感官：历史 GIS 底图

*Place-Names, Space and the Senses in English-Language Fiction about Shanghai, 1910s–1940s: A Corpus-Based Historical GIS Study*

本仓库是项目的 **GIS 部分**：把英文小说中的上海地名定位到 1910–1930 年代的历史地图上，并按 **公共租界 / 法租界 / 华界** 分区统计、做成可交互的文学地图。

> 当前进度：已完成历史底图下载与对齐检查（第 1 步）、矢量底图与分区初稿（第 2–3 步）、历史底本切瓦片（第 4 步）。
> 底本采用 **1918 年《Map of Shanghai》**（字林西报出版，美国国会图书馆高清扫描，本项目配准）和 **1928 年上海租界扩张图**。
> 工程有 **中文版**（`上海文学地图.qgz`）和 **英文版**（`Shanghai_Literary_Map_EN.qgz`）两套。
> 后续步骤见 [docs/下一步工作与技术指引.md](docs/下一步工作与技术指引.md)。

![矢量底图预览](docs/img/矢量底图.png)

---

## 快速开始

| 我想…… | 看这里 |
|---|---|
| 安装软件、下载数据、打开地图 | [docs/使用教程.md](docs/使用教程.md) |
| 知道接下来要做什么、怎么做 | [docs/下一步工作与技术指引.md](docs/下一步工作与技术指引.md) |
| 查数据来源和引用格式 | 本页下方「数据来源与许可」 |
| 只下载历史地图 | [Releases → 历史地图数据包 v1](https://github.com/simoneding0526/shanghai-literary-gis/releases/tag/data-v1)（1918、1928 两幅底本 + 1926、1931 参考图 + 建筑数据，公共领域 / CC BY 4.0） |

> 历史地图没有放进仓库主体，是因为文件大小超过了 GitHub 单个文件 100 MB 的上限（1928 年那幅原图就有 402 MB），并不是版权原因。所以把它们放在了 Release 里。

最短路径（已安装 QGIS 3.44 LTR）：

```powershell
cd scripts
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" -X utf8 00_download_data.py
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" -X utf8 01_inspect_and_preview.py
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" -X utf8 02_build_vector_base.py
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" -X utf8 03_project_and_preview.py      # 同时生成中英文两套
```

然后双击打开 `上海文学地图.qgz`（中文版）或 `Shanghai_Literary_Map_EN.qgz`（英文版）。

---

## 目录结构

```
GIS/
├─ 上海文学地图.qgz          QGIS 工程·中文版（样式已配好，双击打开）
├─ Shanghai_Literary_Map_EN.qgz  QGIS 工程·英文版（图层名、分区名、路名标注均为英文）
├─ scripts/
│  ├─ 00_download_data.py     下载历史地图、租界边界、OSM 数据
│  ├─ 01_inspect_and_preview.py  检查历史地图坐标，生成叠加预览网页
│  ├─ 02_build_vector_base.py    生成矢量底图（分区、河流、城墙、历史道路）
│  ├─ 03_project_and_preview.py  切历史底本瓦片，生成中英文 QGIS 工程和网页预览
│  ├─ 04_georef_1918.py          配准 1918 年高清地图（一般不用重跑，结果在 Release 里）
│  ├─ 05_refine_1928.py          校正 1928 年图西北部的偏差（结果在 Release 里）
│  └─ 1928_校正点.csv            05 用的人工读数
├─ 边界数据/                  租界各期边界（Henriot / Stanford，仓库自带）
├─ 矢量底图/
│  ├─ 底图.gpkg               分区、租界分期、河流、城墙旧址、研究范围（仓库自带）
│  └─ 历史道路.gpkg           ※ 不在仓库中，运行 02 脚本生成
├─ 地名/
│  ├─ 模板_地名表.csv         第 5 步数据表模板
│  └─ 模板_提及表.csv
├─ 历史底图/                  ※ 在 Release「历史地图数据包」中，解压到此处或运行 00 脚本（两幅底本 + 建筑约 175 MB）
├─ OSM/                       ※ 不在仓库中，运行 00 脚本下载（25 MB）
├─ 预览/                      ※ 不在仓库中，运行 03 脚本生成（含历史底本瓦片 tiles/）
└─ docs/                      教程与说明
```

所有矢量数据的坐标系都是 **EPSG:32651（WGS 84 / UTM 51N）**，与历史地图一致。

---

## 分区说明

| 分区 | 来源 | 状态 |
|---|---|---|
| 公共租界（23.5 km²） | Henriot 各期边界合并，1899–1943 年范围 | 权威数据 |
| 法租界（10.4 km²） | Henriot 各期边界合并，1914–1943 年范围 | 权威数据 |
| 南市、闸北、浦东、沪西 | 研究范围（两租界外扩 2.5 km）减去租界和河道，用两条辅助线切分 | **初稿，待核对** |

注意：
- 1910–1914 年法租界比上表范围小（1914 年最后一次扩张）。
- 1943 年租界收回，之后严格说已无租界。
- 沪西的「越界筑路区」目前算作华界，是否单列有待研究组决定。

---

## 数据来源与许可

使用或发布本项目成果时，请注明以下来源：

| 数据 | 来源 | 许可 |
|---|---|---|
| 1918 年《Map of Shanghai》（North-China Daily News & Herald 出版，工部局许可） | 扫描：Library of Congress, Geography and Map Division（G7824.S2 1918 .W3）；配准参考：Virtual Shanghai / Stanford（<https://purl.stanford.edu/wj954zx7303>）；本项目将配准转移到高清扫描上（04 脚本） | 公共领域 |
| 1928 年上海租界扩张图（及 1926、1931 年参考图） | Virtual Shanghai Project，存于 Stanford Digital Repository（如 <https://purl.stanford.edu/qc372gw5495>）；本项目校正了 1928 年图西北部的配准（05 脚本） | 公共领域 |
| 租界各期边界 | Christian Henriot, Stanford Center for Interdisciplinary Research, *Grave Reform in Modern China*（如 <https://purl.stanford.edu/yp257hp8403>） | CC BY 3.0 |
| 1949 年前主要建筑 | ENP-China Project, Benoît Maré（<https://purl.stanford.edu/pz281fq4592>） | CC BY 4.0 |
| 河流、城墙旧址、道路几何 | © OpenStreetMap contributors，经 Geofabrik 下载 | ODbL 1.0 |
| 新旧路名对照 | Shanghai Story Map（<https://shanghaistorymap.com/concessions/street-names/>），整理自《上海地名志》 | **未获再发布授权，不包含在本仓库中** |

- 由 OSM 派生的图层（`底图.gpkg` 中的「河流」「城墙旧址」）按 ODbL 共享。
- 本仓库的代码与文档采用 MIT 许可（见 [LICENSE](LICENSE)）；数据仍按上表各自的许可。
