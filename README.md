# 大肥狗的小破站

北邮沙河计院大一，随手折腾点东西放这儿。

线上地址 → **<https://bigfatdog2026.github.io/>**

---

## 里面有什么

| 作品 | 是什么 | 在线看 |
| --- | --- | --- |
| **北邮沙河干饭转盘** | 今天吃啥这事交给它。转一下就出结果，池子分「月初富裕版」和「月底吃土版」，教工三楼已经被我永久拉黑。 | [/wheel/](https://bigfatdog2026.github.io/wheel/) |
| **沙河老周唠计算机** | 一个**不调用任何大模型**的老爷爷直播体生成器，全靠词表和话头一段段往外冒。三种味儿可换：「老周唠计算机」、「意林味老前辈」、「游戏史碰瓷体」，唠完底下还有一排模拟热评。 | [/grandpa/](https://bigfatdog2026.github.io/grandpa/) |
| **一个模型是怎么被喂大的** | 用大白话讲一个大模型从预训练、中训练、后训练，到 OPD 蒸馏、模型合并的完整流程。不摆公式，拿上学的流程类比。 | [/llm101/](https://bigfatdog2026.github.io/llm101/) |
| **Switch 游戏推荐转盘** | 二十款真 Switch 游戏，按类型标签筛一筛，转一下随机拍板，同一款不会连着中两次。 | [/switch.html](https://bigfatdog2026.github.io/switch.html) |
| **大一版简历** | 一页 PDF。内容都是真的，就是还很少。 | [/cv.pdf](https://bigfatdog2026.github.io/cv.pdf) |

## 友链

首页底部挂了我两个群友做的学习站，都是实打实的东西，不是我写的，我也没参与：

| 友链 | 作者 | 是什么 |
| --- | --- | --- |
| [**线代刷题工作台**](https://lingfengalg.github.io/linear-algebra-workbench/) | 面向考试做题（[Lingfengalg](https://github.com/Lingfengalg)） | 面向考试的线代刷题站。Strang × 北邮 32 讲 + 分好先修关系的线代真题 DAG，错题存在本地。[仓库在这](https://github.com/Lingfengalg/linear-algebra-workbench) |
| [**巴普特自习室**](https://github.com/AuroraRubbish/BuptStudyRoom) | R.P.（Aegleseeker） | 大邮数学集分类汇编：工科数分、线代的真题按知识点归类，PDF 放在 Releases 里 |

夸和骂都请找对人，这两样都不是我的活儿。首页上那两张卡片用的就是上面作品卡片的同一个 `card`，多了 `target="_blank" rel="noopener"`，点出去是新标签页。

## 技术栈

纯静态 HTML/CSS/JS，没框架、没构建步骤、没后端，页面上也没挂任何统计脚本，小图标全是内联 SVG。
公共样式已抽到 `assets/site.css`（全站基础主题）和 `assets/notes.css`（随笔排版层），新随笔可从 `templates/note.html` 起稿。
托管在 GitHub Pages，`main` 分支根目录直接发布，所以**在线访问是走网络的**。

十三篇随笔（分在 `notes/programming/`、`notes/study/`、`notes/life/`，旧平铺路径保留跳转页）底部的评论区接的是 utteranc.es（拿本仓库的 GitHub Issues 当评论区存着，深色 github-dark-orange 主题），只有随笔页会因此加载它那一个外部脚本；首页和作品页依然零外链。

篇数没变的那段时间里，有两篇工程小实验随笔后来各补了一次实测（2026-12-21 晚，原文末尾加「补记 / 补测」小节，不另开新文章）：《同一台拯救者三个出口》补了 Chrome 独立 profile 覆盖时区和语言、七轮加三轮复跑的指纹浏览器对照；《打字时最多 0.47% 的像素在动》补了同一批帧换阈值、网格边长、抽帧率的参数敏感性重跑。

## 在线看还是下载看

- **在线看**：点上表里的「在线看」链接就行，托管站打开需要联网。
- **下载看**：每个网页小作品本身就是一个独立的 html 文件（干饭转盘在 `wheel/index.html`，老周在 `grandpa/index.html`，大模型那篇在 `llm101/index.html`，Switch 转盘就是 `switch.html`）。把想玩的那一个文件存到自己电脑上，双击用浏览器打开就能玩，断网也行。
- 想把整个目录页一起离线带走，就把仓库 clone 下来双击根目录的 `index.html`；只存一个首页文件的话，卡片是点不进子目录的。
