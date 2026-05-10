# Louvre Data Collector 使用说明

这个脚本用于给 COMP3013 数据库项目收集小批量罗浮宫真实藏品数据，并生成博物馆管理系统需要的模拟业务数据。

## 文件

- `louvre_data_collector.py`：主脚本，负责抓取罗浮宫藏品 JSON、拆分数据表、生成模拟用户/订单/评论。
- `test_louvre_data_collector.py`：单元测试，验证 HTML 链接解析、JSON 拆表、CSV 输出。

## 数据来源

脚本使用罗浮宫 Collections 网站的公开 JSON 页面。

搜索页：

```text
https://collections.louvre.fr/en/recherche?page=1
```

单个藏品 JSON 格式：

```text
https://collections.louvre.fr/ark:/53355/cl010000006.json
```

脚本会先从搜索页提取藏品详情链接，再给详情链接加 `.json` 获取结构化数据。

## 运行环境

脚本只使用 Python 标准库，不需要安装第三方包。

建议使用：

```bash
python3 --version
```

Python 3.9 或以上版本即可。

## 基本运行

在当前文件夹运行：

```bash
python3 louvre_data_collector.py --limit 300 --synthetic-users 500 --output-dir louvre_dataset
```

含义：

- `--limit 300`：最多抓取 300 条真实罗浮宫藏品。
- `--synthetic-users 500`：生成 500 个模拟用户。
- `--output-dir louvre_dataset`：把 CSV 输出到 `louvre_dataset` 文件夹。

## 小规模测试运行

如果只是确认脚本能跑，建议先抓 10 条：

```bash
python3 louvre_data_collector.py --limit 10 --synthetic-users 10 --delay 0.1 --output-dir louvre_dataset_test
```

这会生成少量数据，不会大量请求罗浮宫网站。

## 输出的数据表

脚本会生成以下 CSV：

```text
artworks.csv
artists.csv
artwork_artists.csv
collections.csv
rooms.csv
materials.csv
artwork_materials.csv
exhibitions.csv
artwork_exhibitions.csv
loans.csv
users.csv
ticket_orders.csv
reviews.csv
```

其中真实罗浮宫数据主要来自：

- `artworks.csv`
- `artists.csv`
- `artwork_artists.csv`
- `collections.csv`
- `rooms.csv`
- `materials.csv`
- `artwork_materials.csv`
- `exhibitions.csv`
- `artwork_exhibitions.csv`
- `loans.csv`

模拟业务数据主要来自：

- `users.csv`
- `ticket_orders.csv`
- `reviews.csv`

## 常用参数

```bash
python3 louvre_data_collector.py --help
```

参数说明：

- `--limit`：真实藏品抓取数量，默认 300。
- `--output-dir`：CSV 输出目录，默认 `louvre_dataset`。
- `--delay`：每次请求之间等待的秒数，默认 0.5，建议不要设太低。
- `--synthetic-users`：模拟用户数量，默认 500。
- `--seed`：随机种子，默认 42。相同 seed 会生成相同模拟数据。
- `--from-json`：从本地 JSON 文件读取藏品数据，不访问网络。
- `--allow-large`：允许抓取超过 300 条。正式大规模采集时才使用。

## 安全限制

脚本默认不允许抓取超过 300 条真实藏品：

```bash
python3 louvre_data_collector.py --limit 500
```

这会被拒绝。

如果后期确实要抓更多，需要明确加：

```bash
python3 louvre_data_collector.py --limit 5000 --allow-large --delay 0.5 --output-dir louvre_dataset_large
```

正式大量采集时建议：

- 使用 `--delay 0.5` 或更高。
- 分批运行。
- 不要并发请求。
- 保留原始 JSON 或 CSV 作为数据来源证明。

## 测试

运行单元测试：

```bash
python3 -m unittest test_louvre_data_collector.py
```

运行语法检查：

```bash
python3 -m py_compile louvre_data_collector.py test_louvre_data_collector.py
```

## 导入 MySQL 的建议

CSV 生成后，可以先在 MySQL 中建表，再用 `LOAD DATA LOCAL INFILE` 导入。

建议导入顺序：

1. `collections.csv`
2. `rooms.csv`
3. `artists.csv`
4. `materials.csv`
5. `artworks.csv`
6. `artwork_artists.csv`
7. `artwork_materials.csv`
8. `exhibitions.csv`
9. `artwork_exhibitions.csv`
10. `loans.csv`
11. `users.csv`
12. `ticket_orders.csv`
13. `reviews.csv`

先导入主表，再导入关联表，可以减少外键错误。

## 注意事项

- 小样本里 `artists.csv` 或 `exhibitions.csv` 可能为空，因为部分罗浮宫藏品 JSON 本身没有作者或展览字段。
- `users.csv`、`ticket_orders.csv`、`reviews.csv` 是模拟数据，报告里需要说明它们是为了系统业务流程和数据量要求生成的。
- `artworks.csv` 等藏品相关表来自罗浮宫真实公开数据。
- 如果网络不稳定，可以先用较小的 `--limit` 测试。
