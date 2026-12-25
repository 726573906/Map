# 大地图资产复用与 AI 制作分级方案 v1

## 1. 结论

当前资产注册表包含 247 个逻辑资产键：

- `assets`：219 个
- `sharedAssets`：28 个
- 基础地形：17 种
- 实际地图区域：59 个
- 地形材质套装：10 套
- 植被资产：53 个
- 地形与地貌资产：53 个
- 道路资产：16 个
- 城镇资产：24 个
- 王城地标资产：19 个
- 环境道具：50 个

247 个逻辑键不等于 247 个完全独立的物理模型。建议保留全部逻辑键，便于地形配置、PCG 和场景脚本引用；通过模块化、材质实例、缩放旋转和变体复用，实际可压缩到约 130–160 个物理源资产。

## 2. 三类资产判断

### 2.1 可以合并复用的资产

#### 地形材质

10 套 `MaterialSet` 不需要 10 套独立 shader。建议保留 5 个核心母材质：

- `M_Landscape_Master`
- `M_Rock_Master`
- `M_Water_Master`
- `M_Road_Master`
- `M_Foliage_Master`

通过材质实例和参数区分 10 套地形材质：

- `Arid`：B09、B12、B13、B16 共用
- `Wetland`：B02、B04、B08、B10 共用
- `Grassland`：B03、B11 共用
- `Alpine`、`Conifer`、`Jungle`、`Volcanic`、`Tundra`、`City`、`Farmland` 使用专属参数实例

应合并 shader 和基础纹理，但保留每个逻辑 `MaterialSet`，避免地形层、PCG 和脚本引用混乱。

#### 植被

以下资产可以共用基础网格，再使用材质、缩放、弯曲、分枝和 LOD 做变化：

- `SM_Tree_Oak`：B01、B03
- `SM_Tree_Willow`：B04、B08
- `SM_Tree_Juniper_Utah`：B09、B16
- `SM_Tree_Spruce_Snow`：B05、B15
- `SM_Fern_Bracken`：B03、B06
- `SM_Grass_Desert`：B09、B12、B16
- `SM_Grass_Sedge`：B04、B10
- `SM_Shrub_Sagebrush`：B13、B16
- `SM_Shrub_Bramble`：B01、B02
- `SM_Reed_Common`：B04、B08

`VariantB` 不一定需要新的独立模型，可以使用颜色、缩放、风向、叶片密度和 LOD 参数制作。

#### 岩石与地貌

岩石和地貌模块适合通过比例、旋转、材质和组合复用：

- `SM_Boulder_Sandstone`
- `SM_Erratic_Boulder`
- `SM_Balancing_Rock`
- `SM_Scree_Cone`
- `SM_Talus_Scree_Large`
- `SM_AlluvialFan_Rock`
- `SM_Cliff_Mesa_40m`
- `SM_Cliff_Mesa_60m`
- `SM_RedRock_LayeredWall`
- `SM_Basalt_Cliff_Slab`
- `SM_Volcanic_Ash_Bank`

峡谷、红岩台地、砾石荒漠可共用基础岩体，只切换材质实例和地质控制图。

#### 道路

道路可以归并为 5 类模块：

1. 石板路
2. 土路
3. 碎石路
4. 木栈道
5. 山地桥隧/栈桥

核心模块包括：

- `SM_Road_Cobble_Straight`
- `SM_Road_Dirt_Straight`
- `SM_Road_Gravel_Straight`
- `SM_Road_Boardwalk_8m`
- `SM_Road_Bridge_Stone_32m`
- `SM_Road_Bridge_Wood_24m`
- `SM_Road_Trestle_20m`
- `SM_Road_Tunnel_Mouth`

护栏、路牌、里程碑、车辙和尘土可以作为道路附属套件重复使用。

#### 城镇与建筑

城镇资产可以拆为房屋、屋顶、墙体、门窗、城墙、广场、商铺、码头和装饰模块。

以下资产适合共享基础建筑模块：

- `SM_Village_House_A/B`
- `SM_House_T1/T2/T3/T4`
- `SM_Shop_A/B/C`
- `SM_Town_Plaza_Stone`
- `SM_Town_Road_8m`
- `SM_Wall_Seg_20m`

建议保留不同逻辑键，但底层可以指向相同的墙体、门窗、屋顶和材质源资产。

### 2.2 适合 AI 生成且效果较好的资产

AI 适合制作数量多、变化多、单体不承担结构功能的资产。

#### 适合 AI 生成的材质与纹理

- 草地、泥土、砾石、沙漠表面
- 岩石颜色和风化变化
- 枯叶、苔藓、火山灰和冰裂纹
- 道路车辙、泥尘和边缘贴花
- 红岩层理、玄武岩和木材表面
- 树皮、木板、帐篷、栈道纹理

生成后必须人工完成 PBR 通道拆分、无缝拼接、Normal、Roughness 和 AO 校正。

#### 适合 AI 生成的中远景植被

- 草卡片
- 小灌木
- 蕨类
- 芦苇
- 枯枝
- 沙漠草簇
- 低矮苔藓
- 远景树木变体

适合用于 PCG 大面积散布、中远景和地形过渡带。近距离英雄树木仍需要人工优化拓扑、UV、LOD 和碰撞。

#### 适合 AI 生成的小型环境道具

- 漂流木
- 石堆
- 小型路标
- 旧木箱和废弃木构件
- 渔网和营地杂物
- 火山碎石
- 沼泽浮岛碎片
- 沙漠营地装饰
- 农具和围栏变体
- 废弃车辆与残骸变体

#### 适合 AI 辅助的建筑变体

- 房屋墙面纹理
- 屋顶瓦片变化
- 城镇商铺招牌
- 市场布料颜色
- 木桥和栈道装饰
- 乡村、沙漠、沼泽建筑的表面风格

