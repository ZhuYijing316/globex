# globex

Glob pattern engine and transactional batch file operations — zero dependencies.

## 用途

`pathlib` 只支持最简单的 `*` 通配，写批量重命名脚本时经常需要 `**` 递归、字符类、花括号展开、正则捕获组、dry-run 预览和出错回滚。globex 把这些做成一个小引擎：先把 glob 编译成正则（带缓存），再提供事务式批量 rename/move/copy/delete。

## 特性

- **glob 语法** — `*`（单段）、`**`（跨目录递归）、`?`、`[abc]`/`[!abc]`/`[a-z]`、`{py,js}` 花括号展开、`\` 转义
- **灵活匹配** — 大小写开关、点文件开关
- **文件搜索** — `glob_paths(root, pattern)` 返回相对路径列表
- **模板重命名** — `{name} {ext} {n} {parent}`，或用 `re:` 前缀启用正则捕获组 `{g1} {g2}`
- **事务引擎** — `validate()` 预检冲突，`dry_run()` 预览，`apply()` 执行失败自动回滚
- **零依赖** — Python 3.8+

## 示例

```python
from globex import fnmatch, glob_paths, Renamer

fnmatch("src/app.py", "src/*.py")       # True
fnmatch("a/b/c.py", "**/*.py")          # True

files = glob_paths(".", "**/*.py")

# 把 photo1.txt -> photo1.md，先看计划再执行
r = Renamer(".")
r.add_pattern("*.txt", "{name}.md")
print("\n".join(r.dry_run()))
r.apply()

# 正则捕获组重命名
Renamer(".").add_pattern(r"re:(IMG)_(\d+)\.jpg", "{g1}-{g2}.jpg").apply()
```

## 测试

```bash
python -m unittest discover -s tests -v
```

MIT License.
