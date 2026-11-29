# -*- coding: utf-8 -*-
"""方案 C 可行性实测（第二轮）：手写 vs 印刷 的鲁棒性。

第一轮测出「印刷体 vs 印刷体」100%，但那只证明候选集内部可分。
真正决定成败的是：玩家手写的笔迹（抖动、变形）能否匹配到印刷体模板。

本轮用三种退化模拟手写：
  A. 跨字体匹配 —— 宋体书写 vs 黑体模板（近似「手写 vs 印刷」）
  B. 几何变形 —— 旋转 / 缩放 / 平移 / 逐像素抖动
  C. 组合 —— 跨字体 + 变形

同时对比原版基线（原版假名、原版汉字），看中文是否处在同一水平。

用法：
    python 方案C可行性2.py
    # 浏览器打开 http://127.0.0.1:8899/_probe_recog2.html
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "index.html")
OUT = os.path.join(HERE, "_probe_recog2.html")

PATCH_ANCHOR = "if (/[?&]debug/.test(location.search)) { window.__recognize = recognize; window.__nameMatch = nameMatch; window.__suspects = i => suspectsOf(STAGES[i]); }"
PATCH = (
    "window.__tpl = templateFeature; window.__simTo = simTo; window.__dot256 = dot256; "
    "window.__KATAKANA = KATAKANA; window.__HIRAGANA = HIRAGANA; "
    "window.__KANJI_STROKES = KANJI_STROKES; window.__candidatesOf = candidatesOf; "
    "window.__RECOG_FONT = RECOG_FONT; window.__FN = FN; window.__fitter = fitter; "
    "window.__featureOf = featureOf; window.__newPlanes = newPlanes; window.__addDir = addDir; "
    "window.__box0 = box0; window.__boxAdd = boxAdd; window.__clamp = clamp; "
    "window.__fnWritten = writtenFeature; window.__fnTemplate = templateFeatureOne;"
)

PROBE_JS = r"""
(function(){
const out=[]; const log=s=>{out.push(s);const el=document.getElementById('out');if(el)el.textContent=out.join('\n');};
const SANS='"Microsoft YaHei","PingFang SC","Noto Sans SC","Hiragino Sans",sans-serif';
const SERIF='"Songti SC","SimSun","Noto Serif SC",serif';

/* ---- 复刻原版 templateFeatureOne，但支持：字体、几何变换、像素抖动 ---- */
const tctx=(()=>{const c=document.createElement('canvas');c.width=c.height=64;
  return c.getContext('2d',{willReadFrequently:true});})();

function render(ch, fontStr){
  const S=64,g=tctx;
  g.clearRect(0,0,S,S); g.fillStyle='#000'; g.textAlign='center'; g.textBaseline='middle';
  g.font=fontStr(S*0.82); g.fillText(ch,S/2,S/2);
  const d=g.getImageData(0,0,S,S).data,A=new Float32Array(S*S);
  const b=window.__box0();
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){const v=d[(y*S+x)*4+3]/255;A[y*S+x]=v;if(v>0.3)window.__boxAdd(b,x,y);}
  if(!isFinite(b.x0))return null;
  return {A,b,S};
}

/* 从 alpha 图提取方向特征（与原版 featureOf 同构） */
function featFrom(A,b,S){
  const [k,ox,oy]=window.__fitter(b.x0,b.y0,b.x1-b.x0,b.y1-b.y0);
  const P4=window.__newPlanes();
  for(let y=1;y<S-1;y++)for(let x=1;x<S-1;x++){
    const gx=A[y*S+x+1]-A[y*S+x-1],gy=A[(y+1)*S+x]-A[(y-1)*S+x];
    const mag=Math.hypot(gx,gy); if(mag<0.15)continue;
    const ang=(Math.atan2(gy,gx)+Math.PI/2+Math.PI*2)%Math.PI;
    window.__addDir(P4,ox+(x-b.x0)*k,oy+(y-b.y0)*k,ang,mag);
  }
  return window.__featureOf(P4);
}
function tplFeat(ch,fontStr){const r=render(ch,fontStr);return r?featFrom(r.A,r.b,r.S):null;}

/* ---- 几何变形 + 抖动，模拟手写的不精确 ---- */
function jitterAlpha(A,S,amt,rng){
  const out=new Float32Array(A.length);
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){
    const dx=Math.round((rng()-0.5)*amt), dy=Math.round((rng()-0.5)*amt);
    const sx=Math.min(S-1,Math.max(0,x+dx)), sy=Math.min(S-1,Math.max(0,y+dy));
    out[y*S+x]=A[sy*S+sx];
  }
  return out;
}
function mulberry(seed){return function(){seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}

function distortedFeat(ch,fontStr,opt){
  const S=64,g=tctx;
  g.clearRect(0,0,S,S);
  g.save();
  g.translate(S/2,S/2);
  if(opt.rot) g.rotate(opt.rot);
  if(opt.scale) g.scale(opt.scale,opt.scale);
  if(opt.shear) g.transform(1,0,opt.shear,1,0,0);
  g.translate(-S/2,-S/2);
  g.fillStyle='#000'; g.textAlign='center'; g.textBaseline='middle';
  g.font=fontStr(S*0.82); g.fillText(ch,S/2,S/2);
  g.restore();
  const d=g.getImageData(0,0,S,S).data,A=new Float32Array(S*S);
  const b=window.__box0();
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){const v=d[(y*S+x)*4+3]/255;A[y*S+x]=v;if(v>0.3)window.__boxAdd(b,x,y);}
  if(!isFinite(b.x0))return null;
  let A2=A;
  if(opt.jitter){ const rng=mulberry(opt.seed||12345); A2=jitterAlpha(A,S,opt.jitter,rng); }
  // 重新算包围盒（抖动后）
  const b2=window.__box0();
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){if(A2[y*S+x]>0.3)window.__boxAdd(b2,x,y);}
  if(!isFinite(b2.x0))return null;
  return featFrom(A2,b2,S);
}

