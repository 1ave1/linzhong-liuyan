# -*- coding: utf-8 -*-
"""方案 C 可行性实测（第三轮）：候选集规模 vs 识别率 + 姓名生成模拟。

测量内容：
  1. 候选集规模对 Top-1 的影响（50 / 100 / 200 / 300 / 500 / 1000 字）
  2. 在「组合退化」（最接近真实手写）下的表现
  3. 真实姓名候选集的表现（用实际的中文名字生成器）
  4. 与原版基线的对照

用法：
    python 方案C可行性3.py
    # 浏览器打开 http://127.0.0.1:8899/_probe_recog3.html
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "index.html")
OUT = os.path.join(HERE, "_probe_recog3.html")

PATCH_ANCHOR = "if (/[?&]debug/.test(location.search)) { window.__recognize = recognize; window.__nameMatch = nameMatch; window.__suspects = i => suspectsOf(STAGES[i]); }"
PATCH = (
    "window.__tpl = templateFeature; window.__simTo = simTo; window.__dot256 = dot256; "
    "window.__KATAKANA = KATAKANA; window.__HIRAGANA = HIRAGANA; "
    "window.__KANJI_STROKES = KANJI_STROKES; window.__candidatesOf = candidatesOf; "
    "window.__RECOG_FONT = RECOG_FONT; window.__FN = FN; window.__fitter = fitter; "
    "window.__featureOf = featureOf; window.__newPlanes = newPlanes; window.__addDir = addDir; "
    "window.__box0 = box0; window.__boxAdd = boxAdd; window.__clamp = clamp;"
)

PROBE_JS = r"""
(function(){
const out=[]; const log=s=>{out.push(s);const el=document.getElementById('out');if(el)el.textContent=out.join('\n');};
const SANS='"Microsoft YaHei","PingFang SC","Noto Sans SC","Hiragino Sans",sans-serif';
const SERIF='"Songti SC","SimSun","Noto Serif SC",serif';
const tctx=(()=>{const c=document.createElement('canvas');c.width=c.height=64;
  return c.getContext('2d',{willReadFrequently:true});})();

function render(ch,fontStr){
  const S=64,g=tctx;
  g.clearRect(0,0,S,S);g.fillStyle='#000';g.textAlign='center';g.textBaseline='middle';
  g.font=fontStr(S*0.82);g.fillText(ch,S/2,S/2);
  const d=g.getImageData(0,0,S,S).data,A=new Float32Array(S*S);const b=window.__box0();
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){const v=d[(y*S+x)*4+3]/255;A[y*S+x]=v;if(v>0.3)window.__boxAdd(b,x,y);}
  return {A,b,S,ok:isFinite(b.x0)};
}
function featFrom(A,b,S){
  const [k,ox,oy]=window.__fitter(b.x0,b.y0,b.x1-b.x0,b.y1-b.y0);
  const P4=window.__newPlanes();
  for(let y=1;y<S-1;y++)for(let x=1;x<S-1;x++){
    const gx=A[y*S+x+1]-A[y*S+x-1],gy=A[(y+1)*S+x]-A[(y-1)*S+x];
    const mag=Math.hypot(gx,gy);if(mag<0.15)continue;
    const ang=(Math.atan2(gy,gx)+Math.PI/2+Math.PI*2)%Math.PI;
    window.__addDir(P4,ox+(x-b.x0)*k,oy+(y-b.y0)*k,ang,mag);
  }
  return window.__featureOf(P4);
}
function tplFeat(ch,fontStr){const r=render(ch,fontStr);return r.ok?featFrom(r.A,r.b,r.S):null;}

function mulberry(seed){return function(){seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}
function jitterAlpha(A,S,amt,rng){
  const out=new Float32Array(A.length);
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){
    const dx=Math.round((rng()-0.5)*amt),dy=Math.round((rng()-0.5)*amt);
    const sx=Math.min(S-1,Math.max(0,x+dx)),sy=Math.min(S-1,Math.max(0,y+dy));
    out[y*S+x]=A[sy*S+sx];
  }
  return out;
}
function distortedFeat(ch,fontStr,opt){
  const S=64,g=tctx;g.clearRect(0,0,S,S);g.save();g.translate(S/2,S/2);
  if(opt.rot)g.rotate(opt.rot); if(opt.scale)g.scale(opt.scale,opt.scale);
  if(opt.shear)g.transform(1,0,opt.shear,1,0,0);
  g.translate(-S/2,-S/2);g.fillStyle='#000';g.textAlign='center';g.textBaseline='middle';
  g.font=fontStr(S*0.82);g.fillText(ch,S/2,S/2);g.restore();
  const d=g.getImageData(0,0,S,S).data,A=new Float32Array(S*S);
  for(let y=0;y<S;y++)for(let x=0;x<S;x++)A[y*S+x]=d[(y*S+x)*4+3]/255;
  let A2=A,b=window.__box0();
  if(opt.jitter){A2=jitterAlpha(A,S,opt.jitter,mulberry(opt.seed||1));}
  for(let y=0;y<S;y++)for(let x=0;x<S;x++)if(A2[y*S+x]>0.3)window.__boxAdd(b,x,y);
  if(!isFinite(b.x0))return null;
  return featFrom(A2,b,S);
}

/* 测量：退化输入 vs 干净模板 */
function measure(chars,label,inpFont,tplFont,deform,seedBase){
  const tpls=chars.map(c=>tplFeat(c,tplFont));
  const idx=tpls.map((f,i)=>f?i:-1).filter(i=>i>=0);
  let top1=0,top3=0,top10=0;const ranks=[];
  for(const i of idx){
    const inp=distortedFeat(chars[i],inpFont,Object.assign({},deform,{seed:seedBase+i}));
    if(!inp)continue;
    const sims=idx.map(j=>({j,s:window.__dot256(inp,tpls[j])}));
    sims.sort((a,b)=>b.s-a.s);
    const rank=sims.findIndex(x=>x.j===i);
    ranks.push(rank+1);
    if(rank===0)top1++; if(rank<3)top3++; if(rank<10)top10++;
  }
  const n=ranks.length;if(!n)return;
  const avg=ranks.reduce((a,b)=>a+b,0)/n;
  log(`  ${label}\n     Top-1 ${(top1/n*100).toFixed(1)}%  Top-3 ${(top3/n*100).toFixed(1)}%  Top-10 ${(top10/n*100).toFixed(1)}%  平均排名 ${avg.toFixed(2)}  (n=${n})`);
  return {top1:top1/n,avg,n};
}

/* 中文姓名生成器：姓 + 名（1~2 字） */
const SUR='王李张刘陈杨黄赵吴周徐孙马朱胡林郭何高罗郑梁谢宋唐许韩冯邓曹彭曾萧田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛段雷侯龙史陶黎贺顾毛郝龚邵万钱严武戴莫孔向汤';
const GIV1='明华国建文志远思琪宇轩泽浩然晨睿涵鑫楠柏松竹梅兰菊荷莲蕊薇雅欣怡婷丹莉娜秀娟英华玉兰桂英凤云梅雪霜露秋冬春夏';
const GIV2='明华国建文志远思琪宇轩泽浩然晨睿涵鑫楠柏松竹梅兰菊荷莲蕊薇雅欣怡婷丹莉娜秀娟英华玉兰桂英凤云梅雪霜露';

(async()=>{
  log('等待字体加载...');
  try{await document.fonts.ready;}catch(e){}
  await new Promise(r=>setTimeout(r,400));

  const CN_SANS=()=>`500 40px ${SANS}`;
  const CN_SERIF=()=>`400 40px ${SERIF}`;
  const JP_GOTHIC=st=>st.font;

  /* 候选集：按笔画数分层的常用字 */
  const ALL='的一是了我不人在他有这个上们来到时大地为子中你说生国年着就那和要她出也得里后自以会家可下而过天去能对小多然于心学么之都好看起发当没成只如事把还用第样道想作种开美总从无情己面最女但现前些所同日手又行意动方期它头经长儿回位分爱老因很给名法间斯知世什两次使身者被高已亲其进此话常与活正感见明问力理尔点文几定本公特做外孩相西果走将月十实向声车全信重三机工物气每并别真打太新比才便夫再书部水像眼等体却加电主界门利海受听表德少克代员许先口由死安写性马光白或住难望教命花结乐色更拉东神记处让母父应直字场平报友关放至张认接告入笑内英军候民岁往何度山觉路带万男边风解叫任金';
  const pool=[...new Set(ALL)].filter(c=>/[\u4e00-\u9fff]/.test(c));
  // 加姓氏与名字常用字
  const full=[...new Set(pool+[...SUR]+[...GIV2])].filter(c=>/[\u4e00-\u9fff]/.test(c));

  log('\n########## A. 候选集规模 vs 识别率（组合退化：跨字体+变形+抖动）##########');
  const DEFORM={rot:0.08,scale:0.94,shear:0.05,jitter:2};
  for (const size of [50,100,200,300,500,700]){
    const sub=full.slice(0,size);
    measure(sub,`候选 ${size} 字 · 宋写→黑模板`,CN_SERIF,CN_SANS,DEFORM,size*10);
  }

  log('\n########## B. 原版基线（对照，同样是组合退化）##########');
  measure([...window.__KATAKANA],'原版假名 71 字',JP_GOTHIC,JP_GOTHIC,DEFORM,999);
  measure(Object.keys(window.__KANJI_STROKES),'原版汉字 226 字',JP_GOTHIC,JP_GOTHIC,DEFORM,1999);

  log('\n########## C. 真实姓名候选集（姓氏+名字常用字）##########');
  const namePool=[...new Set([...SUR]+[...GIV2])].filter(c=>/[\u4e00-\u9fff]/.test(c));
  log(`  姓名用字池: ${namePool.length} 字`);
  measure(namePool,'姓名用字池',CN_SERIF,CN_SANS,DEFORM,3000);

  log('\n########## D. 中文黑体自写自匹配（理想情况）##########');
  measure(full.slice(0,300),'候选 300 字 · 黑写→黑模板',CN_SANS,CN_SANS,DEFORM,4000);

  window.__probeDone=true;document.title='DONE';log('\n（完成）');
})();
})();
"""


def main():
    raw = io.open(SRC, encoding="utf-8").read()
    if PATCH_ANCHOR not in raw:
        raise SystemExit("找不到 debug 暴露行")
    patched = raw.replace(PATCH_ANCHOR, PATCH_ANCHOR + "\n" + PATCH, 1)
    ui = """<div style="position:fixed;inset:0;background:#111;color:#eee;z-index:99999;overflow:auto;padding:16px;font-family:system-ui">
<h3 style="margin:0 0 10px">方案 C 探针 · 候选集规模</h3>
<pre id="out" style="background:#1c1c1c;padding:12px;white-space:pre-wrap;font-size:12px;line-height:1.6;border-radius:8px">运行中...</pre></div>
"""
    patched = patched.replace("</body>", ui + "<script>" + PROBE_JS + "</script>\n</body>", 1)
    io.open(OUT, "w", encoding="utf-8").write(patched)
    print("✓ 已生成: %s" % os.path.basename(OUT))


if __name__ == "__main__":
    main()
