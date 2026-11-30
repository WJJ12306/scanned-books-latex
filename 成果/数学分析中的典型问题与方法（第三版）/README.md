# 数学分析中的典型问题与方法（第三版）

[下载成品 PDF](数学分析中的典型问题与方法（第三版）.pdf)，共 944 页，含原书目录、七章正文和 143 幅矢量插图。「勘误与校订说明」在书末，可由目录末条或 PDF 书签进入。原书目录保留原印页码，目录及勘误条目均可跳往正文。

## 重编

在本目录用 PowerShell 运行以下命令。需要 Python 3.11、TeX Live 的 XeLaTeX 和 CTeX，以及 Times New Roman、Cambria Math 和 Segoe UI Symbol。

~~~powershell
./编译.ps1 -Final -Job redraw-final
~~~

输出为 `build/redraw-final.pdf`。正文在 `batches/批次/pages/`，卷首在 `frontmatter/`，勘误在 `backmatter/`，目录数据在 `batches/00/目录原印.txt`。

## 插图

[图源和矢量图](figures/redrawn/)成对保存。可在该目录用 XeLaTeX 编译同名 `.tex`，需要 standalone、TikZ 和 AMS 数学包。部分空间图可用 [Python 脚本](figures/redrawn/生成空间图.py)生成 TikZ 源码。