/* ---- 测量：退化后的输入 vs 干净模板候选集 ---- */
function measure(chars,label,inputFont,tplFont,deform,seedBase){
  const tpls=chars.map(c=>tplFeat(c,tplFont));
  const idx=tpls.map((f,i)=>f?i:-1).filter(i=>i>=0);
  let top1=0,top3=0,top10=0; const ranks=[];
  for(const i of idx){
    const inp=distortedFeat(chars[i],inputFont,Object.assign({},deform,{seed:seedBase+i}));
    if(!inp)continue;
    const sims=idx.map(j=>({j,s:window.__dot256(inp,tpls[j])}));
    sims.sort((a,b)=>b.s-a.s);
    const rank=sims.findIndex(x=>x.j===i);
    ranks.push(rank+1);
    if(rank===0)top1++;
    if(rank<3)top3++;
    if(rank<10)top10++;
  }
  const n=ranks.length;
  const avg=ranks.reduce((a,b)=>a+b,0)/n;
  log(`  ${label}: Top-1 ${(top1/n*100).toFixed(1)}%  Top-3 ${(top3/n*100).toFixed(1)}%  Top-10 ${(top10/n*100).toFixed(1)}%  平均排名 ${avg.toFixed(2)}  (n=${n})`);
  return { top1:top1/n, top3:top3/n, top10:top10/n, avgRank:avg, n };
}

const CN='的一是了我不人在他有这个上们来到时大地为子中你说生国年着就那和要她出也得里后自以会家可下而过天去能对小多然于心学么之都好看起发当没成只如事把还用第样道想作种开美总从无情己面最女但现前些所同日手又行意动方期它头经长儿回位分爱老因很给名法间斯知世什两次使身者被高已亲其进此话常与活正感见明问力理尔点文几定本公特做外孩相西果走将月十实向声车全信重三机工物气每并别真打太新比才便夫再书部水像眼等体却加电主界门利海受听表德少克代员许先口由死安写性马光白或住难望教命花结乐色更拉东神记处让母父应直字场平报友关放至张认接告入笑内英军候民岁往何度山觉路带万男边风解叫任金';
const cn=[...new Set(CN)].filter(c=>/[\u4e00-\u9fff]/.test(c));
const kanji=Object.keys(window.__KANJI_STROKES);
const kata=[...window.__KATAKANA];

