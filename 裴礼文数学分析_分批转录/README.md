# 裴礼文《数学分析中的典型问题与方法》第三版

整书覆盖扫描底本第 1–875 页。卷首包括原卷首材料、勘误和原书目录，正文包含七章、36 节和 36 组单元练习。目录显示原印页码，各条链接跳到当前版本的实际位置。

## 插图重绘版

- [整书合订 PDF](成果/裴礼文第三版_整书合订_插图重绘版.pdf)，共 945 页，包含 143 幅矢量重绘图。
- [可编辑图源与独立矢量图](figures/redrawn/)
- [整书重绘验收](统稿/插图重绘/整书重绘验收.md) · [143 幅图接入台账](统稿/插图重绘/整书图件接入核验.tsv) · [重绘版源页去向](统稿/插图重绘/整书核验/源页去向.tsv)
- [重绘版目录跳转](统稿/插图重绘/整书核验/目录跳转核验.tsv) · [正文引用](统稿/插图重绘/整书核验/正文引用核验.tsv) · [PDF 书签](统稿/插图重绘/整书核验/书签核验.tsv) · [卷首勘误跳转](统稿/插图重绘/整书核验/勘误跳转核验.tsv)

## 重编

在工程根目录用 PowerShell 运行下列命令。需要 Python 3.11、XeLaTeX、CTeX，以及 Times New Roman、Cambria Math 和 Segoe UI Symbol。

~~~powershell
./编译.ps1 -Final -Job redraw-final
~~~

输出为 `build/redraw-final.pdf`。正文源文件在 `batches/批次/pages/P-*.tex`，图源和矢量 PDF 在 `figures/redrawn/`，原书目录数据在 `batches/00/目录原印.txt`。单图修改后可在 `figures/redrawn` 下用 XeLaTeX 重编同名 `.tex`，需要 standalone、TikZ 和 AMS 数学包，含中文标记的图使用 ctex 与 Fandol。由参数生成的空间图参见[第 03 批交接](统稿/插图重绘/03-交接.md)。

验收命令需要 PyMuPDF、pypdf 和 Pillow。在整书工程包的解压副本中运行，以便保留各版本分页台账。整书验收还需要扫描底本。

~~~powershell
python 统稿/验收整书.py --pdf build/redraw-final.pdf
python batches/00/preview/核验成品.py --pdf build/redraw-final.pdf --output 统稿/插图重绘/整书核验/目录跳转核验.tsv
python 统稿/插图重绘/核验重绘.py --pdf build/redraw-final.pdf --render build/逐图复看
~~~

按源 PDF 截止页试编可用 `./编译.ps1 -Through 123 -Job first-chapter`。更新各批勘误条目后，可用 `python 统稿/编排勘误.py` 刷新卷首勘误和台账。

## 本地归档

完整工程包和单图压缩包保存在本地 `成果/`。完整工程包含扫描底本、复核原图、正文、图源和台账。初版合订、第一章预览和试排样本存于 `成果/历史版本/`，过程构建文件存于 `项目记录/`。

- [初版整书验收](统稿/整书验收.md)
- [初版源页去向](统稿/源页去向.tsv) · [初版跨批接缝](统稿/跨批接缝.tsv) · [勘误台账](统稿/勘误复核.tsv) · [待核事项](统稿/待核事项.tsv)