AI 建筑应建立在统一模块化网格上，不建议直接采用拓扑完全不可控的独立建筑模型。

#### AI 不应单独负责的内容

AI 可以辅助设计，但不应直接替代以下最终数据：

- 16K 高度图
- 温度图和湿度图
- 坡度、曲率、地质和洪泛区控制图
- 湖泊和岛屿闭合岸线
- 水深断面
- 道路样条和桥隧位置
- PCG 图和排除规则
- 地形门、聚落台地和三级排水数据

这些内容必须由脚本、配置和人工校验保证连续性和可重复性。

### 2.3 必须准备的资产

#### 地形数据资产

必须准备全部 39 个 `terrain` 类资产，重点包括：

- `DA_Bridge_Tunnel_Sites`
- `DA_Island_Shorelines`
- `DA_Lake_Shorelines`
- `DA_Road_Earthwork_Overrides`
- `DA_Settlement_Terraces`
- `DA_Terrain_Gates`
- `DA_Terrain_Transition_Bands`
- `DA_Tertiary_Drainage`
- `DA_Water_Depth_Profiles`
- `T_Slope_2K/8K`
- `T_Curvature_2K/8K`
- `T_Floodplain_2K/8K`
- `T_Geology_2K/8K`
- `T_Roughness_2K/8K`
- `T_Buildable_2K/8K`

这些资产决定道路通行、建筑落地、河湖闭合、岛屿岸线、桥隧位置、排水关系和植被分布。

#### 核心地图纹理

- `T_Heightmap_16K`
- `T_Moisture_16K`
- `T_Temperature_16K`
- `T_PCG_Noise_512`

高度图、温度图、湿度图必须与最终总设计图保持同一坐标系。

#### UE 技术资产

必须在 UE 中正确配置：

- `M_Landscape_Master`
- `M_Rock_Master`
- `M_Water_Master`
- `M_Road_Master`
- `M_Foliage_Master`
- `PCG_Biome_Main`
- `PCG_Road_Exclusion`
- `PCG_Sub_Transition_Blend`
- `WaterBodyRiver`
- `WaterBodyLake`
- `WaterBodySwamp`

这些资产涉及 RVT、Landscape Layer、PCG 密度、水体深度、碰撞、LOD、Nanite 和道路排除规则，不能依赖普通 AI 模型直接替代。

#### 道路资产

道路是地图可玩性的骨架，建议完整准备当前 16 个道路资产，包括道路主体、桥梁、栈道、隧道、护栏、路牌、里程碑和道路贴花。

#### 水体与岸线资产

必须准备：

- 三类 WaterBody
- 三座湖泊的闭合岸线
- 13 座岛屿的闭合岸线
- 水深断面
- 湿地通道
- 湖岸浅滩
- 河道砾石滩
- 火山水体
- 瀑布

`BP_Waterfall_Large` 和 `SM_Volcano_Cone` 属于区域识别地标，建议使用高质量专用资产。

#### 基础植被

每个生态家族至少需要一套可靠的基础植被：

- 橡树
- 白桦树
- 柳树
- 雪山云杉
- 黑松
- 雨林冠层树
- 峡谷树/棉白杨
- 金合欢
- 沙漠棕榈
- 沼泽落羽杉
- 火山焦木
- 苔原矮柳
- 基础草、蕨类、芦苇和苔藓

必须保证这些资产具备可用的 LOD、碰撞、PCG 散布和性能表现。

#### 英雄地标

以下资产建议人工制作或使用高质量成熟资产包：

- `SM_Capital_Spire`
- `SM_Palace_Main`
- `SM_Gatehouse`
- `SM_Wall_Seg_20m`
- `SM_Rock_Peak_A/B`
- `SM_Cliff_Mesa_40m/60m`
- `SM_Arch_Natural`
- `SM_Basalt_Cliff_Slab`
- `SM_Lighthouse_Stone`
- `SM_Watermill`
- `SM_AncientTree_Giant`
- `SM_Rock_Spire_A`
- `SM_Rock_Cliff_Red`

这些资产负责建立区域识别度和空间记忆，质量会直接影响大地图观感。

## 3. 制作优先级

| 优先级 | 内容 | 推荐方式 |
|---|---|---|
| P0 | 高度图、温度/湿度图、地形控制图、岸线、水体、PCG、道路主干 | 脚本生成 + UE 配置 + 人工校验 |
| P1 | 母材质、基础植被、道路模块、桥隧、主要岩体、英雄地标 | 成熟资产或高质量手工制作 |
| P2 | 树木变体、灌木、草、岩石、城镇建筑模块、道路装饰 | 模块复用、材质实例和程序化变体 |
| P3 | 纹理、贴花、草卡、小道具、中远景植被、建筑表面变化 | AI 生成后人工清理和优化 |
| P4 | 非主路线装饰、远景残骸、额外废墟和细小杂物 | 后期补充，不影响首版结构 |

## 4. 推荐的最终资产策略

不要删除 247 个逻辑资产键，因为它们被地形配置、PCG 和场景脚本引用。建议采用：

```text
247 个逻辑资产键
        ↓
约 130–160 个物理源资产
        ↓
材质实例 + 模块化网格 + 缩放旋转 + 变体 + PCG
        ↓
完整 17 地形、59 区域大地图
```

真正必须优先投入的是：

1. 地形数据和控制纹理
2. 水体、岸线和深度
3. 道路、桥梁和隧道
4. 母材质和 PCG
5. 各生态区的基础植被
6. 王城、火山、雪山、峡谷和湖泊英雄地标

AI 最适合补充细节、数量和变体，不适合替代地形结构、水体逻辑、道路连通性、PCG 规则和核心地标。