(async()=>{
  log('等待字体加载...');
  try{await document.fonts.ready;}catch(e){}
  await new Promise(r=>setTimeout(r,400));

  const JP_GOTHIC=st=>st.font;         // 原版字体（黑体）
  const JP_BRUSH =st=>`400 40px "Yuji Syuku","Yu Mincho",serif`;  // 原版第二套（明朝体）
  const CN_SANS =()=>`500 40px ${SANS}`;
  const CN_SERIF=()=>`400 40px ${SERIF}`;

  log('\n########## 场景 1：跨字体（宋/明书写 vs 黑/宋模板）##########');
  log('—— 原版基线 ——');
  measure(kata,'假名71  (明朝书写 vs 黑体模板)',JP_BRUSH,JP_GOTHIC,{},1000);
  measure(kanji,'汉字226 (明朝书写 vs 黑体模板)',JP_BRUSH,JP_GOTHIC,{},2000);
  log('—— 中文候选 ——');
  measure(cn,'中文277 (宋体书写 vs 黑体模板)',CN_SERIF,CN_SANS,{},3000);
  measure(cn,'中文277 (黑体书写 vs 宋体模板)',CN_SANS,CN_SERIF,{},4000);

  log('\n########## 场景 2：几何变形（±6°旋转 + 0.92~1.08缩放 + 剪切）##########');
  measure(kata,'假名71  变形',JP_GOTHIC,JP_GOTHIC,{rot:0.10,scale:0.92,shear:0.06},5000);
  measure(kanji,'汉字226 变形',JP_GOTHIC,JP_GOTHIC,{rot:0.10,scale:0.92,shear:0.06},6000);
  measure(cn,'中文277 变形',CN_SANS,CN_SANS,{rot:0.10,scale:0.92,shear:0.06},7000);

  log('\n########## 场景 3：像素抖动（±2px，模拟笔迹不精确）##########');
  measure(kata,'假名71  抖动',JP_GOTHIC,JP_GOTHIC,{jitter:2},8000);
  measure(kanji,'汉字226 抖动',JP_GOTHIC,JP_GOTHIC,{jitter:2},9000);
  measure(cn,'中文277 抖动',CN_SANS,CN_SANS,{jitter:2},10000);

  log('\n########## 场景 4：组合（跨字体 + 变形 + 抖动，最接近真实手写）##########');
  measure(kata,'假名71  组合',JP_BRUSH,JP_GOTHIC,{rot:0.08,scale:0.94,shear:0.05,jitter:2},11000);
  measure(kanji,'汉字226 组合',JP_BRUSH,JP_GOTHIC,{rot:0.08,scale:0.94,shear:0.05,jitter:2},12000);
  measure(cn,'中文277 组合',CN_SERIF,CN_SANS,{rot:0.08,scale:0.94,shear:0.05,jitter:2},13000);

  window.__probeDone=true; document.title='DONE'; log('\n（完成）');
})();
})();
"""


def main():
    raw = io.open(SRC, encoding="utf-8").read()
    if PATCH_ANCHOR not in raw:
        raise SystemExit("找不到 debug 暴露行")
    patched = raw.replace(PATCH_ANCHOR, PATCH_ANCHOR + "\n" + PATCH, 1)
    ui = """<div style="position:fixed;inset:0;background:#111;color:#eee;z-index:99999;overflow:auto;padding:16px;font-family:system-ui">
<h3 style="margin:0 0 10px">方案 C 鲁棒性探针（手写 vs 印刷）</h3>
<pre id="out" style="background:#1c1c1c;padding:12px;white-space:pre-wrap;font-size:12px;line-height:1.6;border-radius:8px">运行中...</pre></div>
"""
    patched = patched.replace("</body>", ui + "<script>" + PROBE_JS + "</script>\n</body>", 1)
    io.open(OUT, "w", encoding="utf-8").write(patched)
    print("✓ 已生成: %s" % os.path.basename(OUT))


if __name__ == "__main__":
    main()
