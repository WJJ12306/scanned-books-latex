# 扫描书籍 LaTeX 转录

[成果](成果/)按书分册，包含可直接分享的成品 PDF、XeLaTeX 源码及重编所需图件和脚本。

| 书名 | 编著 | 成品 PDF | XeLaTeX 源码 |
| --- | --- | --- | --- |
| 数学分析中的典型问题与方法（第三版） | 裴礼文（编） | [PDF](成果/数学分析中的典型问题与方法（第三版）/数学分析中的典型问题与方法（第三版）.pdf) | [main.tex](成果/数学分析中的典型问题与方法（第三版）/main.tex) |
| 高等代数（绿皮书） | 谢启鸿、姚慕生、吴泉水 | [PDF](成果/高等代数（绿皮书）/高等代数（绿皮书）.pdf) | [main.tex](成果/高等代数（绿皮书）/main.tex) |
| 高等代数（白皮书） | 谢启鸿、姚慕生 | [PDF](成果/高等代数（白皮书）/高等代数（白皮书）.pdf) | [main.tex](成果/高等代数（白皮书）/main.tex) |

绿皮书正式书名为《高等代数学（第四版）》，白皮书正式书名为《高等代数（第四版）》。

## 历年考研真题

[历年数分高代考研真题](成果/历年数分高代考研真题/)按院校整理。各校的 PDF 和 LaTeX 子目录分别提供单卷 PDF 与同名 XeLaTeX 源码，文件名标明年份、科目和对应卷型。

## 重编

《数学分析中的典型问题与方法》的整书构建与插图说明见[重编说明](成果/数学分析中的典型问题与方法（第三版）/README.md)。两册高等代数在各自目录运行下列命令，直至目录和引用稳定。

~~~powershell
New-Item -ItemType Directory -Path build -Force | Out-Null
xelatex -interaction=nonstopmode -halt-on-error -file-line-error -output-directory=build main.tex
~~~
