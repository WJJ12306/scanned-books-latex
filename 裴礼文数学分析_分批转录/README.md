# 裴礼文《数学分析中的典型问题与方法》第三版

[下载插图重绘版 PDF](成果/裴礼文第三版_整书合订_插图重绘版.pdf)，全书 945 页，含卷首勘误、原书目录、七章正文和 143 幅矢量插图。目录显示原印页码，链接跳到对应正文。卷首列出了仍待核实的条目。

## 重编

在本目录用 PowerShell 运行以下命令。需要 Python 3.11、TeX Live 的 XeLaTeX 和 CTeX，以及 Times New Roman、Cambria Math 和 Segoe UI Symbol。

~~~powershell
./编译.ps1 -Final -Job redraw-final
~~~

输出为 `build/redraw-final.pdf`。正文在 `batches/批次/pages/`，卷首与勘误在 `frontmatter/`，目录数据在 `batches/00/目录原印.txt`。

## 插图

[图源和矢量图](figures/redrawn/)成对保存。可在该目录用 XeLaTeX 编译同名 `.tex`，需要 standalone、TikZ 和 AMS 数学包。部分空间图可用 [Python 脚本](统稿/插图重绘/03-空间截线.py)生成 TikZ 源码。
