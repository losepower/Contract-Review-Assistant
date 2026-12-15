# GitHub 上传说明

本压缩包解压后得到的内容，就是建议上传到 GitHub 的完整提交包。
**直接把这个文件夹里的全部内容上传即可**（不要上传本说明以外的其他东西也有没关系，本说明可保留也可删除）。

## 已排除（不在压缩包内，也不应上传）

- `.venv/`：本机虚拟环境（Python 3.13），别人用 `py -3.12 -m venv .venv` 自己建
- 任意 `__pycache__/`、`*.pyc`
- `.env`（含课程 API token，绝不能提交）
- `course_project_guidelines.html`：课程提供的文件，不是提交物

## 上传步骤（命令行）

在解压后的目录打开 PowerShell：

```powershell
git init
git add .
git add -f data/raw data/processed runs
git commit -m "Contract Review Assistant: final submission"
git branch -M main
git remote add origin https://github.com/<你的账号>/<仓库名>.git
git push -u origin main
```

>`git add -f` 是必须的：原 `.gitignore` 排除了 `data/raw/`、`data/processed/`、`runs/`，
而 guidelines 要求仓库包含数据、golden set 与最终 run 的 traces。

上传后自检（应无任何输出）：

```powershell
git ls-files | Select-String '\.venv\\|__pycache__|^\.env$'
```

## 上传后设置

- 仓库设为 Public，或在 Private 仓库中把课程账号加为 collaborator，确保讲师能访问。
- `contract-review-demo.mp4` 约 69 MB（小于 GitHub 100 MB 单文件上限），可直接推送；
  首次 push 可能较慢。若不想放仓库，可改为 GitHub Release 附件并在 README 中链接，
  但需确认课程接受这种方式。

## 校验

- 解压后运行：`python -m contract_review reproduce`（需 64 位 Python 3.12，或 3.11/3.13 自建 venv 并 `pip install -r requirements.txt`）
- 应输出 `REPRODUCTION_PASSED`。
- 48 个测试：`python -m unittest discover -s tests`
- 说明：`DELIVERY-MANIFEST.json` 中 3 个 replay 文件的哈希会因每次复现重写工具耗时字段而不一致，属正常现象。
