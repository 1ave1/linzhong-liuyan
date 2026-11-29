# -*- coding: utf-8 -*-
"""中文版实测探针 —— 标定 len、测识别率。

关键设计：
  `len`（墨迹长度基准）是「写完一个名字需要多少墨迹」的经验值，
  无法纯靠公式推出来，必须实测对比。

  做法：在同一台机器上分别测
     · 原版 index.html 的四关 → 每关每个名字的「墨迹量」
     · 中文版 index.html 的四关 → 同上
  两版用同一套度量，墨迹量之比就是 len 的缩放比：
     len_中文 = len_原版 × (墨迹量中文 / 墨迹量原版)
  因为 len 的唯一用途是 lenS = clamp(total / (base * len), 0, 1)，
  它必须和「玩家写完这个名字会产生多少墨迹」同尺度。

用法：
    python 中文实测.py --src index.orig.bak --out _probe_jp.html
    python 中文实测.py --src index.html        --out _probe_cn.html
    # 浏览器依次打开两个文件，页面会显示 JSON
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

PATCH_ANCHOR = ("if (/[?&]debug/.test(location.search)) { window.__recognize = recognize; "
                "window.__nameMatch = nameMatch; window.__suspects = i => suspectsOf(STAGES[i]); }")
PATCH = (
    "window.__tpl = templateFeature; window.__simTo = simTo; window.__dot256 = dot256; "
    "window.__KATAKANA = KATAKANA; window.__HIRAGANA = HIRAGANA; "
    "window.__KANJI_STROKES = KANJI_STROKES; window.__candidatesOf = candidatesOf; "
    "window.__RECOG_FONT = RECOG_FONT; window.__RECOG_STYLES = RECOG_STYLES; "
    "window.__FN = FN; window.__fitter = fitter; window.__featureOf = featureOf; "
    "window.__newPlanes = newPlanes; window.__addDir = addDir; "
    "window.__box0 = box0; window.__boxAdd = boxAdd; window.__clamp = clamp; "
    "window.__STAGES = STAGES;"
)

PROBE_JS = r"""
(function(){
const log=s=>{const el=document.getElementById('out');if(el)el.textContent=s;};
const tctx=(()=>{const c=document.createElement('canvas');c.width=c.height=64;
  return c.getContext('2d',{willReadFrequently:true});})();
const S=64;

// 渲染一个字，返回 alpha 图和包围盒
function render(ch,fontFn){
  const g=tctx;
  g.clearRect(0,0,S,S);g.fillStyle='#000';g.textAlign='center';g.textBaseline='middle';
  g.font=fontFn(S*0.82);g.fillText(ch,S/2,S/2);
  const d=g.getImageData(0,0,S,S).data,A=new Float32Array(S*S);const b=window.__box0();
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){const v=d[(y*S+x)*4+3]/255;A[y*S+x]=v;if(v>0.3)window.__boxAdd(b,x,y);}
  return {A,b,ok:isFinite(b.x0)};
}
// 墨迹量 = 梯度幅值积分 ≈ 骨架长度（笔画越多、越长，值越大）
function inkOf(ch,fontFn){
  const {A,b,ok}=render(ch,fontFn);
  if(!ok) return 0;
  let L=0;
  for(let y=1;y<S-1;y++)for(let x=1;x<S-1;x++){
    const gx=A[y*S+x+1]-A[y*S+x-1],gy=A[(y+1)*S+x]-A[(y-1)*S+x];
    L+=Math.hypot(gx,gy);
  }
  return L;
}
function featFrom(A,b){
  const [k,ox,oy]=window.__fitter(b.x0,b.y0,b.x1-b.x0,b.y1-b.y0);
  const P=window.__newPlanes();
  for(let y=1;y<S-1;y++)for(let x=1;x<S-1;x++){
    const gx=A[y*S+x+1]-A[y*S+x-1],gy=A[(y+1)*S+x]-A[(y-1)*S+x];
    const mag=Math.hypot(gx,gy);if(mag<0.15)continue;
    const ang=(Math.atan2(gy,gx)+Math.PI/2+Math.PI*2)%Math.PI;
    window.__addDir(P,ox+(x-b.x0)*k,oy+(y-b.y0)*k,ang,mag);
  }
  return window.__featureOf(P);
}
function mulberry(seed){return function(){seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}

// 模板特征（用页面自己的 RECOG_STYLES）
function tplOf(ch){
  const styles=window.__RECOG_STYLES||[];
  const out=[];
  for(const st of styles){
    const r=render(ch,st.font);
    out.push(r.ok?featFrom(r.A,r.b):null);
  }
  return out;
}
function dotOf(fa,fb){ // 多种子风格：取最好的匹配
  if(!fa||!fb) return -2;
  let best=-2;
  for(const a of fa) for(const b of fb){
    const s=window.__dot256(a,b);
    if(s>best) best=s;
  }
  return best;
}

const result={stages:[],kandji:0,recog:null,pairs:[]};

// ---- 每关的墨迹量 ----
const ST=window.__STAGES;
for(const st of ST){
  const names=st.odai.map(o=>typeof o==='string'?o:o[0]);
  const styles=window.__RECOG_STYLES||[];
  // 每个字在每种风格下的墨迹量
  const inkCache={};
  for(const nm of names) for(const ch of nm){
    if(inkCache[ch]) continue;
    const per=styles.map(s=>inkOf(ch,s.font));
    inkCache[ch]=per;
  }
  const perName=names.map(nm=>{
    let best=0;
    for(const stl of styles){
      let sum=0;
      for(const ch of nm) sum+=inkCache[ch][styles.indexOf(stl)];
      if(sum>best) best=sum;
    }
    return best;
  });
  const avgInk=perName.reduce((a,b)=>a+b,0)/perName.length;
  const avgPerChar=avgInk/(names[0]?[...names[0]].length:1);
  result.stages.push({
    name:st.name, chars:[...names[0]].length, len:st.len, sec:st.sec, speed:st.speed,
    n:names.length, avgInk:+avgInk.toFixed(1), avgInkPerChar:+avgPerChar.toFixed(1),
    names:names.slice(0,3)
  });
}

// ---- 汉字识别率 ----
const kanji=Object.keys(window.__KANJI_STROKES);
result.kandji=kanji.length;
if(kanji.length){
  const tpl=kanji.map(c=>tplOf(c));
  const idx=kanji.map((c,i)=>i).filter(i=>tpl[i].some(Boolean));
  // 交叉匹配：样式0 写的 → 样式1 的模板（更接近真实手写）
  let top1=0,top3=0,n=0;const ranks=[];
  for(const i of idx){
    const a=tpl[i][0]; if(!a) continue;
    const sims=idx.map(j=>{
      const b=tpl[j]&&tpl[j][1]; return {j,s:b?window.__dot256(a,b):-2};
    }).filter(x=>x.s>-2).sort((x,y)=>y.s-x.s);
    const r=sims.findIndex(x=>x.j===i);
    ranks.push(r+1); n++;
    if(r===0)top1++; if(r<3)top3++;
  }
  result.recog={top1:+(top1/n*100).toFixed(1),top3:+(top3/n*100).toFixed(1),
                avgRank:+(ranks.reduce((a,b)=>a+b,0)/n).toFixed(2),n:n};
  // 最相似字对
  const pairs=[];
  for(let i=0;i<idx.length;i++)for(let j=i+1;j<idx.length;j++){
    const a=tpl[idx[i]]&&tpl[idx[i]][0], b=tpl[idx[j]]&&tpl[idx[j]][0];
    if(!a||!b) continue;
    pairs.push({a:kanji[idx[i]],b:kanji[idx[j]],s:+window.__dot256(a,b).toFixed(3)});
  }
  pairs.sort((x,y)=>y.s-x.s);
  result.pairs=pairs.slice(0,25);
}

log(JSON.stringify(result,null,1));
document.title='DONE';
})();
"""


def main():
    src = None
    out = None
    args = sys.argv[1:]
    if "--src" in args:
        src = os.path.join(HERE, args[args.index("--src") + 1])
    if "--out" in args:
        out = os.path.join(HERE, args[args.index("--out") + 1])
    src = src or os.path.join(HERE, "index.html")
    out = out or os.path.join(HERE, "_probe_cn.html")

    with io.open(src, encoding="utf-8") as fh:
        raw = fh.read()
    if PATCH_ANCHOR not in raw:
        raise SystemExit("找不到 debug 暴露行")
    patched = raw.replace(PATCH_ANCHOR, PATCH_ANCHOR + "\n" + PATCH, 1)
    ui = ('<div style="position:fixed;inset:0;background:#111;color:#eee;z-index:99999;'
          'overflow:auto;padding:16px;font-family:system-ui">'
          '<h3 style="margin:0 0 10px">实测探针</h3>'
          '<pre id="out" style="background:#1c1c1c;padding:12px;white-space:pre-wrap;'
          'font-size:11px;line-height:1.5;border-radius:8px">运行中...</pre></div>')
    patched = patched.replace("</body>", ui + "<script>" + PROBE_JS + "</script>\n</body>", 1)
    with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(patched)
    print("✓ %s  (源: %s)" % (os.path.basename(out), os.path.basename(src)))


if __name__ == "__main__":
    main()
