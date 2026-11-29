# -*- coding: utf-8 -*-
"""方案 C 可行性实测。

做法：复制 index.html，在原版的 debug 暴露行上追加几个内部函数，
然后追加一段探针脚本。这样探针跑的就是**原版真实代码**，
而不是手工重组的副本 —— 测量结果可信。

测量内容：
  1. 基线：原版假名候选集的自识别率（原版能做到的水平）
  2. 原版 226 个汉字候选集的自识别率
  3. 中文常用字候选集的自识别率（中文黑体 / 中文宋体）
  4. 中文姓氏候选集的自识别率
  5. 最容易混淆的字对（决定候选集怎么设计）

用法：
    python 方案C可行性.py           # 生成 _probe_recog.html
    # 然后在浏览器打开 http://127.0.0.1:8899/_probe_recog.html
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "index.html")
OUT = os.path.join(HERE, "_probe_recog.html")

# 在原版这一行后面追加暴露代码（这一行位于 IIFE 内部，能访问全部内部符号）
PATCH_ANCHOR = "if (/[?&]debug/.test(location.search)) { window.__recognize = recognize; window.__nameMatch = nameMatch; window.__suspects = i => suspectsOf(STAGES[i]); }"
PATCH = (
    "window.__tpl = templateFeature; window.__simTo = simTo; window.__dot256 = dot256; "
    "window.__KATAKANA = KATAKANA; window.__HIRAGANA = HIRAGANA; "
    "window.__KANJI_STROKES = KANJI_STROKES; window.__candidatesOf = candidatesOf; "
    "window.__RECOG_FONT = RECOG_FONT; window.__FN = FN; window.__fitter = fitter; "
    "window.__featureOf = featureOf; window.__newPlanes = newPlanes; window.__addDir = addDir; "
    "window.__box0 = box0; window.__boxAdd = boxAdd;"
)

PROBE_JS = r"""
/* ========== 方案 C 可行性探针 ========== */
(function(){
const out = [];
const log = s => { out.push(s); const el = document.getElementById('out'); if (el) el.textContent = out.join('\n'); };
const P = window.__P = {};

/* 与原版同款的两套参考字体 */
const SANS = '"Microsoft YaHei","PingFang SC","Noto Sans SC","Hiragino Sans","Yu Gothic",sans-serif';
const SERIF = '"Songti SC","SimSun","Noto Serif SC","Yuji Syuku","Yu Mincho",serif';

/* 原版 templateFeatureOne 的逻辑，参数化字体（逐字复制原版） */
const tctx = (() => { const c = document.createElement('canvas'); c.width = c.height = 64;
  return c.getContext('2d', { willReadFrequently: true }); })();

function tplFeature(ch, fontStr){
  const S = 64, g = tctx;
  g.clearRect(0,0,S,S); g.fillStyle='#000'; g.textAlign='center'; g.textBaseline='middle';
  g.font = fontStr(S*0.82); g.fillText(ch, S/2, S/2);
  const d = g.getImageData(0,0,S,S).data, A = new Float32Array(S*S);
  const b = window.__box0();
  for (let y=0;y<S;y++) for (let x=0;x<S;x++){ const v=d[(y*S+x)*4+3]/255; A[y*S+x]=v; if(v>0.3) window.__boxAdd(b,x,y); }
  if (!isFinite(b.x0)) return null;
  const [k,ox,oy] = window.__fitter(b.x0,b.y0,b.x1-b.x0,b.y1-b.y0);
  const P4 = window.__newPlanes();
  for (let y=1;y<S-1;y++) for (let x=1;x<S-1;x++){
    const gx=A[y*S+x+1]-A[y*S+x-1], gy=A[(y+1)*S+x]-A[(y-1)*S+x];
    const mag=Math.hypot(gx,gy); if(mag<0.15) continue;
    const ang=(Math.atan2(gy,gx)+Math.PI/2+Math.PI*2)%Math.PI;
    window.__addDir(P4, ox+(x-b.x0)*k, oy+(y-b.y0)*k, ang, mag);
  }
  return window.__featureOf(P4);
}

/* 自识别测量：把每个候选字渲染成模板，与全部候选比对，
   看正确字能否排第一 —— 这正是原版 recognize 的核心判定 */
function measure(chars, label, fontStr){
  const feats = chars.map(ch => tplFeature(ch, fontStr));
  const idx = feats.map((f,i)=>f?i:-1).filter(i=>i>=0);
  let top1=0, top5=0; const ranks=[]; const conf=[];
  for (const i of idx){
    const sims = idx.map(j => ({ j, s: window.__dot256(feats[i], feats[j]) }));
    sims.sort((a,b)=>b.s-a.s);
    const rank = sims.findIndex(x=>x.j===i);
    ranks.push(rank+1);
    if (sims[0].j === i) top1++;
    if (rank < 5) top5++;
    if (sims[0].j !== i) conf.push({ ch: chars[i], wrong: chars[sims[0].j], s: sims[0].s, s2: sims[1].s });
  }
  const n = idx.length;
  const avgRank = ranks.reduce((a,b)=>a+b,0)/n;
  let margins = [];
  for (const i of idx){
    const s = idx.filter(j=>j!==i).map(j=>window.__dot256(feats[i],feats[j])).sort((a,b)=>b-a);
    margins.push(s[0]-(s[1]||0));
  }
  const avgMargin = margins.reduce((a,b)=>a+b,0)/n;
  log(`\n=== ${label} ===`);
  log(`  候选数: ${n}`);
  log(`  自识别 Top-1: ${top1}/${n} = ${(top1/n*100).toFixed(1)}%`);
  log(`  自识别 Top-5: ${top5}/${n} = ${(top5/n*100).toFixed(1)}%`);
  log(`  平均排名: ${avgRank.toFixed(2)}   平均 margin: ${avgMargin.toFixed(4)}`);
  const worst = conf.sort((a,b)=>(b.s-b.s2)-(a.s-a.s2)).slice(0,10);
  if (worst.length){
    log('  最易混淆（正确字 → 被误判为）:');
    for (const c of worst) log(`    ${c.ch} → ${c.wrong}  相似度 ${c.s.toFixed(3)} / 次优 ${c.s2.toFixed(3)}`);
  }
  return { n, top1: top1/n, top5: top5/n, avgRank, avgMargin };
}

(async () => {
  log('等待字体加载...');
  try { await document.fonts.ready; } catch(e){}
  await new Promise(r => setTimeout(r, 300));

  // 1) 基线：原版假名（原版字体）
  const R1 = measure([...window.__KATAKANA], '假名 71 字（原版字体 · 基线）', st => st.font);

  // 2) 原版汉字 226 字（原版字体）
  const kanji = Object.keys(window.__KANJI_STROKES);
  const R2 = measure(kanji, '原版汉字 226 字（原版字体）', st => st.font);

  // 3) 中文常用字（中文黑体）
  const CN = '的一是了我不人在他有这个上们来到时大地为子中你说生国年着就那和要她出也得里后自以会家可下而过天去能对小多然于心学么之都好看起发当没成只如事把还用第样道想作种开美总从无情己面最女但现前些所同日手又行意动方期它头经长儿回位分爱老因很给名法间斯知世什两次使身者被高已亲其进此话常与活正感见明问力理尔点文几定本公特做外孩相西果走将月十实向声车全信重三机工物气每并别真打太新比才便夫再书部水像眼等体却加电主界门利海受听表德少克代员许先口由死安写性马光白或住难望教命花结乐色更拉东神记处让母父应直字场平报友关放至张认接告入笑内英军候民岁往何度山觉路带万男边风解叫任金';
  const cn = [...new Set(CN)].filter(c => /[\u4e00-\u9fff]/.test(c));
  const R3 = measure(cn, `中文常用字 ${cn.length} 字（中文黑体）`, () => `500 40px ${SANS}`);
  const R4 = measure(cn, `中文常用字 ${cn.length} 字（中文宋体）`, () => `400 40px ${SERIF}`);

  // 4) 中文姓氏
  const SUR = '王李张刘陈杨黄赵吴周徐孙马朱胡林郭何高罗郑梁谢宋唐许韩冯邓曹彭曾萧田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤';
  const sur = [...new Set(SUR)].filter(c => /[\u4e00-\u9fff]/.test(c));
  const R5 = measure(sur, `中文姓氏 ${sur.length} 字（中文黑体）`, () => `500 40px ${SANS}`);

  P.result = { R1, R2, R3, R4, R5 };
  window.__probeDone = true;
  document.title = 'DONE';
  log('\n（完成）');
})();
})();
"""


def main():
    raw = io.open(SRC, encoding="utf-8").read()

    if PATCH_ANCHOR not in raw:
        raise SystemExit("找不到 debug 暴露行，无法打补丁")
    patched = raw.replace(PATCH_ANCHOR, PATCH_ANCHOR + "\n" + PATCH, 1)

    # 注入探针 UI 与脚本（在 </body> 前）
    ui = """<div style="position:fixed;inset:0;background:#111;color:#eee;z-index:99999;overflow:auto;padding:16px;font-family:system-ui">
<h3 style="margin:0 0 10px">方案 C 可行性探针</h3>
<pre id="out" style="background:#1c1c1c;padding:12px;white-space:pre-wrap;font-size:12px;line-height:1.55;border-radius:8px">运行中...</pre>
</div>
"""
    patched = patched.replace("</body>", ui + "<script>" + PROBE_JS + "</script>\n</body>", 1)

    io.open(OUT, "w", encoding="utf-8").write(patched)
    print("✓ 已生成: %s（%d 字节）" % (os.path.basename(OUT), len(patched.encode("utf-8"))))


if __name__ == "__main__":
    main()
