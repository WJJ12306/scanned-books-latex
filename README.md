# 扫描书籍 LaTeX 转录

每周剩的额度会拿来扫书，目前正在扫裴礼文

每套书独立保存可编辑的 XeLaTeX 源码和编译后的 PDF。

| 书册 | LaTeX 入口 | PDF |
| --- | --- | --- |
| 谢启鸿《高等代数学》第四版（绿皮教材） | [main.tex](谢启鸿高等代数_分册转录/绿皮教材/main.tex) | [成品 PDF](谢启鸿高等代数_分册转录/绿皮教材/main.pdf) |
| 谢启鸿《高等代数》第四版（白皮学习指导） | [main.tex](谢启鸿高等代数_分册转录/白皮学习指导/main.tex) | [成品 PDF](谢启鸿高等代数_分册转录/白皮学习指导/main.pdf) |

各册的卷首包含勘误，目录和 PDF 书签可跳转到正文。编译时进入对应书册目录，用 TeX Live 的 XeLaTeX 连续运行以下命令，直至目录和引用稳定。

~~~sh
xelatex -interaction=nonstopmode -halt-on-error -file-line-error main.tex
~~~
